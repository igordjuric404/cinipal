"""Send persisted web and alert investigations to the durable agent queue."""

import os
from datetime import timedelta
from time import monotonic

from dbos import DBOS

from . import caps, limits, spend
from .messages import redact
from .store import alerts, investigation_start, investigations, revisions, sessions
from .store.db import now_utc

MAX_DISPATCH_FAILURES = 5
TERMINAL_WORKFLOW = {"SUCCESS", "ERROR", "MAX_RECOVERY_ATTEMPTS_EXCEEDED", "CANCELLED"}


def dispatch(flow, investigation_id):
    store, org_id = flow.store, flow.org_id
    workflow_id = f"investigate-{investigation_id}"
    if DBOS.get_workflow_status(workflow_id) is not None:
        investigation_start.mark_dispatched(store, org_id, investigation_id)
        return
    inv = investigations.get_investigation(store, org_id, investigation_id)
    if not inv:
        return
    intent = investigation_start.prepare(store, org_id, inv)
    if intent is None:
        return
    session_id = str(intent["session_id"])
    manual_blocked = inv["trigger_class"] == "human" and caps.get_org_cap_settings(store, org_id).block_manual_work
    refusal = "manual_work_disabled" if manual_blocked else None
    if intent["attempts"] >= MAX_DISPATCH_FAILURES:
        refusal = "dispatch_failed"
    if refusal is None and spend.org_limit_reached(store, org_id):
        refusal = "org_spend_cap"
    if refusal is None:
        decision = limits.check_before_start(
            flow.limit_store, org_id, inv["trigger_class"], inv["starter_id"],
            investigation_id=investigation_id, trigger_source=inv["trigger_source"], starter_id=inv["starter_id"],
        )
        refusal = decision.reason or "unit_limit" if decision.refused else None
    if refusal is not None:
        with store.transaction():
            failed = refusal == "dispatch_failed"
            sessions.transition_session(store, org_id, session_id, "failed" if failed else "cancelled")
            investigations.update_investigation(store, org_id, investigation_id,
                                                status="failed" if failed else "stopped", closed_at=now_utc())
            investigation_start.mark_dispatched(store, org_id, investigation_id)
        flow.events.add(investigation_id, "investigation_refused",
                        {"reason": refusal},
                        investigation_id=investigation_id)
        return
    alert_id = inv.get("manual_alert_id") or inv["alert_record_id"] or intent["alert_route"].get("alert_record_id")
    row = alerts.find_alert(store, org_id, alert_id) if alert_id else None
    prompt = "\n\n".join(part for part in (flow.alert_text_for_record(row) if row else "", intent["question"]) if part)
    cid = inv["slack_channel_id"] or investigation_id
    with flow.lock:
        flow.session_rows[investigation_id] = session_id
    flow.workflow.submit_investigate(
        investigation_id=investigation_id, cid=cid, channel_name=inv["name"], alert_text=prompt,
        status_ts="", session_row_id=session_id, workflow_id=workflow_id, alert_route=intent["alert_route"],
    )
    investigation_start.mark_dispatched(store, org_id, investigation_id)


def dispatch_followup(flow, row):
    store, org_id = flow.store, flow.org_id
    followup_id, inv_id = row["id"], row["investigation_id"]
    if DBOS.get_workflow_status(f"followup-{followup_id}") is None:
        inv = investigations.get_investigation(store, org_id, inv_id)
        if not inv or row.get("attempts", 0) >= MAX_DISPATCH_FAILURES:
            revisions.finish_followup_dispatch(store, org_id, followup_id, failed=True)
            release_followup_reservation(store, org_id, row.get("session_id"))
            return
        session = revisions.reserve_followup_session(store, org_id, followup_id)
        if session is None:
            return
        cid = inv["slack_channel_id"] or inv_id
        command = flow._ask_input(
            cid, session["agent_session_id"], row["question"], row["asked_by"], inv_id,
            in_investigation_thread=True, requester_id=row["asked_by"], trigger_source="web",
        )
        flow.workflow.submit_web_followup(inv_id, cid, followup_id, session["id"], command)
    revisions.finish_followup_dispatch(store, org_id, followup_id)


def release_followup_reservation(store, org_id, session_id):
    if session_id:
        session = sessions.get_session(store, org_id, session_id)
        if session and session["status"] == "follow_up_running":
            sessions.transition_session(store, org_id, session_id, "idle")


def reconcile_stalled_sessions(flow):
    """Release capacity after abandoned work. A live lease or recoverable DBOS run wins."""
    store, org_id = flow.store, flow.org_id
    cutoff = now_utc() - timedelta(seconds=max(1, int(os.getenv("SESSION_TIMEOUT_S", "3600"))))
    with store.connection() as conn:
        candidates = conn.execute(
            """SELECT s.id, s.investigation_id, s.status, s.updated_at, l.workflow_id,
                      r.dispatched_at AS start_dispatched, f.id AS followup_id, f.dispatched_at AS followup_dispatched
               FROM sessions s
               LEFT JOIN investigation_leases l ON l.org_id = s.org_id AND l.investigation_id = s.investigation_id
               LEFT JOIN investigation_start_requests r ON r.org_id = s.org_id AND r.session_id = s.id
               LEFT JOIN LATERAL (
                   SELECT id, dispatched_at FROM investigation_followups
                   WHERE org_id = s.org_id AND session_id = s.id ORDER BY created_at DESC, id DESC LIMIT 1
               ) f ON s.status = 'follow_up_running'
               WHERE s.org_id = %s AND s.status IN ('running', 'follow_up_running')
                 AND s.updated_at <= %s AND (l.expires_at IS NULL OR l.expires_at <= now())
                 AND (r.investigation_id IS NULL OR r.dispatched_at IS NOT NULL)
                 AND (f.id IS NULL OR f.dispatched_at IS NOT NULL)
               ORDER BY s.updated_at, s.id""", (org_id, cutoff),
        ).fetchall()
    for row in candidates:
        inv_id = str(row["investigation_id"])
        workflow_id = row["workflow_id"]
        if row["followup_id"]:
            workflow_id = f"followup-{row['followup_id']}"
        elif row["start_dispatched"]:
            workflow_id = f"investigate-{inv_id}"
        status = DBOS.get_workflow_status(workflow_id) if workflow_id else None
        if status is not None and status.status not in TERMINAL_WORKFLOW:
            continue
        with store.transaction() as conn:
            inv = conn.execute("SELECT status FROM investigations WHERE org_id = %s AND id = %s FOR UPDATE",
                               (org_id, inv_id)).fetchone()
            live_lease = conn.execute(
                "SELECT 1 FROM investigation_leases WHERE org_id = %s AND investigation_id = %s AND expires_at > now()",
                (org_id, inv_id),
            ).fetchone()
            if inv is None or live_lease or inv["status"] in ("stopping", "paused_spend"):
                continue
            changed = conn.execute(
                "UPDATE sessions SET status = 'failed', updated_at = now()"
                " WHERE org_id = %s AND id = %s AND status = %s AND updated_at = %s RETURNING id",
                (org_id, row["id"], row["status"], row["updated_at"]),
            ).fetchone()
            if not changed:
                continue
            if row["status"] == "running":
                investigations.update_investigation(store, org_id, inv_id, status="failed",
                                                    closed_at=now_utc(), expected_active_status="open")
            if row["followup_id"]:
                revisions.finish_followup_dispatch(store, org_id, str(row["followup_id"]), failed=True)
            flow.events.add(inv_id, "investigation_session_timed_out", {"session_id": str(row["id"])},
                            investigation_id=inv_id)


def run(flow, stop):
    next_reconciliation = 0.0
    while not stop.is_set():
        try:
            if monotonic() >= next_reconciliation:
                next_reconciliation = monotonic() + 60
                reconcile_stalled_sessions(flow)
            for row in investigations.list_investigations(flow.store, flow.org_id, status="stopping"):
                try:
                    flow.stop_investigation(row["id"], actor_id=row["stop_requested_by"], actor_role="admin")
                except Exception as exc:
                    print(f"investigation stop reconciliation failed: {redact(exc)}", flush=True)
            for row in revisions.pending_followups(flow.store, flow.org_id):
                if stop.is_set():
                    return
                try:
                    dispatch_followup(flow, row)
                except sessions.SessionCapacityError:
                    revisions.retry_followup(flow.store, flow.org_id, row["id"], capacity=True)
                except Exception as exc:
                    revisions.retry_followup(flow.store, flow.org_id, row["id"])
                    print(f"follow-up dispatch failed: {redact(exc)}", flush=True)
            for inv_id in investigation_start.pending(flow.store, flow.org_id):
                if stop.is_set():
                    return
                try:
                    dispatch(flow, inv_id)
                except sessions.SessionCapacityError:
                    investigation_start.retry_start(flow.store, flow.org_id, inv_id, capacity=True)
                except Exception as exc:
                    investigation_start.retry_start(flow.store, flow.org_id, inv_id)
                    print(f"investigation dispatch failed: {redact(exc)}", flush=True)
        except Exception as exc:
            print(f"investigation queue unavailable: {redact(exc)}", flush=True)
        stop.wait(3)
