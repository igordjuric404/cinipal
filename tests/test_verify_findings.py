import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app import verify
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, hypotheses, investigations, ledger, sessions

ORG = DEFAULT_ORG_ID
NOW = datetime(2026, 11, 29, 14, 10, tzinfo=timezone.utc)
LOG = {
    "kind": "log", "query": '{service_name="orders-sync"}', "excerpt": "reset by importer",
    "ts": "2026-11-29T14:01:41.512Z", "id": "ev-1",
}
LOG_TEXT = f"{LOG['ts']} orders-sync cache reset by importer"
METRIC = {
    "kind": "metric", "query": "orders_sync_stale_price_ratio", "value": 0.78,
    "ts": "2026-11-29T14:03:00Z", "id": "ev-2",
}
METRIC_TEXT = f"series {{}}\n  {METRIC['ts']} 0.78"


def save(store, inv_id, item, text, *, replay_of=None):
    return ledger.add_evidence(
        store, ORG, inv_id, source="loki" if item["kind"] == "log" else "prometheus",
        tool=verify.READ_TOOLS[item["kind"]], query_text=item["query"],
        range_start=NOW - timedelta(minutes=30), range_end=NOW,
        result_redacted=text, result_sha256=hashlib.sha256(text.encode()).hexdigest(),
        result={"replay_of": replay_of} if replay_of else {},
    )


@pytest.mark.parametrize(("excerpt", "stored", "matches"), [
    ("reset by importer", LOG_TEXT, True),
    ("invented claim", LOG_TEXT, False),
    ("orders-sync", LOG_TEXT, False),
    ("", LOG_TEXT, False),
    ("importer\nnext line", LOG_TEXT + "\nnext line", False),
    ("reset by importer", "", False),
    ("reset by importer", None, False),
    ("no log lines found", "no log lines found", False),
])
def test_log_citation_is_a_substring_of_retained_redacted_line(excerpt, stored, matches):
    item = {**LOG, "excerpt": excerpt}
    row = {"result_redacted": stored, "result_sha256": "a" * 64}
    assert verify.matches_citation(item, row) is matches


@pytest.mark.parametrize("mode", ["reproduced", "not-reproduced", "fabricated", "missing-excerpt", "turn-error", "empty"])
def test_findings_gate_posts_only_after_verifying_and_discards_unproven_root_causes(monkeypatch, mode):
    monkeypatch.delenv("AGENT_MODE", raising=False)
    store = MemoryStore()
    cid = "C_VERIFY"
    inv_id = investigations.create_investigation(store, ORG, slack_channel_id=cid)["id"]
    session_id = sessions.create_session(store, ORG, inv_id)["id"]
    slack = MagicMock()
    flow = Flow(slack, "U_BOT", "B_BOT", EventLog(store=store), store=store)
    flow.summary_ts[cid] = "1.0"
    slack.chat_postMessage.return_value = {"ts": "2.0"}
    evidence = [] if mode == "empty" else [dict(LOG), dict(METRIC)]
    if mode == "missing-excerpt":
        evidence[0]["excerpt"] = "invented claim"
    for item, text in [(LOG, LOG_TEXT), (METRIC, METRIC_TEXT)]:
        save(store, inv_id, item, text)
    body = {
        "root_cause": {"summary": "Cache reset by importer", "component": "price-cache", "trigger_component": "price-cache"},
        "evidence": evidence,
        "hypotheses": [{
            "component": "price-cache", "statement": "Cache reset by importer", "status": "confirmed",
            "reason": "Log and metric support the conclusion", "evidence_refs": ["ev-1", "ev-2"],
        }],
        "ruled_out": [{"component": "database", "why": "Database symptoms do not explain the alert."}],
        "confidence": "high",
    }

    def rerun(channel, turn, make_input, *_args, **_kwargs):
        assert mode != "empty"
        assert (channel, turn) == (cid, verify.TURN)
        assert flow.summary_lines[cid] == "verifying"
        slack.chat_postMessage.assert_not_called()
        if mode == "turn-error":
            return {"ok": False, "error": "verifier timed out"}
        checks = []
        for query in make_input()["queries"]:
            item = query["citations"][0]
            assert query["range_end"] == NOW.isoformat()
            text = LOG_TEXT if item["kind"] == "log" else METRIC_TEXT
            if mode == "fabricated":
                text = "unrelated result"
            new = save(store, inv_id, item, text, replay_of=query["evidence_id"])
            checks.append({
                "evidence_id": query["evidence_id"], "new_evidence_id": new["id"],
                "result_sha256": new["result_sha256"], "reproduced": mode != "not-reproduced",
            })
        assert len(checks) == (1 if mode == "missing-excerpt" else 2)
        return {"ok": True, "result": {"queries": checks}}

    monkeypatch.setattr(flow, "run_agent", rerun)
    result = flow._run_post_root_cause_step(cid, inv_id, body, session_id, {})
    assert result["ok"]
    verified = mode == "reproduced"
    assert result["body"]["verification"]["verified"] is verified
    posted = slack.chat_postMessage.call_args.kwargs
    row = hypotheses.list_hypotheses(store, ORG, inv_id)[0]
    assert row["status"] == ("confirmed" if verified else "open")
    types = [e["type"] for e in flow.events.get(cid)]
    assert types.index("findings_verified") < types.index("root_cause_posted")
    event = next(e["data"] for e in flow.events.get(cid) if e["type"] == "root_cause_posted")
    assert len(event["evidence"]) == len(evidence)
    if verified:
        assert "Cache reset by importer" in posted["text"]
        assert "Loki query>" in str(posted["blocks"]) and "Prometheus query>" in str(posted["blocks"])
        log = ledger.read_citation(store, ORG, inv_id, event["evidence"][0]["citation_id"])
        assert log["source_url"].startswith("http") and "/explore?" in log["source_url"]
        assert log["source"] == "loki" and log["range"]["end"] == NOW
    else:
        assert row["status_reason"] == "not verified"
        assert result["body"]["confidence"] == "low"
        assert posted["text"] == "no verified root cause"
        assert "Cache reset by importer" not in str(posted["blocks"])
        assert "Ruled out" in str(posted["blocks"])
        if mode == "turn-error":
            assert "verifier timed out" in str(posted["blocks"])
    if mode == "missing-excerpt":
        verification = next(
            row["payload"]["verification"] for row in ledger.list_ledger_entries(store, ORG, inv_id, kind="evidence")
            if row["payload"].get("turn") == verify.TURN
        )
        assert verification["evidence"][0]["status"] == "unverified"


def test_legacy_replay_can_pass_without_modifying_locked_fixtures():
    store = MemoryStore()
    inv_id = investigations.create_investigation(store, ORG)["id"]
    fixture = Path(__file__).resolve().parents[1] / "agent/fixtures/replay-investigate.jsonl"
    body = next(row["structured_output"] for row in map(json.loads, fixture.read_text().splitlines())
                if row["type"] == "result")
    verify.seed_replay_evidence(store, ORG, inv_id)
    result, _ = verify.gate(store, ORG, inv_id, body, {"hypotheses": []},
                            lambda obj: verify.replay_turn(store, ORG, inv_id, obj))
    assert result["verification"]["verified"]
    assert result["fix"] == body["fix"]


@pytest.mark.parametrize("reproduced", [True, False])
def test_parallel_conclusion_requires_its_own_reproduced_evidence(reproduced):
    store = MemoryStore()
    inv_id = investigations.create_investigation(store, ORG)["id"]
    body = {
        "root_cause": {"summary": "Cache emptied", "component": "price-cache"},
        "hypotheses": [
            {"component": "price-cache", "statement": "Cache emptied", "status": "confirmed",
             "evidence_refs": [METRIC["id"]]},
            {"component": "database", "statement": "Database latency", "status": "open",
             "evidence_refs": []},
        ],
        "evidence": [METRIC],
    }
    recorded = hypotheses.record_investigate_result(store, ORG, inv_id, body)
    child_id = recorded["hypotheses"][1]["id"]
    log = save(store, inv_id, LOG, LOG_TEXT)
    save(store, inv_id, METRIC, METRIC_TEXT)
    hypotheses.update_hypothesis_status(store, ORG, child_id, status="ruled_out",
                                        reason="Test ruled it out", evidence_links=[(log["id"], "eliminates")])

    def rerun(obj):
        result = verify.replay_turn(store, ORG, inv_id, obj)
        for query in result["result"]["queries"]:
            if query["evidence_id"] == log["id"]:
                query["reproduced"] = reproduced
        return result

    result, _ = verify.gate(store, ORG, inv_id, body, recorded, rerun,
                            test_runs=[{"hypothesis_id": child_id, "evidence": [LOG]}])
    assert result["verification"]["verified"]
    assert result["evidence"] == [METRIC]
    child = hypotheses.get_hypothesis(store, ORG, child_id)
    assert child["status"] == ("ruled_out" if reproduced else "open")
    assert child["status_reason"] == ("Test ruled it out" if reproduced else "not verified")
