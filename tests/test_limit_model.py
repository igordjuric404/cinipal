"""Unit and optional Postgres tests for M12-05 limit model with scopes, windows, and org timezone."""

import os
from datetime import datetime, timedelta, timezone

import pytest
from app import judge, metering
from app.store import (
    DEFAULT_ORG_ID,
    MemoryStore,
    PostgresStore,
    create_org,
    events,
    investigations,
    limits,
    migrate,
)

# ---------- Window math & DST (REQ-ADM-030) ----------


def test_window_math_utc_day_and_month():
    ts = datetime(2026, 12, 25, 19, 30, 0, tzinfo=timezone.utc)
    day_start, day_end = limits.window_bounds(ts, "day", "UTC")
    assert day_start == datetime(2026, 12, 25, 0, 0, 0, tzinfo=timezone.utc)
    assert day_end == datetime(2026, 12, 26, 0, 0, 0, tzinfo=timezone.utc)
    assert day_end - day_start == timedelta(hours=24)

    month_start, month_end = limits.window_bounds(ts, "month", "UTC")
    assert month_start == datetime(2026, 12, 1, 0, 0, 0, tzinfo=timezone.utc)
    assert month_end == datetime(2027, 1, 1, 0, 0, 0, tzinfo=timezone.utc)


def test_window_math_europe_berlin_dst_spring_and_fall():
    # Europe/Berlin spring forward: 2026-03-29 (clocks jump 02:00 CET -> 03:00 CEST; 23-hour day).
    # 2026-03-29 00:00 CET = 2026-03-28 23:00 UTC
    # 2026-03-30 00:00 CEST = 2026-03-29 22:00 UTC
    before_midnight = datetime(2026, 3, 29, 21, 59, 59, tzinfo=timezone.utc)
    at_midnight = datetime(2026, 3, 29, 22, 0, 0, tzinfo=timezone.utc)

    start1, end1 = limits.window_bounds(before_midnight, "day", "Europe/Berlin")
    assert start1 == datetime(2026, 3, 28, 23, 0, 0, tzinfo=timezone.utc)
    assert end1 == datetime(2026, 3, 29, 22, 0, 0, tzinfo=timezone.utc)
    assert end1 - start1 == timedelta(hours=23)

    start2, end2 = limits.window_bounds(at_midnight, "day", "Europe/Berlin")
    assert start2 == datetime(2026, 3, 29, 22, 0, 0, tzinfo=timezone.utc)
    assert end2 == datetime(2026, 3, 30, 22, 0, 0, tzinfo=timezone.utc)
    assert start2 != start1

    # Europe/Berlin fall back: 2026-10-25 (clocks fall back 03:00 CEST -> 02:00 CET; 25-hour day).
    fall_midday = datetime(2026, 10, 25, 12, 0, 0, tzinfo=timezone.utc)
    f_start, f_end = limits.window_bounds(fall_midday, "day", "Europe/Berlin")
    assert f_start == datetime(2026, 10, 24, 22, 0, 0, tzinfo=timezone.utc)
    assert f_end == datetime(2026, 10, 25, 23, 0, 0, tzinfo=timezone.utc)
    assert f_end - f_start == timedelta(hours=25)

    # Month window spanning spring DST in Europe/Berlin (March 2026).
    m_start, m_end = limits.window_bounds(before_midnight, "month", "Europe/Berlin")
    assert m_start == datetime(2026, 2, 28, 23, 0, 0, tzinfo=timezone.utc)
    assert m_end == datetime(2026, 3, 31, 22, 0, 0, tzinfo=timezone.utc)


def test_window_math_america_new_york_dst_spring_and_fall():
    # America/New_York spring forward: 2026-03-08 (02:00 EST -> 03:00 EDT; 23-hour day).
    spring = datetime(2026, 3, 8, 15, 0, 0, tzinfo=timezone.utc)
    s_start, s_end = limits.window_bounds(spring, "day", "America/New_York")
    assert s_start == datetime(2026, 3, 8, 5, 0, 0, tzinfo=timezone.utc)
    assert s_end == datetime(2026, 3, 9, 4, 0, 0, tzinfo=timezone.utc)
    assert s_end - s_start == timedelta(hours=23)

    # America/New_York fall back: 2026-11-01 (02:00 EDT -> 01:00 EST; 25-hour day).
    fall = datetime(2026, 11, 1, 15, 0, 0, tzinfo=timezone.utc)
    f_start, f_end = limits.window_bounds(fall, "day", "America/New_York")
    assert f_start == datetime(2026, 11, 1, 4, 0, 0, tzinfo=timezone.utc)
    assert f_end == datetime(2026, 11, 2, 5, 0, 0, tzinfo=timezone.utc)
    assert f_end - f_start == timedelta(hours=25)

    # Month reset at local midnight on Nov 1 EDT (04:00 UTC) vs Oct 31 23:59 EDT (03:59 UTC).
    just_before_nov = datetime(2026, 11, 1, 3, 59, 59, tzinfo=timezone.utc)
    at_nov_start = datetime(2026, 11, 1, 4, 0, 0, tzinfo=timezone.utc)
    assert limits.window_start_for(just_before_nov, "month", "America/New_York") == datetime(
        2026, 10, 1, 4, 0, 0, tzinfo=timezone.utc
    )
    assert limits.window_start_for(at_nov_start, "month", "America/New_York") == datetime(
        2026, 11, 1, 4, 0, 0, tzinfo=timezone.utc
    )


def test_org_timezone_default_and_validation():
    store = MemoryStore()
    assert limits.get_org_timezone(store, DEFAULT_ORG_ID) == "UTC"

    assert limits.set_org_timezone(store, DEFAULT_ORG_ID, "Europe/Berlin", updated_by="admin-1") == "Europe/Berlin"
    assert limits.get_org_timezone(store, DEFAULT_ORG_ID) == "Europe/Berlin"

    with pytest.raises(ValueError, match="invalid IANA timezone"):
        limits.set_org_timezone(store, DEFAULT_ORG_ID, "Mars/Olympus_Mons")


# ---------- Headroom matrix (REQ-ENG-210, REQ-ENG-211, REQ-VIS-123, REQ-VIS-126) ----------


@pytest.mark.parametrize(
    ("limit_value", "used", "expected_headroom", "expected_state"),
    [
        (None, 0, True, "unlimited"),
        (None, 50, True, "unlimited"),
        (0, 0, False, "blocked_zero"),
        (0, 3, False, "blocked_until_raised_or_reset"),
        (2, 5, False, "blocked_until_raised_or_reset"),
        (5, 5, False, "exhausted"),
        (6, 5, True, "ok"),
    ],
)
def test_headroom_matrix(limit_value, used, expected_headroom, expected_state):
    store = MemoryStore()
    at = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)

    if used > 0:
        limits.increment_usage_counters(
            store,
            DEFAULT_ORG_ID,
            [("org", DEFAULT_ORG_ID)],
            "human",
            at=at,
            amount=used,
        )

    saved = limits.set_limit(
        store,
        DEFAULT_ORG_ID,
        "org",
        DEFAULT_ORG_ID,
        "human",
        "day",
        limit_value,
        updated_by="admin-1",
        at=at,
    )
    assert saved["headroom"] is expected_headroom
    assert saved["state"] == expected_state
    if limit_value is None:
        assert saved["label"] == "Unlimited"
    if limit_value is not None and limit_value < used:
        assert saved["warning"] is not None
    else:
        assert saved["warning"] is None

    res = limits.has_headroom(store, DEFAULT_ORG_ID, [("org", DEFAULT_ORG_ID)], "human", at=at)
    assert res.headroom is expected_headroom
    assert bool(res) is expected_headroom
    if not expected_headroom:
        assert res.state == expected_state
        assert res.failed_scope_type == "org"
        assert res.failed_scope_id == DEFAULT_ORG_ID
        assert res.failed_window == "day"
    else:
        assert res.failed_scope_type is None
        assert res.failed_window is None


# ---------- Worker daily AND monthly headroom (REQ-WF-178, REQ-ENG-205) ----------


@pytest.mark.parametrize(
    ("day_limit", "month_limit", "used", "expected_headroom", "expected_failed_window"),
    [
        (5, 20, 2, True, None),
        (5, 20, 5, False, "day"),
        (10, 5, 5, False, "month"),
        (0, 20, 0, False, "day"),
        (20, 0, 0, False, "month"),
        (None, None, 100, True, None),
        (None, 5, 5, False, "month"),
        (5, None, 5, False, "day"),
    ],
)
def test_worker_requires_both_daily_and_monthly_headroom(
    day_limit, month_limit, used, expected_headroom, expected_failed_window
):
    store = MemoryStore()
    at = datetime(2026, 12, 25, 14, 0, 0, tzinfo=timezone.utc)
    worker_id = "worker-oncall-1"

    limits.set_limit(store, DEFAULT_ORG_ID, "worker", worker_id, "worker", "day", day_limit, at=at)
    limits.set_limit(store, DEFAULT_ORG_ID, "worker", worker_id, "worker", "month", month_limit, at=at)
    if used > 0:
        limits.increment_usage_counters(
            store,
            DEFAULT_ORG_ID,
            [("worker", worker_id)],
            "worker",
            at=at,
            amount=used,
        )

    res = limits.has_headroom(store, DEFAULT_ORG_ID, [("worker", worker_id)], "worker", at=at)
    assert res.headroom is expected_headroom
    assert res.failed_window == expected_failed_window
    if not expected_headroom:
        assert res.failed_scope_type == "worker"
        assert res.failed_scope_id == worker_id


def test_day_reset_restores_daily_headroom_while_monthly_persists():
    store = MemoryStore()
    limits.set_org_timezone(store, DEFAULT_ORG_ID, "Europe/Berlin")
    worker_id = "worker-tz-1"

    day1 = datetime(2026, 3, 29, 21, 30, 0, tzinfo=timezone.utc)  # 23:30 CEST on March 29
    day2 = datetime(2026, 3, 29, 22, 5, 0, tzinfo=timezone.utc)   # 00:05 CEST on March 30

    limits.set_limit(store, DEFAULT_ORG_ID, "worker", worker_id, "worker", "day", 2, at=day1)
    limits.set_limit(store, DEFAULT_ORG_ID, "worker", worker_id, "worker", "month", 3, at=day1)
    limits.increment_usage_counters(store, DEFAULT_ORG_ID, [("worker", worker_id)], "worker", at=day1, amount=2)

    res_day1 = limits.has_headroom(store, DEFAULT_ORG_ID, [("worker", worker_id)], "worker", at=day1)
    assert res_day1.headroom is False
    assert res_day1.failed_window == "day"

    # After local midnight in Europe/Berlin, day counter resets to 0, while month counter is still 2 (< 3).
    res_day2 = limits.has_headroom(store, DEFAULT_ORG_ID, [("worker", worker_id)], "worker", at=day2)
    assert res_day2.headroom is True

    # One more unit on day2 exhausts the monthly cap (used=3 == limit=3) even though day used=1 (< 2).
    limits.increment_usage_counters(store, DEFAULT_ORG_ID, [("worker", worker_id)], "worker", at=day2, amount=1)
    res_day2_after = limits.has_headroom(store, DEFAULT_ORG_ID, [("worker", worker_id)], "worker", at=day2)
    assert res_day2_after.headroom is False
    assert res_day2_after.failed_window == "month"


# ---------- Class isolation & atomic unit counting (REQ-VIS-113) ----------


def test_trigger_classes_have_isolated_counters_and_limits():
    store = MemoryStore()
    at = datetime(2026, 12, 25, 10, 0, 0, tzinfo=timezone.utc)

    inv_h = investigations.create_investigation(
        store, DEFAULT_ORG_ID, trigger_class="human", trigger_source="slack_mention", starter_id="user-1"
    )
    inv_a = investigations.create_investigation(
        store, DEFAULT_ORG_ID, trigger_class="auto", trigger_source="alert"
    )
    inv_w = investigations.create_investigation(
        store, DEFAULT_ORG_ID, trigger_class="worker", trigger_source="worker"
    )

    metering.record_investigation_unit(
        store, DEFAULT_ORG_ID, inv_h["id"],
        trigger_class="human", trigger_source="slack_mention", starter_id="user-1", at=at,
    )
    metering.record_investigation_unit(
        store, DEFAULT_ORG_ID, inv_a["id"],
        trigger_class="auto", trigger_source="alert", at=at,
    )
    metering.record_investigation_unit(
        store, DEFAULT_ORG_ID, inv_w["id"],
        trigger_class="worker", trigger_source="worker", worker_id="w-1", at=at,
    )

    # Follow-up must not increment any counter.
    inv_f = investigations.create_investigation(
        store, DEFAULT_ORG_ID, trigger_class="human", trigger_source="slack_mention",
        starter_id="user-1", parent_investigation_id=inv_h["id"],
    )
    assert metering.record_investigation_unit(
        store, DEFAULT_ORG_ID, inv_f["id"],
        trigger_class="human", trigger_source="slack_mention",
        starter_id="user-1", parent_investigation_id=inv_h["id"], at=at,
    ) is None

    # Duplicate unit must fail and not increment counters.
    with pytest.raises(metering.DuplicateInvestigationUnitError):
        metering.record_investigation_unit(
            store, DEFAULT_ORG_ID, inv_h["id"],
            trigger_class="human", trigger_source="slack_mention", starter_id="user-1", at=at,
        )

    for cls in ("human", "auto", "worker"):
        used_day, _, _ = limits.get_current_usage(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, cls, "day", at=at)
        used_month, _, _ = limits.get_current_usage(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, cls, "month", at=at)
        assert used_day == 1
        assert used_month == 1

    member_human_day, _, _ = limits.get_current_usage(store, DEFAULT_ORG_ID, "member", "user-1", "human", "day", at=at)
    member_auto_day, _, _ = limits.get_current_usage(store, DEFAULT_ORG_ID, "member", "user-1", "auto", "day", at=at)
    worker_day, _, _ = limits.get_current_usage(store, DEFAULT_ORG_ID, "worker", "w-1", "worker", "day", at=at)
    assert member_human_day == 1
    assert member_auto_day == 0
    assert worker_day == 1


# ---------- Changing a limit never resets usage_counters (REQ-VIS-122, REQ-ADM-028, REQ-WF-183) ----------


def test_changing_limit_never_resets_usage_counters_and_writes_audit_event():
    store = MemoryStore()
    at = datetime(2026, 12, 25, 16, 0, 0, tzinfo=timezone.utc)

    for idx in range(4):
        inv = investigations.create_investigation(
            store, DEFAULT_ORG_ID, trigger_class="human", trigger_source="web", starter_id="member-1"
        )
        metering.record_investigation_unit(
            store, DEFAULT_ORG_ID, inv["id"],
            trigger_class="human", trigger_source="web", starter_id="member-1", at=at,
        )

    # Set limit above usage, then below usage, then 0, then Unlimited, then above usage again.
    for val in (10, 2, 0, None, 10):
        limits.set_limit(
            store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", val,
            updated_by="admin-1", at=at,
        )
        used_day, _, _ = limits.get_current_usage(store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "day", at=at)
        used_month, _, _ = limits.get_current_usage(
            store, DEFAULT_ORG_ID, "org", DEFAULT_ORG_ID, "human", "month", at=at
        )
        assert used_day == 4
        assert used_month == 4

    audit_events = events.list_events(store, DEFAULT_ORG_ID, event_type="limit_updated")
    assert len(audit_events) == 5
    assert audit_events[0]["data"]["previous_value"] is None
    assert audit_events[0]["data"]["value"] == 10
    assert audit_events[1]["data"]["previous_value"] == 10
    assert audit_events[1]["data"]["value"] == 2
    assert audit_events[1]["data"]["updated_by"] == "admin-1"


# ---------- Judge cap untouched (D16) ----------


def test_judge_daily_cap_untouched():
    assert judge.DEFAULTS["daily_cap"] == 30
    cfg = judge.settings_from_env({"JUDGE_DAILY_CAP": "7"})
    assert cfg["daily_cap"] == 7

    now = 1_700_000_000.0
    state = judge.empty_state()
    state["day"] = judge.utc_day(now)
    state["started_today"] = 7
    decision, _wait = judge.decide(state, now, cfg)
    assert decision == "daily"


# ---------- Optional Postgres integration ----------


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")
def test_postgres_limit_model_roundtrip():
    database_url = os.environ["DATABASE_URL"]
    migrate.apply_migrations(database_url)
    store = PostgresStore(database_url)
    org = create_org(store, f"m12-05-pg-{os.getpid()}")
    org_id = org["org_id"]
    at = datetime(2026, 3, 29, 21, 30, 0, tzinfo=timezone.utc)

    assert limits.get_org_timezone(store, org_id) == "UTC"
    limits.set_org_timezone(store, org_id, "Europe/Berlin", updated_by="admin-pg")
    assert limits.get_org_timezone(store, org_id) == "Europe/Berlin"

    inv1 = investigations.create_investigation(
        store, org_id, trigger_class="human", trigger_source="web", starter_id="u-pg-1"
    )
    metering.record_investigation_unit(
        store, org_id, inv1["id"],
        trigger_class="human", trigger_source="web", starter_id="u-pg-1", at=at,
    )

    # Duplicate unit rolls back without incrementing counter.
    with pytest.raises(metering.DuplicateInvestigationUnitError):
        metering.record_investigation_unit(
            store, org_id, inv1["id"],
            trigger_class="human", trigger_source="web", starter_id="u-pg-1", at=at,
        )

    used_before, _, _ = limits.get_current_usage(store, org_id, "org", org_id, "human", "day", at=at)
    assert used_before == 1

    # Setting limit to 0 below usage must not change usage_counters.used.
    saved = limits.set_limit(store, org_id, "org", org_id, "human", "day", 0, updated_by="admin-pg", at=at)
    assert saved["used"] == 1
    assert saved["state"] == "blocked_until_raised_or_reset"
    assert saved["headroom"] is False

    used_after, _, _ = limits.get_current_usage(store, org_id, "org", org_id, "human", "day", at=at)
    assert used_after == 1

    res = limits.has_headroom(store, org_id, [("org", org_id), ("member", "u-pg-1")], "human", at=at)
    assert res.headroom is False
    assert res.failed_scope_type == "org"
    assert res.failed_window == "day"
