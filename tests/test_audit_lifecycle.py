from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from app.actions import APPROVAL_TTL
from app.eventlog import EventLog
from app.flow import Flow
from app.outbound import OutboundClient
from app.policy import policy_store_for_store
from app.store import DEFAULT_ORG_ID, MemoryStore, investigations, proposals
from app.store.audit import list_audit_events
from conftest import enable_fix_writes
from test_outbound_audit import FakeResponse
from tools.policy_resolve import TaskOverride
from tools.registry import ToolPermission

ORG = DEFAULT_ORG_ID
CHANNEL = "C_LIFECYCLE"
TOOL = "rebuild_price_cache"
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def action(approvers):
    store = MemoryStore()
    enable_fix_writes(store, ORG, TOOL)
    clock = MagicMock(return_value=NOW)
    slack = MagicMock()
    slack.chat_postMessage.return_value = {"ts": "1.2"}
    slack.users_info.return_value = {"user": {"is_bot": False, "real_name": "Approver"}}
    flow = Flow(slack, "UBOT", "BBOT", EventLog(store=store), store=store, clock=clock)
    flow.agent_turn = MagicMock(return_value={"result": {"recovered": True}})
    flow._wait_for_alert_stopped = MagicMock(return_value=False)
    inv = investigations.create_investigation(store, ORG, slack_channel_id=CHANNEL)
    pid = flow._run_propose_fix_step(
        CHANNEL, inv["id"], {"fix": {"action": TOOL, "target": "orders-sync", "params": {}}},
        "1.1", {"ok": True, "session_id": "session", "turn_id": "turn"}, {},
    )["proposal_id"]
    return flow, pid, clock


def lifecycle(flow, pid):
    return [row for row in list_audit_events(flow.store, ORG, action_id=pid) if row["category"] == "action"]


def decide(flow, pid, approve=True):
    flow.on_click({"actions": [{"value": pid}], "user": {"id": "U1"}}, approve=approve)


@pytest.mark.parametrize(("response", "outcome", "status"), [
    (FakeResponse(200, b'{"result":"applied"}'), "applied", 200),
    (FakeResponse(409, b'{"outcome":"not_applied"}'), "not_applied", 409),
    (TimeoutError("response timed out"), "unknown", None),
])
def test_lifecycle_orders_approval_and_start_before_http(action, response, outcome, status):
    flow, pid, clock = action
    # Run the approval transition after the request timestamp.
    clock.return_value += timedelta(seconds=1)
    calls = []

    def transport(request, *, timeout):
        calls.append((request, flow.events.get(CHANNEL)))
        if isinstance(response, Exception):
            raise response
        return response

    flow.outbound = OutboundClient(flow.store, ORG, transport=transport)
    decide(flow, pid)

    [(request, before_http)] = calls
    assert [(event["type"], event["data"]["action_id"]) for event in before_http
            if event["type"] in ("fix_proposed", "fix_approved", "action_started", "fix_executed")] == [
        ("fix_proposed", pid), ("fix_approved", pid), ("action_started", pid),
    ]
    assert request.get_header("X-proposal-id") == pid

    rows = lifecycle(flow, pid)
    by_type = {row["activity_type"]: row for row in rows}
    terminal = "action_result" if outcome == "applied" else "action_failed"
    assert list(by_type) == ["action_requested", "action_approved", "action_started", terminal]
    assert len(rows) == 4 and {row["action_id"] for row in rows} == {pid}
    assert by_type[terminal]["outcome"] == outcome
    start = by_type["action_started"]
    assert (start["tool"], start["permission"], start["credential_used"]) == (
        TOOL, "needs_approval", "orders_sync_internal",
    )
    events = flow.events.get(CHANNEL)
    [legacy] = [event["data"] for event in events if event["type"] == "fix_executed"]
    assert (legacy["proposal_id"], legacy["action_id"], legacy["action"], legacy["target"],
            legacy["http_status"], legacy["outcome"]) == (pid, pid, TOOL, "orders-sync", status, outcome)
    assert [e["data"]["outcome"] for e in events if e["type"] == "action_failed"] == (
        [] if outcome == "applied" else [outcome]
    )


@pytest.mark.parametrize(("approve", "state", "event_type"), [
    (True, "expired", "action_expired"),
    (False, "rejected", "action_rejected"),
])
def test_closed_requests_never_start(action, approve, state, event_type):
    flow, pid, clock = action
    flow.outbound = MagicMock()
    if state == "expired":
        clock.return_value += timedelta(seconds=APPROVAL_TTL + 1)
        flow.expire_approvals()
        flow.expire_approvals()
    decide(flow, pid, approve=approve)

    flow.outbound.request.assert_not_called()
    assert proposals.get_proposal(flow.store, ORG, pid)["state"] == state
    assert [row["activity_type"] for row in lifecycle(flow, pid)] == ["action_requested", event_type]
    if state == "rejected":
        [legacy] = [e for e in flow.events.get(CHANNEL) if e["type"] == "fix_denied"]
        assert legacy["data"]["action_id"] == pid


def test_permission_saves_emit_only_changed_tools(action):
    flow, pid, _ = action
    request = proposals.get_proposal(flow.store, ORG, pid)
    tool = flow.tool_registry.get(request["tool_id"], org_id=ORG)
    policy = policy_store_for_store(flow.store)
    assert list_audit_events(flow.store, ORG, activity_type="tool_permissions_updated") == []

    for permission in ("blocked", "blocked", "needs_approval"):
        policy.set_policy(ORG, TOOL, permission, set_by="U1")
    for permission in (ToolPermission.BLOCKED, ToolPermission.BLOCKED, ToolPermission.NEEDS_APPROVAL):
        flow.tool_overrides.put(tool, CHANNEL, TaskOverride(permission, "U2", "admin"))
    with pytest.raises(ValueError):
        policy.set_policy(ORG, TOOL, "unsupported", set_by="U1")
    rows = list_audit_events(flow.store, ORG, activity_type="tool_permissions_updated")
    assert len(rows) == 4
    for scope, actor, task in (("organization", "U1", None), ("task", "U2", CHANNEL)):
        changes = [row for row in rows if row["payload"]["scope"] == scope]
        assert {(row["payload"]["from"], row["payload"]["to"]) for row in changes} == (
            {("needs_approval", "blocked"), ("blocked", "needs_approval")} if task is None else
            {(None, "blocked"), ("blocked", "needs_approval")}
        )
        assert {(row["tool"], row["actor_id"], row["task_id"]) for row in changes} == {(TOOL, actor, task)}
        assert all(datetime.fromisoformat(row["time"]).tzinfo is not None for row in changes)
