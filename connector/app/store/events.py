"""Repository functions for the events table."""

import copy
import uuid

from psycopg.types.json import Jsonb

from . import audit as store_audit
from .db import now_utc, str_uuid, to_iso
from .encrypted import decrypt_json_field, encrypt_json_field


def _norm_event(row: dict, store=None) -> dict:
    data = copy.deepcopy(row["data"]) if row["data"] is not None else {}
    if store is not None:
        data = decrypt_json_field(store, str(row["org_id"]), "events.data", data, expected_record_id=str(row["id"]))
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str_uuid(row["investigation_id"]),
        "incident_id": row["incident_id"],
        "step_run_id": str_uuid(row.get("step_run_id")),
        "ts": to_iso(row["ts"], timespec="milliseconds"),
        "type": row["type"],
        "data": data,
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
    audit_row: dict | None = None,
) -> dict:
    """Append one event. `audit_row`, if given, is stored in the same transaction."""
    ev_id = str(uuid.uuid4())
    data_val = copy.deepcopy(data) if data is not None else {}
    stored_data = encrypt_json_field(store, org_id, "events.data", ev_id, data_val)
    ts_val = ts or now_utc()
    if audit_row is not None:
        audit_row = store_audit.encrypt_rows_for_storage(store, [audit_row])[0]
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
                "data": stored_data,
                "seq": store.db.next_event_seq(),
            }
            store.db.events.append(row)
            if audit_row is not None:
                store_audit.insert_in_memory(store.db, [audit_row])
            return _norm_event(row, store)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO events (id, org_id, investigation_id, incident_id, step_run_id, ts, type, data)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id, org_id, investigation_id, incident_id, step_run_id, ts, type, data
            """,
            (ev_id, org_id, investigation_id, incident_id, step_run_id, ts_val, type_, Jsonb(stored_data)),
        ).fetchone()
        if audit_row is not None:
            store_audit.insert_in_transaction(conn, [audit_row])
    return _norm_event(row, store)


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
                _norm_event(r, store)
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
    return [_norm_event(r, store) for r in rows]
