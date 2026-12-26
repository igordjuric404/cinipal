"""M07-09: follow-up questions and stop-with-findings for an investigation."""

from __future__ import annotations

import time
from typing import Any, Callable

from .access import is_admin
from .sandbox import SandboxManager, sandbox_volume_name
from .store import hypotheses as store_hypotheses
from .store import investigations as store_investigations
from .store import investigation_start
from .store import revisions as store_revisions
from .store import sessions as store_sessions
from .store import test_runs as store_test_runs
from .store.db import now_utc

NOTHING_TO_STOP = "nothing to stop"
STOP_KILL_TIMEOUT_S = 10


def collect_findings(store, org_id: str, investigation_id: str, events=None, channel_id: str | None = None) -> dict:
    """Snapshot whatever the report currently holds: last root cause, hypotheses, follow-ups."""
    findings: dict[str, Any] = {
        "investigation_id": investigation_id,
        "root_cause": None,
        "hypotheses": [],
        "followups": store_revisions.list_followups(store, org_id, investigation_id),
        "report": None,
    }
    try:
        findings["hypotheses"] = store_hypotheses.list_hypotheses(store, org_id, investigation_id)
    except Exception:
        findings["hypotheses"] = []
    latest = store_revisions.latest_revision(store, org_id, investigation_id)
    if latest is not None:
        findings["report"] = latest.get("content")
        if isinstance(latest.get("content"), dict) and latest["content"].get("root_cause"):
            findings["root_cause"] = latest["content"].get("root_cause")
    if events is not None and channel_id:
        try:
            rows = events.get(channel_id) or []
        except Exception:
            rows = []
        for row in reversed(rows):
            if not isinstance(row, dict):
                continue
            if row.get("investigation_id") not in (None, investigation_id):
                continue
            if row.get("type") == "root_cause_posted":
                data = row.get("data") or row
                findings["root_cause"] = data.get("root_cause") or data.get("result") or data
                if findings["report"] is None:
                    findings["report"] = data
                break
            if row.get("type") == "agent_finished" and findings["report"] is None:
                findings["report"] = row.get("data") or row
    return findings


def _channel_id(inv: dict) -> str:
    return str(inv.get("slack_channel_id") or inv["id"])


def _requester_ids(flow, inv: dict) -> set[str]:
    ids: set[str] = set()
    for key in ("owner_id", "starter_id"):
        value = inv.get(key)
        if value:
            ids.add(str(value))
    sess = store_sessions.get_latest_session(flow.store, flow.org_id, inv["id"])
    if sess and sess.get("owner_user_id"):
        ids.add(str(sess["owner_user_id"]))
    return ids


def may_stop_or_follow_up(flow, inv: dict, actor_id: str, actor_role: str | None = None) -> bool:
    """D9: the requester and admins may stop or follow up. Alert-started runs have no requester."""
    actor_id = (actor_id or "").strip()
    if not actor_id:
        return False
    role = (actor_role or "").strip().lower() or None
    if role == "admin" or is_admin({"id": actor_id, "role": role} if role else actor_id):
        return True
    requesters = _requester_ids(flow, inv)
    if not requesters:
        return False
    return actor_id in requesters


def require_stop_or_follow_up(flow, inv: dict, actor_id: str, actor_role: str | None = None) -> None:
    if may_stop_or_follow_up(flow, inv, actor_id, actor_role):
        return
    raise PermissionError(
        f"user {actor_id!r} is not permitted to stop or follow up investigation {inv.get('id')!r}"
    )


def investigation_is_busy(flow, inv: dict) -> bool:
    inv_id = inv["id"]
    cid = _channel_id(inv)
    if inv.get("status") in ("paused_spend", "stopping"):
        return True
    if inv.get("origin") in ("web", "api") and investigation_start.is_pending(flow.store, flow.org_id, inv_id):
        return True
    if inv.get("origin") and store_revisions.has_queued_followups(flow.store, flow.org_id, inv_id):
        return True
    sandbox = getattr(flow, "sandbox", None)
    if sandbox is not None:
        for key in (inv_id, cid):
            state = sandbox.get(key)
            if state is not None and state.active_container:
                return True
            if state is not None and state.subagent_containers:
                return True
    workflow = getattr(flow, "workflow", None)
    if workflow is not None and workflow.has_queued(inv_id):
        return True
    if workflow is not None and cid != inv_id and workflow.has_queued(cid):
        return True
    try:
        runs = store_test_runs.list_test_runs(flow.store, flow.org_id, parent_investigation_id=inv_id)
    except Exception:
        runs = []
    if any(r.get("status") == "running" for r in runs):
        return True
    sess = store_sessions.get_latest_session(flow.store, flow.org_id, inv_id)
    if sess and sess.get("status") in ("running", "follow_up_running"):
        return True
    return False


def cancel_child_runs(flow, investigation_id: str) -> list[str]:
    cancelled: list[str] = []
    try:
        runs = store_test_runs.list_test_runs(
            flow.store, flow.org_id, parent_investigation_id=investigation_id
        )
    except Exception:
        return cancelled
    sandbox = getattr(flow, "sandbox", None)
    for run in runs:
        if run.get("status") != "running":
            continue
        if sandbox is not None:
            from .workflow import workflow_container_name

            sandbox.stop_investigation(
                run["child_run_id"], actor_id="system", actor_role="admin", reason="stopped_by_user",
                known_containers=(workflow_container_name(run["workflow_id"], "test", 1),),
            )
        store_test_runs.finish_test_run(
            flow.store,
            flow.org_id,
            run["child_run_id"],
            status="cancelled",
            error="stopped",
        )
        cancelled.append(run["child_run_id"])
    return cancelled


def stop_investigation(
    flow,
    investigation_or_channel: str,
    *,
    actor_id: str,
    actor_role: str | None = None,
    kill_timeout_s: float = STOP_KILL_TIMEOUT_S,
) -> dict[str, Any]:
    """Cancel in-flight work and finalise the investigation with the findings so far."""
    inv = store_investigations.find_investigation(flow.store, flow.org_id, investigation_or_channel)
    found = inv is not None
    if inv is None:
        if actor_role is not None:
            return {"ok": False, "message": NOTHING_TO_STOP, "changed": False}
        # Fall back to the M17-10 sandbox path keyed by the given id (channel or canvas).
        sandbox = getattr(flow, "sandbox", None)
        if sandbox is None:
            return {"ok": False, "message": NOTHING_TO_STOP, "changed": False}
        if not investigation_is_busy(flow, {"id": investigation_or_channel, "slack_channel_id": investigation_or_channel}):
            state = sandbox.get(investigation_or_channel)
            if state is None or (not state.active_container and not state.subagent_containers):
                return {"ok": False, "message": NOTHING_TO_STOP, "changed": False}
        inv = {
            "id": investigation_or_channel,
            "slack_channel_id": investigation_or_channel,
            "status": "open",
        }

    if found:
        require_stop_or_follow_up(flow, inv, actor_id, actor_role)

    if not investigation_is_busy(flow, inv):
        # Idle, already stopped, or never started: leave the row untouched.
        return {
            "ok": False,
            "message": NOTHING_TO_STOP,
            "changed": False,
            "investigation_id": inv["id"],
            "status": inv.get("status"),
        }

    inv_id = inv["id"]
    cid = _channel_id(inv)
    if inv.get("status") != "stopping":
        with investigation_start.intake_transaction(flow.store):
            store_investigations.set_stop_requested(
                flow.store, flow.org_id, inv_id, requested=True, actor_id=actor_id
            )
            if found:
                store_investigations.update_investigation(flow.store, flow.org_id, inv_id, status="stopping")
    if found:
        from .spend import decide_review

        decide_review(flow.store, flow.org_id, inv_id, approve=False, actor_id=actor_id)

    cancelled_queued = store_revisions.cancel_queued_followups(flow.store, flow.org_id, inv_id) if found else 0
    workflow = getattr(flow, "workflow", None)
    if workflow is not None:
        cancelled_queued += workflow.cancel_queued(inv_id)
        if cid != inv_id:
            cancelled_queued += workflow.cancel_queued(cid)

    sandbox: SandboxManager | None = getattr(flow, "sandbox", None)
    sandbox_result: dict[str, Any] = {}
    t0 = time.time()
    try:
        cancelled_children = cancel_child_runs(flow, inv_id) if found else []
    except Exception:
        return {"ok": False, "changed": True, "status": "stopping", "investigation_id": inv_id,
                "message": "Waiting for the runner to confirm child shutdown."}
    if sandbox is not None:
        # Register under both keys so a Slack channel stop and an API UUID stop hit the same containers.
        state = sandbox.get(inv_id) or sandbox.get(cid)
        if state is not None and state.active_container:
            sandbox.register_turn(
                inv_id,
                state.active_container,
                session_id=state.session_id,
                owner_id=state.owner_id or inv.get("owner_id"),
                sandbox_network=state.sandbox_network,
                subagents=list(state.subagent_containers),
            )
        try:
            from .store.workflows import get_investigation_lease, list_step_runs

            runs = list_step_runs(flow.store, flow.org_id, investigation_id=inv_id) if found else []
            containers = tuple(run["container_name"] for run in runs if run.get("container_name"))
            sandbox_result = sandbox.stop_investigation(
                inv_id if sandbox.get(inv_id) is not None else cid,
                actor_id=actor_id,
                actor_role=actor_role,
                reason="stopped_by_user",
                known_containers=containers,
            )
            lease = get_investigation_lease(flow.store, flow.org_id, inv_id) if found else None
            if (lease and lease["expires_at"] > now_utc()
                    and any(run["status"] == "running" and run.get("container_name") for run in runs)):
                sandbox_result["ok"] = False
        except PermissionError:
            raise
        except Exception:
            sandbox_result = {"ok": False, "error": "Container shutdown has not been confirmed."}
    elapsed = time.time() - t0
    if elapsed > kill_timeout_s:
        sandbox_result = {**sandbox_result, "kill_timeout": True}
    if sandbox_result and not sandbox_result.get("ok"):
        return {"ok": False, "changed": True, "status": "stopping", "investigation_id": inv_id,
                "message": "Waiting for the runner to confirm shutdown."}

    findings = collect_findings(flow.store, flow.org_id, inv_id, events=flow.events, channel_id=cid)
    revision = store_revisions.write_revision(
        flow.store,
        flow.org_id,
        inv_id,
        section="final_findings",
        content=findings,
        reason="final_findings",
    )
    updated = store_investigations.update_investigation(
        flow.store, flow.org_id, inv_id, status="stopped", closed_at=now_utc()
    )

    sess = store_sessions.get_latest_session(flow.store, flow.org_id, inv_id)
    if sess is not None and sess.get("status") in ("running", "follow_up_running", "idle"):
        try:
            store_sessions.transition_session(flow.store, flow.org_id, sess["id"], "idle")
        except Exception:
            try:
                store_sessions.transition_session(flow.store, flow.org_id, sess["id"], "cancelled")
            except Exception:
                pass

    if sandbox is not None:
        try:
            sandbox.resume(inv_id)
        except Exception:
            pass

    try:
        flow.events.add(
            cid,
            "investigation_stopped",
            {
                "investigation_id": inv_id,
                "actor_id": actor_id,
                "cancelled_queued": cancelled_queued,
                "cancelled_children": cancelled_children,
                "revision_id": revision["id"],
            },
            investigation_id=inv_id,
        )
    except Exception:
        pass

    from .milestones import refresh_milestones

    refresh_milestones(flow.store, flow.org_id, inv_id)
    return {
        "ok": True,
        "changed": True,
        "investigation_id": inv_id,
        "status": (updated or {}).get("status") or "stopped",
        "message": "stopped",
        "final_findings": revision,
        "cancelled_queued": cancelled_queued,
        "cancelled_children": cancelled_children,
        "sandbox": sandbox_result,
        "volume_preserved": sandbox_volume_name(cid),
        "kill_seconds": round(elapsed, 3),
    }


def queue_followup(flow, investigation_id, *, question, asked_by, actor_role, request_key):
    from .messages import redact

    question = redact((question or "").strip())
    if not question or len(question) > 10_000:
        raise ValueError("A follow-up question of at most 10,000 characters is required.")
    inv = store_investigations.find_investigation(flow.store, flow.org_id, investigation_id)
    if inv is None:
        raise KeyError(investigation_id)
    require_stop_or_follow_up(flow, inv, asked_by, actor_role)
    if inv["status"] == "stopping":
        raise ValueError("The investigation is still stopping.")
    if inv["status"] == "paused_spend":
        raise ValueError("The investigation is awaiting spend review.")
    return store_revisions.enqueue_followup(
        flow.store, flow.org_id, inv["id"], question=question, asked_by=asked_by, request_key=request_key,
    )


def accept_followup(
    flow,
    investigation_id: str,
    *,
    question: str,
    asked_by: str,
    actor_role: str | None = None,
    runner: Callable[[dict], dict] | None = None,
) -> dict[str, Any]:
    """Record a web/API follow-up and run the same ask turn used by Slack mentions."""
    question = (question or "").strip()
    asked_by = (asked_by or "").strip()
    if not question:
        raise ValueError("question is required")
    if not asked_by:
        raise ValueError("asked_by is required")
    inv = store_investigations.find_investigation(flow.store, flow.org_id, investigation_id)
    if inv is None:
        raise KeyError(investigation_id)
    require_stop_or_follow_up(flow, inv, asked_by, actor_role)

    session_row = store_sessions.get_latest_session(flow.store, flow.org_id, inv["id"])
    reserved_session = None
    if not session_row or session_row["status"] in ("failed", "cancelled"):
        reserved_session = store_sessions.create_session(
            flow.store, flow.org_id, inv["id"], status="follow_up_running", started_by="api",
            agent_session_id=(session_row or {}).get("agent_session_id") or "",
        )
        session_row = reserved_session
    elif session_row["status"] == "idle":
        reserved_session = store_sessions.transition_session(flow.store, flow.org_id, session_row["id"], "follow_up_running")
    try:
        # A follow-up after stop or failure must still be accepted.
        store_investigations.set_stop_requested(
            flow.store, flow.org_id, inv["id"], requested=False, actor_id=asked_by
        )
        row = store_revisions.add_followup(
            flow.store, flow.org_id, inv["id"], question=question, asked_by=asked_by
        )

        cid = _channel_id(inv)
        session_id = (session_row or {}).get("agent_session_id") or flow.sessions.get(cid)
        answer = None
        result: dict[str, Any] = {}
        if runner is not None:
            result = runner(
                {
                    "investigation_id": inv["id"],
                    "channel": cid,
                    "question": question,
                    "asked_by": asked_by,
                    "session_id": session_id,
                    "turn": "ask",
                }
            ) or {}
            answer = ((result.get("result") or {}).get("answer") if isinstance(result.get("result"), dict) else None) or result.get("answer")
        elif session_id:
            def make_input() -> dict | None:
                return flow._ask_input(
                    cid, session_id, question, asked_by, inv["id"],
                    in_investigation_thread=True, requester_id=asked_by, trigger_source="web",
                )

            if flow.workflow.use_dbos:
                result = flow.workflow.submit_web_followup(
                    inv["id"], cid, row["id"], (reserved_session or {}).get("id"), make_input(),
                ).result()
            else:
                result = flow.run_agent(cid, "ask", make_input, lambda *_: None, investigation_id=inv["id"])
            body = result.get("result") or {}
            answer = body.get("answer") if isinstance(body, dict) else None
    finally:
        if reserved_session:
            current = store_sessions.get_session(flow.store, flow.org_id, reserved_session["id"])
            if current and current["status"] == "follow_up_running":
                store_sessions.transition_session(flow.store, flow.org_id, current["id"], "idle")
    if answer:
        store_revisions.set_followup_answer(flow.store, flow.org_id, row["id"], str(answer))
        row = {**row, "answer": str(answer)}
    return {
        "id": row["id"],
        "investigation_id": inv["id"],
        "question": question,
        "asked_by": asked_by,
        "answer": row.get("answer"),
        "status": inv.get("status"),
        "session_id": session_id,
        "turn": "ask",
        "result": result,
    }
