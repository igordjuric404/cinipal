from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore, investigations, ledger, proposals
from conftest import enable_alert_writes, enable_fix_writes
from tools.registry import InMemoryToolRegistry, seed_builtin_tools

ORG = DEFAULT_ORG_ID
CHANNEL = "C123"


def _flow(db, slack, registry=None):
    store = MemoryStore(db)
    enable_fix_writes(store, ORG, "restart_worker_pool")
    return Flow(slack, "UBOT", "BBOT", EventLog(store=store), store=store, tool_registry=registry)


def _propose(flow, inv, fix):
    return flow._run_propose_fix_step(
        CHANNEL, inv["id"], {"fix": fix}, "170.01",
        {"ok": True, "rc_ts": "170.02", "session_id": "session-1", "turn_id": "turn-1"}, {},
    )["proposal_id"]


def test_approval_card_is_rendered_from_row_filed_before_posting():
    slack = MagicMock()
    flow = _flow(MemoryDatabase(), slack)
    enable_alert_writes(flow.store, ORG, "alert-1")
    inv = investigations.create_investigation(flow.store, ORG, slack_channel_id=CHANNEL, alert_record_id="alert-1")
    start = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
    end = datetime(2026, 1, 1, 0, 1, tzinfo=timezone.utc)
    evidence = ledger.add_evidence(
        flow.store, ORG, inv["id"], source="logs", query_text="worker_errors",
        range_start=start, range_end=end, result_hash="a" * 64,
    )
    fix = {
        "action": "restart_worker_pool", "target": "orders-sync", "params": {"pool": "orders-main", "extra": "dropped"},
        "reason": "Pool stopped handling orders", "risk_level": "low", "duration": "2 minutes", "revertible": True,
        "revert_plan": "Restore the configuration", "expected_outcome": "Orders resume",
    }

    def post(*, channel, text, blocks):
        [row] = proposals.list_proposals(flow.store, ORG)
        assert row["state"] == "needs_approval"
        assert row["card_ts"] == ""
        assert not any(event["type"] == "fix_proposed" for event in flow.events.get(CHANNEL))
        [reference] = row["evidence"]
        assert reference["id"] == evidence["id"]
        assert reference["query"] == "worker_errors"
        assert reference["range_start"] == start.isoformat() and reference["range_end"] == end.isoformat()
        assert reference["result_hash"] == evidence["result_hash"]
        card = blocks[0]["text"]["text"]
        for value in (
            row["args"]["action"], row["args"]["target"], row["args"]["params"]["pool"],
            row["reason"], row["risk_level"], row["duration_estimate"], row["revert_plan"], row["expected_outcome"],
        ):
            assert value in card
        assert "*Revertible*: yes" in card and "dropped" not in card
        refs = blocks[1]["text"]["text"]
        assert f"<{reference['citation_url']}|{reference['id']}>" in refs
        assert all(reference[k] in refs for k in ("query", "range_start", "range_end", "result_hash"))
        assert blocks[-1]["elements"][0]["value"] == row["id"]
        return {"ts": "170.03"}

    slack.chat_postMessage.side_effect = post
    pid = _propose(flow, inv, fix)
    row = proposals.get_proposal(flow.store, ORG, pid)
    assert row["card_ts"] == "170.03" and row["org_id"] == ORG
    assert row["incident_id"] == inv["id"] and row["channel_id"] == CHANNEL
    assert row["source"] == "alert-1" and row["expected_outcome"] == "Orders resume"
    assert row["requested_by"] == {"turn_id": "turn-1", "session_id": "session-1"}
    tool = flow.tool_registry.get(row["tool_id"], org_id=ORG)
    assert tool.name == fix["action"] and tool.connection_id == row["connection_id"]
    assert row["risk_level"] == "medium"
    assert row["permission_at_request"] == "needs_approval"
    assert row["args"]["params"] == {"pool": "orders-main"}
    [event] = [event for event in flow.events.get(CHANNEL) if event["type"] == "fix_proposed"]
    assert event["data"]["proposal_id"] == pid


@pytest.mark.parametrize("tampered", [None, "args", "tool_id"])
def test_approval_click_after_restart_only_executes_frozen_request(monkeypatch, tampered):
    monkeypatch.setenv("CINIPAL_ADMIN_SLACK_IDS", "U_APPROVER")
    db = MemoryDatabase()
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ts": "170.03"}
    slack.users_info.return_value = {"user": {"is_bot": False, "real_name": "Approver"}}
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG)
    first = _flow(db, slack, registry)
    inv = investigations.create_investigation(first.store, ORG, slack_channel_id=CHANNEL)
    pid = _propose(first, inv, {
        "action": "restart_worker_pool", "target": "orders-sync", "params": {"pool": "orders-main"}, "risk_level": "high",
    })
    row = proposals.get_proposal(first.store, ORG, pid)
    assert row["source"] == CHANNEL and row["evidence"] == []
    assert row["risk_level"] == "high" and row["revertible"] is None
    card = slack.chat_postMessage.call_args.kwargs["blocks"][0]["text"]["text"]
    assert "*Duration*: not given" in card and "*Revertible*: not given" in card
    del first
    restarted = _flow(db, slack, registry)
    executor = MagicMock()
    executor.placeholders.return_value = []
    executor.execute.return_value = SimpleNamespace(status=200, body=b'{"result":"no_op"}')
    restarted._action_executor = lambda: executor
    restarted._verify_fix = lambda *args: {"recovered": False}
    if tampered == "args":
        db.proposals[pid]["args"]["params"]["pool"] = "different"
    elif tampered == "tool_id":
        db.proposals[pid]["tool_id"] = "different"

    restarted.on_click({"actions": [{"value": pid}], "user": {"id": "U_APPROVER"}}, approve=True)

    if tampered:
        executor.execute.assert_not_called()
        [refused] = [event for event in restarted.events.get(CHANNEL) if event["type"] == "approval_refused"]
        assert refused["data"]["reason"] == ("args_hash_mismatch" if tampered == "args" else "approval_tool_mismatch")
    else:
        sent = executor.execute.call_args.kwargs
        assert sent["connection_id"] == row["connection_id"]
        assert sent["action_id"] == pid
        assert proposals.args_hash(sent["tool_name"], sent["integration_key"], sent["params"]) == row["args_hash"]
        decided = proposals.get_proposal(restarted.store, ORG, pid)
        assert decided["state"] == "executed" and decided["decided_by"] == "U_APPROVER"
