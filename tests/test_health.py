import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from app.store import MemoryStore
from connectors.base import ConfigValidationError, ConnectorPlugin, HealthResult, ToolDef
from connectors.health import check_connections
from connectors.service import ConnectionService
from connectors.store import InMemoryConnectionStore
from control.app import create_app
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore
from secrets_store import SecretStore
from tools.registry import InMemoryToolRegistry, ToolKind, ToolSpec
from tools.server import ConnectorReadOutput, ToolServer

ORG = DEFAULT_ORG_ID
NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
MARKER = "connection-health-test-marker"


class ProbePlugin(ConnectorPlugin):
    plugin_id = "probe"
    ok = False
    kind = "read"

    def health(self, config, secrets):
        return HealthResult(self.ok, f"probe received {secrets.get('read', b'').decode()}", 8)

    def tools(self):
        return [ToolDef("probe_read", self.kind, headers={"Authorization": "Bearer $.load.TOKEN"})]

    def test_query(self):
        return "probe_read", {}


@pytest.fixture
def setup(tmp_path):
    connections = InMemoryConnectionStore()
    row = connections.create_connection(ORG, "Probe", "probe", (), {"base_url": "https://probe.example"})
    connections.add_destination(ORG, row.id, host="probe.example", port=443, scheme="https", approved_by=ORG)
    store = MemoryStore()
    secret = SecretStore(EnvelopeCrypto(LocalFileKekProvider(tmp_path / "test.kek")), store)
    secret.put(ORG, row.id, "read", MARKER)
    plugin = ProbePlugin()
    registry = InMemoryToolRegistry()
    calls = []
    output = ConnectorReadOutput(f"upstream echoed {MARKER}", 3)

    def handler(ctx):
        calls.append(ctx)
        return output

    server = ToolServer(
        tool_registry=registry, evidence_store=store, connection_store=connections, secret_store=secret,
        plugins={"probe": plugin}, connectors={"probe_read": handler},
    )
    auth = MemoryAuthStore()
    auth.set_org_sign_in(ORG, local_sign_in_enabled=True)
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path,
                        connector_service_key="synthetic-service-key")
    app = create_app(settings, auth, ORG, clock=lambda: NOW, connection_store=connections,
                     connection_test_query=server.test_query,
                     connection_service=ConnectionService(connections, secret, {"probe": plugin}))
    client = TestClient(app, base_url="http://localhost:3100")
    auth.create_local_user(ORG, "admin@example.test", hash_password("test-password"), role="admin")
    client.get("/auth/providers")
    csrf = {"X-CSRF-Token": client.cookies["cinipal_csrf"]}
    assert client.post("/auth/local/login", json={"email": "admin@example.test", "password": "test-password"},
                       headers=csrf).status_code == 200
    csrf = {"X-CSRF-Token": client.cookies["cinipal_csrf"]}
    return connections, row, plugin, secret, registry, server, store, calls, client, csrf


@pytest.mark.parametrize(("ok", "age", "badge"), [
    (None, 0, "grey"), (True, 600, "green"), (False, 0, "red"), (True, 601, "amber"), (False, 601, "amber"),
])
def test_connection_health_badge(setup, monkeypatch, ok, age, badge):
    monkeypatch.setenv("CONNECTION_HEALTH_S", "300")
    connections, row, *_, client, _ = setup
    checked = NOW - timedelta(seconds=age)
    if ok is not None:
        connections.record_health(ORG, row.id, ok=ok, detail_redacted="checked", latency_ms=1, checked_at=checked)
    response = client.get(f"/connections/{row.id}/health")
    assert response.status_code == 200
    assert response.json() == {
        "ok": ok, "checked_at": checked.isoformat() if ok is not None else None,
        "detail_redacted": "checked" if ok is not None else None, "badge": badge,
    }


def test_periodic_failure_records_health_and_changes_status(setup):
    connections, row, plugin, secret, *_ = setup
    connections.record_health(ORG, row.id, ok=True, detail_redacted="before probe", latency_ms=0, status="healthy")
    check_connections(ConnectionService(connections, secret, {"probe": plugin}))
    assert connections.get_connection(row.id, org_id=ORG).status == "unhealthy"
    result = connections.latest_health(ORG, row.id)
    assert result.ok is False
    assert result.latency_ms == 8
    assert "probe received" in result.detail_redacted
    assert MARKER not in result.detail_redacted


def test_write_test_query_rejected_at_plugin_registration():
    plugin = ProbePlugin()
    plugin.kind = "write"
    with pytest.raises(ConfigValidationError, match="declared read tool"):
        ToolServer(tool_registry=InMemoryToolRegistry(), evidence_store=MemoryStore(), plugins={"probe": plugin})


def test_query_redacts_and_records_connection_without_evidence(setup):
    connections, row, _, _, _, _, store, calls, client, csrf = setup
    connections.record_health(ORG, row.id, ok=True, detail_redacted="ok", latency_ms=0, status="healthy")
    result = client.post(f"/api/v1/connections/{row.id}/test-query", headers=csrf)
    assert result.status_code == 200, result.text
    assert result.json() == {
        "status": "ok", "row_count": 3, "preview": "upstream echoed [redacted]",
        "latency_ms": result.json()["latency_ms"],
    }
    assert result.json()["latency_ms"] >= 0
    assert len(calls) == 1
    assert calls[0].investigation_id is None
    assert calls[0].connection_id == row.id
    assert calls[0].headers == {"Authorization": f"Bearer {MARKER}"}
    audit, = [event for event in store.db.audit_events.values() if event["activity_type"] == "connection_test_query"]
    assert audit["integration_key"] == row.id
    assert audit["investigation_id"] is None
    assert not store.db.evidence


def test_unhealthy_connection_refused_before_tool_dispatch(setup):
    connections, row, _, _, registry, _, _, calls, client, csrf = setup
    connections.record_health(ORG, row.id, ok=False, detail_redacted="failed", latency_ms=1, status="unhealthy")
    response = client.post(f"/connections/{row.id}/test-query", headers=csrf)
    assert response.status_code == 412
    assert calls == []
    assert registry.list_tools(ORG) == []


def test_tool_server_refuses_a_registered_write_even_with_read_declaration(setup):
    connections, row, _, _, registry, server, *_, calls, _, _ = setup
    connections.record_health(ORG, row.id, ok=True, detail_redacted="ok", latency_ms=0, status="healthy")
    registry.register(ToolSpec(org_id=ORG, connection_id=row.id, name="probe_read", kind=ToolKind.WRITE))
    assert server.test_query(ORG, row.id, str(uuid4()))["status"] == "refused"
    assert registry.find_by_name(ORG, row.id, "probe_read").kind == ToolKind.WRITE
    assert calls == []


def test_internal_health_route_requires_service_key(setup):
    connections, row, _, _, _, _, _, _, client, _ = setup
    connections.record_health(ORG, row.id, ok=True, detail_redacted="ok", latency_ms=0, status="healthy")
    url = "/api/v1/internal/connections/health"
    assert client.post(url).status_code == 401
    assert connections.get_connection(row.id, org_id=ORG).status == "healthy"
    assert client.post(url, headers={"Authorization": "Bearer synthetic-service-key"}).status_code == 200
    assert connections.get_connection(row.id, org_id=ORG).status == "unhealthy"


def test_preflight_output_with_stub_api(monkeypatch):
    connection_id = str(uuid4())
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append((self.path, self.headers.get("Authorization")))
            if self.path == "/connections":
                payload = f'{{"items":[{{"id":"{connection_id}","status":"healthy"}}]}}'
            else:
                payload = '{"badge":"green"}'
            self.send_response(200)
            self.end_headers()
            self.wfile.write(payload.encode())

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        monkeypatch.setenv("CINIPAL_HEALTH_API_URL", f"http://127.0.0.1:{server.server_port}")
        monkeypatch.setenv("CINIPAL_HEALTH_API_KEY", "synthetic-admin-key")
        try:
            result = subprocess.run(
                [sys.executable, "scripts/health_check.py", "--preflight"], capture_output=True, text=True, timeout=10,
            )
        finally:
            server.shutdown()
            thread.join()
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        f"Connection health: {connection_id} green", "Connection health: 1 checked, 0 failed or stale",
    ]
    assert calls == [
        ("/connections", "Bearer synthetic-admin-key"),
        (f"/connections/{connection_id}/health", "Bearer synthetic-admin-key"),
    ]
