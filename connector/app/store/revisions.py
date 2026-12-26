"""Append-only report revisions and follow-up rows (M07-09; M07-07 reads the same table)."""

from __future__ import annotations

import copy
import uuid

from psycopg.types.json import Jsonb

from ..audit_redact import redact_text
from .db import now_utc, to_iso

REVISION_REASONS: tuple[str, ...] = (
    "initial",
    "hypothesis_update",
    "verified",
    "revised",
    "final_findings",
)


MILESTONE_KINDS: tuple[str, ...] = (
    "first_hypothesis",
    "converged_root_cause",
    "investigation_end",
)


class RevisionValidationError(ValueError):
    """Raised when a report revision cannot be stored."""


def _norm_revision(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "version": int(row["version"]),
        "created_at": row["created_at"],
        "section": row["section"],
        "content": copy.deepcopy(row["content"]) if row.get("content") is not None else {},
        "reason": row["reason"],
    }


def _followup_text(store, org_id: str, followup_id: str, field: str, value: str | None):
    clear = redact_text(value) if value is not None else None
    crypto = getattr(store, "crypto", None)
    if crypto is None or clear is None:
        return clear, None
    return "", crypto.encrypt_text(org_id, f"investigation_followups.{field}", followup_id, clear)


def _norm_followup(row: dict, *, crypto=None) -> dict:
    values = {}
    for field in ("question", "answer"):
        ciphertext = row.get(f"{field}_ciphertext")
        values[field] = (crypto.decrypt_text(str(row["org_id"]), f"investigation_followups.{field}", str(row["id"]),
                                             bytes(ciphertext)) if ciphertext is not None else row.get(field))
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "question": values["question"],
        "asked_by": row["asked_by"],
        "answer": values["answer"],
        "state": row.get("state") or ("answered" if values["answer"] else None),
        "transcript_expired_at": row.get("transcript_expired_at"),
        "session_id": str(row["session_id"]) if row.get("session_id") else None,
        "attempts": row.get("attempts", 0),
        "created_at": row["created_at"],
    }


def insert_revision(
    store,
    org_id: str,
    investigation_id: str,
    *,
    content: dict,
    reason: str,
    section: str = "report",
    created_at=None,
) -> dict:
    if reason not in REVISION_REASONS:
        raise RevisionValidationError(f"invalid revision reason: {reason!r}")
    if not isinstance(content, dict):
        raise RevisionValidationError("revision content must be an object")
    rev_id = str(uuid.uuid4())
    payload = copy.deepcopy(content) if content is not None else {}
    now = created_at or now_utc()
    if store.is_memory:
        with store.db.lock:
            existing = [
                r for r in store.db.report_revisions
                if r["org_id"] == org_id and r["investigation_id"] == investigation_id
            ]
            version = (max((r["version"] for r in existing), default=0) + 1)
            row = {
                "id": rev_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "version": version,
                "created_at": now,
                "section": section,
                "content": payload,
                "reason": reason,
            }
            store.db.report_revisions.append(row)
            return _norm_revision(row)

    with store.connection() as conn:
        conn.execute(
            "SELECT id FROM investigations WHERE id = %s AND org_id = %s FOR UPDATE",
            (investigation_id, org_id),
        )
        row = conn.execute(
            """
            INSERT INTO report_revisions
                (id, org_id, investigation_id, version, created_at, section, content, reason)
            VALUES (
                %s, %s, %s,
                COALESCE((
                    SELECT MAX(version) FROM report_revisions
                    WHERE org_id = %s AND investigation_id = %s
                ), 0) + 1,
                %s, %s, %s, %s
            )
            RETURNING id, org_id, investigation_id, version, created_at, section, content, reason
            """,
            (
                rev_id, org_id, investigation_id, org_id, investigation_id,
                now, section, Jsonb(payload), reason,
            ),
        ).fetchone()
    return _norm_revision(row)


def write_revision(store, org_id: str, investigation_id: str, *, section: str, content: dict, reason: str) -> dict:
    return insert_revision(
        store, org_id, investigation_id, section=section, content={} if content is None else content, reason=reason,
    )


def list_revisions(store, org_id: str, investigation_id: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_revision(r)
                for r in store.db.report_revisions
                if r["org_id"] == org_id and r["investigation_id"] == investigation_id
            ]
        rows.sort(key=lambda r: r["version"])
        return rows
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, investigation_id, version, created_at, section, content, reason
            FROM report_revisions
            WHERE org_id = %s AND investigation_id = %s
            ORDER BY version ASC
            """,
            (org_id, investigation_id),
        ).fetchall()
    return [_norm_revision(r) for r in rows]


def latest_revision(store, org_id: str, investigation_id: str, *, section: str | None = None) -> dict | None:
    if not store.is_memory:
        query = "SELECT * FROM report_revisions WHERE org_id = %s AND investigation_id = %s"
        args = [org_id, investigation_id]
        if section is not None:
            query += " AND section = %s"
            args.append(section)
        with store.connection() as conn:
            row = conn.execute(query + " ORDER BY version DESC LIMIT 1", args).fetchone()
        return _norm_revision(row) if row else None
    rows = list_revisions(store, org_id, investigation_id)
    if section is not None:
        rows = [r for r in rows if r["section"] == section]
    return rows[-1] if rows else None


def add_followup(
    store,
    org_id: str,
    investigation_id: str,
    *,
    question: str,
    asked_by: str,
    answer: str | None = None,
) -> dict:
    fu_id = str(uuid.uuid4())
    if store.is_memory:
        now = now_utc()
        row = {
            "id": fu_id,
            "org_id": org_id,
            "investigation_id": investigation_id,
            "question": question,
            "asked_by": asked_by,
            "answer": answer,
            "created_at": now,
        }
        with store.db.lock:
            store.db.investigation_followups.append(row)
        return _norm_followup(row)
    question, question_ct = _followup_text(store, org_id, fu_id, "question", question)
    answer, answer_ct = _followup_text(store, org_id, fu_id, "answer", answer)
    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO investigation_followups
                (id, org_id, investigation_id, question, asked_by, answer, question_ciphertext, answer_ciphertext)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (fu_id, org_id, investigation_id, question, asked_by, answer, question_ct, answer_ct),
        ).fetchone()
    return _norm_followup(row, crypto=store.crypto)


def list_followups(store, org_id: str, investigation_id: str, *, limit: int | None = None) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_followup(r)
                for r in store.db.investigation_followups
                if r["org_id"] == org_id and r["investigation_id"] == investigation_id
            ]
        rows.sort(key=lambda r: (r["created_at"], r["id"]))
        return rows[-limit:] if limit is not None else rows
    with store.connection() as conn:
        query = (
            """
            SELECT id, org_id, investigation_id, question, asked_by, answer, created_at, state,
                   question_ciphertext, answer_ciphertext, transcript_expired_at
            FROM investigation_followups
            WHERE org_id = %s AND investigation_id = %s
            """
        )
        if limit is not None:
            rows = conn.execute(query + " ORDER BY created_at DESC, id DESC LIMIT %s",
                                (org_id, investigation_id, limit)).fetchall()[::-1]
        else:
            rows = conn.execute(query + " ORDER BY created_at ASC, id ASC", (org_id, investigation_id)).fetchall()
    return [_norm_followup(r, crypto=store.crypto) for r in rows]


def enqueue_followup(store, org_id, investigation_id, *, question, asked_by, request_key):
    fu_id = str(uuid.uuid4())
    clear, ciphertext = _followup_text(store, org_id, fu_id, "question", question)
    with store.connection() as conn:
        row = conn.execute(
            """INSERT INTO investigation_followups
                   (id, org_id, investigation_id, question, asked_by, request_key, state, question_ciphertext)
               VALUES (%s, %s, %s, %s, %s, %s, 'queued', %s)
               ON CONFLICT (org_id, investigation_id, asked_by, request_key) DO NOTHING RETURNING *""",
            (fu_id, org_id, investigation_id, clear, asked_by, request_key, ciphertext),
        ).fetchone()
        if row is None:
            row = conn.execute(
                """SELECT * FROM investigation_followups
                   WHERE org_id = %s AND investigation_id = %s AND asked_by = %s AND request_key = %s""",
                (org_id, investigation_id, asked_by, request_key),
            ).fetchone()
        saved = _norm_followup(row, crypto=store.crypto)
        if not saved["transcript_expired_at"] and saved["question"] not in (question, redact_text(question)):
            raise ValueError("This request key already has a different follow-up question.")
        return saved


def get_followup(store, org_id, followup_id):
    with store.connection() as conn:
        row = conn.execute("SELECT * FROM investigation_followups WHERE org_id = %s AND id = %s",
                           (org_id, followup_id)).fetchone()
    return _norm_followup(row, crypto=store.crypto) if row else None


def pending_followups(store, org_id):
    with store.connection() as conn:
        rows = conn.execute(
            """SELECT f.* FROM investigation_followups f JOIN investigations i
                 ON i.org_id = f.org_id AND i.id = f.investigation_id
               WHERE f.org_id = %s AND f.state = 'queued' AND f.dispatched_at IS NULL AND f.retry_after <= now()
                 AND i.status NOT IN ('stopping', 'paused_spend')
                 AND (f.session_id IS NOT NULL OR NOT EXISTS (
                     SELECT 1 FROM sessions s WHERE s.org_id = f.org_id AND s.investigation_id = f.investigation_id
                       AND s.status IN ('running', 'follow_up_running')))
               ORDER BY f.created_at, f.id LIMIT 25""", (org_id,),
        ).fetchall()
    return [_norm_followup(row, crypto=store.crypto) for row in rows]


def reserve_followup_session(store, org_id: str, followup_id: str) -> dict | None:
    from . import sessions

    with store.transaction() as conn:
        row = conn.execute("""SELECT * FROM investigation_followups WHERE org_id = %s AND id = %s
                               AND state = 'queued' AND dispatched_at IS NULL FOR UPDATE""",
                           (org_id, followup_id)).fetchone()
        if row is None:
            return None
        inv_id = str(row["investigation_id"])
        inv = conn.execute("SELECT status FROM investigations WHERE org_id = %s AND id = %s FOR UPDATE",
                           (org_id, inv_id)).fetchone()
        if not inv or inv["status"] in ("stopping", "paused_spend"):
            return None
        if row["session_id"]:
            return sessions.get_session(store, org_id, str(row["session_id"]))
        session = sessions.get_latest_session(store, org_id, inv_id)
        if session and session["status"] in sessions.ACTIVE_STATUSES:
            return None
        if not session or not session["agent_session_id"]:
            finish_followup_dispatch(store, org_id, followup_id, failed=True)
            return None
        if session["status"] == "idle":
            reserved = sessions.transition_session(store, org_id, session["id"], "follow_up_running")
        else:
            reserved = sessions.create_session(store, org_id, inv_id, status="follow_up_running", started_by="api",
                                               agent_session_id=session["agent_session_id"], owner_user_id=session["owner_user_id"])
        conn.execute("UPDATE investigation_followups SET session_id = %s WHERE org_id = %s AND id = %s",
                     (reserved["id"], org_id, followup_id))
        return reserved


def retry_followup(store, org_id, followup_id, *, capacity=False):
    with store.connection() as conn:
        conn.execute("""UPDATE investigation_followups SET attempts = attempts + %s,
                           retry_after = now() + LEAST(60, power(2, least(attempts + 1, 6))) * interval '1 second'
                        WHERE org_id = %s AND id = %s AND dispatched_at IS NULL AND state = 'queued'""",
                     (int(not capacity), org_id, followup_id))


def has_queued_followups(store, org_id, investigation_id):
    if store.is_memory:
        return False
    with store.connection() as conn:
        return conn.execute(
            """SELECT 1 FROM investigation_followups
               WHERE org_id = %s AND investigation_id = %s AND state = 'queued' LIMIT 1""",
            (org_id, investigation_id),
        ).fetchone() is not None


def cancel_queued_followups(store, org_id, investigation_id):
    if store.is_memory:
        return 0
    with store.connection() as conn:
        return conn.execute(
            """UPDATE investigation_followups SET state = 'failed'
               WHERE org_id = %s AND investigation_id = %s AND state = 'queued'""",
            (org_id, investigation_id),
        ).rowcount


def followup_was_cancelled(store, org_id, followup_id):
    if store.is_memory:
        return False
    with store.connection() as conn:
        row = conn.execute(
            "SELECT state FROM investigation_followups WHERE org_id = %s AND id = %s", (org_id, followup_id),
        ).fetchone()
    return row is not None and row["state"] == "failed"


def finish_followup_dispatch(store, org_id, followup_id, *, failed=False):
    with store.connection() as conn:
        conn.execute(
            """UPDATE investigation_followups
               SET dispatched_at = now(), state = CASE WHEN %s THEN 'failed' ELSE state END
               WHERE org_id = %s AND id = %s AND state = 'queued'""", (failed, org_id, followup_id),
        )


def fail_followup(store, org_id, followup_id):
    if store.is_memory:
        return
    with store.connection() as conn:
        conn.execute(
            "UPDATE investigation_followups SET state = 'failed' WHERE org_id = %s AND id = %s AND state = 'queued'",
            (org_id, followup_id),
        )


def set_followup_answer(store, org_id: str, followup_id: str, answer: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            for row in store.db.investigation_followups:
                if row["id"] == followup_id and row["org_id"] == org_id:
                    row.update(answer=answer, state="answered")
                    return _norm_followup(row)
        return None
    clear, ciphertext = _followup_text(store, org_id, followup_id, "answer", answer)
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE investigation_followups
            SET answer = %s, answer_ciphertext = %s, state = 'answered'
            WHERE org_id = %s AND id = %s AND state IS DISTINCT FROM 'failed' AND transcript_expired_at IS NULL
            RETURNING *
            """,
            (clear, ciphertext, org_id, followup_id),
        ).fetchone()
    return _norm_followup(row, crypto=store.crypto) if row else None


def _norm_milestone(row: dict) -> dict:
    return {
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "kind": row["kind"],
        "at": row["at"],
        "elapsed_seconds": int(row["elapsed_seconds"]),
        "excluded_wait_seconds": int(row.get("excluded_wait_seconds") or 0),
        "measured": bool(row["measured"]),
    }


def replace_milestones(store, org_id: str, investigation_id: str, rows: list[dict]) -> list[dict]:
    """Replace derived milestone rows for one investigation. Revisions themselves stay append-only."""
    stored: list[dict] = []
    if store.is_memory:
        with store.db.lock:
            stale = [
                key for key in store.db.milestones
                if key[0] == org_id and key[1] == investigation_id
            ]
            for key in stale:
                del store.db.milestones[key]
            for item in rows:
                kind = item["kind"]
                if kind not in MILESTONE_KINDS:
                    raise RevisionValidationError(f"invalid milestone kind: {kind!r}")
                row = {
                    "org_id": org_id,
                    "investigation_id": investigation_id,
                    "kind": kind,
                    "at": item["at"],
                    "elapsed_seconds": int(item["elapsed_seconds"]),
                    "excluded_wait_seconds": int(item.get("excluded_wait_seconds") or 0),
                    "measured": bool(item["measured"]),
                }
                store.db.milestones[(org_id, investigation_id, kind)] = row
                stored.append(_norm_milestone(row))
            return stored

    with store.connection() as conn:
        conn.execute(
            "DELETE FROM milestones WHERE org_id = %s AND investigation_id = %s",
            (org_id, investigation_id),
        )
        for item in rows:
            kind = item["kind"]
            if kind not in MILESTONE_KINDS:
                raise RevisionValidationError(f"invalid milestone kind: {kind!r}")
            row = conn.execute(
                """
                INSERT INTO milestones
                    (org_id, investigation_id, kind, at, elapsed_seconds, excluded_wait_seconds, measured)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING org_id, investigation_id, kind, at, elapsed_seconds, excluded_wait_seconds, measured
                """,
                (
                    org_id, investigation_id, kind, item["at"], int(item["elapsed_seconds"]),
                    int(item.get("excluded_wait_seconds") or 0), bool(item["measured"]),
                ),
            ).fetchone()
            stored.append(_norm_milestone(row))
    return stored


def list_milestones(store, org_id: str, investigation_id: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_milestone(row)
                for key, row in store.db.milestones.items()
                if key[0] == org_id and key[1] == investigation_id
            ]
            rows.sort(key=lambda row: row["kind"])
            return rows
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT org_id, investigation_id, kind, at, elapsed_seconds, excluded_wait_seconds, measured
            FROM milestones
            WHERE org_id = %s AND investigation_id = %s
            ORDER BY kind ASC
            """,
            (org_id, investigation_id),
        ).fetchall()
    return [_norm_milestone(row) for row in rows]


def milestone_payload(row: dict) -> dict:
    at = row["at"]
    return {
        "kind": row["kind"],
        "at": to_iso(at) if not isinstance(at, str) else at,
        "elapsed_seconds": int(row["elapsed_seconds"]),
        "excluded_wait_seconds": int(row.get("excluded_wait_seconds") or 0),
        "measured": bool(row["measured"]),
    }
