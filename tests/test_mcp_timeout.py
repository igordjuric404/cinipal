"""M02-14: the tools/call timeout: default, maximum, refusal on save and enforcement. Stubs on 127.0.0.1 only."""

import json
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from connectors.service import ConnectionValidationError
from connectors.store import InMemoryConnectionStore
from tests.test_mcp_client import ADMIN, HOST, ORG, allow, service_for, setup, stub_server
from tools.mcp_client import (
    DEFAULT_CALL_TIMEOUT_MS,
    SSE,
    STREAMABLE_HTTP,
    McpClient,
    call_timeouts,
)


@contextmanager
def slow_server(*, transport=STREAMABLE_HTTP, trickle=False, delay=60.0):
    """Answers everything at once except tools/call. Yields (url, calls)."""
    done = threading.Event()
    calls, outbox = [], []
    posted = threading.Condition()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b"event: endpoint\ndata: /messages\n\n")
            sent = 0
            while not done.is_set():
                with posted:
                    posted.wait(0.05)
                    pending, sent = outbox[sent:], len(outbox)
                for message in pending:
                    self.wfile.write(f"event: message\ndata: {json.dumps(message)}\n\n".encode())
                if calls and trickle:
                    self.wfile.write(b": still working\n\n")

        def do_POST(self):
            message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            reply = {"jsonrpc": "2.0", "id": message.get("id"), "result": {"content": []}}
            if message.get("method") == "tools/call":
                calls.append(message["params"]["name"])
                if transport == STREAMABLE_HTTP:
                    return self._answer_late(reply)
            elif transport == SSE and "id" in message:
                with posted:
                    outbox.append(reply)
                    posted.notify_all()
            if transport == SSE or "id" not in message:
                self.send_response(202)
                self.send_header("Content-Length", "0")
                return self.end_headers()
            self._json(json.dumps(reply).encode())

        def _answer_late(self, reply):
            if not trickle:
                done.wait(delay)
                return self._json(json.dumps(reply).encode())
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            while not done.wait(0.05):  # every read succeeds, so only the overall limit can end this
                self.wfile.write(b": still working\n\n")

        def _json(self, body):
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def handle(self):
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError):
                pass  # the client gave up, which is the point

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer((HOST, 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://{HOST}:{server.server_port}/{'sse' if transport == SSE else 'mcp'}", calls
    finally:
        done.set()
        server.shutdown()
        server.server_close()


def timed_call(client, name="slow"):
    started = time.monotonic()
    result = client.call(name)
    elapsed = time.monotonic() - started
    assert result.get("timeout") is True and result.get("isError") is True
    return elapsed, result["error"]


def test_a_call_without_timeout_ms_times_out_at_30000_ms():
    """Runs for the whole 30 s on purpose: it checks the default that is really enforced."""
    with slow_server() as (url, calls):
        connections, _registry, sync, _clock, connection_id = setup(url)
        with sync.client(connections.get_connection(connection_id)) as client:
            elapsed, message = timed_call(client)
    assert 29.5 <= elapsed < 35
    assert message == "tools/call timed out after 30000 ms"
    assert calls == ["slow"]  # sent once, never retried


@pytest.mark.parametrize("transport,trickle", [
    (STREAMABLE_HTTP, False), (STREAMABLE_HTTP, True), (SSE, False), (SSE, True),
])
def test_the_limit_covers_the_whole_call(transport, trickle):
    with slow_server(transport=transport, trickle=trickle) as (url, calls):
        with McpClient(url, transport, check_url=allow, timeout_s=5, call_timeout_ms=300) as client:
            elapsed, message = timed_call(client)
    assert elapsed < 3
    assert message == "tools/call timed out after 300 ms"
    assert calls == ["slow"]


def test_a_per_tool_timeout_wins_over_the_connection_timeout():
    with slow_server(delay=0.6) as (url, _calls):
        connections, _registry, sync, _clock, connection_id = setup(url)
        row = connections.get_connection(connection_id)
        row = connections.update_connection(
            row.id, ORG, name=row.name, plugin=row.plugin, environments=row.environments,
            config={**row.config, "timeout_ms": 200, "tools": {"patient": {"timeout_ms": 5000}}},
        )
        with sync.client(row) as client:
            assert client.call("patient") == {"content": []}
            assert timed_call(client)[1] == "tools/call timed out after 200 ms"


def test_the_default_for_a_traversal_mcp_connection_is_30000_ms():
    traversal = {"url": "https://mcp.traversal.example/mcp", "transport": STREAMABLE_HTTP}
    assert call_timeouts(traversal) == (30_000, {})
    assert DEFAULT_CALL_TIMEOUT_MS == 30_000
    client = McpClient(traversal["url"], STREAMABLE_HTTP, check_url=allow)
    assert client.timeout_ms_for("any_tool") == 30_000


def _save(config):
    connections = InMemoryConnectionStore()
    connections.add_mcp_host(ORG, HOST, added_by=ADMIN)
    with stub_server() as (url, _state):
        result = service_for(connections).save(
            ORG, name="ext", plugin_id="mcp",
            config={"url": url, "transport": STREAMABLE_HTTP, "auth": {"type": "none"}, **config},
        )
    return connections, result


@pytest.mark.parametrize("config", [
    {"timeout_ms": 1}, {"timeout_ms": 300_000}, {"tools": {"echo": {"timeout_ms": 300_000}}},
])
def test_timeouts_within_the_range_are_saved(config):
    _connections, result = _save(config)
    assert result.health.ok
    assert {key: result.connection.config[key] for key in config} == config


@pytest.mark.parametrize("value", [300_001, 0, -1, 1.5, "30000", True, None])
@pytest.mark.parametrize("per_tool", [False, True])
def test_timeouts_outside_the_range_are_refused_on_save_not_clamped(value, per_tool):
    config = {"tools": {"echo": {"timeout_ms": value}}} if per_tool else {"timeout_ms": value}
    connections = InMemoryConnectionStore()
    connections.add_mcp_host(ORG, HOST, added_by=ADMIN)
    with pytest.raises(ConnectionValidationError, match="timeout_ms"):
        service_for(connections).save(
            ORG, name="ext", plugin_id="mcp",
            config={"url": f"http://{HOST}:1/mcp", "transport": STREAMABLE_HTTP, "auth": {"type": "none"}, **config},
        )
    assert connections.list_connections(ORG) == []
    with pytest.raises(ValueError):
        call_timeouts(config)
