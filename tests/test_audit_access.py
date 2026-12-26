"""M06-09: admin-only audit reads and the legacy /events compatibility gate."""

import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from slack_sdk import WebClient

from app import legacy_events
from app.eventlog import EventLog
from app.main import build
from app.retention import RetentionManager
from app.store import DEFAULT_ORG_ID, MemoryStore
from control.app import create_app
from control.security import SESSION_COOKIE
from control.settings import Settings
from control.store import MemoryAuthStore

NOW = datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)
ADMIN_TOKEN = "nk_personal_" + "a" * 43
MEMBER_TOKEN = "nk_personal_" + "m" * 43
MCP_ADMIN_TOKEN = "nk_mcp_" + "a" * 43


@pytest.fixture
def control_world():
    auth = MemoryAuthStore()
    admin = auth.create_local_user(DEFAULT_ORG_ID, "admin@example.test", "unused", role="admin")
    member = auth.create_local_user(DEFAULT_ORG_ID, "member@example.test", "unused", role="member")
    audit_store = MemoryStore()
    app = create_app(
        Settings(public_url="http://localhost:3100", dev_insecure_cookies=True),
        auth,
        DEFAULT_ORG_ID,
        clock=lambda: NOW,
        audit_store=audit_store,
    )
    return app, admin, member


def session_client(app, user) -> TestClient:
    client = TestClient(app, base_url="http://localhost:3100")
    client.cookies.set(SESSION_COOKIE, app.state.sessions.start(user, auth_method="local"))
    return client


def test_audit_api_requires_authenticated_admin(control_world):
    app, admin, member = control_world
    anonymous = TestClient(app, base_url="http://localhost:3100")

    unauthenticated = anonymous.get("/api/v1/audit")
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["error"]["code"] == "unauthenticated"

    refused = session_client(app, member).get("/api/v1/audit")
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "permission_denied"

    allowed = session_client(app, admin).get("/api/v1/audit")
    assert allowed.status_code == 200
    assert allowed.json() == {"events": []}


@pytest.mark.parametrize("path", [
    "/api/v1/actions/history",
    "/admin/actions/history",
    "/api/v1/actions/activity",
])
def test_action_history_page_apis_require_authenticated_admin(control_world, path):
    app, admin, member = control_world
    anonymous = TestClient(app, base_url="http://localhost:3100")
    assert anonymous.get(path).status_code == 401
    assert session_client(app, member).get(path).status_code == 403
    assert session_client(app, admin).get(path).status_code == 200


@pytest.fixture
def connector_world(monkeypatch, tmp_path):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-unit-test")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-unit-test")
    monkeypatch.setenv("EVENT_LOG_PATH", str(tmp_path / "events.jsonl"))
    monkeypatch.delenv("E2E_TEST_HOOKS", raising=False)
    monkeypatch.delenv(legacy_events.LEGACY_EVENTS_OPEN_ENV, raising=False)
    monkeypatch.setattr(WebClient, "auth_test", lambda self, **kwargs: {"ok": True, "user_id": "UBOT"})
    monkeypatch.setattr(RetentionManager, "start_background", lambda self: None)
    store = MemoryStore()
    _, api, _ = build({"user_id": "UBOT"}, store=store)
    return api, store


@pytest.mark.parametrize("flag", ["E2E_TEST_HOOKS", legacy_events.LEGACY_EVENTS_OPEN_ENV])
def test_legacy_events_test_flag_keeps_old_shape_and_order(connector_world, monkeypatch, flag):
    api, store = connector_world
    monkeypatch.setenv(flag, "1")
    events = EventLog(store=store)
    first = events.add("C1", "incident_opened", {"step": 1}, time=NOW - timedelta(days=1))
    events.add("C2", "incident_opened", time=NOW - timedelta(days=1))
    last = events.add("C1", "incident_closed", {"step": 2}, time=NOW)

    response = TestClient(api).get("/events", params={"channel": "C1"})
    assert response.status_code == 200
    assert response.json() == [first, last]
    assert set(first) == {"id", "ts", "incident_id", "type", "data"}


def test_legacy_events_requires_admin_key_outside_test_mode(connector_world, monkeypatch):
    api, store = connector_world
    events = EventLog(store=store)
    row = events.add("C1", "incident_opened", {"step": 1}, time=NOW)
    client = TestClient(api)

    missing = client.get("/events", params={"channel": "C1"})
    assert missing.status_code == 401
    assert missing.headers["www-authenticate"] == "Bearer"
    assert client.get(
        "/events",
        params={"channel": "C1"},
        headers={"Authorization": "Bearer not-a-key"},
    ).status_code == 401
    assert client.get(
        "/events",
        params={"channel": "C1"},
        headers={"Authorization": f"Bearer {MCP_ADMIN_TOKEN}"},
    ).status_code == 401

    def fake_resolver(_store, org_id, token):
        assert org_id == DEFAULT_ORG_ID
        if token == ADMIN_TOKEN:
            return legacy_events.LegacyEventsPrincipal(user_id="u-admin", role="admin")
        if token == MEMBER_TOKEN:
            return legacy_events.LegacyEventsPrincipal(user_id="u-member", role="member")
        return None

    monkeypatch.setattr(legacy_events, "resolve_api_key_principal", fake_resolver)
    member = client.get(
        "/events",
        params={"channel": "C1"},
        headers={"Authorization": f"Bearer {MEMBER_TOKEN}"},
    )
    assert member.status_code == 403

    admin = client.get(
        "/events",
        params={"channel": "C1"},
        headers={"Authorization": f"Bearer {ADMIN_TOKEN}"},
    )
    assert admin.status_code == 200
    assert admin.json() == [row]


class _FakeConnection:
    def __init__(self, row):
        self.row = row
        self.sql = ""
        self.params = {}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, sql, params):
        self.sql = sql
        self.params = params
        return self

    def fetchone(self):
        return self.row


class _FakeStore:
    is_memory = False

    def __init__(self, connection):
        self._connection = connection

    def connection(self):
        return self._connection


def test_resolve_api_key_principal_hashes_the_key_and_reads_the_current_role():
    connection = _FakeConnection({"owner_user_id": "u-admin", "role": "admin"})
    principal = legacy_events.resolve_api_key_principal(_FakeStore(connection), DEFAULT_ORG_ID, ADMIN_TOKEN)

    assert principal == legacy_events.LegacyEventsPrincipal(user_id="u-admin", role="admin")
    assert connection.params["key_hash"] == hashlib.sha256(ADMIN_TOKEN.encode()).hexdigest()
    assert ADMIN_TOKEN not in connection.sql
    assert "k.kind = 'personal'" in connection.sql


def test_resolve_api_key_principal_refuses_unknown_or_inactive_keys():
    connection = _FakeConnection(None)
    assert legacy_events.resolve_api_key_principal(_FakeStore(connection), DEFAULT_ORG_ID, ADMIN_TOKEN) is None
    assert legacy_events.resolve_api_key_principal(_FakeStore(connection), DEFAULT_ORG_ID, MCP_ADMIN_TOKEN) is None


@pytest.mark.parametrize(("env", "expected"), [
    ({}, False),
    ({"E2E_TEST_HOOKS": "0", legacy_events.LEGACY_EVENTS_OPEN_ENV: "0"}, False),
    ({"E2E_TEST_HOOKS": "1"}, True),
    ({legacy_events.LEGACY_EVENTS_OPEN_ENV: "1"}, True),
])
def test_legacy_events_open_only_in_test_modes(env, expected):
    assert legacy_events.legacy_events_open(env) is expected
