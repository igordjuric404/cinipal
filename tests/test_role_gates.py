"""Unit tests for M12-02: role gates, trigger admin guard, policy strictness, and Slack click/mention gates."""

from dataclasses import replace

import pytest
from app.actor import ActorResult, SeededActorClient, actor_client_from_env
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryDatabase, MemoryStore, investigations, proposals
from conftest import enable_fix_writes
from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.testclient import TestClient
from pydantic import BaseModel

from api.errors import ApiError, ErrorCode
from control.app import create_app
from control.auth import Principal
from control.authz import (
    check_route_permissions,
    is_less_strict,
    require,
    require_role,
    require_strictness_change,
)
from control.passwords import hash_password
from control.settings import Settings
from control.store import MemoryAuthStore, User


class _PolicyEditBody(BaseModel):
    old_level: str
    new_level: str


def _build_fixture_router() -> APIRouter:
    """Fixture trigger (M05-03 soft link) and task/policy strictness (M15-05 soft link) routes."""
    router = APIRouter()

    @router.post("/api/v1/triggers", dependencies=[Depends(require("triggers.manage"))])
    def register_trigger():
        return {"ok": True, "action": "register"}

    @router.get("/api/v1/triggers", dependencies=[Depends(require("triggers.manage"))])
    def list_triggers():
        return {"items": []}

    @router.delete("/api/v1/triggers/{trigger_id}", dependencies=[Depends(require("triggers.manage"))])
    def delete_trigger(trigger_id: str):
        return {"deleted": trigger_id}

    @router.patch("/api/v1/tasks/{task_id}/policy")
    def edit_task_policy(task_id: str, body: _PolicyEditBody, request: Request):
        principal = getattr(request.state, "principal", None)
        require_strictness_change(principal, body.old_level, body.new_level)
        return {"task_id": task_id, "level": body.new_level}

    return router


class _ControlWorld:
    def __init__(self, tmp_path):
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.store = MemoryAuthStore()
        self.store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
        self.settings = Settings(
            public_url="http://localhost:3100",
            dev_insecure_cookies=True,
            web_dist=tmp_path,
        )
        self.app = create_app(
            self.settings,
            self.store,
            DEFAULT_ORG_ID,
            routers=[_build_fixture_router()],
        )
        assert check_route_permissions(self.app) == []
        self.admin = self.store.create_local_user(
            DEFAULT_ORG_ID, "admin@example.test", hash_password("admin-pass-1234"), role="admin"
        )
        self.member = self.store.create_local_user(
            DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"), role="member"
        )

    def client_for(self, role: str) -> TestClient:
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        if role == "unknown":
            return client
        email, password = (
            ("admin@example.test", "admin-pass-1234")
            if role == "admin"
            else ("member@example.test", "member-pass-1234")
        )
        assert client.get("/auth/providers").status_code == 200
        csrf = client.cookies.get("cinipal_csrf", "")
        resp = client.post(
            "/auth/local/login",
            json={"email": email, "password": password},
            headers={"X-CSRF-Token": csrf},
        )
        assert resp.status_code == 200
        return client


@pytest.mark.parametrize(
    ("actor", "method", "path", "body", "expected_status"),
    [
        # Trigger register (REQ-WF-117): Admin only
        ("admin", "POST", "/api/v1/triggers", {}, 200),
        ("member", "POST", "/api/v1/triggers", {}, 403),
        ("unknown", "POST", "/api/v1/triggers", {}, 401),
        # Trigger view (REQ-WF-117): Admin only
        ("admin", "GET", "/api/v1/triggers", None, 200),
        ("member", "GET", "/api/v1/triggers", None, 403),
        ("unknown", "GET", "/api/v1/triggers", None, 401),
        # Trigger delete (REQ-WF-117): Admin only
        ("admin", "DELETE", "/api/v1/triggers/trig-1", None, 200),
        ("member", "DELETE", "/api/v1/triggers/trig-1", None, 403),
        ("unknown", "DELETE", "/api/v1/triggers/trig-1", None, 401),
        # Less strict task/policy edit (REQ-WF-081): Admin only
        ("admin", "PATCH", "/api/v1/tasks/t1/policy", {"old_level": "blocked", "new_level": "needs_approval"}, 200),
        ("member", "PATCH", "/api/v1/tasks/t1/policy", {"old_level": "blocked", "new_level": "needs_approval"}, 403),
        ("unknown", "PATCH", "/api/v1/tasks/t1/policy", {"old_level": "blocked", "new_level": "needs_approval"}, 401),
        ("admin", "PATCH", "/api/v1/tasks/t1/policy", {"old_level": "needs_approval", "new_level": "always_allow"}, 200),
        ("member", "PATCH", "/api/v1/tasks/t1/policy", {"old_level": "needs_approval", "new_level": "always_allow"}, 403),
        # Stricter or unchanged task/policy edit (REQ-WF-081): Admin and Member allowed
        ("admin", "PATCH", "/api/v1/tasks/t1/policy", {"old_level": "always_allow", "new_level": "needs_approval"}, 200),
        ("member", "PATCH", "/api/v1/tasks/t1/policy", {"old_level": "always_allow", "new_level": "needs_approval"}, 200),
        ("unknown", "PATCH", "/api/v1/tasks/t1/policy", {"old_level": "always_allow", "new_level": "needs_approval"}, 401),
        ("member", "PATCH", "/api/v1/tasks/t1/policy", {"old_level": "needs_approval", "new_level": "needs_approval"}, 200),
        ("member", "PATCH", "/api/v1/tasks/t1/policy", {"old_level": "needs_approval", "new_level": "blocked"}, 200),
    ],
)
def test_role_matrix_against_triggers_and_policy_edits(tmp_path, actor, method, path, body, expected_status):
    world = _ControlWorld(tmp_path)
    client = world.client_for(actor)
    headers = {}
    csrf = client.cookies.get("cinipal_csrf", "")
    if csrf and method != "GET":
        headers["X-CSRF-Token"] = csrf
    resp = client.request(method, path, json=body, headers=headers)
    assert resp.status_code == expected_status
    if expected_status == 403:
        assert resp.json()["error"]["code"] == "permission_denied"
    elif expected_status == 401:
        assert resp.json()["error"]["code"] == "unauthenticated"


def test_write_settings_api_requires_admin_and_applies_org_scoped_changes(tmp_path):
    world = _ControlWorld(tmp_path)
    world.app.state.audit_store = MemoryStore()
    base = "/api/v1/actions/write-settings"
    action = "rebuild_price_cache"
    conn = world.app.state.alert_store.create_connection(DEFAULT_ORG_ID, name="Alert feed", token_hash="test")
    params = {"action": action, "alert_connection_id": conn.id}

    member = world.client_for("member")
    assert member.get(base, params=params).status_code == 403
    member_headers = {"X-CSRF-Token": member.cookies["cinipal_csrf"]}
    assert member.put(f"{base}/org", json={"enabled": True}, headers=member_headers).status_code == 403

    admin = world.client_for("admin")
    headers = {"X-CSRF-Token": admin.cookies["cinipal_csrf"]}
    assert admin.get(base, params=params).json() == {
        "write_access": False, "allowed": False, "blocked": False, "alert_write_enabled": False,
    }
    for path in ("org", f"alert-connections/{conn.id}", f"allowlist/{action}", f"guardrails/{action}"):
        assert admin.put(f"{base}/{path}", json={"enabled": True}, headers=headers).status_code == 200
    assert admin.get(base, params=params).json() == {
        "write_access": True, "allowed": True, "blocked": True, "alert_write_enabled": True,
    }
    assert admin.put(f"{base}/alert-connections/missing", json={"enabled": True}, headers=headers).status_code == 404


def test_require_role_checks_person_kind_status_and_roles():
    admin_user = User(
        id="u-admin", org_id=DEFAULT_ORG_ID, email="a@example.test", oidc_issuer=None, oidc_subject=None, role="admin"
    )
    member_user = User(
        id="u-member", org_id=DEFAULT_ORG_ID, email="m@example.test", oidc_issuer=None, oidc_subject=None, role="member"
    )
    unknown_role_user = User(
        id="u-weird", org_id=DEFAULT_ORG_ID, email="w@example.test", oidc_issuer=None, oidc_subject=None, role="guest"
    )
    disabled_admin = replace(admin_user, status="disabled")

    admin_principal = Principal(user=admin_user, role="admin")
    member_principal = Principal(user=member_user, role="member")
    assert admin_principal.kind == "person"
    assert require_role(admin_principal, ("admin",)) is admin_principal
    assert require_role(member_principal, ("admin", "member")) is member_principal

    with pytest.raises(ApiError) as exc_unauth:
        require_role(None, ("admin", "member"))
    assert exc_unauth.value.code == ErrorCode.unauthenticated

    with pytest.raises(ApiError) as exc_member:
        require_role(member_principal, ("admin",))
    assert exc_member.value.code == ErrorCode.permission_denied

    with pytest.raises(ApiError) as exc_unknown:
        require_role(Principal(user=unknown_role_user, role="guest"), ("admin", "member"))
    assert exc_unknown.value.code == ErrorCode.permission_denied

    with pytest.raises(ApiError) as exc_disabled:
        require_role(Principal(user=disabled_admin, role="admin"), ("admin",))
    assert exc_disabled.value.code == ErrorCode.permission_denied

    non_person = Principal(user=admin_user, role="admin", kind="bot")
    with pytest.raises(ApiError) as exc_kind:
        require_role(non_person, ("admin",))
    assert exc_kind.value.code == ErrorCode.permission_denied

    with pytest.raises(ValueError, match="unknown role"):
        require_role(admin_principal, ("superadmin",))

    with pytest.raises(ValueError, match="must not be empty"):
        require_role(admin_principal, ())


def test_route_prefix_guard_flags_unguarded_trigger_routes():
    bad_app = FastAPI()

    @bad_app.get("/api/v1/triggers")
    def _unguarded():
        return {}

    @bad_app.post("/api/v1/triggers", dependencies=[Depends(require("sessions.read"))])
    def _too_low():
        return {}

    errors = check_route_permissions(bad_app)
    assert len(errors) == 2
    assert all("/api/v1/triggers" in err for err in errors)


@pytest.mark.parametrize(
    ("old_level", "new_level", "expected"),
    [
        # Less strict -> True
        ("blocked", "needs_approval", True),
        ("blocked", "always_allow", True),
        ("needs_approval", "always_allow", True),
        # Same -> False
        ("blocked", "blocked", False),
        ("needs_approval", "needs_approval", False),
        ("always_allow", "always_allow", False),
        # Stricter -> False
        ("needs_approval", "blocked", False),
        ("always_allow", "blocked", False),
        ("always_allow", "needs_approval", False),
    ],
)
def test_is_less_strict_pairs(old_level, new_level, expected):
    assert is_less_strict(old_level, new_level) is expected


def test_is_less_strict_rejects_unknown_levels():
    with pytest.raises(ValueError, match="unknown policy level"):
        is_less_strict("unknown", "blocked")
    with pytest.raises(ValueError, match="unknown policy level"):
        is_less_strict("blocked", "allow_everything")


class FakeSlackClient:
    def __init__(self, users: dict[str, dict] | None = None, channels: dict[str, str] | None = None):
        self.users = users or {}
        self.channels = channels or {"CINC1": "inc-0001-staleprices"}
        self.posted: list[dict] = []
        self.updated: list[dict] = []
        self.ephemerals: list[dict] = []
        self._ts = 1

    def users_info(self, *, user: str):
        if user not in self.users:
            raise KeyError(f"unknown user {user}")
        return {"user": self.users[user]}

    def conversations_info(self, *, channel: str):
        return {"channel": {"id": channel, "name": self.channels.get(channel, "")}}

    def chat_postMessage(self, **kwargs):
        self._ts += 1
        ts = f"1700000.{self._ts:04d}"
        self.posted.append({**kwargs, "ts": ts})
        return {"ts": ts}

    def chat_update(self, **kwargs):
        self.updated.append(kwargs)
        return {"ok": True}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals.append(kwargs)
        return {"ok": True}


class FakeIdentityStore:
    def __init__(self, mapping: dict[str, ActorResult] | None = None):
        self.mapping = mapping or {}

    def resolve(self, slack_user_id: str, *, slack_team_id: str = "", is_bot: bool = False, email: str | None = None):
        if is_bot or slack_user_id == "USLACKBOT":
            return ActorResult(mapped=False, is_bot=True, reason="bot")
        return self.mapping.get(
            slack_user_id,
            ActorResult(mapped=False, is_bot=False, reason="not_linked"),
        )


def _make_slack_flow(tmp_path, *, users: dict[str, dict], identities: dict[str, ActorResult]):
    db = MemoryDatabase()
    store = MemoryStore(db)
    evlog = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=DEFAULT_ORG_ID)
    client = FakeSlackClient(users=users)
    actor_client = FakeIdentityStore(identities)
    flow = Flow(client, "UBOT", "BBOT", evlog, store=store, org_id=DEFAULT_ORG_ID, actor_client=actor_client)
    return flow, client, store


def _seed_proposal(store: MemoryStore, cid: str = "CINC1", pid: str = "prop-1"):
    enable_fix_writes(store)
    inv = investigations.get_or_create_by_slack_thread(store, DEFAULT_ORG_ID, cid, "")
    proposals.create_proposal(
        store,
        DEFAULT_ORG_ID,
        proposal_id=pid,
        investigation_id=inv["id"],
        slack_channel_id=cid,
        slack_ts="1700000.0001",
        action="rebuild_price_cache",
        target="orders-sync",
        params={},
        reason="stale",
    )


@pytest.mark.parametrize(
    ("slack_uid", "actor_result", "should_allow", "expect_ephemeral"),
    [
        (
            "U_ADMIN",
            ActorResult(mapped=True, is_bot=False, user_id="u-1", role="admin", can_approve=True),
            True,
            False,
        ),
        (
            "U_MEMBER",
            ActorResult(mapped=True, is_bot=False, user_id="u-2", role="member", can_approve=True),
            False,
            True,
        ),
        (
            "U_UNMAPPED",
            ActorResult(mapped=False, is_bot=False, reason="not_linked"),
            False,
            True,
        ),
        (
            "U_BADROLE",
            ActorResult(mapped=True, is_bot=False, user_id="u-3", role="viewer", can_approve=True),
            False,
            True,
        ),
        (
            "U_DISABLED",
            ActorResult(mapped=False, is_bot=False, reason="account_disabled"),
            False,
            True,
        ),
    ],
)
def test_on_click_role_gate_and_no_run_agent_on_refusal(
    tmp_path, slack_uid, actor_result, should_allow, expect_ephemeral
):
    users = {slack_uid: {"id": slack_uid, "team_id": "T1", "is_bot": False, "real_name": slack_uid}}
    identities = {slack_uid: actor_result} if actor_result.mapped or actor_result.reason != "not_linked" else {}
    flow, client, store = _make_slack_flow(tmp_path, users=users, identities=identities)
    _seed_proposal(store)

    run_agent_calls: list[tuple] = []
    execute_calls: list[tuple] = []
    flow.run_agent = lambda *args, **kwargs: run_agent_calls.append((args, kwargs)) or {"ok": True}
    flow.execute = lambda *args, **kwargs: execute_calls.append((args, kwargs))

    flow.on_click(
        {"actions": [{"value": "prop-1"}], "user": {"id": slack_uid}, "team": {"id": "T1"}},
        approve=True,
    )

    if should_allow:
        assert proposals.get_proposal(store, DEFAULT_ORG_ID, "prop-1")["state"] == "running"
        assert len(execute_calls) == 1
        assert client.ephemerals == []
    else:
        assert proposals.get_proposal(store, DEFAULT_ORG_ID, "prop-1")["state"] == "needs_approval"
        assert execute_calls == []
        assert run_agent_calls == []
        assert (len(client.ephemerals) == 1) is expect_ephemeral
        assert client.ephemerals[0]["user"] == slack_uid


@pytest.mark.parametrize(
    ("slack_uid", "is_bot", "actor_result", "should_allow", "expect_ephemeral"),
    [
        (
            "U_ADMIN",
            False,
            ActorResult(mapped=True, is_bot=False, user_id="u-1", email="admin@example.test", role="admin"),
            True,
            False,
        ),
        (
            "U_MEMBER",
            False,
            ActorResult(mapped=True, is_bot=False, user_id="u-2", email="member@example.test", role="member"),
            True,
            False,
        ),
        (
            "U_UNMAPPED",
            False,
            ActorResult(mapped=False, is_bot=False, reason="not_linked"),
            False,
            True,
        ),
        (
            "U_BADROLE",
            False,
            ActorResult(mapped=True, is_bot=False, user_id="u-3", role="guest"),
            False,
            True,
        ),
        (
            "U_DISABLED",
            False,
            ActorResult(mapped=False, is_bot=False, reason="account_disabled"),
            False,
            True,
        ),
        (
            "U_OTHERBOT",
            True,
            ActorResult(mapped=False, is_bot=True, reason="bot"),
            False,
            False,
        ),
    ],
)
def test_on_mention_role_gate_and_no_run_agent_on_refusal(
    tmp_path, slack_uid, is_bot, actor_result, should_allow, expect_ephemeral
):
    users = {slack_uid: {"id": slack_uid, "team_id": "T1", "is_bot": is_bot}}
    identities = {slack_uid: actor_result} if actor_result.mapped or actor_result.reason != "not_linked" else {}
    flow, client, _store = _make_slack_flow(tmp_path, users=users, identities=identities)

    run_agent_calls: list[tuple] = []
    started: list[tuple] = []
    flow.run_agent = lambda *args, **kwargs: run_agent_calls.append((args, kwargs)) or {"ok": True}
    flow.start = lambda fn, *args, **kwargs: started.append((fn, args))

    flow.on_mention(
        {"channel": "CINC1", "ts": "1700001.0001", "user": slack_uid, "team": "T1", "text": "<@UBOT> what broke?"},
        "slack",
    )

    if should_allow:
        assert len(started) == 1
        assert started[0][0] == flow.answer_question
        assert len(client.posted) == 1
        assert client.ephemerals == []
    else:
        assert started == []
        assert run_agent_calls == []
        assert client.posted == []
        if expect_ephemeral:
            assert len(client.ephemerals) == 1
            assert client.ephemerals[0]["user"] == slack_uid
            assert client.ephemerals[0]["channel"] == "CINC1"
        else:
            assert client.ephemerals == []


def test_e2e_seeded_slack_users_only_active_under_test_hooks(monkeypatch):
    monkeypatch.delenv("CINIPAL_CONTROL_URL", raising=False)
    monkeypatch.setenv("CINIPAL_E2E_SEED_SLACK_USERS", "U_E2E_1, U_E2E_2")

    # Never active when E2E_TEST_HOOKS != 1.
    monkeypatch.setenv("E2E_TEST_HOOKS", "0")
    assert actor_client_from_env() is None

    # Active when E2E_TEST_HOOKS == 1: seeds listed users as Member, keeps others unmapped and bots refused.
    monkeypatch.setenv("E2E_TEST_HOOKS", "1")
    client = actor_client_from_env()
    assert isinstance(client, SeededActorClient)

    seeded = client.resolve("U_E2E_1", slack_team_id="T1")
    assert seeded.mapped is True
    assert seeded.role == "member"
    assert seeded.permissions == ("investigations.run", "actions.policy")
    assert seeded.can_approve is True
    assert seeded.has_role() is True

    other = client.resolve("U_RANDOM", slack_team_id="T1")
    assert other.mapped is False
    assert other.has_role() is False

    bot = client.resolve("U_E2E_1", slack_team_id="T1", is_bot=True)
    assert bot.is_bot is True
    assert bot.mapped is False
