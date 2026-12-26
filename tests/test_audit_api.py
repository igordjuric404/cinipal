from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from slack_sdk import WebClient

from app.audit import AuditEvent
from app.eventlog import EventLog
from app.main import build
from app.retention import RetentionManager
from app.store import DEFAULT_ORG_ID, MemoryStore
from app.store.audit import insert_audit_events
from control.app import create_app
from control.security import SESSION_COOKIE
from control.settings import Settings
from control.store import MemoryAuthStore

PATH = "/api/v1/audit"
NOW = datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)
OTHER_ORG = "00000000-0000-4000-8000-000000000002"


def event(time, *, org_id=DEFAULT_ORG_ID, category="action", activity_type="action_started", **kwargs):
    return AuditEvent(
        org_id=org_id, time=time, category=category, activity_type=activity_type,
        actor_type="system", **kwargs,
    ).to_row()


@pytest.fixture
def audit_client():
    auth = MemoryAuthStore()
    admin = auth.create_local_user(DEFAULT_ORG_ID, "admin@example.test", "unused", role="admin")
    store = MemoryStore()
    app = create_app(
        Settings(public_url="http://localhost:3100", dev_insecure_cookies=True),
        auth, DEFAULT_ORG_ID, clock=lambda: NOW, audit_store=store,
    )
    client = TestClient(app, base_url="http://localhost:3100")
    client.cookies.set(SESSION_COOKIE, app.state.sessions.start(admin, auth_method="local"))
    return client, store, auth


@pytest.mark.parametrize(("params", "window_end"), [
    ({}, NOW),
    ({"start": (NOW - 4 * DAY).isoformat()}, NOW - 3 * DAY),
    ({"end": (NOW - 3 * DAY).isoformat()}, NOW - 3 * DAY),
    ({"start": (NOW - DAY).isoformat(), "end": NOW.isoformat()}, NOW),
])
def test_audit_windows_include_start_and_exclude_end(audit_client, params, window_end):
    client, store, _ = audit_client
    window_start = window_end - DAY
    tick = timedelta(microseconds=1)
    older = event(window_start - tick)
    first = event(window_start)
    last = event(window_end - tick)
    at_end = event(window_end)
    insert_audit_events(store, [older, first, last, at_end])

    response = client.get(PATH, params=params)
    assert response.status_code == 200
    assert [row["event_id"] for row in response.json()["events"]] == [last["event_id"], first["event_id"]]
    assert "end_before" not in response.json()


def test_audit_accepts_seven_days_and_returns_an_empty_page(audit_client):
    client, _, _ = audit_client
    response = client.get(PATH, params={"start": (NOW - 7 * DAY).isoformat(), "end": NOW.isoformat()})
    assert response.status_code == 200
    assert response.json() == {"events": []}


@pytest.mark.parametrize("params", [
    {"start": (NOW - 7 * DAY - timedelta(seconds=1)).isoformat(), "end": NOW.isoformat()},
    {"start": NOW.isoformat(), "end": (NOW - DAY).isoformat()},
    {"start": NOW.isoformat(), "end": NOW.isoformat()},
    {"start": "bad-timestamp"},
    {"end": "2026-12-25"},
    {"start": "9999-12-31T00:00:00Z"},
    {"limit": "0"},
    {"limit": "1001"},
    {"limit": "1.5"},
    {"end_before": ""},
    {"end_before": "not-a-cursor"},
    {"end_before": "bm90LWEta2V5"},
])
def test_audit_rejects_invalid_parameters(audit_client, params):
    client, _, _ = audit_client
    assert client.get(PATH, params=params).status_code == 400


def test_audit_pages_duplicate_timestamps_without_losing_rows(audit_client):
    client, store, _ = audit_client
    base = NOW - timedelta(hours=1)
    rows = [
        event(base + timedelta(microseconds=(i + 1) // 2), event_id=str(UUID(int=i + 1)))
        for i in range(1500)
    ]
    assert rows[499]["time"] == rows[500]["time"]
    insert_audit_events(store, rows)

    first = client.get(PATH)
    assert first.status_code == 200
    first_page = first.json()
    assert len(first_page["events"]) == 1000
    second = client.get(PATH, params={"end_before": first_page["end_before"], "limit": 1000})
    assert second.status_code == 200
    second_page = second.json()
    assert len(second_page["events"]) == 500
    assert "end_before" not in second_page
    expected = [row["event_id"] for row in reversed(rows)]
    assert [row["event_id"] for row in first_page["events"] + second_page["events"]] == expected

    smallest = client.get(PATH, params={"limit": 1}).json()
    assert [row["event_id"] for row in smallest["events"]] == expected[:1]
    assert "end_before" in smallest


def test_audit_filters_by_action_and_combines_other_filters(audit_client):
    client, store, _ = audit_client
    time = NOW - timedelta(hours=1)
    started = event(time, action_id="a-1")
    failed = event(time + timedelta(seconds=1), action_id="a-1", activity_type="action_failed")
    other_category = event(time, action_id="a-1", category="system", activity_type="action_failed")
    insert_audit_events(store, [
        started, failed, other_category,
        event(time, action_id="a-2", activity_type="action_failed"),
        event(time, action_id="a-1", activity_type="action_failed", org_id=OTHER_ORG),
    ])

    by_action = client.get(PATH, params={"action_id": "a-1"})
    assert by_action.status_code == 200
    assert {row["event_id"] for row in by_action.json()["events"]} == {
        row["event_id"] for row in (started, failed, other_category)
    }
    combined = client.get(PATH, params={"action_id": "a-1", "category": "action", "activity_type": "action_failed"})
    assert combined.status_code == 200
    assert [row["event_id"] for row in combined.json()["events"]] == [failed["event_id"]]


def test_audit_requires_admin(audit_client):
    client, _, auth = audit_client
    member = auth.create_local_user(DEFAULT_ORG_ID, "member@example.test", "unused", role="member")
    client.cookies.clear()
    assert client.get(PATH).status_code == 401
    client.cookies.set(SESSION_COOKIE, client.app.state.sessions.start(member, auth_method="local"))
    assert client.get(PATH).status_code == 403


def test_connector_legacy_channel_events_keep_old_shape_and_order(monkeypatch, tmp_path):
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-unit-test")
    monkeypatch.setenv("SLACK_APP_TOKEN", "xapp-unit-test")
    monkeypatch.setenv("EVENT_LOG_PATH", str(tmp_path / "events.jsonl"))
    monkeypatch.setenv("E2E_TEST_HOOKS", "1")
    monkeypatch.setattr(WebClient, "auth_test", lambda self, **kwargs: {"ok": True, "user_id": "UBOT"})
    monkeypatch.setattr(RetentionManager, "start_background", lambda self: None)
    store = MemoryStore()
    _, api, _ = build({"user_id": "UBOT"}, store=store)
    events = EventLog(store=store)
    first = events.add("C1", "incident_opened", {"step": 1}, time=NOW - DAY)
    events.add("C2", "incident_opened", time=NOW - DAY)
    last = events.add("C1", "incident_closed", {"step": 2}, time=NOW)

    response = TestClient(api).get("/events", params={"channel": "C1"})
    assert response.status_code == 200
    assert set(first) == set(last) == {"id", "ts", "incident_id", "type", "data"}
    assert response.json() == [first, last]
