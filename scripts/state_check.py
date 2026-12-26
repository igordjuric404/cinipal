"""Real-Postgres integration check for M01-01 (not a locked test).

Run with:
  docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/state_check.py

Verifies against the running `postgres` service on `cinipal_default`:
  1. Migration idempotency and `org_id uuid NOT NULL` on every table except `schema_migrations`.
  2. Two-client ledger read across all four kinds (`message`, `evidence`, `analysis`, `sandbox`).
  3. Org isolation on evidence, ledger, and investigations.
  4. Two simultaneous Slack threads in one channel map to distinct, isolated investigations.
  5. A pending proposal written before a connector restart is still `pending` after a fresh
     process starts, and its Approve click reaches the executor.
  6. EventLog writes to Postgres and returns the exact `/events` fields (`ts`, `incident_id`, `type`, `data`).
"""

import os
import subprocess
import sys
import uuid

NETWORK = os.environ.get("AGENT_NETWORK", "cinipal_default")
CONNECTOR_IMAGE = os.environ.get("CONNECTOR_IMAGE", "cinipal-connector:latest")


def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    user = os.environ.get("POSTGRES_USER", "cinipal")
    password = os.environ.get("POSTGRES_PASSWORD", "cinipal")
    db = os.environ.get("POSTGRES_DB", "cinipal")
    return f"postgresql://{user}:{password}@postgres:5432/{db}"


def _run_in_connector(code: str, db_url: str, extra_env: dict[str, str] | None = None) -> str:
    cmd = [
        "docker", "run", "--rm", "-i",
        "--network", NETWORK,
        "-e", f"DATABASE_URL={db_url}",
    ]
    for k, v in (extra_env or {}).items():
        cmd.extend(["-e", f"{k}={v}"])
    cmd.extend([CONNECTOR_IMAGE, "python", "-"])
    proc = subprocess.run(cmd, input=code, text=True, capture_output=True)
    if proc.stdout:
        print(proc.stdout, end="")
    if proc.returncode != 0:
        if proc.stderr:
            print(proc.stderr, file=sys.stderr, end="")
        raise RuntimeError(f"connector check process exited with {proc.returncode}")
    return proc.stdout


PHASE_1_CODE = r"""
import os
import psycopg
from app.eventlog import EventLog
from app.store import (
    DEFAULT_ORG_ID,
    InvalidSessionTransitionError,
    PostgresStore,
    create_org,
    investigations,
    ledger,
    migrate,
    proposals,
    sessions,
)

db_url = os.environ["DATABASE_URL"]
run_tag = os.environ["CHECK_RUN_TAG"]
prop_id = os.environ["CHECK_PROPOSAL_ID"]

# 1. Migration idempotency + schema org_id check
migrate.apply_migrations(db_url)
second_run = migrate.apply_migrations(db_url)
assert second_run == [], f"expected idempotent second migration run, got {second_run}"

with psycopg.connect(db_url) as conn:
    tables = [
        r[0]
        for r in conn.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
        ).fetchall()
    ]
    for tbl in tables:
        if tbl == "schema_migrations":
            continue
        col = conn.execute(
            "SELECT data_type, is_nullable FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = %s AND column_name = 'org_id'",
            (tbl,),
        ).fetchone()
        assert col == ("uuid", "NO"), f"table {tbl} org_id column mismatch: {col}"
print(f"OK migrations idempotent and org_id NOT NULL verified on {len(tables) - 1} tables")

# 2. Two-client ledger read across all 4 kinds
client1 = PostgresStore(db_url)
client2 = PostgresStore(db_url)

org_a = create_org(client1, f"check-org-a-{run_tag}")["org_id"]
org_b = create_org(client1, f"check-org-b-{run_tag}")["org_id"]

inv_a1 = investigations.create_investigation(client1, org_a, owner_id="U-A1")
inv_a2 = investigations.create_investigation(client1, org_a, owner_id="U-A2")
inv_b1 = investigations.create_investigation(client1, org_b, owner_id="U-B1")

for kind in ("message", "evidence", "analysis", "sandbox"):
    ledger.append_ledger_entry(client1, org_a, inv_a1["id"], kind, {"marker": kind, "run": run_tag})

rows = ledger.list_ledger_entries(client2, org_a, inv_a1["id"])
assert [r["kind"] for r in rows] == ["message", "evidence", "analysis", "sandbox"]
assert [r["payload"]["marker"] for r in rows] == ["message", "evidence", "analysis", "sandbox"]
assert ledger.list_ledger_entries(client2, org_b, inv_a1["id"]) == []
print("OK two-client ledger read verified for all 4 kinds")

# 3. Evidence readability across investigations + org isolation
src = f"loki-{run_tag}"
ledger.add_evidence(client1, org_a, inv_a1["id"], source=src, query_text="q1", result={"n": 1})
ledger.add_evidence(client1, org_a, inv_a2["id"], source=src, query_text="q2", result={"n": 2})
ledger.add_evidence(client1, org_b, inv_b1["id"], source=src, query_text="q3", result={"n": 3})

a_by_src = ledger.list_evidence_by_source(client2, org_a, src)
assert len(a_by_src) == 2 and all(e["org_id"] == org_a for e in a_by_src)
assert {e["investigation_id"] for e in a_by_src} == {inv_a1["id"], inv_a2["id"]}
assert len(ledger.list_evidence_by_investigation(client2, org_a, inv_a1["id"])) == 1
assert ledger.list_evidence_by_investigation(client2, org_b, inv_a1["id"]) == []
print("OK evidence cross-investigation read and org isolation verified")

# 4. Two simultaneous threads in one Slack channel
t1 = investigations.get_or_create_by_slack_thread(
    client1, org_a, f"C-{run_tag}", "1700000001.000100", owner_id="U-ALICE"
)
t2 = investigations.get_or_create_by_slack_thread(
    client1, org_a, f"C-{run_tag}", "1700000002.000200", owner_id="U-BOB"
)
assert t1["id"] != t2["id"]
s1 = sessions.create_session(client1, org_a, t1["id"], agent_session_id="ag-1", status="running")
s2 = sessions.create_session(client1, org_a, t2["id"], agent_session_id="ag-2", status="running")
sessions.transition_session(client1, org_a, s1["id"], "cancelled")
try:
    sessions.transition_session(client1, org_a, s1["id"], "follow_up_running")
    raise AssertionError("cancelled -> follow_up_running should have failed")
except InvalidSessionTransitionError:
    pass
sessions.transition_session(client1, org_a, s2["id"], "idle")
s2_after = sessions.transition_session(client2, org_a, s2["id"], "follow_up_running")
assert s2_after["status"] == "follow_up_running"
print("OK simultaneous Slack threads isolation and session transitions verified")

# 5a. Write pending proposal and an event before simulated connector restart
restart_inv = investigations.get_or_create_by_slack_thread(
    client1, DEFAULT_ORG_ID, f"C-RESTART-{run_tag}", ""
)
proposals.create_proposal(
    client1,
    DEFAULT_ORG_ID,
    proposal_id=prop_id,
    investigation_id=restart_inv["id"],
    slack_channel_id=f"C-RESTART-{run_tag}",
    slack_ts="1700000099.000100",
    action="rebuild_price_cache",
    target="orders-sync",
    params={},
    reason="state_check restart test",
    state="pending",
)
evlog = EventLog("/tmp/unused.jsonl", store=client1, org_id=DEFAULT_ORG_ID)
evlog.add(f"C-RESTART-{run_tag}", "fix_proposed", {"proposal_id": prop_id}, investigation_id=restart_inv["id"])
print(f"OK wrote pending proposal {prop_id} before restart")
"""

PHASE_2_CODE = r"""
import os
from unittest.mock import MagicMock
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, PostgresStore, proposals

db_url = os.environ["DATABASE_URL"]
run_tag = os.environ["CHECK_RUN_TAG"]
prop_id = os.environ["CHECK_PROPOSAL_ID"]
cid = f"C-RESTART-{run_tag}"

# 5b. Brand-new process (simulated connector restart): restore pending proposal and click Approve
store = PostgresStore(db_url)
evlog = EventLog("/tmp/unused.jsonl", store=store, org_id=DEFAULT_ORG_ID)
client = MagicMock()
client.users_info.return_value = {"user": {"is_bot": False, "real_name": "State Check"}}

flow = Flow(client, "UBOT", "BBOT", evlog, store=store, org_id=DEFAULT_ORG_ID)
restored = proposals.get_proposal(store, DEFAULT_ORG_ID, prop_id)
assert restored, f"proposal {prop_id} missing after restart"
assert restored["state"] == "pending"

executed = []
os.environ["CINIPAL_ADMIN_SLACK_IDS"] = "U-CHECK"
flow.execute = lambda ch, p, pid, uid: executed.append((ch, pid, uid, p["plan"]["path"]))

flow.on_click(
    {
        "actions": [{"value": prop_id}],
        "user": {"id": "U-CHECK"},
        "_cinipal_click_source": "test-hook",
    },
    approve=True,
)
assert executed == [(cid, prop_id, "U-CHECK", "rebuild-price-cache")], f"unexpected execute calls: {executed}"
persisted = proposals.get_proposal(store, DEFAULT_ORG_ID, prop_id)
assert persisted["state"] == "approved" and persisted["decided_by"] == "U-CHECK"
print(f"OK pending proposal {prop_id} restored after restart and Approve reached executor")

# 6. Verify /events shape from fresh EventLog
got = evlog.get(cid)
assert len(got) >= 2
for ev in got:
    assert set(ev.keys()) == {"id", "ts", "incident_id", "type", "data"} or set(ev.keys()) == {
        "ts", "incident_id", "type", "data"
    }
print("OK EventLog /events field shape verified")
"""

PHASE_3_DBOS_CODE = r"""
import os
from datetime import datetime, timedelta, timezone
from dbos import DBOS, SetEnqueueOptions, SetWorkflowID
from app.eventlog import EventLog
from app.store import (
    DEFAULT_ORG_ID,
    PostgresStore,
    StaleWorkerError,
    events as store_events,
    investigations as store_investigations,
    ledger as store_ledger,
    proposals as store_proposals,
    workflows as store_workflows,
)
from app.workflow import (
    WorkflowRuntime,
    dispatch_external_write,
    get_investigation_queue,
    init_dbos,
    run_durable_step,
    shutdown_dbos,
    subagent_workflow,
)

db_url = os.environ["DATABASE_URL"]
run_tag = os.environ["CHECK_RUN_TAG"]
store = PostgresStore(db_url)
evlog = EventLog("/tmp/unused.jsonl", store=store, org_id=DEFAULT_ORG_ID)

# 7. Real DBOS on Postgres: queue enqueue + idempotent single execution
init_dbos(db_url, worker_id=f"state-check-w1-{run_tag}", app_name="cinipal-state-check")
inv = store_investigations.get_or_create_by_slack_thread(
    store, DEFAULT_ORG_ID, f"C-DBOS-{run_tag}", ""
)
inv_id = inv["id"]
executed_count = {"n": 0}


def _sub_handler(investigation_id: str, step_name: str, payload: dict) -> dict:
    executed_count["n"] += 1
    return {"ok": True, "n": payload["n"], "count": executed_count["n"]}


rt = WorkflowRuntime(store, DEFAULT_ORG_ID, worker_id=f"state-check-w1-{run_tag}", use_dbos=True, subagent_handler=_sub_handler)
try:
    wf_id = f"dbos-once-{run_tag}"
    q = get_investigation_queue()
    with SetWorkflowID(wf_id), SetEnqueueOptions(queue_partition_key=inv_id):
        h1 = q.enqueue(subagent_workflow, rt.runtime_id, DEFAULT_ORG_ID, inv_id, "dbos_once", {"n": 42})
    res1 = h1.get_result()
    assert res1["ok"] and res1["n"] == 42
    # Enqueuing the same workflow_id again returns the completed result without re-running!
    with SetWorkflowID(wf_id), SetEnqueueOptions(queue_partition_key=inv_id):
        h2 = q.enqueue(subagent_workflow, rt.runtime_id, DEFAULT_ORG_ID, inv_id, "dbos_once", {"n": 42})
    res2 = h2.get_result()
    assert res2 == res1
    assert executed_count["n"] == 1, f"expected 1 execution, got {executed_count['n']}"
    print("OK DBOS Postgres workflow executed exactly once")

    # 8. Real Postgres clear-before-retry (REQ-ENG-130)
    clear_wf = f"clear-wf-{run_tag}"
    failed_sr = {"id": None}

    def _flaky(sr: dict) -> dict:
        if sr["attempt"] == 1:
            failed_sr["id"] = sr["id"]
            evlog.add(f"C-DBOS-{run_tag}", "partial_ev", {"a": 1}, investigation_id=inv_id)
            store_ledger.append_ledger_entry(store, DEFAULT_ORG_ID, inv_id, "analysis", {"a": 1})
            store_proposals.create_proposal(
                store, DEFAULT_ORG_ID,
                proposal_id=f"prop-clr-{run_tag}",
                investigation_id=inv_id,
                slack_channel_id=f"C-DBOS-{run_tag}",
                slack_ts="1000.1",
                action="flush_price_cache",
                target="orders-sync",
            )
            raise RuntimeError("mid-step fail")
        # Attempt 2: failed step_run_id rows must be 0!
        with store.connection() as conn:
            for tbl in ("events", "ledger_entries", "proposals", "evidence"):
                cnt = conn.execute(
                    f"SELECT count(*) AS c FROM {tbl} WHERE org_id = %s AND step_run_id = %s",
                    (DEFAULT_ORG_ID, failed_sr["id"]),
                ).fetchone()["c"]
                assert cnt == 0, f"{tbl} still had {cnt} rows for failed step_run_id"
        return {"ok": True}

    try:
        run_durable_step(store, DEFAULT_ORG_ID, investigation_id=inv_id, workflow_id=clear_wf, step_name="clear_step", fn=_flaky, worker_id="w1")
    except RuntimeError:
        pass
    assert run_durable_step(store, DEFAULT_ORG_ID, investigation_id=inv_id, workflow_id=clear_wf, step_name="clear_step", fn=_flaky, worker_id="w2") == {"ok": True}
    print("OK Postgres clear-before-retry deleted failed step_run_id rows atomically")

    # 9. Real Postgres stale-worker fencing & D18 unknown-write protection
    t0 = datetime.now(timezone.utc)
    l1 = store_workflows.acquire_investigation_lease(store, DEFAULT_ORG_ID, inv_id, worker_id="w1", workflow_id="wf-l", ttl_seconds=1, now=t0)
    assert l1 is not None
    assert store_workflows.acquire_investigation_lease(store, DEFAULT_ORG_ID, inv_id, worker_id="w2", workflow_id="wf-l", ttl_seconds=30, now=t0) is None
    l2 = store_workflows.acquire_investigation_lease(store, DEFAULT_ORG_ID, inv_id, worker_id="w2", workflow_id="wf-l", ttl_seconds=30, now=t0 + timedelta(seconds=5))
    assert l2 is not None and l2["lease_epoch"] == l1["lease_epoch"] + 1
    try:
        store_workflows.claim_action_dispatch(
            store, DEFAULT_ORG_ID, action_id=f"act-stale-{run_tag}", investigation_id=inv_id,
            workflow_id="wf-l", worker_id="w1", lease_epoch=l1["lease_epoch"], now=t0 + timedelta(seconds=5),
        )
        raise AssertionError("stale worker should have raised StaleWorkerError")
    except StaleWorkerError:
        pass

    act_id = f"act-d18-{run_tag}"
    st, _ = store_workflows.claim_action_dispatch(
        store, DEFAULT_ORG_ID, action_id=act_id, investigation_id=inv_id,
        workflow_id="wf-l", worker_id="w2", lease_epoch=l2["lease_epoch"],
    )
    assert st == "claimed"
    second_calls = []
    rec = dispatch_external_write(
        store, DEFAULT_ORG_ID, action_id=act_id, investigation_id=inv_id,
        workflow_id="wf-l", worker_id="w2", lease_epoch=l2["lease_epoch"],
        send_fn=lambda: (second_calls.append(1), {"outcome": "succeeded"})[1],
    )
    assert rec["outcome"] == "unknown" and rec["reconcile_required"] is True and second_calls == []
    print("OK Postgres stale-worker fencing and D18 unknown-write protection verified")
finally:
    rt.close()
    shutdown_dbos()
"""


def main() -> int:
    db_url = _database_url()
    run_tag = uuid.uuid4().hex[:10]
    prop_id = f"prop-chk-{run_tag}"
    env = {"CHECK_RUN_TAG": run_tag, "CHECK_PROPOSAL_ID": prop_id}
    _run_in_connector(PHASE_1_CODE, db_url, env)
    _run_in_connector(PHASE_2_CODE, db_url, env)
    _run_in_connector(PHASE_3_DBOS_CODE, db_url, env)
    print("STATE CHECK OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
