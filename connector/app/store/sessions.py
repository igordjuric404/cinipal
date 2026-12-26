"""Repository functions and status transition rules for investigation sessions."""

import os
import uuid

from .db import now_utc

SESSION_STATUSES: tuple[str, ...] = (
    "running",
    "idle",
    "follow_up_running",
    "failed",
    "cancelled",
)

ACTIVE_STATUSES = frozenset({"running", "follow_up_running"})
MAX_ACTIVE_SESSIONS = 15

STARTED_BY_VALUES: tuple[str, ...] = ("alert", "human", "api")

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "running": frozenset({"idle", "failed", "cancelled"}),
    "idle": frozenset({"follow_up_running", "running", "cancelled"}),
    "follow_up_running": frozenset({"idle", "failed", "cancelled"}),
    "failed": frozenset(),
    "cancelled": frozenset(),
}


class InvalidSessionTransitionError(ValueError):
    """Raised when a session status transition is not allowed."""


class SessionCapacityError(RuntimeError):
    retry_after = 30


def _check_capacity(count):
    cap = int(os.getenv("API_SESSION_CONCURRENCY_CAP", str(MAX_ACTIVE_SESSIONS)))
    if count >= max(1, cap):
        retry_after = max(1, int(os.getenv("API_RETRY_AFTER_DEFAULT_S", "30")))
        error = SessionCapacityError(f"Cinipal is busy. Try again in {retry_after} seconds.")
        error.retry_after = retry_after
        raise error


def _check_database_capacity(conn, org_id):
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s), hashtext('active sessions'))", (org_id,))
    row = conn.execute(
        "SELECT count(*) AS count FROM sessions WHERE org_id = %s AND status IN ('running', 'follow_up_running')",
        (org_id,),
    ).fetchone()
    _check_capacity(row["count"])


def validate_status(status: str) -> None:
    if status not in ALLOWED_TRANSITIONS:
        raise InvalidSessionTransitionError(f"unknown session status: {status!r}")


def validate_transition(current_status: str, next_status: str) -> None:
    validate_status(current_status)
    validate_status(next_status)
    if next_status not in ALLOWED_TRANSITIONS[current_status]:
        raise InvalidSessionTransitionError(
            f"invalid session transition: {current_status!r} -> {next_status!r}"
        )


def validate_started_by(started_by: str) -> str:
    if started_by not in STARTED_BY_VALUES:
        raise ValueError(f"unknown started_by: {started_by!r}")
    return started_by


def _norm_session(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "agent_session_id": row["agent_session_id"],
        "status": row["status"],
        "owner_user_id": row.get("owner_user_id"),
        "started_by": row.get("started_by") or "alert",
        "updated_at": row["updated_at"],
    }


def create_session(
    store,
    org_id: str,
    investigation_id: str,
    *,
    agent_session_id: str = "",
    status: str = "running",
    owner_user_id: str | None = None,
    started_by: str = "alert",
) -> dict:
    validate_status(status)
    validate_started_by(started_by)
    sid = str(uuid.uuid4())
    if store.is_memory:
        with store.db.lock:
            if status in ACTIVE_STATUSES:
                _check_capacity(sum(row["org_id"] == org_id and row["status"] in ACTIVE_STATUSES
                                    for row in store.db.sessions.values()))
            row = {
                "id": sid,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "agent_session_id": agent_session_id,
                "status": status,
                "owner_user_id": owner_user_id,
                "started_by": started_by,
                "updated_at": now_utc(),
            }
            store.db.sessions[sid] = row
            return dict(row)
    with store.connection() as conn:
        if status in ACTIVE_STATUSES:
            _check_database_capacity(conn, org_id)
        row = conn.execute(
            """
            INSERT INTO sessions (id, org_id, investigation_id, agent_session_id, status, owner_user_id, started_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, org_id, investigation_id, agent_session_id, status, owner_user_id, started_by, updated_at
            """,
            (sid, org_id, investigation_id, agent_session_id, status, owner_user_id, started_by),
        ).fetchone()
    return _norm_session(row)


def get_session(store, org_id: str, session_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.sessions.get(session_id)
            if not row or row["org_id"] != org_id:
                return None
            return dict(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, investigation_id, agent_session_id, status, owner_user_id, started_by, updated_at
            FROM sessions
            WHERE org_id = %s AND id = %s
            """,
            (org_id, session_id),
        ).fetchone()
    return _norm_session(row) if row else None


def get_latest_session(store, org_id: str, investigation_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            matches = [
                dict(r)
                for r in store.db.sessions.values()
                if r["org_id"] == org_id and r["investigation_id"] == investigation_id
            ]
            if not matches:
                return None
            matches.sort(key=lambda r: r["updated_at"], reverse=True)
            return matches[0]
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, investigation_id, agent_session_id, status, owner_user_id, started_by, updated_at
            FROM sessions
            WHERE org_id = %s AND investigation_id = %s
            ORDER BY updated_at DESC
            LIMIT 1
            """,
            (org_id, investigation_id),
        ).fetchone()
    return _norm_session(row) if row else None


def list_sessions(store, org_id: str, *, investigation_id: str | None = None) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                dict(r)
                for r in store.db.sessions.values()
                if r["org_id"] == org_id
                and (investigation_id is None or r["investigation_id"] == investigation_id)
            ]
            rows.sort(key=lambda r: r["updated_at"], reverse=True)
            return rows
    clauses = ["org_id = %s"]
    params: list = [org_id]
    if investigation_id is not None:
        clauses.append("investigation_id = %s")
        params.append(investigation_id)
    sql = (
        "SELECT id, org_id, investigation_id, agent_session_id, status, owner_user_id, started_by, updated_at "
        f"FROM sessions WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_session(r) for r in rows]


def set_agent_session_id(store, org_id: str, session_id: str, agent_session_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.sessions.get(session_id)
            if not row or row["org_id"] != org_id:
                return None
            row["agent_session_id"] = agent_session_id
            row["updated_at"] = now_utc()
            return dict(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE sessions
            SET agent_session_id = %s, updated_at = now()
            WHERE org_id = %s AND id = %s
            RETURNING id, org_id, investigation_id, agent_session_id, status, owner_user_id, started_by, updated_at
            """,
            (agent_session_id, org_id, session_id),
        ).fetchone()
    return _norm_session(row) if row else None


def set_owner_user_id(store, org_id: str, session_id: str, owner_user_id: str) -> dict | None:
    """Set owner_user_id on a session if not already set (first-claim wins)."""
    if store.is_memory:
        with store.db.lock:
            row = store.db.sessions.get(session_id)
            if not row or row["org_id"] != org_id:
                return None
            if row.get("owner_user_id") is None:
                row["owner_user_id"] = owner_user_id
                row["updated_at"] = now_utc()
            return dict(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE sessions
            SET owner_user_id = COALESCE(owner_user_id, %s), updated_at = now()
            WHERE org_id = %s AND id = %s
            RETURNING id, org_id, investigation_id, agent_session_id, status, owner_user_id, started_by, updated_at
            """,
            (owner_user_id, org_id, session_id),
        ).fetchone()
    return _norm_session(row) if row else None


def transition_session(store, org_id: str, session_id: str, next_status: str) -> dict:
    validate_status(next_status)
    if store.is_memory:
        with store.db.lock:
            row = store.db.sessions.get(session_id)
            if not row or row["org_id"] != org_id:
                raise KeyError(f"session not found: {session_id}")
            validate_transition(row["status"], next_status)
            if next_status in ACTIVE_STATUSES and row["status"] not in ACTIVE_STATUSES:
                _check_capacity(sum(item["org_id"] == org_id and item["status"] in ACTIVE_STATUSES
                                    for item in store.db.sessions.values()))
            row["status"] = next_status
            row["updated_at"] = now_utc()
            return dict(row)
    with store.connection() as conn:
        with conn.transaction():
            current = conn.execute(
                """
                SELECT status FROM sessions
                WHERE org_id = %s AND id = %s
                FOR UPDATE
                """,
                (org_id, session_id),
            ).fetchone()
            if not current:
                raise KeyError(f"session not found: {session_id}")
            validate_transition(current["status"], next_status)
            if next_status in ACTIVE_STATUSES and current["status"] not in ACTIVE_STATUSES:
                _check_database_capacity(conn, org_id)
            row = conn.execute(
                """
                UPDATE sessions
                SET status = %s, updated_at = now()
                WHERE org_id = %s AND id = %s
                RETURNING id, org_id, investigation_id, agent_session_id, status, owner_user_id, started_by, updated_at
                """,
                (next_status, org_id, session_id),
            ).fetchone()
    return _norm_session(row)
