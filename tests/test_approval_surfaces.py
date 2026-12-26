"""Approval decisions converge on one row regardless of the surface."""

from unittest.mock import MagicMock

import pytest

from app import approvals
from app.actor import ActorResult
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore, investigations, proposals
from conftest import enable_fix_writes
from app.store import audit as audit_store
from connectors.demo import DEMO_CONNECTION_IDS
from connectors.store import InMemoryConnectionStore

ORG = DEFAULT_ORG_ID
WEB_USER = "b52eb046-ad7a-47f6-aef9-b672fb4f5225"


@pytest.fixture
def world(tmp_path, monkeypatch, approvers):
    store = MemoryStore(MemoryDatabase())
    enable_fix_writes(store)
    client = MagicMock()
    client.users_info.side_effect = lambda *, user: {"user": {"id": user, "is_bot": user == "B1"}}
    flow = Flow(client, "U_BOT", "B_BOT", EventLog(str(tmp_path / "events"), store=store, org_id=ORG),
                store=store, org_id=ORG)
    execute = MagicMock()
    monkeypatch.setattr(flow, "execute", execute)
    inv = investigations.create_investigation(store, ORG, slack_channel_id="C1")
    proposals.create_proposal(store, ORG, proposal_id="p1", investigation_id=inv["id"],
                              slack_channel_id="C1", slack_ts="1.2", action="rebuild_price_cache",
                              target="orders-sync", reason="Prices are stale")
    return flow, execute


def slack_click(flow: Flow, approve: bool, user_id: str = "U_APPROVER") -> None:
    flow.on_click({"actions": [{"value": "p1"}], "user": {"id": user_id}}, approve)


def web_actor(*, bot: bool = False) -> approvals.Actor:
    return approvals.Actor(WEB_USER, ActorResult(
        mapped=True, is_bot=bot, user_id=WEB_USER, org_id=ORG, role="member", can_approve=True,
    ))


@pytest.mark.parametrize("source", ["slack", "web"])
@pytest.mark.parametrize("approve", [True, False])
def test_first_decision_wins_across_surfaces(world, source, approve):
    flow, execute = world
    decide = approvals.approve if approve else approvals.reject
    opposite = approvals.reject if approve else approvals.approve
    state = "approved" if approve else "rejected"
    if source == "slack":
        slack_click(flow, approve)
        dupe = opposite("p1", web_actor(), "web", flow=flow)
        assert dupe.state == "decided" and "already been decided" in dupe.message
        user_id = "U_APPROVER"
    else:
        assert decide("p1", web_actor(), "web", flow=flow).state == state
        slack_click(flow, not approve)
        assert "already been decided" in flow.client.chat_postEphemeral.call_args.kwargs["text"]
        user_id = WEB_USER
    row = proposals.get_proposal(flow.store, ORG, "p1")
    assert (row["state"], row["decided_by"]) == ("running" if approve else state, user_id)
    assert execute.call_count == int(approve)
    event_type = "fix_approved" if approve else "approval_rejected"
    events = [event for event in flow.events.get("C1") if event["type"] == event_type]
    assert len(events) == 1
    assert events[0]["data"]["click_source"] == source
    if not approve:
        audit = audit_store.list_audit_events(flow.store, ORG, activity_type="action_rejected")
        assert [(event["action_id"], event["approver_id"], event["actor_surface"], event["outcome"])
                for event in audit] == [("p1", user_id, source, "not_applied")]


def test_bots_and_missing_requests_do_not_run(world):
    flow, execute = world
    slack_click(flow, True, "B1")
    assert approvals.reject("p1", web_actor(bot=True), "web", flow=flow).state == "refused"
    assert approvals.approve("missing", web_actor(), "web", flow=flow).state == "not_found"
    assert proposals.get_proposal(flow.store, ORG, "p1")["state"] == "needs_approval"
    execute.assert_not_called()


@pytest.mark.parametrize("source", ["slack", "web"])
def test_read_only_connection_refuses_approval_across_surfaces(world, source):
    flow, execute = world
    flow.connection_store = InMemoryConnectionStore()
    flow.connection_store.create_connection(
        ORG, "orders-sync", "orders-sync", (), {},
        connection_id=DEMO_CONNECTION_IDS["orders-sync"], access_level="read_only",
    )
    if source == "slack":
        slack_click(flow, True)
    else:
        assert approvals.approve("p1", web_actor(), "web", flow=flow).state == "refused"

    assert proposals.get_proposal(flow.store, ORG, "p1")["state"] == "needs_approval"
    execute.assert_not_called()
    [refusal] = [event["data"] for event in flow.events.get("C1") if event["type"] == "write_refused"]
    assert refusal["proposal_id"] == "p1"
    assert refusal["reason"] == "connection_write_disabled"


def test_surface_contract_has_no_transport_dependency(world):
    flow, execute = world

    class FakeSurface:
        def render_card(self, request: dict) -> str:
            return request["reason"]

        def handle_click(self, source: str, actor: approvals.Actor, action: str) -> approvals.Decision:
            assert action == "reject"
            return approvals.reject("p1", actor, source, flow=flow)

    surface: approvals.Surface = FakeSurface()
    assert surface.render_card(proposals.get_proposal(flow.store, ORG, "p1")) == "Prices are stale"
    assert surface.handle_click("teams-test", web_actor(), "reject").state == "rejected"
    execute.assert_not_called()
