"""Repository functions for fix proposals."""

import copy
import hashlib
import json

from psycopg.types.json import Jsonb

from .db import now_utc, str_uuid
from .workflows import current_step_run_id


def args_hash(action: str, target: str, params: dict | None) -> str:
    """SHA-256 of the exact action an approval covers (REQ-INT-048)."""
    canonical = json.dumps(
        {"action": action, "target": target, "params": params or {}}, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _norm_proposal(row: dict) -> dict:
    return {
        "id": row["id"],
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "step_run_id": str_uuid(row.get("step_run_id")),
        "slack_channel_id": row["slack_channel_id"],
        "slack_ts": row["slack_ts"],
        "action": row["action"],
        "target": row["target"],
        "params": copy.deepcopy(row["params"]) if row["params"] is not None else {},
        "reason": row["reason"],
        "state": row["state"],
        "created_at": row["created_at"],
        "decided_by": row["decided_by"],
        "decided_at": row["decided_at"],
        "frozen_permission": row.get("frozen_permission"),
        "args_hash": row.get("args_hash"),
    }


def create_proposal(
    store,
    org_id: str,
    *,
    proposal_id: str,
    investigation_id: str,
    slack_channel_id: str,
    slack_ts: str,
    action: str,
    target: str,
    params: dict | None = None,
    reason: str = "",
    state: str = "pending",
    step_run_id: str | None = None,
    frozen_permission: str | None = None,
) -> dict:
    params_val = copy.deepcopy(params) if params is not None else {}
    hashed = args_hash(action, target, params_val)
    effective_step_run_id = step_run_id if step_run_id is not None else current_step_run_id()
    if store.is_memory:
        with store.db.lock:
            row = {
                "id": proposal_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "step_run_id": effective_step_run_id,
                "slack_channel_id": slack_channel_id,
                "slack_ts": slack_ts,
                "action": action,
                "target": target,
                "params": params_val,
                "reason": reason,
                "state": state,
                "created_at": now_utc(),
                "decided_by": None,
                "decided_at": None,
                "frozen_permission": frozen_permission,
                "args_hash": hashed,
            }
            store.db.proposals[proposal_id] = row
            return _norm_proposal(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO proposals (
                id, org_id, investigation_id, step_run_id, slack_channel_id, slack_ts,
                action, target, params, reason, state, frozen_permission, args_hash
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id, org_id, investigation_id, step_run_id, slack_channel_id, slack_ts,
                      action, target, params, reason, state, created_at, decided_by, decided_at,
                      frozen_permission, args_hash
            """,
            (
                proposal_id,
                org_id,
                investigation_id,
                effective_step_run_id,
                slack_channel_id,
                slack_ts,
                action,
                target,
                Jsonb(params_val),
                reason,
                state,
                frozen_permission,
                hashed,
            ),
        ).fetchone()
    return _norm_proposal(row)


def get_proposal(store, org_id: str, proposal_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.proposals.get(proposal_id)
            if not row or row["org_id"] != org_id:
                return None
            return _norm_proposal(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, investigation_id, step_run_id, slack_channel_id, slack_ts,
                   action, target, params, reason, state, created_at, decided_by, decided_at,
                   frozen_permission, args_hash
            FROM proposals
            WHERE org_id = %s AND id = %s
            """,
            (org_id, proposal_id),
        ).fetchone()
    return _norm_proposal(row) if row else None


def list_proposals(
    store,
    org_id: str,
    *,
    state: str | None = None,
    slack_channel_id: str | None = None,
    investigation_id: str | None = None,
) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_proposal(r)
                for r in store.db.proposals.values()
                if r["org_id"] == org_id
                and (state is None or r["state"] == state)
                and (slack_channel_id is None or r["slack_channel_id"] == slack_channel_id)
                and (investigation_id is None or r["investigation_id"] == investigation_id)
            ]
            rows.sort(key=lambda r: r["created_at"])
            return rows

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if state is not None:
        clauses.append("state = %s")
        params.append(state)
    if slack_channel_id is not None:
        clauses.append("slack_channel_id = %s")
        params.append(slack_channel_id)
    if investigation_id is not None:
        clauses.append("investigation_id = %s")
        params.append(investigation_id)
    sql = (
        "SELECT id, org_id, investigation_id, step_run_id, slack_channel_id, slack_ts, "
        "action, target, params, reason, state, created_at, decided_by, decided_at, frozen_permission, args_hash "
        f"FROM proposals WHERE {' AND '.join(clauses)} ORDER BY created_at ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_proposal(r) for r in rows]


def update_proposal_state(
    store,
    org_id: str,
    proposal_id: str,
    state: str,
    *,
    decided_by: str | None = None,
    decided_at=None,
) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.proposals.get(proposal_id)
            if not row or row["org_id"] != org_id:
                return None
            row["state"] = state
            if decided_by is not None:
                row["decided_by"] = decided_by
                row["decided_at"] = decided_at or now_utc()
            elif decided_at is not None:
                row["decided_at"] = decided_at
            return _norm_proposal(row)

    effective_decided_at = decided_at if decided_at is not None else (now_utc() if decided_by is not None else None)
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE proposals
            SET state = %s,
                decided_by = COALESCE(%s::text, decided_by),
                decided_at = COALESCE(%s::timestamptz, decided_at)
            WHERE org_id = %s AND id = %s
            RETURNING id, org_id, investigation_id, step_run_id, slack_channel_id, slack_ts,
                      action, target, params, reason, state, created_at, decided_by, decided_at,
                      frozen_permission, args_hash
            """,
            (state, decided_by, effective_decided_at, org_id, proposal_id),
        ).fetchone()
    return _norm_proposal(row) if row else None


def claim_proposal(
    store,
    org_id: str,
    proposal_id: str,
    state: str,
    *,
    decided_by: str | None = None,
    decided_at=None,
) -> dict | None:
    """Atomically move a pending proposal to `state`; None when another decision won."""
    if store.is_memory:
        with store.db.lock:
            row = store.db.proposals.get(proposal_id)
            if not row or row["org_id"] != org_id or row["state"] != "pending":
                return None
            row["state"] = state
            if decided_by is not None:
                row["decided_by"] = decided_by
                row["decided_at"] = decided_at or now_utc()
            elif decided_at is not None:
                row["decided_at"] = decided_at
            return _norm_proposal(row)

    effective_decided_at = decided_at if decided_at is not None else (now_utc() if decided_by is not None else None)
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE proposals
            SET state = %s,
                decided_by = COALESCE(%s::text, decided_by),
                decided_at = COALESCE(%s::timestamptz, decided_at)
            WHERE org_id = %s AND id = %s AND state = 'pending'
            RETURNING id, org_id, investigation_id, step_run_id, slack_channel_id, slack_ts,
                      action, target, params, reason, state, created_at, decided_by, decided_at,
                      frozen_permission, args_hash
            """,
            (state, decided_by, effective_decided_at, org_id, proposal_id),
        ).fetchone()
    return _norm_proposal(row) if row else None


def end_pending_for_channel(store, org_id: str, slack_channel_id: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            ended: list[dict] = []
            for row in store.db.proposals.values():
                if (
                    row["org_id"] == org_id
                    and row["slack_channel_id"] == slack_channel_id
                    and row["state"] == "pending"
                ):
                    row["state"] = "ended"
                    ended.append(_norm_proposal(row))
            return ended

    with store.connection() as conn:
        rows = conn.execute(
            """
            UPDATE proposals
            SET state = 'ended'
            WHERE org_id = %s AND slack_channel_id = %s AND state = 'pending'
            RETURNING id, org_id, investigation_id, step_run_id, slack_channel_id, slack_ts,
                      action, target, params, reason, state, created_at, decided_by, decided_at,
                      frozen_permission, args_hash
            """,
            (org_id, slack_channel_id),
        ).fetchall()
    return [_norm_proposal(r) for r in rows]
