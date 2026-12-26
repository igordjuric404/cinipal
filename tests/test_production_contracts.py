"""Production ASGI and persistence contracts, exercised against an isolated Postgres database."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from datetime import timedelta
from uuid import uuid4

import pytest
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from fastapi.testclient import TestClient

from app import audit, audit_retention, spend
from app.store import PostgresStore, create_org, investigation_start, investigations, ledger, migrate, revisions, sessions
from app.store import audit as audit_store
from app.store.db import now_utc
from control.app import create_app
from control.ingest.store import PostgresAlertStore, hash_ingest_token
from control.jobs.retention import run_retention
from control.settings import Settings
from control.store import PostgresAuthStore


@pytest.fixture
def production_store():
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        pytest.skip("Production contracts require an isolated Postgres database")
    migrate.apply_migrations(dsn)
    store = PostgresStore(dsn)
    org_id = create_org(store, f"production-contract-{uuid4()}")["id"]
    return store, org_id


def test_documented_runtime_and_maintenance_roles(production_store, monkeypatch):
    owner, org_id = production_store
    psql = shutil.which("psql")
    if not psql:
        pytest.skip("Applying the production grants requires psql")
    runtime, maintenance = (f"contract_{uuid4().hex}" for _ in range(2))
    password = uuid4().hex
    with psycopg.connect(owner.database_url) as conn:
        for role in (runtime, maintenance):
            conn.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))
    try:
        provisioning = Path(__file__).resolve().parents[1] / "db/provision-runtime.sql"
        subprocess.run([psql, "-X", "-d", owner.database_url, "-v", f"runtime_role={runtime}",
                        "-v", f"maintenance_role={maintenance}", "-f", str(provisioning)],
                       capture_output=True, check=True, timeout=20)
        runtime_dsn = make_conninfo(owner.database_url, user=runtime, password=password)
        prune_dsn = make_conninfo(owner.database_url, user=maintenance, password=password)
        monkeypatch.setenv("CINIPAL_RUNTIME_DATABASE_URL", runtime_dsn)
        monkeypatch.setenv("CINIPAL_AUDIT_MAINTENANCE_DATABASE_URL", prune_dsn)
        assert migrate.check_startup_schema(runtime_dsn) == []
        store = PostgresStore(runtime_dsn)
        accounts = PostgresAuthStore(store)
        user = accounts.create_local_user(org_id, "restricted@example.test", "unused", role="admin")
        accounts.set_org_sign_in(org_id, oidc_enabled=True)
        settings = Settings(dev_insecure_cookies=True)
        app = create_app(settings, accounts, org_id)
        with TestClient(app, base_url=settings.public_url) as client:
            client.cookies.set("cinipal_session", app.state.sessions.start(user, auth_method="local"))
            client.cookies.set("cinipal_csrf", "contract-csrf")
            started = client.post("/api/v1/investigations", json={"question": "What changed?"}, headers={
                "Origin": settings.public_url, "X-CSRF-Token": "contract-csrf",
            })
            assert started.status_code == 202, started.text
            assert client.get(f"/api/v1/investigations/{started.json()['id']}").status_code == 200
        with store.connection() as conn:
            assert conn.execute("SELECT count(*) AS n FROM audit_events WHERE org_id = %s AND activity_type = 'api.request'",
                                (org_id,)).fetchone()["n"] == 2
            assert not conn.execute("SELECT has_table_privilege(current_user, 'public.audit_events', 'UPDATE') AS allowed").fetchone()["allowed"]
        now = now_utc()
        old_time = now - timedelta(days=365)
        audit_store.insert_audit_events(store, [audit.from_legacy(org_id, "", "retention_run", {}, time=old_time).to_row()])
        result = audit_store.prune_audit_events(store, now - timedelta(days=31),
                                                maintenance_store=audit_retention.configured_maintenance_store())
        assert old_time.strftime("audit_events_%Y_%m_%d") in result["dropped_partitions"]
    finally:
        with psycopg.connect(owner.database_url) as conn:
            for role in (runtime, maintenance):
                conn.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
                conn.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))


def test_web_alert_and_browser_share_the_durable_queue(production_store):
    store, org_id = production_store
    accounts = PostgresAuthStore(store)
    user = accounts.create_local_user(org_id, "contract@example.test", "unused", role="admin")
    accounts.set_org_sign_in(org_id, oidc_enabled=True)
    alerts = PostgresAlertStore(store)
    token = "synthetic-webhook-token"
    connection = alerts.create_connection(org_id, name="Contract monitor", token_hash=hash_ingest_token(token))
    settings = Settings(dev_insecure_cookies=True)
    app = create_app(settings, accounts, org_id, alert_store=alerts)
    with TestClient(app, base_url=settings.public_url) as client:
        client.cookies.set("cinipal_session", app.state.sessions.start(user, auth_method="local"))
        client.cookies.set("cinipal_csrf", "contract-csrf")
        webhook = f"/hooks/alerts/{connection.id}"
        payload = {
            "id": "monitor-test-1", "action": "fire", "time": now_utc().isoformat(),
            "labels": {"alertname": "Synthetic alert", "severity": "warning", "password": "synthetic"},
        }
        delivered = client.post(webhook, json=payload, headers={"Authorization": f"Bearer {token}"})
        assert delivered.status_code == 200, delivered.text
        alert = delivered.json()["alerts"][0]
        assert alert["investigation_id"]
        repeated = client.post(webhook, json=payload, headers={"Authorization": f"Bearer {token}"})
        assert repeated.json()["duplicates"] == 1
        assert alerts.list_alerts(org_id)[0].labels["password"] == "[redacted]"

        started = client.post("/api/v1/investigations", json={"question": "What changed?"}, headers={
            "Origin": settings.public_url, "X-CSRF-Token": "contract-csrf",
        })
        assert started.status_code == 202, started.text
        investigation_id = started.json()["id"]
        detail = client.get(f"/api/v1/investigations/{investigation_id}")
        assert detail.json()["status"] == "queued"
        assert set(investigation_start.pending(store, org_id)) == {alert["investigation_id"], investigation_id}

        investigation = investigations.get_investigation(store, org_id, investigation_id)
        first = investigation_start.prepare(store, org_id, investigation)
        assert investigation_start.prepare(store, org_id, investigation)["session_id"] == first["session_id"]
        token = app.state.sessions.start(user, auth_method="oidc")
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}
        mcp = client.post("/mcp/v2", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                       "clientInfo": {"name": "contract-test", "version": "1"}},
        })
        assert mcp.status_code == 200, mcp.text
        assert mcp.json()["result"]["serverInfo"]["name"] == "Cinipal"
        listed = client.post("/mcp/v2", headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert {tool["name"] for tool in listed.json()["result"]["tools"]} >= {"read_investigation", "list_investigations"}


def test_durable_followup_and_retention_are_retry_safe(production_store):
    store, org_id = production_store
    inv = investigations.create_investigation(store, org_id)
    key = uuid4()
    options = {"question": "What changed?", "asked_by": str(uuid4()), "request_key": key}
    first = revisions.enqueue_followup(store, org_id, inv["id"], **options)
    assert revisions.enqueue_followup(store, org_id, inv["id"], **options)["id"] == first["id"]
    assert [row["id"] for row in revisions.pending_followups(store, org_id)] == [first["id"]]
    revisions.set_followup_answer(store, org_id, first["id"], "A deployment changed")
    assert revisions.list_followups(store, org_id, inv["id"])[0]["state"] == "answered"
    assert revisions.pending_followups(store, org_id) == []
    now = now_utc()
    investigations.update_investigation(store, org_id, inv["id"], status="closed", closed_at=now - timedelta(days=2))
    seen = []
    result = run_retention(store, org_id, remove_volume=lambda name: seen.append(name) or True, now=now + timedelta(seconds=1))
    assert result["volumes"] == 1
    assert len(seen) == 1
    assert run_retention(store, org_id, remove_volume=lambda name: seen.append(name) or True,
                         now=now + timedelta(hours=1))["volumes"] == 0


def test_completed_standalone_run_serves_scoped_evidence_and_expires_transcript(production_store):
    store, org_id = production_store
    accounts = PostgresAuthStore(store)
    owner = accounts.create_local_user(org_id, "evidence@example.test", "unused", role="admin")
    accounts.set_org_sign_in(org_id, oidc_enabled=True)
    inv = investigations.create_investigation(store, org_id, owner_id=owner.id, origin="web", name="Synthetic case")
    inv_id = inv["id"]
    evidence = ledger.add_evidence(store, org_id, inv_id, source="logs", query_text="synthetic query",
                                  result={"kind": "log", "summary": "Synthetic evidence"})
    revisions.insert_revision(store, org_id, inv_id, content={"root_cause": {"summary": "Demo"}}, reason="initial")
    requests = {"question": "What changed?", "asked_by": owner.id, "request_key": uuid4()}
    row = revisions.enqueue_followup(store, org_id, inv_id, **requests)
    revisions.set_followup_answer(store, org_id, row["id"], "A test deployment changed.")
    investigations.complete_channel_less(store, org_id, inv_id)
    closed_at = investigations.get_investigation(store, org_id, inv_id)["closed_at"]
    assert closed_at is not None

    settings = Settings(dev_insecure_cookies=True)
    app = create_app(settings, accounts, org_id)
    with TestClient(app, base_url=settings.public_url) as client:
        client.cookies.set("cinipal_session", app.state.sessions.start(owner, auth_method="local"))
        detail = client.get(f"/api/v1/investigations/{inv_id}")
        assert detail.json()["status"] == "completed"
        citation, = detail.json()["report"]["citations"]
        assert citation["investigation_id"] == inv_id
        assert client.get(f"/api/v1/investigations/{inv_id}/evidence/{evidence['id']}").json()["query"] == "synthetic query"

    now = closed_at + timedelta(days=32)
    active = sessions.create_session(store, org_id, inv_id, status="running", started_by="api")
    with store.transaction() as conn:
        conn.execute("UPDATE sessions SET updated_at = %s WHERE id = %s", (now, active["id"]))
    removed, forgotten = [], []
    result = run_retention(store, org_id, remove_volume=lambda name: removed.append(name),
                           forget_workflow=forgotten.append, now=now + timedelta(minutes=1))
    assert result["followup_transcripts"] == 1 and removed == []
    assert f"followup-{row['id']}" in forgotten
    retry = revisions.enqueue_followup(store, org_id, inv_id, **requests)
    assert retry["id"] == row["id"] and retry["question"] == "" and retry["answer"] is None


def test_stopped_review_cannot_be_approved(production_store):
    store, org_id = production_store
    inv = investigations.create_investigation(store, org_id, status="paused_spend")
    spend.set_caps(store, org_id, spend_cap_run=0)
    assert spend.review_at_boundary(store, org_id, inv["id"])[0] == "pending"
    assert spend.decide_review(store, org_id, inv["id"], approve=False, actor_id="operator")
    assert not spend.decide_review(store, org_id, inv["id"], approve=True, actor_id="reviewer")


def test_outbound_write_claim_survives_worker_process_exit(production_store, tmp_path):
    store, org_id = production_store
    inv = investigations.create_investigation(store, org_id)
    receipt = tmp_path / "provider-receipt"
    script = """
import os, sys
from pathlib import Path
from app.store import PostgresStore
from app.workflow import dispatch_external_write

org, inv, receipt, phase = sys.argv[1:]
def provider():
    with Path(receipt).open('a', encoding='utf-8') as output:
        output.write('accepted\\n')
    os._exit(71)

result = dispatch_external_write(PostgresStore(os.environ['DATABASE_URL']), org,
    action_id=f'contract-{inv}', investigation_id=inv, workflow_id=f'contract-{inv}',
    worker_id=phase, send_fn=provider)
assert result['reconcile_required'] and not result['dispatched_now']
"""
    command = [sys.executable, "-c", script, org_id, inv["id"], str(receipt)]
    interrupted = subprocess.run([*command, "first-worker"], capture_output=True, text=True, timeout=30)
    assert interrupted.returncode == 71, interrupted.stderr
    restarted = subprocess.run([*command, "replacement-worker"], capture_output=True, text=True, timeout=30)
    assert restarted.returncode == 0, restarted.stderr
    assert receipt.read_text().splitlines() == ["accepted"]
