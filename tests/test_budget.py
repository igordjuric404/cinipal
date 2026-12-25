"""Tests for M02-11: Investigation budgets and limits (REQ-INT-291)."""

from __future__ import annotations

import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from connector.app import budget, judge
from connector.app.eventlog import EventLog
from connector.app.flow import Flow
from connector.app.store import DEFAULT_ORG_ID, MemoryStore, PostgresStore
from connector.app.store.db import create_org
from connector.app.store.migrate import apply_migrations
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import MemoryAuthStore

BASE_TIME = datetime(2026, 12, 25, 10, 15, 0, tzinfo=timezone.utc)


class FakeSlack:
    def __init__(self) -> None:
        self.joined: list[str] = []
        self.posts: list[dict] = []
        self.ephemerals: list[dict] = []
        self._seq = 0

    def conversations_join(self, *, channel: str):
        self.joined.append(channel)
        return {"ok": True}

    def conversations_history(self, *, channel: str, limit: int = 20):
        return {"messages": [{"ts": "100.1", "text": "alert fired", "bot_id": "B_STANDIN"}]}

    def chat_postMessage(self, *, channel: str, text: str, blocks=None, thread_ts: str | None = None):
        self._seq += 1
        ts = f"1000.{self._seq}"
        self.posts.append(
            {"channel": channel, "text": text, "blocks": blocks, "thread_ts": thread_ts, "ts": ts}
        )
        return {"ok": True, "ts": ts}

    def chat_postEphemeral(self, *, channel: str, user: str, text: str, blocks=None):
        self.ephemerals.append({"channel": channel, "user": user, "text": text, "blocks": blocks})
        return {"ok": True}

    def chat_update(self, *, channel: str, ts: str, text: str, blocks=None):
        return {"ok": True, "ts": ts}


class Clock:
    def __init__(self, start: datetime = BASE_TIME) -> None:
        self.now = start

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


class BudgetSettingsWorld:
    def __init__(self, tmp_path) -> None:
        (tmp_path / "index.html").write_text("<title>Cinipal</title>")
        self.clock = Clock()
        self.auth_store = MemoryAuthStore()
        self.auth_store.set_org_sign_in(DEFAULT_ORG_ID, local_sign_in_enabled=True)
        self.budget_store = MemoryStore()
        self.settings = Settings(
            public_url="http://localhost:3100",
            dev_insecure_cookies=True,
            web_dist=tmp_path,
        )
        self.app = create_app(
            self.settings,
            self.auth_store,
            DEFAULT_ORG_ID,
            clock=self.clock,
            limit_store=self.budget_store,
        )
        assert check_route_permissions(self.app) == []
        self.admin = self.auth_store.create_local_user(
            DEFAULT_ORG_ID, "admin@example.test", hash_password("admin-pass-1234"), role="admin"
        )
        self.member = self.auth_store.create_local_user(
            DEFAULT_ORG_ID, "member@example.test", hash_password("member-pass-1234"), role="member"
        )

    def sign_in_browser(self, email: str, password: str) -> tuple[TestClient, str]:
        client = TestClient(self.app, base_url=self.settings.public_url, follow_redirects=False)
        assert client.get("/auth/providers").status_code == 200
        csrf = client.cookies.get("cinipal_csrf", "")
        resp = client.post(
            "/auth/local/login",
            json={"email": email, "password": password},
            headers={"X-CSRF-Token": csrf},
        )
        assert resp.status_code == 200
        return client, client.cookies.get("cinipal_csrf", "")


def test_default_limits_and_turn_class_assignment():
    store = MemoryStore()
    limits = budget.get_usage_limits(store, DEFAULT_ORG_ID)
    assert limits == {
        "triage": {"hour": 250, "day": 750},
        "deep": {"hour": 30, "day": 100},
    }

    assert budget.class_for_turn("triage") == "triage"
    for turn in ("investigate", "verify", "ask", "runbook"):
        assert budget.class_for_turn(turn) == "deep"

    with pytest.raises(ValueError):
        budget.class_for_turn("unknown")


def test_triage_and_deep_counts_are_separate():
    store = MemoryStore()
    budget.set_usage_limits(
        store,
        DEFAULT_ORG_ID,
        {"triage": {"hour": 2, "day": 5}, "deep": {"hour": 1, "day": 3}},
    )

    assert budget.check_and_take(store, DEFAULT_ORG_ID, "deep", now=BASE_TIME).allowed is True
    refused_deep = budget.check_and_take(store, DEFAULT_ORG_ID, "deep", now=BASE_TIME)
    assert refused_deep.refused is True
    assert refused_deep.window == "hour"
    assert refused_deep.limit == 1

    # Deep exhaustion does not affect triage.
    assert budget.check_and_take(store, DEFAULT_ORG_ID, "triage", now=BASE_TIME).allowed is True
    assert budget.check_and_take(store, DEFAULT_ORG_ID, "triage", now=BASE_TIME).allowed is True
    refused_triage = budget.check_and_take(store, DEFAULT_ORG_ID, "triage", now=BASE_TIME)
    assert refused_triage.refused is True
    assert refused_triage.window == "hour"
    assert refused_triage.limit == 2

    usage = budget.get_budget_usage(store, DEFAULT_ORG_ID, now=BASE_TIME)
    assert usage["deep"]["hour"]["count"] == 1
    assert usage["deep"]["day"]["count"] == 1
    assert usage["triage"]["hour"]["count"] == 2
    assert usage["triage"]["day"]["count"] == 2


def test_31st_deep_investigation_in_hour_is_refused_and_skips_agent_turn():
    store = MemoryStore()
    slack = FakeSlack()
    events = EventLog(store=store)
    clock = Clock(BASE_TIME)
    flow = Flow(slack, "U_BOT", "B_BOT", events, store=store, clock=clock)

    agent_calls: list[tuple[str, str]] = []

    def fake_agent_turn(cid, turn, prompt, schema, resume=None, on_line=None, timeout=None,
                        investigation_id=None, trigger_class=None):
        agent_calls.append((cid, turn))
        return {
            "session_id": f"sess-{cid}",
            "result": {
                "root_cause": "test",
                "summary": "ok",
                "evidence": [],
                "runbook": None,
                "fix": None,
            },
        }

    flow.agent_turn = fake_agent_turn  # type: ignore[method-assign]

    for idx in range(30):
        flow.run_incident(f"C{idx:03d}", f"inc-{idx:04d}-staleprices")

    assert len(agent_calls) == 30

    # 31st deep investigation in the same hour is refused.
    flow.run_incident("C030", "inc-0030-staleprices")

    # Refused investigation must NOT call agent_turn.
    assert len(agent_calls) == 30

    refused_events = [
        e for e in events.get("C030") if e.get("type") == "investigation_refused"
    ]
    assert len(refused_events) == 1
    ev = refused_events[0]["data"]
    assert ev["reason"] == "budget_exceeded"
    assert ev["budget_class"] == "deep"
    assert ev["window"] == "hour"
    assert ev["limit"] == 30

    # Refusal message posted to channel.
    refusal_posts = [p for p in slack.posts if p["channel"] == "C030"]
    assert len(refusal_posts) == 1
    assert "30/hour" in refusal_posts[0]["text"]


def test_751st_triage_investigation_in_day_is_refused_with_mocked_time():
    store = MemoryStore()
    day_start = datetime(2026, 12, 25, 0, 5, 0, tzinfo=timezone.utc)

    # Spread 750 triage investigations across 3 distinct UTC hours (250 each)
    # so the 250/hour limit is never hit before the 750/day limit.
    for hour in range(3):
        t = day_start + timedelta(hours=hour)
        for _ in range(250):
            res = budget.check_and_take(store, DEFAULT_ORG_ID, "triage", now=t)
            assert res.allowed is True

    # 751st in hour 3 of the same UTC day is refused on the day window.
    t_fourth_hour = day_start + timedelta(hours=3)
    refused = budget.check_and_take(store, DEFAULT_ORG_ID, "triage", now=t_fourth_hour)
    assert refused.refused is True
    assert refused.window == "day"
    assert refused.limit == 750
    assert refused.count == 750

    # Neither counter was incremented by the refused call.
    usage = budget.get_budget_usage(store, DEFAULT_ORG_ID, now=t_fourth_hour)
    assert usage["triage"]["hour"]["count"] == 0
    assert usage["triage"]["day"]["count"] == 750

    # Next UTC day resets the daily counter and allows triage again.
    next_day = day_start + timedelta(days=1)
    allowed_next = budget.check_and_take(store, DEFAULT_ORG_ID, "triage", now=next_day)
    assert allowed_next.allowed is True


def test_settings_usage_api_admin_only_and_persistence(tmp_path):
    world = BudgetSettingsWorld(tmp_path)
    anon = TestClient(world.app, base_url=world.settings.public_url)

    assert anon.get("/settings/usage").status_code == 401
    assert anon.put("/settings/usage", json={"deep": {"hour": 10}}).status_code == 401

    # Non-admin member gets 403 on both GET and PUT /settings/usage.
    member_client, member_csrf = world.sign_in_browser("member@example.test", "member-pass-1234")
    assert member_client.get("/settings/usage").status_code == 403
    put_member = member_client.put(
        "/settings/usage",
        json={"usage_limits": {"deep": {"hour": 10, "day": 50}}},
        headers={"X-CSRF-Token": member_csrf},
    )
    assert put_member.status_code == 403
    assert put_member.json()["error"]["code"] == "permission_denied"

    # Admin reads defaults via GET /settings/usage.
    admin_client, admin_csrf = world.sign_in_browser("admin@example.test", "admin-pass-1234")
    get_resp = admin_client.get("/settings/usage")
    assert get_resp.status_code == 200
    data = get_resp.json()
    assert data["usage_limits"] == {
        "triage": {"hour": 250, "day": 750},
        "deep": {"hour": 30, "day": 100},
    }
    assert data["usage"]["deep"]["hour"]["count"] == 0
    assert data["usage"]["deep"]["hour"]["limit"] == 30

    # Admin updates limits via PUT /settings/usage.
    put_resp = admin_client.put(
        "/settings/usage",
        json={"usage_limits": {"deep": {"hour": 2, "day": 5}}},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert put_resp.status_code == 200
    updated = put_resp.json()
    assert updated["usage_limits"] == {
        "triage": {"hour": 250, "day": 750},
        "deep": {"hour": 2, "day": 5},
    }

    # Updated limits take effect immediately in check_and_take.
    assert budget.check_and_take(world.budget_store, DEFAULT_ORG_ID, "deep", now=world.clock()).allowed is True
    assert budget.check_and_take(world.budget_store, DEFAULT_ORG_ID, "deep", now=world.clock()).allowed is True
    third = budget.check_and_take(world.budget_store, DEFAULT_ORG_ID, "deep", now=world.clock())
    assert third.refused is True
    assert third.window == "hour"
    assert third.limit == 2

    # Validation errors return 400.
    bad = admin_client.put(
        "/settings/usage",
        json={"usage_limits": {"deep": {"hour": -1}}},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert bad.status_code == 400
    bad_bool = admin_client.put(
        "/settings/usage",
        json={"usage_limits": {"deep": {"hour": True}}},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert bad_bool.status_code == 400
    bad_cls = admin_client.put(
        "/settings/usage",
        json={"usage_limits": {"other": {"hour": 5}}},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert bad_cls.status_code == 400

    # /api/v1/settings/usage alias works identically.
    v1_resp = admin_client.get("/api/v1/settings/usage")
    assert v1_resp.status_code == 200
    assert v1_resp.json()["usage"]["deep"]["hour"]["count"] == 2


def test_concurrent_check_and_take_memory_allows_exactly_one_at_limit():
    store = MemoryStore()
    budget.set_usage_limits(store, DEFAULT_ORG_ID, {"deep": {"hour": 5, "day": 100}})
    for _ in range(4):
        assert budget.check_and_take(store, DEFAULT_ORG_ID, "deep", now=BASE_TIME).allowed is True

    barrier = threading.Barrier(2)

    def attempt() -> budget.BudgetCheckResult:
        barrier.wait()
        return budget.check_and_take(store, DEFAULT_ORG_ID, "deep", now=BASE_TIME)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))

    allowed = [r for r in results if r.allowed]
    refused = [r for r in results if r.refused]
    assert len(allowed) == 1
    assert len(refused) == 1
    assert refused[0].window == "hour"
    assert refused[0].limit == 5


def _postgres_dsn() -> str | None:
    return os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")


@pytest.mark.skipif(not _postgres_dsn(), reason="requires TEST_DATABASE_URL or DATABASE_URL")
def test_concurrent_check_and_take_postgres_allows_exactly_one_at_limit():
    dsn = _postgres_dsn()
    assert dsn is not None
    apply_migrations(dsn)
    store = PostgresStore(dsn)
    org = create_org(store, f"budget-concurrency-{uuid.uuid4().hex[:12]}")
    org_id = org["id"]

    budget.set_usage_limits(store, org_id, {"deep": {"hour": 5, "day": 100}}, updated_by="test")
    for _ in range(4):
        assert budget.check_and_take(store, org_id, "deep", now=BASE_TIME).allowed is True

    barrier = threading.Barrier(2)

    def attempt() -> budget.BudgetCheckResult:
        barrier.wait()
        return budget.check_and_take(store, org_id, "deep", now=BASE_TIME)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))

    allowed = [r for r in results if r.allowed]
    refused = [r for r in results if r.refused]
    assert len(allowed) == 1
    assert len(refused) == 1
    assert refused[0].window == "hour"
    assert refused[0].limit == 5

    usage = budget.get_budget_usage(store, org_id, now=BASE_TIME)
    assert usage["deep"]["hour"]["count"] == 5
    assert usage["deep"]["day"]["count"] == 5


def test_judge_daily_cap_remains_separate():
    assert judge.DEFAULTS["daily_cap"] == 30
    assert judge.settings_from_env({"JUDGE_DAILY_CAP": "7"})["daily_cap"] == 7
