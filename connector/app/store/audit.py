"""Repository functions for the append-only audit_events table. There is no update or delete."""

import copy
from collections.abc import Iterable

from psycopg.types.json import Jsonb

from .. import audit_redact
from .db import now_utc, str_uuid, to_iso

APP_ROLE = "cinipal_app"

COLUMNS: tuple[str, ...] = (
    "event_id", "org_id", "time", "category", "activity_type",
    "actor_type", "actor_id", "actor_surface",
    "action_id", "tool", "integration_key", "permission",
    "source_kind", "source_id", "team_id", "task_id", "credential_used", "outcome",
    "incident_id", "payload",
)
_COLUMN_SQL = ", ".join(COLUMNS)
_INSERT_SQL = (
    f"INSERT INTO audit_events ({_COLUMN_SQL}) VALUES ({', '.join(['%s'] * len(COLUMNS))}) "
    "ON CONFLICT (event_id) DO NOTHING"
)


def _params(row: dict) -> list:
    return [Jsonb(row[c]) if c == "payload" else row[c] for c in COLUMNS]


def _norm_audit(row: dict) -> dict:
    out = {c: copy.deepcopy(row[c]) for c in COLUMNS}
    out["event_id"] = str_uuid(row["event_id"])
    out["org_id"] = str_uuid(row["org_id"])
    out["time"] = to_iso(row["time"], timespec="milliseconds")
    return out


_REDACT_TEXT_COLS = (
    "actor_id", "tool", "integration_key", "permission", "source_id", "task_id", "credential_used",
)


def _prepare_row(row: dict) -> dict:
    """Redact and allow-list a row's payload and text columns fail-closed before any write."""
    prepared = dict(row)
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
    with conn.cursor() as cur:
        cur.executemany(_INSERT_SQL, (_params(r) for r in prepared))
    conn.execute("RESET ROLE")


def insert_in_memory(db, rows: Iterable[dict]) -> None:
    """Call with db.lock held."""
    prepared = [_prepare_row(r) for r in rows]
    for row in prepared:
        db.audit_events.setdefault(row["event_id"], copy.deepcopy(row))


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
) -> list[dict]:
    """Audit rows of one org, oldest first."""
    wanted = {
        k: v
        for k, v in (("action_id", action_id), ("category", category), ("activity_type", activity_type))
        if v is not None
    }
    if store.is_memory:
        with store.db.lock:
            rows = [
                r for r in store.db.audit_events.values()
                if r["org_id"] == org_id and all(r[k] == v for k, v in wanted.items())
            ]
            return [_norm_audit(r) for r in sorted(rows, key=lambda r: r["time"])]
    where = " AND ".join(["org_id = %s", *(f"{k} = %s" for k in wanted)])
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT {_COLUMN_SQL} FROM audit_events WHERE {where} ORDER BY time, event_id",
            [org_id, *wanted.values()],
        ).fetchall()
    return [_norm_audit(r) for r in rows]
