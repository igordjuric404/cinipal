"""Unit tests for M07-04: causal chain schema, consistency checks, Slack rendering, and Flow wiring."""

import json
from unittest.mock import MagicMock

from app import causal
from app import messages as M
from app.eventlog import EventLog
from app.flow import Flow
from app.store import (
    DEFAULT_ORG_ID,
    MemoryStore,
    investigations,
    ledger,
)
from conftest import ROOT
from findings_fakes import findings_turn, record_investigation_reads

SCHEMA = json.loads((ROOT / "agent" / "schema-investigate.json").read_text())


def _check_against_schema(value, schema: dict, path: str = "$") -> list[str]:
    """Minimal JSON Schema checker covering the constructs in agent/schema-investigate.json."""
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
                errors.append(f"{path}: unexpected keys {sorted(extra)}")
        for k, v in value.items():
            if k in props:
                errors.extend(_check_against_schema(v, props[k], f"{path}.{k}"))
    elif expected_type == "array":
        if not isinstance(value, list):
            return [f"{path}: expected array"]
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: expected at least {schema['minItems']} items, got {len(value)}")
        item_schema = schema.get("items")
        if item_schema:
            for idx, item in enumerate(value):
                errors.extend(_check_against_schema(item, item_schema, f"{path}[{idx}]"))
    elif expected_type == "string":
        if not isinstance(value, str):
            return [f"{path}: expected string"]
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: string shorter than minLength {schema['minLength']}")
    elif expected_type == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            return [f"{path}: expected integer"]
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
    elif expected_type == "number":
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return [f"{path}: expected number"]
    return errors


def _valid_cascading_result() -> dict:
    return {
        "root_cause": {
            "summary": "Nightly price import emptied the price cache, causing stale prices on checkout.",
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
                "query": '{service_name="orders-sync"} | component="orders-api"',
                "excerpt": "orders-api: serving stale price sku=SKU-1042 age_s=86412",
                "ts": "2026-11-29T14:01:47.930Z",
            },
            {
                "id": "ev-3",
                "kind": "metric",
                "query": "orders_sync_stale_price_ratio",
                "value": 0.78,
                "ts": "2026-11-29T14:03:00Z",
            },
            {
                "id": "ev-4",
                "kind": "log",
                "query": '{service_name="payment-webhook"} |= "TLS handshake"',
                "excerpt": "payment-webhook ERROR TLS handshake failed: certificate verify failed",
                "ts": "2026-11-29T12:14:03.004Z",
            },
        ],
        "symptoms": [
            {
                "component": "orders-api",
                "observed": "Checkout price lookups served stale prices (ratio 0.78).",
                "evidence_refs": ["ev-2", "ev-3"],
            }
        ],
        "causal_chain": [
            {
                "from_component": "price-cache",
                "to_component": "orders-api",
                "mechanism": "Empty price cache forced orders-api to serve stale fallback prices.",
                "evidence_refs": ["ev-2", "ev-3"],
            },
            {
                "from_component": "orders-api",
                "to_component": "price-import",
                "mechanism": "Stale cache state traced back to nightly price-import reset.",
                "evidence_refs": ["ev-1"],
            },
        ],
        "ruled_out": [
            {
                "component": "payment-webhook",
                "why": "TLS handshake errors started 2 hours earlier and did not change.",
                "evidence_refs": ["ev-4"],
            }
        ],
        "hypotheses": [
            {
                "component": "price-cache",
                "statement": "Price cache was reset by nightly price import.",
                "status": "traced_downstream",
                "reason": "Cache reset log precedes stale ratio jump.",
                "evidence_refs": ["ev-1", "ev-3"],
            },
            {
                "component": "payment-webhook",
                "statement": "Payment webhook TLS errors caused stale prices.",
                "status": "ruled_out",
                "reason": "TLS errors started 2 hours before the alert.",
                "evidence_refs": ["ev-4"],
            },
        ],
        "seen_before": {"count": 6, "source": "runbooks/stale-prices.md"},
        "fix": {
            "action": "rebuild_price_cache",
            "target": "price-cache",
            "params": {},
            "reason": "Rebuild the price cache from today's prices.",
        },
        "confidence": "high",
        "scope": {"affected_components": ["price-cache", "orders-api"], "time_range": "2026-11-29T14:00:00Z"},
        "impact": {"description": "Customers saw stale prices.", "evidence_refs": ["ev-2"]},
        "anomalies": [],
        "timeline": [],
        "missing_or_contradictory": [],
    }


def _single_component_result() -> dict:
    return {
        "root_cause": {
            "summary": "Database worker pool exhausted connections.",
            "component": "database",
            "trigger_component": "database",
        },
        "evidence": [
            {
                "id": "ev-1",
                "kind": "metric",
                "query": "orders_sync_db_pool_usage_ratio",
                "value": 1.0,
                "ts": "2026-11-29T14:03:00Z",
            }
        ],
        "ruled_out": [],
        "seen_before": {"count": 0, "source": "none"},
        "fix": {
            "action": "restart_worker_pool",
            "target": "database",
            "params": {"pool": "orders-writer-12"},
            "reason": "Release stuck database connections.",
        },
        "confidence": "high",
        "scope": {"affected_components": ["database"], "time_range": "2026-11-29T14:03:00Z"},
        "impact": {"description": "Checkout was delayed.", "evidence_refs": ["ev-1"]},
        "anomalies": [],
        "timeline": [],
        "missing_or_contradictory": [],
    }


# ---------- Schema validation tests ----------


def test_schema_allows_valid_symptoms_and_causal_chain():
    result = _valid_cascading_result()
    assert _check_against_schema(result, SCHEMA) == []


def test_schema_keeps_symptoms_and_causal_chain_optional_when_trigger_matches():
    result = _single_component_result()
    assert _check_against_schema(result, SCHEMA) == []
    check = causal.check_causal_consistency(result)
    assert check.ok is True
    assert check.reasons == []


def test_validator_requires_chain_and_symptoms_when_trigger_differs():
    result = _valid_cascading_result()
    del result["causal_chain"]
    del result["symptoms"]
    # Still valid at JSON schema level (optional for replay compatibility).
    assert _check_against_schema(result, SCHEMA) == []
    # Required by causal validator when trigger_component != component.
    updated, check = causal.apply_causal_consistency(result)
    assert check.ok is False
    assert updated["confidence"] == "low"
    assert any("causal_chain is required" in r for r in updated["missing_or_contradictory"])
    assert any("symptoms is required" in r for r in updated["missing_or_contradictory"])


def test_schema_rejects_unknown_component_in_chain_or_symptoms():
    result = _valid_cascading_result()
    result["causal_chain"][0]["from_component"] = "mystery-box"
    result["symptoms"][0]["component"] = "mystery-box"
    errs = _check_against_schema(result, SCHEMA)
    assert any("causal_chain[0].from_component" in e for e in errs)
    assert any("symptoms[0].component" in e for e in errs)


# ---------- Consistency check unit tests ----------


def test_consistency_valid_chain_passes():
    result = _valid_cascading_result()
    del result["missing_or_contradictory"]
    updated, check = causal.apply_causal_consistency(result)
    assert check.ok is True
    assert check.reasons == []
    assert check.fix_target_mismatch is None
    assert updated["confidence"] == "high"
    assert "missing_or_contradictory" not in updated


def test_consistency_broken_start_fails():
    result = _valid_cascading_result()
    result["causal_chain"][0]["from_component"] = "orders-api"
    updated, check = causal.apply_causal_consistency(result)
    assert check.ok is False
    assert updated["confidence"] == "low"
    assert any("starts at 'orders-api', expected origin 'price-cache'" in r for r in updated["missing_or_contradictory"])


def test_consistency_broken_end_fails():
    result = _valid_cascading_result()
    result["causal_chain"][-1]["to_component"] = "database"
    updated, check = causal.apply_causal_consistency(result)
    assert check.ok is False
    assert updated["confidence"] == "low"
    assert any("ends at 'database', expected trigger 'price-import'" in r for r in updated["missing_or_contradictory"])


def test_consistency_disconnected_chain_fails():
    result = _valid_cascading_result()
    result["causal_chain"][1]["from_component"] = "supplier-sync"
    updated, check = causal.apply_causal_consistency(result)
    assert check.ok is False
    assert updated["confidence"] == "low"
    assert any("disconnected" in r for r in updated["missing_or_contradictory"])


def test_consistency_unresolved_evidence_ref_fails():
    result = _valid_cascading_result()
    result["causal_chain"][0]["evidence_refs"] = ["ev-999"]
    updated, check = causal.apply_causal_consistency(result)
    assert check.ok is False
    assert updated["confidence"] == "low"
    assert any("unresolved evidence_refs: ev-999" in r for r in updated["missing_or_contradictory"])


def test_consistency_resolves_stored_ledger_evidence_uuids():
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C-CHAIN", thread_ts="")
    ev1 = ledger.add_evidence(
        store, DEFAULT_ORG_ID, inv["id"], source="loki", query_text="{service_name='orders-sync'}", result={}
    )
    ev2 = ledger.add_evidence(
        store, DEFAULT_ORG_ID, inv["id"], source="prom", query_text="orders_sync_stale_price_ratio", result={}
    )
    result = _valid_cascading_result()
    result["evidence"] = []
    result["symptoms"][0]["evidence_refs"] = [ev2["id"]]
    result["causal_chain"][0]["evidence_refs"] = [ev2["id"]]
    result["causal_chain"][1]["evidence_refs"] = [ev1["id"]]

    check = causal.check_causal_consistency(
        result, store=store, org_id=DEFAULT_ORG_ID, investigation_id=inv["id"]
    )
    assert check.ok is True

    # Unknown UUID not in ledger must fail.
    result["causal_chain"][1]["evidence_refs"] = ["00000000-0000-4000-8000-000000000099"]
    bad = causal.check_causal_consistency(
        result, store=store, org_id=DEFAULT_ORG_ID, investigation_id=inv["id"]
    )
    assert bad.ok is False
    assert any("unresolved evidence_refs" in r for r in bad.reasons)


def test_consistency_ruled_out_origin_fails():
    result = _valid_cascading_result()
    result["ruled_out"].append({
        "component": "price-cache",
        "why": "Contradictory ruled-out entry.",
        "evidence_refs": ["ev-1"],
    })
    result["symptoms"].append({
        "component": "price-cache",
        "observed": "Listed as symptom while also ruled out as origin.",
        "evidence_refs": ["ev-1"],
    })
    updated, check = causal.apply_causal_consistency(result)
    assert check.ok is False
    assert updated["confidence"] == "low"
    assert any("cannot also be ruled_out" in r for r in updated["missing_or_contradictory"])


def test_consistency_fix_target_mismatch_is_flagged():
    result = _valid_cascading_result()
    result["fix"]["target"] = "database"
    updated, check = causal.apply_causal_consistency(result)
    assert check.ok is False
    assert check.fix_target_mismatch is not None
    assert "'database'" in check.fix_target_mismatch
    assert updated["confidence"] == "low"
    assert any("fix.target 'database'" in r for r in updated["missing_or_contradictory"])

    # A target on the chain (e.g. price-import) is allowed.
    on_chain = _valid_cascading_result()
    on_chain["fix"]["target"] = "price-import"
    _, ok_check = causal.apply_causal_consistency(on_chain)
    assert ok_check.ok is True
    assert ok_check.fix_target_mismatch is None

    # action == "none" does not require a target on the chain.
    no_fix = _valid_cascading_result()
    no_fix["fix"] = {"action": "none", "target": "-", "params": {}, "reason": "External supplier outage."}
    _, none_check = causal.apply_causal_consistency(no_fix)
    assert none_check.ok is True


# ---------- Slack message rendering tests ----------


def test_root_cause_message_shows_chain_with_evidence_refs():
    result = _valid_cascading_result()
    _, blocks = M.root_cause_message(result)
    chain_blocks = [b for b in blocks if b.get("block_id") == "cinipal_root_cause_chain"]
    assert len(chain_blocks) == 1
    text = chain_blocks[0]["text"]["text"]
    assert "price-cache -> orders-api -> price-import" in text
    assert "`ev-1`" in text
    assert "`ev-2`" in text
    assert "Fix target mismatch" not in text


def test_root_cause_message_says_no_chain_when_absent():
    result = _single_component_result()
    _, blocks = M.root_cause_message(result)
    chain_blocks = [b for b in blocks if b.get("block_id") == "cinipal_root_cause_chain"]
    assert len(chain_blocks) == 1
    assert "no chain" in chain_blocks[0]["text"]["text"]


def test_slack_messages_flag_fix_target_mismatch():
    result = _valid_cascading_result()
    result["fix"]["target"] = "database"
    updated, check = causal.apply_causal_consistency(result)
    assert check.fix_target_mismatch is not None

    _, rc_blocks = M.root_cause_message(updated)
    chain_text = [b for b in rc_blocks if b.get("block_id") == "cinipal_root_cause_chain"][0]["text"]["text"]
    assert "Fix target mismatch" in chain_text
    assert "database" in chain_text

    _, fix_blocks = M.fix_proposal_message(
        updated["fix"], "prop-1", target_warning=check.fix_target_mismatch
    )
    fix_text = fix_blocks[0]["text"]["text"]
    assert "Target mismatch" in fix_text
    assert "database" in fix_text


# ---------- Flow integration tests ----------


def test_flow_run_incident_applies_causal_consistency_and_flags_failures():
    store = MemoryStore()
    evlog = EventLog("/tmp/unused-events.jsonl", store=store)
    client = MagicMock()
    client.chat_postMessage.return_value = {"ts": "1700000001.000100"}
    client.conversations_history.return_value = {
        "messages": [{"text": "Alert: StalePrices", "user": "U-ALERT"}]
    }

    flow = Flow(client, "UBOT", "BBOT", evlog, store=store)

    # 1. Valid cascading chain keeps confidence=high and posts A -> B -> C.
    valid_body = _valid_cascading_result()
    flow.agent_turn = lambda cid, *_args, **_kwargs: {
        "ok": True, "result": record_investigation_reads(flow, cid, valid_body),
    }
    flow.run_agent = lambda cid, _turn, make_input, *_args, **_kwargs: findings_turn(flow, cid, make_input())
    flow.run_incident("C-CAUSAL-OK", "inc-0010-staleprices")

    ok_events = [e for e in evlog.get("C-CAUSAL-OK") if e["type"] == "root_cause_posted"]
    assert len(ok_events) == 1
    assert ok_events[0]["data"]["causal_ok"] is True
    assert ok_events[0]["data"]["causal_issues"] == []

    # 2. Mismatched fix.target downgrades stored result confidence to low and flags in Slack.
    bad_body = _valid_cascading_result()
    bad_body["fix"]["target"] = "database"
    flow.agent_turn = lambda cid, *_args, **_kwargs: {
        "ok": True, "result": record_investigation_reads(flow, cid, bad_body),
    }
    flow.run_incident("C-CAUSAL-BAD", "inc-0011-staleprices")

    bad_inv_id = flow.investigations[("C-CAUSAL-BAD", "")]
    analyses = ledger.list_ledger_entries(store, DEFAULT_ORG_ID, bad_inv_id, kind="analysis")
    stored_result = analyses[-1]["payload"]["result"]
    assert stored_result["confidence"] == "low"
    assert any("fix.target 'database'" in r for r in stored_result["missing_or_contradictory"])

    bad_events = [e for e in evlog.get("C-CAUSAL-BAD") if e["type"] == "root_cause_posted"]
    assert len(bad_events) == 1
    assert bad_events[0]["data"]["causal_ok"] is False

    posted_blocks = [
        call.kwargs.get("blocks") or []
        for call in client.chat_postMessage.call_args_list
        if call.kwargs.get("channel") == "C-CAUSAL-BAD"
    ]
    flat_text = "\n".join(
        str(b.get("text", {}).get("text", ""))
        for blocks in posted_blocks
        for b in blocks
        if isinstance(b, dict)
    )
    assert "Fix target mismatch" in flat_text
    assert "Target mismatch" in flat_text
    assert ":warning: Needs human confirmation" in flat_text
    assert any(
        button["action_id"] == M.CONFIRM_ROOT_CAUSE_ACTION and button["value"] == bad_inv_id
        for blocks in posted_blocks for block in blocks if block["type"] == "actions"
        for button in block["elements"]
    )
