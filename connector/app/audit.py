"""Audit event model: one schema for every recorded action, built from the connector's event types."""

import json
import uuid
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from common.requester import requester_for_investigation, requester_id as identity_from_requester

from . import audit_redact
from .store import audit as store_audit
from .store import investigations as store_investigations
from .store import proposals as store_proposals
from .store.db import now_utc

ACTOR_TYPES = ("user", "agent", "system")
ACTOR_SURFACES = ("slack", "web", "api")
ORIGINS = ("slack", "web", "api", "mcp")
SOURCE_KINDS = ("chat", "issue", "alert")
OUTCOMES = ("applied", "no_op", "not_applied", "partially_applied", "unknown", "failed")

LEGACY_IMPORT_SOURCE = "events.jsonl"

# Old event type -> (category, activity_type, actor_type). A type that is not listed is still
# recorded, as ("system", <type>, "system").
EVENT_MAP: dict[str, tuple[str, str, str]] = {
    "paging_mode_changed": ("system", "paging_mode_changed", "user"),
    "fix_proposed": ("action", "action_requested", "agent"),
    "fix_blocked": ("action", "action_blocked", "system"),
    "write_refused": ("policy", "write_refused", "system"),
    "fix_approved": ("action", "action_approved", "user"),
    "fix_denied": ("action", "action_rejected", "user"),
    "action_dismissed": ("action", "action_dismissed", "user"),
    "action_expired": ("action", "action_expired", "system"),
    "approval_rejected": ("action", "action_rejected", "user"),
    "action_started": ("action", "action_started", "system"),
    "fix_executed": ("action", "action_result", "system"),
    "action_failed": ("action", "action_failed", "system"),
    "fix_failed": ("action", "action_failed", "system"),
    "fix_unknown": ("action", "action_unknown", "system"),
    "fix_click_after_end": ("action", "action_click_after_end", "user"),
    "fix_click_rejected": ("action", "action_click_refused", "system"),
    "proposal_after_end": ("action", "action_proposed_after_end", "agent"),
    "proposals_ended": ("action", "actions_ended", "system"),
    "agent_started": ("investigation", "agent_started", "agent"),
    "investigate_input": ("investigation", "investigate_input", "system"),
    "rca_received": ("investigation", "investigation_started", "user"),
    "rca_rejected": ("investigation", "investigation_refused", "system"),
    "rca_failed": ("investigation", "investigation_failed", "system"),
    "rca_finished": ("investigation", "investigation_finished", "agent"),
    "agent_resumed": ("investigation", "agent_resumed", "agent"),
    "agent_retry": ("investigation", "agent_retried", "system"),
    "call_attempt": ("investigation", "call_attempted", "system"),
    "agent_finished": ("investigation", "agent_finished", "agent"),
    "hypothesis_test_started": ("investigation", "hypothesis_test_started", "agent"),
    "hypothesis_test_finished": ("investigation", "hypothesis_test_finished", "agent"),
    "hypothesis_test_failed": ("investigation", "hypothesis_test_failed", "system"),
    "hypothesis_test_round_done": ("investigation", "hypothesis_test_round_done", "system"),
    "findings_verified": ("investigation", "findings_verified", "system"),
    "root_cause_posted": ("investigation", "root_cause_posted", "agent"),
    "root_cause_confirmed": ("investigation", "root_cause_confirmed", "user"),
    "alert_correction": ("investigation", "alert_correction", "user"),
    "alert_verdict": ("investigation", "alert_verdict", "agent"),
    "spend_review_requested": ("investigation", "spend_review_requested", "system"),
    "reinvestigate_started": ("investigation", "reinvestigation_started", "user"),
    "reinvestigate_refused": ("investigation", "investigation_refused", "system"),
    "issue_linked": ("investigation", "issue_linked", "agent"),
    "issue_proposed": ("investigation", "issue_proposed", "agent"),
    "issue_created": ("investigation", "issue_created", "user"),
    "issue_proposal_linked": ("investigation", "issue_proposal_linked", "user"),
    "issue_rejected": ("investigation", "issue_rejected", "user"),
    "issue_unlinked": ("investigation", "issue_unlinked", "user"),
    "issue_click_rejected": ("investigation", "issue_click_refused", "system"),
    "issue_failed": ("investigation", "issue_failed", "system"),
    "recovery_posted": ("investigation", "recovery_posted", "agent"),
    "scratchpad_updated": ("investigation", "scratchpad_updated", "system"),
    "scratchpad_invalid": ("investigation", "scratchpad_invalid", "system"),
    "schedule_created": ("system", "schedule_created", "user"),
    "schedule_updated": ("system", "schedule_updated", "user"),
    "schedule_deleted": ("system", "schedule_deleted", "user"),
    "schedule_fired": ("system", "schedule_fired", "system"),
    "investigation_refused": ("investigation", "investigation_refused", "system"),
    "escalation_triggered": ("investigation", "escalation_triggered", "system"),
    "limit_check_unavailable": ("investigation", "limit_check_unavailable", "system"),
    "stop_requested": ("investigation", "stop_requested", "user"),
    "ended": ("investigation", "ended", "user"),
    "investigation_stopped": ("investigation", "investigation_stopped", "user"),
    "investigation_session_timed_out": ("investigation", "investigation_session_timed_out", "system"),
    "ask_received": ("chat", "question_received", "user"),
    "ask_answered": ("chat", "question_answered", "agent"),
    "ask_failed": ("chat", "question_failed", "system"),
    "ask_outside": ("chat", "question_outside_incident", "user"),
    "ask_rejected": ("chat", "question_refused", "system"),
    "ask_retention_deleted": ("chat", "question_retention_deleted", "system"),
    "raw_telemetry_swept": ("investigation", "raw_telemetry_swept", "system"),
    "skill_invoked": ("knowledge", "skill_invoked", "agent"),
    "runbook_turn_queued": ("knowledge", "runbook_turn_queued", "system"),
    "runbook_drafted": ("knowledge", "runbook_drafted", "agent"),
    "runbook_edit_opened": ("knowledge", "runbook_edit_opened", "user"),
    "runbook_saved": ("knowledge", "runbook_saved", "user"),
    "runbook_discarded": ("knowledge", "runbook_discarded", "user"),
    "runbook_click_ignored": ("knowledge", "runbook_click_ignored", "user"),
    "runbook_stale": ("knowledge", "runbook_stale", "system"),
    "runbook_failed": ("knowledge", "runbook_failed", "system"),
    "runbook_save_failed": ("knowledge", "runbook_save_failed", "system"),
    "knowledge_proposal_created": ("knowledge", "proposal_created", "agent"),
    "knowledge_proposal_published": ("knowledge", "proposal_published", "user"),
    "knowledge_proposal_rejected": ("knowledge", "proposal_rejected", "user"),
    "knowledge_proposal_stale": ("knowledge", "proposal_stale", "system"),
    "knowledge_proposal_click_ignored": ("knowledge", "proposal_click_ignored", "user"),
    "knowledge_proposal_full_text_opened": ("knowledge", "proposal_full_text_opened", "user"),
    "postmortem_requested": ("knowledge", "postmortem_requested", "user"),
    "postmortem_refused": ("knowledge", "postmortem_refused", "system"),
    "postmortem_draft_posted": ("knowledge", "postmortem_draft_posted", "agent"),
    "resolve_clicked": ("investigation", "resolve_clicked", "user"),
    "incident_resolved": ("investigation", "incident_resolved", "system"),
    "channel_archived": ("investigation", "channel_archived", "system"),
    "judge_press": ("judge", "judge_pressed", "user"),
    "judge_started": ("judge", "judge_started", "user"),
    "judge_start_failed": ("judge", "judge_start_failed", "system"),
    "judge_start_posted": ("judge", "judge_start_posted", "system"),
    "judge_start_retired": ("judge", "judge_start_retired", "system"),
    "judge_pin_failed": ("judge", "judge_pin_failed", "system"),
    "judge_linked": ("judge", "judge_linked", "system"),
    "judge_ended": ("judge", "judge_ended", "system"),
    "judge_reset_failed": ("judge", "judge_reset_failed", "system"),
    "judge_abort": ("judge", "judge_aborted", "system"),
    "judge_state_corrupt": ("judge", "judge_state_corrupt", "system"),
    "preflight_posted": ("system", "preflight_posted", "system"),
    "preflight_clicked": ("system", "preflight_clicked", "user"),
    "channel_seen": ("system", "channel_seen", "system"),
    "channel_setting": ("system", "channel_setting", "user"),
    "post_skipped": ("system", "post_skipped", "system"),
    "summary_posted": ("investigation", "summary_posted", "agent"),
    "bot_joined": ("system", "bot_joined", "system"),
    "retention_run": ("system", "retention_run", "system"),
    "error": ("system", "error", "system"),
    # Identity, role, and API events (M06-06)
    "auth.login": ("auth", "auth.login", "user"),
    "auth.logout": ("auth", "auth.logout", "user"),
    "auth.failed": ("auth", "auth.failed", "user"),
    "role.changed": ("auth", "role.changed", "user"),
    "api.request": ("api", "api.request", "user"),
    # Tool permission policy changes and enforcement checks (M12-01, M03-03)
    "tool_permissions_updated": ("policy", "tool_permissions_updated", "user"),
    "policy_check": ("policy", "policy_check", "system"),
    "permission_checked": ("policy", "permission_checked", "system"),
    "policy_blocked": ("policy", "policy_blocked", "system"),
    "approval_refused": ("policy", "approval_refused", "system"),
    "action_blocked": ("action", "action_blocked", "system"),
    # Access control denials (M15-02)
    "follow_up_denied": ("auth", "follow_up_denied", "user"),
    "access_denied": ("auth", "access_denied", "user"),
    # Post-incident self-assessment and repeat-work detection (M13-05)
    "self_assessment": ("investigation", "self_assessment", "agent"),
    "repeat_detected": ("investigation", "repeat_detected", "system"),
    # Investigation thumbs feedback capture (M10-13)
    "feedback_recorded": ("feedback", "feedback_recorded", "user"),
    "feedback_modal_opened": ("feedback", "feedback_modal_opened", "user"),
    "feedback_click_ignored": ("feedback", "feedback_click_ignored", "user"),
    # Triage-first alert intake (M05-04)
    "triage_input": ("investigation", "triage_input", "system"),
    "triage_posted": ("investigation", "triage_posted", "agent"),
    "triage_failed": ("investigation", "triage_failed", "system"),
    "triage_refused": ("investigation", "triage_refused", "system"),
    "triage_escalation_started": ("investigation", "triage_escalation_started", "user"),
    "triage_escalation_refused": ("investigation", "triage_escalation_refused", "system"),
    # Audit retention summary and integration lifecycle (M03-13)
    "audit_purged": ("system", "audit_purged", "system"),
    "integration.created": ("system", "integration.created", "user"),
    "integration.updated": ("system", "integration.updated", "user"),
    "integration.deleted": ("system", "integration.deleted", "user"),
}

# Audit rows cannot be scrubbed later, so the payload takes only references and codes. Results,
# parameters, questions and error text stay out (REQ-GOV-097). M06-02 owns the full allow-list.
PAYLOAD_KEYS = frozenset({
    "message_ts", "reply_ts", "ts", "thread_ts", "session_id", "container", "http_status",
    "allowed", "approve", "click_source", "ok", "turn", "retry", "runbook_id", "draft_id",
    "trigger_class", "trigger_source", "origin", "reset", "pending_proposals",
    "proactive_posting", "pin_summary", "setting", "proactive", "feedback_id", "direction",
    "stage", "decision", "permission", "tool", "approval_denied_reason", "required_permissions",
    "approved_by_user_id",
})

_NO_CHANGE_TYPES = frozenset({
    "fix_blocked", "fix_denied", "approval_rejected", "action_dismissed", "action_expired",
    "fix_click_after_end", "fix_click_rejected", "proposal_after_end",
    "follow_up_denied", "access_denied", "approval_refused", "action_blocked", "policy_blocked", "write_refused",
})
_SOURCE_BY_TRIGGER = {
    "alert": "alert", "judge": "alert",
    "slack_mention": "chat", "slack_dm": "chat", "web": "chat", "api_user": "chat",
}


@dataclass(frozen=True, kw_only=True)
class AuditEvent:
    org_id: str
    category: str
    activity_type: str
    actor_type: str
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    time: datetime = field(default_factory=now_utc)
    actor_id: str | None = None
    actor_surface: str | None = None
    action_id: str | None = None
    tool: str | None = None
    integration_key: str | None = None
    permission: str | None = None
    source_kind: str | None = None
    source_id: str | None = None
    team_id: str | None = None
    task_id: str | None = None
    credential_used: str | None = None
    outcome: str | None = None
    incident_id: str = ""
    investigation_id: str | None = None
    requester_id: str | None = None
    approver_id: str | None = None
    policy_applied: str | None = None
    origin: str | None = None
    alert_id: str | None = None
    payload: dict = field(default_factory=dict)

    @property
    def actor(self) -> str:
        return self.actor_id or self.actor_type

    def __post_init__(self) -> None:
        uuid.UUID(self.event_id)
        uuid.UUID(self.org_id)
        if not self.category or not self.activity_type:
            raise ValueError("category and activity_type are required")
        if self.time.tzinfo is None:
            raise ValueError("time must have a time zone")
        object.__setattr__(self, "time", self.time.astimezone(timezone.utc))
        for name, allowed in (
            ("actor_type", ACTOR_TYPES), ("actor_surface", ACTOR_SURFACES),
            ("source_kind", SOURCE_KINDS), ("outcome", OUTCOMES),
            ("origin", ORIGINS),
        ):
            value = getattr(self, name)
            if value not in allowed and (value is not None or name == "actor_type"):
                raise ValueError(f"invalid {name}: {value!r}")
        for col in (
            "actor_id", "tool", "integration_key", "permission", "source_id", "task_id",
            "credential_used", "requester_id", "approver_id", "policy_applied", "alert_id",
        ):
            val = getattr(self, col)
            if isinstance(val, str):
                object.__setattr__(self, col, audit_redact.redact_secrets(val.replace("\x00", "")))
        object.__setattr__(
            self,
            "payload",
            audit_redact.redact_payload(self.category, self.activity_type, self.payload),
        )

    def to_row(self) -> dict:
        return asdict(self)


def _text(value) -> str | None:
    """Postgres text cannot hold NUL, and an empty id means no id."""
    return (str(value).replace("\x00", "") or None) if value is not None else None


def _payload(category: str, activity_type: str, type_: str, data: dict) -> dict:
    raw = {"type": _text(type_), **data}
    if type_ == "fix_executed" and "param_names" not in raw and isinstance(data.get("params"), dict):
        raw["param_names"] = sorted(str(k) for k in data["params"].keys())
    return audit_redact.redact_payload(category, activity_type, raw)


def _outcome(type_: str, data: dict) -> str | None:
    if type_ == "fix_failed":
        return "failed"
    if type_ == "fix_unknown":
        return "unknown"
    explicit = _text(data.get("outcome"))
    if explicit in OUTCOMES:
        return explicit
    if type_ in _NO_CHANGE_TYPES:
        return "not_applied"
    if type_ != "fix_executed":
        return None
    status = data.get("http_status")
    if not isinstance(status, int):
        return "unknown"
    if 200 <= status < 300:
        return "applied"
    # A 5xx answer does not say whether the write happened.
    return "not_applied" if 400 <= status < 500 else "unknown"


def failed_action_call(status) -> bool:
    return not isinstance(status, int) or not 200 <= status < 300


def from_legacy(
    org_id: str,
    incident_id: str,
    type_: str,
    data: dict | None = None,
    *,
    time: datetime | None = None,
    event_id: str | None = None,
    proposal: dict | None = None,
    investigation: dict | None = None,
    trigger_source: str | None = None,
    investigation_id: str | None = None,
) -> AuditEvent:
    """Turn an old-style event into an audit event. `proposal`, `investigation` and `trigger_source`
    fill what the event itself does not carry."""
    data = data or {}
    proposal = proposal or {}
    investigation = investigation or {}
    category, activity_type, actor_type = EVENT_MAP.get(type_, ("system", _text(type_) or "unknown", "system"))
    if type_ == "fix_executed" and failed_action_call(data.get("http_status")):
        activity_type = "action_failed"
    user_id = _text(data.get("actor_id") or data.get("user_id") or data.get("user"))
    actor_surface = _text(data.get("actor_surface"))
    if actor_surface not in ACTOR_SURFACES:
        actor_surface = "slack" if actor_type == "user" else None
    action_id = _text(data.get("proposal_id") or data.get("action_id"))
    effective_trigger = trigger_source or investigation.get("trigger_source") or data.get("trigger_source")
    source_kind = _SOURCE_BY_TRIGGER.get(effective_trigger)
    source_id = _text(incident_id) if source_kind else None
    if category == "chat":
        source_kind, source_id = "chat", _text(data.get("thread_ts") or data.get("ts"))

    origin = _text(data.get("origin"))
    if origin not in ORIGINS:
        inv_origin = _text(investigation.get("origin"))
        if inv_origin in ORIGINS:
            origin = inv_origin
        elif actor_surface in ORIGINS:
            origin = actor_surface
        elif action_id is not None:
            origin = "slack"
        else:
            origin = None

    requester_id = _text(data.get("requester_id"))
    if requester_id is None and action_id is not None:
        requester_id = identity_from_requester(requester_for_investigation(investigation)) or "agent"

    approver_id = _text(data.get("approver_id") or data.get("approved_by_user_id"))
    if approver_id is None and action_id is not None:
        stored_approver = _text(proposal.get("approved_by_user_id"))
        if type_ in ("fix_approved", "fix_denied", "approval_rejected"):
            approver_id = stored_approver or user_id or _text(proposal.get("decided_by"))
        elif type_ in ("action_started", "action_failed", "fix_executed", "fix_failed", "fix_unknown"):
            approver_id = stored_approver or user_id or _text(proposal.get("decided_by"))

    policy_applied = _text(data.get("policy_applied"))
    if policy_applied is None and action_id is not None:
        policy_applied = "none"

    alert_id = _text(data.get("alert_id") or investigation.get("alert_record_id"))
    if alert_id is None and action_id is not None and source_kind == "alert":
        alert_id = _text(incident_id)

    permission = _text(data.get("permission"))
    if permission is None and action_id is not None:
        permission = "needs_approval"

    return AuditEvent(
        event_id=event_id or str(uuid.uuid4()),
        org_id=org_id,
        time=time or now_utc(),
        category=category,
        activity_type=activity_type,
        actor_type=actor_type,
        actor_id=user_id if actor_type == "user" else None,
        actor_surface=actor_surface,
        action_id=action_id,
        tool=_text(data.get("tool") or data.get("action") or proposal.get("action")) if action_id else None,
        integration_key=_text(data.get("target") or proposal.get("target")) if action_id else None,
        permission=permission,
        source_kind=source_kind,
        source_id=source_id,
        team_id=_text(data.get("team_id")),
        task_id=_text(data.get("task_id")),
        credential_used=_text(data.get("credential_used")),
        outcome=_outcome(type_, data),
        incident_id=_text(incident_id) or "",
        investigation_id=investigation_id,
        requester_id=requester_id,
        approver_id=approver_id,
        policy_applied=policy_applied,
        origin=origin,
        alert_id=alert_id,
        payload=_payload(category, activity_type, type_, data),
    )


def build_event(
    store,
    org_id: str,
    incident_id: str,
    type_: str,
    data: dict | None = None,
    *,
    investigation_id: str | None = None,
    time: datetime | None = None,
) -> AuditEvent:
    """The audit event for a live `EventLog.add` call. Action events get their tool, integration,
    origin, requester and source from the stored proposal and investigation."""
    proposal = investigation = trigger_source = None
    proposal_id = (data or {}).get("proposal_id")
    if proposal_id:
        proposal = store_proposals.get_proposal(store, org_id, proposal_id)
        investigation_id = investigation_id or (proposal or {}).get("investigation_id")
    if investigation_id:
        investigation = store_investigations.get_investigation(store, org_id, investigation_id)
        trigger_source = (investigation or {}).get("trigger_source")
    return from_legacy(
        org_id, incident_id, type_, data, time=time,
        proposal=proposal, investigation=investigation,
        trigger_source=trigger_source, investigation_id=investigation_id,
    )


def diff_tool_permissions(before: dict, after: dict) -> list[dict]:
    """Return one `{field, from, to}` entry for each field whose value changed."""
    changes: list[dict] = []
    for key in sorted(set(before) | set(after)):
        old_val = before.get(key)
        new_val = after.get(key)
        if old_val != new_val:
            changes.append({"field": str(key), "from": old_val, "to": new_val})
    return changes


def tool_permissions_updated_event(
    org_id: str,
    actor_id: str,
    changes: list[dict],
    *,
    actor_surface: str = "web",
    origin: str = "web",
    tool: str | None = None,
    integration_key: str | None = None,
    policy_applied: str | None = None,
    credential_used: str | None = None,
    time: datetime | None = None,
) -> AuditEvent | None:
    """Build a `tool_permissions_updated` AuditEvent with one `{field, from, to}` pair per
    changed field (REQ-ADM-018). Returns None when no field actually changed."""
    actor = _text(actor_id)
    if not actor:
        raise ValueError("actor_id is required for tool_permissions_updated")
    filtered = [
        {"field": str(entry["field"]), "from": entry.get("from"), "to": entry.get("to")}
        for entry in changes
        if isinstance(entry, dict) and entry.get("field") and entry.get("from") != entry.get("to")
    ]
    if not filtered:
        return None
    payload: dict = {"type": "tool_permissions_updated", "changes": filtered}
    if tool:
        payload["tool"] = tool
    if integration_key:
        payload["integration_key"] = integration_key
    return AuditEvent(
        org_id=org_id,
        time=time or now_utc(),
        category="policy",
        activity_type="tool_permissions_updated",
        actor_type="user",
        actor_id=actor,
        actor_surface=actor_surface,
        tool=_text(tool),
        integration_key=_text(integration_key),
        policy_applied=_text(policy_applied),
        origin=origin,
        credential_used=_text(credential_used),
        outcome="applied",
        payload=payload,
    )


def integration_lifecycle_event(
    org_id: str,
    operation: str,
    *,
    integration_id: str,
    name: str,
    plugin: str,
    created_by: str | None,
    time: datetime | None = None,
) -> AuditEvent:
    """One create, update, or delete record for a connection (REQ-INT-287)."""
    if operation not in ("created", "updated", "deleted"):
        raise ValueError(f"unknown integration operation: {operation!r}")
    type_ = f"integration.{operation}"
    actor = _text(created_by)
    return AuditEvent(
        org_id=org_id,
        time=time or now_utc(),
        category="system",
        activity_type=type_,
        actor_type="user" if actor else "system",
        actor_id=actor,
        actor_surface="web" if actor else None,
        integration_key=_text(integration_id),
        tool=_text(plugin),
        origin="web",
        outcome="applied",
        payload={
            "type": _text(plugin),
            "integration_id": _text(integration_id),
            "name": _text(name),
            "plugin": _text(plugin),
            "created_by": actor,
        },
    )


def record_tool_permissions_updated(
    store,
    org_id: str,
    actor_id: str,
    changes: list[dict],
    *,
    actor_surface: str = "web",
    origin: str = "web",
    tool: str | None = None,
    integration_key: str | None = None,
    policy_applied: str | None = None,
    credential_used: str | None = None,
    time: datetime | None = None,
) -> dict | None:
    """Persist a `tool_permissions_updated` audit row if at least one field changed."""
    event = tool_permissions_updated_event(
        org_id,
        actor_id,
        changes,
        actor_surface=actor_surface,
        origin=origin,
        tool=tool,
        integration_key=integration_key,
        policy_applied=policy_applied,
        credential_used=credential_used,
        time=time,
    )
    if event is None:
        return None
    row = event.to_row()
    store_audit.insert_audit_events(store, [row])
    return row


def tool_permission_change(
    org_id: str, tool: str, scope: str, scope_id: str | None, previous: str | None, current: str,
    *, actor_id: str | None, time: datetime, surface: str,
) -> list[dict]:
    if previous == current:
        return []
    return [AuditEvent(
        org_id=org_id, time=time, category="policy", activity_type="tool_permissions_updated",
        actor_type="user" if actor_id else "system", actor_id=actor_id or "system",
        actor_surface=surface if actor_id else None, origin=surface, tool=tool, task_id=scope_id,
        policy_applied=current, outcome="applied",
        payload={
            "type": "tool_permissions_updated", "scope": scope, "tool": tool, "from": previous, "to": current,
            "changes": [{"field": "permission", "from": previous, "to": current}],
        },
    ).to_row()]


def legacy_event_id(org_id: str, ts, incident_id, type_, line_number: int) -> str:
    return str(uuid.uuid5(uuid.UUID(org_id), json.dumps([ts, incident_id, type_, line_number])))


def _legacy_time(ts) -> datetime:
    parsed = datetime.fromisoformat(ts)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def read_legacy_file(path: str | Path, org_id: str) -> Iterator[dict]:
    """Audit rows for each readable line of an old events.jsonl. Bad lines are reported and skipped."""
    skipped = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for number, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
                ts, incident_id, type_ = ev["ts"], ev.get("incident_id") or "", ev["type"]
                yield from_legacy(
                    org_id, incident_id, type_, ev.get("data"),
                    time=_legacy_time(ts),
                    event_id=legacy_event_id(org_id, ts, incident_id, type_, number),
                ).to_row()
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
                skipped += 1
    if skipped:
        print(f"audit import: skipped {skipped} unreadable lines", flush=True)


def import_legacy_file(store, org_id: str, path: str | Path) -> None:
    """Import every readable line. Running it again adds nothing: the event ids are the same."""
    store_audit.insert_audit_events(store, read_legacy_file(path, org_id))


def import_legacy_on_first_start(store, org_id: str, path: str | Path) -> bool:
    """Import the old file once per org. The file stays in place."""
    if not Path(path).is_file():
        return False
    return store_audit.import_once(store, org_id, LEGACY_IMPORT_SOURCE, read_legacy_file(path, org_id))
