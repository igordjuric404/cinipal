from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from app.eventlog import EventLog
from app.flow import Flow
from app.main import build
from app.rules import match_channel_pattern
from app.store import DEFAULT_ORG_ID, MemoryStore, create_org
from app.store import intake as store_intake


@pytest.mark.parametrize(("pattern", "name", "matches"), [
    ("inc-*", "inc-0042-x", True),
    ("inc-*", "inc-", True),
    ("inc-?", "inc-7", True),
    ("inc-?", "inc-42", False),
    ("inc-*", "not-inc-42", False),
    ("inc-*", "INC-42", False),
    ("ops", "ops", True),
    ("ops", "ops-extra", False),
    ("ops", "ops\n", False),
    ("ops.[1]+", "ops.[1]+", True),
    ("ops.[1]+", "opsa11", False),
])
def test_match_channel_pattern(pattern, name, matches):
    assert match_channel_pattern(pattern, name) is matches


@pytest.fixture
def flow():
    store = MemoryStore()
    result = Flow(Mock(), "UBOT", "BBOT", EventLog(store=store), store=store)
    result.start = Mock()
    return result


def create_rule(store, *, pattern="ops-*", channel_type="alert", action="investigate", auto_deploy=True):
    return store_intake.create_intake_rule(
        store, DEFAULT_ORG_ID, pattern=pattern, channel_type=channel_type, action=action, auto_deploy=auto_deploy,
    )


@pytest.mark.parametrize(("channel_type", "action", "auto_deploy", "target"), [
    ("alert", "investigate", True, "run_triage"),
    ("alert", "none", True, "join"),
    ("change_event", "investigate", True, "join"),
    ("general", "investigate", True, "join"),
    ("alert", "investigate", False, None),
])
def test_channel_created_dispatches_only_auto_deploy_rules(flow, channel_type, action, auto_deploy, target):
    create_rule(flow.store, channel_type=channel_type, action=action, auto_deploy=auto_deploy)
    flow.on_channel_created({"id": "COPS", "name": "ops-123"})
    if target == "run_triage":
        flow.start.assert_called_once_with(flow.run_triage_incident, "COPS", "ops-123")
    elif target == "join":
        flow.start.assert_called_once_with(flow.join, "COPS")
    else:
        flow.start.assert_not_called()


def test_default_prefix_regression(flow):
    flow.on_channel_created({"id": "CINC", "name": "inc-42"})
    flow.start.assert_called_once_with(flow.run_incident, "CINC", "inc-42")
    flow.start.reset_mock()
    flow.on_channel_created({"id": "CPREFLIGHT", "name": "inc-preflight-test"})
    flow.start.assert_called_once_with(flow.run_preflight, "CPREFLIGHT", "inc-preflight-test")


def test_custom_rules_replace_implicit_prefix_and_manual_rule_does_not_auto_deploy(flow):
    create_rule(flow.store, pattern="inc-?", auto_deploy=False)
    flow.on_channel_created({"id": "CINC", "name": "inc-7"})
    flow.on_channel_created({"id": "COTHER", "name": "inc-42"})
    flow.start.assert_not_called()


def test_store_failure_uses_default(flow, monkeypatch):
    lookup = Mock(side_effect=RuntimeError("unavailable"))
    monkeypatch.setattr(store_intake, "list_intake_rules", lookup)
    flow.on_channel_created({"id": "CINC", "name": "inc-42"})
    flow.start.assert_called_once_with(flow.run_incident, "CINC", "inc-42")


@pytest.mark.parametrize("auto_deploy", [False, True])
def test_bot_invite_investigates_once_without_joining_again(flow, auto_deploy):
    create_rule(flow.store, auto_deploy=auto_deploy)
    if not auto_deploy:
        flow.on_channel_created({"id": "COPS", "name": "ops-123"})
        flow.start.assert_not_called()
    flow.client.conversations_info.return_value = {"channel": {"name": "ops-123"}}
    event = {"channel": "COPS", "user": "UBOT"}
    flow.on_member_joined_channel(event)
    flow.on_member_joined_channel(event)
    flow.on_channel_created({"id": "COPS", "name": "ops-123"})
    flow.start.assert_called_once_with(flow.run_triage_incident, "COPS", "ops-123", True)


def test_auto_deploy_deduplicates_bot_join_event(flow):
    create_rule(flow.store)
    flow.on_channel_created({"id": "COPS", "name": "ops-123"})
    flow.on_member_joined_channel({"channel": "COPS", "user": "UBOT"})
    flow.start.assert_called_once_with(flow.run_triage_incident, "COPS", "ops-123")


@pytest.mark.parametrize(("user", "channel_type", "action", "name"), [
    ("UOTHER", "alert", "investigate", "ops-123"),
    ("UBOT", "alert", "none", "ops-123"),
    ("UBOT", "change_event", "investigate", "ops-123"),
    ("UBOT", "general", "investigate", "ops-123"),
    ("UBOT", "alert", "investigate", "other"),
])
def test_invites_that_do_not_investigate(flow, user, channel_type, action, name):
    create_rule(flow.store, channel_type=channel_type, action=action)
    flow.client.conversations_info.return_value = {"channel": {"name": name}}
    flow.on_member_joined_channel({})
    flow.on_member_joined_channel({"channel": "COPS", "user": user})
    flow.start.assert_not_called()
    if user != "UBOT":
        flow.client.conversations_info.assert_not_called()


def test_invite_preflight_does_not_rejoin(flow, monkeypatch):
    flow.client.conversations_info.return_value = {"channel": {"name": "inc-preflight-test"}}
    monkeypatch.setattr(flow, "post", Mock(return_value="1.0"))
    flow.start.side_effect = lambda target, *args: target(*args)
    flow.on_member_joined_channel({"channel": "CPREFLIGHT", "user": "UBOT"})
    flow.client.conversations_join.assert_not_called()
    assert any(event["type"] == "preflight_posted" for event in flow.events.get("CPREFLIGHT"))


def test_rule_storage_is_org_scoped(flow):
    store = flow.store
    other = create_org(store, "Other")["id"]
    rule = create_rule(store)
    assert store_intake.list_intake_rules(store, DEFAULT_ORG_ID) == [rule]
    assert store_intake.list_intake_rules(store, other) == []
    with pytest.raises(ValueError):
        create_rule(store, channel_type="unknown")
    assert not store_intake.delete_intake_rule(store, other, rule["id"])
    assert store_intake.delete_intake_rule(store, DEFAULT_ORG_ID, rule["id"])
    assert store_intake.list_intake_rules(store, DEFAULT_ORG_ID) == []


def test_join_token_is_returned_only_at_creation_and_can_be_revoked(flow):
    store = flow.store
    other = create_org(store, "Other")["id"]
    assert store_intake.list_join_tokens(store, DEFAULT_ORG_ID) == []
    created = store_intake.create_join_token(store, DEFAULT_ORG_ID, label="Incident tool")
    token = created.pop("token")
    assert store_intake.list_join_tokens(store, DEFAULT_ORG_ID) == [created]
    assert "token" not in store.db.intake_join_tokens[created["id"]]
    assert token not in store.db.intake_join_tokens[created["id"]].values()
    assert store_intake.verify_join_token(store, DEFAULT_ORG_ID, token)
    assert not store_intake.verify_join_token(store, other, token)
    assert not store_intake.revoke_join_token(store, other, created["id"])
    assert store_intake.revoke_join_token(store, DEFAULT_ORG_ID, created["id"])
    assert not store_intake.verify_join_token(store, DEFAULT_ORG_ID, token)


@pytest.fixture
def webhook(monkeypatch):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-unit-test")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-unit-test")
    monkeypatch.setattr(WebClient, "auth_test", lambda self, **kwargs: {"ok": True, "user_id": "UBOT"})
    join = Mock(return_value={"ok": True})
    monkeypatch.setattr(WebClient, "conversations_join", join)
    store = MemoryStore()
    _, api, _ = build({"user_id": "UBOT"}, store=store)
    token = store_intake.create_join_token(store, DEFAULT_ORG_ID)["token"]
    return TestClient(api), token, join, EventLog(store=store)


def test_webhook_requires_valid_bearer_before_json_validation(webhook):
    client, token, join, _ = webhook
    for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": f"Basic {token}"}):
        assert client.post("/hooks/channel-join", headers=headers, content="invalid").status_code == 401
    join.assert_not_called()


def test_webhook_rejects_invalid_payloads(webhook):
    client, token, join, _ = webhook
    headers = {"Authorization": f"Bearer {token}"}
    for body in (
        {"channelId": "COPS", "channelType": "general"}, {"channelType": "incident"},
        {"channelId": " ", "channelType": "incident"}, {"channelId": 42, "channelType": "incident"}, [],
    ):
        assert client.post("/hooks/channel-join", headers=headers, json=body).status_code == 400
    assert client.post("/hooks/channel-join", headers=headers, content="{").status_code == 400
    join.assert_not_called()


def test_webhook_joins_and_records_channel_seen(webhook):
    client, token, join, events = webhook
    payload = {"channelId": "COPS", "channelType": "incident"}
    response = client.post("/hooks/channel-join", headers={"Authorization": f"Bearer {token}"}, json=payload)
    assert response.status_code == 200
    assert response.json() == {"ok": True, **payload}
    join.assert_called_once_with(channel="COPS")
    seen = [event["data"] for event in events.get("COPS") if event["type"] == "channel_seen"]
    assert seen == [{"channel_id": "COPS", "channel_type": "incident", "source": "channel_join_webhook"}]


def test_webhook_does_not_record_join_on_slack_failure(webhook):
    client, token, join, events = webhook
    join.side_effect = SlackApiError("Cannot join", {"error": "channel_not_found"})
    response = client.post(
        "/hooks/channel-join", headers={"Authorization": f"Bearer {token}"},
        json={"channelId": "COPS", "channelType": "incident"},
    )
    assert response.status_code == 502
    assert events.get("COPS") == []
