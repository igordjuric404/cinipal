"""Unit and optional Postgres tests for M12-06 pre-start limit check with fail-open."""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from app import flow as flow_mod
from app import judge, limits, metering
from app.actor import ActorResult
from app.eventlog import EventLog
from app.store import (
    DEFAULT_ORG_ID,
    MemoryStore,
    PostgresStore,
    create_org,
    events,
    investigations,
    migrate,
)
from app.store import limits as store_limits


class _FakeSlack:
    def __init__(self, channel_names: dict[str, str] | None = None):
        self.channel_names = channel_names or {}
        self.posts: list[dict] = []
        self.updates: list[dict] = []
        self.ephemerals: list[dict] = []
        self.joined: list[str] = []
        self._seq = 0

    def conversations_join(self, channel: str):
        self.joined.append(channel)
        return {"ok": True}

    def conversations_info(self, channel: str):
        return {"channel": {"id": channel, "name": self.channel_names.get(channel, "inc-0001-alert")}}

    def conversations_history(self, channel: str, limit: int = 50):
        return {"messages": [{"text": "StalePrices alert firing", "user": "U_ALERT"}]}

    def users_info(self, user: str):
        return {"user": {"id": user, "is_bot": False, "name": "alice", "profile": {"email": "alice@example.com"}}}

    def chat_postMessage(self, **kwargs):
        self._seq += 1
        self.posts.append(kwargs)
        return {"ts": f"1000.{self._seq}"}

    def chat_update(self, **kwargs):
        self.updates.append(kwargs)
        return {"ok": True}

    def chat_postEphemeral(self, **kwargs):
        self.ephemerals.append(kwargs)
        return {"ok": True}


class _RaisingStore:
    is_memory = False

    def connection(self):
        raise RuntimeError("database connection refused")


class _SleepingStore:
    is_memory = False

    def __init__(self, sleep_s: float = 2.0):
        self.sleep_s = sleep_s

    def connection(self):
        time.sleep(self.sleep_s)
        raise RuntimeError("should have timed out first")


def _make_flow(store, slack=None, actor_client=None, limit_store=None, tmp_path=None):
    client = slack or _FakeSlack()
    log_path = str(tmp_path / "events.jsonl") if tmp_path else "/tmp/test-m12-06-events.jsonl"
    ev = EventLog(log_path, store=store, org_id=DEFAULT_ORG_ID)
    return flow_mod.Flow(
        client,
        "UBOT",
        "BBOT",
        ev,
        store=store,
        org_id=DEFAULT_ORG_ID,
        actor_client=actor_client,
        limit_store=limit_store,
    )


def _ok_investigate_result(*_args, **_kwargs):
    return {
        "type": "cinipal_result",
        "ok": True,
        "session_id": "sess-ok-1",
        "result": {
            "root_cause": "stale price cache",
            "summary": "Cache expired",
            "fix": {"action": "none", "target": "orders-sync", "reason": "test"},
        },
    }


def _ok_ask_result(*_args, **_kwargs):
    return {
        "type": "cinipal_result",
        "ok": True,
        "session_id": "sess-ask-1",
        "result": {"answer": "Looks healthy.", "evidence": []},
    }


# ---------- Decision matrix: org & owner headroom across trigger classes ----------


@pytest.mark.parametrize(
    ("org_limit", "org_used", "member_limit", "member_used", "expected_decision", "expected_scope"),
    [
        (None, 0, None, 0, "allow", None),
        (5, 2, 3, 1, "allow", None),
        (2, 2, 5, 0, "refuse", "org"),
        (0, 0, 5, 0, "refuse", "org"),
        (5, 0, 2, 2, "refuse", "member"),
        (5, 0, 0, 0, "refuse", "member"),
        (1, 1, 1, 1, "refuse", "org"),
    ],
)
def test_decision_matrix_human_org_and_member(
    org_limit, org_used, member_limit, member_used, expected_decision, expected_scope
):
    store = MemoryStore()
    at = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    if org_limit is not None:
        store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", org_limit, at=at)
    if member_limit is not None:
        store_limits.set_limit(store, DEFAULT_ORG_ID, "member", "user-1", "human", "day", member_limit, at=at)
    if org_used:
        store_limits.increment_usage_counters(
            store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID)], "human", at=at, amount=org_used
        )
    if member_used:
        store_limits.increment_usage_counters(
            store, DEFAULT_ORG_ID, [("member", "user-1")], "human", at=at, amount=member_used
        )

    res = limits.check_before_start(
        store,
        DEFAULT_ORG_ID,
        "human",
        ActorResult(mapped=True, is_bot=False, user_id="user-1", role="member", principal_kind="person"),
        at=at,
    )
    assert res.decision == expected_decision
    assert res.scope == expected_scope
    if expected_decision == "refuse":
        assert res.reason is not None
        assert res.window == "day"
        assert res.resets_at == datetime(2026, 12, 26, 0, 0, 0, tzinfo=timezone.utc)
        assert not res.reserved
        # Counters must not change on refusal.
        ws = store_limits.window_start_for(at, "day", "UTC")
        assert store_limits.get_usage_counter(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", ws) == org_used
        assert store_limits.get_usage_counter(store, DEFAULT_ORG_ID, "member", "user-1", "human", "day", ws) == member_used
    else:
        assert res.reserved
        ws = store_limits.window_start_for(at, "day", "UTC")
        assert store_limits.get_usage_counter(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", ws) == org_used + 1
        assert store_limits.get_usage_counter(store, DEFAULT_ORG_ID, "member", "user-1", "human", "day", ws) == member_used + 1


@pytest.mark.parametrize(
    ("org_limit", "worker_day", "worker_month", "used_day", "used_month", "expected_decision", "expected_scope", "expected_window"),
    [
        (10, 5, 20, 1, 5, "allow", None, None),
        (10, 2, 20, 2, 2, "refuse", "worker", "day"),
        (10, 5, 5, 1, 5, "refuse", "worker", "month"),
        (1, 5, 20, 1, 1, "refuse", "org", "day"),
    ],
)
def test_decision_matrix_worker(
    org_limit, worker_day, worker_month, used_day, used_month, expected_decision, expected_scope, expected_window
):
    store = MemoryStore()
    at = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "worker", "day", org_limit, at=at)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "worker", "wrk-1", "worker", "day", worker_day, at=at)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "worker", "wrk-1", "worker", "month", worker_month, at=at)

    # Seed month counter first (earlier day in the same month) and today's day counter.
    earlier_in_month = datetime(2026, 12, 2, 12, 0, 0, tzinfo=timezone.utc)
    extra_month = max(0, used_month - used_day)
    if extra_month:
        store_limits.increment_usage_counters(
            store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID), ("worker", "wrk-1")], "worker", at=earlier_in_month, amount=extra_month
        )
    if used_day:
        store_limits.increment_usage_counters(
            store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID), ("worker", "wrk-1")], "worker", at=at, amount=used_day
        )

    res = limits.check_before_start(
        store,
        DEFAULT_ORG_ID,
        "worker",
        {"kind": "worker", "id": "wrk-1"},
        at=at,
    )
    assert res.decision == expected_decision
    assert res.scope == expected_scope
    assert res.window == expected_window


def test_auto_class_ignores_owner_and_only_checks_org():
    store = MemoryStore()
    at = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    # Even if a member has 0 limit on human, auto checks only org auto limit.
    store_limits.set_limit(store, DEFAULT_ORG_ID, "member", "user-1", "human", "day", 0, at=at)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", 1, at=at)

    r1 = limits.check_before_start(store, DEFAULT_ORG_ID, "auto", {"kind": "person", "user_id": "user-1"}, at=at)
    assert r1.allowed

    r2 = limits.check_before_start(store, DEFAULT_ORG_ID, "auto", None, at=at)
    assert r2.refused
    assert r2.scope == "org"
    assert r2.window == "day"


def test_human_allowed_when_auto_exhausted_req_wf_180():
    store = MemoryStore()
    at = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", 0, at=at)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "month", 0, at=at)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", 5, at=at)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "member", "user-1", "human", "day", 2, at=at)

    auto_res = limits.check_before_start(store, DEFAULT_ORG_ID, "auto", None, at=at)
    assert auto_res.refused

    human_res = limits.check_before_start(store, DEFAULT_ORG_ID, "human", "user-1", at=at)
    assert human_res.allowed
    assert human_res.reserved


def test_service_account_principal_rejected_and_followup_skipped():
    store = MemoryStore()
    with pytest.raises(ValueError, match="service-account"):
        limits.check_before_start(store, DEFAULT_ORG_ID, "human", {"kind": "service_account", "id": "sa-1"})

    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", 0)
    followup = limits.check_before_start(
        store,
        DEFAULT_ORG_ID,
        "human",
        "user-1",
        parent_investigation_id="inv-parent-1",
    )
    assert followup.allowed
    assert not followup.reserved


# ---------- Atomic reservation under concurrent starts ----------


def test_atomic_reservation_prevents_double_take_in_memory():
    store = MemoryStore()
    at = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", 1, at=at)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "member", "user-1", "human", "day", 1, at=at)

    barrier = threading.Barrier(4)
    results: list[limits.LimitCheckResult] = []
    lock = threading.Lock()

    def _worker():
        barrier.wait()
        r = limits.check_before_start(store, DEFAULT_ORG_ID, "human", "user-1", at=at)
        with lock:
            results.append(r)

    threads = [threading.Thread(target=_worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    allowed = [r for r in results if r.allowed]
    refused = [r for r in results if r.refused]
    assert len(allowed) == 1
    assert len(refused) == 3
    ws = store_limits.window_start_for(at, "day", "UTC")
    assert store_limits.get_usage_counter(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", ws) == 1
    assert store_limits.get_usage_counter(store, DEFAULT_ORG_ID, "member", "user-1", "human", "day", ws) == 1


# ---------- Fail-open on store error and > 500 ms timeout (REQ-VIS-127) ----------


def test_fail_open_on_store_exception():
    res = limits.check_before_start(_RaisingStore(), DEFAULT_ORG_ID, "auto", None)
    assert res.decision == "unavailable"
    assert res.is_unavailable
    assert res.should_start
    assert "refused" in (res.error or "").lower()


def test_fail_open_on_store_timeout_past_500ms():
    t0 = time.monotonic()
    res = limits.check_before_start(_SleepingStore(sleep_s=2.0), DEFAULT_ORG_ID, "auto", None)
    elapsed = time.monotonic() - t0
    assert res.decision == "unavailable"
    assert res.is_unavailable
    assert res.should_start
    assert "500 ms" in (res.error or "")
    # Must return promptly after 500 ms rather than waiting for the 2.0 s sleep.
    assert elapsed < 1.3


# ---------- Flow integration: run_incident, on_channel_created, on_mention ----------


def test_on_channel_created_refuses_auto_without_calling_run_turn(tmp_path):
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", 0)
    slack = _FakeSlack({"C_AUTO_0": "inc-0001-stale"})
    flow = _make_flow(store, slack=slack, tmp_path=tmp_path)

    # Run synchronously by overriding start() in this test.
    flow.start = lambda target, *args: target(*args)

    with patch("app.flow.run_turn", side_effect=_ok_investigate_result) as mock_run:
        flow.on_channel_created({"id": "C_AUTO_0", "name": "inc-0001-stale"})

    assert mock_run.call_count == 0
    ev_list = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_AUTO_0", event_type="investigation_refused")
    assert len(ev_list) == 1
    assert ev_list[0]["data"]["scope"] == "org"
    assert ev_list[0]["data"]["reason"] == "org_limit_zero"
    assert ev_list[0]["data"]["window"] == "day"
    assert ev_list[0]["data"]["resets_at"] is not None
    # Auto refusal posts a short line in the alert channel (no ephemeral).
    assert len(slack.posts) == 1
    assert slack.posts[0]["channel"] == "C_AUTO_0"
    assert slack.posts[0]["blocks"][0]["block_id"] == "cinipal_limit_refused"
    assert len(slack.ephemerals) == 0


def test_on_channel_created_allows_auto_and_calls_run_turn(tmp_path):
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", 2)
    slack = _FakeSlack({"C_AUTO_OK": "inc-0002-stale"})
    flow = _make_flow(store, slack=slack, tmp_path=tmp_path)
    flow.start = lambda target, *args: target(*args)

    with patch("app.flow.run_turn", side_effect=_ok_investigate_result) as mock_run:
        flow.on_channel_created({"id": "C_AUTO_OK", "name": "inc-0002-stale"})

    assert mock_run.call_count == 1
    assert events.list_events(store, DEFAULT_ORG_ID, incident_id="C_AUTO_OK", event_type="investigation_refused") == []
    assert metering.count_units_by_class(store, DEFAULT_ORG_ID)["auto"] == 1


def test_run_incident_judge_human_refusal_sends_ephemeral_and_skips_run_turn(tmp_path):
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "member", "U_JUDGE", "human", "day", 0)
    slack = _FakeSlack({"C_JUDGE_0": "inc-0003-stale"})
    flow = _make_flow(store, slack=slack, tmp_path=tmp_path)
    flow.get_judge_starter = lambda _cid: "U_JUDGE"

    with patch("app.flow.run_turn", side_effect=_ok_investigate_result) as mock_run:
        flow.run_incident("C_JUDGE_0", "inc-0003-stale")

    assert mock_run.call_count == 0
    assert len(slack.ephemerals) == 1
    assert slack.ephemerals[0]["user"] == "U_JUDGE"
    assert len(slack.posts) == 0
    ev_list = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_JUDGE_0", event_type="investigation_refused")
    assert len(ev_list) == 1
    assert ev_list[0]["data"]["scope"] == "member"


def test_run_incident_fail_open_runs_agent_logs_unavailable_and_shows_no_limit_message(tmp_path):
    store = MemoryStore()
    slack = _FakeSlack({"C_FAILOPEN": "inc-0004-stale"})
    flow = _make_flow(store, slack=slack, limit_store=_RaisingStore(), tmp_path=tmp_path)

    with patch("app.flow.run_turn", side_effect=_ok_investigate_result) as mock_run:
        flow.run_incident("C_FAILOPEN", "inc-0004-stale")

    assert mock_run.call_count == 1
    unavail = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_FAILOPEN", event_type="limit_check_unavailable")
    assert len(unavail) == 1
    assert events.list_events(store, DEFAULT_ORG_ID, incident_id="C_FAILOPEN", event_type="investigation_refused") == []
    # No limit message in Slack posts or ephemerals.
    assert len(slack.ephemerals) == 0
    for post in slack.posts:
        assert "limit" not in post.get("text", "").lower()
        for blk in post.get("blocks", []):
            assert blk.get("block_id") != "cinipal_limit_refused"


def test_on_mention_new_investigation_refuses_ephemerally_without_calling_run_turn(tmp_path):
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "member", "U_ALICE", "human", "day", 0)
    slack = _FakeSlack({"C_MENTION_0": "inc-0010-ask"})
    flow = _make_flow(store, slack=slack, tmp_path=tmp_path)
    flow.sessions["C_MENTION_0"] = "sess-existing"
    flow.start = lambda target, *args: target(*args)

    with patch("app.flow.run_turn", side_effect=_ok_ask_result) as mock_run:
        flow.on_mention(
            {"channel": "C_MENTION_0", "ts": "2000.1", "user": "U_ALICE", "text": "<@UBOT> why is latency high?"},
            "slack",
        )

    assert mock_run.call_count == 0
    assert len(slack.ephemerals) == 1
    assert slack.ephemerals[0]["user"] == "U_ALICE"
    assert "limit" in slack.ephemerals[0]["text"].lower()
    # No "Looking..." post was sent.
    assert len(slack.posts) == 0
    refused = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_MENTION_0", event_type="investigation_refused")
    assert len(refused) == 1
    assert refused[0]["data"]["scope"] == "member"
    assert refused[0]["data"]["reason"] == "member_limit_zero"


def test_on_mention_allows_human_when_auto_exhausted_and_followup_skips_check(tmp_path):
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "auto", "day", 0)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", 1)
    store_limits.set_limit(store, DEFAULT_ORG_ID, "member", "U_ALICE", "human", "day", 1)
    slack = _FakeSlack({"C_MENTION_OK": "inc-0011-ask"})
    flow = _make_flow(store, slack=slack, tmp_path=tmp_path)
    flow.sessions["C_MENTION_OK"] = "sess-existing"
    flow.start = lambda target, *args: target(*args)

    with patch("app.flow.run_turn", side_effect=_ok_ask_result) as mock_run:
        # First mention starts a new investigation (auto=0 does not block human=1).
        flow.on_mention(
            {"channel": "C_MENTION_OK", "ts": "2001.1", "user": "U_ALICE", "text": "<@UBOT> first question"},
            "slack",
        )
        assert mock_run.call_count == 1

        # Second mention in the same thread is a follow-up: skips the check even though human limit is now exhausted.
        flow.on_mention(
            {
                "channel": "C_MENTION_OK",
                "ts": "2001.2",
                "thread_ts": "2001.1",
                "user": "U_ALICE",
                "text": "<@UBOT> follow-up question",
            },
            "slack",
        )
        assert mock_run.call_count == 2

    assert events.list_events(store, DEFAULT_ORG_ID, incident_id="C_MENTION_OK", event_type="investigation_refused") == []


def test_on_mention_fail_open_on_timeout(tmp_path):
    store = MemoryStore()
    slack = _FakeSlack({"C_MENTION_TO": "inc-0012-ask"})
    flow = _make_flow(store, slack=slack, limit_store=_SleepingStore(sleep_s=2.0), tmp_path=tmp_path)
    flow.sessions["C_MENTION_TO"] = "sess-existing"
    flow.start = lambda target, *args: target(*args)

    with patch("app.flow.run_turn", side_effect=_ok_ask_result) as mock_run:
        flow.on_mention(
            {"channel": "C_MENTION_TO", "ts": "2002.1", "user": "U_ALICE", "text": "<@UBOT> status?"},
            "slack",
        )

    assert mock_run.call_count == 1
    assert len(slack.ephemerals) == 0
    unavail = events.list_events(store, DEFAULT_ORG_ID, incident_id="C_MENTION_TO", event_type="limit_check_unavailable")
    assert len(unavail) == 1


def test_api_start_helper_records_refusal_and_unavailable_events():
    store = MemoryStore()
    store_limits.set_limit(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", 1)

    r1 = limits.check_before_api_start(store, DEFAULT_ORG_ID, "human", "user-api-1", trigger_source="api_user")
    assert r1.allowed

    r2 = limits.check_before_api_start(store, DEFAULT_ORG_ID, "human", "user-api-1", trigger_source="api_user")
    assert r2.refused
    refused = events.list_events(store, DEFAULT_ORG_ID, event_type="investigation_refused")
    assert len(refused) == 1
    assert refused[0]["data"]["scope"] == "org"

    r3 = limits.check_before_api_start(
        _RaisingStore(), DEFAULT_ORG_ID, "human", "user-api-1", event_store=store, trigger_source="api_user"
    )
    assert r3.is_unavailable
    unavail = events.list_events(store, DEFAULT_ORG_ID, event_type="limit_check_unavailable")
    assert len(unavail) == 1


def test_judge_decide_path_is_unchanged():
    # Verify judge.decide() retains its own busy/cooldown/daily-cap contract independent of M12-06 limits.
    now = 1_766_664_000.0
    settings = {"cooldown_s": 60, "daily_cap": 2}
    state = {"running": False, "last_ended_at": None, "day": judge.utc_day(now), "started_today": 0}
    assert judge.decide(state, now, settings) == ("ok", 0)
    state["started_today"] = 2
    assert judge.decide(state, now, settings) == ("daily", 0)


# ---------- Optional Postgres concurrency test ----------


def test_postgres_atomic_reservation_under_concurrency():
    db_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not db_url:
        pytest.skip("TEST_DATABASE_URL not set")
    migrate.apply_migrations(db_url)
    store = PostgresStore(db_url)
    org = create_org(store, f"m12-06-concurrent-{time.time_ns()}")
    org_id = org["org_id"]
    at = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)
    store_limits.set_limit(store, org_id, "org", org_id, "human", "day", 1, at=at)
    store_limits.set_limit(store, org_id, "member", "u-conc", "human", "day", 1, at=at)

    invs = [
        investigations.create_investigation(
            store,
            org_id,
            slack_channel_id=f"C_PG_{i}",
            thread_ts="",
            trigger_class="human",
            trigger_source="api_user",
            starter_id="u-conc",
        )
        for i in range(4)
    ]

    barrier = threading.Barrier(4)
    results: list[limits.LimitCheckResult] = []
    lock = threading.Lock()

    def _worker(inv_id: str):
        barrier.wait()
        r = limits.check_before_start(
            store,
            org_id,
            "human",
            "u-conc",
            investigation_id=inv_id,
            trigger_source="api_user",
            at=at,
        )
        with lock:
            results.append(r)

    threads = [threading.Thread(target=_worker, args=(inv["id"],)) for inv in invs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sum(1 for r in results if r.allowed) == 1
    assert sum(1 for r in results if r.refused) == 3
    ws = store_limits.window_start_for(at, "day", "UTC")
    assert store_limits.get_usage_counter(store, org_id, "org", org_id, "human", "day", ws) == 1
    assert store_limits.get_usage_counter(store, org_id, "member", "u-conc", "human", "day", ws) == 1
