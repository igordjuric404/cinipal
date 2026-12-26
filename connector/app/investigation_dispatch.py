"""Send persisted web and alert investigations to the durable agent queue."""

from dbos import DBOS

from . import caps, limits, spend
from .messages import redact
from .store import alerts, investigation_start, investigations, revisions, sessions
from .store.db import now_utc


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
            sessions.transition_session(store, org_id, session_id, "cancelled")
            investigations.update_investigation(store, org_id, investigation_id, status="stopped", closed_at=now_utc())
            investigation_start.mark_dispatched(store, org_id, investigation_id)
        flow.events.add(investigation_id, "investigation_refused",
                        {"reason": refusal},
                        investigation_id=investigation_id)
        return
    alert_id = inv["alert_record_id"] or intent["alert_route"].get("alert_record_id")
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
        session = sessions.get_latest_session(store, org_id, inv_id) if inv else None
        if session and session["status"] in ("running", "follow_up_running"):
            return
        if not session or not session["agent_session_id"]:
            revisions.finish_followup_dispatch(store, org_id, followup_id, failed=True)
            return
        cid = inv["slack_channel_id"] or inv_id
        command = flow._ask_input(
            cid, session["agent_session_id"], row["question"], row["asked_by"], inv_id,
            in_investigation_thread=True, requester_id=row["asked_by"], trigger_source="web",
        )
        flow.workflow.submit_web_followup(inv_id, cid, followup_id, None, command)
    revisions.finish_followup_dispatch(store, org_id, followup_id)


def run(flow, stop):
    while not stop.is_set():
        try:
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
                except Exception as exc:
                    print(f"follow-up dispatch failed: {redact(exc)}", flush=True)
            for inv_id in investigation_start.pending(flow.store, flow.org_id):
                if stop.is_set():
                    return
                try:
                    dispatch(flow, inv_id)
                except sessions.SessionCapacityError:
                    break
                except Exception as exc:
                    print(f"investigation dispatch failed: {redact(exc)}", flush=True)
        except Exception as exc:
            print(f"investigation queue unavailable: {redact(exc)}", flush=True)
        stop.wait(3)
