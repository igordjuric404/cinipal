import hashlib
import io
import json
import os
import urllib.error
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
import test_background_tasks

from connector.app import messages as M
from connector.app.actions import ActionState, transition
from connector.app.eventlog import EventLog
from connector.app.flow import Flow
from connector.app.outbound import OutboundClient
from connector.app.store import MemoryStore, PostgresStore, StaleWorkerError, action_history, alerts, investigations, proposals
from connector.app.store.migrate import apply_migrations
from connector.app.workflow import dispatch_external_write
from demo.app.faults import Demo
from test_background_tasks import CID, ORG, PROPOSAL, Connector, Response, WorkerDied
from tools.executor import ActionNotSentError, execution_outcome
from tools.registry import DEMO_CONNECTION_IDS, ToolKind, ToolSpec

pytestmark = pytest.mark.usefixtures("approvers")
db = test_background_tasks.db
parked = test_background_tasks.parked


@pytest.mark.parametrize(("status", "body", "verified", "want"), [
    (200, b'{"result":"applied"}', True, "applied"),
    (200, b'{"result":"applied"}', False, "unknown"),
    (200, b'{"result":"applied"}', None, None),
    (200, b'{"result":"no_op"}', None, "no_op"),
    (422, b'{"result":"refused: wrong parameter"}', None, "not_applied"),
    (503, b'{"outcome":"not_applied"}', None, "not_applied"),
    (500, b'{"error":"something went wrong"}', None, "unknown"),
    (200, b'{"outcome":"partially_applied"}', None, "partially_applied"),
    (500, b'{"outcome":"partially_applied"}', None, "partially_applied"),
    (302, b'{"result":"applied"}', None, "unknown"),
    (200, b'[', None, "unknown"),
    (204, b'', None, "unknown"),
])
def test_http_outcome(status, body, verified, want):
    class HttpResponse(io.BytesIO):
        pass

    def transport(request, timeout):
        if status >= 400:
            raise urllib.error.HTTPError(request.full_url, status, "error", {}, io.BytesIO(body))
        response = HttpResponse(body)
        response.status = status
        return response

    response = OutboundClient(MemoryStore(), ORG, transport=transport).request(
        "POST", "http://example.test/admin/fix", integration_key="demo", result_limit=1024,
    )
    assert execution_outcome(response.status, response.body, change_verified=verified) == want


@pytest.mark.parametrize(("error", "want"), [
    (ActionNotSentError("no approval"), "not_applied"),
    (urllib.error.URLError(ConnectionRefusedError()), "not_applied"),
    (TimeoutError(), "unknown"),
    (urllib.error.URLError(ConnectionResetError()), "unknown"),
    (OSError(), "unknown"),
])
def test_transport_outcome(error, want):
    assert execution_outcome(error=error) == want


@pytest.mark.parametrize(("outcome", "reason"), [
    ("not_applied", None),
    ("unknown", "reconcile_required"),
    ("partially_applied", "reconcile_required"),
    ("applied", "retry_requires_not_applied"),
    ("no_op", "retry_requires_not_applied"),
])
def test_request_retry_gate(parked, outcome, reason):
    row = proposals.get_proposal(parked.store, ORG, PROPOSAL)
    assert transition(parked.store, row, ActionState.RUNNING, "U1", "approved")
    state = ActionState.EXECUTED if outcome in ("applied", "no_op") else ActionState.FAILED
    assert transition(parked.store, row, state, None, outcome, execution_outcome=outcome)
    result = parked.flow._check_policy(
        "request", M.fix_plan(row["args"]), cid=CID, inv_id=row["incident_id"], task_id=row["incident_id"],
    )
    assert result.denied == (reason is not None)
    if reason:
        assert result.reason == reason


def test_rollback_precedes_deploy_when_registered(parked):
    connection = DEMO_CONNECTION_IDS["orders-sync"]
    registry = parked.flow.tool_registry
    deploy = {"action": "deploy_checkout", "target": "checkout"}
    registry.register(ToolSpec(ORG, connection, deploy["action"], kind=ToolKind.WRITE))
    assert parked.flow._prefer_rollback(deploy) == deploy
    registry.register(ToolSpec(ORG, connection, "rollback_checkout", kind=ToolKind.WRITE))
    result = parked.flow._prefer_rollback(deploy)
    assert result["action"] == "rollback_checkout" and result["rollback_first"] is True
    inv_id = parked.task()["investigation_id"]
    parked.flow._run_propose_fix_step(CID, inv_id, {"fix": deploy}, "1.1", {"ok": True}, {})
    assert "rollback_checkout" in parked.texts()
    assert "Roll back the deployment before considering deploy_checkout." in parked.texts()


@pytest.mark.parametrize(("error", "body", "want"), [
    (ConnectionResetError(), b"", "unknown"),
    (None, b'{"outcome":"partially_applied"}', "partially_applied"),
])
def test_uncertain_write_is_audited_and_buttons_replaced(parked, error, body, want):
    if error:
        parked.flow.outbound.request.side_effect = error
    else:
        parked.flow.outbound.request.return_value = type("Partial", (), {"status": 200, "body": body})()
    parked.approve()
    parked.approve()
    assert parked.flow.outbound.request.call_count == 1
    assert proposals.get_proposal(parked.store, ORG, PROPOSAL)["outcome"] == want
    event, = [event["data"] for event in parked.log.get(CID) if event["type"] == "fix_executed"]
    assert event["outcome"] == (want if error else "applied")
    assert (event.get("workflow_outcome") or event["outcome"]) == want
    assert event["http_status"] == (None if error else 200)
    assert event["response_hash"] == (None if error else hashlib.sha256(body).hexdigest())
    assert action_history.get_action_history_entry(parked.store, ORG, PROPOSAL)["outcome"] == want
    updated = parked.slack.chat_update.call_args.kwargs["blocks"]
    assert "Check the target, then file a new request" in parked.texts()
    assert not any(block["type"] == "actions" for block in updated)
    assert "No fix was run" not in parked.texts()


@pytest.mark.parametrize(("metric", "stopped", "recovered"), [
    (True, True, True),
    (True, False, False),
    (False, True, False),
])
def test_recovery_requires_both_live_signals(parked, monkeypatch, metric, stopped, recovered):
    monkeypatch.setattr(parked, "turn", lambda *args, **kwargs: {
        "ok": True, "result": {"recovered": metric, "summary": "verify result"},
    })
    parked.flow._wait_for_alert_stopped.return_value = stopped
    parked.flow.outbound.request.return_value = Response()
    parked.approve()
    event, = [event["data"] for event in parked.log.get(CID) if event["type"] == "recovery_posted"]
    assert event["result"]["recovered"] is recovered
    row = investigations.get_investigation(parked.store, ORG, parked.task()["investigation_id"])
    assert (row["closed_at"] is not None) is recovered
    assert parked.flow._wait_for_alert_stopped.call_count == int(metric)
    [history] = action_history.list_action_history(parked.store, ORG, proposal_id=PROPOSAL)
    assert history["outcome"] == ("executed" if metric else "unknown")
    assert history["result"] == {"http_status": 200, "body": Response.body.decode()}


def test_alert_resolved_requires_matching_current_incident(parked):
    ts = datetime.now(timezone.utc)
    row = {"org_id": ORG, "connection_id": "conn", "source_id": "grafana", "fingerprint": "fp",
           "alert_time": ts, "action": "fire", "investigation_id": parked.task()["investigation_id"]}
    fired = alerts.put_memory_alert(parked.store, row)
    alerts.put_memory_alert(parked.store, {**row, "action": "resolve", "alert_time": ts - timedelta(seconds=1)})
    assert not alerts.was_resolved(parked.store, ORG, fired["id"])
    alerts.put_memory_alert(parked.store, {**row, "action": "resolve", "alert_time": ts + timedelta(seconds=1)})
    assert alerts.was_resolved(parked.store, ORG, fired["id"])


@pytest.mark.parametrize("with_task", [True, False])
def test_restart_after_demo_accepts_write_never_sends_again(parked, db, tmp_path, with_task):
    demo = Demo(lambda *args, **kwargs: None)
    assert demo.start_fault("stale-price-import", {"batch": "demo-batch"})[0] == 200
    restarted = Connector(db, tmp_path, "after-pending-restart")
    if not with_task:
        restarted.flow.tasks.fix_task = lambda _: None

    def accept_then_die(method, url, *, body, headers, **kwargs):
        status, _receipt = demo.fix(
            url.rsplit("/", 1)[-1], json.loads(body), headers["X-Approved-By"], headers["X-Proposal-Id"],
        )
        assert status == 200
        raise WorkerDied

    restarted.flow.outbound.request.side_effect = accept_then_die
    with pytest.raises(WorkerDied):
        restarted.approve()
    recovered = Connector(db, tmp_path, "after-write-restart")
    if not with_task:
        recovered.flow.tasks.fix_task = lambda _: None
    recovered.resume()
    recovered.approve()
    recovered.flow.outbound.request.assert_not_called()
    assert len(demo.audit) == 1
    assert proposals.get_proposal(recovered.store, ORG, PROPOSAL)["outcome"] == "unknown"
    assert "Check the target" in recovered.texts()


def test_postgres_demo_crash_is_reconciled_without_replay():
    dsn = os.environ.get("TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("requires an isolated Postgres test database")
    apply_migrations(dsn)
    writer_store = PostgresStore(dsn)
    restarted_store = PostgresStore(dsn)
    cid = "CPOSTGRESDEMO"
    inv = investigations.create_investigation(writer_store, ORG, slack_channel_id=cid)
    proposal_id = f"prop-{inv['id']}"
    proposals.create_proposal(
        writer_store, ORG, proposal_id=proposal_id, investigation_id=inv["id"], slack_channel_id=cid,
        slack_ts="1.1", action="rebuild_price_cache", target="orders-sync",
    )
    row = proposals.get_proposal(restarted_store, ORG, proposal_id)
    assert row["state"] == ActionState.NEEDS_APPROVAL
    assert transition(restarted_store, row, ActionState.RUNNING, "U1", "approved")
    assert transition(restarted_store, row, ActionState.RUNNING, "U1", "approved") is None

    demo = Demo(lambda *args, **kwargs: None)
    assert demo.start_fault("stale-price-import", {"batch": "demo-batch"})[0] == 200
    before = Flow(MagicMock(), "UBOT", "BBOT", EventLog(store=writer_store), store=writer_store)
    before.workflow.worker_id = "before-kill"
    workflow_id = f"fix-{proposal_id}"

    def sent_then_crashed():
        assert demo.fix("rebuild-price-cache", {}, "U1", proposal_id)[0] == 200
        raise WorkerDied

    with before.workflow.hold_lease(ORG, inv["id"], workflow_id=workflow_id) as old_epoch:
        with pytest.raises(WorkerDied):
            dispatch_external_write(
                writer_store, ORG, action_id=proposal_id, investigation_id=inv["id"], workflow_id=workflow_id,
                worker_id=before.workflow.worker_id, lease_epoch=old_epoch, send_fn=sent_then_crashed,
            )
        with pytest.raises(StaleWorkerError, match="already in flight"):
            dispatch_external_write(
                writer_store, ORG, action_id=proposal_id, investigation_id=inv["id"], workflow_id=workflow_id,
                worker_id=before.workflow.worker_id, lease_epoch=old_epoch, send_fn=sent_then_crashed,
            )
    with pytest.raises(StaleWorkerError):
        dispatch_external_write(
            writer_store, ORG, action_id=proposal_id, investigation_id=inv["id"], workflow_id=workflow_id,
            worker_id=before.workflow.worker_id, lease_epoch=old_epoch, send_fn=sent_then_crashed,
        )
    after = Flow(MagicMock(), "UBOT", "BBOT", EventLog(store=restarted_store), store=restarted_store)
    after.outbound = MagicMock()
    assert after.reconcile_interrupted_fix(proposal_id, workflow_id) == "unknown"
    after.outbound.request.assert_not_called()
    assert len(demo.audit) == 1
    assert proposals.get_proposal(restarted_store, ORG, proposal_id)["outcome"] == "unknown"
    event, = [event["data"] for event in after.events.get(cid)
              if event["type"] == "fix_executed" and event["data"]["proposal_id"] == proposal_id]
    assert event["outcome"] == "unknown"
