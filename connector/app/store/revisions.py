"""Append-only report revisions and follow-up rows (M07-09; M07-07 reads the same table)."""

from __future__ import annotations

import copy
import uuid

from psycopg.types.json import Jsonb

from .db import now_utc

REVISION_REASONS: tuple[str, ...] = (
    "initial",
    "hypothesis_update",
    "verified",
    "revised",
    "final_findings",
)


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


def _norm_followup(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "question": row["question"],
        "asked_by": row["asked_by"],
        "answer": row.get("answer"),
        "created_at": row["created_at"],
    }


def write_revision(
    store,
    org_id: str,
    investigation_id: str,
    *,
    section: str,
    content: dict,
    reason: str,
) -> dict:
    if reason not in REVISION_REASONS:
        raise ValueError(f"invalid revision reason: {reason!r}")
    rev_id = str(uuid.uuid4())
    payload = copy.deepcopy(content) if content is not None else {}
    if store.is_memory:
        now = now_utc()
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
        row = conn.execute(
            """
            INSERT INTO report_revisions
                (id, org_id, investigation_id, version, section, content, reason)
            VALUES (
                %s, %s, %s,
                COALESCE((
                    SELECT MAX(version) FROM report_revisions
                    WHERE org_id = %s AND investigation_id = %s
                ), 0) + 1,
                %s, %s, %s
            )
            RETURNING id, org_id, investigation_id, version, created_at, section, content, reason
            """,
            (
                rev_id, org_id, investigation_id, org_id, investigation_id,
                section, Jsonb(payload), reason,
            ),
        ).fetchone()
    return _norm_revision(row)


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
    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO investigation_followups
                (id, org_id, investigation_id, question, asked_by, answer)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, org_id, investigation_id, question, asked_by, answer, created_at
            """,
            (fu_id, org_id, investigation_id, question, asked_by, answer),
        ).fetchone()
    return _norm_followup(row)


def list_followups(store, org_id: str, investigation_id: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_followup(r)
                for r in store.db.investigation_followups
                if r["org_id"] == org_id and r["investigation_id"] == investigation_id
            ]
        rows.sort(key=lambda r: (r["created_at"], r["id"]))
        return rows
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, investigation_id, question, asked_by, answer, created_at
            FROM investigation_followups
            WHERE org_id = %s AND investigation_id = %s
            ORDER BY created_at ASC, id ASC
            """,
            (org_id, investigation_id),
        ).fetchall()
    return [_norm_followup(r) for r in rows]


def set_followup_answer(store, org_id: str, followup_id: str, answer: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            for row in store.db.investigation_followups:
                if row["id"] == followup_id and row["org_id"] == org_id:
                    row["answer"] = answer
                    return _norm_followup(row)
        return None
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE investigation_followups
            SET answer = %s
            WHERE org_id = %s AND id = %s
            RETURNING id, org_id, investigation_id, question, asked_by, answer, created_at
            """,
            (answer, org_id, followup_id),
        ).fetchone()
    return _norm_followup(row) if row else None
