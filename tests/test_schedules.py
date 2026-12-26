"""Unit tests for M15-05 worker schedules, DST next-run, ownership, and single-fire durability."""

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connector.app.scheduler import (  # noqa: E402
    SchedulePermissionError,
    WorkerScheduler,
    apply_schedule_turn_result,
)
from connector.app.store import DEFAULT_ORG_ID, MemoryStore  # noqa: E402
from connector.app.store import schedules as store_schedules  # noqa: E402
from connector.app.store import scratchpad as store_scratchpad  # noqa: E402

MIGRATION_PATH = ROOT / "db" / "migrations" / "1505_worker_schedules.sql"
SCHEMA_PATH = ROOT / "agent" / "schema-schedule.json"


def test_migration_defines_schedules_and_schedule_fires_with_org_id():
    sql = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS schedules" in sql
    assert "CREATE TABLE IF NOT EXISTS schedule_fires" in sql
    assert sql.count("org_id uuid NOT NULL REFERENCES orgs(id),") == 2


def test_next_run_computation_hour_and_day_across_dst():
    # America/New_York springs forward on 2026-03-08 (02:00 EST -> 03:00 EDT).
    ny = ZoneInfo("America/New_York")
    before_dst = datetime(2026, 3, 7, 9, 0, 0, tzinfo=ny)  # 14:00 UTC (EST, UTC-5)
    next_day_utc = store_schedules.compute_next_run(
        "recurring",
        tz_name="America/New_York",
        run_at=before_dst,
        every=1,
        unit="day",
        after=before_dst.astimezone(timezone.utc),
    )
    assert next_day_utc is not None
    next_day_local = next_day_utc.astimezone(ny)
    # Wall-clock hour stays 09:00 local time after DST spring-forward (13:00 UTC, EDT UTC-4).
    assert (next_day_local.year, next_day_local.month, next_day_local.day) == (2026, 3, 8)
    assert (next_day_local.hour, next_day_local.minute) == (9, 0)
    assert next_day_utc.hour == 13

    # Hourly recurrence advances by exact UTC hours.
    next_hr = store_schedules.compute_next_run(
        "recurring",
        tz_name="UTC",
        run_at=datetime(2026, 3, 7, 10, 0, 0, tzinfo=timezone.utc),
        every=6,
        unit="hour",
        after=datetime(2026, 3, 7, 10, 0, 0, tzinfo=timezone.utc),
    )
    assert next_hr == datetime(2026, 3, 7, 16, 0, 0, tzinfo=timezone.utc)


def test_schedule_schema_validates_actions_and_ambiguous_ask():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.validate(
        instance={"ask": "What time and timezone should 'every Monday' run in?"},
        schema=schema,
    )
    jsonschema.validate(
        instance={
            "action": "create",
            "kind": "recurring",
            "every": 1,
            "unit": "day",
            "timezone": "America/New_York",
            "instructions": "Summarize open incidents",
        },
        schema=schema,
    )
    jsonschema.validate(instance={"action": "list"}, schema=schema)
    jsonschema.validate(instance={"action": "delete", "schedule_id": "sched-1"}, schema=schema)


def test_ambiguous_request_asks_and_creates_no_row():
    store = MemoryStore()
    worker = store_scratchpad.ensure_worker(store, DEFAULT_ORG_ID, "C-OPS")

    res = apply_schedule_turn_result(
        store,
        DEFAULT_ORG_ID,
        worker_id=worker["id"],
        channel_id="C-OPS",
        actor_id="U-ALICE",
        result={"ask": "Which time and timezone should I use for 'every Monday'?"},
    )
    assert res["kind"] == "ask"
    assert res["changed"] is False
    assert "timezone" in res["question"].lower()
    assert store_schedules.list_schedules(store, DEFAULT_ORG_ID, worker_id=worker["id"]) == []


def test_create_list_edit_delete_ownership_and_worker_isolation():
    store = MemoryStore()
    w1 = store_scratchpad.ensure_worker(store, DEFAULT_ORG_ID, "C-W1")
    w2 = store_scratchpad.ensure_worker(store, DEFAULT_ORG_ID, "C-W2")
    now = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)

    created = apply_schedule_turn_result(
        store,
        DEFAULT_ORG_ID,
        worker_id=w1["id"],
        channel_id="C-W1",
        actor_id="U-ALICE",
        result={
            "action": "create",
            "kind": "recurring",
            "every": 1,
            "unit": "day",
            "timezone": "UTC",
            "instructions": "Daily error-rate check",
        },
        now=now,
    )
    sid = created["schedule"]["id"]
    assert created["schedule"]["org_id"] == DEFAULT_ORG_ID
    assert created["schedule"]["next_run_at"] is not None

    # Another member (non-admin) cannot edit or delete Alice's schedule.
    with pytest.raises(SchedulePermissionError):
        apply_schedule_turn_result(
            store,
            DEFAULT_ORG_ID,
            worker_id=w1["id"],
            channel_id="C-W1",
            actor_id="U-BOB",
            actor_is_admin=False,
            result={"action": "edit", "schedule_id": sid, "instructions": "Hijacked"},
            now=now,
        )

    # Another worker cannot modify w1's schedule even if actor is admin.
    with pytest.raises(SchedulePermissionError):
        apply_schedule_turn_result(
            store,
            DEFAULT_ORG_ID,
            worker_id=w2["id"],
            channel_id="C-W2",
            actor_id="U-ADMIN",
            actor_is_admin=True,
            result={"action": "delete", "schedule_id": sid},
            now=now,
        )

    # Creator can edit, admin can delete.
    edited = apply_schedule_turn_result(
        store,
        DEFAULT_ORG_ID,
        worker_id=w1["id"],
        channel_id="C-W1",
        actor_id="U-ALICE",
        result={"action": "edit", "schedule_id": sid, "instructions": "Updated check"},
        now=now,
    )
    assert edited["schedule"]["instructions"] == "Updated check"

    deleted = apply_schedule_turn_result(
        store,
        DEFAULT_ORG_ID,
        worker_id=w1["id"],
        channel_id="C-W1",
        actor_id="U-ADMIN",
        actor_is_admin=True,
        result={"action": "delete", "schedule_id": sid},
        now=now,
    )
    assert deleted["schedule"]["status"] == "deleted"
    assert store_schedules.list_schedules(store, DEFAULT_ORG_ID, worker_id=w1["id"]) == []


def test_single_fire_across_restart_and_delete_cancels_queued_run():
    store = MemoryStore()
    worker = store_scratchpad.ensure_worker(store, DEFAULT_ORG_ID, "C-OPS")
    t0 = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)
    store_schedules.create_schedule(
        store,
        DEFAULT_ORG_ID,
        worker_id=worker["id"],
        channel_id="C-OPS",
        created_by="U-ALICE",
        kind="once",
        tz_name="UTC",
        instructions="Post hourly digest",
        run_at=t0 + timedelta(minutes=5),
        now=t0,
    )

    queued: list[dict] = []
    posted: list[tuple[str, str]] = []

    def _run(ctx: dict) -> str:
        return f"Digest for {ctx['channel_id']}: {ctx['instructions']}"

    # Scheduler 1 claims at t0 + 5m and puts it in a queue, then "crashes" before running.
    s1 = WorkerScheduler(store, DEFAULT_ORG_ID, run_turn_fn=_run, post_fn=lambda ch, msg: posted.append((ch, msg)))
    c1 = s1.tick(now=t0 + timedelta(minutes=5), enqueue_fn=queued.append)
    assert len(c1) == 1

    # Scheduler 2 restarts immediately and ticks at the same time — must NOT claim a duplicate!
    s2 = WorkerScheduler(store, DEFAULT_ORG_ID, run_turn_fn=_run, post_fn=lambda ch, msg: posted.append((ch, msg)))
    c2 = s2.tick(now=t0 + timedelta(minutes=5), enqueue_fn=queued.append)
    assert len(c2) == 0

    # Executing the single queued fire runs once and posts to the channel.
    assert s2.execute_fire(queued[0]) is True
    assert s2.execute_fire(queued[0]) is False  # idempotent
    assert posted == [("C-OPS", "Digest for C-OPS: Post hourly digest")]

    # Deleting a schedule cancels an already-queued, not-yet-started fire.
    sched2 = store_schedules.create_schedule(
        store,
        DEFAULT_ORG_ID,
        worker_id=worker["id"],
        channel_id="C-OPS",
        created_by="U-ALICE",
        kind="recurring",
        tz_name="UTC",
        instructions="Recurring check",
        every=1,
        unit="hour",
        now=t0,
    )
    queued2: list[dict] = []
    s2.tick(now=t0 + timedelta(hours=1), enqueue_fn=queued2.append)
    assert len(queued2) == 1
    store_schedules.delete_schedule(
        store, DEFAULT_ORG_ID, sched2["id"], worker_id=worker["id"], actor_id="U-ALICE"
    )
    assert s2.execute_fire(queued2[0]) is False
    assert len(posted) == 1  # did not post cancelled fire
