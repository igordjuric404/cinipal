"""Unit tests for M15-04 incident scratchpad with citations (REQ-WF-055)."""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connector.app import agent as agent_mod  # noqa: E402
from connector.app import scratchpad  # noqa: E402
from connector.app.store import DEFAULT_ORG_ID, MemoryStore  # noqa: E402
from connector.app.store import investigations as store_investigations  # noqa: E402
from connector.app.store import ledger as store_ledger  # noqa: E402
from connector.app.store import scratchpad as store_scratchpad  # noqa: E402

MIGRATION_PATH = ROOT / "db" / "migrations" / "1504_incident_scratchpad.sql"
SCHEMA_INVESTIGATE = ROOT / "agent" / "schema-investigate.json"
SCHEMA_VERIFY = ROOT / "agent" / "schema-verify.json"
REPLAY_INVESTIGATE = ROOT / "agent" / "fixtures" / "replay-investigate.jsonl"
REPLAY_VERIFY = ROOT / "agent" / "fixtures" / "replay-verify.jsonl"


def _seed_evidence(store: MemoryStore, org_id: str = DEFAULT_ORG_ID) -> tuple[str, dict]:
    inv = store_investigations.create_investigation(
        store,
        org_id,
        slack_channel_id="C-INC-1",
        name="StalePrices",
    )
    now = datetime.now(timezone.utc)
    ev = store_ledger.add_evidence(
        store,
        org_id,
        inv["id"],
        source="loki",
        query_text='{service="orders-sync"} |= "ERROR"',
        range_start=now - timedelta(minutes=15),
        range_end=now,
        result_hash="sha256:abc123def456",
        result={"lines": ["ERROR price-cache stale"]},
    )
    return inv["id"], ev


def _extract_structured_output(fixture_path: Path) -> dict:
    for line in fixture_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        if obj.get("type") == "result" and isinstance(obj.get("structured_output"), dict):
            out = dict(obj["structured_output"])
            # Locked pre-Feature-C replay fixture omits fix.params; keep fixture read-only.
            if isinstance(out.get("fix"), dict) and "params" not in out["fix"]:
                out["fix"] = {**out["fix"], "params": {}}
            return out
    raise AssertionError(f"no structured_output in {fixture_path}")


def test_migration_defines_workers_and_incident_state_with_org_id():
    sql = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS workers" in sql
    assert "CREATE TABLE IF NOT EXISTS incident_state" in sql
    assert sql.count("org_id uuid NOT NULL REFERENCES orgs(id),") == 2
    for status in ("none", "proposed", "approved", "applied", "verified", "failed"):
        assert f"'{status}'" in sql


def test_investigate_creates_verify_updates_and_ask_does_not_write():
    store = MemoryStore()
    inv_id, ev = _seed_evidence(store)

    # Investigate turn creates row with all 5 parts (empty values allowed when unknown).
    created = scratchpad.record_scratchpad(
        store,
        DEFAULT_ORG_ID,
        incident_id="C-INC-1",
        channel_id="C-INC-1",
        investigation_id=inv_id,
        turn="investigate",
        scratchpad={
            "impact": "",
            "conclusions": [{"text": "Price cache stale", "citation_ids": [ev["id"]]}],
            "mitigation_status": "proposed",
            "mitigation_citations": [ev["id"]],
            "remaining_risk": [],
            "evidence": [ev["id"]],
        },
    )
    assert created is not None
    assert created["org_id"] == DEFAULT_ORG_ID
    assert created["worker_id"]
    assert created["mitigation_status"] == "proposed"
    assert created["conclusions"][0]["citation_ids"] == [ev["id"]]

    # Verify turn updates the existing row in place.
    updated = scratchpad.record_scratchpad(
        store,
        DEFAULT_ORG_ID,
        incident_id="C-INC-1",
        channel_id="C-INC-1",
        investigation_id=inv_id,
        turn="verify",
        scratchpad={
            "impact": "Recovered after cache rebuild",
            "conclusions": [{"text": "Cache refreshed", "citation_ids": [ev["id"]]}],
            "mitigation_status": "verified",
            "mitigation_citations": [ev["id"]],
            "remaining_risk": [{"text": "Monitor next import window", "citation_ids": [ev["id"]]}],
            "evidence": [ev["id"]],
        },
    )
    assert updated is not None
    assert updated["worker_id"] == created["worker_id"]
    assert updated["mitigation_status"] == "verified"
    assert updated["impact"] == "Recovered after cache rebuild"

    # Ask turn must never write or overwrite incident_state.
    ask_res = scratchpad.record_scratchpad(
        store,
        DEFAULT_ORG_ID,
        incident_id="C-INC-1",
        channel_id="C-INC-1",
        investigation_id=inv_id,
        turn="ask",
        scratchpad={
            "impact": "SHOULD NOT OVERWRITE",
            "conclusions": [],
            "mitigation_status": "none",
            "remaining_risk": [],
            "evidence": [],
        },
    )
    assert ask_res is None
    stored = scratchpad.read_scratchpad_with_citations(
        store, DEFAULT_ORG_ID, "C-INC-1", investigation_id=inv_id
    )
    assert stored is not None
    assert stored["impact"] == "Recovered after cache rebuild"
    assert len(stored["citations"]) == 1
    assert stored["citations"][0]["query"] == '{service="orders-sync"} |= "ERROR"'
    assert stored["citations"][0]["range_start"] is not None
    assert stored["citations"][0]["range_end"] is not None
    assert stored["citations"][0]["result_hash"] == "sha256:abc123def456"


def test_validator_rejects_missing_and_unknown_citations():
    store = MemoryStore()
    inv_id, ev = _seed_evidence(store)

    # Missing citation on conclusion
    with pytest.raises(scratchpad.ScratchpadValidationError) as exc_info:
        scratchpad.record_scratchpad(
            store,
            DEFAULT_ORG_ID,
            incident_id="C-INC-1",
            channel_id="C-INC-1",
            investigation_id=inv_id,
            turn="investigate",
            scratchpad={
                "impact": "Elevated errors",
                "conclusions": [{"text": "Uncited conclusion", "citation_ids": []}],
                "mitigation_status": "none",
                "remaining_risk": [],
                "evidence": [],
            },
        )
    assert any("citation" in r for r in exc_info.value.reasons)
    assert store_scratchpad.get_incident_state(store, DEFAULT_ORG_ID, "C-INC-1") is None

    # Missing citation on non-none mitigation
    with pytest.raises(scratchpad.ScratchpadValidationError) as exc_info:
        scratchpad.validate_scratchpad(
            {
                "impact": "",
                "conclusions": [{"text": "Known cause", "citation_ids": [ev["id"]]}],
                "mitigation_status": "applied",
                "mitigation_citations": [],
                "remaining_risk": [],
                "evidence": [ev["id"]],
            },
            store=store,
            org_id=DEFAULT_ORG_ID,
            investigation_id=inv_id,
        )
    assert any("mitigation_status" in r for r in exc_info.value.reasons)

    # Missing citation on remaining_risk
    with pytest.raises(scratchpad.ScratchpadValidationError) as exc_info:
        scratchpad.validate_scratchpad(
            {
                "impact": "",
                "conclusions": [],
                "mitigation_status": "none",
                "remaining_risk": [{"text": "Uncited risk", "citation_ids": []}],
                "evidence": [],
            },
            store=store,
            org_id=DEFAULT_ORG_ID,
            investigation_id=inv_id,
        )
    assert any("remaining_risk" in r for r in exc_info.value.reasons)

    # Unknown citation id
    with pytest.raises(scratchpad.ScratchpadValidationError) as exc_info:
        scratchpad.validate_scratchpad(
            {
                "impact": "",
                "conclusions": [{"text": "Bad ref", "citation_ids": ["ev-does-not-exist"]}],
                "mitigation_status": "none",
                "remaining_risk": [],
                "evidence": [],
            },
            store=store,
            org_id=DEFAULT_ORG_ID,
            investigation_id=inv_id,
        )
    assert any("unknown citation" in r for r in exc_info.value.reasons)


def test_locked_replay_fixtures_still_validate_against_updated_schemas():
    inv_schema = json.loads(SCHEMA_INVESTIGATE.read_text(encoding="utf-8"))
    ver_schema = json.loads(SCHEMA_VERIFY.read_text(encoding="utf-8"))

    replay_inv = json.loads(SCHEMA_INVESTIGATE.with_name("schema-investigate-replay-v1.json").read_text())
    replay_ver = json.loads(SCHEMA_VERIFY.with_name("schema-verify-replay-v1.json").read_text())
    inv_result = _extract_structured_output(REPLAY_INVESTIGATE)
    ver_result = _extract_structured_output(REPLAY_VERIFY)
    inv_result["fix"].setdefault("params", {})
    jsonschema.validate(inv_result, replay_inv)
    jsonschema.validate(ver_result, replay_ver)

    # Exercise the optional scratchpad shape independently of current report requirements.
    report_fields = {"scope", "impact", "anomalies", "timeline", "missing_or_contradictory"}
    inv_schema["required"] = [key for key in inv_schema["required"] if key not in report_fields]
    inv_schema["properties"]["fix"].pop("allOf")

    # Results WITH scratchpad must also validate.
    sample_sp = {
        "impact": "Stale prices served to checkout",
        "conclusions": [{"text": "Cache stale", "citation_ids": ["ev-1"]}],
        "mitigation_status": "proposed",
        "mitigation_citations": ["ev-1"],
        "remaining_risk": [{"text": "Next import cycle", "citation_ids": ["ev-1"]}],
        "evidence": ["ev-1"],
    }
    jsonschema.validate(instance={**inv_result, "scratchpad": sample_sp}, schema=inv_schema)
    jsonschema.validate(instance={**ver_result, "scratchpad": sample_sp}, schema=ver_schema)


def test_agent_container_launch_env_has_no_database_credentials(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://cinipal:secret@postgres:5432/cinipal")
    monkeypatch.setenv("POSTGRES_PASSWORD", "super-secret-db-pass")
    monkeypatch.setenv("PGPASSWORD", "super-secret-pg-pass")
    cmd = agent_mod.docker_command("C-INC-1", "investigate", "cinipal-agent-C-INC-1")
    joined = " ".join(cmd)
    for forbidden in ("DATABASE_URL", "POSTGRES_PASSWORD", "PGPASSWORD", "super-secret-db-pass", "super-secret-pg-pass"):
        assert forbidden not in joined
