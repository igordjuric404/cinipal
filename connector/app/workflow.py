"""M01-02: Durable investigation workflow and steps built on DBOS Python (D25).

Replaces the in-memory per-channel ThreadPoolExecutor and in-memory turn counter in
`flow.py` with DBOS durable workflows, DBOS Postgres-backed queues, Cinipal's
`step_runs` ledger (REQ-ENG-130 clear-before-retry), `investigation_leases`
(concurrency + stale-worker fencing), and `action_dispatches` (D18 never-redispatch-
an-unknown-write).
"""

from __future__ import annotations

import contextlib
import contextvars
import hashlib
import os
import re
import socket
import threading
import time
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable

from dbos import DBOS, DBOSConfig, Queue, SetEnqueueOptions, SetWorkflowID

from .store import DEFAULT_ORG_ID, StaleWorkerError
from .store import investigations as store_investigations
from .store import workflows as store_workflows

INVESTIGATION_QUEUE_NAME = "cinipal_investigations"
SUBAGENT_QUEUE_NAME = "cinipal_subagents"
TASK_QUEUE_NAME = "cinipal_tasks"

# DBOS recovers a workflow only under the version that started it. The default, a hash of the
# source, would strand every parked task at the next deploy. Change this when the order of the
# steps in a workflow changes; tasks.resume() then parks the open tasks again.
WORKFLOW_VERSION = "3"

_DBOS_LOCK = threading.Lock()
_DBOS_LAUNCHED = False
_DBOS_WORKER_ID = ""
_INVESTIGATION_QUEUE: Queue | None = None
_SUBAGENT_QUEUE: Queue | None = None
_TASK_QUEUE: Queue | None = None

_RUNTIME_LOCK = threading.Lock()
_RUNTIMES: dict[str, "WorkflowRuntime"] = {}
_DEFAULT_RUNTIME_ID: str | None = None

_PENDING_CALLS_LOCK = threading.Lock()
_PENDING_CALLS: dict[str, dict[str, Any]] = {}

_ACTIVE_WORKFLOW_PARTITION: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "cinipal_active_workflow_partition", default=None
)

_SAFE_DOCKER_RE = re.compile(r"[^a-zA-Z0-9_.-]+")


@contextlib.contextmanager
def workflow_partition_context(partition_key: str):
    token = _ACTIVE_WORKFLOW_PARTITION.set(partition_key)
    try:
        yield partition_key
    finally:
        _ACTIVE_WORKFLOW_PARTITION.reset(token)


def default_worker_id() -> str:
    env_id = os.environ.get("CINIPAL_WORKER_ID", "").strip()
    if env_id:
        return env_id
    return f"{socket.gethostname()}-{os.getpid()}"


def workflow_container_name(workflow_id: str, step_name: str, attempt: int) -> str:
    """Deterministic Docker container name from `(workflow_id, step_name, attempt)`.

    Never uses an in-memory counter, so names remain unique across restarts and
    collide only when retrying the exact same `(workflow_id, step_name, attempt)`
    (where stale containers are removed before start).
    """
    clean_step = _SAFE_DOCKER_RE.sub("-", str(step_name or "step")).strip("-.")[:16] or "step"
    raw_wf = str(workflow_id or "wf")
    clean_wf = _SAFE_DOCKER_RE.sub("-", raw_wf).strip("-.")
    digest = hashlib.sha256(raw_wf.encode("utf-8")).hexdigest()[:8]
    if len(clean_wf) > 20:
        wf_part = f"{clean_wf[:11]}-{digest}"
    elif clean_wf:
        wf_part = f"{clean_wf}-{digest[:4]}"
    else:
        wf_part = digest
    return f"cinipal-agent-{wf_part}-{clean_step}-a{int(attempt)}"[:63]


def turn_container_name(cid: str, turn: str, workflow_id: str, attempt: int) -> str:
    """`cinipal-agent-<channel id>-<turn>-<workflow hash>-a<attempt>`: the locked strict check
    finds the containers of a channel by this prefix."""
    digest = hashlib.sha256(str(workflow_id).encode("utf-8")).hexdigest()[:8]
    clean_cid = _SAFE_DOCKER_RE.sub("-", str(cid or "")).strip("-.")[:24] or "none"
    return f"cinipal-agent-{clean_cid}-{turn}-{digest}-a{int(attempt)}"[:63]


def is_dbos_launched() -> bool:
    with _DBOS_LOCK:
        return _DBOS_LAUNCHED


def get_investigation_queue() -> Queue:
    if _INVESTIGATION_QUEUE is not None:
        return _INVESTIGATION_QUEUE
    q = DBOS.retrieve_queue(INVESTIGATION_QUEUE_NAME)
    if q is None:
        q = DBOS.register_queue(
            INVESTIGATION_QUEUE_NAME,
            partition_concurrency=1,
            polling_interval_sec=0.2,
        )
    return q


def get_subagent_queue() -> Queue:
    if _SUBAGENT_QUEUE is not None:
        return _SUBAGENT_QUEUE
    q = DBOS.retrieve_queue(SUBAGENT_QUEUE_NAME)
    if q is None:
        q = DBOS.register_queue(
            SUBAGENT_QUEUE_NAME,
            polling_interval_sec=0.2,
        )
    return q


def get_task_queue() -> Queue:
    if _TASK_QUEUE is not None:
        return _TASK_QUEUE
    q = DBOS.retrieve_queue(TASK_QUEUE_NAME)
    if q is None:
        q = DBOS.register_queue(TASK_QUEUE_NAME, polling_interval_sec=0.2)
    return q


def init_dbos(
    database_url: str,
    *,
    worker_id: str | None = None,
    app_name: str = "cinipal-connector",
    launch: bool = True,
    dbos_system_schema: str = "dbos",
) -> str:
    """Configure and launch DBOS Python on the existing Postgres instance (D25)."""
    global _DBOS_LAUNCHED, _DBOS_WORKER_ID, _INVESTIGATION_QUEUE, _SUBAGENT_QUEUE, _TASK_QUEUE
    wid = worker_id or default_worker_id()
    with _DBOS_LOCK:
        if _DBOS_LAUNCHED:
            return _DBOS_WORKER_ID
        config: DBOSConfig = {
            "name": app_name,
            "system_database_url": database_url,
            "executor_id": wid,
            "application_version": WORKFLOW_VERSION,
            "dbos_system_schema": dbos_system_schema,
            "enable_otlp": False,
            "log_level": os.environ.get("DBOS_LOG_LEVEL", "WARNING"),
        }
        DBOS(config=config)
        if launch:
            DBOS.launch()
            _INVESTIGATION_QUEUE = DBOS.register_queue(
                INVESTIGATION_QUEUE_NAME,
                partition_concurrency=1,
                polling_interval_sec=0.2,
            )
            _SUBAGENT_QUEUE = DBOS.register_queue(
                SUBAGENT_QUEUE_NAME,
                polling_interval_sec=0.2,
            )
            _TASK_QUEUE = DBOS.register_queue(TASK_QUEUE_NAME, polling_interval_sec=0.2)
            _DBOS_LAUNCHED = True
        _DBOS_WORKER_ID = wid
        return wid


def shutdown_dbos(*, workflow_completion_timeout_sec: int = 0) -> None:
    global _DBOS_LAUNCHED, _DBOS_WORKER_ID, _INVESTIGATION_QUEUE, _SUBAGENT_QUEUE, _TASK_QUEUE
    with _DBOS_LOCK:
        if not _DBOS_LAUNCHED:
            return
        try:
            DBOS.destroy(
                destroy_registry=False,
                workflow_completion_timeout_sec=workflow_completion_timeout_sec,
            )
        finally:
            _DBOS_LAUNCHED = False
            _DBOS_WORKER_ID = ""
            _INVESTIGATION_QUEUE = None
            _SUBAGENT_QUEUE = None
            _TASK_QUEUE = None


def register_runtime(runtime: "WorkflowRuntime") -> str:
    global _DEFAULT_RUNTIME_ID
    with _RUNTIME_LOCK:
        _RUNTIMES[runtime.runtime_id] = runtime
        _DEFAULT_RUNTIME_ID = runtime.runtime_id
    return runtime.runtime_id


def unregister_runtime(runtime_id: str) -> None:
    global _DEFAULT_RUNTIME_ID
    with _RUNTIME_LOCK:
        _RUNTIMES.pop(runtime_id, None)
        if _DEFAULT_RUNTIME_ID == runtime_id:
            _DEFAULT_RUNTIME_ID = next(iter(_RUNTIMES), None)


def get_runtime(runtime_id: str | None = None) -> "WorkflowRuntime":
    with _RUNTIME_LOCK:
        if runtime_id and runtime_id in _RUNTIMES:
            return _RUNTIMES[runtime_id]
        if _DEFAULT_RUNTIME_ID and _DEFAULT_RUNTIME_ID in _RUNTIMES:
            return _RUNTIMES[_DEFAULT_RUNTIME_ID]
    raise RuntimeError(f"WorkflowRuntime not registered: {runtime_id!r}")


# ---------- Core durable step & D18 dispatch helpers ----------


def run_durable_step(
    store,
    org_id: str,
    *,
    investigation_id: str,
    workflow_id: str,
    step_name: str,
    fn: Callable[[dict], Any],
    worker_id: str = "",
    is_safe: bool = True,
    lease_epoch: int | None = None,
    container_name: str | None = None,
    fail_on_error_result: bool = False,
) -> Any:
    """Execute one durable Cinipal step with replay skip, clear-before-retry, and lease fencing.

    1. If `(org_id, workflow_id, step_name)` already has a `done` row in `step_runs`,
       skip execution and return its persisted result (no duplicate side effects on replay).
    2. Otherwise, atomically clear rows from prior failed/running safe attempts and
       insert a new `step_runs` row (REQ-ENG-130), verifying the worker still holds
       `lease_epoch` (raises `StaleWorkerError` if superseded).
    3. Bind `step_run_id` into `step_run_context` while running `fn(step_run)` so all
       events, ledger entries, proposals, and evidence written by the step inherit it.
    4. Persist `done` + result (or `failed` + error) under the same lease check.
    """
    existing = store_workflows.get_completed_step_run(store, org_id, workflow_id, step_name)
    if existing is not None:
        return existing["result"]

    attempt = store_workflows.next_step_attempt(store, org_id, workflow_id, step_name)
    cname = container_name or workflow_container_name(workflow_id, step_name, attempt)
    step_run = store_workflows.begin_step_run(
        store,
        org_id,
        investigation_id,
        workflow_id=workflow_id,
        step_name=step_name,
        worker_id=worker_id,
        container_name=cname,
        is_safe=is_safe,
        lease_epoch=lease_epoch,
        clear_prior_failed=is_safe,
    )
    step_run_id = step_run["id"]
    try:
        with store_workflows.step_run_context(step_run_id):
            result = fn({**step_run, "lease_epoch": lease_epoch})
    except StaleWorkerError:
        raise
    except Exception as exc:
        try:
            _fail_stage(store, org_id, investigation_id, step_run_id, str(exc),
                        worker_id, lease_epoch, close=fail_on_error_result)
        except StaleWorkerError:
            pass
        raise

    if fail_on_error_result and isinstance(result, dict) and result.get("ok") is False:
        _fail_stage(store, org_id, investigation_id, step_run_id, result.get("error") or "Step failed",
                    worker_id, lease_epoch, close=True)
        return result

    store_workflows.complete_step_run(
        store,
        org_id,
        step_run_id,
        result=result if isinstance(result, dict) else {"value": result},
        worker_id=worker_id,
        lease_epoch=lease_epoch,
    )
    return result


def _fail_stage(store, org_id, investigation_id, step_run_id, error, worker_id, lease_epoch, *, close):
    from .store import investigation_start, investigations, sessions
    from .store.db import now_utc

    with investigation_start.intake_transaction(store):
        store_workflows.fail_step_run(store, org_id, step_run_id, error=error,
                                      worker_id=worker_id, lease_epoch=lease_epoch)
        if not close:
            return
        updated = investigations.update_investigation(
            store, org_id, investigation_id, status="failed", closed_at=now_utc(), expected_active_status="open",
        )
        if updated:
            session = sessions.get_latest_session(store, org_id, investigation_id)
            if session and session["status"] in sessions.ACTIVE_STATUSES:
                sessions.transition_session(store, org_id, session["id"], "failed")


def dispatch_external_write(
    store,
    org_id: str,
    *,
    action_id: str,
    investigation_id: str,
    workflow_id: str,
    worker_id: str,
    send_fn: Callable[[], dict],
    step_run_id: str | None = None,
    lease_epoch: int | None = None,
) -> dict:
    """D18 never-redispatch-an-unknown-write guard for external state-changing actions.

    Claims `action_id` durably in `action_dispatches` BEFORE calling `send_fn`.
    If recovery sees a prior `dispatched` row with no outcome, marks it `unknown` and
    returns `{"outcome": "unknown", "reconcile_required": True, "dispatched_now": False}`
    without calling `send_fn`.
    """
    claim_status, dispatch_row = store_workflows.claim_action_dispatch(
        store,
        org_id,
        action_id=action_id,
        investigation_id=investigation_id,
        workflow_id=workflow_id,
        worker_id=worker_id,
        step_run_id=step_run_id,
        lease_epoch=lease_epoch,
    )
    if claim_status == "unknown":
        return {
            "outcome": "unknown",
            "reconcile_required": True,
            "dispatched_now": False,
            "dispatch": dispatch_row,
        }
    if claim_status == "already_succeeded":
        return {
            "outcome": "already_succeeded",
            "reconcile_required": False,
            "dispatched_now": False,
            "dispatch": dispatch_row,
        }
    if claim_status == "already_failed":
        return {
            "outcome": "already_failed",
            "reconcile_required": False,
            "dispatched_now": False,
            "dispatch": dispatch_row,
        }

    # First dispatch: call send_fn and record its outcome durably.
    res = send_fn()
    outcome = str(res.get("outcome") or "succeeded")
    if outcome not in ("succeeded", "failed", "unknown"):
        outcome = "unknown"
    updated = store_workflows.record_action_dispatch_outcome(
        store,
        org_id,
        action_id,
        status=outcome,
        http_status=res.get("http_status"),
        response_hash=res.get("response_hash"),
        request_not_sent=res.get("request_not_sent", False),
        outcome_detail=res.get("detail"),
        worker_id=worker_id,
        lease_epoch=lease_epoch,
    )
    return {
        **res,
        "outcome": outcome,
        "reconcile_required": outcome == "unknown",
        "dispatched_now": True,
        "dispatch": updated,
    }


# ---------- WorkflowHandle adapters ----------


class LocalWorkflowHandle:
    """Handle returned in non-DBOS (MemoryStore) mode with both `.result()` and `.get_result()`."""

    def __init__(self, workflow_id: str, future: Future):
        self.workflow_id = workflow_id
        self._future = future

    def get_result(self, timeout: float | None = None) -> Any:
        return self._future.result(timeout=timeout)

    def result(self, timeout: float | None = None) -> Any:
        return self._future.result(timeout=timeout)


class DBOSHandleAdapter:
    """Wraps a DBOS WorkflowHandle so callers can use either `.get_result()` or `.result()`."""

    def __init__(self, handle):
        self._handle = handle
        self.workflow_id = handle.workflow_id

    def get_result(self) -> Any:
        return self._handle.get_result()

    def result(self) -> Any:
        return self._handle.get_result()


# ---------- DBOS-decorated workflows & steps ----------


@DBOS.step()
def dbos_run_agent_turn_step(
    runtime_id: str,
    org_id: str,
    investigation_id: str,
    cid: str,
    turn: str,
    call_id: str,
    workflow_id: str,
    lease_epoch: int | None,
    command: dict | None = None,
) -> dict:
    runtime = get_runtime(runtime_id)
    return runtime._execute_registered_turn(
        org_id=org_id,
        investigation_id=investigation_id,
        cid=cid,
        turn=turn,
        call_id=call_id,
        workflow_id=workflow_id,
        lease_epoch=lease_epoch,
        command=command,
    )


@DBOS.workflow()
def agent_turn_workflow(
    runtime_id: str,
    org_id: str,
    investigation_id: str,
    cid: str,
    turn: str,
    call_id: str,
    command: dict | None = None,
) -> dict:
    runtime = get_runtime(runtime_id)
    wf_id = DBOS.workflow_id or f"turn-{call_id}"
    from .store import investigations as store_investigations
    if (
        investigation_id
        and turn != "ask"
        and store_investigations.is_stop_requested(runtime.store, org_id, investigation_id)
    ):
        return {"type": "cinipal_result", "ok": False, "error": "stopped", "stopped": True}
    lease = runtime.require_lease(org_id, investigation_id, workflow_id=wf_id)
    lease_epoch = lease["lease_epoch"] if lease else None
    try:
        return dbos_run_agent_turn_step(
            runtime_id, org_id, investigation_id, cid, turn, call_id, wf_id, lease_epoch, command,
        )
    finally:
        if lease is not None:
            runtime.release_lease(org_id, investigation_id, lease_epoch=lease["lease_epoch"])


@DBOS.step()
def save_web_followup(runtime_id, org_id, followup_id, session_row_id, result):
    from .store import revisions, sessions

    store = get_runtime(runtime_id).store
    body = result.get("result") or {}
    answer = body.get("answer") if isinstance(body, dict) else None
    if answer:
        revisions.set_followup_answer(store, org_id, followup_id, str(answer))
    else:
        revisions.fail_followup(store, org_id, followup_id)
    if session_row_id:
        current = sessions.get_session(store, org_id, session_row_id)
        if current and current["status"] == "follow_up_running":
            sessions.transition_session(store, org_id, session_row_id, "idle")


@DBOS.workflow()
def web_followup_workflow(runtime_id, org_id, investigation_id, cid, followup_id, session_row_id, command):
    from .store import revisions

    if revisions.followup_was_cancelled(get_runtime(runtime_id).store, org_id, followup_id):
        save_web_followup(runtime_id, org_id, followup_id, session_row_id, {"ok": False})
        return {"ok": False, "stopped": True}
    try:
        result = agent_turn_workflow(runtime_id, org_id, investigation_id, cid, "ask", followup_id, command)
    except Exception:
        save_web_followup(runtime_id, org_id, followup_id, session_row_id, {"ok": False})
        raise
    save_web_followup(runtime_id, org_id, followup_id, session_row_id, result)
    return result


@DBOS.step()
def dbos_investigate_agent_step(
    runtime_id: str,
    org_id: str,
    investigation_id: str,
    cid: str,
    channel_name: str,
    alert_text: str,
    status_ts: str,
    workflow_id: str,
    lease_epoch: int | None,
    alert_route: dict | None = None,
) -> dict:
    runtime = get_runtime(runtime_id)
    return runtime._step_investigate_agent(
        org_id=org_id,
        investigation_id=investigation_id,
        cid=cid,
        channel_name=channel_name,
        alert_text=alert_text,
        status_ts=status_ts,
        workflow_id=workflow_id,
        lease_epoch=lease_epoch,
        alert_route=alert_route,
    )


@DBOS.step()
def dbos_post_root_cause_step(
    runtime_id: str,
    org_id: str,
    investigation_id: str,
    cid: str,
    body: dict,
    session_row_id: str,
    workflow_id: str,
    lease_epoch: int | None,
    turn_id: str | None = None,
) -> dict:
    runtime = get_runtime(runtime_id)
    return runtime._step_post_root_cause(
        org_id=org_id,
        investigation_id=investigation_id,
        cid=cid,
        body=body,
        turn_id=turn_id,
        session_row_id=session_row_id,
        workflow_id=workflow_id,
        lease_epoch=lease_epoch,
    )


@DBOS.step()
def dbos_propose_fix_step(
    runtime_id: str,
    org_id: str,
    investigation_id: str,
    cid: str,
    body: dict,
    status_ts: str,
    rc_info: dict,
    workflow_id: str,
    lease_epoch: int | None,
) -> dict:
    runtime = get_runtime(runtime_id)
    return runtime._step_propose_fix(
        org_id=org_id,
        investigation_id=investigation_id,
        cid=cid,
        body=body,
        status_ts=status_ts,
        rc_info=rc_info,
        workflow_id=workflow_id,
        lease_epoch=lease_epoch,
    )


def _spend_boundary(runtime, org_id, investigation_id, cid, session_row_id):
    from . import messages, spend
    from .store import investigations, sessions

    if investigations.is_stop_requested(runtime.store, org_id, investigation_id):
        return "rejected"
    state, new = spend.review_at_boundary(runtime.store, org_id, investigation_id)
    if state == "ready":
        return state
    row = investigations.get_investigation(runtime.store, org_id, investigation_id) or {}
    session = sessions.get_session(runtime.store, org_id, session_row_id) or {}
    if state == "pending":
        if row.get("status") != "paused_spend" and not investigations.update_investigation(
            runtime.store, org_id, investigation_id, status="paused_spend", expected_active_status="open",
        ):
            return "rejected"
        if session.get("status") == "running":
            sessions.transition_session(runtime.store, org_id, session_row_id, "idle")
        if new:
            runtime.flow.events.add(cid, "spend_review_requested", {}, investigation_id=investigation_id)
            try:
                runtime.flow.post_for_investigation(cid, investigation_id, messages.ask_problem_message(
                    "The run reached its spending limit. An administrator must approve more spend to continue.",
                ))
            except Exception as exc:
                print(f"spend review notification failed: {messages.redact(exc)}", flush=True)
    elif state == "approved" and row.get("status") == "paused_spend":
        if session.get("status") == "idle":
            try:
                sessions.transition_session(runtime.store, org_id, session_row_id, "running")
            except sessions.SessionCapacityError:
                return "pending"
        if not investigations.update_investigation(
            runtime.store, org_id, investigation_id, status="open", expected_active_status="paused_spend",
        ):
            return "rejected"
    elif state == "rejected":
        from .store import investigation_start
        from .store.db import now_utc

        with investigation_start.intake_transaction(runtime.store):
            updated = investigations.update_investigation(
                runtime.store, org_id, investigation_id, status="stopped", closed_at=now_utc(),
                expected_active_status=row.get("status") if row.get("status") in ("open", "paused_spend") else "paused_spend",
            )
            if updated:
                investigations.set_stop_requested(runtime.store, org_id, investigation_id, requested=True, actor_id="spend_review")
                if session.get("status") in ("running", "idle", "follow_up_running"):
                    sessions.transition_session(runtime.store, org_id, session_row_id, "cancelled")
    return state


@DBOS.step()
def dbos_spend_boundary(runtime_id, org_id, investigation_id, cid, session_row_id):
    return _spend_boundary(get_runtime(runtime_id), org_id, investigation_id, cid, session_row_id)


def _await_spend_review(runtime, org_id, investigation_id, workflow_id, lease, *, check, wait):
    state = check()
    if state != "pending":
        return state, lease
    if lease is not None:
        runtime.release_lease(org_id, investigation_id, lease_epoch=lease["lease_epoch"])
    lease = None
    while state == "pending":
        wait(10)
        state = check()
    if state != "rejected":
        while (lease := runtime.acquire_lease(org_id, investigation_id, workflow_id=workflow_id)) is None:
            wait(1)
    return state, lease


@DBOS.workflow()
def investigate_workflow(
    runtime_id: str,
    org_id: str,
    investigation_id: str,
    cid: str,
    channel_name: str,
    alert_text: str,
    status_ts: str,
    session_row_id: str,
    alert_route: dict | None = None,
) -> dict:
    runtime = get_runtime(runtime_id)
    wf_id = DBOS.workflow_id or f"investigate-{investigation_id}"
    from .store import investigations as store_investigations
    if store_investigations.is_stop_requested(runtime.store, org_id, investigation_id):
        return {"ok": False, "error": "stopped", "stopped": True}
    lease = runtime.require_lease(org_id, investigation_id, workflow_id=wf_id)
    lease_epoch = lease["lease_epoch"] if lease else None
    try:
        with workflow_partition_context(investigation_id):
            spend_state, lease = _await_spend_review(
                runtime, org_id, investigation_id, wf_id, lease,
                check=lambda: dbos_spend_boundary(runtime_id, org_id, investigation_id, cid, session_row_id), wait=DBOS.sleep,
            )
            if spend_state == "rejected":
                return {"ok": False, "stopped": True, "error": "spend rejected"}
            lease_epoch = lease["lease_epoch"] if lease else None
            inv_res = dbos_investigate_agent_step(
                runtime_id, org_id, investigation_id, cid, channel_name, alert_text, status_ts, wf_id, lease_epoch,
                alert_route,
            )
            if not inv_res.get("ok") or inv_res.get("triage_only"):
                return inv_res
            spend_state, lease = _await_spend_review(
                runtime, org_id, investigation_id, wf_id, lease,
                check=lambda: dbos_spend_boundary(runtime_id, org_id, investigation_id, cid, session_row_id), wait=DBOS.sleep,
            )
            if spend_state == "rejected":
                return {"ok": False, "stopped": True, "error": "spend rejected"}
            lease_epoch = lease["lease_epoch"] if lease else None
            body = inv_res.get("body") or {}
            rc_info = dbos_post_root_cause_step(
                runtime_id, org_id, investigation_id, cid, body, session_row_id, wf_id, lease_epoch,
                inv_res.get("turn_id"),
            )
            if not rc_info.get("ok"):
                return {"ok": False, "root_cause": rc_info}
            prop_info = dbos_propose_fix_step(
                runtime_id, org_id, investigation_id, cid, rc_info.get("body") or body, status_ts,
                {**rc_info, "turn_id": inv_res.get("turn_id")}, wf_id, lease_epoch,
            )
            return {"ok": bool(prop_info.get("ok")), "root_cause": rc_info, "proposal": prop_info}
    finally:
        if lease is not None:
            runtime.release_lease(org_id, investigation_id, lease_epoch=lease["lease_epoch"])


@DBOS.step()
def dbos_ask_agent_step(
    runtime_id: str,
    org_id: str,
    investigation_id: str,
    cid: str,
    event: dict,
    source: str,
    reply_ts: str,
    workflow_id: str,
    lease_epoch: int | None,
) -> dict:
    runtime = get_runtime(runtime_id)
    return runtime._step_ask_agent(
        org_id=org_id,
        investigation_id=investigation_id,
        cid=cid,
        event=event,
        source=source,
        reply_ts=reply_ts,
        workflow_id=workflow_id,
        lease_epoch=lease_epoch,
    )


@DBOS.workflow()
def ask_workflow(
    runtime_id: str,
    org_id: str,
    investigation_id: str,
    cid: str,
    event: dict,
    source: str,
    reply_ts: str,
) -> dict:
    runtime = get_runtime(runtime_id)
    wf_id = DBOS.workflow_id or f"ask-{cid}-{event.get('ts', '')}"
    lease = runtime.require_lease(org_id, investigation_id, workflow_id=wf_id)
    lease_epoch = lease["lease_epoch"] if lease else None
    try:
        return dbos_ask_agent_step(
            runtime_id, org_id, investigation_id, cid, event, source, reply_ts, wf_id, lease_epoch
        )
    finally:
        if lease is not None:
            runtime.release_lease(org_id, investigation_id, lease_epoch=lease["lease_epoch"])


@DBOS.step()
def dbos_subagent_step(
    runtime_id: str,
    org_id: str,
    investigation_id: str,
    step_name: str,
    payload: dict,
    workflow_id: str,
) -> dict:
    runtime = get_runtime(runtime_id)
    return runtime._step_subagent(
        org_id=org_id,
        investigation_id=investigation_id,
        step_name=step_name,
        payload=payload,
        workflow_id=workflow_id,
    )


@DBOS.workflow()
def subagent_workflow(
    runtime_id: str,
    org_id: str,
    investigation_id: str,
    step_name: str,
    payload: dict,
) -> dict:
    wf_id = DBOS.workflow_id or f"subagent-{investigation_id}-{step_name}-{uuid.uuid4().hex[:8]}"
    return dbos_subagent_step(runtime_id, org_id, investigation_id, step_name, payload, wf_id)


# ---------- WorkflowRuntime ----------


class WorkflowRuntime:
    """Durable workflow runtime bound to a Flow instance and state store.

    In Postgres + DBOS mode, submits all workflows onto `INVESTIGATION_QUEUE` (partitioned
    by `investigation_id`, `partition_concurrency=1`) or `SUBAGENT_QUEUE` (parallel lane).
    In MemoryStore unit tests (when DBOS is not launched), runs the identical durable step
    ledger, lease fencing, and D18 dispatch logic on per-investigation serialized executors.
    """

    def __init__(
        self,
        store,
        org_id: str = DEFAULT_ORG_ID,
        *,
        flow=None,
        worker_id: str | None = None,
        use_dbos: bool | None = None,
        lease_ttl_seconds: float = 300.0,
        subagent_handler: Callable[[str, str, dict], dict] | None = None,
    ):
        self.store = store
        self.org_id = org_id
        self.flow = flow
        self.worker_id = worker_id or default_worker_id()
        self.lease_ttl_seconds = lease_ttl_seconds
        self.subagent_handler = subagent_handler
        self.runtime_id = f"rt-{uuid.uuid4().hex[:12]}"
        self._explicit_use_dbos = use_dbos
        self._lock = threading.Lock()
        self._local_queues: dict[str, ThreadPoolExecutor] = {}
        self._local_outstanding: dict[str, int] = {}
        self._queued_futures: dict[str, list[Future]] = {}
        self._subagent_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="subagents")
        register_runtime(self)

    @property
    def use_dbos(self) -> bool:
        if self._explicit_use_dbos is not None:
            return self._explicit_use_dbos and is_dbos_launched()
        return (not self.store.is_memory) and is_dbos_launched()

    def close(self) -> None:
        unregister_runtime(self.runtime_id)
        with self._lock:
            queues = list(self._local_queues.values())
            self._local_queues.clear()
            self._local_outstanding.clear()
        for q in queues:
            q.shutdown(wait=False)
        self._subagent_pool.shutdown(wait=False)

    def _submit_local(self, partition_key: str, fn: Callable[..., Any], *args) -> Future:
        with self._lock:
            q = self._local_queues.get(partition_key)
            if q is None:
                q = self._local_queues[partition_key] = ThreadPoolExecutor(
                    max_workers=1,
                    thread_name_prefix=f"wf-{partition_key[:16]}",
                )
            fut = q.submit(fn, *args)
            self._local_outstanding[partition_key] = self._local_outstanding.get(partition_key, 0) + 1

        def release(_completed: Future) -> None:
            with self._lock:
                if self._local_queues.get(partition_key) is not q:
                    return
                self._local_outstanding[partition_key] -= 1
                if self._local_outstanding[partition_key]:
                    return
                self._local_outstanding.pop(partition_key)
                self._local_queues.pop(partition_key)
            q.shutdown(wait=False)

        fut.add_done_callback(release)
        return fut

    def run_in_lane(self, investigation_id: str, fn: Callable[..., Any], *args) -> Any:
        """Without DBOS: run `fn` after the earlier turns of this investigation, and wait for it."""
        return self._submit_local(investigation_id, fn, *args).result()

    def acquire_lease(
        self, org_id: str, investigation_id: str | None, *, workflow_id: str
    ) -> dict | None:
        if not investigation_id:
            return None
        return store_workflows.acquire_investigation_lease(
            self.store,
            org_id,
            investigation_id,
            worker_id=self.worker_id,
            workflow_id=workflow_id,
            ttl_seconds=self.lease_ttl_seconds,
        )

    def require_lease(self, org_id: str, investigation_id: str | None, *, workflow_id: str) -> dict | None:
        lease = self.acquire_lease(org_id, investigation_id, workflow_id=workflow_id)
        if investigation_id and lease is None:
            raise StaleWorkerError("The investigation is already owned by another workflow")
        return lease

    def release_lease(
        self, org_id: str, investigation_id: str | None, *, lease_epoch: int
    ) -> bool:
        if not investigation_id:
            return False
        return store_workflows.release_investigation_lease(
            self.store,
            org_id,
            investigation_id,
            worker_id=self.worker_id,
            lease_epoch=lease_epoch,
        )

    @contextlib.contextmanager
    def hold_lease(self, org_id: str, investigation_id: str, *, workflow_id: str):
        """Wait for the investigation's lease, then renew it until the block ends. Yields its epoch.

        A dead worker's lease ends at its TTL; a live worker renews, so it is never overtaken."""
        while (lease := self.acquire_lease(org_id, investigation_id, workflow_id=workflow_id)) is None:
            time.sleep(min(1.0, self.lease_ttl_seconds / 5))
        epoch = lease["lease_epoch"]
        stopped = threading.Event()

        def renew() -> None:
            while not stopped.wait(self.lease_ttl_seconds / 3):
                try:
                    renewed = self.acquire_lease(org_id, investigation_id, workflow_id=workflow_id)
                except Exception as e:  # tried again before the TTL ends
                    print(f"lease renewal failed for {investigation_id}: {type(e).__name__}", flush=True)
                    continue
                if renewed is None or renewed["lease_epoch"] != epoch:
                    return  # lost: the next fenced write raises StaleWorkerError

        thread = threading.Thread(target=renew, name="lease-renew", daemon=True)
        thread.start()
        try:
            yield epoch
        finally:
            stopped.set()
            thread.join(timeout=5)
            self.release_lease(org_id, investigation_id, lease_epoch=epoch)

    def next_container(
        self,
        cid: str,
        turn: str,
        *,
        workflow_id: str | None = None,
        attempt: int | None = None,
    ) -> str:
        """Deterministic container name derived from workflow/job ID, step name, and attempt."""
        wf_id = workflow_id or f"{cid}-{uuid.uuid4().hex[:8]}"
        if attempt is None:
            attempt = store_workflows.next_step_attempt(self.store, self.org_id, wf_id, turn)
        return turn_container_name(cid, turn, wf_id, attempt)

    # ---------- Agent turn queue submission (replaces Flow.channel_queue / _run_queued) ----------

    def submit_agent_turn(
        self,
        cid: str,
        turn: str,
        make_input: Callable[[], dict | None],
        on_line: Callable[[dict, str], None],
        *,
        timeout: int | None = None,
        name: str | None = None,
        investigation_id: str | None = None,
        workflow_id: str | None = None,
        deduplication_id: str | None = None,
        channel_partition: bool = False,
        durable_input: dict | None = None,
        input_spec: dict | None = None,
    ) -> LocalWorkflowHandle | DBOSHandleAdapter:
        call_id = uuid.uuid4().hex[:16]
        wf_id = workflow_id or f"turn-{cid}-{turn}-{call_id}"
        partition_key = cid if channel_partition else (investigation_id or cid)

        # If we are already executing inside this investigation's serialized workflow
        # partition, run inline to avoid deadlocking the partition_concurrency=1 lane.
        if _ACTIVE_WORKFLOW_PARTITION.get() == partition_key:
            fut: Future = Future()
            try:
                if self.flow is None:
                    raise RuntimeError("WorkflowRuntime has no Flow bound")
                cname = name or self.next_container(cid, turn, workflow_id=wf_id)
                res = self.flow._execute_turn_once(
                    cid=cid,
                    turn=turn,
                    make_input=make_input,
                    on_line=on_line,
                    timeout=timeout,
                    name=cname,
                    investigation_id=investigation_id,
                    workflow_id=wf_id,
                    worker_id=self.worker_id,
                )
                fut.set_result(res)
            except BaseException as exc:
                fut.set_exception(exc)
            return LocalWorkflowHandle(wf_id, fut)

        with _PENDING_CALLS_LOCK:
            _PENDING_CALLS[call_id] = {
                "make_input": make_input,
                "on_line": on_line,
                "timeout": timeout,
                "name": name,
                "workflow_id": wf_id,
            }

        if self.use_dbos:
            command = None
            if durable_input is not None or input_spec is not None:
                command = {"input": durable_input, "input_spec": input_spec, "timeout": timeout, "name": name}
            with SetWorkflowID(wf_id), SetEnqueueOptions(
                queue_partition_key=partition_key,
                deduplication_id=deduplication_id,
            ):
                handle = get_investigation_queue().enqueue(
                    agent_turn_workflow,
                    self.runtime_id,
                    self.org_id,
                    investigation_id or "",
                    cid,
                    turn,
                    call_id,
                    command,
                )
            return DBOSHandleAdapter(handle)

        fut = self._submit_local(
            partition_key,
            self._run_local_agent_turn,
            self.org_id,
            investigation_id or "",
            cid,
            turn,
            call_id,
            wf_id,
        )
        def forget_call(_completed: Future) -> None:
            with _PENDING_CALLS_LOCK:
                _PENDING_CALLS.pop(call_id, None)

        fut.add_done_callback(forget_call)
        self._track_future(partition_key, fut)
        return LocalWorkflowHandle(wf_id, fut)

    def _track_future(self, partition_key: str, fut: Future) -> None:
        with self._lock:
            self._queued_futures.setdefault(partition_key, []).append(fut)

        def forget(completed: Future) -> None:
            with self._lock:
                futures = self._queued_futures[partition_key]
                futures.remove(completed)
                if not futures:
                    self._queued_futures.pop(partition_key)

        fut.add_done_callback(forget)

    def has_queued(self, partition_key: str) -> bool:
        with self._lock:
            futs = list(self._queued_futures.get(partition_key, []))
        return any(not fut.done() for fut in futs)

    def cancel_queued(self, partition_key: str) -> int:
        """Drop queued turns that have not started. The running turn stays until killed."""
        cancelled = 0
        with self._lock:
            futs = list(self._queued_futures.get(partition_key, []))
        for fut in futs:
            if not fut.running() and fut.cancel():
                cancelled += 1
        return cancelled

    def _run_local_agent_turn(
        self,
        org_id: str,
        investigation_id: str,
        cid: str,
        turn: str,
        call_id: str,
        wf_id: str,
    ) -> dict:
        lease = self.require_lease(org_id, investigation_id or None, workflow_id=wf_id)
        lease_epoch = lease["lease_epoch"] if lease else None
        try:
            return self._execute_registered_turn(
                org_id=org_id,
                investigation_id=investigation_id,
                cid=cid,
                turn=turn,
                call_id=call_id,
                workflow_id=wf_id,
                lease_epoch=lease_epoch,
            )
        finally:
            if lease is not None:
                self.release_lease(org_id, investigation_id or None, lease_epoch=lease["lease_epoch"])

    def _execute_registered_turn(
        self,
        *,
        org_id: str,
        investigation_id: str,
        cid: str,
        turn: str,
        call_id: str,
        workflow_id: str,
        lease_epoch: int | None,
        command: dict | None = None,
    ) -> dict:
        with _PENDING_CALLS_LOCK:
            spec = _PENDING_CALLS.pop(call_id, None)
        if self.flow is None:
            return {"type": "cinipal_result", "ok": False, "error": "WorkflowRuntime has no Flow bound"}
        inv_id = investigation_id or None
        if inv_id:
            from .store import investigations as store_investigations
            if turn != "ask" and store_investigations.is_stop_requested(self.store, org_id, inv_id):
                return {"type": "cinipal_result", "ok": False, "error": "stopped", "stopped": True}

        if inv_id:
            existing = store_workflows.get_completed_step_run(self.store, org_id, workflow_id, turn)
            if existing is not None:
                return existing["result"]

        if spec is None and command is None:
            return {"type": "cinipal_result", "ok": False, "error": f"turn spec missing for {call_id}"}
        if spec is None:
            def restore_input():
                if command.get("input_spec"):
                    return self.flow.restore_agent_input(cid, inv_id, command["input_spec"])
                return command["input"]

            spec = {
                "make_input": restore_input, "on_line": lambda *_: None,
                "timeout": command.get("timeout"), "name": command.get("name"),
            }
        return self.flow._execute_turn_once(
            cid=cid,
            turn=turn,
            make_input=spec["make_input"],
            on_line=spec["on_line"],
            timeout=spec["timeout"],
            name=spec["name"],
            investigation_id=inv_id,
            workflow_id=workflow_id,
            worker_id=self.worker_id,
            lease_epoch=lease_epoch,
        )

    def submit_web_followup(self, investigation_id, cid, followup_id, reserved_session_id, input_obj):
        wf_id = f"followup-{followup_id}"
        with SetWorkflowID(wf_id), SetEnqueueOptions(queue_partition_key=investigation_id):
            handle = get_investigation_queue().enqueue(
                web_followup_workflow, self.runtime_id, self.org_id, investigation_id, cid, followup_id,
                reserved_session_id, {"input": input_obj},
            )
        return DBOSHandleAdapter(handle)

    # ---------- High-level workflow submissions ----------

    def submit_investigate(
        self,
        *,
        investigation_id: str,
        cid: str,
        channel_name: str,
        alert_text: str,
        status_ts: str,
        session_row_id: str,
        workflow_id: str | None = None,
        alert_route: dict | None = None,
    ) -> LocalWorkflowHandle | DBOSHandleAdapter:
        wf_id = workflow_id or f"investigate-{investigation_id}"
        if self.use_dbos:
            with SetWorkflowID(wf_id), SetEnqueueOptions(
                queue_partition_key=investigation_id,
                deduplication_id=wf_id,
            ):
                handle = get_investigation_queue().enqueue(
                    investigate_workflow,
                    self.runtime_id,
                    self.org_id,
                    investigation_id,
                    cid,
                    channel_name,
                    alert_text,
                    status_ts,
                    session_row_id,
                    alert_route,
                )
            return DBOSHandleAdapter(handle)

        fut = self._submit_local(
            investigation_id,
            self._run_local_investigate,
            self.org_id,
            investigation_id,
            cid,
            channel_name,
            alert_text,
            status_ts,
            session_row_id,
            wf_id,
            alert_route,
        )
        self._track_future(investigation_id, fut)
        return LocalWorkflowHandle(wf_id, fut)

    def _run_local_investigate(
        self,
        org_id: str,
        investigation_id: str,
        cid: str,
        channel_name: str,
        alert_text: str,
        status_ts: str,
        session_row_id: str,
        wf_id: str,
        alert_route: dict | None = None,
    ) -> dict:
        from .store import investigations as store_investigations
        if store_investigations.is_stop_requested(self.store, org_id, investigation_id):
            return {"ok": False, "error": "stopped", "stopped": True}
        lease = self.require_lease(org_id, investigation_id, workflow_id=wf_id)
        lease_epoch = lease["lease_epoch"] if lease else None
        try:
            with workflow_partition_context(investigation_id):
                spend_state, lease = _await_spend_review(
                    self, org_id, investigation_id, wf_id, lease,
                    check=lambda: _spend_boundary(self, org_id, investigation_id, cid, session_row_id), wait=time.sleep,
                )
                if spend_state == "rejected":
                    return {"ok": False, "stopped": True, "error": "spend rejected"}
                lease_epoch = lease["lease_epoch"] if lease else None
                inv_res = self._step_investigate_agent(
                    org_id=org_id,
                    investigation_id=investigation_id,
                    cid=cid,
                    channel_name=channel_name,
                    alert_text=alert_text,
                    status_ts=status_ts,
                    workflow_id=wf_id,
                    lease_epoch=lease_epoch,
                    alert_route=alert_route,
                )
                if not inv_res.get("ok") or inv_res.get("triage_only"):
                    return inv_res
                spend_state, lease = _await_spend_review(
                    self, org_id, investigation_id, wf_id, lease,
                    check=lambda: _spend_boundary(self, org_id, investigation_id, cid, session_row_id), wait=time.sleep,
                )
                if spend_state == "rejected":
                    return {"ok": False, "stopped": True, "error": "spend rejected"}
                lease_epoch = lease["lease_epoch"] if lease else None
                body = inv_res.get("body") or {}
                rc_info = self._step_post_root_cause(
                    org_id=org_id,
                    investigation_id=investigation_id,
                    cid=cid,
                    body=body,
                    turn_id=inv_res.get("turn_id"),
                    session_row_id=session_row_id,
                    workflow_id=wf_id,
                    lease_epoch=lease_epoch,
                )
                if not rc_info.get("ok"):
                    return {"ok": False, "root_cause": rc_info}
                prop_info = self._step_propose_fix(
                    org_id=org_id,
                    investigation_id=investigation_id,
                    cid=cid,
                    body=rc_info.get("body") or body,
                    status_ts=status_ts,
                    rc_info={**rc_info, "turn_id": inv_res.get("turn_id")},
                    workflow_id=wf_id,
                    lease_epoch=lease_epoch,
                )
                return {"ok": bool(prop_info.get("ok")), "root_cause": rc_info, "proposal": prop_info}
        finally:
            if lease is not None:
                self.release_lease(org_id, investigation_id, lease_epoch=lease["lease_epoch"])

    def submit_subagent(
        self,
        *,
        investigation_id: str,
        step_name: str,
        payload: dict,
        workflow_id: str | None = None,
    ) -> LocalWorkflowHandle | DBOSHandleAdapter:
        wf_id = workflow_id or f"subagent-{investigation_id}-{step_name}-{uuid.uuid4().hex[:8]}"
        if self.use_dbos:
            with SetWorkflowID(wf_id):
                handle = get_subagent_queue().enqueue(
                    subagent_workflow,
                    self.runtime_id,
                    self.org_id,
                    investigation_id,
                    step_name,
                    payload,
                )
            return DBOSHandleAdapter(handle)

        fut = self._subagent_pool.submit(
            self._step_subagent,
            org_id=self.org_id,
            investigation_id=investigation_id,
            step_name=step_name,
            payload=payload,
            workflow_id=wf_id,
        )
        self._track_future(investigation_id, fut)
        return LocalWorkflowHandle(wf_id, fut)

    # ---------- Concrete step implementations delegating to Flow ----------

    def _step_investigate_agent(
        self,
        *,
        org_id: str,
        investigation_id: str,
        cid: str,
        channel_name: str,
        alert_text: str,
        status_ts: str,
        workflow_id: str,
        lease_epoch: int | None,
        alert_route: dict | None = None,
    ) -> dict:
        if self.flow is None:
            raise RuntimeError("WorkflowRuntime has no Flow bound")
        from . import depth

        mode = depth.resolve_mode((alert_route or {}).get("filter_level"), (alert_route or {}).get("filter_mode"))
        if cid == investigation_id and (alert_route or {}).get("filter_mode"):
            self.flow.record_investigation_depth(investigation_id, mode, escalated=False)
            if depth.starts_with_triage(mode):
                triage_result = run_durable_step(
                    self.store, org_id, investigation_id=investigation_id, workflow_id=workflow_id,
                    step_name="standalone_triage", worker_id=self.worker_id, lease_epoch=lease_epoch,
                    fn=lambda _sr: self.flow.run_standalone_triage(investigation_id, channel_name, alert_text, mode),
                    fail_on_error_result=True,
                )
                if not triage_result.get("ok") or triage_result.get("triage_only"):
                    return triage_result
                self.flow.record_investigation_depth(investigation_id, mode, escalated=True)
        return run_durable_step(
            self.store,
            org_id,
            investigation_id=investigation_id,
            workflow_id=workflow_id,
            step_name="investigate_agent",
            fn=lambda sr: self.flow._run_investigate_step(
                cid, channel_name, alert_text, status_ts, investigation_id, sr, alert_route
            ),
            worker_id=self.worker_id,
            is_safe=True,
            lease_epoch=lease_epoch,
            fail_on_error_result=True,
        )

    def _step_post_root_cause(
        self,
        *,
        org_id: str,
        investigation_id: str,
        cid: str,
        body: dict,
        session_row_id: str,
        workflow_id: str,
        lease_epoch: int | None,
        turn_id: str | None = None,
    ) -> dict:
        if self.flow is None:
            raise RuntimeError("WorkflowRuntime has no Flow bound")
        return run_durable_step(
            self.store,
            org_id,
            investigation_id=investigation_id,
            workflow_id=workflow_id,
            step_name="post_root_cause",
            fn=lambda sr: self._post_root_cause_and_release_session(
                cid, investigation_id, body, session_row_id, sr, turn_id=turn_id
            ),
            fail_on_error_result=True,
            worker_id=self.worker_id,
            is_safe=True,
            lease_epoch=lease_epoch,
        )

    def _post_root_cause_and_release_session(self, cid, investigation_id, body, session_row_id, sr, *, turn_id):
        from .store import sessions

        try:
            return self.flow._run_post_root_cause_step(
                cid, investigation_id, body, session_row_id, sr, turn_id=turn_id,
            )
        finally:
            current = sessions.get_session(self.store, self.org_id, session_row_id)
            if current and current["status"] == "running":
                sessions.transition_session(self.store, self.org_id, session_row_id, "idle")

    def _step_propose_fix(
        self,
        *,
        org_id: str,
        investigation_id: str,
        cid: str,
        body: dict,
        status_ts: str,
        rc_info: dict,
        workflow_id: str,
        lease_epoch: int | None,
    ) -> dict:
        if self.flow is None:
            raise RuntimeError("WorkflowRuntime has no Flow bound")
        result = run_durable_step(
            self.store,
            org_id,
            investigation_id=investigation_id,
            workflow_id=workflow_id,
            step_name="propose_fix",
            fn=lambda sr: self.flow._run_propose_fix_step(
                cid, investigation_id, body, status_ts, rc_info, sr
            ),
            fail_on_error_result=True,
            worker_id=self.worker_id,
            is_safe=True,
            lease_epoch=lease_epoch,
        )
        if result.get("ok"):
            store_investigations.complete_channel_less(self.store, org_id, investigation_id)
        return result

    def _step_ask_agent(
        self,
        *,
        org_id: str,
        investigation_id: str,
        cid: str,
        event: dict,
        source: str,
        reply_ts: str,
        workflow_id: str,
        lease_epoch: int | None,
    ) -> dict:
        if self.flow is None:
            raise RuntimeError("WorkflowRuntime has no Flow bound")
        return run_durable_step(
            self.store,
            org_id,
            investigation_id=investigation_id,
            workflow_id=workflow_id,
            step_name=f"ask_{event.get('ts', '')}",
            fn=lambda sr: {"answered": bool(self.flow._run_ask_step(cid, event, source, reply_ts, sr))},
            worker_id=self.worker_id,
            is_safe=True,
            lease_epoch=lease_epoch,
        )

    def _step_subagent(
        self,
        *,
        org_id: str,
        investigation_id: str,
        step_name: str,
        payload: dict,
        workflow_id: str,
    ) -> dict:
        def _run(_sr: dict) -> dict:
            if self.subagent_handler is not None:
                return self.subagent_handler(investigation_id, step_name, payload)
            return {"ok": True, "step_name": step_name, "payload": payload}

        return run_durable_step(
            self.store,
            org_id,
            investigation_id=investigation_id,
            workflow_id=workflow_id,
            step_name=step_name,
            fn=_run,
            worker_id=self.worker_id,
            is_safe=True,
        )
