"""Repository functions for the append-only audit_events table.

App writers run as cinipal_app (INSERT and SELECT only). Expired day partitions are dropped
exclusively by the audit_retention role (M06-07)."""

import copy
import re
from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from psycopg import sql
from psycopg.types.json import Jsonb

from .. import audit_redact
from .db import now_utc, str_uuid, to_iso

APP_ROLE = "cinipal_app"
RETENTION_ROLE = "audit_retention"
RETENTION_LOCK_ID = 40607
_PARTITION_RE = re.compile(r"^audit_events_(\d{4})_(\d{2})_(\d{2})$")

COLUMNS: tuple[str, ...] = (
    "event_id", "org_id", "time", "category", "activity_type",
    "actor_type", "actor_id", "actor_surface",
    "action_id", "tool", "integration_key", "permission",
    "source_kind", "source_id", "team_id", "task_id", "credential_used", "outcome",
    "incident_id", "payload", "investigation_id",
    "requester_id", "approver_id", "policy_applied", "origin", "alert_id",
)
# Postgres generates these from action_id, event_id, and (actor_id, actor_type) (M01-05, M12-01).
GENERATED_COLUMNS: tuple[str, ...] = ("proposal_id", "dedupe_key", "actor")
_COLUMN_SQL = ", ".join(COLUMNS)
_SELECT_SQL = ", ".join(COLUMNS + GENERATED_COLUMNS)
_INSERT_SQL = (
    f"INSERT INTO audit_events ({_COLUMN_SQL}) VALUES ({', '.join(['%s'] * len(COLUMNS))}) "
    "ON CONFLICT (event_id, time) DO NOTHING"
)


def _utc_datetime(value: datetime | str) -> datetime:
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _utc_date(value: datetime | str) -> date:
    return _utc_datetime(value).date()


def _params(row: dict) -> list:
    return [Jsonb(row[c]) if c == "payload" else row[c] for c in COLUMNS]


def _norm_audit(row: dict, *, timespec: str = "milliseconds") -> dict:
    out = {c: copy.deepcopy(row[c]) for c in COLUMNS}
    out["event_id"] = str_uuid(row["event_id"])
    out["org_id"] = str_uuid(row["org_id"])
    out["investigation_id"] = str_uuid(row["investigation_id"])
    out["time"] = to_iso(row["time"], timespec=timespec)
    out["proposal_id"] = row["proposal_id"]
    out["dedupe_key"] = str_uuid(row["dedupe_key"])
    out["actor"] = row["actor"]
    return out


_REDACT_TEXT_COLS = (
    "actor_id", "tool", "integration_key", "permission", "source_id", "task_id", "credential_used",
    "requester_id", "approver_id", "policy_applied", "alert_id",
)


def _prepare_row(row: dict) -> dict:
    """Redact and allow-list a row's payload and text columns fail-closed before any write."""
    prepared = {
        "investigation_id": None,
        "requester_id": None,
        "approver_id": None,
        "policy_applied": None,
        "origin": None,
        "alert_id": None,
        **row,
    }
    for col in _REDACT_TEXT_COLS:
        val = prepared.get(col)
        if isinstance(val, str):
            prepared[col] = audit_redact.redact_secrets(val.replace("\x00", ""))
    prepared["payload"] = audit_redact.redact_payload(
        row["category"],
        row["activity_type"],
        row.get("payload"),
    )
    return prepared


def insert_in_transaction(conn, rows: Iterable[dict]) -> None:
    """Insert as the app role inside the caller's transaction. An event_id already stored is skipped."""
    prepared = [_prepare_row(r) for r in rows]
    if not prepared:
        return
    conn.execute(f"SET LOCAL ROLE {APP_ROLE}")
    for day in sorted({_utc_date(r["time"]) for r in prepared}):
        conn.execute("SELECT public.audit_events_ensure_partition(%s)", (day,))
    with conn.cursor() as cur:
        cur.executemany(_INSERT_SQL, (_params(r) for r in prepared))
    conn.execute("RESET ROLE")


def insert_in_memory(db, rows: Iterable[dict]) -> None:
    """Call with db.lock held."""
    prepared = [_prepare_row(r) for r in rows]
    for row in prepared:
        generated = {
            "proposal_id": row["action_id"],
            "dedupe_key": row["event_id"],
            "actor": row.get("actor_id") or row["actor_type"],
        }
        db.audit_events.setdefault(row["event_id"], {**copy.deepcopy(row), **generated})


def insert_audit_events(store, rows: Iterable[dict]) -> None:
    if store.is_memory:
        with store.db.lock:
            insert_in_memory(store.db, rows)
        return
    with store.connection() as conn:
        insert_in_transaction(conn, rows)


def import_once(store, org_id: str, source: str, rows: Iterable[dict]) -> bool:
    """Insert `rows` and mark `source` as imported, in one transaction. False if it was imported before."""
    if store.is_memory:
        with store.db.lock:
            if (org_id, source) in store.db.audit_imports:
                return False
            insert_in_memory(store.db, list(rows))
            store.db.audit_imports[(org_id, source)] = now_utc()
            return True
    with store.connection() as conn:
        marked = conn.execute(
            "INSERT INTO audit_imports (org_id, source) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING source",
            (org_id, source),
        ).fetchone()
        if marked is None:
            return False
        insert_in_transaction(conn, rows)
    return True


def list_audit_events(
    store,
    org_id: str,
    *,
    action_id: str | None = None,
    category: str | None = None,
    activity_type: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    newest_first: bool = False,
    end_exclusive: bool = False,
    before: tuple[datetime, UUID] | None = None,
    limit: int | None = None,
) -> list[dict]:
    """Audit rows of one org; limited reads retain full timestamp precision for keyset paging."""
    wanted = {
        k: v
        for k, v in (("action_id", action_id), ("category", category), ("activity_type", activity_type))
        if v is not None
    }
    start_utc = _utc_datetime(start_time) if start_time is not None else None
    end_utc = _utc_datetime(end_time) if end_time is not None else None
    timespec = "microseconds" if limit is not None else "milliseconds"
    if store.is_memory:
        with store.db.lock:
            rows = []
            for r in store.db.audit_events.values():
                if r["org_id"] != org_id or any(r[k] != v for k, v in wanted.items()):
                    continue
                ts = _utc_datetime(r["time"])
                if start_utc is not None and ts < start_utc:
                    continue
                if end_utc is not None and (ts > end_utc or (end_exclusive and ts == end_utc)):
                    continue
                if before is not None and (ts, UUID(str(r["event_id"]))) >= before:
                    continue
                rows.append(r)
            if newest_first:
                ordered = sorted(
                    rows,
                    key=lambda r: (_utc_datetime(r["time"]), UUID(str(r["event_id"]))),
                    reverse=True,
                )
            else:
                ordered = sorted(rows, key=lambda r: _utc_datetime(r["time"]))
            return [_norm_audit(r, timespec=timespec) for r in ordered[:limit]]
    clauses = ["org_id = %s", *(f"{k} = %s" for k in wanted)]
    params: list = [org_id, *wanted.values()]
    if start_utc is not None:
        clauses.append("time >= %s")
        params.append(start_utc)
    if end_utc is not None:
        clauses.append("time < %s" if end_exclusive else "time <= %s")
        params.append(end_utc)
    if before is not None:
        clauses.append("(time, event_id) < (%s, %s)")
        params.extend(before)
    where = " AND ".join(clauses)
    order = "time DESC, event_id DESC" if newest_first else "time, event_id"
    limit_sql = " LIMIT %s" if limit is not None else ""
    if limit is not None:
        params.append(limit)
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT {_SELECT_SQL} FROM audit_events WHERE {where} ORDER BY {order}{limit_sql}",
            params,
        ).fetchall()
    return [_norm_audit(r, timespec=timespec) for r in rows]


def _partition_day(name: str) -> date | None:
    match = _PARTITION_RE.match(name)
    if not match:
        return None
    return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))


def list_audit_partitions(store) -> list[str]:
    """List child partition table names of audit_events, sorted chronologically."""
    if store.is_memory:
        return []
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT c.relname
              FROM pg_inherits i
              JOIN pg_class p ON p.oid = i.inhparent
              JOIN pg_namespace pn ON pn.oid = p.relnamespace
              JOIN pg_class c ON c.oid = i.inhrelid
             WHERE pn.nspname = 'public' AND p.relname = 'audit_events'
             ORDER BY c.relname
            """
        ).fetchall()
    return [r["relname"] for r in rows]


def prune_audit_events(store, cutoff: datetime, *, maintenance_store=None) -> dict:
    """Drop expired audit day partitions (as `audit_retention` on Postgres) or expired rows (MemoryStore)."""
    if cutoff.tzinfo is None:
        raise ValueError("cutoff must have a time zone")
    cutoff_utc = cutoff.astimezone(timezone.utc)
    if maintenance_store is not None:
        with maintenance_store.connection() as conn:
            rows = conn.execute("SELECT * FROM public.audit_events_prune(%s)", (cutoff_utc,)).fetchall()
        return {"dropped_partitions": [r["audit_events_prune"] for r in rows], "deleted_rows": None}

    if store.is_memory:
        with store.db.lock:
            expired_ids = [
                eid for eid, row in store.db.audit_events.items()
                if _utc_datetime(row["time"]) < cutoff_utc
            ]
            for eid in expired_ids:
                del store.db.audit_events[eid]
            return {"dropped_partitions": [], "deleted_rows": len(expired_ids)}

    dropped: list[str] = []
    with store.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (RETENTION_LOCK_ID,))
        conn.execute(f"SET LOCAL ROLE {RETENTION_ROLE}")
        rows = conn.execute(
            """
            SELECT c.relname
              FROM pg_inherits i
              JOIN pg_class p ON p.oid = i.inhparent
              JOIN pg_namespace pn ON pn.oid = p.relnamespace
              JOIN pg_class c ON c.oid = i.inhrelid
             WHERE pn.nspname = 'public' AND p.relname = 'audit_events'
             ORDER BY c.relname
            """
        ).fetchall()
        for row in rows:
            part_name = row["relname"]
            part_day = _partition_day(part_name)
            if part_day is None:
                continue
            part_end = datetime(part_day.year, part_day.month, part_day.day, tzinfo=timezone.utc) + timedelta(days=1)
            if part_end <= cutoff_utc:
                conn.execute(
                    sql.SQL("ALTER TABLE public.audit_events DETACH PARTITION public.{}").format(
                        sql.Identifier(part_name)
                    )
                )
                conn.execute(sql.SQL("DROP TABLE IF EXISTS public.{}").format(sql.Identifier(part_name)))
                dropped.append(part_name)
        conn.execute("RESET ROLE")
    return {"dropped_partitions": dropped, "deleted_rows": None}
