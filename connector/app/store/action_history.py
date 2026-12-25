"""Repository functions for action_history: the parameters, result and reason of each run action.

Audit rows never hold this content (REQ-VIS-051). It is stored as is, so only admins may read it
(REQ-VIS-042) and nothing here may be posted to Slack."""

import copy
import uuid

from psycopg.types.json import Jsonb

from .db import now_utc, str_uuid, to_iso

_COLS = "id, org_id, proposal_id, investigation_id, content, reason, result, created_at"


def _without_nul(value):
    """Postgres text and jsonb cannot hold NUL."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {_without_nul(k): _without_nul(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_without_nul(v) for v in value]
    return value


def _norm(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "proposal_id": row["proposal_id"],
        "investigation_id": str_uuid(row["investigation_id"]),
        "content": copy.deepcopy(row["content"]),
        "reason": row["reason"],
        "result": copy.deepcopy(row["result"]),
        "created_at": to_iso(row["created_at"]),
    }


def new_row(
    org_id: str,
    *,
    proposal_id: str,
    investigation_id: str | None = None,
    content: dict | None = None,
    reason: str = "",
    result: dict | None = None,
) -> dict:
    if not proposal_id:
        raise ValueError("proposal_id is required")
    return {
        "id": str(uuid.uuid4()),
        "org_id": org_id,
        "proposal_id": proposal_id,
        "investigation_id": investigation_id,
        "content": _without_nul(content or {}),
        "reason": _without_nul(reason or ""),
        "result": _without_nul(result or {}),
        "created_at": now_utc(),
    }


def insert_in_transaction(conn, row: dict) -> None:
    conn.execute(
        f"INSERT INTO action_history ({_COLS}) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (
            row["id"], row["org_id"], row["proposal_id"], row["investigation_id"],
            Jsonb(row["content"]), row["reason"], Jsonb(row["result"]), row["created_at"],
        ),
    )


def insert_in_memory(db, row: dict) -> None:
    """Call with db.lock held."""
    db.action_history.append(copy.deepcopy(row))


def insert(store, row: dict) -> None:
    if store.is_memory:
        with store.db.lock:
            insert_in_memory(store.db, row)
        return
    with store.connection() as conn:
        insert_in_transaction(conn, row)


def list_action_history(store, org_id: str, *, proposal_id: str | None = None) -> list[dict]:
    """Rows of one org, oldest first. The caller must check that the reader is an admin."""
    if store.is_memory:
        with store.db.lock:
            return [
                _norm(r) for r in store.db.action_history
                if r["org_id"] == org_id and (proposal_id is None or r["proposal_id"] == proposal_id)
            ]
    where, params = "org_id = %s", [org_id]
    if proposal_id is not None:
        where += " AND proposal_id = %s"
        params.append(proposal_id)
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT {_COLS} FROM action_history WHERE {where} ORDER BY created_at, id", params
        ).fetchall()
    return [_norm(r) for r in rows]
