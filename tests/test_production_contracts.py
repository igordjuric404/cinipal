"""Production ASGI and persistence contracts, exercised against an isolated Postgres database."""

import json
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


def test_public_sessions_mcp_and_knowledge_share_production_database(production_store):
    store, org_id = production_store
    accounts = PostgresAuthStore(store)
    admin = accounts.create_local_user(org_id, "public@example.test", "unused", role="admin")
    member = accounts.create_local_user(org_id, "other@example.test", "unused", role="member")
    accounts.set_org_sign_in(org_id, oidc_enabled=True)
    settings = Settings(dev_insecure_cookies=True)
    app = create_app(settings, accounts, org_id)
    with TestClient(app, base_url=settings.public_url) as client:
        client.cookies.set("cinipal_session", app.state.sessions.start(admin, auth_method="local"))
        client.cookies.set("cinipal_csrf", "contract-csrf")
        browser = {"Origin": settings.public_url, "X-CSRF-Token": "contract-csrf"}
        issued = client.post("/api/v1/keys", json={"kind": "personal"}, headers=browser)
        assert issued.status_code == 201, issued.text
        bearer = {"Authorization": f"Bearer {issued.json()['plain_key']}"}
        request = {"input": "What changed?", "idempotency_key": "synthetic"}
        response = client.post("/api/v1/sessions", json=request, headers=bearer)
        assert response.status_code == 201, response.text
        session_id, inv_id = response.json()["id"], response.json()["investigation_id"]
        repeated = client.post("/api/v1/sessions", json=request, headers=bearer)
        assert repeated.status_code == 200 and repeated.json()["id"] == session_id
        assert client.post("/api/v1/sessions", json={**request, "input": "Another question"}, headers=bearer).status_code == 409
        assert investigation_start.pending(store, org_id) == [inv_id]
        assert "messages" not in repeated.json()
        assert client.get(f"/api/v1/sessions/{session_id}", headers=bearer).json()["messages"] == [
            {"role": "user", "text": "What changed?"},
        ]
        started = client.post("/api/v1/investigations", json={"source": "Find the bottleneck"}, headers=bearer)
        assert started.status_code == 202 and started.json()["canvasUrl"].endswith(started.json()["canvasId"])
        assert client.get(f"/api/v1/investigations/{inv_id}", headers=bearer).json()["isComplete"] is False

        file_path = "/api/v1/knowledge/files/user_generated/contract.md"
        saved = client.put(file_path, content=b"Test record.", headers={
            **bearer, "If-None-Match": "*", "Content-Type": "text/markdown",
        })
        assert saved.status_code == 201, saved.text
        etag = saved.headers["etag"]
        assert client.get(f"{file_path}/content", headers=bearer).content == b"Test record."
        assert client.get(f"{file_path}/content", headers={**bearer, "If-None-Match": etag}).status_code == 304
        assert client.put(file_path, content=b"New content.", headers=bearer).status_code == 412
        assert client.delete(file_path, headers=bearer).status_code == 204

        mcp_header = {"Accept": "application/json, text/event-stream", "Authorization": (
            f"Bearer {app.state.sessions.start(member, auth_method='oidc')}"
        )}
        called = client.post("/mcp/v2", headers=mcp_header, json={
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "investigate", "arguments": {"source": "Synthetic workload question"}},
        })
        assert called.status_code == 200, called.text
        result = called.json()["result"]
        assert not result.get("isError", False), result
        created = result.get("structuredContent") or json.loads(result["content"][0]["text"])
        assert created["session_id"] and created["ui_url"].endswith(created["id"])
        assert investigations.get_investigation(store, org_id, created["id"])["investigation_mode"] == "triage"
        other = client.get(f"/api/v1/sessions/{session_id}", headers={
            "Authorization": f"Bearer {app.state.sessions.start(member, auth_method='oidc')}",
        })
        # REST uses cookies or personal keys; the MCP web session bearer is not accepted here.
        assert other.status_code == 401


def test_slack_unlink_clears_actor_and_pending_codes(production_store):
    store, org_id = production_store
    accounts = PostgresAuthStore(store)
    user = accounts.create_local_user(org_id, "slack-contract@example.test", "unused", role="admin")
    with store.transaction() as conn:
        conn.execute("UPDATE orgs SET slack_allowed_email_domains = ARRAY['example.test'] WHERE id = %s", (org_id,))
    settings = Settings(dev_insecure_cookies=True, connector_service_key="synthetic-connector-service")
    app = create_app(settings, accounts, org_id)
    with TestClient(app, base_url=settings.public_url) as client:
        client.cookies.set("cinipal_session", app.state.sessions.start(user, auth_method="local"))
        client.cookies.set("cinipal_csrf", "contract-csrf")
        browser = {"Origin": settings.public_url, "X-CSRF-Token": "contract-csrf"}
        actor = {"slack_user_id": "USYNTHETIC", "email": user.email}
        connector = {"Authorization": f"Bearer {settings.connector_service_key}"}
        resolve = "/api/v1/internal/slack/resolve"
        before = client.post(resolve, headers=connector, json=actor).json()
        assert before["mapped"] and not before["slack_confirmed"]
        url = "/api/v1/slack/identity"
        assert client.get(url).json()["items"][0]["confirmed_at"] is None
        code = client.post("/api/v1/slack/link-code", headers=browser).json()["code"]
        redeemed = client.post("/api/v1/internal/slack/link", headers=connector, json={**actor, "code": code})
        assert redeemed.status_code == 200, redeemed.text
        assert client.get(url).json()["items"][0]["confirmed_at"]
        unused = client.post("/api/v1/slack/link-code", headers=browser).json()["code"]
        unlinked = client.delete(url, headers=browser)
        assert unlinked.status_code == 200 and unlinked.json()["removed"] == 1
        assert client.get(url).json()["items"] == []
        assert not client.post(resolve, headers=connector, json=actor).json()["mapped"]
        assert client.post("/api/v1/internal/slack/link", headers=connector,
                           json={**actor, "code": unused}).status_code == 400
    assert audit_store.list_audit_events(store, org_id, activity_type="slack_identity_unlinked")


def test_postgres_verification_cap_is_atomic(production_store):
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timezone

    from app.backends import CODEX_DAILY_TURN_CAP, DailyTurnCounter

    store, org_id = production_store
    day = datetime(2045, 6, 23, tzinfo=timezone.utc)
    args = {"database_url": store.database_url, "org_id": org_id, "clock": lambda: day}
    counter = DailyTurnCounter(**args)
    for _ in range(CODEX_DAILY_TURN_CAP - 1):
        assert counter.check_and_increment("codex")[0]
    with ThreadPoolExecutor(max_workers=2) as workers:
        allowed = list(workers.map(lambda _: DailyTurnCounter(**args).check_and_increment("codex")[0], range(2)))
    assert sorted(allowed) == [False, True]


def test_shipped_browser_has_only_live_first_party_routes(production_store, tmp_path):
    import socket
    from threading import Thread
    from time import monotonic, sleep
    from urllib.parse import urlsplit

    import uvicorn

    from common.crypto import EnvelopeCrypto, LocalFileKekProvider
    from connectors.service import ConnectionService
    from connectors.store import PostgresConnectionStore
    from control.tests.oidc_provider import Provider
    from secrets_store import SecretStore

    dist = os.environ.get("CINIPAL_TEST_WEB_DIST")
    if not dist:
        pytest.skip("Set CINIPAL_TEST_WEB_DIST to the production Vite build")
    from playwright.sync_api import expect, sync_playwright

    assert (Path(dist) / "index.html").is_file()
    store, org_id = production_store
    accounts = PostgresAuthStore(store)
    accounts.set_org_sign_in(org_id, oidc_enabled=True)
    provider = Provider().start()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    settings = Settings(public_url=url, oidc_issuer=provider.issuer, oidc_client_id="cinipal",
                        dev_insecure_cookies=True, web_dist=Path(dist), kek=os.urandom(32))
    user = accounts.upsert_oidc_user(org_id, provider.issuer, "ada", "ada@example.test")
    accounts.set_user_role(org_id, user.id, "admin")
    secret_store = SecretStore(EnvelopeCrypto(LocalFileKekProvider(tmp_path / "browser.kek"), store), store)
    connections = PostgresConnectionStore(store.database_url)
    service = ConnectionService(connections, secret_store)
    app = create_app(settings, accounts, org_id, secret_store=secret_store, connection_store=connections,
                     connection_service=service)
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level="warning"))
    thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = monotonic() + 10
        while not server.started and monotonic() < deadline:
            sleep(0.05)
        assert server.started
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get("CINIPAL_TEST_CHROMIUM") or None)
            page = browser.new_page()
            mismatches = []
            expected_ui = [
                ("/actions", "Tool permissions"), ("/on-call", "Escalation criteria"),
                ("/integrations", "Integrations"), ("/settings/account", "Account management"),
                ("/settings", "Personalization"), ("/knowledge", "Knowledge"),
            ]

            def record_response(response):
                path = urlsplit(response.url).path
                if response.url.startswith(url + "/") and response.status in {404, 405} and path.startswith(("/api/", "/admin/")):
                    mismatches.append((response.request.method, path, response.status))

            page.on("response", record_response)
            page.goto(f"{url}/sign-in?return_to=/settings/account")
            page.get_by_role("link", name="Continue with single sign-on").click()
            page.get_by_role("link", name="ada@example.test").click()
            expect(page.get_by_role("heading", name="Account management")).to_be_visible()
            for path, heading in expected_ui:
                page.goto(url + path)
                expect(page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
                page.wait_for_load_state("networkidle")
            assert page.get_by_role("link", name="Workers", exact=True).count() == 0
            assert mismatches == []
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
        provider.stop()


def test_queue_runs_replay_through_worker_evidence_and_retention(production_store, monkeypatch):
    from time import monotonic, sleep
    from unittest.mock import MagicMock

    from app import investigation_dispatch, workflow
    from app.eventlog import EventLog
    from app.flow import Flow
    from dbos import DBOS
    from psycopg.conninfo import conninfo_to_dict
    from sqlalchemy import URL

    store, org_id = production_store
    dsn = conninfo_to_dict(store.database_url)
    host = dsn.get("host")
    system_dsn = URL.create(
        "postgresql", username=dsn.get("user"), password=dsn.get("password"),
        host=None if host and host.startswith("/") else host, port=int(dsn.get("port", "5432")),
        database=dsn.get("dbname"), query={"host": host} if host and host.startswith("/") else {},
    ).render_as_string(hide_password=False)
    accounts = PostgresAuthStore(store)
    user = accounts.create_local_user(org_id, "replay@example.test", "unused", role="admin")
    settings = Settings(dev_insecure_cookies=True)
    app = create_app(settings, accounts, org_id)
    flow = Flow(MagicMock(), "UBOT", "BBOT", EventLog(store=store, org_id=org_id), store=store, org_id=org_id)
    turns = []
    fixture = Path(__file__).resolve().parents[1] / "agent/fixtures/replay-triage.jsonl"
    replay = next(row for line in fixture.read_text().splitlines() if (row := json.loads(line))["type"] == "result")

    def turn(_cid, turn_name, _status_ts, inputs, *, investigation_id):
        turns.append(turn_name)
        ledger.add_evidence(store, org_id, investigation_id, source="logs", query_text="synthetic replay query",
                            result={"summary": "Replay evidence", "excerpt": "synthetic raw replay line"})
        return {"ok": True, "result": replay["structured_output"], "session_id": replay["session_id"]}

    monkeypatch.setattr(flow, "agent_turn", turn)
    try:
        workflow.init_dbos(system_dsn, dbos_system_schema=f"contract_{uuid4().hex}")
        with TestClient(app, base_url=settings.public_url) as client:
            client.cookies.set("cinipal_session", app.state.sessions.start(user, auth_method="local"))
            client.cookies.set("cinipal_csrf", "contract-csrf")
            started = client.post("/api/v1/investigations", json={"question": "Check the cache", "depth": "triage"},
                                  headers={"Origin": settings.public_url, "X-CSRF-Token": "contract-csrf"})
            assert started.status_code == 202, started.text
            inv_id = started.json()["id"]
            investigation_dispatch.dispatch(flow, inv_id)
            workflow_id = f"investigate-{inv_id}"
            deadline = monotonic() + 20
            current = DBOS.get_workflow_status(workflow_id)
            while current.status not in investigation_dispatch.TERMINAL_WORKFLOW and monotonic() < deadline:
                sleep(0.1)
                current = DBOS.get_workflow_status(workflow_id)
            assert current.status == "SUCCESS", current.status
            result = DBOS.retrieve_workflow(workflow_id).get_result()
            assert result["ok"] and turns == ["triage"], result
            assert not investigation_start.is_pending(store, org_id, inv_id)
            detail = client.get(f"/api/v1/investigations/{inv_id}").json()
            assert detail["status"] == "completed" and detail["followups_available"]
            [evidence] = detail["evidence"]
            assert evidence["summary"] == "Replay evidence"
            assert investigations.get_investigation(store, org_id, inv_id)["metered_as"] == "triage"
        snapshots = []
        run_retention(store, org_id, now=now_utc() + timedelta(hours=25),
                      remove_volume=lambda name: snapshots.append(name) or True)
        assert f"cinipal-agent-state-{inv_id}" in snapshots
    finally:
        workflow.shutdown_dbos()
        flow.workflow.close()


def test_aws_registry_connection_can_poll_and_revoke(production_store, monkeypatch, tmp_path):
    import boto3

    from app.alert_poller import AlertPollService
    from common.crypto import EnvelopeCrypto, LocalFileKekProvider
    from connectors.service import ConnectionService
    from connectors.store import PostgresConnectionStore
    from secrets_store import SecretStore

    store, org_id = production_store
    accounts = PostgresAuthStore(store)
    user = accounts.create_local_user(org_id, "cloudwatch@example.test", "unused", role="admin")
    connections = PostgresConnectionStore(store.database_url)
    secrets = SecretStore(EnvelopeCrypto(LocalFileKekProvider(tmp_path / "alerts.kek"), store), store)
    service = ConnectionService(connections, secrets)
    calls = []

    class Sts:
        def assume_role(self, **args):
            calls.append(("sts", args["ExternalId"]))
            return {"Credentials": {"AccessKeyId": "short-lived", "SecretAccessKey": "fixture",
                                    "SessionToken": "session"}}

    class CloudWatch:
        def describe_alarms(self, **args):
            calls.append(("cloudwatch", args))
            return {"MetricAlarms": [{"AlarmName": "QueuePressure", "StateValue": "ALARM",
                                      "StateUpdatedTimestamp": now_utc()}]}

    def aws_client(service_name, **kwargs):
        if service_name == "sts":
            return Sts()
        assert service_name == "cloudwatch" and kwargs["aws_session_token"] == "session"
        return CloudWatch()

    monkeypatch.setattr(boto3, "client", aws_client)
    settings = Settings(dev_insecure_cookies=True)
    app = create_app(settings, accounts, org_id, secret_store=secrets,
                     connection_store=connections, connection_service=service)
    with TestClient(app, base_url=settings.public_url) as client:
        client.cookies.set("cinipal_session", app.state.sessions.start(user, auth_method="local"))
        client.cookies.set("cinipal_csrf", "contract-csrf")
        headers = {"Origin": settings.public_url, "X-CSRF-Token": "contract-csrf"}
        registry = client.get("/api/v1/connections/capabilities").json()["items"]
        aws = next(item for item in registry if item["id"] == "aws")
        assert aws["intake"] == ["cloudwatch"] and aws["write"] == []
        created = client.post("/api/v1/connections", headers=headers, json={
            "plugin": "aws", "name": "AWS alarm poller", "config": {
                "account_id": "111111111111", "read_role_arn": "arn:aws:iam::111111111111:role/SyntheticReadOnly",
                "external_id": f"cinipal:{org_id}", "region": "eu-west-1", "environment": "contract",
            },
        })
        assert created.status_code == 200 and created.json()["health"] == "healthy", created.text
        connection_id = created.json()["id"]
        endpoint = client.post("/api/v1/alert-connections", headers=headers, json={
            "name": "CloudWatch intake", "kind": "cloudwatch", "poll_config": {"connection_id": connection_id},
        })
        assert endpoint.status_code == 201, endpoint.text
        poll = AlertPollService(app.state.alert_store, org_id, connection_store=connections, investigation_store=store)
        endpoint_id = endpoint.json()["id"]
        assert poll.execute_connection(endpoint_id).stored == 1
        revoked = client.post(f"/api/v1/connections/{connection_id}/credentials/revoke", headers=headers)
        assert revoked.status_code == 200, revoked.text
        assert poll.execute_connection(endpoint_id).status == "disabled"
        assert calls == [
            ("sts", f"cinipal:{org_id}"), ("cloudwatch", {"MaxRecords": 1}),
            ("sts", f"cinipal:{org_id}"), ("cloudwatch", {}),
        ]


def test_failed_alert_token_rotation_preserves_active_reference(production_store, monkeypatch, tmp_path):
    from api.errors import ApiError, ErrorCode
    from common.crypto import EnvelopeCrypto, LocalFileKekProvider
    from control.ingest.store import verify_ingest_token
    from secrets_store import SecretStore

    store, org_id = production_store
    accounts = PostgresAuthStore(store)
    user = accounts.create_local_user(org_id, "webhook@example.test", "unused", role="admin")
    alerts = PostgresAlertStore(store)
    secret_store = SecretStore(EnvelopeCrypto(LocalFileKekProvider(tmp_path / "webhook.kek"), store), store)
    settings = Settings(dev_insecure_cookies=True)
    app = create_app(settings, accounts, org_id, alert_store=alerts, secret_store=secret_store)
    with TestClient(app, base_url=settings.public_url) as client:
        client.cookies.set("cinipal_session", app.state.sessions.start(user, auth_method="local"))
        client.cookies.set("cinipal_csrf", "contract-csrf")
        headers = {"Origin": settings.public_url, "X-CSRF-Token": "contract-csrf"}
        api_url = "/api/v1/alert-connections"
        payload = {"name": "Generic test"}
        made = client.post(api_url, headers=headers, json=payload)
        assert made.status_code == 201, made.text
        id_ = made.json()["id"]
        original = alerts.get_connection(org_id, id_)
        token = made.json()["token"]
        assert original.token_ref and verify_ingest_token(token, original.token_hash)
        assert client.post(api_url, headers=headers, json=payload).status_code == 409

        def fail_swap(*args, **kwargs):
            raise ApiError(ErrorCode.unavailable, "Synthetic storage failure.")

        with monkeypatch.context() as failure:
            failure.setattr(alerts, "rotate_connection_token", fail_swap)
            assert client.post(f"{api_url}/{id_}/rotate-token", headers=headers).status_code == 503
        assert alerts.get_connection(org_id, id_).token_ref == original.token_ref
        assert secret_store.get_for_use(original.token_ref, "tool_server", org_id=org_id) == token.encode()
        with store.connection() as conn:
            assert conn.execute("SELECT count(*) AS n FROM secrets WHERE org_id = %s", (org_id,)).fetchone()["n"] == 1

        new = client.post(f"{api_url}/{id_}/rotate-token", headers=headers)
        assert new.status_code == 200, new.text
        swapped = alerts.get_connection(org_id, id_)
        assert swapped.token_ref != original.token_ref
        assert secret_store.repo.get_by_id(original.token_ref).status == "previous"
        assert verify_ingest_token(new.json()["token"], swapped.token_hash)
        assert not verify_ingest_token(token, swapped.token_hash)


def test_followup_dispatch_obeys_capacity_and_skips_the_blocked_prefix(production_store):
    store, org_id = production_store
    actor = str(uuid4())
    active = []
    # Twenty-five requests behind running work occupy the entire first page.
    for index in range(sessions.MAX_ACTIVE_SESSIONS):
        inv = investigations.create_investigation(store, org_id, name=f"Busy {index}")
        active.append(sessions.create_session(store, org_id, inv["id"], agent_session_id=f"agent-{index}"))
        for _ in range(2):
            revisions.enqueue_followup(store, org_id, inv["id"], question="Waiting", asked_by=actor, request_key=uuid4())
    target = investigations.create_investigation(store, org_id, name="Ready")
    idle = sessions.create_session(store, org_id, target["id"], status="idle", agent_session_id="ready")
    followup = revisions.enqueue_followup(store, org_id, target["id"], question="Ready", asked_by=actor, request_key=uuid4())
    assert [row["id"] for row in revisions.pending_followups(store, org_id)] == [followup["id"]]
    with pytest.raises(sessions.SessionCapacityError):
        revisions.reserve_followup_session(store, org_id, followup["id"])
    assert sessions.get_session(store, org_id, idle["id"])["status"] == "idle"
    sessions.transition_session(store, org_id, active[-1]["id"], "idle")
    reserved = revisions.reserve_followup_session(store, org_id, followup["id"])
    assert reserved["id"] == idle["id"] and reserved["status"] == "follow_up_running"
    assert revisions.reserve_followup_session(store, org_id, followup["id"])["id"] == reserved["id"]


def test_terminal_workflow_releases_failed_session_and_preserves_live_work(production_store, monkeypatch):
    from types import SimpleNamespace

    from app import investigation_dispatch
    from app.eventlog import EventLog

    store, org_id = production_store
    ids = {}
    for workflow_state in ("ERROR", "PENDING"):
        row = investigations.create_investigation(store, org_id, name=workflow_state)
        session = sessions.create_session(store, org_id, row["id"])
        investigation_start.enqueue(store, org_id, row["id"], session_id=session["id"])
        investigation_start.mark_dispatched(store, org_id, row["id"])
        ids[workflow_state] = (row["id"], session["id"])
    with store.transaction() as conn:
        conn.execute("UPDATE sessions SET updated_at = now() - interval '2 hours' WHERE org_id = %s", (org_id,))
    statuses = {f"investigate-{inv_id}": SimpleNamespace(status=state) for state, (inv_id, _) in ids.items()}
    monkeypatch.setattr(investigation_dispatch.DBOS, "get_workflow_status", statuses.get)
    flow = SimpleNamespace(store=store, org_id=org_id, events=EventLog(store=store, org_id=org_id))
    investigation_dispatch.reconcile_stalled_sessions(flow)
    for state, (inv_id, session_id) in ids.items():
        inv = investigations.get_investigation(store, org_id, inv_id)
        session = sessions.get_session(store, org_id, session_id)
        if state == "ERROR":
            assert inv["status"] == session["status"] == "failed" and inv["closed_at"]
        else:
            assert inv["status"] == "open" and session["status"] == "running"
