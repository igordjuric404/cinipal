"""Repository functions for the events table."""

import copy
import uuid

from psycopg.types.json import Jsonb

from . import action_history as store_action_history
from . import audit as store_audit
from .db import now_utc, str_uuid, to_iso


def _norm_event(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str_uuid(row["investigation_id"]),
        "incident_id": row["incident_id"],
        "step_run_id": str_uuid(row.get("step_run_id")),
        "ts": to_iso(row["ts"], timespec="milliseconds"),
        "type": row["type"],
        "data": copy.deepcopy(row["data"]) if row["data"] is not None else {},
    }


def append_event(
    store,
    org_id: str,
    *,
    incident_id: str,
    type_: str,
    data: dict | None = None,
    investigation_id: str | None = None,
    step_run_id: str | None = None,
    ts=None,
    event_id: str | None = None,
    audit_row: dict | None = None,
    history_row: dict | None = None,
) -> dict:
    """Append one event. `audit_row` and `history_row`, if given, are stored in the same transaction."""
    ev_id = event_id or str(uuid.uuid4())
    data_val = copy.deepcopy(data) if data is not None else {}
    ts_val = ts or now_utc()
    if store.is_memory:
        with store.db.lock:
            row = {
                "id": ev_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "incident_id": incident_id,
                "step_run_id": step_run_id,
                "ts": ts_val,
                "type": type_,
                "data": data_val,
                "seq": store.db.next_event_seq(),
            }
            store.db.events.append(row)
            if audit_row is not None:
                store_audit.insert_in_memory(store.db, [audit_row])
            if history_row is not None:
                store_action_history.insert_in_memory(store.db, history_row)
            return _norm_event(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO events (id, org_id, investigation_id, incident_id, step_run_id, ts, type, data)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id, org_id, investigation_id, incident_id, step_run_id, ts, type, data
            """,
            (ev_id, org_id, investigation_id, incident_id, step_run_id, ts_val, type_, Jsonb(data_val)),
        ).fetchone()
        if audit_row is not None:
            store_audit.insert_in_transaction(conn, [audit_row])
        if history_row is not None:
            store_action_history.insert_in_transaction(conn, history_row)
    return _norm_event(row)


def list_events(
    store,
    org_id: str,
    *,
    incident_id: str | None = None,
    investigation_id: str | None = None,
    event_type: str | None = None,
) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_event(r)
                for r in store.db.events
                if r["org_id"] == org_id
                and (incident_id is None or r["incident_id"] == incident_id)
                and (investigation_id is None or r["investigation_id"] == investigation_id)
                and (event_type is None or r["type"] == event_type)
            ]
            return rows

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if incident_id is not None:
        clauses.append("incident_id = %s")
        params.append(incident_id)
    if investigation_id is not None:
        clauses.append("investigation_id = %s")
        params.append(investigation_id)
    if event_type is not None:
        clauses.append("type = %s")
        params.append(event_type)
    sql = (
        "SELECT id, org_id, investigation_id, incident_id, step_run_id, ts, type, data "
        f"FROM events WHERE {' AND '.join(clauses)} ORDER BY seq ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_event(r) for r in rows]
