"""Repository functions for the durable step ledger and shared evidence table."""

import copy
import uuid

from psycopg.types.json import Jsonb

from .db import now_utc, str_uuid
from .encrypted import decrypt_json_field, decrypt_text_field, encrypt_json_field, encrypt_text_field

LEDGER_KINDS: tuple[str, ...] = ("message", "evidence", "analysis", "sandbox")


def _validate_kind(kind: str) -> None:
    if kind not in LEDGER_KINDS:
        raise ValueError(f"unknown ledger kind: {kind!r}")


def _norm_ledger(row: dict, store=None) -> dict:
    payload = copy.deepcopy(row["payload"]) if row["payload"] is not None else {}
    if store is not None:
        payload = decrypt_json_field(store, str(row["org_id"]), "ledger_entries.payload", payload,
                                        expected_record_id=str(row["investigation_id"]))
    return {
        "id": int(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "step_run_id": str_uuid(row.get("step_run_id")),
        "kind": row["kind"],
        "payload": payload,
        "created_at": row["created_at"],
    }


def _norm_evidence(row: dict, store=None) -> dict:
    query_text = row["query_text"]
    result = copy.deepcopy(row["result"]) if row["result"] is not None else {}
    if store is not None:
        org_id = str(row["org_id"])
        record_id = str(row["id"])
        query_text = decrypt_text_field(store, org_id, "evidence.query_text", query_text, expected_record_id=record_id)
        result = decrypt_json_field(store, org_id, "evidence.result", result, expected_record_id=record_id)
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "source": row["source"],
        "query_text": query_text,
        "range_start": row["range_start"],
        "range_end": row["range_end"],
        "result_hash": row["result_hash"],
        "result": result,
        "created_at": row["created_at"],
    }


def append_ledger_entry(
    store,
    org_id: str,
    investigation_id: str,
    kind: str,
    payload: dict | None = None,
    *,
    step_run_id: str | None = None,
) -> dict:
    _validate_kind(kind)
    payload_val = copy.deepcopy(payload) if payload is not None else {}
    stored_payload = encrypt_json_field(store, org_id, "ledger_entries.payload", investigation_id, payload_val)
    if store.is_memory:
        with store.db.lock:
            row = {
                "id": store.db.next_ledger_id(),
                "org_id": org_id,
                "investigation_id": investigation_id,
                "step_run_id": step_run_id,
                "kind": kind,
                "payload": stored_payload,
                "created_at": now_utc(),
            }
            store.db.ledger_entries.append(row)
            return _norm_ledger(row, store)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO ledger_entries (org_id, investigation_id, step_run_id, kind, payload)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, org_id, investigation_id, step_run_id, kind, payload, created_at
            """,
            (org_id, investigation_id, step_run_id, kind, Jsonb(stored_payload)),
        ).fetchone()
    return _norm_ledger(row, store)


def list_ledger_entries(
    store,
    org_id: str,
    investigation_id: str,
    *,
    kind: str | None = None,
    step_run_id: str | None = None,
) -> list[dict]:
    if kind is not None:
        _validate_kind(kind)
    if store.is_memory:
        with store.db.lock:
            return [
                _norm_ledger(r, store)
                for r in store.db.ledger_entries
                if r["org_id"] == org_id
                and r["investigation_id"] == investigation_id
                and (kind is None or r["kind"] == kind)
                and (step_run_id is None or r["step_run_id"] == step_run_id)
            ]

    clauses = ["org_id = %s", "investigation_id = %s"]
    params: list = [org_id, investigation_id]
    if kind is not None:
        clauses.append("kind = %s")
        params.append(kind)
    if step_run_id is not None:
        clauses.append("step_run_id = %s")
        params.append(step_run_id)
    sql = (
        "SELECT id, org_id, investigation_id, step_run_id, kind, payload, created_at "
        f"FROM ledger_entries WHERE {' AND '.join(clauses)} ORDER BY id ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_ledger(r, store) for r in rows]


def add_evidence(
    store,
    org_id: str,
    investigation_id: str,
    *,
    source: str,
    query_text: str = "",
    range_start=None,
    range_end=None,
    result_hash: str = "",
    result: dict | None = None,
    step_run_id: str | None = None,
) -> dict:
    """Record a shared evidence row and also append a matching 'evidence' ledger entry."""
    ev_id = str(uuid.uuid4())
    result_val = copy.deepcopy(result) if result is not None else {}
    stored_query_text = encrypt_text_field(store, org_id, "evidence.query_text", ev_id, query_text)
    stored_result = encrypt_json_field(store, org_id, "evidence.result", ev_id, result_val)
    stored_ledger_payload = encrypt_json_field(
        store, org_id, "ledger_entries.payload", investigation_id,
        {
            "evidence_id": ev_id,
            "source": source,
            "query_text": query_text,
            "result_hash": result_hash,
        },
    )
    if store.is_memory:
        now = now_utc()
        with store.db.lock:
            row = {
                "id": ev_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "source": source,
                "query_text": stored_query_text,
                "range_start": range_start,
                "range_end": range_end,
                "result_hash": result_hash,
                "result": stored_result,
                "created_at": now,
            }
            store.db.evidence[ev_id] = row
            store.db.ledger_entries.append({
                "id": store.db.next_ledger_id(),
                "org_id": org_id,
                "investigation_id": investigation_id,
                "step_run_id": step_run_id,
                "kind": "evidence",
                "payload": stored_ledger_payload,
                "created_at": now,
            })
            return _norm_evidence(row, store)

    with store.connection() as conn:
        with conn.transaction():
            row = conn.execute(
                """
                INSERT INTO evidence (
                    id, org_id, investigation_id, source, query_text,
                    range_start, range_end, result_hash, result
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, org_id, investigation_id, source, query_text,
                          range_start, range_end, result_hash, result, created_at
                """,
                (
                    ev_id,
                    org_id,
                    investigation_id,
                    source,
                    stored_query_text,
                    range_start,
                    range_end,
                    result_hash,
                    Jsonb(stored_result),
                ),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO ledger_entries (org_id, investigation_id, step_run_id, kind, payload)
                VALUES (%s, %s, %s, 'evidence', %s)
                """,
                (org_id, investigation_id, step_run_id, Jsonb(stored_ledger_payload)),
            )
    return _norm_evidence(row, store)


def list_evidence_by_investigation(store, org_id: str, investigation_id: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_evidence(r, store)
                for r in store.db.evidence.values()
                if r["org_id"] == org_id and r["investigation_id"] == investigation_id
            ]
            rows.sort(key=lambda r: r["created_at"])
            return rows
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, investigation_id, source, query_text,
                   range_start, range_end, result_hash, result, created_at
            FROM evidence
            WHERE org_id = %s AND investigation_id = %s
            ORDER BY created_at ASC
            """,
            (org_id, investigation_id),
        ).fetchall()
    return [_norm_evidence(r, store) for r in rows]


def list_evidence_by_source(store, org_id: str, source: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_evidence(r, store)
                for r in store.db.evidence.values()
                if r["org_id"] == org_id and r["source"] == source
            ]
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            return rows
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, investigation_id, source, query_text,
                   range_start, range_end, result_hash, result, created_at
            FROM evidence
            WHERE org_id = %s AND source = %s
            ORDER BY created_at DESC
            """,
            (org_id, source),
        ).fetchall()
    return [_norm_evidence(r, store) for r in rows]
