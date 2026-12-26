"""Repository functions for the durable step ledger and shared evidence table."""

import copy
import hashlib
import uuid

from psycopg.types.json import Jsonb

from common.crypto import CryptoConfigError

from ..audit_redact import AuditRedactionError, redact_secrets, redact_tool_args
from .db import now_utc, str_uuid
from .workflows import current_step_run_id

LEDGER_KINDS: tuple[str, ...] = ("message", "evidence", "analysis", "sandbox")
PURPOSE_LEDGER_PAYLOAD = "ledger_entries.payload"
PURPOSE_EVIDENCE_QUERY_TEXT = "evidence.query_text"
PURPOSE_EVIDENCE_RESULT = "evidence.result"
PURPOSE_EVIDENCE_RESULT_REDACTED = "evidence.result_redacted"
CITATION_KINDS = ("log", "metric", "deploy", "diff", "pull_request", "topology")
EMPTY_RESULT_HASH = hashlib.sha256(b"").hexdigest()


def record_tool_call(
    store, org_id: str, investigation_id: str, *, call_id: str, turn: str, tool: str,
    args: dict, started_at, ended_at, result_hash: str = EMPTY_RESULT_HASH,
    row_count: int = 0, fallback: bool = False,
) -> None:
    try:
        args = redact_tool_args(args) if args else {}
    except AuditRedactionError:
        args = {}
    tool = redact_secrets(tool)
    if store.is_memory:
        with store.db.lock:
            key = (org_id, investigation_id, call_id)
            prior = store.db.tool_calls.get(key)
            if prior:
                if fallback or prior["tool"] != tool or prior["turn"] != turn:
                    return
                prior["ended_at"] = max(prior["ended_at"], ended_at)
                if result_hash != EMPTY_RESULT_HASH or prior["result_hash"] == EMPTY_RESULT_HASH:
                    prior.update(result_hash=result_hash, row_count=row_count, args=args)
                return
            store.db.tool_calls[key] = {
                "id": len(store.db.tool_calls) + 1, "call_id": call_id, "org_id": org_id,
                "investigation_id": investigation_id, "turn": turn, "tool": tool, "args": args,
                "started_at": started_at, "ended_at": ended_at, "result_hash": result_hash,
                "row_count": row_count,
            }
        return
    conflict = "DO NOTHING" if fallback else """
        DO UPDATE SET ended_at = greatest(tool_calls.ended_at, EXCLUDED.ended_at),
            result_hash = CASE WHEN %s AND tool_calls.result_hash <> EXCLUDED.result_hash
                               THEN tool_calls.result_hash ELSE EXCLUDED.result_hash END,
            row_count = CASE WHEN %s AND tool_calls.result_hash <> EXCLUDED.result_hash
                             THEN tool_calls.row_count ELSE EXCLUDED.row_count END,
            args = CASE WHEN %s AND tool_calls.result_hash <> EXCLUDED.result_hash
                        THEN tool_calls.args ELSE EXCLUDED.args END
        WHERE tool_calls.tool = EXCLUDED.tool AND tool_calls.turn = EXCLUDED.turn
    """
    params = (call_id, investigation_id, turn, tool, Jsonb(args), started_at, ended_at, result_hash, row_count, org_id)
    if not fallback:
        params += (result_hash == EMPTY_RESULT_HASH,) * 3
    with store.connection() as conn:
        conn.execute(
            f"""
            INSERT INTO tool_calls (
                call_id, investigation_id, turn, tool, args, started_at, ended_at, result_hash, row_count, org_id
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (org_id, investigation_id, call_id) {conflict}
            """,
            params,
        )


def list_tool_calls(
    store, org_id: str, investigation_id: str, *, turn=None, tool=None, after=0, limit=50,
) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            return [
                copy.deepcopy(row) for row in store.db.tool_calls.values()
                if row["org_id"] == org_id and row["investigation_id"] == investigation_id
                and row["id"] > after and (turn is None or row["turn"] == turn)
                and (tool is None or row["tool"] == tool)
            ][:limit]
    clauses = ["org_id = %s", "investigation_id = %s", "id > %s"]
    params = [org_id, investigation_id, after]
    for name, value in (("turn", turn), ("tool", tool)):
        if value is not None:
            clauses.append(f"{name} = %s")
            params.append(value)
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT * FROM tool_calls WHERE {' AND '.join(clauses)} ORDER BY id LIMIT %s",
            [*params, limit],
        ).fetchall()
    return [
        {**row, **{key: str(row[key]) for key in ("call_id", "org_id", "investigation_id")}} for row in rows
    ]


def read_citation(store, org_id: str, investigation_id: str, citation_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.evidence.get(citation_id)
    else:
        with store.connection() as conn:
            row = conn.execute(
                "SELECT * FROM evidence WHERE org_id = %s AND investigation_id = %s AND id = %s",
                (org_id, investigation_id, citation_id),
            ).fetchone()
    if (not row or str(row["org_id"]) != org_id or str(row["investigation_id"]) != investigation_id
            or row.get("refused")):
        return None
    evidence = _norm_evidence(row, crypto=_resolve_crypto(store, None))
    result = evidence["result"]
    return {
        **copy.deepcopy(result), "citation_id": str(row["id"]), "source": row["source"],
        "id": str(row["id"]), "investigation_id": investigation_id,
        "summary": result.get("summary") or row["source"],
        "query": evidence["query_text"], "result_hash": row["result_hash"],
        "source_url": result.get("source_url"),
        "range_start": row["range_start"], "range_end": row["range_end"],
        "range": {"start": row["range_start"], "end": row["range_end"]},
    }


def list_evidence_summaries(store, org_id: str, investigation_id: str, *, limit: int = 100) -> list[dict]:
    """Read only the small display projection for an investigation detail refresh."""
    if store.is_memory:
        with store.db.lock:
            rows = sorted((r for r in store.db.evidence.values()
                           if r["org_id"] == org_id and r["investigation_id"] == investigation_id and not r["refused"]),
                          key=lambda r: (r["created_at"], r["id"]))[:limit]
            return [{"id": r["id"], "source": r["source"], "summary": r["result"].get("summary"),
                     "query": r["query_text"], "observed_at": r["range_end"] or r["created_at"]} for r in rows]
    with store.connection() as conn:
        return conn.execute("""SELECT id::text, source, result->>'summary' AS summary, query_text AS query,
                                      COALESCE(range_end, created_at) AS observed_at
                               FROM evidence WHERE org_id = %s AND investigation_id = %s AND NOT refused
                               ORDER BY created_at, id LIMIT %s""", (org_id, investigation_id, limit)).fetchall()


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


def _evidence_query(row: dict, crypto) -> str:
    ev_id = str(row["id"])
    org_id = str(row["org_id"])
    qt_ct = row.get("query_text_ciphertext")
    if qt_ct is not None:
        if crypto is None:
            raise CryptoConfigError("encrypted evidence row requires an EnvelopeCrypto instance")
        return crypto.decrypt_text(org_id, PURPOSE_EVIDENCE_QUERY_TEXT, ev_id, bytes(qt_ct))
    return row["query_text"]


def _norm_evidence(row: dict, *, crypto=None) -> dict:
    ev_id = str(row["id"])
    org_id = str(row["org_id"])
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
        "query_text": _evidence_query(row, crypto),
        "turn_id": row.get("turn_id"),
        "action_id": row.get("action_id"),
        "result_bytes": row.get("result_bytes") or 0,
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
    limit: int | None = None,
    crypto=None,
) -> list[dict]:
    if kind is not None:
        _validate_kind(kind)
    enc = _resolve_crypto(store, crypto)
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_ledger(r, crypto=enc)
                for r in store.db.ledger_entries
                if r["org_id"] == org_id
                and r["investigation_id"] == investigation_id
                and (kind is None or r["kind"] == kind)
                and (step_run_id is None or r["step_run_id"] == step_run_id)
            ]
        return rows if limit is None else rows[:limit]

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
    if limit is not None:
        sql += " LIMIT %s"
        params.append(limit)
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
    result_bytes: int = 0,
    result: dict | None = None,
    result_redacted: str = "",
    refused: bool = False,
    row_count: int = 0,
    connection_id: str | None = None,
    tool: str = "",
    turn_id: str | None = None,
    action_id: str | None = None,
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
        "turn_id": turn_id,
        "action_id": action_id,
        "query_text": query_text,
        "result_hash": effective_hash,
        "result_sha256": effective_sha256,
        "result_bytes": result_bytes,
        "refused": refused,
        "row_count": int(row_count),
    }
    enc = _resolve_crypto(store, crypto)
    if enc is not None:
        qt_ct = enc.encrypt_text(org_id, PURPOSE_EVIDENCE_QUERY_TEXT, ev_id, query_text)
        res_ct = enc.encrypt_json(org_id, PURPOSE_EVIDENCE_RESULT, ev_id, result_val)
        red_ct = (enc.encrypt_text(org_id, PURPOSE_EVIDENCE_RESULT_REDACTED, ev_id, result_redacted)
                  if result_redacted else None)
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
                "turn_id": turn_id,
                "action_id": action_id,
                "result_bytes": result_bytes,
                "source": source,
                "query_text": stored_query_text,
                "query_text_ciphertext": qt_ct,
                "range_start": range_start,
                "range_end": range_end,
                "result_hash": effective_hash,
                "result_sha256": effective_sha256,
                "refused": refused,
                "row_count": int(row_count),
                "result": stored_result,
                "result_ciphertext": res_ct,
                "created_at": now,
            }
            store.db.evidence[ev_id] = row
            if result_redacted:
                store.db.evidence_replay_payloads[ev_id] = {
                    "result_redacted": stored_result_redacted, "result_redacted_ciphertext": red_ct,
                }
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
            return _norm_evidence({**row, **store.db.evidence_replay_payloads.get(ev_id, {})}, crypto=enc)

    with store.connection() as conn:
        with conn.transaction():
            row = conn.execute(
                """
                INSERT INTO evidence (
                    id, org_id, investigation_id, step_run_id, connection_id, tool, source,
                    query_text, query_text_ciphertext, range_start, range_end,
                    result_hash, result_sha256, refused, turn_id, action_id, result_bytes,
                    row_count, result, result_ciphertext
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id, org_id, investigation_id, step_run_id, connection_id, tool, source,
                          query_text, query_text_ciphertext, range_start, range_end,
                          result_hash, result_sha256, refused, turn_id, action_id, result_bytes,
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
                    turn_id,
                    action_id,
                    result_bytes,
                    int(row_count),
                    Jsonb(stored_result),
                    res_ct,
                ),
            ).fetchone()
            if result_redacted:
                conn.execute(
                    "INSERT INTO evidence_replay_payloads (evidence_id, org_id, body, body_ciphertext) "
                    "VALUES (%s, %s, %s, %s)",
                    (ev_id, org_id, stored_result_redacted, red_ct),
                )
                row.update(result_redacted=stored_result_redacted, result_redacted_ciphertext=red_ct)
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
                _norm_evidence({**r, **store.db.evidence_replay_payloads.get(r["id"], {})}, crypto=enc)
                for r in store.db.evidence.values()
                if r["org_id"] == org_id and r["investigation_id"] == investigation_id
            ]
            rows.sort(key=lambda r: r["created_at"])
            return rows
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, evidence.org_id, investigation_id, step_run_id, connection_id, tool, source,
                   query_text, query_text_ciphertext, range_start, range_end,
                   result_hash, result_sha256, refused, turn_id, action_id, result_bytes,
                   p.body AS result_redacted, p.body_ciphertext AS result_redacted_ciphertext,
                   row_count, result, result_ciphertext, created_at
            FROM evidence LEFT JOIN evidence_replay_payloads p
                 ON evidence.org_id = p.org_id AND evidence.id = p.evidence_id
            WHERE evidence.org_id = %s AND investigation_id = %s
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
                _norm_evidence({**r, **store.db.evidence_replay_payloads.get(r["id"], {})}, crypto=enc)
                for r in store.db.evidence.values()
                if r["org_id"] == org_id and r["source"] == source
            ]
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            return rows
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, evidence.org_id, investigation_id, step_run_id, connection_id, tool, source,
                   query_text, query_text_ciphertext, range_start, range_end,
                   result_hash, result_sha256, refused, turn_id, action_id, result_bytes,
                   p.body AS result_redacted, p.body_ciphertext AS result_redacted_ciphertext,
                   row_count, result, result_ciphertext, created_at
            FROM evidence LEFT JOIN evidence_replay_payloads p
                 ON evidence.org_id = p.org_id AND evidence.id = p.evidence_id
            WHERE evidence.org_id = %s AND source = %s
            ORDER BY created_at DESC
            """,
            (org_id, source),
        ).fetchall()
    return [_norm_evidence(r, crypto=enc) for r in rows]


def list_turn_evidence_metadata(store, org_id: str, turns: set[tuple[str, str]]) -> list[dict]:
    if not turns:
        return []
    if store.is_memory:
        with store.db.lock:
            rows = [
                row for row in store.db.evidence.values()
                if row["org_id"] == org_id and (row["investigation_id"], row.get("turn_id")) in turns
            ]
    else:
        with store.connection() as conn:
            rows = conn.execute(
                """
                SELECT id, org_id, investigation_id, turn_id, action_id, tool, query_text, query_text_ciphertext,
                       range_start, range_end, result_sha256, result_bytes, created_at
                FROM evidence WHERE org_id = %s AND turn_id = ANY(%s)
                """,
                (org_id, list({turn_id for _, turn_id in turns})),
            ).fetchall()
        rows = [row for row in rows if (str(row["investigation_id"]), row["turn_id"]) in turns]
    enc = _resolve_crypto(store, None)
    return [
        {
            "evidence_id": str(row["id"]),
            "turn_id": row["turn_id"],
            "action_id": row["action_id"],
            "tool": row["tool"],
            "query": _evidence_query(row, enc),
            "range_start": row["range_start"],
            "range_end": row["range_end"],
            "result_sha256": row["result_sha256"],
            "result_bytes": row["result_bytes"],
            "time": row["created_at"],
        }
        for row in sorted(rows, key=lambda row: (row["created_at"], str(row["id"])))
    ]
