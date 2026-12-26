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
ALERT_PAYLOAD_RETENTION = timedelta(days=30)
FOLLOWUP_TRANSCRIPT_RETENTION = timedelta(days=30)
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
    remove_volume: Callable[[str], bool | None],
    forget_workflow: Callable[[str], None] | None = None,
    now: datetime | None = None,
) -> dict:
    """One retention run. `remove_volume` returns True when it removed an existing volume.

    Writes one audit event with the counts, and returns them.
    """
    now = now or now_utc()
    days = store_retention.get_retention_settings(store, org_id)["session_state_retention_days"]
    if not store.is_memory:
        counts = _run_postgres(store, org_id, now, days, remove_volume, forget_workflow)
        store_audit.insert_audit_events(store, [from_legacy(org_id, "", "retention_run", counts).to_row()])
        return counts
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
    counts["followup_transcripts"] = 0
    with store.db.lock:
        for row in store.db.investigation_followups:
            if (row["org_id"] == org_id and row.get("state") != "queued" and not row.get("transcript_expired_at")
                    and row["created_at"] <= now - FOLLOWUP_TRANSCRIPT_RETENTION):
                row.update(question="", answer=None, transcript_expired_at=now)
                counts["followup_transcripts"] += 1
    if forget_workflow:
        for workflow_id in sorted(set(workflow_ids)):
            forget_workflow(workflow_id)

    volumes: dict[str, dict[str, dict]] = {}
    for cid, group in channels.items():
        for inv in group:
            inv_id = inv["id"]
            sandbox = store_investigations.get_sandbox(store, org_id, inv_id)
            targets = {state_volume(cid), sandbox_volume_name(inv_id)}
            if sandbox is not None:
                targets.add(sandbox["volume_name"])
            for target in targets:
                volumes.setdefault(target, {})[inv_id] = inv

    counts["volumes"] = 0
    for target, references in volumes.items():
        group = references.values()
        rows = [s for inv in group for s in sessions.get(inv["id"], [])]
        if any(s["status"] in _RUNNING and now - s["updated_at"] < TURN_GRACE for s in rows):
            continue
        latest = max([s["updated_at"] for s in rows] + [inv["closed_at"] or inv["created_at"] for inv in group])
        expired = bool(rows) and session_state_expired(latest, now, days)
        raw_due = all(inv["id"] in due for inv in group) and now - latest >= RAW_EVIDENCE_DEADLINE
        if (expired or raw_due) and not any(inv["status"] == "stopping" for inv in group):
            counts["volumes"] += int(remove_volume(target) is True)

    event = from_legacy(org_id, "", "retention_run", counts)
    store_audit.insert_audit_events(store, [event.to_row()])
    return counts


def _run_postgres(store, org_id, now, days, remove_volume, forget_workflow):
    cutoff = now - RAW_EVIDENCE_DEADLINE
    with store.transaction() as conn:
        due = store_retention.due_investigations(conn, org_id, cutoff)
        ids = {str(row["id"]) for row in due}
        channels = store_retention.closed_channels(conn, org_id, {row["channel"] for row in due}, cutoff)
        counts, workflow_ids = store_retention.purge_raw(store, org_id, ids, {row["channel"] for row in channels})
        conn.execute("UPDATE investigations SET raw_purged_at = %s WHERE org_id = %s AND id = ANY(%s::uuid[])",
                     (now, org_id, sorted(ids)))
        for row in due + store_retention.untracked_closed_sandboxes(conn, org_id, cutoff):
            store_retention.queue_cleanup(conn, org_id, "volume", row["volume_name"], row["closed_at"])
        for row in channels + store_retention.expired_session_channels(conn, org_id, now - timedelta(days=days)):
            store_retention.queue_cleanup(conn, org_id, "volume", state_volume(row["channel"]), row["last_activity"])
        for workflow_id in set(workflow_ids):
            store_retention.queue_cleanup(conn, org_id, "workflow", workflow_id, now)
        counts["alerts_redacted"], counts["alert_payloads_expired"] = store_retention.redact_alert_batch(
            conn, org_id, now - ALERT_PAYLOAD_RETENTION,
        )
        counts["followup_transcripts"] = store_retention.expire_followup_transcripts(
            conn, org_id, now - FOLLOWUP_TRANSCRIPT_RETENTION, now,
        )
        work = conn.execute(
            """UPDATE retention_work w SET retry_at = %s WHERE w.org_id = %s AND (w.kind, w.target) IN (
                   SELECT kind, target FROM retention_work WHERE org_id = %s AND retry_at <= %s
                   ORDER BY retry_at, target LIMIT %s FOR UPDATE SKIP LOCKED
               ) RETURNING kind, target, last_activity""",
            (now + timedelta(minutes=15), org_id, org_id, now, store_retention.RETENTION_BATCH),
        ).fetchall()

    counts["volumes"] = 0
    counts["cleanup_retries"] = 0
    for job in work:
        kind, target, activity = job["kind"], job["target"], job["last_activity"]
        try:
            if kind == "volume":
                with store.transaction() as conn:
                    current = store_retention.locked_volume_cleanup_activity(
                        conn, org_id, target, raw_cutoff=cutoff,
                        idle_cutoff=now - timedelta(days=days), active_cutoff=now - TURN_GRACE,
                    )
                    if current is None:
                        counts["cleanup_retries"] += 1
                        continue
                    removed = remove_volume(target)
                    if removed is False:
                        counts["cleanup_retries"] += 1
                        continue
                    counts["volumes"] += int(removed is True)
                    conn.execute(
                        """INSERT INTO retention_volume_watermarks (org_id, target, last_activity) VALUES (%s, %s, %s)
                           ON CONFLICT (org_id, target) DO UPDATE SET last_activity = GREATEST(
                               EXCLUDED.last_activity, retention_volume_watermarks.last_activity)""",
                        (org_id, target, current),
                    )
                    conn.execute("DELETE FROM retention_work WHERE org_id = %s AND kind = %s AND target = %s AND last_activity = %s",
                                 (org_id, kind, target, activity))
                continue
            elif forget_workflow:
                forget_workflow(target)
            else:
                continue
        except Exception:
            counts["cleanup_retries"] += 1
            continue
        with store.transaction() as conn:
            conn.execute(
                "DELETE FROM retention_work WHERE org_id = %s AND kind = %s AND target = %s AND last_activity = %s",
                (org_id, kind, target, activity),
            )
    return counts
