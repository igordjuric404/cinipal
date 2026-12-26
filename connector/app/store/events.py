"""Repository functions for the events table."""

import copy
import uuid
from contextlib import nullcontext

from psycopg.types.json import Jsonb

from common.crypto import CryptoConfigError

from . import action_history as store_action_history
from . import audit as store_audit
from .db import now_utc, str_uuid, to_iso

PURPOSE_EVENT_DATA = "events.data"


def _resolve_crypto(store, crypto):
    return crypto if crypto is not None else getattr(store, "crypto", None)


def _norm_event(row: dict, *, crypto=None) -> dict:
    ev_id = str(row["id"])
    org_id = str(row["org_id"])
    data_ct = row.get("data_ciphertext")
    if data_ct is not None:
        if crypto is None:
            raise CryptoConfigError("encrypted events row requires an EnvelopeCrypto instance")
        data = crypto.decrypt_json(org_id, PURPOSE_EVENT_DATA, ev_id, bytes(data_ct))
    else:
        data = copy.deepcopy(row["data"]) if row["data"] is not None else {}
    return {
        "id": ev_id,
        "org_id": org_id,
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
    event_id: str | None = None,
    audit_row: dict | None = None,
    history_row: dict | None = None,
    legacy_type: str | None = None,
    crypto=None,
    conn=None,
    memory_locked: bool = False,
) -> dict:
    """Append one event. `audit_row` and `history_row`, if given, are stored in the same transaction."""
    ev_id = event_id or str(uuid.uuid4())
    data_val = copy.deepcopy(data) if data is not None else {}
    ts_val = ts or now_utc()
    enc = _resolve_crypto(store, crypto)

    def payload(id_: str) -> tuple[dict, bytes | None]:
        if enc is None:
            return data_val, None
        return {}, enc.encrypt_json(org_id, PURPOSE_EVENT_DATA, id_, data_val)

    stored_data, data_ct = payload(ev_id)
    legacy_id = str(uuid.uuid4()) if legacy_type is not None else None
    legacy_data, legacy_ct = payload(legacy_id) if legacy_id is not None else ({}, None)

    if store.is_memory:
        with nullcontext() if memory_locked else store.db.lock:
            row = {
                "id": ev_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "incident_id": incident_id,
                "step_run_id": step_run_id,
                "ts": ts_val,
                "type": type_,
                "data": stored_data,
                "data_ciphertext": data_ct,
                "seq": store.db.next_event_seq(),
            }
            store.db.events.append(row)
            if audit_row is not None:
                store_audit.insert_in_memory(store.db, [audit_row])
            if history_row is not None:
                store_action_history.insert_in_memory(store.db, history_row)
            if legacy_id is not None:
                store.db.events.append({
                    **row, "id": legacy_id, "type": legacy_type, "data": legacy_data,
                    "data_ciphertext": legacy_ct, "seq": store.db.next_event_seq(),
                })
            return _norm_event(row, crypto=enc)

    insert_sql = """
        INSERT INTO events (
            id, org_id, investigation_id, incident_id, step_run_id, ts, type, data, data_ciphertext
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id, org_id, investigation_id, incident_id, step_run_id, ts, type, data, data_ciphertext
    """
    with nullcontext(conn) if conn is not None else store.connection() as conn:
        row = conn.execute(
            insert_sql,
            (ev_id, org_id, investigation_id, incident_id, step_run_id, ts_val, type_, Jsonb(stored_data), data_ct),
        ).fetchone()
        if audit_row is not None:
            store_audit.insert_in_transaction(conn, [audit_row])
        if history_row is not None:
            store_action_history.insert_in_transaction(conn, history_row)
        if legacy_id is not None:
            conn.execute(insert_sql, (
                legacy_id, org_id, investigation_id, incident_id, step_run_id, ts_val, legacy_type,
                Jsonb(legacy_data), legacy_ct,
            ))
    return _norm_event(row, crypto=enc)


def list_events(
    store,
    org_id: str,
    *,
    incident_id: str | None = None,
    investigation_id: str | None = None,
    event_type: str | None = None,
    event_types: tuple[str, ...] | None = None,
    crypto=None,
) -> list[dict]:
    enc = _resolve_crypto(store, crypto)
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_event(r, crypto=enc)
                for r in store.db.events
                if r["org_id"] == org_id
                and (incident_id is None or r["incident_id"] == incident_id)
                and (investigation_id is None or r["investigation_id"] == investigation_id)
                and (event_type is None or r["type"] == event_type)
                and (event_types is None or r["type"] in event_types)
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
    if event_types is not None:
        clauses.append("type = ANY(%s)")
        params.append(list(event_types))
    sql = (
        "SELECT id, org_id, investigation_id, incident_id, step_run_id, ts, type, data, data_ciphertext "
        f"FROM events WHERE {' AND '.join(clauses)} ORDER BY seq ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_event(r, crypto=enc) for r in rows]
