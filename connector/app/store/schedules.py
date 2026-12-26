"""Repository and DST-safe next-run computation for worker schedules (M15-05, REQ-WF-059)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .db import now_utc, to_iso

SCHEDULE_KINDS: tuple[str, ...] = ("once", "recurring")
SCHEDULE_UNITS: tuple[str, ...] = ("hour", "day")
SCHEDULE_STATUSES: tuple[str, ...] = ("active", "paused", "deleted")


class SchedulePermissionError(PermissionError):
    """Raised when an actor attempts to modify a schedule they do not own or from another worker."""


def validate_timezone(tz_name: str) -> ZoneInfo:
    raw = (tz_name or "").strip()
    if not raw:
        raise ValueError("timezone is required")
    try:
        return ZoneInfo(raw)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"invalid IANA timezone: {tz_name!r}") from exc


def compute_next_run(
    kind: str,
    *,
    tz_name: str,
    run_at: datetime | None = None,
    every: int | None = None,
    unit: str | None = None,
    after: datetime | None = None,
) -> datetime | None:
    """Compute the next UTC run time, preserving wall-clock time across DST for daily schedules."""
    tz = validate_timezone(tz_name)
    ref_utc = (after or now_utc()).astimezone(timezone.utc)

    if kind == "once":
        if run_at is None:
            raise ValueError("run_at is required for a one-time schedule")
        target = run_at.replace(tzinfo=tz) if run_at.tzinfo is None else run_at
        return target.astimezone(timezone.utc)

    if kind != "recurring":
        raise ValueError(f"unsupported schedule kind: {kind!r}")
    if every is None or int(every) <= 0:
        raise ValueError("every must be a positive integer for recurring schedules")
    if unit not in SCHEDULE_UNITS:
        raise ValueError(f"unit must be one of {SCHEDULE_UNITS}, got {unit!r}")

    step = int(every)
    anchor_utc = (
        (run_at.replace(tzinfo=tz) if run_at.tzinfo is None else run_at).astimezone(timezone.utc)
        if run_at is not None
        else ref_utc
    )

    if unit == "hour":
        nxt = anchor_utc + timedelta(hours=step)
        while nxt <= ref_utc:
            nxt += timedelta(hours=step)
        return nxt

    # unit == "day": preserve local wall-clock time in the stored IANA timezone across DST.
    local_anchor = anchor_utc.astimezone(tz)
    days_added = step
    while True:
        cand_naive = local_anchor.replace(tzinfo=None) + timedelta(days=days_added)
        cand_local = cand_naive.replace(tzinfo=tz)
        cand_utc = cand_local.astimezone(timezone.utc)
        if cand_utc > ref_utc:
            return cand_utc
        days_added += step


def _norm_schedule(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "worker_id": str(row["worker_id"]),
        "channel_id": row["channel_id"],
        "created_by": row["created_by"],
        "kind": row["kind"],
        "run_at": to_iso(row["run_at"]) if row.get("run_at") is not None else None,
        "every": row.get("every"),
        "unit": row.get("unit"),
        "timezone": row["timezone"],
        "instructions": row["instructions"],
        "status": row["status"],
        "next_run_at": to_iso(row["next_run_at"]) if row.get("next_run_at") is not None else None,
        "last_run_at": to_iso(row["last_run_at"]) if row.get("last_run_at") is not None else None,
        "created_at": to_iso(row["created_at"]) if row.get("created_at") is not None else None,
        "updated_at": to_iso(row["updated_at"]) if row.get("updated_at") is not None else None,
    }


def _norm_fire(row: dict) -> dict:
    return {
        "idempotency_key": row["idempotency_key"],
        "org_id": str(row["org_id"]),
        "schedule_id": str(row["schedule_id"]),
        "fired_for": to_iso(row["fired_for"]) if row.get("fired_for") is not None else None,
        "status": row["status"],
        "created_at": to_iso(row["created_at"]) if row.get("created_at") is not None else None,
    }


def create_schedule(
    store,
    org_id: str,
    *,
    worker_id: str,
    channel_id: str,
    created_by: str,
    kind: str,
    tz_name: str,
    instructions: str,
    run_at: datetime | None = None,
    every: int | None = None,
    unit: str | None = None,
    now: datetime | None = None,
) -> dict:
    validate_timezone(tz_name)
    if not (instructions or "").strip():
        raise ValueError("instructions are required")
    ts = (now or now_utc()).astimezone(timezone.utc)
    if kind == "once":
        next_run = compute_next_run("once", tz_name=tz_name, run_at=run_at, after=ts)
    else:
        next_run = (
            run_at.astimezone(timezone.utc)
            if (run_at is not None and run_at.astimezone(timezone.utc) > ts)
            else compute_next_run("recurring", tz_name=tz_name, run_at=run_at, every=every, unit=unit, after=ts)
        )

    if store.is_memory:
        with store.db.lock:
            sid = str(uuid.uuid4())
            row = {
                "id": sid,
                "org_id": org_id,
                "worker_id": worker_id,
                "channel_id": channel_id,
                "created_by": created_by,
                "kind": kind,
                "run_at": run_at,
                "every": every,
                "unit": unit,
                "timezone": tz_name,
                "instructions": instructions.strip(),
                "status": "active",
                "next_run_at": next_run,
                "last_run_at": None,
                "created_at": ts,
                "updated_at": ts,
            }
            store.db.schedules[sid] = row
            return _norm_schedule(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO schedules (
                org_id, worker_id, channel_id, created_by, kind, run_at, every, unit,
                timezone, instructions, status, next_run_at, created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'active', %s, %s, %s)
            RETURNING id, org_id, worker_id, channel_id, created_by, kind, run_at, every, unit,
                      timezone, instructions, status, next_run_at, last_run_at, created_at, updated_at
            """,
            (
                org_id,
                worker_id,
                channel_id,
                created_by,
                kind,
                run_at,
                every,
                unit,
                tz_name,
                instructions.strip(),
                next_run,
                ts,
                ts,
            ),
        ).fetchone()
    return _norm_schedule(row)


def get_schedule(store, org_id: str, schedule_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.schedules.get(schedule_id)
            if row is None or row["org_id"] != org_id:
                return None
            return _norm_schedule(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, worker_id, channel_id, created_by, kind, run_at, every, unit,
                   timezone, instructions, status, next_run_at, last_run_at, created_at, updated_at
            FROM schedules
            WHERE org_id = %s AND id = %s
            """,
            (org_id, schedule_id),
        ).fetchone()
    return _norm_schedule(row) if row is not None else None


def list_schedules(store, org_id: str, *, worker_id: str, include_deleted: bool = False) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_schedule(r)
                for r in store.db.schedules.values()
                if r["org_id"] == org_id
                and r["worker_id"] == worker_id
                and (include_deleted or r["status"] != "deleted")
            ]
            rows.sort(key=lambda r: r["created_at"] or "")
            return rows

    sql = """
        SELECT id, org_id, worker_id, channel_id, created_by, kind, run_at, every, unit,
               timezone, instructions, status, next_run_at, last_run_at, created_at, updated_at
        FROM schedules
        WHERE org_id = %s AND worker_id = %s
    """
    if not include_deleted:
        sql += " AND status <> 'deleted'"
    sql += " ORDER BY created_at ASC"
    with store.connection() as conn:
        rows = conn.execute(sql, (org_id, worker_id)).fetchall()
    return [_norm_schedule(r) for r in rows]


def _check_can_modify(row: dict, *, worker_id: str, actor_id: str, actor_is_admin: bool) -> None:
    if str(row["worker_id"]) != str(worker_id):
        raise SchedulePermissionError("cannot modify a schedule belonging to another worker")
    if not actor_is_admin and row["created_by"] != actor_id:
        raise SchedulePermissionError("only the schedule creator or an admin may edit or delete it")


def update_schedule(
    store,
    org_id: str,
    schedule_id: str,
    *,
    worker_id: str,
    actor_id: str,
    actor_is_admin: bool = False,
    instructions: str | None = None,
    every: int | None = None,
    unit: str | None = None,
    tz_name: str | None = None,
    status: str | None = None,
    run_at: datetime | None = None,
    now: datetime | None = None,
) -> dict:
    existing = get_schedule(store, org_id, schedule_id)
    if existing is None or existing["status"] == "deleted":
        raise KeyError(f"schedule not found: {schedule_id}")
    _check_can_modify(existing, worker_id=worker_id, actor_id=actor_id, actor_is_admin=actor_is_admin)

    new_tz = tz_name if tz_name is not None else existing["timezone"]
    validate_timezone(new_tz)
    new_instructions = instructions.strip() if instructions is not None else existing["instructions"]
    new_every = every if every is not None else existing["every"]
    new_unit = unit if unit is not None else existing["unit"]
    new_status = status if status is not None else existing["status"]
    if new_status not in SCHEDULE_STATUSES:
        raise ValueError(f"invalid status: {new_status!r}")
    ts = (now or now_utc()).astimezone(timezone.utc)
    if new_status == "active" and (every is not None or unit is not None or tz_name is not None or run_at is not None):
        new_next = compute_next_run(
            existing["kind"],
            tz_name=new_tz,
            run_at=run_at,
            every=new_every,
            unit=new_unit,
            after=ts,
        )
    elif new_status != "active":
        new_next = None
    else:
        new_next = datetime.fromisoformat(existing["next_run_at"]) if existing["next_run_at"] else None

    if store.is_memory:
        with store.db.lock:
            row = store.db.schedules[schedule_id]
            row.update(
                {
                    "instructions": new_instructions,
                    "every": new_every,
                    "unit": new_unit,
                    "timezone": new_tz,
                    "status": new_status,
                    "next_run_at": new_next,
                    "updated_at": ts,
                }
            )
            return _norm_schedule(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE schedules
            SET instructions = %s, every = %s, unit = %s, timezone = %s,
                status = %s, next_run_at = %s, updated_at = %s
            WHERE org_id = %s AND id = %s
            RETURNING id, org_id, worker_id, channel_id, created_by, kind, run_at, every, unit,
                      timezone, instructions, status, next_run_at, last_run_at, created_at, updated_at
            """,
            (new_instructions, new_every, new_unit, new_tz, new_status, new_next, ts, org_id, schedule_id),
        ).fetchone()
    return _norm_schedule(row)


def delete_schedule(
    store,
    org_id: str,
    schedule_id: str,
    *,
    worker_id: str,
    actor_id: str,
    actor_is_admin: bool = False,
    now: datetime | None = None,
) -> dict:
    existing = get_schedule(store, org_id, schedule_id)
    if existing is None:
        raise KeyError(f"schedule not found: {schedule_id}")
    _check_can_modify(existing, worker_id=worker_id, actor_id=actor_id, actor_is_admin=actor_is_admin)
    ts = (now or now_utc()).astimezone(timezone.utc)

    if store.is_memory:
        with store.db.lock:
            row = store.db.schedules[schedule_id]
            row["status"] = "deleted"
            row["next_run_at"] = None
            row["updated_at"] = ts
            for fire in store.db.schedule_fires.values():
                if fire["org_id"] == org_id and fire["schedule_id"] == schedule_id and fire["status"] == "queued":
                    fire["status"] = "cancelled"
            return _norm_schedule(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE schedules
            SET status = 'deleted', next_run_at = NULL, updated_at = %s
            WHERE org_id = %s AND id = %s
            RETURNING id, org_id, worker_id, channel_id, created_by, kind, run_at, every, unit,
                      timezone, instructions, status, next_run_at, last_run_at, created_at, updated_at
            """,
            (ts, org_id, schedule_id),
        ).fetchone()
        conn.execute(
            """
            UPDATE schedule_fires
            SET status = 'cancelled'
            WHERE org_id = %s AND schedule_id = %s AND status = 'queued'
            """,
            (org_id, schedule_id),
        )
    return _norm_schedule(row)


def claim_due_schedules(store, org_id: str, *, now: datetime | None = None) -> list[dict]:
    """Atomically claim due schedules, advance next_run_at, and record idempotent fire rows."""
    ts = (now or now_utc()).astimezone(timezone.utc)
    claimed: list[dict] = []

    if store.is_memory:
        with store.db.lock:
            for row in list(store.db.schedules.values()):
                if row["org_id"] != org_id or row["status"] != "active":
                    continue
                due = row.get("next_run_at")
                if due is None:
                    continue
                due_utc = due.astimezone(timezone.utc)
                if due_utc > ts:
                    continue
                ikey = f"{row['id']}:{to_iso(due_utc)}"
                if ikey not in store.db.schedule_fires:
                    fire = {
                        "idempotency_key": ikey,
                        "org_id": org_id,
                        "schedule_id": row["id"],
                        "fired_for": due_utc,
                        "status": "queued",
                        "created_at": ts,
                    }
                    store.db.schedule_fires[ikey] = fire
                    claimed.append({**_norm_fire(fire), "schedule": _norm_schedule(row)})
                row["last_run_at"] = ts
                row["updated_at"] = ts
                if row["kind"] == "once":
                    row["next_run_at"] = None
                    row["status"] = "paused"
                else:
                    row["next_run_at"] = compute_next_run(
                        "recurring",
                        tz_name=row["timezone"],
                        run_at=due_utc,
                        every=row["every"],
                        unit=row["unit"],
                        after=ts,
                    )
        return claimed

    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, worker_id, channel_id, created_by, kind, run_at, every, unit,
                   timezone, instructions, status, next_run_at, last_run_at, created_at, updated_at
            FROM schedules
            WHERE org_id = %s AND status = 'active' AND next_run_at IS NOT NULL AND next_run_at <= %s
            FOR UPDATE SKIP LOCKED
            """,
            (org_id, ts),
        ).fetchall()
        for row in rows:
            due_utc = row["next_run_at"].astimezone(timezone.utc)
            ikey = f"{row['id']}:{to_iso(due_utc)}"
            inserted = conn.execute(
                """
                INSERT INTO schedule_fires (idempotency_key, org_id, schedule_id, fired_for, status, created_at)
                VALUES (%s, %s, %s, %s, 'queued', %s)
                ON CONFLICT (idempotency_key) DO NOTHING
                RETURNING idempotency_key, org_id, schedule_id, fired_for, status, created_at
                """,
                (ikey, org_id, row["id"], due_utc, ts),
            ).fetchone()
            if row["kind"] == "once":
                new_next, new_status = None, "paused"
            else:
                new_next = compute_next_run(
                    "recurring",
                    tz_name=row["timezone"],
                    run_at=due_utc,
                    every=row["every"],
                    unit=row["unit"],
                    after=ts,
                )
                new_status = "active"
            conn.execute(
                """
                UPDATE schedules
                SET last_run_at = %s, next_run_at = %s, status = %s, updated_at = %s
                WHERE org_id = %s AND id = %s
                """,
                (ts, new_next, new_status, ts, org_id, row["id"]),
            )
            if inserted is not None:
                claimed.append({**_norm_fire(inserted), "schedule": _norm_schedule(row)})
    return claimed


def get_fire(store, org_id: str, idempotency_key: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.schedule_fires.get(idempotency_key)
            if row is None or row["org_id"] != org_id:
                return None
            return _norm_fire(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT idempotency_key, org_id, schedule_id, fired_for, status, created_at
            FROM schedule_fires
            WHERE org_id = %s AND idempotency_key = %s
            """,
            (org_id, idempotency_key),
        ).fetchone()
    return _norm_fire(row) if row is not None else None


def transition_fire(store, org_id: str, idempotency_key: str, *, expected: str, new_status: str) -> bool:
    if store.is_memory:
        with store.db.lock:
            row = store.db.schedule_fires.get(idempotency_key)
            if row is None or row["org_id"] != org_id or row["status"] != expected:
                return False
            row["status"] = new_status
            return True

    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE schedule_fires
            SET status = %s
            WHERE org_id = %s AND idempotency_key = %s AND status = %s
            RETURNING idempotency_key
            """,
            (new_status, org_id, idempotency_key, expected),
        ).fetchone()
    return row is not None
