from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from app.actions import APPROVAL_TTL, TRANSITIONS, ActionState, expire_pending, transition
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, action_history, audit, investigations, proposals
from conftest import enable_fix_writes

ORG = DEFAULT_ORG_ID
CHANNEL = "C1"
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
FIX = {"action": "rebuild_price_cache", "target": "orders-sync", "params": {}}


@pytest.fixture
def incident(monkeypatch):
    monkeypatch.setenv("CINIPAL_ADMIN_SLACK_IDS", "U1")
    store = MemoryStore()
    enable_fix_writes(store)
    inv = investigations.create_investigation(store, ORG, slack_channel_id=CHANNEL)
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ts": "1.1"}
    slack.users_info.return_value = {"user": {"id": "U1", "is_bot": False}}
    return store, inv["id"], slack


def _propose(incident, now=START):
    store, inv_id, slack = incident
    flow = Flow(slack, "UBOT", "BBOT", EventLog(store=store), store=store, clock=lambda: now)
    proposal_id = flow._run_propose_fix_step(
        CHANNEL, inv_id, {"fix": FIX}, "1.0", {"ok": True}, {},
    )["proposal_id"]
    return flow, proposals.get_proposal(store, ORG, proposal_id)


def test_state_vocabulary_and_transitions():
    assert [(state.value, state.label) for state in ActionState] == [
        ("needs_approval", "Needs approval"), ("running", "Running"), ("executed", "Executed"),
        ("failed", "Failed"), ("blocked", "Blocked"), ("dismissed", "Dismissed"),
        ("expired", "Expired"), ("rejected", "Rejected"),
    ]
    assert TRANSITIONS == {
        "needs_approval": {"running", "rejected", "dismissed", "expired"},
        "running": {"executed", "failed", "blocked"},
    }


@pytest.mark.parametrize(("offset", "expected"), [(-1, "needs_approval"), (0, "expired"), (1, "expired")])
def test_expiry_boundary(incident, offset, expected):
    flow, row = _propose(incident)
    assert APPROVAL_TTL == 3600
    assert row["expires_at"] == row["created_at"] + timedelta(hours=1)
    at = row["expires_at"] + timedelta(seconds=offset)
    first = expire_pending(flow.store, ORG, clock=lambda: at)
    assert len(first) == int(expected == "expired")
    assert not expire_pending(flow.store, ORG, clock=lambda: at)
    assert proposals.get_proposal(flow.store, ORG, row["id"])["state"] == expected
    assert len([e for e in flow.events.get(CHANNEL) if e["type"] == "action_expired"]) == len(first)


def test_expired_cannot_be_approved_or_dispatched(incident, caplog):
    flow, row = _propose(incident)
    flow.clock = lambda: row["expires_at"]
    assert transition(flow.store, row, ActionState.RUNNING, "U1", "approved", clock=flow.clock) is None
    flow.on_click({"actions": [{"value": row["id"]}], "user": {"id": "U1"}}, True)
    expired = proposals.get_proposal(flow.store, ORG, row["id"])
    assert expired["state"] == "expired"
    assert transition(flow.store, expired, ActionState.RUNNING, "U1", "approved", clock=flow.clock) is None
    assert "Illegal action transition" in caplog.text
    assert "has expired" in flow.client.chat_postEphemeral.call_args.kwargs["text"]
    flow._action_executor = MagicMock()
    assert flow._send_fix(CHANNEL, flow._proposal_entry(expired), row["id"], "U1")["reason"] == "approval_expired"
    flow._action_executor.assert_not_called()


def test_restart_expires_before_any_click_and_removes_card_controls(incident):
    flow, row = _propose(incident)
    store, _, slack = incident
    restarted = Flow(slack, "UBOT", "BBOT", flow.events, store=store, clock=lambda: row["expires_at"])
    restarted.tasks.resume()
    assert proposals.get_proposal(store, ORG, row["id"])["state"] == "expired"
    assert restarted.tasks.fix_task(row["id"])["payload"]["outcome"] == "expired"
    blocks = slack.chat_update.call_args.kwargs["blocks"]
    assert "Expired" in blocks[-1]["text"]["text"]
    assert not any("elements" in block or "accessory" in block for block in blocks)
    [event] = audit.list_audit_events(store, ORG, activity_type="action_expired")
    assert event["action_id"] == row["id"]


def test_incident_ending_while_posting_preserves_expired_history(incident):
    store, inv_id, slack = incident
    flow = Flow(slack, "UBOT", "BBOT", EventLog(store=store), store=store, clock=lambda: START)

    def post_and_end(*args, **kwargs):
        flow.on_judge_end(CHANNEL, reset=False)
        return "1.1"

    flow.post_for_investigation = post_and_end
    proposal_id = flow._run_propose_fix_step(
        CHANNEL, inv_id, {"fix": FIX}, "1.0", {"ok": True}, {},
    )["proposal_id"]
    entry = action_history.get_action_history_entry(store, ORG, proposal_id)
    assert entry["status"] == "expired"
    [history] = entry["history_entries"]
    assert (history["decision"], history["outcome"]) == ("expired", "not_applied")


@pytest.mark.parametrize(("decision", "event_type"), [("dismissed", "action_dismissed"), ("rejected", "action_rejected")])
def test_dismiss_and_reject_record_distinct_decisions(incident, decision, event_type):
    flow, row = _propose(incident)
    if decision == "dismissed":
        flow.dismiss_action({"actions": [{"selected_option": {"value": row["id"]}}], "user": {"id": "U1"}})
    else:
        flow.on_click({"actions": [{"value": row["id"]}], "user": {"id": "U1"}}, False)
    decided = proposals.get_proposal(flow.store, ORG, row["id"])
    assert (decided["state"], decided["decided_by"]) == (decision, "U1")
    [event] = audit.list_audit_events(flow.store, ORG, activity_type=event_type)
    assert event["actor_id"] == "U1"


@pytest.mark.parametrize("state", [ActionState.EXPIRED, ActionState.DISMISSED])
def test_reproposal_has_a_fresh_request_and_checks_policy_again(incident, state):
    flow, first = _propose(incident)
    assert transition(flow.store, first, state, None, "closed", clock=flow.clock)
    now = START + timedelta(hours=2)
    restarted, second = _propose(incident, now)
    assert second["id"] != first["id"]
    assert second["state"] == "needs_approval"
    assert second["args_hash"] == first["args_hash"]
    assert second["expires_at"] == now + timedelta(hours=1)
    assert proposals.get_proposal(flow.store, ORG, first["id"])["state"] == state
    checks = [e for e in restarted.events.get(CHANNEL) if e["type"] == "policy_check"]
    assert len(checks) == 2
