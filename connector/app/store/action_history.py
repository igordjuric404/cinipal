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


_ACTIVITY_STATUS: dict[str, str] = {
    "action_proposed": "requested",
    "action_approved": "approved",
    "action_rejected": "rejected",
    "action_executed": "executed",
    "action_failed": "failed",
    "action_unknown": "unknown",
    "action_expired": "expired",
    "action_dismissed": "dismissed",
}

_PROPOSAL_STATE_STATUS: dict[str, str] = {
    "needs_approval": "requested",
    "running": "approved",
    "rejected": "rejected",
    "executed": "executed",
    "failed": "failed",
    "blocked": "blocked",
    "dismissed": "dismissed",
    "expired": "expired",
}


def _derive_status(audit_rows: list[dict], proposal: dict | None) -> str:
    status: str | None = None
    for ev in audit_rows:
        act = ev.get("activity_type")
        if act == "action_executed":
            out = ev.get("outcome")
            if out in ("unknown", "partially_applied"):
                status = "unknown"
            elif out in ("failed", "not_applied"):
                status = "failed"
            else:
                status = "executed"
        elif act in _ACTIVITY_STATUS:
            status = _ACTIVITY_STATUS[act]
    if status is not None:
        return status
    if proposal is not None:
        return _PROPOSAL_STATE_STATUS.get(proposal.get("state") or "", "requested")
    return "requested"


def list_action_history_grouped(
    store,
    org_id: str,
    *,
    proposal_id: str | None = None,
) -> list[dict]:
    """Action History read model: one row per proposal_id with its status and linked audit events.

    The caller must enforce admin-only access (REQ-WF-094, M12-02).
    """
    from . import audit as store_audit
    from . import proposals as store_proposals

    audit_rows = store_audit.list_audit_events(store, org_id, action_id=proposal_id)
    history_rows = list_action_history(store, org_id, proposal_id=proposal_id)
    if proposal_id is not None:
        prop = store_proposals.get_proposal(store, org_id, proposal_id)
        proposal_map = {prop["id"]: prop} if prop is not None else {}
    else:
        proposal_map = {p["id"]: p for p in store_proposals.list_proposals(store, org_id)}

    audit_by_pid: dict[str, list[dict]] = {}
    for ev in audit_rows:
        pid = ev.get("proposal_id") or ev.get("action_id")
        if not pid:
            continue
        audit_by_pid.setdefault(pid, []).append(ev)

    hist_by_pid: dict[str, list[dict]] = {}
    for h in history_rows:
        hist_by_pid.setdefault(h["proposal_id"], []).append(h)

    all_pids = set(audit_by_pid) | set(hist_by_pid) | set(proposal_map)
    if proposal_id is not None:
        all_pids = {pid for pid in all_pids if pid == proposal_id}

    entries: list[dict] = []
    for pid in all_pids:
        events = audit_by_pid.get(pid, [])
        histories = hist_by_pid.get(pid, [])
        prop = proposal_map.get(pid)

        requester_id = None
        approver_id = None
        policy_applied = None
        origin = None
        alert_id = None
        investigation_id = prop["investigation_id"] if prop else None
        tool = prop["action"] if prop else None
        integration_key = prop["target"] if prop else None
        permission = None
        credential_used = None
        outcome = None

        for ev in events:
            if ev.get("requester_id") and requester_id is None:
                requester_id = ev["requester_id"]
            if ev.get("approver_id"):
                approver_id = ev["approver_id"]
            if ev.get("policy_applied"):
                policy_applied = ev["policy_applied"]
            if ev.get("origin") and origin is None:
                origin = ev["origin"]
            if ev.get("alert_id") and alert_id is None:
                alert_id = ev["alert_id"]
            if ev.get("investigation_id") and investigation_id is None:
                investigation_id = ev["investigation_id"]
            if ev.get("tool") and tool is None:
                tool = ev["tool"]
            if ev.get("integration_key") and integration_key is None:
                integration_key = ev["integration_key"]
            if ev.get("permission") and permission is None:
                permission = ev["permission"]
            if ev.get("credential_used"):
                credential_used = ev["credential_used"]
            if ev.get("category") == "action" and ev.get("outcome") is not None:
                outcome = ev["outcome"]

        if approver_id is None and prop and prop.get("decided_by"):
            approver_id = prop["decided_by"]
        if investigation_id is None and histories:
            investigation_id = histories[0].get("investigation_id")

        timestamps = [ev["time"] for ev in events if ev.get("time")]
        timestamps.extend(h["created_at"] for h in histories if h.get("created_at"))
        if prop and prop.get("created_at"):
            timestamps.append(to_iso(prop["created_at"]))
        created_at = min(timestamps) if timestamps else None
        updated_at = max(timestamps) if timestamps else None

        entries.append({
            "proposal_id": pid,
            "status": _derive_status(events, prop),
            "requester_id": requester_id,
            "approver_id": approver_id,
            "policy_applied": policy_applied or "none",
            "origin": origin,
            "alert_id": alert_id,
            "investigation_id": investigation_id,
            "tool": tool,
            "integration_key": integration_key,
            "permission": permission,
            "credential_used": credential_used,
            "outcome": outcome,
            "created_at": created_at,
            "updated_at": updated_at,
            "audit_events": events,
            "history_entries": histories,
        })

    entries.sort(key=lambda item: (item["created_at"] or "", item["proposal_id"]))
    return entries


def get_action_history_entry(store, org_id: str, proposal_id: str) -> dict | None:
    """Return the grouped Action History record for a single proposal_id, or None if not found."""
    items = list_action_history_grouped(store, org_id, proposal_id=proposal_id)
    return items[0] if items else None
