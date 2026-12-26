"""Event log backed by the Postgres events table (or in-memory store in unit tests).

Each event also writes one append-only audit row (audit.py) with the same id."""

from . import audit
from .store import DEFAULT_ORG_ID, MemoryStore
from .store import action_history as store_action_history
from .store import events as store_events
from .store import retention as store_retention
from .store import workflows as store_workflows

_ACTION_DECISIONS = {
    "fix_approved": "approved",
    "approval_rejected": "rejected",
    "fix_expired": "expired",
    "fix_dismissed": "dismissed",
}


class EventLog:
    def __init__(self, path: str = "/data/events.jsonl", store=None, org_id: str = DEFAULT_ORG_ID):
        # Kept as an attribute for callers (e.g. runbook.py) that derive data paths from it.
        self.path = path
        self.store = store if store is not None else MemoryStore()
        self.org_id = org_id

    def add(
        self,
        incident_id: str,
        type_: str,
        data: dict | None = None,
        *,
        investigation_id: str | None = None,
        step_run_id: str | None = None,
        history_row: dict | None = None,
        action_request: dict | None = None,
        action_outcome: str | None = None,
        action_reasoning: str = "",
        action_result: dict | None = None,
    ) -> dict:
        """Record an event, its audit event and any action history update in one transaction."""
        if action_request is not None:
            if not action_outcome:
                raise ValueError("an action history update requires an outcome")
            data = {**(data or {}), "proposal_id": action_request["id"]}
            if type_ in ("fix_approved", "fix_executed"):
                data.update(
                    approver=data.get("approver") or action_request.get("decided_by"),
                    proposing_agent=store_action_history.proposing_agent(action_request),
                )
        audit_event = audit.build_event(
            self.store, self.org_id, incident_id, type_, data, investigation_id=investigation_id
        )
        audit_row = audit_event.to_row()
        if action_request is not None:
            decision = _ACTION_DECISIONS.get(type_)
            if decision is None and action_request.get("state") == "approved":
                decision = "approved"
            history_row = store_action_history.lifecycle_row(
                action_request, audit_row, identity=data.get("identity"), approver=data.get("approver"),
                decision=decision, outcome=action_outcome, reasoning=action_reasoning,
                result=action_result, executed=type_ == "fix_executed",
            )
        effective_step_run_id = (
            step_run_id if step_run_id is not None else store_workflows.current_step_run_id()
        )
        row = store_events.append_event(
            self.store,
            self.org_id,
            incident_id=incident_id,
            type_=type_,
            data=data,
            investigation_id=investigation_id,
            step_run_id=effective_step_run_id,
            ts=audit_event.time,
            event_id=audit_event.event_id,
            audit_row=audit_row,
            history_row=history_row,
            legacy_type="fix_denied" if type_ == "approval_rejected" and action_request is not None else None,
        )
        if investigation_id:
            store_retention.add_investigation_events(self.store, self.org_id, investigation_id, type_, data)
        ev = {
            "id": row["id"],
            "ts": row["ts"],
            "incident_id": row["incident_id"],
            "type": row["type"],
            "data": row["data"],
        }
        print(f"event {incident_id} {type_}", flush=True)
        return ev

    def get(self, incident_id: str | None = None) -> list[dict]:
        rows = store_events.list_events(
            self.store,
            self.org_id,
            incident_id=incident_id,
        )
        return [
            {
                "id": r["id"],
                "ts": r["ts"],
                "incident_id": r["incident_id"],
                "type": r["type"],
                "data": r["data"],
            }
            for r in rows
        ]
