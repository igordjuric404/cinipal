"""Unit tests for M01-04: background tasks that survive a connector restart."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest

from connector.app import flow as flow_mod
from connector.app import judge as judge_mod
from connector.app import kb
from connector.app.actions import ActionState, transition
from connector.app.eventlog import EventLog
from connector.app.flow import Flow
from connector.app.store import (
    DEFAULT_ORG_ID,
    MemoryDatabase,
    MemoryStore,
    events as store_events,
    investigations as store_investigations,
    proposals as store_proposals,
    tasks as store_tasks,
)
from connector.app.workflow import WorkflowRuntime
from conftest import enable_fix_writes

pytestmark = pytest.mark.usefixtures("approvers")

ORG = DEFAULT_ORG_ID
CID = "CTASK1"
SESSION = "11111111-2222-3333-4444-555555555555"
VOLUME = "cinipal-agent-state-CTASK1"
PROPOSAL = "prop-task-1"


class WorkerDied(BaseException):
    """Not an Exception, like a killed process: no error handler of the product runs."""


class Response:
    status, body = 200, b'{"result":"applied"}'


class Connector:
    """One connector process on a shared database."""

    def __init__(self, db: MemoryDatabase, tmp_path, worker_id: str = "w1", lease_ttl: float = 300.0):
        self.store = MemoryStore(db)
        self.slack = MagicMock()
        self.slack.chat_postMessage.side_effect = lambda **kw: {"ts": f"9.{self.slack.chat_postMessage.call_count}"}
        self.slack.users_info.return_value = {"user": {"is_bot": False, "real_name": "Alice"}}
        self.log = EventLog(str(tmp_path / "none.jsonl"), store=self.store)
        self.flow = Flow(self.slack, "UBOT", "BBOT", self.log, store=self.store)
        self.flow._wait_for_alert_stopped = MagicMock(return_value=True)
        self.flow.workflow.worker_id = worker_id
        self.flow.workflow.lease_ttl_seconds = lease_ttl
        self.flow.outbound = MagicMock()
        self.flow.outbound.request.return_value = Response()
        self.turns: list[tuple[str, dict]] = []

    def turn(self, cid, turn, input_obj, on_line, name, timeout, **kw):
        self.turns.append((turn, {**input_obj, "name": name, **kw}))
        result = {"recovered": turn == "verify", "summary": "ok"} if turn == "verify" else {
            "runbook_id": "stale-prices", "draft": "# Stale prices\n\nRebuild the cache.", "kind": "new"}
        return {"ok": True, "session_id": input_obj["session_id"], "result": result}

    def approve(self, approve: bool = True):
        with patch.object(flow_mod, "run_turn", self.turn):
            self.flow.on_click({"actions": [{"value": PROPOSAL}], "user": {"id": "U1"}}, approve)

    def resume(self):
        with patch.object(flow_mod, "run_turn", self.turn):
            self.flow.tasks.resume()
            deadline = time.time() + 10
            while time.time() < deadline and self.flow.tasks.list(states=("running",)):
                time.sleep(0.02)
            time.sleep(0.05)

    def task(self, kind: str = "verify") -> dict:
        (task,) = self.flow.tasks.list(kind=kind)
        return task

    def texts(self) -> str:
        return json.dumps([c.kwargs for c in self.slack.chat_postMessage.call_args_list], default=str)


@pytest.fixture
def db():
    return MemoryDatabase()


@pytest.fixture
def parked(db, tmp_path, monkeypatch):
    """A connector that proposed a fix; its verify task is in standby."""
    monkeypatch.setattr(kb, "KB_DIR", str(tmp_path / "kb"))
    first = Connector(db, tmp_path)
    enable_fix_writes(first.store)
    inv_id = first.flow.ensure_investigation(CID)
    store_investigations.assign_sandbox(first.store, ORG, inv_id, VOLUME)
    first.flow.sessions[CID] = SESSION
    store_proposals.create_proposal(
        first.store, ORG, proposal_id=PROPOSAL, investigation_id=inv_id, slack_channel_id=CID,
        slack_ts="1.1", action="rebuild_price_cache", target="orders-sync", params={},
    )
    first.flow.tasks.park_fix(CID, inv_id, PROPOSAL)
    return first


# ---------- the state machine ----------


@pytest.mark.parametrize("start,to,allowed", [
    ("queued", "running", True), ("queued", "standby", True), ("queued", "done", False),
    ("standby", "running", True), ("standby", "done", True), ("standby", "standby", False),
    ("running", "standby", True), ("running", "done", True), ("running", "failed", True),
    ("running", "running", False),
    ("done", "running", False), ("failed", "running", False), ("failed", "standby", False),
])
def test_task_transitions(start, to, allowed):
    store = MemoryStore()
    task = store_tasks.create_task(store, ORG, task_id="t1", kind="verify", state=start)
    moved = store_tasks.transition_task(store, ORG, task["id"], to)
    assert (moved is not None) == allowed
    assert store_tasks.get_task(store, ORG, "t1")["state"] == (to if allowed else start)


def test_create_task_twice_keeps_the_first_and_orgs_are_separate():
    store = MemoryStore()
    store_tasks.create_task(store, ORG, task_id="t1", kind="verify", state="standby")
    assert store_tasks.create_task(store, ORG, task_id="t1", kind="verify", state="queued")["state"] == "standby"
    assert store_tasks.get_task(store, "other-org", "t1") is None
    assert store_tasks.transition_task(store, "other-org", "t1", "running") is None


# ---------- standby, restart, resume ----------


def test_standby_task_is_restored_with_its_volume_and_session(parked, db, tmp_path):
    restarted = Connector(db, tmp_path)
    task = restarted.task()
    assert (task["state"], task["sandbox_volume"], task["agent_session_id"]) == ("standby", VOLUME, SESSION)
    assert task["memory_ref"] == f"ledger_entries:{task['investigation_id']}"


def test_approve_after_a_restart_resumes_the_same_session_and_volume(parked, db, tmp_path):
    restarted = Connector(db, tmp_path)
    restarted.approve()

    turn, sent = restarted.turns[0]
    assert (turn, sent["session_id"]) == ("verify", SESSION)
    assert sent["name"].startswith(f"cinipal-agent-{CID}-verify-")
    (resumed,) = store_events.list_events(restarted.store, ORG, incident_id=CID, event_type="agent_resumed")
    assert resumed["data"]["session_id"] == SESSION
    assert restarted.task()["state"] == "done"
    # The end of a task does not touch its sandbox.
    assert store_investigations.get_sandbox(restarted.store, ORG, restarted.task()["investigation_id"])["volume_name"] == VOLUME
    # A second click runs nothing.
    restarted.approve()
    assert restarted.flow.outbound.request.call_count == 1


def test_turn_runs_on_the_volume_of_the_sandbox_row(parked, db, tmp_path):
    store_investigations.assign_sandbox(parked.store, ORG, parked.task()["investigation_id"], "another-volume")
    parked.approve()
    assert parked.turns[0][1]["volume"] == "another-volume"


def test_approval_saved_but_not_run_is_picked_up_at_start(parked, db, tmp_path):
    row = store_proposals.get_proposal(parked.store, ORG, PROPOSAL)
    assert transition(parked.store, row, ActionState.RUNNING, "U1", "approved")
    restarted = Connector(db, tmp_path)
    restarted.resume()
    deadline = time.time() + 5
    while restarted.task()["state"] != "done" and time.time() < deadline:
        time.sleep(0.02)
    assert restarted.task()["state"] == "done"
    assert restarted.flow.outbound.request.call_args.kwargs["headers"]["X-Approved-By"] == "U1"


def test_pending_proposal_of_an_older_version_gets_a_task(parked, db, tmp_path):
    db.tasks.clear()
    restarted = Connector(db, tmp_path)
    restarted.resume()
    assert restarted.task()["state"] == "standby"


@pytest.mark.parametrize("close,outcome", [
    (lambda c: c.approve(False), "rejected"), (lambda c: c.flow.on_judge_end(CID, True), "expired")])
def test_a_proposal_that_will_not_run_ends_its_task(parked, close, outcome):
    close(parked)
    assert (parked.task()["state"], parked.task()["payload"]["outcome"]) == ("done", outcome)
    assert parked.turns == []


def test_a_new_agent_session_reaches_the_parked_task(parked):
    parked.flow._remember_session(CID, parked.task()["investigation_id"], "new-session")
    assert parked.task()["agent_session_id"] == "new-session"


# ---------- a worker that dies ----------


def test_second_worker_finishes_a_dead_workers_verify_turn_once(parked, db, tmp_path):
    first = Connector(db, tmp_path, "w1", lease_ttl=0.6)
    with patch.object(first, "turn", side_effect=WorkerDied), \
            patch.object(WorkflowRuntime, "release_lease"), pytest.raises(WorkerDied):
        first.approve()
    assert first.task()["state"] == "running"
    assert first.flow.outbound.request.call_count == 1

    second = Connector(db, tmp_path, "w2", lease_ttl=0.6)
    with patch("connector.app.agent.remove_volume_agents") as cleanup:
        second.resume()
    assert second.task()["state"] == "done"
    assert [t for t, _ in second.turns].count("verify") == 1
    cleanup.assert_any_call(VOLUME)  # the dead worker's container may still use the sandbox
    second.flow.outbound.request.assert_not_called()

    third = Connector(db, tmp_path, "w3")
    third.resume()
    assert third.turns == []


def test_fix_that_may_have_been_sent_is_not_sent_again(parked, db, tmp_path):
    parked.flow.outbound.request.side_effect = WorkerDied
    with pytest.raises(WorkerDied):
        parked.approve()

    second = Connector(db, tmp_path, "w2")
    second.resume()
    task = second.task()
    assert (task["state"], task["error"], task["payload"]["outcome"]) == ("failed", "reconcile_required", "unknown")
    second.flow.outbound.request.assert_not_called()
    assert second.turns == []
    assert "Do not retry automatically" in second.texts()


def test_fix_with_a_recorded_success_goes_on_to_verify(parked, db, tmp_path):
    real_append = store_events.append_event

    def fail_on_executed(*args, **kw):
        if kw["type_"] == "fix_executed":
            raise WorkerDied
        return real_append(*args, **kw)

    with patch.object(store_events, "append_event", side_effect=fail_on_executed), pytest.raises(WorkerDied):
        parked.approve()  # worker dies right when logging fix_executed after recording success

    second = Connector(db, tmp_path, "w2")
    second.resume()
    assert second.task()["state"] == "done"
    second.flow.outbound.request.assert_not_called()
    executed = store_events.list_events(second.store, ORG, incident_id=CID, event_type="fix_executed")
    assert [e["data"]["http_status"] for e in executed] == [200]


def test_a_live_workers_lease_is_renewed_and_a_dead_ones_expires(parked, db):
    inv_id = parked.task()["investigation_id"]
    alive = WorkflowRuntime(MemoryStore(db), ORG, worker_id="alive", lease_ttl_seconds=0.3)
    other = WorkflowRuntime(MemoryStore(db), ORG, worker_id="other", lease_ttl_seconds=0.3)
    with alive.hold_lease(ORG, inv_id, workflow_id="wf"):
        time.sleep(0.7)
        assert other.acquire_lease(ORG, inv_id, workflow_id="wf") is None
    assert other.acquire_lease(ORG, inv_id, workflow_id="wf") is not None  # "other" now dies
    started = time.monotonic()
    with alive.hold_lease(ORG, inv_id, workflow_id="wf") as epoch:
        assert epoch == 3
    assert time.monotonic() - started >= 0.2


# ---------- timers ----------


def test_wake_at_with_a_fake_clock(parked):
    now = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)
    tasks = parked.flow.tasks
    tasks.clock = lambda: now
    store_tasks.create_task(parked.store, ORG, task_id="j", kind="judge_timer", state="standby",
                            wake_at=now + timedelta(seconds=90))
    assert (tasks.look("j")["due"], tasks.look("j")["wait_s"]) == (False, 90.0)
    now += timedelta(seconds=90)
    assert tasks.look("j")["due"] is True
    now += timedelta(days=2)  # the connector was down for two days
    assert (tasks.look("j")["due"], tasks.look("j")["wait_s"]) == (True, 0.0)
    store_tasks.transition_task(parked.store, ORG, "j", "done")
    assert tasks.look("j")["parked"] is False


def make_judge(c: Connector, tmp_path, now: float, status: int = 200) -> judge_mod.JudgeButton:
    button = judge_mod.JudgeButton(
        c.slack, "UBOT", "BBOT", c.log, settings={"cooldown_s": 180, "hang_s": 600, "daily_cap": 30},
        state_path=str(tmp_path / "judge-state.json"), post=MagicMock(return_value=status),
        clock=lambda: now, on_end=MagicMock(), fault_count=lambda url: 1, tasks=c.flow.tasks)
    c.flow.tasks.on_judge_timer = button.on_timer
    return button


def press(button) -> None:
    button.on_press({"user": {"id": "U1"}, "container": {"channel_id": "CHUB", "message_ts": "1.0"}})


def test_judge_timer_due_while_the_connector_was_down_fires_after_the_restart(db, tmp_path):
    c = Connector(db, tmp_path)
    press(make_judge(c, tmp_path, 1000.0))
    task = c.task("judge_timer")
    assert (task["state"], task["wake_at"].timestamp()) == ("standby", 1600.0)

    restarted = Connector(db, tmp_path)
    failing = make_judge(restarted, tmp_path, 5000.0, status=500)
    assert restarted.flow.tasks.look(task["id"])["due"] is True
    assert restarted.flow.tasks.fire_judge_timer(task["id"]) is False  # tried again
    assert failing.snapshot()["running"]

    button = make_judge(restarted, tmp_path, 5030.0)
    assert restarted.flow.tasks.fire_judge_timer(task["id"]) is True
    button.post.assert_called_once()
    assert restarted.task("judge_timer")["state"] == "done"
    assert restarted.flow.tasks.fire_judge_timer(task["id"]) is True
    button.post.assert_called_once()


def test_judge_watchdog_fires_the_timer_without_dbos(db, tmp_path):
    c = Connector(db, tmp_path)
    press(make_judge(c, tmp_path, 1000.0))
    button = make_judge(Connector(db, tmp_path), tmp_path, 1600.0)
    button.tick()
    assert button.snapshot()["running"] is None


def test_judge_guards_survive_a_restart(db, tmp_path):
    c = Connector(db, tmp_path)
    button = make_judge(c, tmp_path, 1000.0)
    press(button)
    button.finish(button.snapshot()["running"]["id"], "resolved")
    restarted = make_judge(Connector(db, tmp_path), tmp_path, 1010.0)
    assert judge_mod.decide(restarted.snapshot(), 1010.0, restarted.settings) == ("cooldown", 170)
    assert restarted.snapshot()["started_today"] == 1
    store_tasks.reset_judge_state(c.store, ORG)
    assert make_judge(c, tmp_path, 1010.0).snapshot() == judge_mod.empty_state()


def test_running_judge_incident_is_imported_from_the_old_file_once(db, tmp_path):
    path = tmp_path / "judge-state.json"
    run = {"id": "r1", "by": "U1", "started_at": 1000.0, "channel": "C9", "channel_name": "inc-1", "linked_at": 1002.0}
    path.write_text(json.dumps({**judge_mod.empty_state(), "running": run, "started_today": 3, "day": "1970-01-01"}))
    c = Connector(db, tmp_path)
    button = make_judge(c, tmp_path, 1100.0)
    assert (button.snapshot()["running"], button.snapshot()["started_today"]) == (run, 3)
    assert c.task("judge_timer")["wake_at"].timestamp() == 1600.0
    assert "<@U1>" in json.dumps(button.content())
    assert not path.exists()


@pytest.mark.parametrize("content", ["{not json", '{"started_today": -1}', "[]"])
def test_old_judge_file_that_is_not_valid_starts_with_a_cooldown(db, tmp_path, content):
    (tmp_path / "judge-state.json").write_text(content)
    button = make_judge(Connector(db, tmp_path), tmp_path, 1000.0)
    assert judge_mod.decide(button.snapshot(), 1000.0, button.settings)[0] == "cooldown"
    again = make_judge(Connector(db, tmp_path), tmp_path, 1010.0)  # the restart keeps the cooldown
    assert again.snapshot()["last_ended_at"] == 1000.0


# ---------- runbook drafts ----------


@pytest.fixture
def drafted(parked, db, tmp_path):
    parked.approve()
    restarted = Connector(db, tmp_path)
    restarted.resume()
    return restarted


def draft_of(c: Connector) -> dict:
    return c.flow.runbooks.store.get(c.task("runbook")["payload"]["draft_id"])


def test_runbook_draft_waits_in_standby_after_a_restart_and_saves(drafted):
    assert (drafted.task("runbook")["state"], draft_of(drafted)["state"]) == ("standby", "open")
    drafted.flow.runbooks.on_click({"actions": [{"value": draft_of(drafted)["id"]}], "user": {"id": "U1"}}, "approve")
    assert draft_of(drafted)["state"] == "saved"
    assert (drafted.task("runbook")["state"], drafted.task("runbook")["payload"]["outcome"]) == ("done", "saved")


def test_sha_check_still_refuses_a_changed_runbook_after_a_restart(drafted):
    d = draft_of(drafted)
    kb.save_runbook(d["runbook_id"], "<!-- approved_by: Bob -->", "# Changed\n", datetime.now(timezone.utc), base=kb.NEW,
                    store=drafted.store, org_id=ORG, created_by="U2")
    drafted.flow.runbooks.on_click({"actions": [{"value": d["id"]}], "user": {"id": "U1"}}, "approve")
    assert draft_of(drafted)["state"] == "stale"
    assert drafted.task("runbook")["payload"]["outcome"] == "stale"


def test_interrupted_save_is_failed_and_not_repeated(drafted, db, tmp_path):
    d = draft_of(drafted)
    drafted.flow.runbooks.store.claim(d["id"], "saving")
    drafted.flow.tasks.move_runbook(d["id"], "running")
    restarted = Connector(db, tmp_path)
    restarted.resume()
    assert restarted.task("runbook")["state"] == "failed"
    assert "interrupted the save" in restarted.texts()


def test_draft_step_run_twice_writes_one_draft(parked):
    parked.approve()
    turns = len(parked.turns)
    with patch.object(flow_mod, "run_turn", parked.turn):
        parked.flow.runbooks.draft(CID, {"action": "rebuild_price_cache"}, "U1", draft_key=PROPOSAL)
    assert len(parked.turns) == turns
    assert len(parked.flow.runbooks.store.drafts) == 1


def test_open_draft_of_the_old_file_becomes_a_standby_task(db, tmp_path):
    secret = "xoxb-111111111111-222222222222-DRAFTSECRET999999"
    (tmp_path / "runbook-drafts.json").write_text(json.dumps({"rb-1": {
        "id": "rb-1", "channel": CID, "state": "open", "runbook_id": "db-pool", "session_id": SESSION,
        "base_sha": "a" * 64, "text": f"token={secret}"}}))
    c = Connector(db, tmp_path)
    task = c.task("runbook")
    assert (task["state"], task["sandbox_volume"], task["agent_session_id"]) == ("standby", VOLUME, SESSION)
    assert draft_of(c)["base_sha"] == "a" * 64
    assert secret not in json.dumps(draft_of(c))
    assert not (tmp_path / "runbook-drafts.json").exists()
