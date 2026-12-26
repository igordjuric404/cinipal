"""Append-only report revisions and stored milestone rows (M07-07)."""

from __future__ import annotations

import copy
import uuid

from psycopg.types.json import Jsonb

from .db import now_utc, to_iso

REVISION_REASONS: tuple[str, ...] = (
    "initial",
    "hypothesis_update",
    "verified",
    "revised",
)

MILESTONE_KINDS: tuple[str, ...] = (
    "first_hypothesis",
    "converged_root_cause",
    "investigation_end",
)


class RevisionValidationError(ValueError):
    """Raised when a report revision cannot be stored."""


def _norm_revision(row: dict) -> dict:
    content = row.get("content")
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "version": int(row["version"]),
        "created_at": row["created_at"],
        "section": row.get("section") or "report",
        "content": copy.deepcopy(content) if isinstance(content, dict) else {},
        "reason": row["reason"],
    }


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
    """Insert one revision. Existing rows are never updated."""
    if reason not in REVISION_REASONS:
        raise RevisionValidationError(f"invalid revision reason: {reason!r}")
    if not isinstance(content, dict):
        raise RevisionValidationError("revision content must be an object")
    rev_id = str(uuid.uuid4())
    created = created_at or now_utc()
    payload = copy.deepcopy(content)

    if store.is_memory:
        with store.db.lock:
            existing = [
                row for row in store.db.report_revisions.values()
                if row["org_id"] == org_id and row["investigation_id"] == investigation_id
            ]
            version = (max((row["version"] for row in existing), default=0) + 1)
            row = {
                "id": rev_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "version": version,
                "created_at": created,
                "section": section or "report",
                "content": payload,
                "reason": reason,
            }
            store.db.report_revisions[rev_id] = row
            return _norm_revision(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO report_revisions
                (id, org_id, investigation_id, version, created_at, section, content, reason)
            SELECT %s, %s, %s, COALESCE(MAX(version), 0) + 1, %s, %s, %s, %s
            FROM report_revisions
            WHERE investigation_id = %s
            RETURNING id, org_id, investigation_id, version, created_at, section, content, reason
            """,
            (rev_id, org_id, investigation_id, created, section or "report", Jsonb(payload), reason,
             investigation_id),
        ).fetchone()
    return _norm_revision(row)


def list_revisions(store, org_id: str, investigation_id: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_revision(row)
                for row in store.db.report_revisions.values()
                if row["org_id"] == org_id and row["investigation_id"] == investigation_id
            ]
            rows.sort(key=lambda row: row["version"])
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
    return [_norm_revision(row) for row in rows]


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


__all__ = [
    "MILESTONE_KINDS",
    "REVISION_REASONS",
    "RevisionValidationError",
    "insert_revision",
    "list_milestones",
    "list_revisions",
    "milestone_payload",
    "replace_milestones",
]
