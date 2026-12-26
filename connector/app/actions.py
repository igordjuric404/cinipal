"""Durable approval request lifecycle."""

import logging
from datetime import timedelta
from enum import StrEnum

APPROVAL_TTL = 3600
log = logging.getLogger(__name__)


class ActionState(StrEnum):
    NEEDS_APPROVAL = "needs_approval"
    RUNNING = "running"
    EXECUTED = "executed"
    FAILED = "failed"
    BLOCKED = "blocked"
    DISMISSED = "dismissed"
    EXPIRED = "expired"
    REJECTED = "rejected"

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").capitalize()


TRANSITIONS = {
    ActionState.NEEDS_APPROVAL: {
        ActionState.RUNNING, ActionState.REJECTED, ActionState.DISMISSED, ActionState.EXPIRED,
    },
    ActionState.RUNNING: {ActionState.EXECUTED, ActionState.FAILED, ActionState.BLOCKED},
}

EVENT_TYPES = {
    ActionState.RUNNING: "fix_approved",
    ActionState.EXECUTED: "fix_executed",
    ActionState.FAILED: "fix_failed",
    ActionState.BLOCKED: "action_blocked",
    ActionState.DISMISSED: "action_dismissed",
    ActionState.EXPIRED: "action_expired",
    ActionState.REJECTED: "approval_rejected",
}


def deadline(requested_at):
    return requested_at + timedelta(seconds=APPROVAL_TTL)


def transition(store, request: dict, to: ActionState, actor: str | None, reason: str, *,
               clock=None, data: dict | None = None, result: dict | None = None,
               execution_outcome: str | None = None, step_run_id: str | None = None,
               approved_by_user_id: str | None = None) -> dict | None:
    from . import audit
    from .store import action_history, events, investigations, proposals, retention, workflows
    from .store.db import now_utc

    org_id, channel, inv_id = request["org_id"], request["channel_id"], request["incident_id"]
    investigation = investigations.get_investigation(store, org_id, inv_id)

    with proposals.locked_request(store, org_id, request["id"]) as (row, conn):
        if not row:
            return None
        now = (clock or now_utc)()
        current = ActionState(row["state"])
        if to not in TRANSITIONS.get(current, ()):
            log.warning("Illegal action transition for %s: %s to %s", row["id"], current, to)
            return None
        if current == ActionState.NEEDS_APPROVAL and now >= row["expires_at"] and to != ActionState.EXPIRED:
            log.warning("Refused action transition for overdue request %s: %s to %s", row["id"], current, to)
            return None
        payload = {
            **(data or {}), "proposal_id": row["id"], "action_id": row["id"], "state": to, "reason": reason,
        }
        if actor:
            payload["user_id"] = actor
        type_ = EVENT_TYPES[to]
        if execution_outcome is not None:
            payload.setdefault("outcome", execution_outcome)
            type_ = "fix_executed"
        elif to == ActionState.FAILED and payload.get("outcome") == "unknown":
            type_ = "fix_unknown"
        elif to == ActionState.FAILED and reason == "http_response":
            type_ = "fix_executed"
        if type_ in ("fix_approved", "fix_executed"):
            payload.update(
                approver=payload.get("approver") or actor or row["decided_by"],
                proposing_agent=action_history.proposing_agent(row),
            )
        permission = payload.setdefault("permission", row["permission_at_request"] or "needs_approval")
        identity = payload.setdefault("identity", "shared" if permission == "always_allow" else "user")
        audit_event = audit.from_legacy(
            org_id, channel, type_, payload, time=now, proposal={**row, **row["args"]},
            investigation=investigation, investigation_id=inv_id,
        )
        decision, outcome = (
            ("approved", "pending") if to == ActionState.RUNNING else
            (to.value, "not_applied") if current == ActionState.NEEDS_APPROVAL else
            ("approved", "unknown" if type_ == "fix_unknown" or execution_outcome in ("unknown", "partially_applied")
             else to.value)
        )
        audit_row = audit_event.to_row()
        history_row = action_history.lifecycle_row(
            row, audit_row, identity=identity, approver=payload.get("approver"), decision=decision,
            outcome=outcome, result=result,
            executed=type_ == "fix_executed" and (execution_outcome is None or payload.get("http_status") is not None),
        )
        events.append_event(
            store, org_id, incident_id=channel, type_=type_, data=payload,
            investigation_id=inv_id, step_run_id=step_run_id or workflows.current_step_run_id(),
            ts=now, event_id=audit_event.event_id, audit_row=audit_row,
            history_row=history_row, conn=conn, memory_locked=store.is_memory,
            legacy_type=("fix_denied" if to == ActionState.REJECTED else
                         "action_failed" if type_ == "fix_executed" and audit.failed_action_call(payload.get("http_status"))
                         else None),
        )
        approver_user_id = approved_by_user_id
        if approver_user_id is None and to == ActionState.RUNNING:
            approver_user_id = (data or {}).get("approver") or actor
        updated = proposals.save_transition(
            row, conn, to, actor, now if current == ActionState.NEEDS_APPROVAL else None, outcome=execution_outcome,
            approved_by_user_id=approver_user_id,
        )
    retention.add_investigation_events(store, org_id, inv_id, type_, payload)
    return updated


def expire_pending(store, org_id: str, *, clock=None, channel: str | None = None) -> list[dict]:
    from .store import proposals
    from .store.db import now_utc

    clock = clock or now_utc
    pending = proposals.list_proposals(
        store, org_id, state=ActionState.NEEDS_APPROVAL, slack_channel_id=channel,
        expires_by=clock() if channel is None else None,
    )
    reason = "approval_timed_out" if channel is None else "judge_incident_ended"
    return [
        updated for row in pending
        if (updated := transition(store, row, ActionState.EXPIRED, None, reason, clock=clock))
    ]
