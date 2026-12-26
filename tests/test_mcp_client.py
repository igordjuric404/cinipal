"""M02-12: MCP client, tool discovery, health and the provider allowlist. Stub servers on 127.0.0.1 only."""

import json
import socket
import tempfile
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import uvicorn
from mcp.server.fastmcp import FastMCP

from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from connectors.plugins import built_in_plugins
from connectors.service import ConnectionService, ConnectionValidationError
from connectors.store import InMemoryConnectionStore
from secrets_store.store import MemorySecretRepo, SecretStore
from tools.mcp_auth import EXPIRY_MARGIN_S, OAUTH_TOKEN_SECRET_NAME, OAuthAuth, OAuthSecrets
from tools.mcp_client import SSE, STREAMABLE_HTTP, McpClient, McpError, refresh_period_s
from tools.mcp_config import normalize_mcp_config, require_https_endpoint
from tools.mcp_servers import MemoryMcpServerStore
from tools.mcp_sync import McpSync
from tools.registry import InMemoryToolRegistry, ToolKind, ToolPermission

ORG = "00000000-0000-4000-8000-000000000001"
ADMIN = "00000000-0000-4000-8000-0000000000aa"
HOST = "127.0.0.1"


def allow(_url):
    pass


@contextmanager
def sdk_server(transport, *, json_response=False, tools=True):
    """A real MCP server from the official SDK. Yields its URL."""
    mcp = FastMCP("stub", host=HOST, json_response=json_response)
    if tools:
        @mcp.tool()
        def echo(text: str) -> str:
            return f"echo {text}"

    app = mcp.sse_app() if transport == SSE else mcp.streamable_http_app()
    sock = socket.socket()
    sock.bind((HOST, 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="critical", timeout_graceful_shutdown=1))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        while not server.started:
            assert thread.is_alive()
            time.sleep(0.01)
        yield f"http://{HOST}:{sock.getsockname()[1]}{'/sse' if transport == SSE else '/mcp'}"
    finally:
        server.should_exit = True
        thread.join(5)
        sock.close()


@contextmanager
def stub_server(*, tools=("echo",), list_status=200, list_error=None, redirect=None, pages=False):
    """A minimal JSON Streamable HTTP server with controllable failures. Yields (url, state)."""
    state = {"methods": [], "tools": list(tools), "list_status": list_status, "redirect": redirect}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            method = message.get("method")
            state["methods"].append(method)
            if state["redirect"]:
                return self._send(307, headers={"Location": state["redirect"]})
            if "id" not in message:
                return self._send(202)
            reply = {"jsonrpc": "2.0", "id": message["id"], "result": {}}
            if method == "tools/list":
                if state["list_status"] != 200:
                    return self._send(state["list_status"])
                names = state["tools"]
                entries = [item if isinstance(item, dict) else {"name": item} for item in names]
                if list_error:
                    reply = {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -1, "message": list_error}}
                elif pages and not message["params"]:
                    reply["result"] = {"tools": [entries[0]], "nextCursor": "2"}
                else:
                    reply["result"] = {"tools": entries[1:] if pages else entries}
            self._send(200, json.dumps(reply).encode(), {"Content-Type": "application/json"})

        def _send(self, status, body=b"", headers=None):
            self.send_response(status)
            for name, value in {**(headers or {}), "Content-Length": str(len(body))}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer((HOST, 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://{HOST}:{server.server_port}/mcp", state
    finally:
        server.shutdown()
        server.server_close()


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def setup(url, *, transport=STREAMABLE_HTTP, allowed=(HOST,)):
    connections = InMemoryConnectionStore()
    for host in allowed:
        connections.add_mcp_host(ORG, host, added_by=ADMIN)
    row = connections.create_connection(ORG, "ext", "mcp", (), {"url": url, "transport": transport})
    connections.add_destination(ORG, row.id, host=HOST, port=int(url.split(":")[2].split("/")[0]),
                                scheme="http", approved_by=ADMIN)
    registry = InMemoryToolRegistry()
    clock = Clock()
    return connections, registry, McpSync(connections, registry, refresh_s=600, clock=clock), clock, row.id


def state_of(connections, connection_id):
    health = connections.latest_health(ORG, connection_id)
    return connections.get_connection(connection_id).status, health.detail_redacted


def service_for(connections):
    kek = Path(tempfile.mkdtemp(prefix="cinipal-mcp-test-")) / "test.kek"
    secrets = SecretStore(EnvelopeCrypto(LocalFileKekProvider(kek)), MemorySecretRepo())
    return ConnectionService(connections, secrets, built_in_plugins())


def save(service, url, **kwargs):
    return service.save(ORG, name="ext", plugin_id="mcp",
                        config={"url": url, "transport": STREAMABLE_HTTP, "auth": {"type": "none"}}, **kwargs)


@pytest.mark.parametrize("transport,json_response", [(STREAMABLE_HTTP, False), (STREAMABLE_HTTP, True), (SSE, False)])
def test_connects_lists_and_calls_a_tool(transport, json_response):
    with sdk_server(transport, json_response=json_response) as url:
        with McpClient(url, transport, check_url=allow, timeout_s=5) as client:
            assert [tool["name"] for tool in client.list_tools()] == ["echo"]
            assert client.list_tools()[0]["inputSchema"]["required"] == ["text"]
            assert client.call("echo", {"text": "hi"})["content"][0]["text"] == "echo hi"


@pytest.mark.parametrize("transport", [STREAMABLE_HTTP, SSE])
def test_sync_registers_discovered_tools_as_write(transport):
    with sdk_server(transport) as url:
        connections, registry, sync, _clock, connection_id = setup(url, transport=transport)
        sync.run_due()
    assert state_of(connections, connection_id) == ("healthy", "tools/list returned 1 tools")
    tool = registry.find_by_name(ORG, connection_id, "echo")
    assert (tool.kind, tool.permission) == (ToolKind.WRITE, ToolPermission.NEEDS_APPROVAL)


def test_lists_on_first_connect_and_again_after_the_refresh_interval():
    with stub_server() as (url, state):
        _connections, registry, sync, clock, connection_id = setup(url)
        for now in (0, 599):
            clock.now = now
            sync.run_due()
        assert state["methods"] == ["initialize", "notifications/initialized", "tools/list"]
        state["tools"].append("second")
        clock.now = 600
        sync.run_due()
        assert state["methods"].count("tools/list") == 2
        assert registry.find_by_name(ORG, connection_id, "second") is not None


def test_refresh_keeps_a_stored_classification():
    with stub_server() as (url, _state):
        _connections, registry, sync, clock, connection_id = setup(url)
        sync.run_due()
        registry.classify({"org_id": ORG, "connection_id": connection_id, "name": "echo"}, ToolKind.READ)
        clock.now = 600
        sync.run_due()
    assert registry.find_by_name(ORG, connection_id, "echo").kind is ToolKind.READ


def test_refresh_period_comes_from_the_environment(monkeypatch):
    monkeypatch.delenv("MCP_REFRESH_S", raising=False)
    monkeypatch.delenv("MCP_TOOLS_REFRESH_S", raising=False)
    assert refresh_period_s() == 900
    monkeypatch.setenv("MCP_TOOLS_REFRESH_S", "30")
    assert refresh_period_s() == 30
    monkeypatch.setenv("MCP_TOOLS_REFRESH_S", "0")
    with pytest.raises(ValueError):
        refresh_period_s()


def test_follows_tool_list_pages():
    with stub_server(tools=("a", "b"), pages=True) as (url, _state):
        with McpClient(url, STREAMABLE_HTTP, check_url=allow, timeout_s=5) as client:
            assert [tool["name"] for tool in client.list_tools()] == ["a", "b"]


@pytest.mark.parametrize("stub,reason", [
    ({"list_status": 500}, "HTTP 500"),
    ({"list_error": "boom"}, "boom"),
    ({"tools": ()}, "returned 0 tools"),
])
def test_failed_or_empty_listing_makes_the_connection_unhealthy(stub, reason):
    with stub_server(**stub) as (url, _state):
        connections, _registry, sync, _clock, connection_id = setup(url)
        sync.run_due()
        status, detail = state_of(connections, connection_id)
        assert status == "unhealthy" and reason in detail

        saved = save(service_for(connections), url, connection_id=connection_id)
    assert saved.ok is False and saved.connection.status == "unhealthy" and reason in saved.error


def test_timeout_makes_the_connection_unhealthy():
    listener = socket.socket()
    listener.bind((HOST, 0))
    listener.listen()
    try:
        connections, registry, _sync, _clock, connection_id = setup(f"http://{HOST}:{listener.getsockname()[1]}/mcp")
        McpSync(connections, registry, timeout_s=0.2).run_due()
    finally:
        listener.close()
    status, detail = state_of(connections, connection_id)
    assert status == "unhealthy" and "Timeout" in detail


def test_host_not_on_the_allowlist_is_refused_on_save():
    connections = InMemoryConnectionStore()
    with stub_server() as (url, state):
        with pytest.raises(ConnectionValidationError, match="allowlist"):
            save(service_for(connections), url)
        assert connections.list_connections(ORG) == [] and state["methods"] == []

        connections.add_mcp_host(ORG, HOST, added_by=ADMIN)
        saved = save(service_for(connections), url)
    assert saved.ok is True and saved.connection.status == "healthy"


def test_allowlist_of_another_org_does_not_count():
    connections = InMemoryConnectionStore()
    connections.add_mcp_host("00000000-0000-4000-8000-000000000002", HOST, added_by=ADMIN)
    with pytest.raises(ConnectionValidationError, match="allowlist"):
        save(service_for(connections), "http://127.0.0.1:1/mcp")


def test_host_removed_from_the_allowlist_is_refused_on_connect():
    with stub_server() as (url, state):
        connections, _registry, sync, clock, connection_id = setup(url)
        sync.run_due()
        connections.remove_mcp_host(ORG, HOST)
        sent = len(state["methods"])
        clock.now = 600
        sync.run_due()
        status, detail = state_of(connections, connection_id)
        assert status == "unhealthy" and "allowlist" in detail
        assert service_for(connections).check_health(ORG, connection_id).ok is False
        assert len(state["methods"]) == sent


def test_connect_requires_an_approved_destination():
    with stub_server() as (url, state):
        connections, _registry, sync, _clock, connection_id = setup(url)
        connections.destinations.clear()
        sync.run_due()
    status, detail = state_of(connections, connection_id)
    assert status == "unhealthy" and "DestinationNotApprovedError" in detail and state["methods"] == []


def test_redirect_to_a_host_not_on_the_allowlist_is_refused():
    with stub_server() as (target, target_state):
        elsewhere = target.replace(HOST, "localhost")
        with stub_server(redirect=elsewhere) as (url, _state):
            connections, _registry, sync, _clock, connection_id = setup(url)
            sync.run_due()
            status, detail = state_of(connections, connection_id)
            assert status == "unhealthy" and "host localhost is not on the trusted MCP server allowlist" in detail

            with pytest.raises(PermissionError):
                service_for(connections).plugin_for("mcp").for_connection(connections, ORG).check_url(elsewhere)
            saved = save(service_for(connections), url, connection_id=connection_id)
            assert saved.ok is False and "localhost" in saved.error
        assert target_state["methods"] == []


def test_redirect_within_the_allowlist_is_followed():
    with stub_server() as (target, _target_state):
        with stub_server(redirect=target) as (url, _state):
            with McpClient(url, STREAMABLE_HTTP, check_url=allow, timeout_s=5) as client:
                assert [tool["name"] for tool in client.list_tools()] == ["echo"]


def test_dead_session_is_reopened_for_a_listing():
    with stub_server() as (url, state):
        with McpClient(url, STREAMABLE_HTTP, check_url=allow, timeout_s=5) as client:
            client.list_tools()
            client._post_url = "http://127.0.0.1:1/gone"
            assert [tool["name"] for tool in client.list_tools()] == ["echo"]
    assert state["methods"].count("initialize") == 2


def test_server_that_never_answers_is_an_error():
    with stub_server(redirect="/mcp") as (url, _state):
        with McpClient(url, STREAMABLE_HTTP, check_url=allow, timeout_s=5) as client:
            with pytest.raises(McpError, match="redirected too many times"):
                client.list_tools()


# --- M11-11: connect defaults, health recovery, timeout result, auth headers, refresh, HTTPS ---

def _mcp_service(connections=None):
    connections = connections or InMemoryConnectionStore()
    connections.add_mcp_host(ORG, HOST, added_by=ADMIN)
    servers = MemoryMcpServerStore()
    kek = Path(tempfile.mkdtemp(prefix="cinipal-mcp-m11-")) / "test.kek"
    secrets = SecretStore(EnvelopeCrypto(LocalFileKekProvider(kek)), MemorySecretRepo())
    service = ConnectionService(connections, secrets, built_in_plugins(), mcp_servers=servers)
    return service, connections, servers, secrets


def test_config_without_auth_type_is_stored_as_token():
    with stub_server() as (url, _state):
        service, connections, servers, _secrets = _mcp_service()
        result = service.save(
            ORG, name="ext", plugin_id="mcp",
            config={"url": url, "transport": STREAMABLE_HTTP},
            credentials={"mcp_auth": "tok-MARKER"},
        )
        row = connections.get_connection(result.connection.id)
        stored = servers.get(ORG, row.id)
    assert row.config["auth_type"] == "token"
    assert stored is not None and stored.auth_type == "token"
    assert stored.tool_call_timeout_ms == 30000


def test_unknown_auth_type_is_rejected():
    connections = InMemoryConnectionStore()
    connections.add_mcp_host(ORG, HOST, added_by=ADMIN)
    service, *_ = _mcp_service(connections)
    with pytest.raises(ConnectionValidationError, match="auth_type"):
        service.save(
            ORG, name="ext", plugin_id="mcp",
            config={"url": f"http://{HOST}:1/mcp", "transport": STREAMABLE_HTTP, "auth_type": "basic"},
        )
    assert connections.list_connections(ORG) == []


def test_tool_call_timeout_defaults_and_rejects_300001():
    assert normalize_mcp_config({"url": "https://mcp.example/mcp", "transport": STREAMABLE_HTTP,
                                 "auth": {"type": "none"}})["tool_call_timeout_ms"] == 30000
    with pytest.raises(ValueError, match="tool_call_timeout_ms"):
        normalize_mcp_config({"url": "https://mcp.example/mcp", "transport": STREAMABLE_HTTP,
                              "auth": {"type": "none"}, "tool_call_timeout_ms": 300001})
    connections = InMemoryConnectionStore()
    connections.add_mcp_host(ORG, HOST, added_by=ADMIN)
    service, *_rest = _mcp_service(connections)
    with pytest.raises(ConnectionValidationError, match="tool_call_timeout_ms"):
        service.save(
            ORG, name="ext", plugin_id="mcp",
            config={"url": f"http://{HOST}:1/mcp", "transport": STREAMABLE_HTTP,
                    "auth": {"type": "none"}, "tool_call_timeout_ms": 300001},
        )


def test_a_slow_tools_call_returns_a_timeout_result():
    from tests.test_mcp_timeout import slow_server
    with slow_server(delay=2.0) as (url, calls):
        with McpClient(url, STREAMABLE_HTTP, check_url=allow, timeout_s=5, call_timeout_ms=200) as client:
            result = client.call("slow")
    assert result["timeout"] is True and result["isError"] is True
    assert "timed out after 200 ms" in result["error"]
    assert calls == ["slow"]


def test_empty_list_is_unhealthy_and_the_next_success_is_healthy():
    with stub_server(tools=()) as (url, state):
        connections, _registry, sync, clock, connection_id = setup(url)
        servers = MemoryMcpServerStore()
        sync._mcp_servers = servers
        sync.run_due()
        status, detail = state_of(connections, connection_id)
        assert status == "unhealthy" and "returned 0 tools" in detail
        state["tools"] = ["echo"]
        clock.now = 600
        sync.run_due()
        status, detail = state_of(connections, connection_id)
        assert status == "healthy" and "returned 1 tools" in detail
        stored = servers.get(ORG, connection_id)
        assert stored is not None and stored.health == "healthy"


def test_transport_error_is_unhealthy_until_a_later_refresh_succeeds():
    with stub_server(list_status=500) as (url, state):
        connections, _registry, sync, clock, connection_id = setup(url)
        sync.run_due()
        assert state_of(connections, connection_id)[0] == "unhealthy"
        state["list_status"] = 200
        clock.now = 600
        sync.run_due()
        assert state_of(connections, connection_id)[0] == "healthy"


@pytest.mark.parametrize("auth,header,expected,secret", [
    ({"type": "token", "token": "$.load.TOKEN"}, "Authorization", "Bearer mcp-secret-MARKER-5b1e", True),
    ({"type": "custom_header", "header": "X-Api-Key", "value": "$.load.TOKEN"}, "X-Api-Key",
     "mcp-secret-MARKER-5b1e", True),
    ({"type": "none"}, None, None, False),
])
def test_each_header_auth_method_sends_the_right_header(auth, header, expected, secret):
    from tests.test_mcp_auth import stub_server as auth_stub
    with auth_stub() as stub:
        service, connections, _servers, _secrets = _mcp_service()
        result = service.save(
            ORG, name="ext", plugin_id="mcp",
            config={"url": stub.url, "transport": STREAMABLE_HTTP, "auth": auth},
            credentials={"mcp_auth": "mcp-secret-MARKER-5b1e"} if secret else None,
        )
        connections.add_destination(ORG, result.connection.id, host=HOST,
                                    port=int(stub.url.split(":")[2].split("/")[0]),
                                    scheme="http", approved_by=ADMIN)
        sync = McpSync(connections, InMemoryToolRegistry(), secret_store=service.secret_store, refresh_s=600)
        sync.run_due()
        headers = stub.headers()
    assert result.health.ok
    if header is None:
        assert all("Authorization" not in item for item in headers)
    else:
        assert headers and all(item[header] == expected for item in headers)


def test_oauth_token_within_60s_of_expiry_is_refreshed():
    from tests.test_mcp_auth import stub_server as auth_stub

    class WallClock:
        now = 1_000.0

        def __call__(self):
            return self.now

    clock = WallClock()
    with auth_stub() as stub:
        service, connections, _servers, secrets = _mcp_service()
        saved = service.save(
            ORG, name="ext", plugin_id="mcp",
            config={"url": stub.url, "transport": STREAMABLE_HTTP, "auth": {"type": "oauth"}},
        )
        connections.add_destination(ORG, saved.connection.id, host=HOST,
                                    port=int(stub.url.split(":")[2].split("/")[0]),
                                    scheme="http", approved_by=ADMIN)
        store = OAuthSecrets(secrets, ORG, saved.connection.id)
        store.save(OAUTH_TOKEN_SECRET_NAME, {
            "server_url": stub.url, "token_endpoint": f"{stub.base}/token", "client_id": "client-1",
            "client_secret": None, "auth_method": "none", "access_token": "old-access",
            "refresh_token": "old-refresh", "expires_at": clock.now + 90,
        })
        auth = OAuthAuth(stub.url, store, check_url=allow, timeout_s=5, clock=clock)
        with McpClient(stub.url, STREAMABLE_HTTP, check_url=allow, timeout_s=5, auth=auth) as client:
            clock.now = 1_000.0 + 29  # 61 s left: keep the old token
            client.list_tools()
            assert stub.bodies("/token") == []
            clock.now = 1_000.0 + 31  # 59 s left: refresh
            client.list_tools()
        assert EXPIRY_MARGIN_S == 60.0
        assert len(stub.bodies("/token")) == 1
        assert stub.bodies("/token")[0]["grant_type"] == "refresh_token"


def test_http_authorization_or_token_endpoint_is_rejected_at_save():
    with pytest.raises(ValueError, match="https"):
        require_https_endpoint("http://idp.example.test/token", "token_url")
    connections = InMemoryConnectionStore()
    connections.add_mcp_host(ORG, HOST, added_by=ADMIN)
    service, *_ = _mcp_service(connections)
    with pytest.raises(ConnectionValidationError, match="https"):
        service.save(
            ORG, name="ext", plugin_id="mcp",
            config={
                "url": f"http://{HOST}:1/mcp", "transport": STREAMABLE_HTTP, "auth_type": "oidc",
                "auth": {"type": "oidc", "token_url": "http://idp.example.test/token",
                         "client_id": "cinipal", "client_secret": "$.load.TOKEN"},
            },
            credentials={"mcp_auth": "secret"},
        )
    with pytest.raises(ConnectionValidationError, match="https"):
        service.save(
            ORG, name="oauth", plugin_id="mcp",
            config={
                "url": f"http://{HOST}:1/mcp", "transport": STREAMABLE_HTTP, "auth_type": "oauth",
                "authorization_url": "http://idp.example.test/authorize",
                "token_url": "https://idp.example.test/token",
            },
        )
    assert connections.list_connections(ORG) == []
