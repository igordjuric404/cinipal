"""Durable worker scheduler (DBOS-backed) and Slack schedule turn handler (M15-05, REQ-WF-059).

The connector writes schedule rows only after the `schedule` agent turn returns; the
agent container never writes to Postgres. Due schedules are claimed atomically with an
idempotency key so a restart between claim and enqueue never fires a duplicate.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from .store import schedules as store_schedules

SchedulePermissionError = store_schedules.SchedulePermissionError


def apply_schedule_turn_result(
    store,
    org_id: str,
    *,
    worker_id: str,
    channel_id: str,
    actor_id: str,
    actor_is_admin: bool = False,
    result: dict[str, Any],
    events=None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Apply the structured output of a `schedule` agent turn in the connector."""
    if not isinstance(result, dict):
        raise ValueError("schedule turn result must be an object")

    if result.get("ask"):
        return {"kind": "ask", "question": str(result["ask"]).strip(), "changed": False}

    action = result.get("action")
    if action == "list":
        rows = store_schedules.list_schedules(store, org_id, worker_id=worker_id)
        return {"kind": "list", "schedules": rows, "changed": False}

    if action == "create":
        run_at_raw = result.get("run_at")
        run_at = datetime.fromisoformat(run_at_raw) if isinstance(run_at_raw, str) and run_at_raw else None
        tz_name = str(result.get("timezone") or "").strip()
        if not tz_name:
            return {
                "kind": "ask",
                "question": "Which timezone should this schedule use (for example, UTC or America/New_York)?",
                "changed": False,
            }
        row = store_schedules.create_schedule(
            store,
            org_id,
            worker_id=worker_id,
            channel_id=channel_id,
            created_by=actor_id,
            kind=str(result["kind"]),
            tz_name=tz_name,
            instructions=str(result["instructions"]),
            run_at=run_at,
            every=result.get("every"),
            unit=result.get("unit"),
            now=now,
        )
        if events is not None:
            events.add(
                channel_id,
                "schedule_created",
                {"user_id": actor_id, "schedule_id": row["id"], "kind": row["kind"]},
            )
        return {"kind": "create", "schedule": row, "changed": True}

    if action == "edit":
        schedule_id = str(result["schedule_id"])
        run_at_raw = result.get("run_at")
        run_at = datetime.fromisoformat(run_at_raw) if isinstance(run_at_raw, str) and run_at_raw else None
        row = store_schedules.update_schedule(
            store,
            org_id,
            schedule_id,
            worker_id=worker_id,
            actor_id=actor_id,
            actor_is_admin=actor_is_admin,
            instructions=result.get("instructions"),
            every=result.get("every"),
            unit=result.get("unit"),
            tz_name=result.get("timezone"),
            status=result.get("status"),
            run_at=run_at,
            now=now,
        )
        if events is not None:
            events.add(
                channel_id,
                "schedule_updated",
                {"user_id": actor_id, "schedule_id": row["id"], "status": row["status"]},
            )
        return {"kind": "edit", "schedule": row, "changed": True}

    if action == "delete":
        schedule_id = str(result["schedule_id"])
        row = store_schedules.delete_schedule(
            store,
            org_id,
            schedule_id,
            worker_id=worker_id,
            actor_id=actor_id,
            actor_is_admin=actor_is_admin,
            now=now,
        )
        if events is not None:
            events.add(
                channel_id,
                "schedule_deleted",
                {"user_id": actor_id, "schedule_id": row["id"]},
            )
        return {"kind": "delete", "schedule": row, "changed": True}

    raise ValueError(f"unsupported schedule action: {action!r}")


class WorkerScheduler:
    """Durable DBOS-backed scheduler that claims due schedules and dispatches each once."""

    def __init__(
        self,
        store,
        org_id: str,
        *,
        run_turn_fn: Callable[[dict[str, Any]], str],
        post_fn: Callable[[str, str], Any],
        events=None,
    ) -> None:
        self.store = store
        self.org_id = org_id
        self.run_turn_fn = run_turn_fn
        self.post_fn = post_fn
        self.events = events

    def tick(self, *, now: datetime | None = None, enqueue_fn: Callable[[dict[str, Any]], None] | None = None) -> list[dict[str, Any]]:
        """Claim due schedules atomically and dispatch (or enqueue) each once."""
        claimed = store_schedules.claim_due_schedules(self.store, self.org_id, now=now)
        for item in claimed:
            if enqueue_fn is not None:
                enqueue_fn(item)
            else:
                self.execute_fire(item)
        return claimed

    def execute_fire(self, claimed_item: dict[str, Any]) -> bool:
        """Execute a claimed fire unless it was cancelled (e.g. schedule deleted before start)."""
        ikey = claimed_item["idempotency_key"]
        if not store_schedules.transition_fire(
            self.store, self.org_id, ikey, expected="queued", new_status="running"
        ):
            return False
        sched = claimed_item["schedule"]
        output = self.run_turn_fn(
            {
                "schedule_id": sched["id"],
                "worker_id": sched["worker_id"],
                "channel_id": sched["channel_id"],
                "instructions": sched["instructions"],
                "fired_for": claimed_item["fired_for"],
                "idempotency_key": ikey,
            }
        )
        self.post_fn(sched["channel_id"], output)
        store_schedules.transition_fire(
            self.store, self.org_id, ikey, expected="running", new_status="done"
        )
        if self.events is not None:
            self.events.add(
                sched["channel_id"],
                "schedule_fired",
                {
                    "schedule_id": sched["id"],
                    "idempotency_key": ikey,
                    "fired_for": claimed_item["fired_for"],
                },
            )
        return True
