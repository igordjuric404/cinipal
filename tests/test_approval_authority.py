"""M04-07 approval authority: identity, run right, action-required rights."""

import json
from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.actor import ActorResult, ControlActorClient
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore, investigations, proposals
from app.store import audit as audit_store
from conftest import enable_fix_writes
from control.app import create_app
from control.policy.approval import (
    DENIAL_BOT,
    DENIAL_MISSING_ACTION_RIGHTS,
    DENIAL_NO_RUN_RIGHT,
    DENIAL_NOT_LINKED,
    can_approve,
    evaluate_approval,
    required_permissions_for_action,
)
from control.settings import Settings
from control.store import MemoryAuthStore, SlackIdentity
from tools.registry import (
    DEMO_CONNECTION_IDS,
    InMemoryToolRegistry,
    ToolKind,
    ToolSpec,
    seed_builtin_tools,
)

ORG = DEFAULT_ORG_ID
WRITE_PROPOSAL = {"action": "rebuild_price_cache", "kind": "write"}
READ_PROPOSAL = {"action": "cinipal-logs", "kind": "read"}


def person(*, role="member", permissions=("investigations.run",), **extra):
    return {
        "id": "user-1",
        "org_id": ORG,
        "status": "active",
        "role": role,
        "permissions": permissions,
        "kind": "person",
        **extra,
    }


@pytest.mark.parametrize(
    ("principal", "proposal", "allowed", "reason"),
    [
        (person(permissions=("investigations.run", "actions.policy")), WRITE_PROPOSAL, True, None),
        (person(), WRITE_PROPOSAL, False, DENIAL_MISSING_ACTION_RIGHTS),
        (person(), READ_PROPOSAL, True, None),
        (person(role="admin", permissions=("investigations.run", "actions.policy")), WRITE_PROPOSAL, True, None),
        (person(permissions=("actions.policy",)), WRITE_PROPOSAL, False, DENIAL_NO_RUN_RIGHT),
        (person(permissions=()), WRITE_PROPOSAL, False, DENIAL_NO_RUN_RIGHT),
        (person(is_bot=True, permissions=("investigations.run", "actions.policy")), WRITE_PROPOSAL, False, DENIAL_BOT),
        (person(kind="service_account", permissions=("investigations.run", "actions.policy")), WRITE_PROPOSAL, False, DENIAL_BOT),
        (person(mapped=False, permissions=("investigations.run", "actions.policy")), WRITE_PROPOSAL, False, DENIAL_NOT_LINKED),
        (person(org_id="00000000-0000-4000-8000-000000000002", permissions=("investigations.run", "actions.policy")),
         {**WRITE_PROPOSAL, "org_id": ORG}, False, DENIAL_NOT_LINKED),
        ({"role": "member", "permissions": ("investigations.run", "actions.policy")}, WRITE_PROPOSAL, False, DENIAL_NOT_LINKED),
        (person(status="disabled", permissions=("investigations.run", "actions.policy")), WRITE_PROPOSAL, False, DENIAL_NOT_LINKED),
    ],
)
def test_can_approve_truth_table(principal, proposal, allowed, reason):
    decision = evaluate_approval(principal, proposal)
    assert decision.allowed is allowed
    assert decision.reason == reason
    assert can_approve(principal, proposal) is allowed


def test_action_catalog_required_permissions_lookup_and_defaults():
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG)
    write = registry.find_by_name(ORG, DEMO_CONNECTION_IDS["orders-sync"], "rebuild_price_cache")
    read = registry.find_by_name(ORG, "eaccee82-7a71-56cc-834f-6668c51e1f11", "cinipal-logs")
    assert write is not None and read is not None
    assert write.required_permissions == ("actions.policy",)
    assert read.required_permissions == ("investigations.run",)

    custom = registry.register(ToolSpec(
        org_id=ORG,
        connection_id=DEMO_CONNECTION_IDS["orders-sync"],
        name="member_safe_write",
        kind=ToolKind.WRITE,
        metadata={"required_permissions": ["investigations.run"]},
    ))
    proposal = {
        "action": "member_safe_write",
        "tool_id": custom.id,
        "org_id": ORG,
        "connection_id": custom.connection_id,
    }
    assert required_permissions_for_action(proposal, registry) == ("investigations.run",)
    assert can_approve(person(), proposal, registry) is True

    assert required_permissions_for_action({"action": "unknown"}) == ("actions.policy",)
    assert required_permissions_for_action({"action": "x", "kind": "read"}) == ("investigations.run",)
    assert required_permissions_for_action(
        {"action": "x"}, {"x": {"required_permissions": ["actions.policy"]}},
    ) == ("actions.policy",)


def test_recorded_denial_leaves_memory_proposal_pending():
    store = MemoryStore(MemoryDatabase())
    inv = investigations.create_investigation(store, ORG, slack_channel_id="C1")
    proposals.create_proposal(
        store, ORG, proposal_id="p-denied", investigation_id=inv["id"], slack_channel_id="C1",
        slack_ts="1.2", action="rebuild_price_cache", target="orders-sync",
    )
    row = proposals.record_approval_denial(store, ORG, "p-denied", DENIAL_MISSING_ACTION_RIGHTS)
    assert row is not None
    assert row["state"] == "needs_approval"
    assert row["approval_denied_reason"] == DENIAL_MISSING_ACTION_RIGHTS
    with pytest.raises(ValueError):
        proposals.record_approval_denial(store, ORG, "p-denied", "policy_blocked")


class ClickSlack:
    def __init__(self, users):
        self.users = users
        self.ephemerals = []

    def users_info(self, *, user):
        return {"user": self.users[user]}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals.append(kwargs)
        return {"ok": True}

    def __getattr__(self, name):
        return MagicMock(return_value={"ts": "1.2"})


class ApprovalActorClient:
    def __init__(self, actors):
        self.actors = actors
        self.authorization_calls = []

    def authorize_approval(self, slack_user_id, *, proposal, slack_team_id="", is_bot=False, email=None):
        self.authorization_calls.append({"slack_user_id": slack_user_id, "proposal": proposal, "email": email})
        return self.actors[slack_user_id]

    def resolve(self, slack_user_id, *, slack_team_id="", is_bot=False, email=None):
        return self.actors[slack_user_id]


def _click_world(tmp_path, monkeypatch, actors):
    store = MemoryStore(MemoryDatabase())
    enable_fix_writes(store, ORG, "rebuild_price_cache")
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG)
    slack = ClickSlack({
        uid: {"id": uid, "team_id": "T1", "is_bot": False, "profile": {"email": f"{uid.lower()}@example.test"}}
        for uid in actors
    })
    flow = Flow(
        slack, "UBOT", "BBOT", EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=ORG),
        store=store, org_id=ORG, actor_client=ApprovalActorClient(actors), tool_registry=registry,
    )
    execute = MagicMock()
    monkeypatch.setattr(flow, "execute", execute)
    inv = investigations.create_investigation(store, ORG, slack_channel_id="C1")
    proposals.create_proposal(
        store, ORG, proposal_id="p1", investigation_id=inv["id"], slack_channel_id="C1",
        slack_ts="1.2", action="rebuild_price_cache", target="orders-sync",
    )
    return flow, slack, execute


def test_slack_click_member_missing_action_rights_is_recorded_and_does_not_run(tmp_path, monkeypatch):
    member = ActorResult(
        mapped=True, is_bot=False, user_id="user-member-1", org_id=ORG, role="member",
        permissions=("investigations.run",), can_approve=True,
    )
    flow, slack, execute = _click_world(tmp_path, monkeypatch, {"U_MEMBER": member})

    flow.on_click({"actions": [{"value": "p1"}], "user": {"id": "U_MEMBER"}, "team": {"id": "T1"}}, True)

    row = proposals.get_proposal(flow.store, ORG, "p1")
    assert row["state"] == "needs_approval"
    assert row["approval_denied_reason"] == DENIAL_MISSING_ACTION_RIGHTS
    assert row["approved_by_user_id"] is None
    execute.assert_not_called()
    assert len(slack.ephemerals) == 1
    assert slack.ephemerals[0]["user"] == "U_MEMBER"
    assert DENIAL_MISSING_ACTION_RIGHTS in slack.ephemerals[0]["text"]
    [call] = flow.actor_client.authorization_calls
    assert call["slack_user_id"] == "U_MEMBER"
    assert call["proposal"]["action"] == "rebuild_price_cache"
    assert call["proposal"]["org_id"] == ORG


def test_slack_click_without_run_right_is_recorded(tmp_path, monkeypatch):
    actor = ActorResult(
        mapped=True, is_bot=False, user_id="user-no-run", org_id=ORG, role="member",
        permissions=("actions.policy",), can_approve=True,
    )
    flow, slack, execute = _click_world(tmp_path, monkeypatch, {"U_NORUN": actor})

    flow.on_click({"actions": [{"value": "p1"}], "user": {"id": "U_NORUN"}, "team": {"id": "T1"}}, True)

    row = proposals.get_proposal(flow.store, ORG, "p1")
    assert row["state"] == "needs_approval"
    assert row["approval_denied_reason"] == DENIAL_NO_RUN_RIGHT
    execute.assert_not_called()
    assert DENIAL_NO_RUN_RIGHT in slack.ephemerals[0]["text"]


def test_slack_bot_click_is_recorded_as_bot(tmp_path, monkeypatch):
    bot = ActorResult(mapped=False, is_bot=True, reason="bot")
    flow, slack, execute = _click_world(tmp_path, monkeypatch, {"U_BOT": bot})
    slack.users["U_BOT"]["is_bot"] = True

    flow.on_click({"actions": [{"value": "p1"}], "user": {"id": "U_BOT"}, "team": {"id": "T1"}}, True)

    row = proposals.get_proposal(flow.store, ORG, "p1")
    assert row["state"] == "needs_approval"
    assert row["approval_denied_reason"] == DENIAL_BOT
    execute.assert_not_called()
    assert DENIAL_BOT in slack.ephemerals[0]["text"]


def test_slack_click_admin_approves_and_records_mapped_user_id(tmp_path, monkeypatch):
    admin = ActorResult(
        mapped=True, is_bot=False, user_id="user-admin-1", org_id=ORG, role="admin",
        permissions=("investigations.run", "actions.policy"), can_approve=True,
    )
    flow, slack, execute = _click_world(tmp_path, monkeypatch, {"U_ADMIN": admin})

    flow.on_click({"actions": [{"value": "p1"}], "user": {"id": "U_ADMIN"}, "team": {"id": "T1"}}, True)

    row = proposals.get_proposal(flow.store, ORG, "p1")
    assert row["state"] == "running"
    assert row["decided_by"] == "U_ADMIN"
    assert row["approved_by_user_id"] == "user-admin-1"
    assert row["approval_denied_reason"] is None
    execute.assert_called_once()
    assert slack.ephemerals == []
    approved_audit = audit_store.list_audit_events(flow.store, ORG, activity_type="action_approved")
    assert [row["approver_id"] for row in approved_audit] == ["user-admin-1"]


def test_connector_control_client_authorize_approval_maps_response():
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "mapped": True,
                "is_bot": False,
                "principal": {"user_id": "user-member-1", "org_id": ORG, "email": "member@example.test"},
                "role": "member",
                "permissions": ["investigations.run"],
                "can_approve": False,
                "allowed": False,
                "reason": DENIAL_MISSING_ACTION_RIGHTS,
                "required_permissions": ["actions.policy"],
                "missing_permissions": ["actions.policy"],
            }).encode()

    calls = []

    def opener(request, timeout):
        calls.append((request, timeout))
        return Response()

    client = ControlActorClient("http://control.test/", "svc-key", opener=opener)
    actor = client.authorize_approval(
        "U_MEMBER", slack_team_id="T1", email="member@example.test",
        proposal={"action": "rebuild_price_cache", "org_id": ORG},
    )

    [(request, _timeout)] = calls
    assert request.full_url == "http://control.test/api/v1/internal/approvals/authorize"
    assert request.get_header("Authorization") == "Bearer svc-key"
    payload = json.loads(request.data.decode())
    assert payload["slack_user_id"] == "U_MEMBER"
    assert payload["proposal"]["action"] == "rebuild_price_cache"
    assert actor.mapped is True
    assert actor.user_id == "user-member-1"
    assert actor.can_approve is False
    assert actor.reason == DENIAL_MISSING_ACTION_RIGHTS


def test_control_internal_authorize_uses_mapped_identity_and_action_catalog(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG)
    auth_store = MemoryAuthStore()
    member = auth_store.create_local_user(ORG, "member@example.test", "unused", role="member")
    admin = auth_store.create_local_user(ORG, "admin@example.test", "unused", role="admin")
    linked_at = datetime(2026, 12, 25, tzinfo=timezone.utc)
    for slack_id, user in (("U_MEMBER", member), ("U_ADMIN", admin)):
        auth_store.upsert_slack_identity(SlackIdentity(
            org_id=ORG, slack_team_id="T1", slack_user_id=slack_id, user_id=user.id,
            linked_by="explicit_link", linked_at=linked_at,
        ))
    settings = Settings(
        public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path,
        connector_service_key="svc-key",
    )
    client = TestClient(create_app(settings, auth_store, ORG, tool_registry=registry))
    tool = registry.find_by_name(ORG, DEMO_CONNECTION_IDS["orders-sync"], "rebuild_price_cache")
    proposal = {
        "action": "rebuild_price_cache", "tool_id": tool.id, "org_id": ORG,
        "connection_id": tool.connection_id,
    }
    headers = {"Authorization": "Bearer svc-key"}

    member_resp = client.post("/api/v1/internal/approvals/authorize", headers=headers, json={
        "slack_user_id": "U_MEMBER", "slack_team_id": "T1", "proposal": proposal,
    })
    assert member_resp.status_code == 200
    member_body = member_resp.json()
    assert member_body["mapped"] is True
    assert member_body["allowed"] is False
    assert member_body["reason"] == DENIAL_MISSING_ACTION_RIGHTS
    assert member_body["missing_permissions"] == ["actions.policy"]

    admin_resp = client.post("/api/v1/internal/approvals/authorize", headers=headers, json={
        "slack_user_id": "U_ADMIN", "slack_team_id": "T1", "proposal": proposal,
    })
    assert admin_resp.status_code == 200
    admin_body = admin_resp.json()
    assert admin_body["allowed"] is True
    assert admin_body["approval"]["user_id"] == admin.id
    assert admin_body["principal"]["user_id"] == admin.id

    bot_resp = client.post("/api/v1/internal/approvals/authorize", headers=headers, json={
        "slack_user_id": "U_BOT", "slack_team_id": "T1", "is_bot": True, "proposal": proposal,
    })
    assert bot_resp.status_code == 200
    assert bot_resp.json()["reason"] == DENIAL_BOT
    assert client.post(
        "/api/v1/internal/approvals/authorize",
        json={"slack_user_id": "U_ADMIN", "slack_team_id": "T1", "proposal": proposal},
    ).status_code == 401


def test_migration_0407_adds_denial_reason_and_catalog_rights_columns():
    sql = open("db/migrations/0407_approval_authority.sql", encoding="utf-8").read().lower()
    assert "approval_denied_reason" in sql
    assert "approved_by_user_id" in sql
    assert "alter table tools" in sql and "metadata jsonb" in sql
    for reason in (DENIAL_NOT_LINKED, DENIAL_BOT, DENIAL_NO_RUN_RIGHT, DENIAL_MISSING_ACTION_RIGHTS):
        assert reason in sql
