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
    args = copy.deepcopy(row["args"])
    return {
        **row,
        "org_id": str(row["org_id"]),
        "incident_id": str(row["incident_id"]),
        "investigation_id": str(row["incident_id"]),
        "step_run_id": str_uuid(row.get("step_run_id")),
        "connection_id": str_uuid(row.get("connection_id")),
        "slack_channel_id": row["channel_id"],
        "slack_ts": row["card_ts"],
        "args": args,
        "action": args["action"],
        "target": args["target"],
        "params": args["params"],
        "evidence": copy.deepcopy(row["evidence"]),
        "requested_by": copy.deepcopy(row["requested_by"]),
        "frozen_permission": row["permission_at_request"],
        "outcome": row.get("outcome"),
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
    tool_id: str | None = None,
    connection_id: str | None = None,
    evidence: list[dict] | None = None,
    source: str | None = None,
    expected_outcome: str | None = None,
    risk_level: str | None = None,
    duration_estimate: str | None = None,
    revertible: bool | None = None,
    revert_plan: str | None = None,
    requested_by: dict | None = None,
    expires_at=None,
) -> dict:
    args = {"action": action, "target": target, "params": copy.deepcopy(params or {})}
    row = {
        "id": proposal_id,
        "org_id": org_id,
        "incident_id": investigation_id,
        "step_run_id": step_run_id if step_run_id is not None else current_step_run_id(),
        "channel_id": slack_channel_id,
        "card_ts": slack_ts,
        "tool_id": tool_id or action,
        "connection_id": connection_id,
        "args": args,
        "args_hash": args_hash(**args),
        "reason": reason,
        "evidence": copy.deepcopy(evidence or []),
        "source": source or slack_channel_id,
        "expected_outcome": expected_outcome,
        "risk_level": risk_level,
        "duration_estimate": duration_estimate,
        "revertible": revertible,
        "revert_plan": revert_plan,
        "requested_by": copy.deepcopy(requested_by or {}),
        "permission_at_request": frozen_permission,
        "state": state,
        "expires_at": expires_at,
    }
    if store.is_memory:
        with store.db.lock:
            if proposal_id in store.db.proposals:
                raise ValueError("duplicate approval request id")
            row.update(created_at=now_utc(), decided_by=None, decided_at=None)
            store.db.proposals[proposal_id] = row
            return _norm_proposal(row)

    values = tuple(Jsonb(v) if isinstance(v, (dict, list)) else v for v in row.values())
    placeholders = ", ".join(["%s"] * len(values))
    with store.connection() as conn:
        row = conn.execute(
            f"INSERT INTO approval_requests ({', '.join(row)}) VALUES ({placeholders}) RETURNING *",
            values,
        ).fetchone()
    return _norm_proposal(row)


def set_card_ts(store, org_id: str, proposal_id: str, card_ts: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.proposals.get(proposal_id)
            if not row or row["org_id"] != org_id:
                return None
            row["card_ts"] = card_ts
            return _norm_proposal(row)
    with store.connection() as conn:
        row = conn.execute(
            "UPDATE approval_requests SET card_ts = %s WHERE org_id = %s AND id = %s RETURNING *",
            (card_ts, org_id, proposal_id),
        ).fetchone()
    return _norm_proposal(row) if row else None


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
            SELECT * FROM approval_requests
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
                and (slack_channel_id is None or r["channel_id"] == slack_channel_id)
                and (investigation_id is None or r["incident_id"] == investigation_id)
            ]
            rows.sort(key=lambda r: r["created_at"])
            return rows

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if state is not None:
        clauses.append("state = %s")
        params.append(state)
    if slack_channel_id is not None:
        clauses.append("channel_id = %s")
        params.append(slack_channel_id)
    if investigation_id is not None:
        clauses.append("incident_id = %s")
        params.append(investigation_id)
    sql = f"SELECT * FROM approval_requests WHERE {' AND '.join(clauses)} ORDER BY created_at ASC"
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_proposal(r) for r in rows]


def previous_execution(store, org_id: str, investigation_id: str | None, action_args: dict) -> dict | None:
    """Find an unresolved identical write, or the last identical write in this incident."""
    arg_key = args_hash(**action_args)
    if store.is_memory:
        with store.db.lock:
            candidates = [
                (r, store.db.action_dispatches.get(r["id"]))
                for r in store.db.proposals.values()
                if r["org_id"] == org_id and r["args_hash"] == arg_key
            ]
            rows = [
                r for r, dispatch in candidates
                if (r.get("outcome") in ("unknown", "partially_applied")
                    or (dispatch is not None and r.get("outcome") is None
                        and (r["state"] == "approved" or dispatch["status"] in ("dispatched", "unknown")))
                    or (r["incident_id"] == investigation_id and (r.get("outcome") is not None or dispatch is not None)))
            ]
            prior = max(rows, key=lambda r: (
                r.get("outcome") in (None, "unknown", "partially_applied"), r["created_at"],
            ), default=None)
            return _norm_proposal(prior) if prior else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT r.* FROM approval_requests r
            LEFT JOIN action_dispatches d ON d.org_id = r.org_id AND d.action_id = r.id
            WHERE r.org_id = %s AND r.args_hash = %s
              AND (r.outcome IN ('unknown', 'partially_applied')
                   OR (r.outcome IS NULL AND (d.status IN ('dispatched', 'unknown')
                       OR (d.action_id IS NOT NULL AND r.state = 'approved')))
                   OR (r.incident_id = %s AND (r.outcome IS NOT NULL OR d.action_id IS NOT NULL)))
            ORDER BY (r.outcome IS NULL OR r.outcome IN ('unknown', 'partially_applied')) DESC, r.created_at DESC LIMIT 1
            """,
            (org_id, arg_key, investigation_id),
        ).fetchone()
    return _norm_proposal(row) if row else None


def finish_execution(store, org_id: str, proposal_id: str, outcome: str) -> str:
    """Set the outcome once without changing an already durable result."""
    state = "executed" if outcome in ("applied", "no_op") else "failed" if outcome == "not_applied" else "unknown"
    if store.is_memory:
        with store.db.lock:
            row = store.db.proposals[proposal_id]
            if row["org_id"] != org_id:
                raise KeyError(proposal_id)
            if row.get("outcome") is None:
                row.update(outcome=outcome, state=state)
            return row["outcome"]
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE approval_requests
            SET outcome = COALESCE(outcome, %s), state = CASE WHEN outcome IS NULL THEN %s ELSE state END
            WHERE org_id = %s AND id = %s RETURNING outcome
            """,
            (outcome, state, org_id, proposal_id),
        ).fetchone()
    if row is None:
        raise KeyError(proposal_id)
    return row["outcome"]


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
            UPDATE approval_requests
            SET state = %s,
                decided_by = COALESCE(%s::text, decided_by),
                decided_at = COALESCE(%s::timestamptz, decided_at)
            WHERE org_id = %s AND id = %s
            RETURNING *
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
            UPDATE approval_requests
            SET state = %s,
                decided_by = COALESCE(%s::text, decided_by),
                decided_at = COALESCE(%s::timestamptz, decided_at)
            WHERE org_id = %s AND id = %s AND state = 'pending'
            RETURNING *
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
                    and row["channel_id"] == slack_channel_id
                    and row["state"] == "pending"
                ):
                    row["state"] = "ended"
                    ended.append(_norm_proposal(row))
            return ended

    with store.connection() as conn:
        rows = conn.execute(
            """
            UPDATE approval_requests
            SET state = 'ended'
            WHERE org_id = %s AND channel_id = %s AND state = 'pending'
            RETURNING *
            """,
            (org_id, slack_channel_id),
        ).fetchall()
    return [_norm_proposal(r) for r in rows]
