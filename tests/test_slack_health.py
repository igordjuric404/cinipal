"""Unit tests for M11-05 Slack connected-state health check and state transitions."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connector.app.slack_connection import (  # noqa: E402
    check_slack_health,
    get_slack_connection,
)
from connector.app.slack_scopes import SLACK_BOT_SCOPES  # noqa: E402
from connector.app.store import DEFAULT_ORG_ID, MemoryStore  # noqa: E402

MIGRATION_PATH = ROOT / "db" / "migrations" / "1105_slack_connections.sql"


class _FakeHealthClient:
    def __init__(self, *, auth_ok: bool = True, list_ok: bool = True) -> None:
        self.auth_ok = auth_ok
        self.list_ok = list_ok

    def auth_test(self) -> dict:
        if not self.auth_ok:
            return {"ok": False, "error": "invalid_auth"}
        return {"ok": True, "team_id": "T123", "user_id": "U999"}

    def conversations_list(self, *, limit: int = 1) -> dict:
        if not self.list_ok:
            return {"ok": False, "error": "missing_scope"}
        return {"ok": True, "channels": []}


def test_migration_defines_slack_connections_with_org_id():
    sql = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS slack_connections" in sql
    assert "org_id uuid NOT NULL REFERENCES orgs(id)," in sql


def test_health_transitions_and_each_failure_marks_unhealthy():
    store = MemoryStore()

    # Initial tile state before any health check is not_connected.
    initial = get_slack_connection(store, DEFAULT_ORG_ID, team_id="T123")
    assert initial["status"] == "not_connected"

    # All three inputs pass -> connected, with full scope list.
    ok_res = check_slack_health(
        _FakeHealthClient(auth_ok=True, list_ok=True),
        socket_connected=True,
        store=store,
        org_id=DEFAULT_ORG_ID,
    )
    assert ok_res["status"] == "connected"
    assert ok_res["ok"] is True
    assert set(ok_res["scopes"]) == set(SLACK_BOT_SCOPES)
    assert get_slack_connection(store, DEFAULT_ORG_ID, team_id="T123")["status"] == "connected"

    # Failure 1: auth.test fails -> unhealthy with error text.
    bad_auth = check_slack_health(
        _FakeHealthClient(auth_ok=False, list_ok=True),
        socket_connected=True,
        store=store,
        org_id=DEFAULT_ORG_ID,
        team_id="T123",
    )
    assert bad_auth["status"] == "unhealthy"
    assert "auth.test" in (bad_auth["last_error"] or "")
    assert get_slack_connection(store, DEFAULT_ORG_ID, team_id="T123")["status"] == "unhealthy"

    # Failure 2: socket disconnected -> unhealthy.
    bad_socket = check_slack_health(
        _FakeHealthClient(auth_ok=True, list_ok=True),
        socket_connected=False,
        store=store,
        org_id=DEFAULT_ORG_ID,
        team_id="T123",
    )
    assert bad_socket["status"] == "unhealthy"
    assert "socket_mode" in (bad_socket["last_error"] or "")

    # Failure 3: conversations.list (channels:read) fails -> unhealthy.
    bad_list = check_slack_health(
        _FakeHealthClient(auth_ok=True, list_ok=False),
        socket_connected=True,
        store=store,
        org_id=DEFAULT_ORG_ID,
        team_id="T123",
    )
    assert bad_list["status"] == "unhealthy"
    assert "conversations.list" in (bad_list["last_error"] or "")

    # Recovery transitions back to connected.
    recovered = check_slack_health(
        _FakeHealthClient(auth_ok=True, list_ok=True),
        socket_connected=True,
        store=store,
        org_id=DEFAULT_ORG_ID,
    )
    assert recovered["status"] == "connected"
    assert get_slack_connection(store, DEFAULT_ORG_ID, team_id="T123")["last_error"] is None
