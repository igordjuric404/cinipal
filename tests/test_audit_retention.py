"""M06-07 / M03-13: 30-day retention of audit events, purge summary, admin-only history, local bind."""

import json
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from slack_sdk import WebClient

from app import audit, audit_retention, legacy_events
from app.eventlog import EventLog
from app.main import build
from app.retention import RetentionManager
from app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore, create_org, migrate
from app.store import audit as store_audit
from control.app import create_app
from control.security import SESSION_COOKIE
from control.settings import Settings
from control.store import MemoryAuthStore

FAKE_NOW = datetime(2026, 12, 25, 14, 30, 0, tzinfo=timezone.utc)


@pytest.fixture(params=["memory", "postgres"])
def world(request):
    """(store, org_id) on the memory store, and on Postgres when DATABASE_URL is set."""
    if request.param == "memory":
        return MemoryStore(), DEFAULT_ORG_ID
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    return store, create_org(store, f"m06-07-{uuid.uuid4()}")["org_id"]


def _make_event(
    org_id: str,
    ts: datetime,
    *,
    category: str = "action",
    activity_type: str = "action_approved",
    actor_type: str = "user",
) -> dict:
    return audit.AuditEvent(
        org_id=org_id,
        time=ts,
        category=category,
        activity_type=activity_type,
        actor_type=actor_type,
    ).to_row()


def test_retention_days_config_default_and_minimum():
    assert audit_retention.resolve_retention_days(env={}) == 30
    assert audit_retention.resolve_retention_days(config={"audit.retention_days": 45}, env={}) == 45
    assert audit_retention.resolve_retention_days(config={"audit": {"retention_days": 60}}, env={}) == 60
    assert audit_retention.resolve_retention_days(env={"AUDIT_RETENTION_DAYS": "90"}) == 90
    assert audit_retention.resolve_retention_days(30, env={"AUDIT_RETENTION_DAYS": "90"}) == 30

    for bad in (29, 0, -5, "29", "abc", True, False):
        with pytest.raises(ValueError):
            audit_retention.resolve_retention_days(bad, env={})
    with pytest.raises(ValueError):
        audit_retention.resolve_retention_days(config={"audit.retention_days": 14}, env={})
    with pytest.raises(ValueError):
        audit_retention.resolve_retention_days(env={"AUDIT_RETENTION_DAYS": "7"})


def test_cutoff_calculation_and_partition_expiry():
    cutoff = audit_retention.retention_cutoff(FAKE_NOW, retention_days=30)
    assert cutoff == datetime(2026, 11, 25, 14, 30, 0, tzinfo=timezone.utc)

    # 31 days before FAKE_NOW (2026-11-24) ended at 2026-11-25T00:00:00Z <= cutoff -> expired.
    assert audit_retention.partition_is_expired(date(2026, 11, 24), cutoff) is True
    # Cutoff day itself (2026-11-25) holds events newer than 30 days -> kept.
    assert audit_retention.partition_is_expired(date(2026, 11, 25), cutoff) is False
    # 29 days before FAKE_NOW (2026-11-26) -> kept.
    assert audit_retention.partition_is_expired(date(2026, 11, 26), cutoff) is False

    with pytest.raises(ValueError):
        audit_retention.retention_cutoff(datetime(2026, 12, 25, 14, 30, 0))
    with pytest.raises(ValueError):
        audit_retention.retention_cutoff(FAKE_NOW, retention_days=29)


def test_retention_removes_31d_keeps_29d_including_tool_permissions_and_is_idempotent(world):
    store, org_id = world
    old_ts = FAKE_NOW - timedelta(days=31)
    fresh_ts = FAKE_NOW - timedelta(days=29)

    old_action = _make_event(org_id, old_ts, category="action", activity_type="action_executed")
    fresh_action = _make_event(org_id, fresh_ts, category="action", activity_type="action_executed")
    old_perm = _make_event(org_id, old_ts, category="tool_permissions", activity_type="permission_updated")
    fresh_perm = _make_event(org_id, fresh_ts, category="tool_permissions", activity_type="permission_updated")

    store_audit.insert_audit_events(store, [old_action, fresh_action, old_perm, fresh_perm])
    assert len(store_audit.list_audit_events(store, org_id)) == 4

    first = audit_retention.run_retention_job(store, now=FAKE_NOW)
    assert first.retention_days == 30
    assert first.cutoff == FAKE_NOW - timedelta(days=30)

    remaining = [
        r for r in store_audit.list_audit_events(store, org_id) if r["activity_type"] != "audit_purged"
    ]
    remaining_ids = {r["event_id"] for r in remaining}
    assert remaining_ids == {fresh_action["event_id"], fresh_perm["event_id"]}
    assert {r["category"] for r in remaining} == {"action", "tool_permissions"}

    # Second run is idempotent: removes nothing new and errors on nothing.
    second = audit_retention.run_retention_job(store, now=FAKE_NOW)
    assert second.dropped_partitions == []
    if store.is_memory:
        assert second.deleted_rows == 0
    assert {
        r["event_id"]
        for r in store_audit.list_audit_events(store, org_id)
        if r["activity_type"] != "audit_purged"
    } == remaining_ids


def test_retention_respects_longer_configured_window():
    store = MemoryStore()
    org_id = DEFAULT_ORG_ID
    ev_46d = _make_event(org_id, FAKE_NOW - timedelta(days=46))
    ev_31d = _make_event(org_id, FAKE_NOW - timedelta(days=31))
    store_audit.insert_audit_events(store, [ev_46d, ev_31d])

    result = audit_retention.run_retention_job(
        store,
        config={"audit.retention_days": 45},
        now=FAKE_NOW,
    )
    assert result.retention_days == 45
    assert [
        r["event_id"]
        for r in store_audit.list_audit_events(store, org_id)
        if r["activity_type"] != "audit_purged"
    ] == [ev_31d["event_id"]]


def test_interim_jsonl_pruner_with_fake_clock_and_hourly_throttle(tmp_path):
    log_path = tmp_path / "events.jsonl"
    clock_now = [FAKE_NOW]

    old_action = {"ts": (FAKE_NOW - timedelta(days=31)).isoformat(), "type": "fix_executed", "category": "action"}
    old_perm = {
        "time": (FAKE_NOW - timedelta(days=31)).isoformat(),
        "category": "tool_permissions",
        "activity_type": "permission_updated",
    }
    borderline = {
        "time": (FAKE_NOW - timedelta(days=30) + timedelta(minutes=30)).isoformat(),
        "category": "tool_permissions",
        "activity_type": "permission_updated",
    }
    fresh_action = {"ts": (FAKE_NOW - timedelta(days=29)).isoformat(), "type": "fix_proposed", "category": "action"}
    log_path.write_text(
        "\n".join(json.dumps(x) for x in (old_action, old_perm, borderline, fresh_action)) + "\n",
        encoding="utf-8",
    )

    pruner = audit_retention.JsonlRetentionPruner(log_path, clock=lambda: clock_now[0])

    # First run prunes the two 31-day-old lines (both action and tool_permissions).
    assert pruner.maybe_prune() == 2
    lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert lines == [borderline, fresh_action]

    # Advance 45 minutes: `borderline` is now past 30 days, but the hourly throttle skips pruning.
    clock_now[0] = FAKE_NOW + timedelta(minutes=45)
    assert pruner.maybe_prune() is None
    assert len(log_path.read_text(encoding="utf-8").splitlines()) == 2

    # Advance to 60 minutes after the first prune: prune runs and removes `borderline`.
    clock_now[0] = FAKE_NOW + timedelta(minutes=60)
    assert pruner.maybe_prune() == 1
    lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert lines == [fresh_action]

    # Forced second run is idempotent: removes 0 and errors on nothing.
    assert pruner.maybe_prune(force=True) == 0
    assert audit_retention.prune_jsonl_file(tmp_path / "does-not-exist.jsonl", now=FAKE_NOW) == 0


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")
def test_postgres_partitioned_and_app_role_cannot_drop_detach_or_delete():
    url = os.environ["DATABASE_URL"]
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    org_id = create_org(store, f"m06-07-sec-{uuid.uuid4()}")["org_id"]

    # Insert an event on a known UTC day so its partition exists.
    target_ts = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)
    part_name = "audit_events_2026_12_20"
    store_audit.insert_audit_events(store, [_make_event(org_id, target_ts)])

    with psycopg.connect(url) as conn:
        relkind = conn.execute(
            "SELECT relkind FROM pg_class WHERE oid = 'public.audit_events'::regclass"
        ).fetchone()[0]
        assert relkind == "p"
        assert part_name in store_audit.list_audit_partitions(store)
        is_member = conn.execute(
            "SELECT pg_has_role('cinipal_app', 'audit_retention', 'MEMBER')"
        ).fetchone()[0]
        assert is_member is False
        owners = conn.execute(
            "SELECT tablename, tableowner FROM pg_tables WHERE schemaname = 'public' AND tablename IN ('audit_events', %s)",
            (part_name,),
        ).fetchall()
        assert dict(owners) == {"audit_events": "audit_retention", part_name: "audit_retention"}

    forbidden_statements = [
        "DELETE FROM audit_events",
        "UPDATE audit_events SET outcome = 'applied'",
        "TRUNCATE audit_events",
        "DROP TABLE public.audit_events",
        f"DROP TABLE public.{part_name}",
        f"ALTER TABLE public.audit_events DETACH PARTITION public.{part_name}",
        f"DELETE FROM public.{part_name}",
    ]
    for stmt in forbidden_statements:
        with psycopg.connect(url) as conn:
            conn.execute("SET ROLE cinipal_app")
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(stmt)


ADMIN_TOKEN = "nk_personal_" + "a" * 43
MEMBER_TOKEN = "nk_personal_" + "m" * 43


def test_retention_boundary_29_30_31_days_and_purge_summary():
    store = MemoryStore()
    org_id = DEFAULT_ORG_ID
    ev_29 = _make_event(org_id, FAKE_NOW - timedelta(days=29), activity_type="action_executed")
    ev_30 = _make_event(org_id, FAKE_NOW - timedelta(days=30), activity_type="action_executed")
    ev_31 = _make_event(org_id, FAKE_NOW - timedelta(days=31), activity_type="action_executed")
    store_audit.insert_audit_events(store, [ev_29, ev_30, ev_31])

    result = audit_retention.run_retention_job(store, now=FAKE_NOW)
    assert result.retention_days == 30
    assert result.cutoff == FAKE_NOW - timedelta(days=30)
    assert result.deleted_rows == 1

    remaining = store_audit.list_audit_events(store, org_id)
    kept_ids = {row["event_id"] for row in remaining if row["activity_type"] != "audit_purged"}
    assert kept_ids == {ev_29["event_id"], ev_30["event_id"]}

    summaries = [row for row in remaining if row["activity_type"] == "audit_purged"]
    assert len(summaries) == 1
    payload = summaries[0]["payload"]
    assert payload["count"] == 1
    assert payload["retention_days"] == 30
    assert payload["cutoff"] == result.cutoff.isoformat()


def _session_client(app, user) -> TestClient:
    client = TestClient(app, base_url="http://localhost:3100")
    client.cookies.set(SESSION_COOKIE, app.state.sessions.start(user, auth_method="local"))
    return client


@pytest.fixture
def control_world():
    auth = MemoryAuthStore()
    admin = auth.create_local_user(DEFAULT_ORG_ID, "admin@example.test", "unused", role="admin")
    member = auth.create_local_user(DEFAULT_ORG_ID, "member@example.test", "unused", role="member")
    app = create_app(
        Settings(public_url="http://localhost:3100", dev_insecure_cookies=True),
        auth,
        DEFAULT_ORG_ID,
        clock=lambda: FAKE_NOW,
        audit_store=MemoryStore(),
    )
    return app, admin, member


@pytest.mark.parametrize("path", [
    "/api/v1/actions/history",
    "/admin/actions/history",
    "/api/v1/audit",
])
def test_action_history_and_audit_require_admin(control_world, path):
    app, admin, member = control_world
    anonymous = TestClient(app, base_url="http://localhost:3100")
    assert anonymous.get(path).status_code == 401
    refused = _session_client(app, member).get(path)
    assert refused.status_code == 403
    allowed = _session_client(app, admin).get(path)
    assert allowed.status_code == 200


@pytest.fixture
def connector_api(monkeypatch, tmp_path):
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


def test_events_endpoint_refuses_non_admin_and_returns_history_for_admin(connector_api, monkeypatch):
    api, store = connector_api
    row = EventLog(store=store).add("C1", "incident_opened", {"step": 1}, time=FAKE_NOW)
    client = TestClient(api)

    missing = client.get("/events", params={"channel": "C1"})
    assert missing.status_code == 401

    def fake_resolver(_store, org_id, token):
        assert org_id == DEFAULT_ORG_ID
        if token == ADMIN_TOKEN:
            return legacy_events.LegacyEventsPrincipal(user_id="u-admin", role="admin")
        if token == MEMBER_TOKEN:
            return legacy_events.LegacyEventsPrincipal(user_id="u-member", role="member")
        return None

    monkeypatch.setattr(legacy_events, "resolve_api_key_principal", fake_resolver)
    member = client.get(
        "/events", params={"channel": "C1"}, headers={"Authorization": f"Bearer {MEMBER_TOKEN}"},
    )
    assert member.status_code == 403
    admin = client.get(
        "/events", params={"channel": "C1"}, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"},
    )
    assert admin.status_code == 200
    assert admin.json() == [row]


def test_connector_events_port_is_bound_to_localhost():
    compose = Path("connector/compose.yml").read_text(encoding="utf-8")
    assert '"127.0.0.1:8070:8070"' in compose
    assert '"8070:8070"' not in compose.replace("127.0.0.1:8070:8070", "")

