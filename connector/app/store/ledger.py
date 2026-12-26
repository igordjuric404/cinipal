"""Repository functions for the durable step ledger and shared evidence table."""

import copy
import uuid

from psycopg.types.json import Jsonb

from common.crypto import CryptoConfigError

from .db import now_utc, str_uuid
from .workflows import current_step_run_id

LEDGER_KINDS: tuple[str, ...] = ("message", "evidence", "analysis", "sandbox")
PURPOSE_LEDGER_PAYLOAD = "ledger_entries.payload"
PURPOSE_EVIDENCE_QUERY_TEXT = "evidence.query_text"
PURPOSE_EVIDENCE_RESULT = "evidence.result"
PURPOSE_EVIDENCE_RESULT_REDACTED = "evidence.result_redacted"


def _resolve_crypto(store, crypto):
    return crypto if crypto is not None else getattr(store, "crypto", None)


def _validate_kind(kind: str) -> None:
    if kind not in LEDGER_KINDS:
        raise ValueError(f"unknown ledger kind: {kind!r}")


def _norm_ledger(row: dict, *, crypto=None) -> dict:
    payload_ct = row.get("payload_ciphertext")
    if payload_ct is not None:
        if crypto is None:
            raise CryptoConfigError("encrypted ledger_entries row requires an EnvelopeCrypto instance")
        aad_id = str(row["payload_aad_id"])
        payload = crypto.decrypt_json(str(row["org_id"]), PURPOSE_LEDGER_PAYLOAD, aad_id, bytes(payload_ct))
    else:
        payload = copy.deepcopy(row["payload"]) if row["payload"] is not None else {}
    return {
        "id": int(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "step_run_id": str_uuid(row.get("step_run_id")),
        "kind": row["kind"],
        "payload": payload,
        "created_at": row["created_at"],
    }


def _norm_evidence(row: dict, *, crypto=None) -> dict:
    ev_id = str(row["id"])
    org_id = str(row["org_id"])
    qt_ct = row.get("query_text_ciphertext")
    if qt_ct is not None:
        if crypto is None:
            raise CryptoConfigError("encrypted evidence row requires an EnvelopeCrypto instance")
        query_text = crypto.decrypt_text(org_id, PURPOSE_EVIDENCE_QUERY_TEXT, ev_id, bytes(qt_ct))
    else:
        query_text = row["query_text"]

    res_ct = row.get("result_ciphertext")
    if res_ct is not None:
        if crypto is None:
            raise CryptoConfigError("encrypted evidence row requires an EnvelopeCrypto instance")
        result = crypto.decrypt_json(org_id, PURPOSE_EVIDENCE_RESULT, ev_id, bytes(res_ct))
    else:
        result = copy.deepcopy(row["result"]) if row["result"] is not None else {}

    red_ct = row.get("result_redacted_ciphertext")
    if red_ct is not None:
        if crypto is None:
            raise CryptoConfigError("encrypted evidence row requires an EnvelopeCrypto instance")
        result_redacted = crypto.decrypt_text(org_id, PURPOSE_EVIDENCE_RESULT_REDACTED, ev_id, bytes(red_ct))
    else:
        result_redacted = row.get("result_redacted") or ""

    refused = bool(row.get("refused"))
    result_sha256 = None if refused else (row.get("result_sha256") or row.get("result_hash") or "")
    return {
        "id": ev_id,
        "org_id": org_id,
        "investigation_id": str(row["investigation_id"]),
        "step_run_id": str_uuid(row.get("step_run_id")),
        "connection_id": str_uuid(row.get("connection_id")),
        "tool": row.get("tool") or "",
        "source": row["source"],
        "query_text": query_text,
        "range_start": row["range_start"],
        "range_end": row["range_end"],
        "result_hash": row.get("result_hash") or result_sha256 or "",
        "result_sha256": result_sha256,
        "refused": refused,
        "result_redacted": result_redacted,
        "row_count": int(row.get("row_count") or 0),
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
    crypto=None,
) -> dict:
    _validate_kind(kind)
    effective_step_run_id = step_run_id if step_run_id is not None else current_step_run_id()
    payload_val = copy.deepcopy(payload) if payload is not None else {}
    enc = _resolve_crypto(store, crypto)
    if enc is not None:
        aad_id = str(uuid.uuid4())
        payload_ct = enc.encrypt_json(org_id, PURPOSE_LEDGER_PAYLOAD, aad_id, payload_val)
        stored_payload: dict = {}
    else:
        aad_id = None
        payload_ct = None
        stored_payload = payload_val

    if store.is_memory:
        with store.db.lock:
            row = {
                "id": store.db.next_ledger_id(),
                "org_id": org_id,
                "investigation_id": investigation_id,
                "step_run_id": effective_step_run_id,
                "kind": kind,
                "payload": stored_payload,
                "payload_ciphertext": payload_ct,
                "payload_aad_id": aad_id,
                "created_at": now_utc(),
            }
            store.db.ledger_entries.append(row)
            return _norm_ledger(row, crypto=enc)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO ledger_entries (
                org_id, investigation_id, step_run_id, kind, payload, payload_ciphertext, payload_aad_id
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, org_id, investigation_id, step_run_id, kind, payload,
                      payload_ciphertext, payload_aad_id, created_at
            """,
            (org_id, investigation_id, effective_step_run_id, kind, Jsonb(stored_payload), payload_ct, aad_id),
        ).fetchone()
    return _norm_ledger(row, crypto=enc)


def list_ledger_entries(
    store,
    org_id: str,
    investigation_id: str,
    *,
    kind: str | None = None,
    step_run_id: str | None = None,
    crypto=None,
) -> list[dict]:
    if kind is not None:
        _validate_kind(kind)
    enc = _resolve_crypto(store, crypto)
    if store.is_memory:
        with store.db.lock:
            return [
                _norm_ledger(r, crypto=enc)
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
        "SELECT id, org_id, investigation_id, step_run_id, kind, payload, "
        "payload_ciphertext, payload_aad_id, created_at "
        f"FROM ledger_entries WHERE {' AND '.join(clauses)} ORDER BY id ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_ledger(r, crypto=enc) for r in rows]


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
    result_sha256: str | None = None,
    result: dict | None = None,
    result_redacted: str = "",
    refused: bool = False,
    row_count: int = 0,
    connection_id: str | None = None,
    tool: str = "",
    step_run_id: str | None = None,
    crypto=None,
) -> dict:
    """Record a shared evidence row and also append a matching 'evidence' ledger entry."""
    ev_id = str(uuid.uuid4())
    effective_step_run_id = step_run_id if step_run_id is not None else current_step_run_id()
    effective_sha256 = None if refused else (result_sha256 if result_sha256 is not None else result_hash)
    effective_hash = "" if refused else (result_hash or effective_sha256)
    result_val = copy.deepcopy(result) if result is not None else {}
    ledger_payload = {
        "evidence_id": ev_id,
        "source": source,
        "connection_id": connection_id,
        "tool": tool,
        "query_text": query_text,
        "result_hash": effective_hash,
        "result_sha256": effective_sha256,
        "refused": refused,
        "row_count": int(row_count),
    }
    enc = _resolve_crypto(store, crypto)
    if enc is not None:
        qt_ct = enc.encrypt_text(org_id, PURPOSE_EVIDENCE_QUERY_TEXT, ev_id, query_text)
        res_ct = enc.encrypt_json(org_id, PURPOSE_EVIDENCE_RESULT, ev_id, result_val)
        red_ct = enc.encrypt_text(org_id, PURPOSE_EVIDENCE_RESULT_REDACTED, ev_id, result_redacted)
        stored_query_text = ""
        stored_result: dict = {}
        stored_result_redacted = ""
        ledger_aad_id = str(uuid.uuid4())
        ledger_payload_ct = enc.encrypt_json(org_id, PURPOSE_LEDGER_PAYLOAD, ledger_aad_id, ledger_payload)
        stored_ledger_payload: dict = {}
    else:
        qt_ct = None
        res_ct = None
        red_ct = None
        stored_query_text = query_text
        stored_result = result_val
        stored_result_redacted = result_redacted
        ledger_aad_id = None
        ledger_payload_ct = None
        stored_ledger_payload = ledger_payload

    if store.is_memory:
        now = now_utc()
        with store.db.lock:
            row = {
                "id": ev_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "step_run_id": effective_step_run_id,
                "connection_id": connection_id,
                "tool": tool,
                "source": source,
                "query_text": stored_query_text,
                "query_text_ciphertext": qt_ct,
                "range_start": range_start,
                "range_end": range_end,
                "result_hash": effective_hash,
                "result_sha256": effective_sha256,
                "refused": refused,
                "result_redacted": stored_result_redacted,
                "result_redacted_ciphertext": red_ct,
                "row_count": int(row_count),
                "result": stored_result,
                "result_ciphertext": res_ct,
                "created_at": now,
            }
            store.db.evidence[ev_id] = row
            store.db.ledger_entries.append({
                "id": store.db.next_ledger_id(),
                "org_id": org_id,
                "investigation_id": investigation_id,
                "step_run_id": effective_step_run_id,
                "kind": "evidence",
                "payload": stored_ledger_payload,
                "payload_ciphertext": ledger_payload_ct,
                "payload_aad_id": ledger_aad_id,
                "created_at": now,
            })
            return _norm_evidence(row, crypto=enc)

    with store.connection() as conn:
        with conn.transaction():
            row = conn.execute(
                """
                INSERT INTO evidence (
                    id, org_id, investigation_id, step_run_id, connection_id, tool, source,
                    query_text, query_text_ciphertext, range_start, range_end,
                    result_hash, result_sha256, refused, result_redacted, result_redacted_ciphertext,
                    row_count, result, result_ciphertext
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, org_id, investigation_id, step_run_id, connection_id, tool, source,
                          query_text, query_text_ciphertext, range_start, range_end,
                          result_hash, result_sha256, refused, result_redacted, result_redacted_ciphertext,
                          row_count, result, result_ciphertext, created_at
                """,
                (
                    ev_id,
                    org_id,
                    investigation_id,
                    effective_step_run_id,
                    connection_id,
                    tool,
                    source,
                    stored_query_text,
                    qt_ct,
                    range_start,
                    range_end,
                    effective_hash,
                    effective_sha256,
                    refused,
                    stored_result_redacted,
                    red_ct,
                    int(row_count),
                    Jsonb(stored_result),
                    res_ct,
                ),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO ledger_entries (
                    org_id, investigation_id, step_run_id, kind,
                    payload, payload_ciphertext, payload_aad_id
                )
                VALUES (%s, %s, %s, 'evidence', %s, %s, %s)
                """,
                (
                    org_id,
                    investigation_id,
                    effective_step_run_id,
                    Jsonb(stored_ledger_payload),
                    ledger_payload_ct,
                    ledger_aad_id,
                ),
            )
    return _norm_evidence(row, crypto=enc)


def list_evidence_by_investigation(store, org_id: str, investigation_id: str, *, crypto=None) -> list[dict]:
    enc = _resolve_crypto(store, crypto)
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_evidence(r, crypto=enc)
                for r in store.db.evidence.values()
                if r["org_id"] == org_id and r["investigation_id"] == investigation_id
            ]
            rows.sort(key=lambda r: r["created_at"])
            return rows
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, investigation_id, step_run_id, connection_id, tool, source,
                   query_text, query_text_ciphertext, range_start, range_end,
                   result_hash, result_sha256, refused, result_redacted, result_redacted_ciphertext,
                   row_count, result, result_ciphertext, created_at
            FROM evidence
            WHERE org_id = %s AND investigation_id = %s
            ORDER BY created_at ASC
            """,
            (org_id, investigation_id),
        ).fetchall()
    return [_norm_evidence(r, crypto=enc) for r in rows]


def list_evidence_by_source(store, org_id: str, source: str, *, crypto=None) -> list[dict]:
    enc = _resolve_crypto(store, crypto)
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_evidence(r, crypto=enc)
                for r in store.db.evidence.values()
                if r["org_id"] == org_id and r["source"] == source
            ]
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            return rows
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, investigation_id, step_run_id, connection_id, tool, source,
                   query_text, query_text_ciphertext, range_start, range_end,
                   result_hash, result_sha256, refused, result_redacted, result_redacted_ciphertext,
                   row_count, result, result_ciphertext, created_at
            FROM evidence
            WHERE org_id = %s AND source = %s
            ORDER BY created_at DESC
            """,
            (org_id, source),
        ).fetchall()
    return [_norm_evidence(r, crypto=enc) for r in rows]
