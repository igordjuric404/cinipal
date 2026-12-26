"""M02-09: who may approve a fix when a Slack button is clicked. Fake Slack client, no network."""

from unittest.mock import MagicMock

import pytest
from app import access
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore, investigations, proposals
from conftest import enable_fix_writes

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
