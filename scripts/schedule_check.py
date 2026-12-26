#!/usr/bin/env python3
"""Unlocked Postgres durability check for M15-05 worker schedules (REQ-WF-059).

Run with:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/schedule_check.py
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "connector"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.scheduler import WorkerScheduler  # noqa: E402
from app.store import DEFAULT_ORG_ID, PostgresStore  # noqa: E402
from app.store import schedules as store_schedules  # noqa: E402
from app.store import scratchpad as store_scratchpad  # noqa: E402


def main() -> int:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 2
    store = PostgresStore(url)
    now = datetime.now(timezone.utc)
    worker = store_scratchpad.ensure_worker(store, DEFAULT_ORG_ID, "C-SCHED-CHECK")
    sched = store_schedules.create_schedule(
        store,
        DEFAULT_ORG_ID,
        worker_id=worker["id"],
        channel_id="C-SCHED-CHECK",
        created_by="U-ADMIN",
        kind="once",
        tz_name="UTC",
        instructions="Post daily status check",
        run_at=now - timedelta(seconds=5),
        now=now - timedelta(minutes=1),
    )
    fired: list[str] = []
    scheduler_1 = WorkerScheduler(
        store,
        DEFAULT_ORG_ID,
        run_turn_fn=lambda ctx: f"ran:{ctx['idempotency_key']}",
        post_fn=lambda ch, msg: fired.append(msg),
    )
    first_claim = scheduler_1.tick(now=now)
    # Simulate restart with a fresh scheduler instance at the same timestamp.
    scheduler_2 = WorkerScheduler(
        store,
        DEFAULT_ORG_ID,
        run_turn_fn=lambda ctx: f"ran:{ctx['idempotency_key']}",
        post_fn=lambda ch, msg: fired.append(msg),
    )
    second_claim = scheduler_2.tick(now=now)
    assert len(first_claim) == 1, f"expected 1 claim, got {len(first_claim)}"
    assert len(second_claim) == 0, f"expected 0 duplicate claims after restart, got {len(second_claim)}"
    assert len(fired) == 1, f"expected single fire, got {len(fired)}"
    print(f"OK schedule={sched['id']} fired_once={fired[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
