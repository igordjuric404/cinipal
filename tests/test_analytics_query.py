"""Unit tests for M12-10: analytics query layer, origin/starter fields, and sessions drill-down."""

import os
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from app import flow as flow_mod
from app.eventlog import EventLog
from app.store import DEFAULT_ORG_ID, MemoryStore, investigations, migrate
from conftest import ROOT
from fastapi.testclient import TestClient

from analytics.query import (
    ORIGINS,
    count_active_users,
    count_new_users,
    count_sessions,
    count_sessions_by_origin,
    get_analytics_summary,
    list_metric_sessions,
    parse_window,
    previous_window,
    sessions_per_user,
    top_channels,
    top_investigators,
    top_users,
)
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import InvestigationRecord, MemoryAuthStore

ORG_A = DEFAULT_ORG_ID
ORG_B = "00000000-0000-4000-8000-000000000002"

T_END = datetime(2026, 12, 25, 0, 0, tzinfo=timezone.utc)
T_START = T_END - timedelta(days=7)
T_PREV_START = T_START - timedelta(days=7)


def _row(
    row_id: str,
    started_at: datetime,
    *,
    org_id: str = ORG_A,
    origin: str | None = "slack",
    starter_id: str | None = None,
    user_name: str | None = None,
    slack_channel_id: str | None = None,
    name: str = "",
) -> dict:
    data = {
        "id": row_id,
        "org_id": org_id,
        "started_at": started_at,
        "created_at": started_at,
        "starter_id": starter_id,
        "slack_channel_id": slack_channel_id,
        "name": name,
    }
    if origin is not None:
        data["origin"] = origin
    if user_name is not None:
        data["user_name"] = user_name
    return data


def _fixture_rows() -> list[dict]:
    """Rich multi-period, multi-origin, multi-org fixture set."""
    return [
        # Earlier than previous window: Alice is an existing user before prev window.
        _row(
            "inv-old-alice",
            T_PREV_START - timedelta(days=3),
            origin="slack",
            starter_id="u-alice",
            user_name="alice@acme.test",
            slack_channel_id="C-OPS",
            name="inc-0001-old",
        ),
        # Previous 7-day window [T_PREV_START, T_START)
        # Exact start of previous window -> included in previous
        _row(
            "inv-prev-boundary",
            T_PREV_START,
            origin="slack",
            starter_id="u-bob",
            user_name="bob@acme.test",
            slack_channel_id="C-OPS",
            name="inc-0002-prev-start",
        ),
        _row(
            "inv-prev-web",
            T_PREV_START + timedelta(days=2),
            origin="web",
            starter_id="u-alice",
            user_name="alice@acme.test",
            slack_channel_id="C-PAY",
            name="inc-0003-prev-web",
        ),
        _row(
            "inv-prev-alert",
            T_PREV_START + timedelta(days=4),
            origin="slack",
            starter_id=None,
            slack_channel_id="C-ALERTS",
            name="inc-0004-prev-alert",
        ),
        # Current 7-day window [T_START, T_END)
        # Exact start of current window -> included in current, excluded from previous
        _row(
            "inv-cur-start",
            T_START,
            origin="slack",
            starter_id="u-alice",
            user_name="alice@acme.test",
            slack_channel_id="C-OPS",
            name="inc-0005-cur-start",
        ),
        _row(
            "inv-cur-web",
            T_START + timedelta(days=1),
            origin="web",
            starter_id="u-carol",
            user_name="carol@acme.test",
            slack_channel_id="C-PAY",
            name="inc-0006-cur-web",
        ),
        _row(
            "inv-cur-api",
            T_START + timedelta(days=2),
            origin="api",
            starter_id="u-carol",
            user_name="carol@acme.test",
            slack_channel_id="C-PAY",
            name="inc-0007-cur-api",
        ),
        _row(
            "inv-cur-mcp",
            T_START + timedelta(days=3),
            origin="mcp",
            starter_id="u-dave",
            user_name="dave@acme.test",
            slack_channel_id="C-OPS",
            name="inc-0008-cur-mcp",
        ),
        # Alert-triggered session in current window (no starter_id -> session, not user)
        _row(
            "inv-cur-alert",
            T_START + timedelta(days=4),
            origin="slack",
            starter_id=None,
            slack_channel_id="C-ALERTS",
            name="inc-0009-cur-alert",
        ),
        # Exact end of current window -> EXCLUDED (exclusive end!)
        _row(
            "inv-after-end",
            T_END,
            origin="web",
            starter_id="u-eve",
            user_name="eve@acme.test",
            slack_channel_id="C-OPS",
            name="inc-0010-at-end",
        ),
        # Other org row inside current window -> must never leak into ORG_A
        _row(
            "inv-org-b",
            T_START + timedelta(days=1),
            org_id=ORG_B,
            origin="api",
            starter_id="u-other",
            user_name="other@other.test",
            slack_channel_id="C-OTHER",
            name="inc-other-org",
        ),
    ]


# ---------- Migration 1210 checks ----------


def test_migration_1210_exists_and_adds_origin_started_at_and_index():
    files = dict((ver, path) for ver, _, path in migrate.list_migration_files(ROOT / "db" / "migrations"))
    assert "1210" in files
    sql = files["1210"].read_text(encoding="utf-8")
    assert "origin text NOT NULL DEFAULT 'slack'" in sql
    assert "CHECK (origin IN ('slack', 'web', 'api', 'mcp'))" in sql
    assert "started_at" in sql
    assert "ON investigations (org_id, started_at" in sql


# ---------- Window boundaries & exclusive end ----------


def test_exclusive_window_boundaries_and_previous_window():
    rows = _fixture_rows()
    prev_start, prev_end = previous_window(T_START, T_END)
    assert prev_start == T_PREV_START
    assert prev_end == T_START

    # Current window has 5 sessions (inv-cur-start at T_START included; inv-after-end at T_END excluded)
    assert count_sessions(rows, ORG_A, T_START, T_END) == 5
    # Previous window has 3 sessions (inv-prev-boundary at T_PREV_START included; inv-cur-start at T_START excluded)
    assert count_sessions(rows, ORG_A, prev_start, prev_end) == 3

    cur_ids = {s["id"] for s in list_metric_sessions(rows, ORG_A, metric="sessions", start=T_START, end=T_END)}
    prev_ids = {s["id"] for s in list_metric_sessions(rows, ORG_A, metric="sessions", start=T_START, end=T_END, period="previous")}
    assert "inv-cur-start" in cur_ids
    assert "inv-cur-start" not in prev_ids
    assert "inv-after-end" not in cur_ids
    assert "inv-prev-boundary" in prev_ids
    assert "inv-org-b" not in cur_ids


def test_parse_window_presets_and_validation():
    start, end = parse_window("7d", now=T_END)
    assert (start, end) == (T_START, T_END)

    start30, end30 = parse_window("30d", now=T_END)
    assert end30 - start30 == timedelta(days=30)

    start90, end90 = parse_window("90d", now=T_END)
    assert end90 - start90 == timedelta(days=90)

    iso_start, iso_end = parse_window("2026-12-18T00:00:00Z/2026-12-25T00:00:00Z")
    assert (iso_start, iso_end) == (T_START, T_END)

    with pytest.raises(ValueError):
        parse_window("not-a-window", now=T_END)
    with pytest.raises(ValueError):
        parse_window("2026-12-25T00:00:00Z/2026-12-18T00:00:00Z")
    with pytest.raises(ValueError):
        parse_window("0d", now=T_END)


# ---------- Origin breakdown & default for old rows (REQ-VIS-002) ----------


def test_origin_breakdown_sums_to_total_and_defaults_old_rows_to_slack():
    rows = _fixture_rows()
    by_origin = count_sessions_by_origin(rows, ORG_A, T_START, T_END)
    assert tuple(by_origin.keys()) == ORIGINS
    assert by_origin == {"slack": 2, "web": 1, "api": 1, "mcp": 1}
    assert sum(by_origin.values()) == count_sessions(rows, ORG_A, T_START, T_END)

    # Old rows missing `origin` or with empty `origin` default to `slack`
    legacy_rows = [
        {"id": "old-1", "org_id": ORG_A, "created_at": T_START + timedelta(hours=1)},
        {"id": "old-2", "org_id": ORG_A, "origin": "", "created_at": T_START + timedelta(hours=2)},
        {"id": "old-3", "org_id": ORG_A, "origin": None, "created_at": T_START + timedelta(hours=3)},
        {"id": "web-1", "org_id": ORG_A, "origin": "web", "created_at": T_START + timedelta(hours=4)},
    ]
    legacy_origins = count_sessions_by_origin(legacy_rows, ORG_A, T_START, T_END)
    assert legacy_origins == {"slack": 3, "web": 1, "api": 0, "mcp": 0}
    assert sum(legacy_origins.values()) == count_sessions(legacy_rows, ORG_A, T_START, T_END)


# ---------- Active users, sessions per user, new users, alert exclusion ----------


def test_active_users_sessions_per_user_new_users_and_alert_exclusion():
    rows = _fixture_rows()
    # Current window: starters are alice (1), carol (2), dave (1); alert (None) is NOT a user.
    assert count_active_users(rows, ORG_A, T_START, T_END) == 3
    assert sessions_per_user(rows, ORG_A, T_START, T_END) == round(4 / 3, 4)
    # New users in current window: carol & dave (alice started before prev window)
    assert count_new_users(rows, ORG_A, T_START, T_END) == 2

    # Previous window: starters are bob (1, new in prev) and alice (1, old)
    prev_start, prev_end = previous_window(T_START, T_END)
    assert count_active_users(rows, ORG_A, prev_start, prev_end) == 2
    assert sessions_per_user(rows, ORG_A, prev_start, prev_end) == 1.0
    assert count_new_users(rows, ORG_A, prev_start, prev_end) == 1

    # Alert-only window -> 0 active users, 0.0 sessions_per_user, 0 new users
    alert_only = [_row("a-1", T_START + timedelta(hours=1), starter_id=None)]
    assert count_sessions(alert_only, ORG_A, T_START, T_END) == 1
    assert count_active_users(alert_only, ORG_A, T_START, T_END) == 0
    assert sessions_per_user(alert_only, ORG_A, T_START, T_END) == 0.0
    assert count_new_users(alert_only, ORG_A, T_START, T_END) == 0


# ---------- Rankings & tie-breaking by name (REQ-VIS-004) ----------


def test_rankings_and_tie_breaking_by_name():
    rows = [
        _row("r1", T_START + timedelta(hours=1), starter_id="u-2", user_name="zoe@acme.test", slack_channel_id="C-ZETA"),
        _row("r2", T_START + timedelta(hours=2), starter_id="u-1", user_name="amy@acme.test", slack_channel_id="C-ALPHA"),
        _row("r3", T_START + timedelta(hours=3), starter_id="u-3", user_name="mike@acme.test", slack_channel_id="C-BETA"),
        _row("r4", T_START + timedelta(hours=4), starter_id="u-3", user_name="mike@acme.test", slack_channel_id="C-BETA"),
        _row("r5", T_START + timedelta(hours=5), starter_id="u-4", user_name="ben@acme.test", slack_channel_id="C-ALPHA"),
        _row("r6", T_START + timedelta(hours=6), starter_id="u-4", user_name="ben@acme.test", slack_channel_id="C-ZETA"),
        # Alert session has a channel, no user
        _row("r7", T_START + timedelta(hours=7), starter_id=None, slack_channel_id="C-BETA"),
    ]
    users = top_users(rows, ORG_A, T_START, T_END)
    # ben (2) ties with mike (2) -> ben before mike; amy (1) ties with zoe (1) -> amy before zoe
    assert [(u["name"], u["sessions"]) for u in users] == [
        ("ben@acme.test", 2),
        ("mike@acme.test", 2),
        ("amy@acme.test", 1),
        ("zoe@acme.test", 1),
    ]
    assert top_investigators(rows, ORG_A, T_START, T_END) == users

    channels = top_channels(rows, ORG_A, T_START, T_END)
    # C-BETA (3), then C-ALPHA (2) ties with C-ZETA (2) -> C-ALPHA before C-ZETA
    assert [(c["name"], c["sessions"]) for c in channels] == [
        ("C-BETA", 3),
        ("C-ALPHA", 2),
        ("C-ZETA", 2),
    ]


# ---------- Period comparison (REQ-VIS-005) & drill-down parity (REQ-VIS-003) ----------


def test_summary_period_comparison_and_drilldown_count_parity_for_every_metric():
    rows = _fixture_rows()
    summary = get_analytics_summary(rows, ORG_A, T_START, T_END)
    metrics = summary["metrics"]

    assert metrics["sessions"] == {"current": 5, "previous": 3}
    assert metrics["active_users"] == {"current": 3, "previous": 2}
    assert metrics["new_users"] == {"current": 2, "previous": 1}
    assert metrics["by_origin"]["current"] == {"slack": 2, "web": 1, "api": 1, "mcp": 1}
    assert metrics["by_origin"]["previous"] == {"slack": 2, "web": 1, "api": 0, "mcp": 0}

    for period in ("current", "previous"):
        # Total sessions parity
        all_sessions = list_metric_sessions(rows, ORG_A, metric="sessions", start=T_START, end=T_END, period=period)
        assert len(all_sessions) == metrics["sessions"][period]
        # Sorted descending by UTC timestamp
        ts_list = [item["started_at"] for item in all_sessions]
        assert ts_list == sorted(ts_list, reverse=True)
        assert all(ts.endswith("Z") for ts in ts_list)

        # Origin breakdown parity
        for origin in ORIGINS:
            origin_sessions = list_metric_sessions(
                rows, ORG_A, metric=f"origin:{origin}", start=T_START, end=T_END, period=period
            )
            assert len(origin_sessions) == metrics["by_origin"][period][origin]
            assert all(s["origin"] == origin for s in origin_sessions)

        # Active users parity
        active_sessions = list_metric_sessions(
            rows, ORG_A, metric="active_users", start=T_START, end=T_END, period=period
        )
        assert len({s["starter_id"] for s in active_sessions}) == metrics["active_users"][period]
        assert all(s["starter_id"] is not None for s in active_sessions)

        # Sessions per user parity
        spu_sessions = list_metric_sessions(
            rows, ORG_A, metric="sessions_per_user", start=T_START, end=T_END, period=period
        )
        spu_users = len({s["starter_id"] for s in spu_sessions})
        expected_spu = round(len(spu_sessions) / spu_users, 4) if spu_users else 0.0
        assert expected_spu == metrics["sessions_per_user"][period]

        # New users parity
        new_user_sessions = list_metric_sessions(
            rows, ORG_A, metric="new_users", start=T_START, end=T_END, period=period
        )
        assert len({s["starter_id"] for s in new_user_sessions}) == metrics["new_users"][period]

        # Top users parity
        for entry in metrics["top_users"][period]:
            user_sessions = list_metric_sessions(
                rows, ORG_A, metric=f"user:{entry['id']}", start=T_START, end=T_END, period=period
            )
            assert len(user_sessions) == entry["sessions"]

        # Top channels parity
        for entry in metrics["top_channels"][period]:
            chan_sessions = list_metric_sessions(
                rows, ORG_A, metric=f"channel:{entry['id']}", start=T_START, end=T_END, period=period
            )
            assert len(chan_sessions) == entry["sessions"]

        # Top investigators parity
        for entry in metrics["top_investigators"][period]:
            inv_sessions = list_metric_sessions(
                rows, ORG_A, metric=f"investigator:{entry['id']}", start=T_START, end=T_END, period=period
            )
            assert len(inv_sessions) == entry["sessions"]


# ---------- MemoryStore + Flow origin propagation ----------


def test_memory_store_investigations_origin_and_flow_agent_started(tmp_path):
    store = MemoryStore()
    inv = investigations.create_investigation(
        store,
        ORG_A,
        slack_channel_id="C123",
        thread_ts="",
        trigger_class="human",
        trigger_source="slack_mention",
        starter_id="u-alice",
        origin="slack",
        name="inc-0042-staleprices",
        started_at=T_START + timedelta(hours=2),
    )
    assert inv["origin"] == "slack"
    assert inv["name"] == "inc-0042-staleprices"
    assert count_sessions(store, ORG_A, T_START, T_END) == 1

    with pytest.raises(ValueError, match="invalid origin"):
        investigations.create_investigation(store, ORG_A, origin="fax")

    # Verify Flow.agent_turn logs origin + starter_id on agent_started
    ev = EventLog(str(tmp_path / "events.jsonl"), store=store, org_id=ORG_A)
    fake_slack = type(
        "FakeSlack",
        (),
        {
            "chat_postMessage": lambda self, **kw: {"ts": "1.1"},
            "chat_update": lambda self, **kw: {"ok": True},
        },
    )()
    fl = flow_mod.Flow(fake_slack, "UBOT", "BBOT", ev, store=store, org_id=ORG_A)

    def _fake_run_agent(cid, turn, input_fn, on_line, name=None, investigation_id=None):
        on_line({"type": "system", "subtype": "init", "session_id": "sess-1", "apiKeySource": ""}, "c-1")
        return {"ok": True, "result": {}}

    with patch.object(fl, "run_agent", side_effect=_fake_run_agent):
        fl.agent_turn("C123", "investigate", "1.1", {}, investigation_id=inv["id"])

    started_events = [e for e in ev.get("C123") if e["type"] == "agent_started"]
    assert len(started_events) == 1
    assert started_events[0]["data"]["origin"] == "slack"
    assert started_events[0]["data"]["starter_id"] == "u-alice"


# ---------- Control plane HTTP routes (/admin/analytics/sessions & /api/v1/analytics/sessions) ----------


class _FixedClock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture()
def control_world(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    store = MemoryAuthStore()
    store.set_org_sign_in(ORG_A, local_sign_in_enabled=True)
    settings = Settings(
        public_url="http://localhost:3100",
        dev_insecure_cookies=True,
        web_dist=tmp_path,
    )
    app = create_app(settings, store, ORG_A, clock=_FixedClock(T_END))
    assert check_route_permissions(app) == []

    admin = store.create_local_user(ORG_A, "admin@acme.test", hash_password("admin-pass-1234"), role="admin")
    member = store.create_local_user(ORG_A, "member@acme.test", hash_password("member-pass-1234"), role="member")

    store.add_investigation(
        InvestigationRecord(
            id="inv-http-1",
            org_id=ORG_A,
            owner_id=member.id,
            starter_id=member.id,
            slack_channel_id="C-HTTP",
            origin="slack",
            name="inc-0100-db-pool",
            started_at=T_START + timedelta(days=1),
            created_at=T_START + timedelta(days=1),
            trigger_class="human",
            trigger_source="slack_mention",
        )
    )
    store.add_investigation(
        InvestigationRecord(
            id="inv-http-2",
            org_id=ORG_A,
            owner_id=admin.id,
            starter_id=admin.id,
            slack_channel_id="C-HTTP",
            origin="web",
            name="inc-0101-stale-prices",
            started_at=T_START + timedelta(days=3),
            created_at=T_START + timedelta(days=3),
            trigger_class="human",
            trigger_source="web",
        )
    )
    store.add_investigation(
        InvestigationRecord(
            id="inv-http-3",
            org_id=ORG_A,
            starter_id=None,
            slack_channel_id="C-ALERT",
            origin="slack",
            name="inc-0102-alert",
            started_at=T_START + timedelta(days=5),
            created_at=T_START + timedelta(days=5),
            trigger_class="auto",
            trigger_source="alert",
        )
    )
    return app, store, admin, member


def _client_for(app, user=None) -> TestClient:
    client = TestClient(app, base_url="http://localhost:3100", follow_redirects=False)
    if user is not None:
        token = app.state.sessions.start(user, auth_method="local")
        client.cookies.set("cinipal_session", token)
        client.cookies.set("cinipal_csrf", "csrf-tok")
    return client


@pytest.mark.parametrize("path", ["/admin/analytics/sessions", "/api/v1/analytics/sessions"])
def test_analytics_sessions_route_auth_sorting_and_fields(control_world, path):
    app, _, admin, member = control_world

    assert _client_for(app).get(path).status_code == 401
    assert _client_for(app, member).get(path).status_code == 403

    admin_client = _client_for(app, admin)
    resp = admin_client.get(path, params={"metric": "sessions", "window": "7d", "sort": "-started_at"})
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store"
    body = resp.json()
    assert body["total"] == 3
    items = body["items"]
    assert [i["id"] for i in items] == ["inv-http-3", "inv-http-2", "inv-http-1"]
    assert items[0]["investigation_name"] == "inc-0102-alert"
    assert items[0]["user"] is None
    assert items[0]["origin"] == "slack"
    assert items[0]["started_at"].endswith("Z")
    assert items[1]["user"] == "admin@acme.test"
    assert items[1]["origin"] == "web"
    assert items[2]["user"] == "member@acme.test"

    # Ascending sort
    asc = admin_client.get(path, params={"metric": "sessions", "window": "7d", "sort": "started_at"})
    assert asc.status_code == 200
    assert [i["id"] for i in asc.json()["items"]] == ["inv-http-1", "inv-http-2", "inv-http-3"]

    # Origin filter
    web_only = admin_client.get(path, params={"metric": "origin:web", "window": "7d"})
    assert web_only.status_code == 200
    assert [i["id"] for i in web_only.json()["items"]] == ["inv-http-2"]

    # Invalid metric / sort / window -> 400
    assert admin_client.get(path, params={"metric": "bogus"}).status_code == 400
    assert admin_client.get(path, params={"sort": "invalid"}).status_code == 400
    assert admin_client.get(path, params={"window": "bogus"}).status_code == 400


def test_analytics_summary_route_matches_drilldown(control_world):
    app, _, admin, member = control_world
    assert _client_for(app, member).get("/admin/analytics/summary").status_code == 403

    admin_client = _client_for(app, admin)
    summary_resp = admin_client.get("/admin/analytics/summary", params={"window": "7d"})
    assert summary_resp.status_code == 200
    summary = summary_resp.json()["metrics"]
    assert summary["sessions"]["current"] == 3
    assert summary["active_users"]["current"] == 2
    assert summary["by_origin"]["current"] == {"slack": 2, "web": 1, "api": 0, "mcp": 0}


# ---------- Real Postgres integration check (runs when DATABASE_URL is set) ----------


def test_analytics_queries_and_migration_against_postgres():
    """Verify migration 1210 and all Postgres analytics queries against a live DB."""
    db_url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not db_url:
        pytest.skip("Postgres not configured in test compose (set TEST_DATABASE_URL or DATABASE_URL)")

    from app.store import PostgresStore

    migrate.apply_migrations(db_url, ROOT / "db" / "migrations")
    pg = PostgresStore(db_url)
    org_a = str(uuid.uuid4())
    org_b = str(uuid.uuid4())
    u_alice = str(uuid.uuid4())
    u_bob = str(uuid.uuid4())
    with pg.connection() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO orgs (id, org_id, name) VALUES (%s, %s, %s)", (org_a, org_a, f"Org A {org_a[:8]}"))
        cur.execute("INSERT INTO orgs (id, org_id, name) VALUES (%s, %s, %s)", (org_b, org_b, f"Org B {org_b[:8]}"))
        cur.execute(
            "INSERT INTO users (id, org_id, email, role) VALUES (%s, %s, %s, 'admin')",
            (u_alice, org_a, f"alice-{org_a[:8]}@acme.test"),
        )
        cur.execute(
            "INSERT INTO users (id, org_id, email, role) VALUES (%s, %s, %s, 'member')",
            (u_bob, org_a, f"bob-{org_a[:8]}@acme.test"),
        )

    # Previous window: Alice (slack)
    investigations.create_investigation(
        pg,
        org_a,
        slack_channel_id="C-OPS",
        thread_ts="100.1",
        trigger_class="human",
        trigger_source="slack_mention",
        starter_id=u_alice,
        origin="slack",
        name="inc-prev-1",
        started_at=T_PREV_START + timedelta(days=1),
    )
    # Current window: Alice (web), Bob (api), Alert (slack, starter_id=None)
    investigations.create_investigation(
        pg,
        org_a,
        slack_channel_id="C-OPS",
        thread_ts="101.1",
        trigger_class="human",
        trigger_source="web",
        starter_id=u_alice,
        origin="web",
        name="inc-cur-web",
        started_at=T_START,
    )
    investigations.create_investigation(
        pg,
        org_a,
        slack_channel_id="C-PAY",
        thread_ts="102.1",
        trigger_class="human",
        trigger_source="api_user",
        starter_id=u_bob,
        origin="api",
        name="inc-cur-api",
        started_at=T_START + timedelta(days=2),
    )
    investigations.create_investigation(
        pg,
        org_a,
        slack_channel_id="C-ALERTS",
        thread_ts="103.1",
        trigger_class="auto",
        trigger_source="alert",
        starter_id=None,
        origin="slack",
        name="inc-cur-alert",
        started_at=T_START + timedelta(days=4),
    )
    # Exact end boundary -> excluded
    investigations.create_investigation(
        pg,
        org_a,
        slack_channel_id="C-OPS",
        thread_ts="104.1",
        trigger_class="human",
        trigger_source="api_user",
        starter_id=u_bob,
        origin="mcp",
        name="inc-at-end",
        started_at=T_END,
    )
    # Different org -> excluded from org_a
    investigations.create_investigation(
        pg,
        org_b,
        slack_channel_id="C-OTHER",
        thread_ts="105.1",
        trigger_class="auto",
        trigger_source="alert",
        starter_id=None,
        origin="slack",
        name="inc-other-org",
        started_at=T_START + timedelta(days=1),
    )

    summary = get_analytics_summary(pg, org_a, T_START, T_END)
    m = summary["metrics"]
    assert m["sessions"] == {"current": 3, "previous": 1}
    assert m["active_users"] == {"current": 2, "previous": 1}
    assert m["new_users"] == {"current": 1, "previous": 1}
    assert m["by_origin"]["current"] == {"slack": 1, "web": 1, "api": 1, "mcp": 0}
    assert sum(m["by_origin"]["current"].values()) == m["sessions"]["current"]
    assert [u["name"] for u in m["top_users"]["current"]] == [f"alice-{org_a[:8]}@acme.test", f"bob-{org_a[:8]}@acme.test"]
    assert [c["name"] for c in m["top_channels"]["current"]] == ["C-ALERTS", "C-OPS", "C-PAY"]

    cur_sessions = list_metric_sessions(pg, org_a, metric="sessions", start=T_START, end=T_END)
    assert len(cur_sessions) == 3
    assert [s["investigation_name"] for s in cur_sessions] == ["inc-cur-alert", "inc-cur-api", "inc-cur-web"]
    assert len(list_metric_sessions(pg, org_a, metric="new_users", start=T_START, end=T_END)) == 1
    assert len(list_metric_sessions(pg, org_a, metric="origin:api", start=T_START, end=T_END)) == 1
    assert len(list_metric_sessions(pg, org_a, metric=f"user:{u_alice}", start=T_START, end=T_END)) == 1
    assert len(list_metric_sessions(pg, org_a, metric="channel:C-OPS", start=T_START, end=T_END)) == 1

