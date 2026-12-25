"""M12-14 tests: Admin event log and audit read API (REQ-API-028, REQ-API-040)."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from api.errors import ApiError, ErrorCode
from app import audit as audit_model
from app.store import audit as store_audit
from control.api.events import (
    DEFAULT_EVENT_WINDOW,
    EVENTS_RATE_LIMIT,
    EVENTS_RATE_WINDOW_SECONDS,
    MAX_EVENT_WINDOW,
    parse_iso_utc,
    resolve_time_range,
)
from control.app import create_app
from control.auth import generate_api_key, hash_api_key, key_prefix
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.ratelimit import MemoryRateLimiter, PostgresRateLimiter
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, ApiKey, MemoryAuthStore

ORG_B = "00000000-0000-4000-8000-000000000002"


class FakeClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.now = start or datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


class _FakeCursorResult:
    def __init__(self, row=None) -> None:
        self._row = row

    def fetchone(self):
        return self._row


class _FakePostgresConn:
    """In-memory simulation of Postgres `rate_limit_hits` SQL executed by PostgresRateLimiter."""

    def __init__(self, hits: list[dict]) -> None:
        self._hits = hits
        self.locks: list[str] = []

    def execute(self, query: str, params=()):
        q = " ".join(query.split())
        if q.startswith("SELECT pg_advisory_xact_lock"):
            self.locks.append(params[0])
            return _FakeCursorResult()
        if q.startswith("DELETE FROM rate_limit_hits"):
            org_id, token_id, cutoff = params
            self._hits[:] = [
                h for h in self._hits
                if not (h["org_id"] == org_id and h["token_id"] == token_id and h["hit_at"] <= cutoff)
            ]
            return _FakeCursorResult()
        if q.startswith("SELECT count(*) AS cnt"):
            org_id, token_id, cutoff = params
            matching = [
                h["hit_at"] for h in self._hits
                if h["org_id"] == org_id and h["token_id"] == token_id and h["hit_at"] > cutoff
            ]
            return _FakeCursorResult({"cnt": len(matching), "oldest": min(matching) if matching else None})
        if q.startswith("INSERT INTO rate_limit_hits"):
            org_id, token_id, hit_at = params
            self._hits.append({"org_id": org_id, "token_id": token_id, "hit_at": hit_at})
            return _FakeCursorResult()
        raise AssertionError(f"Unexpected SQL: {query}")


class _FakePostgresDb:
    is_memory = False

    def __init__(self) -> None:
        self.hits: list[dict] = []
        self.locks: list[str] = []

    @contextmanager
    def connection(self):
        conn = _FakePostgresConn(self.hits)
        yield conn
        self.locks.extend(conn.locks)


class EventsWorld:
    def __init__(self, tmp_path, *, org_id: str = DEFAULT_ORG_ID) -> None:
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.clock = FakeClock()
        self.store = MemoryAuthStore()
        self.store.upsert_org(ORG_B, "org-b")
        self.store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True, oidc_enabled=True)
        self.settings = Settings(
            public_url="http://localhost:3100",
            dev_insecure_cookies=True,
            web_dist=tmp_path,
        )
        self.app = create_app(self.settings, self.store, org_id, clock=self.clock)
        assert check_route_permissions(self.app) == []

        self.admin = self.store.create_local_user(
            DEFAULT_ORG_ID, "admin@example.test", hash_password("admin-pass-1234"), role="admin",
        )
        self.admin_b = self.store.create_local_user(
            DEFAULT_ORG_ID, "admin-b@example.test", hash_password("admin-b-pass-1234"), role="admin",
        )
        self.member = self.store.create_local_user(
            DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"), role="member",
        )

    def make_key(self, user, kind: str = "personal") -> str:
        plain = generate_api_key(kind)
        self.store.add_api_key(ApiKey(
            id=f"key-{kind}-{len(self.store.api_keys) + 1}",
            org_id=user.org_id,
            kind=kind,
            owner_user_id=user.id,
            prefix=key_prefix(plain),
            key_hash=hash_api_key(plain),
            created_by=user.id,
            created_at=self.clock(),
        ))
        return plain

    def session_client(self, user) -> TestClient:
        token = self.app.state.sessions.start(user, auth_method="local")
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        client.cookies.set("cinipal_session", token)
        client.cookies.set("cinipal_csrf", "csrf-tok")
        return client

    def seed_event(
        self,
        *,
        org_id: str = DEFAULT_ORG_ID,
        time: datetime,
        category: str = "action",
        activity_type: str = "action_executed",
        actor_type: str = "user",
        actor_id: str | None = "U-ADMIN-1",
        actor_surface: str | None = "slack",
        action_id: str | None = None,
        tool: str | None = None,
        integration_key: str | None = None,
        permission: str | None = None,
        requester_id: str | None = None,
        approver_id: str | None = None,
        policy_applied: str | None = None,
        origin: str | None = None,
        alert_id: str | None = None,
        outcome: str | None = None,
        event_id: str | None = None,
    ) -> dict:
        kwargs = dict(
            org_id=org_id,
            time=time,
            category=category,
            activity_type=activity_type,
            actor_type=actor_type,
            actor_id=actor_id,
            actor_surface=actor_surface,
            action_id=action_id,
            tool=tool,
            integration_key=integration_key,
            permission=permission,
            requester_id=requester_id,
            approver_id=approver_id,
            policy_applied=policy_applied,
            origin=origin,
            alert_id=alert_id,
            outcome=outcome,
        )
        if event_id is not None:
            kwargs["event_id"] = event_id
        row = audit_model.AuditEvent(**kwargs).to_row()
        store_audit.insert_audit_events(self.store.db, [row])
        return row


@pytest.fixture()
def world(tmp_path):
    return EventsWorld(tmp_path)


# --- Unit tests: range validation (REQ-API-040) ---


def test_resolve_time_range_defaults_to_last_24_hours():
    now = datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)
    start, end = resolve_time_range(None, None, now=now)
    assert end == now
    assert start == now - DEFAULT_EVENT_WINDOW
    assert end - start == timedelta(hours=24)


def test_resolve_time_range_one_sided_bounds():
    now = datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)

    # Only start_time -> end defaults to now.
    start, end = resolve_time_range("2026-12-23T20:00:00Z", None, now=now)
    assert start == datetime(2026, 12, 23, 20, 0, tzinfo=timezone.utc)
    assert end == now

    # Only end_time -> start defaults to end - 24h.
    start2, end2 = resolve_time_range(None, "2026-12-20T12:00:00+02:00", now=now)
    assert end2 == datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
    assert start2 == end2 - timedelta(hours=24)


def test_resolve_time_range_exact_7_day_boundary_allowed():
    now = datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)
    start, end = resolve_time_range("2026-12-18T20:00:00Z", "2026-12-25T20:00:00Z", now=now)
    assert end - start == MAX_EVENT_WINDOW


def test_resolve_time_range_over_7_days_returns_400():
    now = datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)
    with pytest.raises(ApiError) as exc_info:
        resolve_time_range("2026-12-18T19:59:59Z", "2026-12-25T20:00:00Z", now=now)
    assert exc_info.value.status == 400
    assert exc_info.value.code == ErrorCode.invalid_argument

    # Only start_time older than 7 days before now also exceeds 7 days.
    with pytest.raises(ApiError) as exc_info_single:
        resolve_time_range("2026-12-18T19:59:59Z", None, now=now)
    assert exc_info_single.value.status == 400
    assert exc_info_single.value.code == ErrorCode.invalid_argument


def test_resolve_time_range_reversed_returns_400():
    now = datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)
    with pytest.raises(ApiError) as exc_info:
        resolve_time_range("2026-12-25T20:00:00Z", "2026-12-25T19:59:59Z", now=now)
    assert exc_info.value.status == 400
    assert exc_info.value.code == ErrorCode.invalid_argument

    # start_time in the future with no end_time is reversed relative to now.
    with pytest.raises(ApiError) as exc_info_future:
        resolve_time_range("2026-12-25T21:00:00Z", None, now=now)
    assert exc_info_future.value.status == 400
    assert exc_info_future.value.code == ErrorCode.invalid_argument


def test_parse_iso_utc_rejects_invalid_and_normalizes_offsets():
    parsed = parse_iso_utc("2026-12-25T22:00:00+02:00", "start_time")
    assert parsed == datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)

    for bad in ("", "   ", "not-a-timestamp", "2026-13-45T99:00:00Z"):
        with pytest.raises(ApiError) as exc_info:
            parse_iso_utc(bad, "start_time")
        assert exc_info.value.status == 400
        assert exc_info.value.code == ErrorCode.invalid_argument


# --- Unit tests: 100 req/min rate limiter with fake clock (REQ-API-028) ---


@pytest.mark.parametrize("backend", ["memory", "postgres"])
def test_events_rate_limiter_100_pass_101st_refused_and_window_reset(backend):
    clock = FakeClock()
    if backend == "memory":
        limiter = MemoryRateLimiter(limit=EVENTS_RATE_LIMIT, window_seconds=EVENTS_RATE_WINDOW_SECONDS)
    else:
        db = _FakePostgresDb()
        limiter = PostgresRateLimiter(db, limit=EVENTS_RATE_LIMIT, window_seconds=EVENTS_RATE_WINDOW_SECONDS)

    for idx in range(100):
        decision = limiter.check(DEFAULT_ORG_ID, "events:key:admin-1", clock())
        assert decision.allowed is True
        assert decision.remaining == 99 - idx
        assert decision.retry_after is None

    # 101st request in the same minute is refused with Retry-After = 60.
    refused = limiter.check(DEFAULT_ORG_ID, "events:key:admin-1", clock())
    assert refused.allowed is False
    assert refused.remaining == 0
    assert refused.retry_after == 60

    # A different token has its own independent 100/min quota.
    other = limiter.check(DEFAULT_ORG_ID, "events:key:admin-2", clock())
    assert other.allowed is True
    assert other.remaining == 99

    # After 30 seconds, still refused with Retry-After = 30.
    clock.advance(seconds=30)
    mid = limiter.check(DEFAULT_ORG_ID, "events:key:admin-1", clock())
    assert mid.allowed is False
    assert mid.retry_after == 30

    # At 60 seconds, the window resets and requests succeed again.
    clock.advance(seconds=30)
    reset = limiter.check(DEFAULT_ORG_ID, "events:key:admin-1", clock())
    assert reset.allowed is True
    assert reset.remaining == 99

    if backend == "postgres":
        assert len(db.locks) > 0


def test_create_app_uses_postgres_rate_limiter_when_store_is_postgres_backed(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    store = MemoryAuthStore()
    store.db = _FakePostgresDb()
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, store, DEFAULT_ORG_ID)
    assert isinstance(app.state.events_rate_limiter, PostgresRateLimiter)
    assert app.state.events_rate_limiter.limit == 100
    assert app.state.events_rate_limiter.window_seconds == 60


# --- Integration tests: GET /api/v1/events ---


def test_events_api_requires_admin_returns_401_and_403(world):
    client = TestClient(world.app, base_url=world.settings.public_url)
    member_key = world.make_key(world.member, "personal")
    admin_key = world.make_key(world.admin, "personal")

    # Unauthenticated -> 401.
    anon = client.get("/api/v1/events")
    assert anon.status_code == 401
    assert anon.json()["error"]["code"] == "unauthenticated"

    # Non-admin Bearer token -> 403.
    member_resp = client.get("/api/v1/events", headers={"Authorization": f"Bearer {member_key}"})
    assert member_resp.status_code == 403
    assert member_resp.json()["error"]["code"] == "permission_denied"

    # Non-admin web session -> 403.
    member_browser = world.session_client(world.member)
    assert member_browser.get("/api/v1/events").status_code == 403

    # Admin Bearer token -> 200.
    admin_resp = client.get("/api/v1/events", headers={"Authorization": f"Bearer {admin_key}"})
    assert admin_resp.status_code == 200

    # Admin web session -> 200.
    admin_browser = world.session_client(world.admin)
    assert admin_browser.get("/api/v1/events").status_code == 200


def test_events_api_newest_first_fields_and_filters(world):
    now = world.clock()
    # Event older than 24h (outside default window, inside 7d window).
    ev_old = world.seed_event(
        time=now - timedelta(hours=30),
        category="investigation",
        activity_type="agent_started",
        actor_type="agent",
        actor_id=None,
        actor_surface=None,
    )
    # Two events inside the default 24h window.
    ev_mid = world.seed_event(
        time=now - timedelta(hours=3),
        category="action",
        activity_type="action_proposed",
        actor_type="agent",
        actor_id=None,
        actor_surface=None,
        action_id="prop-1",
        tool="restart_worker",
        integration_key="orders-sync",
        permission="needs_approval",
        requester_id="U-REQ-1",
        policy_applied="default-policy",
        origin="slack",
        alert_id="alert-42",
    )
    ev_new = world.seed_event(
        time=now - timedelta(minutes=10),
        category="action",
        activity_type="action_executed",
        actor_type="user",
        actor_id="U-APP-1",
        actor_surface="slack",
        action_id="prop-1",
        tool="restart_worker",
        integration_key="orders-sync",
        permission="needs_approval",
        requester_id="U-REQ-1",
        approver_id="U-APP-1",
        policy_applied="default-policy",
        origin="slack",
        alert_id="alert-42",
        outcome="applied",
    )
    # Event in another org must never leak.
    world.seed_event(
        org_id=ORG_B,
        time=now - timedelta(minutes=5),
        category="action",
        activity_type="action_executed",
    )

    admin_key = world.make_key(world.admin, "personal")
    client = TestClient(world.app, base_url=world.settings.public_url)
    headers = {"Authorization": f"Bearer {admin_key}"}

    # Default window (last 24h): newest first, excludes ev_old (30h ago) and ORG_B.
    resp = client.get("/api/v1/events", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    assert [item["event_id"] for item in body["items"]] == [ev_new["event_id"], ev_mid["event_id"]]
    assert body["total"] == 2
    assert body["start_time"] == (now - timedelta(hours=24)).isoformat()
    assert body["end_time"] == now.isoformat()

    # Verify M12-01 fields are present on returned events.
    first = body["items"][0]
    assert first["event_id"] == ev_new["event_id"]
    assert first["category"] == "action"
    assert first["activity_type"] == "action_executed"
    assert first["actor"] == "U-APP-1"
    assert first["action_id"] == "prop-1"
    assert first["proposal_id"] == "prop-1"
    assert first["tool"] == "restart_worker"
    assert first["integration_key"] == "orders-sync"
    assert first["permission"] == "needs_approval"
    assert first["requester_id"] == "U-REQ-1"
    assert first["approver_id"] == "U-APP-1"
    assert first["policy_applied"] == "default-policy"
    assert first["origin"] == "slack"
    assert first["alert_id"] == "alert-42"
    assert first["outcome"] == "applied"

    second = body["items"][1]
    assert second["actor"] == "agent"  # actor falls back to actor_type when actor_id is None

    # Filter by `type` (activity_type).
    resp_type = client.get("/api/v1/events", params={"type": "action_proposed"}, headers=headers)
    assert resp_type.status_code == 200
    assert [item["event_id"] for item in resp_type.json()["items"]] == [ev_mid["event_id"]]

    # Filter by explicit `start_time` and `end_time` covering 48h (includes ev_old, excludes ev_new).
    resp_range = client.get(
        "/api/v1/events",
        params={
            "start_time": (now - timedelta(hours=36)).isoformat(),
            "end_time": (now - timedelta(hours=1)).isoformat(),
        },
        headers=headers,
    )
    assert resp_range.status_code == 200
    assert [item["event_id"] for item in resp_range.json()["items"]] == [ev_mid["event_id"], ev_old["event_id"]]


def test_events_api_range_errors_return_400(world):
    now = world.clock()
    admin_key = world.make_key(world.admin, "personal")
    client = TestClient(world.app, base_url=world.settings.public_url)
    headers = {"Authorization": f"Bearer {admin_key}"}

    # Over 7 days -> 400.
    over_7d = client.get(
        "/api/v1/events",
        params={
            "start_time": (now - timedelta(days=7, seconds=1)).isoformat(),
            "end_time": now.isoformat(),
        },
        headers=headers,
    )
    assert over_7d.status_code == 400
    assert over_7d.json()["error"]["code"] == "invalid_argument"

    # Reversed range -> 400.
    reversed_resp = client.get(
        "/api/v1/events",
        params={
            "start_time": now.isoformat(),
            "end_time": (now - timedelta(hours=1)).isoformat(),
        },
        headers=headers,
    )
    assert reversed_resp.status_code == 400
    assert reversed_resp.json()["error"]["code"] == "invalid_argument"

    # Invalid timestamp -> 400.
    bad_ts = client.get("/api/v1/events", params={"start_time": "not-a-date"}, headers=headers)
    assert bad_ts.status_code == 400
    assert bad_ts.json()["error"]["code"] == "invalid_argument"

    # Empty type -> 400.
    bad_type = client.get("/api/v1/events", params={"type": "   "}, headers=headers)
    assert bad_type.status_code == 400
    assert bad_type.json()["error"]["code"] == "invalid_argument"


def test_events_api_rate_limit_100_pass_101st_returns_429_and_resets(world):
    admin_key_a = world.make_key(world.admin, "personal")
    admin_key_b = world.make_key(world.admin_b, "personal")
    client = TestClient(world.app, base_url=world.settings.public_url)

    for _ in range(100):
        resp = client.get("/api/v1/events", headers={"Authorization": f"Bearer {admin_key_a}"})
        assert resp.status_code == 200

    # 101st request in the same minute returns 429 with Retry-After header and error envelope.
    throttled = client.get("/api/v1/events", headers={"Authorization": f"Bearer {admin_key_a}"})
    assert throttled.status_code == 429
    retry_after = int(throttled.headers["retry-after"])
    assert 1 <= retry_after <= 60
    assert throttled.json()["error"]["code"] == "resource_exhausted"
    assert throttled.json()["error"]["retry_after"] == retry_after

    # A second admin token is unaffected.
    other = client.get("/api/v1/events", headers={"Authorization": f"Bearer {admin_key_b}"})
    assert other.status_code == 200

    # Advancing the fake clock by 60 seconds resets the window for token A.
    world.clock.advance(seconds=60)
    recovered = client.get("/api/v1/events", headers={"Authorization": f"Bearer {admin_key_a}"})
    assert recovered.status_code == 200
