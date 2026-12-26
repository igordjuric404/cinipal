"""Retention job (M04-09, D11). It runs in the connector, which owns the agent volumes.

24 hours after an investigation closes, raw evidence goes from Postgres and the agent volume.
Session state of a channel idle for longer than `session_state_retention_days` goes too.
Citation summaries, root causes, query metadata, session rows and audit records stay.
"""

from collections.abc import Callable
from datetime import datetime, timedelta

from app.agent import state_volume
from app.audit import from_legacy
from app.sandbox import sandbox_volume_name
from app.store import audit as store_audit
from app.store import investigations as store_investigations
from app.store import retention as store_retention
from app.store import sessions as store_sessions
from app.store.db import now_utc

RAW_EVIDENCE_DEADLINE = timedelta(hours=24)
# A session left "running" by a dead worker must not keep its volume for ever.
TURN_GRACE = timedelta(hours=1)
_RUNNING = ("running", "follow_up_running")


def raw_evidence_due(investigation: dict, now: datetime) -> bool:
    closed_at = investigation.get("closed_at")
    return closed_at is not None and now - closed_at >= RAW_EVIDENCE_DEADLINE


def session_state_expired(last_used: datetime, now: datetime, days: int) -> bool:
    return now - last_used > timedelta(days=days)


def run_retention(
    store,
    org_id: str,
    *,
    remove_volume: Callable[[str], bool],
    forget_workflow: Callable[[str], None] | None = None,
    now: datetime | None = None,
) -> dict:
    """One retention run. `remove_volume` returns True when it removed an existing volume.

    Writes one audit event with the counts, and returns them.
    """
    now = now or now_utc()
    days = store_retention.get_retention_settings(store, org_id)["session_state_retention_days"]
    investigations = store_investigations.list_investigations(store, org_id)
    sessions: dict[str, list[dict]] = {}
    for session in store_sessions.list_sessions(store, org_id):
        sessions.setdefault(session["investigation_id"], []).append(session)
    # A volume belongs to a channel, which can hold several investigations (one per thread).
    channels: dict[str, list[dict]] = {}
    for inv in investigations:
        channels.setdefault(inv["slack_channel_id"] or inv["id"], []).append(inv)

    due = {inv["id"] for inv in investigations if raw_evidence_due(inv, now)}
    due_channels = {cid for cid, group in channels.items() if all(inv["id"] in due for inv in group)}
    counts, workflow_ids = store_retention.purge_raw(store, org_id, due, due_channels)
    if forget_workflow:
        for workflow_id in sorted(set(workflow_ids)):
            forget_workflow(workflow_id)

    counts["volumes"] = 0
    for cid, group in channels.items():
        rows = [s for inv in group for s in sessions.get(inv["id"], [])]
        if any(s["status"] in _RUNNING and now - s["updated_at"] < TURN_GRACE for s in rows):
            continue
        used = [s["updated_at"] for s in rows] + [inv["closed_at"] for inv in group if inv["closed_at"]]
        expired = bool(rows) and session_state_expired(max(used), now, days)
        names = [sandbox_volume_name(inv["id"]) for inv in group if inv["id"] in due or expired]
        if expired or cid in due_channels:
            names.append(state_volume(cid))
        counts["volumes"] += sum(1 for name in names if remove_volume(name))

    event = from_legacy(org_id, "", "retention_run", counts)
    store_audit.insert_audit_events(store, [event.to_row()])
    return counts
