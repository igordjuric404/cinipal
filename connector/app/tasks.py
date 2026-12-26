"""M01-04: background tasks that survive a restart, on DBOS (D4, D25).

A task is a row in `tasks`; the row says what the task waits for, and DBOS makes the wait and the
run durable:
- `standby_workflow` parks a `standby` task until its row is due: the fix was approved
  (`verify`), or `wake_at` passed (`judge_timer`). A message only wakes it to look again, so a
  lost or repeated message changes nothing. A `runbook` task waits for a click and has no workflow.
- `run_task_workflow` runs a due task. For a fix it makes the external write.
- `verify_workflow` runs the verify turn and the runbook draft in the investigation's lane.

After a crash DBOS starts these again. Steps that only read run again; a fix that may have been
sent is never sent twice: the task ends `failed` and a person has to look (D18).
"""

from __future__ import annotations

import asyncio
import threading
import traceback
from concurrent.futures import Future
from datetime import datetime, timezone
from typing import Any, Callable

from dbos import DBOS, SetEnqueueOptions, SetWorkflowID

from . import agent
from .paging.decisions import PAGING_CLOSE
from .actions import ActionState
from .messages import redact
from .store import StaleWorkerError
from .store import investigations as store_investigations
from .store import proposals as store_proposals
from .store import tasks as store_tasks
from .workflow import (
    WORKFLOW_VERSION,
    get_investigation_queue,
    get_runtime,
    get_task_queue,
    run_durable_step,
    workflow_partition_context,
)

WAKE_TOPIC = "cinipal_task_wake"
IDLE_WAIT_S = 24 * 3600.0       # a parked task with no wake_at looks at its row at least once a day
JUDGE_RETRY_S = 30.0            # a failed judge reset is tried again after this
ALIVE = frozenset({"PENDING", "ENQUEUED", "DELAYED"})


def _outside_workflow(fn: Callable[[], Any]) -> Any:
    """Run `fn` in a thread of its own: DBOS refuses to start a workflow from inside a step."""
    out: Future = Future()

    def run() -> None:
        try:
            out.set_result(fn())
        except BaseException as e:
            out.set_exception(e)

    threading.Thread(target=run, daemon=True).start()
    return out.result()


def _tasks(runtime_id: str) -> "TaskManager":
    return get_runtime(runtime_id).flow.tasks


# ---------- DBOS workflows and steps ----------


@DBOS.step()
async def look_at_task_step(runtime_id: str, task_id: str) -> dict:
    return await asyncio.to_thread(_tasks(runtime_id).look, task_id)


@DBOS.workflow(max_recovery_attempts=None)
async def standby_workflow(runtime_id: str, task_id: str) -> None:
    """Park one task. Async, so a parked task holds no thread."""
    while True:
        seen = await look_at_task_step(runtime_id, task_id)
        if not seen["parked"]:
            return
        if seen["due"]:
            break
        await DBOS.recv_async(WAKE_TOPIC, timeout_seconds=seen["wait_s"])
    with SetWorkflowID(seen["run_id"] or f"run-{DBOS.workflow_id}"):
        await get_task_queue().enqueue_async(run_task_workflow, runtime_id, task_id)


@DBOS.step()
def execute_fix_step(runtime_id: str, task_id: str, workflow_id: str) -> dict:
    return _tasks(runtime_id).execute_fix(task_id, workflow_id)


@DBOS.step()
def fire_judge_timer_step(runtime_id: str, task_id: str) -> bool:
    return _tasks(runtime_id).fire_judge_timer(task_id)


@DBOS.step()
def execute_alert_poll_step(runtime_id: str, task_id: str) -> dict:
    return _tasks(runtime_id).execute_alert_poll(task_id)


@DBOS.workflow()
def run_task_workflow(runtime_id: str, task_id: str) -> None:
    tasks, wf_id = _tasks(runtime_id), str(DBOS.workflow_id)
    task = tasks.begin(task_id, wf_id)
    if task is None:
        return
    if task["kind"] == "judge_timer":
        while not fire_judge_timer_step(runtime_id, task_id):
            DBOS.sleep(JUDGE_RETRY_S)
        return
    if task["kind"] == "alert_poll":
        outcome = execute_alert_poll_step(runtime_id, task_id)
        if outcome.get("continue"):
            _outside_workflow(lambda: tasks.park_id(task_id))
        return
    exec_info = tasks.run_fix(task, lambda: execute_fix_step(runtime_id, task_id, wf_id))
    if exec_info is not None:
        with SetWorkflowID(verify_workflow_id(task)), SetEnqueueOptions(
            queue_partition_key=task["investigation_id"]
        ):
            get_investigation_queue().enqueue(verify_workflow, runtime_id, task_id, exec_info)


@DBOS.step()
def verify_turn_step(
    runtime_id: str, task_id: str, exec_info: dict, workflow_id: str, lease_epoch: int
) -> dict:
    return _tasks(runtime_id).verify_turn(task_id, exec_info, workflow_id, lease_epoch)


@DBOS.step()
def draft_runbook_step(
    runtime_id: str, task_id: str, exec_info: dict, workflow_id: str, lease_epoch: int
) -> dict:
    return _tasks(runtime_id).draft_runbook(task_id, exec_info, workflow_id, lease_epoch)


@DBOS.workflow()
def verify_workflow(runtime_id: str, task_id: str, exec_info: dict) -> None:
    wf_id = str(DBOS.workflow_id)
    _tasks(runtime_id).run_verify(
        task_id,
        wf_id,
        lambda epoch: verify_turn_step(runtime_id, task_id, exec_info, wf_id, epoch),
        lambda epoch: draft_runbook_step(runtime_id, task_id, exec_info, wf_id, epoch),
    )


def fix_workflow_id(task: dict) -> str:
    return f"fix-{task['payload']['proposal_id']}"


def verify_workflow_id(task: dict) -> str:
    return f"verify-{task['payload']['proposal_id']}"


# ---------- the task manager ----------


class TaskManager:
    """The tasks of one Flow. With DBOS the workflows above run them; without it (unit tests,
    CINIPAL_DISABLE_DBOS=1) the same stages run in the caller's thread."""

    def __init__(self, flow, *, clock: Callable[[], datetime] | None = None):
        self.flow = flow
        self.store = flow.store
        self.org_id = flow.org_id
        self.runtime = flow.workflow
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        # Set by main.py (JudgeButton.on_timer): called with the run id; False means "try again".
        self.on_judge_timer: Callable[[str], bool] | None = None

    @property
    def durable(self) -> bool:
        return self.runtime.use_dbos

    def get(self, task_id: str) -> dict | None:
        return store_tasks.get_task(self.store, self.org_id, task_id)

    def list(self, **filters) -> list[dict]:
        return store_tasks.list_tasks(self.store, self.org_id, **filters)

    def finish(self, task_id: str, state: str, *, error: str | None = None, **payload) -> dict | None:
        return store_tasks.transition_task(
            self.store, self.org_id, task_id, state,
            error=redact(error)[:1000] if error else None, payload=payload,
        )

    # ---------- parking and waking ----------

    def _create(self, kind: str, key: str, cid: str, inv_id: str | None, state: str, payload: dict,
                session_id: str | None = None) -> dict:
        sandbox = store_investigations.get_sandbox(self.store, self.org_id, inv_id) if inv_id else None
        return store_tasks.create_task(
            self.store, self.org_id,
            task_id=store_tasks.task_id_for(self.org_id, kind, key),
            kind=kind, state=state, investigation_id=inv_id,
            sandbox_volume=(sandbox or {}).get("volume_name") or agent.state_volume(cid),
            agent_session_id=session_id or self.flow.sessions.get(cid),
            payload={"channel": cid, **payload},
        )

    def park_fix(self, cid: str, inv_id: str, proposal_id: str) -> dict:
        """A runnable fix was proposed: its verify task waits for the Approve click."""
        task = self._create("verify", proposal_id, cid, inv_id, "standby", {"proposal_id": proposal_id})
        self.park(task)
        return task

    def fix_task(self, proposal_id: str) -> dict | None:
        return self.get(store_tasks.task_id_for(self.org_id, "verify", proposal_id))

    def park(self, task: dict) -> None:
        """Make sure a live workflow waits for this standby task."""
        if self.durable:
            _outside_workflow(lambda: self._park(task))

    def _park(self, task: dict) -> None:
        wf_id = task["workflow_id"] or f"task-{task['id']}"
        status = DBOS.get_workflow_status(wf_id)
        if status is not None:
            if self._alive(wf_id):
                return
            # That one ended or belongs to an older version, and DBOS never reuses an id.
            wf_id = f"task-{task['id']}-{int(self.clock().timestamp() * 1000)}"
        store_tasks.set_workflow(self.store, self.org_id, task["id"], wf_id)
        with SetWorkflowID(wf_id):
            get_task_queue().enqueue(standby_workflow, self.runtime.runtime_id, task["id"])

    def park_id(self, task_id: str) -> None:
        task = self.get(task_id)
        if task and task["state"] == "standby":
            self.park(task)

    def wake(self, task_id: str) -> None:
        """Tell the parked workflow to look at the row again."""
        task = self.get(task_id)
        if not self.durable or not task or not task["workflow_id"]:
            return
        if task["state"] == "standby":
            self.park(task)
            task = self.get(task_id) or task
        try:
            _outside_workflow(lambda: DBOS.send(task["workflow_id"], "wake", topic=WAKE_TOPIC))
        except Exception as e:  # it looks again by itself, at the latest after a restart
            print(f"could not wake task {task_id}: {redact(e)}", flush=True)

    def look(self, task_id: str) -> dict:
        """What the parked workflow needs to know: still parked, due now, or how long to wait."""
        parked = {"parked": True, "due": False, "wait_s": IDLE_WAIT_S, "run_id": None}
        gone = {**parked, "parked": False}
        task = self.get(task_id)
        if not task or task["state"] != "standby":
            return gone
        if task["kind"] == "verify":
            state = self._proposal_state(task)
            if state == ActionState.NEEDS_APPROVAL:
                return parked
            if state == ActionState.RUNNING:
                return {**parked, "due": True, "run_id": fix_workflow_id(task)}
            self._close_undecided(task, state)
            return gone
        wait = (task["wake_at"] - self.clock()).total_seconds() if task["wake_at"] else 0.0
        return {**parked, "due": wait <= 0, "wait_s": max(wait, 0.0)}

    def _proposal_state(self, task: dict) -> str | None:
        row = store_proposals.get_proposal(self.store, self.org_id, task["payload"]["proposal_id"])
        return row["state"] if row else None

    def _close_undecided(self, task: dict, proposal_state: str | None) -> None:
        if proposal_state is None:
            self.finish(task["id"], "failed", error="the fix proposal no longer exists")
        else:
            self.finish(task["id"], "done", outcome=proposal_state)

    def _alive(self, workflow_id: str) -> bool:
        status = DBOS.get_workflow_status(workflow_id)
        return status is not None and status.status in ALIVE and status.app_version in (None, WORKFLOW_VERSION)

    # ---------- decisions ----------

    def approved(self, task: dict) -> None:
        """The proposal is authorized to run in Postgres: run its task now."""
        if self.durable:
            self.wake(task["id"])
        else:
            self.run_local(task["id"])

    def closed(self, proposal_id: str, outcome: str) -> None:
        """The proposal was denied, or its incident ended: nothing will run."""
        task = self.fix_task(proposal_id)
        if task and self.finish(task["id"], "done", outcome=outcome):
            self.wake(task["id"])

    # ---------- running ----------

    def begin(self, task_id: str, workflow_id: str) -> dict | None:
        """Move the task to `running` for this workflow. A workflow that DBOS started again gets
        its task back; any other late caller gets None."""
        task = store_tasks.transition_task(self.store, self.org_id, task_id, "running", workflow_id=workflow_id)
        if task is None:
            task = self.get(task_id)
            if not task or task["workflow_id"] != workflow_id:
                return None
        return task

    def run_local(self, task_id: str) -> None:
        task = self.get(task_id)
        if not task or task["state"] in store_tasks.TERMINAL_STATES:
            return
        if task["kind"] == "alert_poll":
            if self.begin(task_id, f"alert-poll-{task['id']}") is not None:
                self.execute_alert_poll(task_id)
            return
        fix_id, verify_id = fix_workflow_id(task), verify_workflow_id(task)
        if task["workflow_id"] != verify_id and self.begin(task_id, fix_id) is None:
            return
        exec_info = self.run_fix(task, lambda: self.execute_fix(task_id, fix_id))
        if exec_info is None:
            return
        self.runtime.run_in_lane(
            task["investigation_id"],
            self.run_verify, task_id, verify_id,
            lambda epoch: self.verify_turn(task_id, exec_info, verify_id, epoch),
            lambda epoch: self.draft_runbook(task_id, exec_info, verify_id, epoch),
        )

    def run_fix(self, task: dict, execute: Callable[[], dict]) -> dict | None:
        """Send the approved fix. Returns what the verify turn needs, or None when the task ended."""
        try:
            exec_info = execute()
        except Exception as e:
            self._crashed(task, "The approved fix did not finish. Check the service before a retry.", e)
            raise
        if exec_info.get("proceed_verify"):
            return exec_info
        self.finish(task["id"], "failed", error=exec_info.get("error") or "the fix did not run",
                    outcome=exec_info.get("outcome"))
        return None

    def run_verify(
        self, task_id: str, workflow_id: str,
        verify: Callable[[int], dict], draft: Callable[[int], dict],
    ) -> None:
        task = self.get(task_id)
        if task is None:
            return
        inv_id = task["investigation_id"]
        with self.runtime.hold_lease(self.org_id, inv_id, workflow_id=workflow_id) as epoch, \
                workflow_partition_context(inv_id):
            store_tasks.set_workflow(self.store, self.org_id, task_id, workflow_id)
            try:
                res = verify(epoch)
            except StaleWorkerError:
                raise  # another worker has the task now
            except Exception as e:
                self._crashed(task, "The verify turn did not finish.", e)
                raise
            if res.get("ok"):
                self.finish(task_id, "done", outcome="recovered" if res.get("recovered") else "not_recovered")
            else:
                self.finish(task_id, "failed", error="the verify turn failed")
            if res.get("recovered"):
                draft(epoch)

    def _crashed(self, task: dict, what: str, exc: Exception) -> None:
        traceback.print_exception(exc)
        if self.finish(task["id"], "failed", error=str(exc)):
            self.flow.fail(task["payload"]["channel"], what, str(exc))

    # ---------- the steps (each also has a row in step_runs) ----------

    def _step(self, task: dict, workflow_id: str, name: str, fn: Callable[[dict], Any], *,
              is_safe: bool, lease_epoch: int | None = None) -> dict:
        def run(step_run: dict) -> Any:
            if is_safe and step_run["attempt"] > 1:
                agent.remove_volume_agents(task["sandbox_volume"])
            return fn(step_run)

        return run_durable_step(
            self.store, self.org_id,
            investigation_id=task["investigation_id"], workflow_id=workflow_id, step_name=name,
            fn=run, worker_id=self.runtime.worker_id, is_safe=is_safe, lease_epoch=lease_epoch,
        )

    def execute_fix(self, task_id: str, workflow_id: str) -> dict:
        task = self.get(task_id)
        row = store_proposals.get_proposal(self.store, self.org_id, task["payload"]["proposal_id"])
        return self._step(task, workflow_id, "execute_fix",
                          lambda sr: self.flow.run_execute_fix_step(row, workflow_id, sr), is_safe=False)

    def verify_turn(self, task_id: str, exec_info: dict, workflow_id: str, lease_epoch: int) -> dict:
        task = self.get(task_id)
        return self._step(task, workflow_id, "verify",
                          lambda sr: self.flow.run_verify_step(task, exec_info, workflow_id, sr),
                          is_safe=True, lease_epoch=lease_epoch)

    def draft_runbook(self, task_id: str, exec_info: dict, workflow_id: str, lease_epoch: int) -> dict:
        task = self.get(task_id)

        def draft(_step_run: dict) -> dict:
            proposal_id = task["payload"]["proposal_id"]
            self.flow.runbooks.draft(task["payload"]["channel"], exec_info["fix"], exec_info["user_id"],
                                     draft_key=proposal_id, workflow_id=workflow_id, investigation_id=task["investigation_id"])
            self.flow.after_fix_verified(task["payload"]["channel"])
            return {"ok": True}

        return self._step(task, workflow_id, "draft_runbook", draft, is_safe=True, lease_epoch=lease_epoch)

    def execute_alert_poll(self, task_id: str) -> dict:
        """Run one pulled-alert poll, then atomically return its recurring task to standby."""
        task = self.get(task_id)
        if task is None:
            return {"status": "missing", "continue": False}
        service = getattr(self.flow, "alert_polls", None)
        if service is None:
            outcome = {"status": "error", "message": "alert poll service is not configured", "poll_every_s": 300}
        else:
            try:
                outcome = service.execute_task(task)
            except Exception as exc:
                outcome = {"status": "error", "message": str(exc) or exc.__class__.__name__, "poll_every_s": 300}
        connection_id = str((task.get("payload") or {}).get("connection_id") or "")
        connection = None
        if service is not None and connection_id:
            connection = service.alert_store.get_connection(self.org_id, connection_id)
        should_continue = connection is not None and connection.disabled_at is None
        outcome["continue"] = bool(should_continue)
        if should_continue:
            try:
                every_s = max(1, int(outcome.get("poll_every_s") or connection.poll_every_s or 300))
            except (TypeError, ValueError):
                every_s = int(connection.poll_every_s or 300)
            wake_at = self.clock().timestamp() + every_s
            store_tasks.reschedule_open_task(
                self.store,
                self.org_id,
                task_id,
                wake_at=datetime.fromtimestamp(wake_at, timezone.utc),
                payload={"last_poll": outcome},
            )
        else:
            self.finish(task_id, "done", outcome=outcome.get("status") or "disabled")
        return outcome

    def fire_judge_timer(self, task_id: str) -> bool:
        task = self.get(task_id)
        run = (task or {}).get("payload", {}).get("run")
        if not run or task["state"] in store_tasks.TERMINAL_STATES:
            return True
        if self.on_judge_timer is None:
            return False
        try:
            return self.on_judge_timer(run["id"])
        except Exception as e:
            print(f"judge timer {task_id} failed: {redact(e)}", flush=True)
            return False

    # ---------- runbook drafts ----------

    def start_runbook(self, cid: str, draft_id: str, workflow_id: str | None = None, *,
                      state: str = "running", session_id: str | None = None) -> dict:
        inv_id = self.flow.investigations.get((cid, ""))
        task = self._create("runbook", draft_id, cid, inv_id, state, {"draft_id": draft_id}, session_id)
        if workflow_id:
            store_tasks.set_workflow(self.store, self.org_id, task["id"], workflow_id)
        return task

    def move_runbook(self, draft_id: str, state: str, *, error: str | None = None, **payload) -> None:
        self.finish(store_tasks.task_id_for(self.org_id, "runbook", draft_id), state, error=error, **payload)

    # ---------- after a restart ----------

    def resume(self) -> None:
        """Pick up every open task. Called once at start, after DBOS runs and the judge is set."""
        self.flow.expire_approvals()
        for row in store_proposals.list_proposals(self.store, self.org_id, state=ActionState.RUNNING):
            if row["action"] == PAGING_CLOSE:
                try:
                    self.flow.finish_paging_approval(row, row["decided_by"] or "", recover=True)
                except Exception as exc:
                    print(f"could not reconcile paging approval {row['id']}: {redact(exc)}", flush=True)
                continue
            if self.fix_task(row["id"]) is None:
                self.flow.reconcile_interrupted_fix(row["id"], f"fix-{row['id']}")
        for row in store_proposals.list_proposals(self.store, self.org_id, state=ActionState.NEEDS_APPROVAL):
            if row["action"] == PAGING_CLOSE:
                continue
            if self.fix_task(row["id"]) is None:  # proposed before this version
                self.park_fix(row["slack_channel_id"], row["investigation_id"], row["id"])
        for task in self.list(states=store_tasks.OPEN_STATES):
            try:
                self._resume_one(task)
            except Exception as e:
                print(f"could not resume task {task['id']}: {redact(e)}", flush=True)

    def _resume_one(self, task: dict) -> None:
        if task["kind"] == "runbook":
            return self._resume_runbook(task)
        if self.durable:
            if task["state"] == "standby":
                self.park(task)
            elif self._run_is_alive(task):
                pass  # DBOS runs it again from its last finished step
            elif task["kind"] in ("judge_timer", "alert_poll"):  # these reads are safe to repeat
                store_tasks.transition_task(self.store, self.org_id, task["id"], "standby")
                self.park_id(task["id"])
            else:
                self._lost(task)
        elif task["kind"] == "verify":
            state = self._proposal_state(task)
            if task["state"] == "running" or state == ActionState.RUNNING:
                threading.Thread(target=self.run_local, args=(task["id"],), daemon=True).start()
            elif state != ActionState.NEEDS_APPROVAL:
                self._close_undecided(task, state)
        elif task["kind"] == "alert_poll" and task["state"] == "running":
            store_tasks.transition_task(self.store, self.org_id, task["id"], "standby")
        # Without DBOS, the judge watchdog reads the timer itself.

    def _run_is_alive(self, task: dict) -> bool:
        ids = {task["workflow_id"]}
        if task["kind"] == "verify":
            ids |= {fix_workflow_id(task), verify_workflow_id(task)}
        return any(self._alive(i) for i in ids if i)

    def _lost(self, task: dict) -> None:
        if task["kind"] == "verify":
            outcome = self.flow.reconcile_interrupted_fix(task["payload"]["proposal_id"], fix_workflow_id(task))
            if outcome is not None:
                error = "reconcile_required" if outcome in ("unknown", "partially_applied") else "verification interrupted"
                self.finish(task["id"], "failed", error=error, outcome=outcome)
                return
        if self.finish(task["id"], "failed", error="the worker stopped and the run cannot be resumed"):
            self.flow.fail(
                task["payload"]["channel"],
                "The approved fix was interrupted by a restart, and I cannot tell how far it got. "
                "Check the service before a retry.",
                "reconcile_required",
            )

    def _resume_runbook(self, task: dict) -> None:
        draft_id = task["payload"]["draft_id"]
        draft = self.flow.runbooks.store.get(draft_id)
        state = (draft or {}).get("state")
        if state == "open":
            if task["state"] == "running":
                self.move_runbook(draft_id, "standby")
        elif state == "saving":  # the save may or may not have reached the knowledge base
            self.move_runbook(draft_id, "failed", error="the save was interrupted by a restart")
            self.flow.runbooks.save_interrupted(draft)
        elif state is not None:
            self.move_runbook(draft_id, "done", outcome=state)
        elif not self.durable or not task["workflow_id"] or not self._alive(task["workflow_id"]):
            self.move_runbook(draft_id, "failed", error="the draft was interrupted by a restart")
