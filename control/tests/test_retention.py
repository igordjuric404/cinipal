"""M04-09 retention job against the memory store, and against Postgres when DATABASE_URL is set."""

import os
import uuid
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.agent import state_volume
from app.eventlog import EventLog
from app.flow import Flow
from app.store import MemoryStore, PostgresStore, create_org, migrate
from app.store import audit as store_audit
from app.store import investigations as store_investigations
from app.store import ledger as store_ledger
from app.store import retention as store_retention
from app.store import sessions as store_sessions
from app.store import workflows as store_workflows
from app.store.db import now_utc
from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from control.jobs.retention import run_retention

RAW = "RAW-LOG-LINE-9f3"


@pytest.fixture
def org(store):
    """An org of its own: the Postgres database is shared and each store has its own keys."""
    return create_org(store, f"retention-{uuid.uuid4().hex}")["id"]


@pytest.fixture(params=["memory", "memory-encrypted", "postgres", "postgres-encrypted"])
def store(request, tmp_path):
    backend, _, encrypted = request.param.partition("-")
    crypto = EnvelopeCrypto(LocalFileKekProvider(tmp_path / "kek")) if encrypted else None
    if backend == "memory":
        return MemoryStore(crypto=crypto)
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not set")
    migrate.apply_migrations(url)
    return PostgresStore(url, crypto=crypto)


class Volumes:
    def __init__(self, *names):
        self.names = set(names)

    def remove(self, name):
        if name not in self.names:
            return False
        self.names.remove(name)
        return True


def incident(store, org, *, closed_at=None):
    """An investigation with raw evidence in every place the job cleans."""
    cid = "C" + uuid.uuid4().hex[:10]
    inv = store_investigations.get_or_create_by_slack_thread(store, org, cid, "1.0")["id"]
    session = store_sessions.create_session(store, org, inv, status="idle" if closed_at else "running")
    item = {"kind": "log", "query": "{app='x'}", "excerpt": RAW, "ts": "2030-01-01T00:00:00Z"}
    body = {"root_cause": {"summary": "bad config"}, "evidence": [item]}
    EventLog(store=store, org_id=org).add(cid, "recovery_posted", {"result": body}, investigation_id=inv)
    EventLog(store=store, org_id=org).add(cid, "ask_answered", {"result": {"answer": "a", "evidence": [item]}})
    store_ledger.append_ledger_entry(store, org, inv, "analysis", {"turn": "investigate", "result": body})
    store_ledger.add_evidence(store, org, inv, source="loki", query_text=item["query"], result=item,
                              result_hash="h1")
    store_ledger.add_evidence(store, org, inv, source="tool", result={"lines": [RAW]}, result_redacted=RAW,
                              result_hash="h2")
    step = store_workflows.begin_step_run(store, org, inv, workflow_id="wf-" + cid, step_name="investigate")
    store_workflows.complete_step_run(store, org, step["id"], result={"result": body})
    if closed_at:
        store_investigations.update_investigation(store, org, inv, status="closed", closed_at=closed_at)
        # The deadline fixture represents a completed session with no post-close activity.
        if store.is_memory:
            with store.db.lock:
                store.db.sessions[session["id"]]["updated_at"] = closed_at
        else:
            with store.connection() as conn:
                conn.execute("UPDATE sessions SET updated_at = %s WHERE org_id = %s AND id = %s", (closed_at, org, session["id"]))
    return cid, inv, session


def stored_text(store, org, cid, inv):
    """Everything the store still holds for one incident, decrypted."""
    return repr([
        [e["data"] for e in EventLog(store=store, org_id=org).get(cid)],
        store_ledger.list_ledger_entries(store, org, inv),
        store_ledger.list_evidence_by_investigation(store, org, inv),
        store_workflows.list_step_runs(store, org, investigation_id=inv),
        store_retention.list_investigation_events(store, org, inv),
    ])


def audit_rows(store, org):
    return [r for r in store_audit.list_audit_events(store, org)
            if r["activity_type"] == "retention_run"]


def test_raw_evidence_is_purged_at_the_deadline_and_the_rest_stays(store, org):
    closed_at = now_utc()
    cid, inv, _ = incident(store, org, closed_at=closed_at)
    active_cid, active_inv, _ = incident(store, org)
    assigned = f"cinipal-agent-state-rca-{inv}"
    store_investigations.assign_sandbox(store, org, inv, assigned)
    volumes = Volumes(state_volume(cid), assigned, state_volume(active_cid))
    forgotten = []
    audit_before = len(audit_rows(store, org))
    assert RAW in stored_text(store, org, cid, inv)

    early = run_retention(store, org, remove_volume=volumes.remove, now=closed_at + timedelta(hours=23, minutes=59))
    assert early["volumes"] == 0 and RAW in stored_text(store, org, cid, inv)

    counts = run_retention(store, org, remove_volume=volumes.remove, forget_workflow=forgotten.append,
                           now=closed_at + timedelta(hours=24))

    text = stored_text(store, org, cid, inv)
    assert RAW not in text
    assert "bad config" in text and "{app=" in text  # root cause and query metadata
    assert volumes.names == {state_volume(active_cid)}
    assert RAW in stored_text(store, org, active_cid, active_inv)
    assert "wf-" + cid in forgotten and "wf-" + active_cid not in forgotten
    kinds = {e["payload_kind"] for e in store_retention.list_investigation_events(store, org, inv)}
    assert kinds == {"summary"}
    assert counts["volumes"] == 2 and counts["evidence"] >= 2 and counts["events"] >= 2
    assert counts["investigation_events"] >= 1 and counts["ledger_entries"] >= 1 and counts["step_runs"] >= 1
    rows = audit_rows(store, org)
    assert len(rows) == audit_before + 2  # one per run
    assert any(r["payload"].get("volumes") == 2 and r["payload"].get("evidence") == counts["evidence"] for r in rows)
    assert RAW not in repr(rows) and cid not in repr(rows)
    assert any(r["activity_type"] != "retention_run" and r["investigation_id"] == inv
               for r in store_audit.list_audit_events(store, org))

    again = run_retention(store, org, remove_volume=volumes.remove, now=closed_at + timedelta(hours=25))
    assert again["evidence"] == 0 and again["events"] == 0 and again["step_runs"] == 0


def test_a_channel_with_an_open_thread_keeps_its_volume(store, org):
    closed_at = now_utc()
    cid, _, _ = incident(store, org, closed_at=closed_at)
    store_investigations.get_or_create_by_slack_thread(store, org, cid, "2.0")
    volumes = Volumes(state_volume(cid))
    run_retention(store, org, remove_volume=volumes.remove, now=closed_at + timedelta(days=2))
    assert volumes.names == {state_volume(cid)}


def test_idle_session_state_goes_after_the_retention_days_and_the_session_row_stays(store, org):
    cid, inv, session = incident(store, org)
    store_sessions.transition_session(store, org, session["id"], "idle")
    used = store_sessions.get_latest_session(store, org, inv)["updated_at"]
    volumes = Volumes(state_volume(cid))

    run_retention(store, org, remove_volume=volumes.remove, now=used + timedelta(days=7))
    assert volumes.names

    run_retention(store, org, remove_volume=volumes.remove, now=used + timedelta(days=7, seconds=1))
    assert not volumes.names
    assert store_sessions.get_latest_session(store, org, inv)["id"] == session["id"]


def test_the_end_of_an_incident_closes_its_investigations_once(store, org):
    cid, inv, _ = incident(store, org)
    _, other, _ = incident(store, org)
    flow = SimpleNamespace(store=store, org_id=org)

    Flow.close_investigations(flow, cid)
    closed_at = store_investigations.get_investigation(store, org, inv)["closed_at"]
    Flow.close_investigations(flow, cid)

    row = store_investigations.get_investigation(store, org, inv)
    assert row["status"] == "closed" and closed_at is not None and row["closed_at"] == closed_at
    assert store_investigations.get_investigation(store, org, other)["closed_at"] is None
