"""Unit tests for M01-02: durable investigation workflow, step ledger, leases, and D18 dispatch."""

from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from conftest import enable_fix_writes

from connector.app import agent as agent_mod
from connector.app import flow as flow_mod
from connector.app.eventlog import EventLog
from connector.app.flow import Flow
from connector.app.store import (
    DEFAULT_ORG_ID,
    MemoryDatabase,
    MemoryStore,
    StaleWorkerError,
    events as store_events,
    investigations as store_investigations,
    ledger as store_ledger,
    proposals as store_proposals,
    workflows as store_workflows,
)
from connector.app.workflow import (
    WorkflowRuntime,
    dispatch_external_write,
    run_durable_step,
    workflow_container_name,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_agent_turn_rebuilds_input_from_workflow_arguments_without_local_registration():
    store = MemoryStore()
    flow = MagicMock()
    flow._execute_turn_once.side_effect = lambda **args: {"ok": True, "input": args["make_input"]()}
    runtime = WorkflowRuntime(store, flow=flow)
    invocation = {"incident_id": "C_WORKFLOW", "question": "What changed?"}

    result = runtime._execute_registered_turn(
        org_id=DEFAULT_ORG_ID, investigation_id="", cid="C_WORKFLOW", turn="ask",
        call_id="previous-process", workflow_id="persisted-turn", lease_epoch=None,
        command={"input": invocation, "timeout": 45, "name": "restored-container"},
    )

    assert result == {"ok": True, "input": invocation}
    assert flow._execute_turn_once.call_args.kwargs["timeout"] == 45
    assert flow._execute_turn_once.call_args.kwargs["name"] == "restored-container"


class FakeSlack:
    def __init__(self) -> None:
        self.posts: list[dict] = []
        self.updates: list[dict] = []
        self._seq = 0

    def _next_ts(self) -> str:
        self._seq += 1
        return f"2000.{self._seq}"

    def conversations_join(self, channel: str) -> dict:
        return {"ok": True}

    def conversations_history(self, channel: str, limit: int = 50) -> dict:
        return {"messages": [{"user": "U_ALERT", "text": "StalePrices firing on orders-sync"}]}

    def chat_postMessage(self, channel: str, text: str = "", blocks=None, thread_ts=None) -> dict:
        ts = self._next_ts()
        self.posts.append({"channel": channel, "ts": ts, "text": text, "blocks": blocks, "thread_ts": thread_ts})
        return {"ok": True, "ts": ts}

    def chat_update(self, channel: str, ts: str, text: str = "", blocks=None) -> dict:
        self.updates.append({"channel": channel, "ts": ts, "text": text, "blocks": blocks})
        return {"ok": True, "ts": ts}

    def pins_list(self, channel: str) -> dict:
        return {"ok": True, "items": []}

    def pins_add(self, channel: str, timestamp: str) -> dict:
        return {"ok": True}

    def users_info(self, user: str) -> dict:
        return {"ok": True, "user": {"id": user, "is_bot": False, "real_name": "Alice"}}


def _make_investigation(store: MemoryStore, cid: str = "C_WF_1") -> str:
    inv = store_investigations.get_or_create_by_slack_thread(
        store, DEFAULT_ORG_ID, cid, ""
    )
    return inv["id"]


# ---------- 1. Migration 0102 contract ----------


def test_migration_0102_exists_and_has_org_id_on_every_table():
    mig = REPO_ROOT / "db" / "migrations" / "0102_durable_workflow_steps.sql"
    assert mig.is_file(), "M01-02 migration 0102_durable_workflow_steps.sql must exist"
    sql = mig.read_text(encoding="utf-8")
    for table in ("step_runs", "action_dispatches", "investigation_leases"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql
    assert sql.count("org_id uuid NOT NULL") >= 3


# ---------- 2. Clear-before-retry (REQ-ENG-130) ----------


def test_partial_safe_step_failure_clears_rows_before_retry_and_preserves_dispatches():
    store = MemoryStore()
    events = EventLog(store=store)
    inv_id = _make_investigation(store, "C_CLEAR_1")
    wf_id = f"investigate-{inv_id}"

    # Also seed an unrelated action_dispatch row that MUST NOT be deleted by clear-before-retry.
    claim_status, _ = store_workflows.claim_action_dispatch(
        store,
        DEFAULT_ORG_ID,
        action_id="prop-keep-me",
        investigation_id=inv_id,
        workflow_id=wf_id,
        worker_id="worker-1",
    )
    assert claim_status == "claimed"

    failed_step_run_id: str | None = None
    attempts_seen: list[int] = []
    counts_at_retry_start: dict[str, int] = {}

    def flaky_step(sr: dict) -> dict:
        nonlocal failed_step_run_id
        attempts_seen.append(sr["attempt"])
        if sr["attempt"] == 1:
            failed_step_run_id = sr["id"]
            # Write partial rows across events, ledger_entries, proposals, evidence.
            events.add("C_CLEAR_1", "partial_event", {"n": 1}, investigation_id=inv_id)
            store_ledger.append_ledger_entry(
                store, DEFAULT_ORG_ID, inv_id, "analysis", {"draft": True}
            )
            store_ledger.add_evidence(
                store, DEFAULT_ORG_ID, inv_id, source="loki", query_text="{app='orders'}", result={"hits": 2}
            )
            store_proposals.create_proposal(
                store,
                DEFAULT_ORG_ID,
                proposal_id="prop-partial-1",
                investigation_id=inv_id,
                slack_channel_id="C_CLEAR_1",
                slack_ts="1000.1",
                action="restart_orders_sync",
                target="orders-sync",
            )
            raise RuntimeError("boom mid-step")

        # On attempt 2, all rows from the failed step_run_id must already be 0!
        assert failed_step_run_id is not None
        counts_at_retry_start["events"] = sum(
            1 for r in store.db.events if r.get("step_run_id") == failed_step_run_id
        )
        counts_at_retry_start["ledger_entries"] = sum(
            1 for r in store.db.ledger_entries if r.get("step_run_id") == failed_step_run_id
        )
        counts_at_retry_start["proposals"] = sum(
            1 for r in store.db.proposals.values() if r.get("step_run_id") == failed_step_run_id
        )
        counts_at_retry_start["evidence"] = sum(
            1 for r in store.db.evidence.values() if r.get("step_run_id") == failed_step_run_id
        )
        events.add("C_CLEAR_1", "clean_event", {"n": 2}, investigation_id=inv_id)
        return {"ok": True, "attempt": sr["attempt"]}

    with pytest.raises(RuntimeError, match="boom mid-step"):
        run_durable_step(
            store,
            DEFAULT_ORG_ID,
            investigation_id=inv_id,
            workflow_id=wf_id,
            step_name="post_root_cause",
            fn=flaky_step,
            worker_id="worker-1",
            is_safe=True,
        )

    # Confirm partial rows existed before retry.
    assert failed_step_run_id is not None
    assert any(r.get("step_run_id") == failed_step_run_id for r in store.db.events)
    assert "prop-partial-1" in store.db.proposals

    # Retry succeeds and clears failed step_run_id rows BEFORE running attempt 2.
    res = run_durable_step(
        store,
        DEFAULT_ORG_ID,
        investigation_id=inv_id,
        workflow_id=wf_id,
        step_name="post_root_cause",
        fn=flaky_step,
        worker_id="worker-2",
        is_safe=True,
    )
    assert res == {"ok": True, "attempt": 2}
    assert attempts_seen == [1, 2]
    assert counts_at_retry_start == {
        "events": 0,
        "ledger_entries": 0,
        "proposals": 0,
        "evidence": 0,
    }
    # action_dispatches MUST NEVER be cleared.
    assert store_workflows.get_action_dispatch(store, DEFAULT_ORG_ID, "prop-keep-me") is not None


# ---------- 3. Replay / mid-workflow crash recovery (no duplicate root_cause_posted) ----------


def test_crash_mid_workflow_recovery_skips_completed_steps_no_duplicate_root_cause():
    db = MemoryDatabase()
    store_w1 = MemoryStore(db)
    store_w2 = MemoryStore(db)
    enable_fix_writes(store_w1, DEFAULT_ORG_ID, "flush_price_cache")
    slack = FakeSlack()

    ev_w1 = EventLog(store=store_w1)
    ev_w2 = EventLog(store=store_w2)
    flow_w1 = Flow(slack, "U_BOT", "B_BOT", ev_w1, store=store_w1)
    flow_w2 = Flow(slack, "U_BOT", "B_BOT", ev_w2, store=store_w2)
    flow_w1.workflow.worker_id = "worker-1"
    flow_w2.workflow.worker_id = "worker-2"

    inv_id = _make_investigation(store_w1, "C_CRASH_1")
    wf_id = f"investigate-{inv_id}"

    step_calls: list[tuple[str, str]] = []
    body = {
        "root_cause": {"summary": "cache stale", "details": "ttl expired"},
        "fix": {"action": "flush_price_cache", "target": "orders-sync", "reason": "reload prices"},
    }

    # Worker 1 runs investigate_agent and post_root_cause, then crashes inside propose_fix!
    lease1 = flow_w1.workflow.acquire_lease(DEFAULT_ORG_ID, inv_id, workflow_id=wf_id)
    assert lease1 is not None

    run_durable_step(
        store_w1,
        DEFAULT_ORG_ID,
        investigation_id=inv_id,
        workflow_id=wf_id,
        step_name="investigate_agent",
        fn=lambda sr: (step_calls.append(("w1", "investigate_agent")), {"ok": True, "body": body})[1],
        worker_id="worker-1",
        lease_epoch=lease1["lease_epoch"],
    )
    run_durable_step(
        store_w1,
        DEFAULT_ORG_ID,
        investigation_id=inv_id,
        workflow_id=wf_id,
        step_name="post_root_cause",
        fn=lambda sr: (
            step_calls.append(("w1", "post_root_cause")),
            ev_w1.add("C_CRASH_1", "root_cause_posted", {"summary": "cache stale"}, investigation_id=inv_id),
            {"ok": True, "body": body},
        )[2],
        worker_id="worker-1",
        lease_epoch=lease1["lease_epoch"],
    )
    with pytest.raises(RuntimeError, match="worker-1 died"):
        run_durable_step(
            store_w1,
            DEFAULT_ORG_ID,
            investigation_id=inv_id,
            workflow_id=wf_id,
            step_name="propose_fix",
            fn=lambda sr: (step_calls.append(("w1", "propose_fix")), (_ for _ in ()).throw(RuntimeError("worker-1 died")))[1],
            worker_id="worker-1",
            lease_epoch=lease1["lease_epoch"],
        )

    # Simulate worker-1 lease expiry so worker-2 can take over.
    db.investigation_leases[inv_id]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=5)

    lease2 = flow_w2.workflow.acquire_lease(DEFAULT_ORG_ID, inv_id, workflow_id=wf_id)
    assert lease2 is not None
    assert lease2["lease_epoch"] == lease1["lease_epoch"] + 1

    # Worker 2 replays all three steps: completed steps are skipped, only propose_fix executes.
    r1 = run_durable_step(
        store_w2,
        DEFAULT_ORG_ID,
        investigation_id=inv_id,
        workflow_id=wf_id,
        step_name="investigate_agent",
        fn=lambda sr: (step_calls.append(("w2", "investigate_agent")), {"ok": True, "body": body})[1],
        worker_id="worker-2",
        lease_epoch=lease2["lease_epoch"],
    )
    r2 = run_durable_step(
        store_w2,
        DEFAULT_ORG_ID,
        investigation_id=inv_id,
        workflow_id=wf_id,
        step_name="post_root_cause",
        fn=lambda sr: (
            step_calls.append(("w2", "post_root_cause")),
            ev_w2.add("C_CRASH_1", "root_cause_posted", {"summary": "DUPLICATE"}, investigation_id=inv_id),
            {"ok": True},
        )[2],
        worker_id="worker-2",
        lease_epoch=lease2["lease_epoch"],
    )
    r3 = run_durable_step(
        store_w2,
        DEFAULT_ORG_ID,
        investigation_id=inv_id,
        workflow_id=wf_id,
        step_name="propose_fix",
        fn=lambda sr: (
            step_calls.append(("w2", "propose_fix")),
            ev_w2.add("C_CRASH_1", "fix_proposed", {"proposal_id": "prop-recovered"}, investigation_id=inv_id),
            {"ok": True, "proposal_id": "prop-recovered"},
        )[2],
        worker_id="worker-2",
        lease_epoch=lease2["lease_epoch"],
    )
    assert r1["ok"] and r2["ok"] and r3["proposal_id"] == "prop-recovered"
    assert ("w2", "investigate_agent") not in step_calls
    assert ("w2", "post_root_cause") not in step_calls
    assert ("w2", "propose_fix") in step_calls

    rc_events = [
        e for e in store_events.list_events(store_w2, DEFAULT_ORG_ID, incident_id="C_CRASH_1")
        if e["type"] == "root_cause_posted"
    ]
    assert len(rc_events) == 1


# ---------- 4. Concurrency per investigation & stale worker fencing ----------


def test_two_workflows_cannot_run_concurrently_for_same_investigation():
    store = MemoryStore()
    inv_id = _make_investigation(store, "C_CONC_1")
    t0 = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)

    l1 = store_workflows.acquire_investigation_lease(
        store, DEFAULT_ORG_ID, inv_id, worker_id="worker-A", workflow_id="wf-1", ttl_seconds=60, now=t0
    )
    assert l1 is not None
    assert l1["lease_epoch"] == 1

    # Second worker cannot acquire while worker-A's lease is live.
    l2 = store_workflows.acquire_investigation_lease(
        store, DEFAULT_ORG_ID, inv_id, worker_id="worker-B", workflow_id="wf-2", ttl_seconds=60, now=t0 + timedelta(seconds=10)
    )
    assert l2 is None


def test_stale_worker_cannot_claim_dispatch_or_persist_step_result():
    store = MemoryStore()
    inv_id = _make_investigation(store, "C_STALE_1")
    t0 = datetime(2026, 12, 25, 12, 0, 0, tzinfo=timezone.utc)

    lease_a = store_workflows.acquire_investigation_lease(
        store, DEFAULT_ORG_ID, inv_id, worker_id="worker-A", workflow_id="wf-1", ttl_seconds=30, now=t0
    )
    assert lease_a is not None
    sr_a = store_workflows.begin_step_run(
        store,
        DEFAULT_ORG_ID,
        inv_id,
        workflow_id="wf-1",
        step_name="step-1",
        worker_id="worker-A",
        lease_epoch=lease_a["lease_epoch"],
        now=t0,
    )

    # Lease expires; worker-B takes over with epoch 2.
    t1 = t0 + timedelta(seconds=35)
    lease_b = store_workflows.acquire_investigation_lease(
        store, DEFAULT_ORG_ID, inv_id, worker_id="worker-B", workflow_id="wf-1", ttl_seconds=60, now=t1
    )
    assert lease_b is not None
    assert lease_b["lease_epoch"] == 2

    # Stale worker-A cannot persist its step result.
    with pytest.raises(StaleWorkerError):
        store_workflows.complete_step_run(
            store,
            DEFAULT_ORG_ID,
            sr_a["id"],
            result={"stale": True},
            worker_id="worker-A",
            lease_epoch=lease_a["lease_epoch"],
            now=t1,
        )

    # Stale worker-A cannot claim an external write dispatch.
    with pytest.raises(StaleWorkerError):
        store_workflows.claim_action_dispatch(
            store,
            DEFAULT_ORG_ID,
            action_id="prop-stale-1",
            investigation_id=inv_id,
            workflow_id="wf-1",
            worker_id="worker-A",
            lease_epoch=lease_a["lease_epoch"],
            now=t1,
        )


# ---------- 5. D18 unknown-write protection (never redispatch) ----------


def test_d18_recovery_marks_unknown_and_never_sends_second_write():
    store = MemoryStore()
    inv_id = _make_investigation(store, "C_D18_1")
    wf_id = f"verify-{inv_id}"
    action_id = "prop-d18-001"

    outbound_calls: list[str] = []

    # Worker 1 claims dispatch, sends to target, and dies BEFORE recording outcome!
    claim_status, _ = store_workflows.claim_action_dispatch(
        store,
        DEFAULT_ORG_ID,
        action_id=action_id,
        investigation_id=inv_id,
        workflow_id=wf_id,
        worker_id="worker-1",
    )
    assert claim_status == "claimed"
    outbound_calls.append("worker-1-sent")
    # (worker-1 crashes before record_action_dispatch_outcome)

    # Worker 2 recovers and attempts dispatch_external_write for the same action_id.
    res = dispatch_external_write(
        store,
        DEFAULT_ORG_ID,
        action_id=action_id,
        investigation_id=inv_id,
        workflow_id=wf_id,
        worker_id="worker-2",
        send_fn=lambda: (outbound_calls.append("worker-2-SHOULD-NOT-SEND"), {"outcome": "succeeded"})[1],
    )
    assert res["outcome"] == "unknown"
    assert res["reconcile_required"] is True
    assert res["dispatched_now"] is False
    assert outbound_calls == ["worker-1-sent"]

    row = store_workflows.get_action_dispatch(store, DEFAULT_ORG_ID, action_id)
    assert row is not None
    assert row["status"] == "unknown"


# ---------- 6. Container naming across restarts & stale container removal ----------


def test_container_names_unique_across_restarts_and_stale_container_removed():
    n1 = workflow_container_name("wf-aaa-111", "investigate", 1)
    n2 = workflow_container_name("wf-bbb-222", "investigate", 1)
    n1_retry = workflow_container_name("wf-aaa-111", "investigate", 2)
    assert n1 != n2
    assert n1 != n1_retry
    assert n1.startswith("cinipal-agent-")
    assert len(n1) <= 63

    # Two fresh Flow instances (simulating restart) produce distinct container names without an in-memory counter.
    store = MemoryStore()
    f1 = Flow(FakeSlack(), "U_BOT", "B_BOT", EventLog(store=store), store=store)
    f2 = Flow(FakeSlack(), "U_BOT", "B_BOT", EventLog(store=store), store=store)
    c1 = f1.next_container("C_RESTART", "investigate")
    c2 = f2.next_container("C_RESTART", "investigate")
    assert c1 != c2

    # Verify agent.run_turn removes stale container before docker run.
    rm_calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        rm_calls.append(list(cmd))
        return None

    with patch.object(agent_mod.subprocess, "run", side_effect=fake_run), \
         patch.object(agent_mod.subprocess, "Popen", side_effect=OSError("no docker in unit")):
        agent_mod.run_turn("C_RESTART", "investigate", {}, lambda _: None, name=n1)

    assert ["docker", "rm", "-f", n1] in rm_calls


# ---------- 7. make_input() evaluated at execution time + sub-agent parallel lane ----------


def test_submit_agent_serializes_turns_and_evaluates_make_input_at_run_time():
    store = MemoryStore()
    slack = FakeSlack()
    flow = Flow(slack, "U_BOT", "B_BOT", EventLog(store=store), store=store)
    inv_id = _make_investigation(store, "C_SER_1")
    seen_inputs: list[dict] = []
    active = 0
    max_active = 0
    lock = threading.Lock()

    def fake_run_turn(cid, turn, input_obj, on_line, name, timeout):
        nonlocal active, max_active
        with lock:
            active += 1
            max_active = max(max_active, active)
        try:
            time.sleep(0.03)
            seen_inputs.append(input_obj)
            if turn == "investigate":
                return {"type": "cinipal_result", "ok": True, "session_id": "sess-after-inv"}
            return {"type": "cinipal_result", "ok": True, "session_id": input_obj.get("session_id")}
        finally:
            with lock:
                active -= 1

    with patch.object(flow_mod, "run_turn", side_effect=fake_run_turn):
        h1 = flow.submit_agent(
            "C_SER_1", "investigate", lambda: {"turn": "investigate"}, lambda o, n: None, investigation_id=inv_id
        )
        # make_input() reads flow.sessions["C_SER_1"], which is only set after h1 finishes!
        h2 = flow.submit_agent(
            "C_SER_1",
            "verify",
            lambda: {"turn": "verify", "session_id": flow.sessions.get("C_SER_1")},
            lambda o, n: None,
            investigation_id=inv_id,
        )
        r1 = h1.result()
        r2 = h2.result()

    assert r1["ok"] and r2["ok"]
    assert max_active == 1
    assert seen_inputs[1]["session_id"] == "sess-after-inv"


def test_subagent_queue_runs_in_parallel_lane():
    store = MemoryStore()
    inv_id = _make_investigation(store, "C_SUB_1")
    barrier = threading.Barrier(2, timeout=2.0)

    def handler(investigation_id: str, step_name: str, payload: dict) -> dict:
        barrier.wait()
        return {"ok": True, "step": step_name, "id": payload["n"]}

    rt = WorkflowRuntime(store, DEFAULT_ORG_ID, subagent_handler=handler)
    try:
        h1 = rt.submit_subagent(investigation_id=inv_id, step_name="sub_a", payload={"n": 1})
        h2 = rt.submit_subagent(investigation_id=inv_id, step_name="sub_b", payload={"n": 2})
        assert h1.get_result()["id"] == 1
        assert h2.get_result()["id"] == 2
    finally:
        rt.close()


# ---------- 8. Full investigate order: root_cause_posted before fix_proposed ----------


def test_run_incident_posts_root_cause_before_fix_proposal():
    store = MemoryStore()
    enable_fix_writes(store, DEFAULT_ORG_ID, "flush_price_cache")
    slack = FakeSlack()
    events = EventLog(store=store)
    flow = Flow(slack, "U_BOT", "B_BOT", events, store=store)

    def fake_run_turn(cid, turn, input_obj, on_line, name, timeout):
        on_line({"type": "system", "subtype": "init", "session_id": "sess-order-1", "apiKeySource": "subscription"})
        return {
            "type": "cinipal_result",
            "ok": True,
            "session_id": "sess-order-1",
            "result": {
                "root_cause": {"summary": "bad cache", "details": "stale entries"},
                "fix": {"action": "flush_price_cache", "target": "orders-sync", "reason": "clear stale entries"},
            },
        }

    with patch.object(flow_mod, "run_turn", side_effect=fake_run_turn):
        flow.run_incident("C_ORDER_1", "inc-0099-staleprices")

    ev_types = [e["type"] for e in events.get("C_ORDER_1")]
    assert "root_cause_posted" in ev_types
    assert "fix_proposed" in ev_types
    assert ev_types.index("root_cause_posted") < ev_types.index("fix_proposed")
