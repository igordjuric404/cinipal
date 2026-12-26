"""M02-09: who may approve a fix when a Slack button is clicked. Fake Slack client, no network."""

from unittest.mock import MagicMock

import pytest
from app import access, messages
from app.eventlog import EventLog
from app.flow import Flow
from app.main import build
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore, audit, events, investigations, proposals
from conftest import enable_fix_writes
from slack_bolt.request import BoltRequest
from slack_sdk import WebClient
from slack_sdk.web import SlackResponse

APPROVER = "U_APPROVER"


class FakeSlack:
    def __init__(self):
        self.ephemerals = []

    def users_info(self, *, user):
        return {"user": {"id": user, "name": user.lower(), "is_bot": user.startswith("B")}}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals.append(kwargs)

    def __getattr__(self, name):
        return MagicMock(return_value={"ts": "1.2"})


@pytest.fixture
def clicked(tmp_path, monkeypatch):
    monkeypatch.setenv(access.ADMIN_ENV_VAR, f"{APPROVER},B_LISTED")
    store = MemoryStore(MemoryDatabase())
    enable_fix_writes(store)
    events = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=DEFAULT_ORG_ID)
    slack = FakeSlack()
    flow = Flow(slack, "UBOT", "BBOT", events, store=store, org_id=DEFAULT_ORG_ID)
    executed = []
    monkeypatch.setattr(flow, "execute", lambda *args: executed.append(args))
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C1")
    proposals.create_proposal(store, DEFAULT_ORG_ID, proposal_id="p1", investigation_id=inv["id"],
                              slack_channel_id="C1", slack_ts="1.1", action="rebuild_price_cache",
                              target="orders-sync", params={})

    def click(user, approve=True):
        flow.on_click({"actions": [{"value": "p1"}], "user": {"id": user}}, approve)
        return proposals.get_proposal(store, DEFAULT_ORG_ID, "p1")

    return click, slack, events, executed


@pytest.mark.parametrize("approve", [True, False])
def test_user_without_the_approval_right_is_refused_and_nothing_runs(clicked, approve):
    click, slack, _events, executed = clicked
    row = click("U_OTHER", approve)
    assert row["state"] == "needs_approval"
    assert executed == []
    assert "do not have the approval right" in slack.ephemerals[0]["text"]


def test_nobody_can_approve_when_no_approver_is_set(clicked, monkeypatch):
    click, _slack, _events, executed = clicked
    monkeypatch.delenv(access.ADMIN_ENV_VAR)
    assert click(APPROVER)["state"] == "needs_approval"
    assert executed == []


def test_approver_approves_and_is_recorded(clicked):
    click, slack, events, executed = clicked
    row = click(APPROVER)
    assert (row["state"], row["decided_by"]) == ("running", APPROVER)
    assert len(executed) == 1
    approved = [e for e in events.get("C1") if e["type"] == "fix_approved"]
    assert approved[0]["data"]["user_id"] == APPROVER
    assert approved[0]["data"]["approver"] == APPROVER
    assert approved[0]["data"]["proposing_agent"] == "Cinipal"
    assert slack.ephemerals == []


@pytest.mark.parametrize("bot", ["B_LISTED", "USLACKBOT"])
def test_a_bot_cannot_approve_even_if_listed(clicked, bot):
    click, _slack, _events, executed = clicked
    assert click(bot)["state"] == "needs_approval"
    assert executed == []


def test_root_cause_confirmation_dispatch_records_actor_without_touching_fix(monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-unit-test")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-unit-test")
    def auth_test(self, **_kwargs):
        return SlackResponse(client=self, http_verb="POST", api_url="https://slack.com/api/auth.test",
                             req_args={}, data={"ok": True, "user_id": "UBOT", "team_id": "T1"},
                             headers={}, status_code=200)

    monkeypatch.setattr(WebClient, "auth_test", auth_test)
    monkeypatch.setattr(Flow, "start", lambda _flow, target, *args: target(*args))
    approval = MagicMock()
    execute = MagicMock()
    monkeypatch.setattr(Flow, "on_click", approval)
    monkeypatch.setattr(Flow, "execute", execute)
    store = MemoryStore()
    inv = investigations.create_investigation(store, DEFAULT_ORG_ID, slack_channel_id="C1")
    proposals.create_proposal(store, DEFAULT_ORG_ID, proposal_id="p1", investigation_id=inv["id"],
                              slack_channel_id="C1", slack_ts="1.1", action="rebuild_price_cache",
                              target="orders-sync", params={})
    handler, _, _ = build({"user_id": "UBOT", "bot_id": "BBOT"}, store=store)

    def click(channel, value):
        return handler.app.dispatch(BoltRequest(mode="socket_mode", body={
            "type": "block_actions", "channel": {"id": channel}, "user": {"id": "U1"}, "team": {"id": "T1"},
            "actions": [{"type": "button", "action_id": messages.CONFIRM_ROOT_CAUSE_ACTION, "value": value}],
        }))

    assert click("C2", inv["id"]).status == 200
    assert click("C1", "not-an-investigation-id").status == 200
    assert click("C1", inv["id"]).status == 200
    rows = events.list_events(store, DEFAULT_ORG_ID, event_type="root_cause_confirmed")
    assert [(row["investigation_id"], row["incident_id"], row["data"]) for row in rows] == [
        (inv["id"], "C1", {"user_id": "U1"}),
    ]
    recorded = audit.list_audit_events(store, DEFAULT_ORG_ID, activity_type="root_cause_confirmed")
    assert [(row["actor_type"], row["actor_id"]) for row in recorded] == [("user", "U1")]
    assert proposals.get_proposal(store, DEFAULT_ORG_ID, "p1")["state"] == "needs_approval"
    approval.assert_not_called()
    execute.assert_not_called()
