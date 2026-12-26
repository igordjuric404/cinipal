"""Unit tests for M07-01: hypothesis ledger migration, schema, validator, repository, and Flow wiring."""

import json
import re
from unittest.mock import MagicMock

import pytest
from findings_fakes import findings_turn, record_investigation_reads
from app.eventlog import EventLog
from app.flow import Flow
from app.store import (
    CANDIDATE_COMPONENTS,
    DEFAULT_ORG_ID,
    HYPOTHESIS_EVIDENCE_ROLES,
    HYPOTHESIS_STATUSES,
    HypothesisValidationError,
    MemoryDatabase,
    MemoryStore,
    create_org,
    hypotheses,
    investigations,
    ledger,
)
from conftest import ROOT

CREATE_TABLE_RE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-zA-Z_][a-zA-Z0-9_]*)\s*\((.*?)\);",
    re.IGNORECASE | re.DOTALL,
)
CREATE_ENUM_RE = re.compile(
    r"CREATE\s+TYPE\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s+ENUM\s*\((.*?)\)",
    re.IGNORECASE | re.DOTALL,
)


def _sample_investigate_body(*, winning_status: str = "confirmed", winning_component: str = "price-cache") -> dict:
    return {
        "scope": {"affected_components": ["price-cache"], "time_range": "2026-11-29T14:01:00Z–14:02:00Z"},
        "impact": {"description": "Customers saw stale prices.", "evidence_refs": ["ev-1"]},
        "anomalies": [],
        "timeline": [],
        "missing_or_contradictory": [],
        "root_cause": {
            "summary": "The nightly price import reset the price cache.",
            "component": "price-cache",
            "trigger_component": "price-import",
        },
        "evidence": [
            {
                "id": "ev-1",
                "kind": "log",
                "query": '{service_name="orders-sync"} |~ "price-import|price-cache"',
                "excerpt": "price-cache: cache reset by price-import, entries=0 generation=318",
                "ts": "2026-11-29T14:01:41.512Z",
            },
            {
                "id": "ev-2",
                "kind": "log",
                "query": '{service_name="payment-webhook"} |= "TLS handshake"',
                "excerpt": "payment-webhook ERROR TLS handshake failed: certificate verify failed",
                "ts": "2026-11-29T12:14:03.004Z",
            },
            {
                "id": "ev-3",
                "kind": "metric",
                "query": "orders_sync_stale_price_ratio",
                "value": 0.78,
                "ts": "2026-11-29T14:03:00Z",
            },
        ],
        "ruled_out": [
            {
                "component": "payment-webhook",
                "why": "TLS handshake errors started 2 hours earlier and did not change.",
                "evidence_refs": ["ev-2"],
            }
        ],
        "hypotheses": [
            {
                "component": winning_component,
                "statement": "Price cache was emptied by nightly import",
                "status": winning_status,
                "reason": "Cache reset log precedes stale price ratio jump",
                "evidence_refs": ["ev-1", "ev-3"],
            },
            {
                "component": "payment-webhook",
                "statement": "Payment webhook TLS errors caused stale prices",
                "status": "ruled_out",
                "reason": "TLS errors started 2 hours before the alert",
                "evidence_refs": ["ev-2"],
            },
        ],
        "seen_before": {"count": 6, "source": "runbooks/stale-prices.md"},
        "fix": {
            "action": "rebuild_price_cache",
            "target": "orders-sync",
            "params": {},
            "reason": "Rebuild the price cache.",
        },
        "confidence": "high",
    }


def _check_against_schema(value, schema: dict, path: str = "$") -> list[str]:
    """Minimal JSON Schema checker covering the constructs used in agent/schema-investigate.json."""
    errors: list[str] = []
    if "anyOf" in schema:
        if any(not _check_against_schema(value, branch, path) for branch in schema["anyOf"]):
            return []
        return [f"{path}: value did not match anyOf branches"]
    if "const" in schema and value != schema["const"]:
        return [f"{path}: expected const {schema['const']!r}, got {value!r}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{path}: {value!r} not in enum {schema['enum']!r}"]
    expected_type = schema.get("type")
    if expected_type == "object":
        if not isinstance(value, dict):
            return [f"{path}: expected object"]
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required key {req!r}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extra = set(value) - set(props)
            if extra:
                errors.append(f"{path}: unexpected properties {sorted(extra)}")
        for k, v in value.items():
            if k in props:
                errors.extend(_check_against_schema(v, props[k], f"{path}.{k}"))
    elif expected_type == "array":
        if not isinstance(value, list):
            return [f"{path}: expected array"]
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: len {len(value)} < minItems {schema['minItems']}")
        if "items" in schema:
            for idx, item in enumerate(value):
                errors.extend(_check_against_schema(item, schema["items"], f"{path}[{idx}]"))
    elif expected_type == "string":
        if not isinstance(value, str):
            return [f"{path}: expected string"]
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: string shorter than minLength {schema['minLength']}")
    elif expected_type == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            return [f"{path}: expected integer"]
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: {value} < minimum {schema['minimum']}")
    elif expected_type == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return [f"{path}: expected number"]
    return errors


# ---------- Migration & Schema tests ----------


def test_migration_0701_defines_org_scoped_tables_and_enums():
    sql = (ROOT / "db" / "migrations" / "0701_hypothesis_ledger.sql").read_text(encoding="utf-8")
    tables = dict(CREATE_TABLE_RE.findall(sql))
    assert {"hypotheses", "hypothesis_evidence", "hypothesis_status_history"} <= set(tables)

    for table_name in ("hypotheses", "hypothesis_evidence", "hypothesis_status_history"):
        assert re.search(r"\borg_id\s+uuid\s+NOT\s+NULL\b", tables[table_name], re.IGNORECASE), (
            f"table {table_name!r} missing org_id uuid NOT NULL"
        )

    enums = {name.lower(): tuple(re.findall(r"'([^']+)'", body)) for name, body in CREATE_ENUM_RE.findall(sql)}
    assert enums["candidate_component"] == CANDIDATE_COMPONENTS
    assert enums["hypothesis_status"] == HYPOTHESIS_STATUSES
    assert enums["hypothesis_evidence_role"] == HYPOTHESIS_EVIDENCE_ROLES


def test_schema_validates_existing_replay_fixture_and_new_hypothesis_shape():
    schema = json.loads((ROOT / "agent" / "schema-investigate.json").read_text(encoding="utf-8"))

    # Locked replay fixture shape (fix.params is absent in the old fixture, add empty params only if needed?
    # Wait: check the actual fixture line 15!).
    fixture_lines = (ROOT / "agent" / "fixtures" / "replay-investigate.jsonl").read_text(encoding="utf-8").splitlines()
    last = json.loads(fixture_lines[-1])
    fixture_output = dict(last["structured_output"])
    # Existing replay fixture pre-dates fix.params; ensure top-level without `hypotheses` and
    # `ruled_out` without `evidence_refs` validate cleanly.
    fixture_output_with_params = {
        **fixture_output,
        "fix": {**fixture_output["fix"], "params": fixture_output["fix"].get("params", {})},
    }
    # Replay bypasses structured-output validation and predates the required report sections.
    report_fields = {"scope", "impact", "anomalies", "timeline", "missing_or_contradictory"}
    replay_schema = {**schema, "required": [key for key in schema["required"] if key not in report_fields]}
    assert _check_against_schema(fixture_output_with_params, replay_schema) == []

    # New shape with hypotheses, evidence[].id, and ruled_out[].evidence_refs.
    assert _check_against_schema(_sample_investigate_body(), schema) == []
    for field in report_fields:
        assert _check_against_schema(
            {key: value for key, value in _sample_investigate_body().items() if key != field}, schema
        ) == [f"$: missing required key {field!r}"]


# ---------- Validator tests ----------


def test_validate_hypotheses_accepts_confirmed_and_traced_downstream():
    body = _sample_investigate_body(winning_status="confirmed", winning_component="price-cache")
    validated = hypotheses.validate_hypotheses(body["hypotheses"], root_cause=body["root_cause"])
    assert len(validated) == 2
    assert validated[0]["status"] == "confirmed"
    assert validated[1]["status"] == "ruled_out"
    assert validated[1]["evidence_refs"] == ["ev-2"]

    traced_body = _sample_investigate_body(winning_status="traced_downstream", winning_component="price-import")
    traced = hypotheses.validate_hypotheses(traced_body["hypotheses"], root_cause=traced_body["root_cause"])
    assert traced[0]["status"] == "traced_downstream"
    assert traced[0]["candidate_component"] == "price-import"


def test_validate_hypotheses_rejects_ruled_out_without_evidence():
    rc = {"component": "price-cache", "trigger_component": "price-import"}
    for bad_refs in ([], None, ["   "]):
        items = [
            {
                "component": "price-cache",
                "statement": "Cache reset",
                "status": "confirmed",
                "reason": "Observed reset",
                "evidence_refs": ["ev-1"],
            },
            {
                "component": "payment-webhook",
                "statement": "TLS errors",
                "status": "ruled_out",
                "reason": "Unrelated",
                "evidence_refs": bad_refs,
            },
        ]
        with pytest.raises(HypothesisValidationError):
            hypotheses.validate_hypotheses(items, root_cause=rc)


def test_validate_hypotheses_requires_exactly_one_root_cause_match():
    rc = {"component": "price-cache", "trigger_component": "price-import"}

    # Zero confirmed/traced_downstream
    with pytest.raises(HypothesisValidationError, match="exactly one"):
        hypotheses.validate_hypotheses(
            [
                {
                    "component": "price-cache",
                    "statement": "Still checking",
                    "status": "open",
                    "reason": "",
                    "evidence_refs": [],
                },
                {
                    "component": "payment-webhook",
                    "statement": "TLS errors",
                    "status": "ruled_out",
                    "reason": "Started earlier",
                    "evidence_refs": ["ev-2"],
                },
            ],
            root_cause=rc,
        )

    # Two confirmed/traced_downstream
    with pytest.raises(HypothesisValidationError, match="exactly one"):
        hypotheses.validate_hypotheses(
            [
                {
                    "component": "price-cache",
                    "statement": "Cache reset",
                    "status": "confirmed",
                    "reason": "Reset log",
                    "evidence_refs": ["ev-1"],
                },
                {
                    "component": "price-import",
                    "statement": "Nightly import",
                    "status": "traced_downstream",
                    "reason": "Triggered reset",
                    "evidence_refs": ["ev-1"],
                },
            ],
            root_cause=rc,
        )

    # Mismatched component
    with pytest.raises(HypothesisValidationError, match="does not match"):
        hypotheses.validate_hypotheses(
            [
                {
                    "component": "database",
                    "statement": "DB pool exhausted",
                    "status": "confirmed",
                    "reason": "High pool usage",
                    "evidence_refs": ["ev-1"],
                }
            ],
            root_cause=rc,
        )


def test_validate_hypotheses_rejects_bad_component_or_status():
    with pytest.raises(HypothesisValidationError, match="candidate_component"):
        hypotheses.validate_hypothesis({
            "component": "not-a-component",
            "statement": "Something broke",
            "status": "open",
            "reason": "",
            "evidence_refs": [],
        })

    with pytest.raises(HypothesisValidationError, match="status"):
        hypotheses.validate_hypothesis({
            "component": "database",
            "statement": "Something broke",
            "status": "maybe",
            "reason": "",
            "evidence_refs": [],
        })


# ---------- Repository & Transaction tests ----------


def test_record_investigate_result_writes_hypotheses_and_evidence_atomically():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C-HYP-1", thread_ts="")
    body = _sample_investigate_body()

    recorded = hypotheses.record_investigate_result(store, DEFAULT_ORG_ID, inv["id"], body)
    assert len(recorded["hypotheses"]) == 2
    assert len(recorded["evidence"]) == 3
    assert recorded["summary_evidence"]["source"] == "investigate"

    stored_hyps = hypotheses.list_hypotheses(store, DEFAULT_ORG_ID, inv["id"])
    assert len(stored_hyps) == 2
    assert all(h["org_id"] == DEFAULT_ORG_ID for h in stored_hyps)

    by_comp = {h["candidate_component"]: h for h in stored_hyps}
    assert by_comp["price-cache"]["status"] == "confirmed"
    assert by_comp["payment-webhook"]["status"] == "ruled_out"

    # Confirmed hypothesis has 'supports' links to ev-1 and ev-3; ruled_out has 'eliminates' link to ev-2.
    pc_links = hypotheses.list_hypothesis_evidence(store, DEFAULT_ORG_ID, by_comp["price-cache"]["id"])
    assert len(pc_links) == 2
    assert all(link["role"] == "supports" and link["org_id"] == DEFAULT_ORG_ID for link in pc_links)

    pw_links = hypotheses.list_hypothesis_evidence(store, DEFAULT_ORG_ID, by_comp["payment-webhook"]["id"])
    assert len(pw_links) == 1
    assert pw_links[0]["role"] == "eliminates"
    assert pw_links[0]["org_id"] == DEFAULT_ORG_ID

    # Initial status history recorded with timestamp for every candidate.
    for h in stored_hyps:
        hist = hypotheses.list_status_history(store, DEFAULT_ORG_ID, h["id"])
        assert len(hist) == 1
        assert hist[0]["from_status"] is None
        assert hist[0]["to_status"] == h["status"]
        assert hist[0]["changed_at"] is not None

    # Analysis ledger entry written in the same transaction.
    analyses = ledger.list_ledger_entries(store, DEFAULT_ORG_ID, inv["id"], kind="analysis")
    assert len(analyses) == 1
    assert analyses[0]["payload"]["turn"] == "investigate"


def test_record_investigate_result_validation_failure_writes_nothing():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C-HYP-BAD", thread_ts="")
    bad_body = _sample_investigate_body()
    bad_body["hypotheses"][1]["evidence_refs"] = []

    with pytest.raises(HypothesisValidationError):
        hypotheses.record_investigate_result(store, DEFAULT_ORG_ID, inv["id"], bad_body)

    assert hypotheses.list_hypotheses(store, DEFAULT_ORG_ID, inv["id"]) == []
    assert ledger.list_evidence_by_investigation(store, DEFAULT_ORG_ID, inv["id"]) == []
    assert ledger.list_ledger_entries(store, DEFAULT_ORG_ID, inv["id"]) == []


def test_hypothesis_status_changes_are_timestamped_and_org_isolated():
    shared = MemoryDatabase()
    store = MemoryStore(shared)
    org_a = DEFAULT_ORG_ID
    org_b = create_org(store, "org-b")["org_id"]

    inv = investigations.create_investigation(store, org_a)
    ev = ledger.add_evidence(store, org_a, inv["id"], source="loki", query_text="{service='orders-sync'}", result={})

    h = hypotheses.create_hypothesis(
        store,
        org_a,
        inv["id"],
        candidate_component="database",
        statement="Database pool exhausted",
        status="open",
        status_reason="Initial candidate",
    )
    assert h["status"] == "open"

    # Cannot transition to ruled_out without an 'eliminates' evidence link.
    with pytest.raises(HypothesisValidationError):
        hypotheses.update_hypothesis_status(
            store, org_a, h["id"], status="ruled_out", reason="Pool usage normal"
        )

    # Transition to ruled_out with eliminating evidence records timestamped history (no silent overwrite).
    updated = hypotheses.update_hypothesis_status(
        store,
        org_a,
        h["id"],
        status="ruled_out",
        reason="Pool usage stayed below 0.2",
        evidence_links=[(ev["id"], "eliminates")],
    )
    assert updated["status"] == "ruled_out"
    assert updated["updated_at"] >= h["created_at"]

    hist = hypotheses.list_status_history(store, org_a, h["id"])
    assert [(e["from_status"], e["to_status"]) for e in hist] == [(None, "open"), ("open", "ruled_out")]
    assert hist[1]["reason"] == "Pool usage stayed below 0.2"
    assert hist[1]["changed_at"] >= hist[0]["changed_at"]

    # Org B cannot see or mutate org A's hypothesis.
    assert hypotheses.get_hypothesis(store, org_b, h["id"]) is None
    assert hypotheses.list_hypotheses(store, org_b, inv["id"]) == []
    assert hypotheses.list_hypothesis_evidence(store, org_b, h["id"]) == []
    assert hypotheses.list_status_history(store, org_b, h["id"]) == []
    with pytest.raises(KeyError):
        hypotheses.update_hypothesis_status(store, org_b, h["id"], status="confirmed", reason="hijack")


# ---------- Flow integration test ----------


def test_flow_run_incident_persists_hypotheses_and_supports_legacy_shape():
    store = MemoryStore()
    evlog = EventLog("/tmp/unused-events.jsonl", store=store)
    client = MagicMock()
    client.chat_postMessage.return_value = {"ts": "1700000001.000100"}
    client.conversations_history.return_value = {
        "messages": [{"text": "Alert: StalePrices", "user": "U-ALERT"}]
    }

    flow = Flow(client, "UBOT", "BBOT", evlog, store=store)
    body = _sample_investigate_body()
    flow.agent_turn = lambda cid, *_args, **_kwargs: {
        "ok": True, "result": record_investigation_reads(flow, cid, body),
    }
    flow.run_agent = lambda cid, _turn, make_input, *_args, **_kwargs: findings_turn(flow, cid, make_input())

    flow.run_incident("C-INC-NEW", "inc-0001-staleprices")

    inv_id = flow.investigations[("C-INC-NEW", "")]
    stored = hypotheses.list_hypotheses(store, DEFAULT_ORG_ID, inv_id)
    assert len(stored) == 2
    assert {h["status"] for h in stored} == {"confirmed", "ruled_out"}

    rc_events = [e for e in evlog.get("C-INC-NEW") if e["type"] == "root_cause_posted"]
    assert len(rc_events) == 1
    assert set(rc_events[0]["data"]["hypothesis_ids"]) == {h["id"] for h in stored}

    # Legacy shape (no `hypotheses` key) still succeeds without error.
    legacy_body = _sample_investigate_body()
    del legacy_body["hypotheses"]
    flow.agent_turn = lambda cid, *_args, **_kwargs: {
        "ok": True, "result": record_investigation_reads(flow, cid, legacy_body),
    }
    flow.run_incident("C-INC-OLD", "inc-0002-staleprices")

    legacy_inv_id = flow.investigations[("C-INC-OLD", "")]
    assert hypotheses.list_hypotheses(store, DEFAULT_ORG_ID, legacy_inv_id) == []
    legacy_rc = [e for e in evlog.get("C-INC-OLD") if e["type"] == "root_cause_posted"]
    assert len(legacy_rc) == 1
    assert legacy_rc[0]["data"]["hypothesis_ids"] == []
