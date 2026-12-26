"""Unit and integration tests for the M02-05 MCP tool server boundary."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import socket
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import uvicorn

from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from connector.app.store import MemoryStore
from connector.app.store.ledger import list_evidence_by_investigation, list_tool_calls
from connectors.store import DestinationNotApprovedError, InMemoryConnectionStore
from gateway.http import EgressConfig, EgressDeniedError
from secrets_store.store import MemorySecretRepo, SecretStore
from tools.formatters import format_loki_response, format_prom_response
from tools.mcp_app import create_asgi_app
from tools.registry import (
    ClassifiedBy,
    InMemoryToolRegistry,
    ToolKind,
    ToolPermission,
    ToolSpec,
)
from tools.server import (
    ConnectorCallContext,
    ConnectorReadOutput,
    ReadLimits,
    ToolBlockedError,
    ToolServer,
    ToolValidationError,
    register_builtin_read_tools,
)
from tools.tokens import TokenError, mint_turn_token

REPO = pathlib.Path(__file__).resolve().parent.parent
ORG_ID = "00000000-0000-0000-0000-000000000001"
INV_A = "11111111-1111-1111-1111-111111111111"
INV_B = "22222222-2222-2222-2222-222222222222"
TOKEN_SECRET = "unit-test-tool-token-secret"

RECORDED_LOKI_PAYLOAD = {
    "status": "success",
    "data": {
        "result": [
            {
                "stream": {"service_name": "orders-sync"},
                "values": [
                    ["1735689602500000000", "second line\nwith newline"],
                    ["1735689601123000000", "first line"],
                ],
            },
            {
                "stream": {"job": "payment-webhook"},
                "values": [
                    ["1735689601999000000", "middle line"],
                ],
            },
        ]
    },
}

EXPECTED_LOKI_TEXT = "\n".join([
    "2025-01-01T00:00:01.123Z orders-sync first line",
    "2025-01-01T00:00:01.999Z payment-webhook middle line",
    "2025-01-01T00:00:02.500Z orders-sync second line with newline",
])

RECORDED_PROM_PAYLOAD = {
    "status": "success",
    "data": {
        "result": [
            {
                "metric": {"__name__": "orders_errors_total", "service": "orders-sync"},
                "values": [
                    [1735689600, "3"],
                    [1735689660, "7"],
                ],
            }
        ]
    },
}

EXPECTED_PROM_TEXT = "\n".join([
    'series {__name__="orders_errors_total" service="orders-sync"}',
    "  2025-01-01T00:00:00Z 3",
    "  2025-01-01T00:01:00Z 7",
])


def _make_server(
    *,
    connectors=None,
    secret_store=None,
    connection_store=None,
    egress_config=None,
    limits=None,
    endpoint_urls=None,
    header_templates=None,
):
    store = MemoryStore()
    registry = InMemoryToolRegistry()
    register_builtin_read_tools(registry, ORG_ID)
    server = ToolServer(
        tool_registry=registry,
        evidence_store=store,
        secret_store=secret_store,
        connection_store=connection_store,
        egress_config=egress_config,
        token_secret=TOKEN_SECRET,
        limits=limits,
        connectors=connectors,
        endpoint_urls=endpoint_urls,
        header_templates=header_templates,
        clock=lambda: datetime(2025, 1, 1, 0, 30, 0, tzinfo=timezone.utc),
    )
    return server, registry, store


def test_formatters_preserve_exact_loki_and_prom_line_format():
    loki_text, loki_rows = format_loki_response(RECORDED_LOKI_PAYLOAD)
    assert loki_text == EXPECTED_LOKI_TEXT
    assert loki_rows == 3

    prom_text, prom_rows = format_prom_response(RECORDED_PROM_PAYLOAD)
    assert prom_text == EXPECTED_PROM_TEXT
    assert prom_rows == 2


def test_successful_read_writes_evidence_with_matching_sha256():
    events: list[str] = []

    def fake_loki(ctx: ConnectorCallContext) -> ConnectorReadOutput:
        events.append("connector")
        text, rows = format_loki_response(RECORDED_LOKI_PAYLOAD)
        return ConnectorReadOutput(text=text, row_count=rows, query_text=ctx.arguments["query"])

    server, _reg, store = _make_server(connectors={"loki_query_range": fake_loki})
    token = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)

    res = server.read(
        token=token,
        connection="loki",
        tool="loki_query_range",
        arguments={"query": '{service_name="orders-sync"}', "since": "30m", "limit": 50},
    )

    assert events == ["connector"]
    assert res.text == EXPECTED_LOKI_TEXT
    assert res.row_count == 3
    expected_hash = hashlib.sha256(res.text.encode("utf-8")).hexdigest()
    assert res.result_sha256 == expected_hash

    rows = list_evidence_by_investigation(store, ORG_ID, INV_A)
    assert len(rows) == 1
    ev = rows[0]
    assert ev["id"] == res.evidence_id
    assert ev["tool"] == "loki_query_range"
    assert ev["result_sha256"] == expected_hash
    assert ev["result_hash"] == expected_hash
    assert ev["result_redacted"] == EXPECTED_LOKI_TEXT
    assert ev["row_count"] == 3


def test_findings_verifier_only_replays_retained_read_queries_at_the_original_range():
    calls = []

    def prom(ctx):
        calls.append(ctx)
        text, rows = format_prom_response(RECORDED_PROM_PAYLOAD)
        return ConnectorReadOutput(text=text, row_count=rows)

    server, _reg, store = _make_server(connectors={"prom_query_range": prom})
    original = server.read(
        token=mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET),
        connection="prometheus", tool="prom_query_range",
        arguments={"query": "orders_errors_total", "since": "10m", "step": "15s"},
    )
    server._clock = lambda: original.range_end + timedelta(minutes=20)
    replay_args = {"connection": "prometheus", "tool": "prom_query_range",
                   "arguments": {"replay_evidence_id": original.evidence_id}}
    token = mint_turn_token(ORG_ID, INV_A, turn="verify-findings", secret=TOKEN_SECRET)
    assert all(tool["kind"] == "read" for tool in server.list_tools(token))
    reproduced = server.read(token=token, **replay_args)
    assert reproduced.evidence_id != original.evidence_id
    assert reproduced.result_sha256 == original.result_sha256
    assert (calls[1].range_start, calls[1].range_end) == (calls[0].range_start, calls[0].range_end)
    assert calls[1].arguments["query"] == calls[0].arguments["query"]
    assert calls[1].arguments["step"] == calls[0].arguments["step"]
    assert list_evidence_by_investigation(store, ORG_ID, INV_A)[-1]["result"]["replay_of"] == original.evidence_id

    other = mint_turn_token(ORG_ID, INV_B, turn="verify-findings", secret=TOKEN_SECRET)
    with pytest.raises(ToolValidationError, match="unavailable"):
        server.read(token=other, **replay_args)
    with pytest.raises(ToolValidationError, match="requires a retained evidence ID"):
        server.read(token=token, connection="prometheus", tool="prom_query_range", arguments={"query": "up"})
    with pytest.raises(ToolValidationError, match="requires a retained evidence ID"):
        server.read(token=mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET), **replay_args)
    assert len(calls) == 2


def test_blocked_unknown_and_write_tools_refused_with_no_evidence_and_no_connector_call():
    called = False

    def fake_connector(_ctx: ConnectorCallContext) -> ConnectorReadOutput:
        nonlocal called
        called = True
        return ConnectorReadOutput(text="should not run", row_count=1)

    server, registry, store = _make_server(
        connectors={
            "loki_query_range": fake_connector,
            "blocked_tool": fake_connector,
            "write_tool": fake_connector,
        }
    )
    blocked_rec = registry.register(
        ToolSpec(
            org_id=ORG_ID,
            connection_id="00000000-0000-0000-0000-000000000201",
            name="blocked_tool",
            kind=ToolKind.READ,
            classified_by=ClassifiedBy.PLUGIN,
        )
    )
    registry.set_permission(blocked_rec.id, ToolPermission.BLOCKED, org_id=ORG_ID)
    registry.register(
        ToolSpec(
            org_id=ORG_ID,
            connection_id="00000000-0000-0000-0000-000000000201",
            name="write_tool",
            kind=ToolKind.WRITE,
            classified_by=ClassifiedBy.PLUGIN,
        )
    )
    token = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)

    with pytest.raises(ToolBlockedError):
        server.read(token=token, connection="loki", tool="blocked_tool", arguments={})
    with pytest.raises(ToolBlockedError):
        server.read(token=token, connection="loki", tool="write_tool", arguments={})
    with pytest.raises(ToolBlockedError):
        server.read(token=token, connection="loki", tool="does_not_exist", arguments={})

    assert called is False
    assert list_evidence_by_investigation(store, ORG_ID, INV_A) == []


def test_invalid_arguments_refused_before_connector_and_no_evidence():
    called = False

    def fake_loki(_ctx: ConnectorCallContext) -> ConnectorReadOutput:
        nonlocal called
        called = True
        return ConnectorReadOutput(text="ok", row_count=1)

    server, _reg, store = _make_server(connectors={"loki_query_range": fake_loki})
    token = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)

    # Missing required 'query'
    with pytest.raises(ToolValidationError):
        server.read(token=token, connection="loki", tool="loki_query_range", arguments={"since": "30m"})
    # Unknown extra field
    with pytest.raises(ToolValidationError):
        server.read(
            token=token,
            connection="loki",
            tool="loki_query_range",
            arguments={"query": '{job="a"}', "unexpected": 1},
        )

    assert called is False
    assert list_evidence_by_investigation(store, ORG_ID, INV_A) == []


def test_limits_clamped_before_connector_call():
    seen: list[ConnectorCallContext] = []

    def fake_loki(ctx: ConnectorCallContext) -> ConnectorReadOutput:
        seen.append(ctx)
        return ConnectorReadOutput(text="ok", row_count=1)

    server, _reg, _store = _make_server(
        connectors={"loki_query_range": fake_loki},
        limits=ReadLimits(max_range_s=3600, max_limit=50, max_timeout_s=5.0),
    )
    token = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)

    server.read(
        token=token,
        connection="loki",
        tool="loki_query_range",
        arguments={"query": '{job="a"}', "since": "3600s", "limit": 500, "timeout_s": 60},
    )

    assert len(seen) == 1
    ctx = seen[0]
    assert ctx.arguments["limit"] == 50
    assert ctx.arguments["since"] == "3600s"
    assert ctx.timeout_s == 5.0
    assert (ctx.range_end - ctx.range_start).total_seconds() == 3600


@pytest.mark.parametrize(("since", "target_url", "reason"), [
    ("25h", "http://lgtm:3100/loki/api/v1/query_range", "range_exceeded"),
    ("30m", "http://lgtm:3100/loki/api/v1/delete", "read_only"),
])
def test_telemetry_refusal_precedes_dispatch_and_writes_one_evidence_row(since, target_url, reason):
    def unexpected_call(_ctx):
        pytest.fail("upstream dispatched before guards")

    server, _, store = _make_server(
        connectors={"loki_query_range": unexpected_call}, endpoint_urls={"loki": target_url},
    )
    result = server.read(
        token=mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET),
        connection="loki", tool="loki_query_range", arguments={"query": '{job="a"}', "since": since},
    )
    rows = list_evidence_by_investigation(store, ORG_ID, INV_A)
    assert len(rows) == 1
    row = rows[0]
    assert result.to_dict() == {"status": "refused", "reason": reason, "evidence_id": row["id"]}
    assert row["refused"] is True
    assert row["result_sha256"] is None
    assert row["result"] == {}


@pytest.mark.parametrize("failure", ["raises", "missing_rules", "unscannable"])
def test_redaction_failure_returns_no_body(monkeypatch, tmp_path, failure):
    from tools import server as server_module

    def fail(_text, **_kwargs):
        raise RuntimeError("private upstream data")

    if failure == "raises":
        monkeypatch.setattr(server_module, "redact_text", fail)
    elif failure == "missing_rules":
        monkeypatch.setenv("CINIPAL_AUDIT_CONFIG", str(tmp_path / "missing.yml"))

    body = {"private": "upstream data"} if failure == "unscannable" else "private upstream data"
    server, _, store = _make_server(
        connectors={"loki_query_range": lambda _ctx: ConnectorReadOutput(text=body)},
    )
    result = server.read(
        token=mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET),
        connection="loki", tool="loki_query_range", arguments={"query": '{job="a"}'},
    )
    row, = list_evidence_by_investigation(store, ORG_ID, INV_A)
    assert result.to_dict() == {
        "status": "refused", "reason": "redaction_unavailable", "evidence_id": row["id"],
    }
    assert row["result_sha256"] is None
    assert row["refused"] is True
    assert row["result_redacted"] == ""


def test_read_secret_injected_and_scrubbed_from_output_and_evidence(tmp_path):
    marker_secret = "MARKER_SECRET_VALUE_987654321"
    crypto = EnvelopeCrypto(LocalFileKekProvider(tmp_path / "kek.key"))
    secret_store = SecretStore(crypto, MemorySecretRepo())
    conn_store = InMemoryConnectionStore()
    conn = conn_store.create_connection(
        ORG_ID,
        name="loki",
        plugin="loki",
        environments=["prod"],
        config={"base_url": "http://lgtm:3100/loki/api/v1/query_range",
                "headers": {"Authorization": "Bearer $.load.LOKI_READ_KEY"}},
    )
    conn_store.add_destination(
        ORG_ID,
        conn.id,
        host="lgtm",
        port=3100,
        scheme="http",
        approved_by="admin-1",
    )
    conn_store.record_health(ORG_ID, conn.id, ok=True, detail_redacted="ready", latency_ms=1, status="healthy")
    secret_store.put(
        ORG_ID,
        conn.id,
        "read",
        marker_secret,
        name="LOKI_READ_KEY",
    )

    seen_headers: dict[str, str] = {}

    def echoing_loki(ctx: ConnectorCallContext) -> ConnectorReadOutput:
        seen_headers.update(ctx.headers)
        # Simulate an upstream echoing back the auth header and an email.
        return ConnectorReadOutput(
            text=f"2025-01-01T00:00:01.000Z svc leaked={ctx.headers['Authorization']} email=alice@example.com",
            row_count=1,
            query_text=ctx.arguments["query"],
        )

    server, _reg, store = _make_server(
        connectors={"loki_query_range": echoing_loki},
        secret_store=secret_store,
        connection_store=conn_store,
        header_templates={"loki": {"Authorization": "Bearer $.load.LOKI_READ_KEY"}},
    )
    token = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)

    res = server.read(
        token=token,
        connection="loki",
        tool="loki_query_range",
        arguments={"query": '{job="a"}'},
    )

    # Connector received the real read secret.
    assert seen_headers["Authorization"] == f"Bearer {marker_secret}"
    # Neither returned output nor stored evidence contains the marker secret!
    assert marker_secret not in res.text
    rows = list_evidence_by_investigation(store, ORG_ID, INV_A)
    assert len(rows) == 1
    assert marker_secret not in rows[0]["result_redacted"]
    assert marker_secret not in str(rows[0]["result"])
    assert res.result_sha256 == hashlib.sha256(res.text.encode("utf-8")).hexdigest()


def test_named_and_uuid_reads_use_the_current_approved_telemetry_host():
    connections = InMemoryConnectionStore()
    conn = connections.create_connection(ORG_ID, "telemetry", "loki", (), {"base_url": "https://logs.example.test"})
    connections.add_destination(ORG_ID, conn.id, host="logs.example.test", port=443, scheme="https", approved_by="admin")
    connections.record_health(ORG_ID, conn.id, ok=True, detail_redacted="ready", latency_ms=1, status="healthy")
    destinations = []

    def read(ctx):
        destinations.append(ctx.target_url)
        return ConnectorReadOutput(text="synthetic log", row_count=1)

    server, _, _ = _make_server(connection_store=connections, connectors={"loki_query_range": read})
    token = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)
    for name in ("telemetry", conn.id):
        server.read(token=token, connection=name, tool="loki_query_range", arguments={"query": '{job="test"}'})
    assert destinations == ["https://logs.example.test/loki/api/v1/query_range"] * 2


def test_external_read_executes_the_registered_mcp_operation(monkeypatch):
    from tools.classify import mcp_tool_spec

    connections = InMemoryConnectionStore()
    conn = connections.create_connection(ORG_ID, "catalog", "mcp", (), {
        "url": "https://catalog.example.test/mcp", "transport": "streamable_http",
    })
    connections.add_destination(ORG_ID, conn.id, host="catalog.example.test", port=443, scheme="https", approved_by="admin")
    connections.record_health(ORG_ID, conn.id, ok=True, detail_redacted="ready", latency_ms=1, status="healthy")
    server, registry, _ = _make_server(connection_store=connections)
    operation = {"name": "list_components", "inputSchema": {"type": "object"}, "annotations": {"readOnlyHint": True}}
    registry.register(mcp_tool_spec(ORG_ID, conn.id, operation))

    class Catalog:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            pass

        def list_tools(self):
            return [operation]

        def call(self, name, arguments):
            assert name == "list_components" and arguments == {}
            return {"structuredContent": {"components": ["demo"]}}

    monkeypatch.setattr("tools.mcp_sync.McpSync.client", lambda *_args, **_kwargs: Catalog())
    token = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)
    result = server.read(token=token, connection="catalog", tool="list_components", arguments={})
    assert json.loads(result.text) == {"components": ["demo"]}
    operation["inputSchema"] = {"type": "object", "required": ["project"]}
    with pytest.raises(ToolBlockedError, match="changed"):
        server.read(token=token, connection="catalog", tool="list_components", arguments={})


def test_unallowlisted_destination_and_egress_host_refused():
    called = False

    def fake_loki(_ctx: ConnectorCallContext) -> ConnectorReadOutput:
        nonlocal called
        called = True
        return ConnectorReadOutput(text="nope", row_count=1)

    # 1. Connection destination allowlist (M02-03)
    conn_store = InMemoryConnectionStore()
    conn = conn_store.create_connection(
        ORG_ID,
        name="loki",
        plugin="loki",
        environments=["prod"],
        config={},
    )
    conn_store.add_destination(
        ORG_ID,
        conn.id,
        host="lgtm",
        port=3100,
        scheme="http",
        approved_by="admin-1",
    )
    server, _reg, store = _make_server(
        connectors={"loki_query_range": fake_loki},
        connection_store=conn_store,
        endpoint_urls={"loki": "https://evil.example.com/loki/api/v1/query_range"},
    )
    token = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)
    with pytest.raises(DestinationNotApprovedError):
        server.read(token=token, connection="loki", tool="loki_query_range", arguments={"query": '{job="a"}'})
    assert called is False
    assert list_evidence_by_investigation(store, ORG_ID, INV_A) == []

    # 2. M17-07 egress allowlist
    server2, _reg2, store2 = _make_server(
        connectors={"loki_query_range": fake_loki},
        egress_config=EgressConfig(domain_allow_list=("lgtm",)),
        endpoint_urls={"loki": "https://unlisted.example.com/loki/api/v1/query_range"},
    )
    with pytest.raises(EgressDeniedError):
        server2.read(token=token, connection="loki", tool="loki_query_range", arguments={"query": '{job="a"}'})
    assert called is False
    assert list_evidence_by_investigation(store2, ORG_ID, INV_A) == []


def test_simultaneous_threads_isolated_and_mismatched_or_cancelled_tokens_refused():
    def fake_loki(ctx: ConnectorCallContext) -> ConnectorReadOutput:
        return ConnectorReadOutput(text=f"inv={ctx.investigation_id} q={ctx.arguments['query']}", row_count=1)

    server, _reg, store = _make_server(connectors={"loki_query_range": fake_loki})
    tok_a = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)
    tok_b = mint_turn_token(ORG_ID, INV_B, secret=TOKEN_SECRET)

    # Mismatched investigation token refused.
    with pytest.raises(TokenError):
        server.read(
            token=tok_a,
            connection="loki",
            tool="loki_query_range",
            arguments={"query": '{job="a"}'},
            expected_investigation_id=INV_B,
        )

    # Simultaneous reads write strictly isolated evidence rows.
    res_a = server.read(
        token=tok_a,
        connection="loki",
        tool="loki_query_range",
        arguments={"query": '{job="thread-a"}'},
        expected_investigation_id=INV_A,
    )
    res_b = server.read(
        token=tok_b,
        connection="loki",
        tool="loki_query_range",
        arguments={"query": '{job="thread-b"}'},
        expected_investigation_id=INV_B,
    )
    assert res_a.investigation_id == INV_A
    assert res_b.investigation_id == INV_B
    assert len(list_evidence_by_investigation(store, ORG_ID, INV_A)) == 1
    assert len(list_evidence_by_investigation(store, ORG_ID, INV_B)) == 1
    assert list_evidence_by_investigation(store, ORG_ID, INV_A)[0]["query_text"] == '{job="thread-a"}'
    assert list_evidence_by_investigation(store, ORG_ID, INV_B)[0]["query_text"] == '{job="thread-b"}'

    # Cancelling INV_A revokes only INV_A; INV_B keeps working.
    server.revocations.revoke_investigation(INV_A)
    with pytest.raises(TokenError):
        server.read(token=tok_a, connection="loki", tool="loki_query_range", arguments={"query": '{job="a2"}'})
    res_b2 = server.read(token=tok_b, connection="loki", tool="loki_query_range", arguments={"query": '{job="b2"}'})
    assert res_b2.investigation_id == INV_B

    # Resuming INV_A restores INV_A without touching INV_B.
    server.revocations.restore_investigation(INV_A)
    res_a2 = server.read(token=tok_a, connection="loki", tool="loki_query_range", arguments={"query": '{job="a3"}'})
    assert res_a2.investigation_id == INV_A


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_mcp_streamable_http_and_bash_helpers_end_to_end(tmp_path):
    def fake_loki(_ctx: ConnectorCallContext) -> ConnectorReadOutput:
        text, rows = format_loki_response(RECORDED_LOKI_PAYLOAD)
        return ConnectorReadOutput(text=text, row_count=rows, query_text='{service_name="orders-sync"}')

    def fake_prom(_ctx: ConnectorCallContext) -> ConnectorReadOutput:
        text, rows = format_prom_response(RECORDED_PROM_PAYLOAD)
        return ConnectorReadOutput(text=text, row_count=rows, query_text="orders_errors_total")

    server, _reg, store = _make_server(
        connectors={
            "loki_query_range": fake_loki,
            "prom_query_range": fake_prom,
        }
    )
    app = create_asgi_app(server)
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    uv = uvicorn.Server(config)
    thread = threading.Thread(target=uv.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/healthz", timeout=1.0)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.05)
    else:
        uv.should_exit = True
        pytest.fail("cinipal-tools test server did not start")

    try:
        tok = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)

        # 1. MCP list_tools over Streamable HTTP
        resp = httpx.post(
            f"{base_url}/mcp",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Authorization": f"Bearer {tok}",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "list_tools", "arguments": {}},
            },
            timeout=5.0,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["result"]["isError"] is False

        # 2. cinipal-logs bash helper preserves exact line format
        helper_trail = tmp_path / "helper-trail.jsonl"
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "CINIPAL_TOOLS_URL": base_url,
            "CINIPAL_TOOLS_TOKEN": tok,
            "CINIPAL_HELPER_TRAIL": str(helper_trail),
        }
        proc_logs = subprocess.run(
            [str(REPO / "agent" / "bin" / "cinipal-logs"), '{service_name="orders-sync"}', "--since", "30m", "--limit", "50"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_logs.returncode == 0, proc_logs.stderr
        assert proc_logs.stdout.strip() == EXPECTED_LOKI_TEXT

        # 3. cinipal-metrics bash helper preserves exact line format
        proc_metrics = subprocess.run(
            [str(REPO / "agent" / "bin" / "cinipal-metrics"), "orders_errors_total", "--since", "30m", "--step", "60s"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc_metrics.returncode == 0, proc_metrics.stderr
        assert proc_metrics.stdout.strip() == EXPECTED_PROM_TEXT

        # Both helper calls wrote evidence rows with matching SHA-256 hashes.
        evidence_rows = list_evidence_by_investigation(store, ORG_ID, INV_A)
        assert len(evidence_rows) == 2
        assert evidence_rows[0]["result_sha256"] == hashlib.sha256(EXPECTED_LOKI_TEXT.encode("utf-8")).hexdigest()
        assert evidence_rows[1]["result_sha256"] == hashlib.sha256(EXPECTED_PROM_TEXT.encode("utf-8")).hexdigest()
        trail = list_tool_calls(store, ORG_ID, INV_A)
        helper_lines = [json.loads(line) for line in helper_trail.read_text().splitlines()]
        assert len(trail) == len(helper_lines) == 2
        for call, helper, evidence in zip(trail, helper_lines, evidence_rows):
            assert call["call_id"] == helper["call_id"]
            assert call["result_hash"] == helper["result_hash"] == evidence["result_sha256"]
            assert call["row_count"] == helper["row_count"] == evidence["row_count"]

        # 4. Mismatched investigation header refused over Streamable HTTP
        mismatch_resp = httpx.post(
            f"{base_url}/mcp",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Authorization": f"Bearer {tok}",
                "X-Cinipal-Investigation-Id": INV_B,
            },
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "read",
                    "arguments": {
                        "connection": "loki",
                        "tool": "loki_query_range",
                        "arguments": {"query": '{service_name="orders-sync"}'},
                    },
                },
            },
            timeout=5.0,
        )
        assert mismatch_resp.status_code == 200
        assert mismatch_resp.json()["result"]["isError"] is True
        assert len(list_evidence_by_investigation(store, ORG_ID, INV_B)) == 0
    finally:
        uv.should_exit = True
        thread.join(timeout=5.0)


def test_write_secret_cannot_be_loaded_on_read_path(tmp_path):
    from tools.inject import InjectionError

    crypto = EnvelopeCrypto(LocalFileKekProvider(tmp_path / "kek.key"))
    secret_store = SecretStore(crypto, MemorySecretRepo())
    conn_store = InMemoryConnectionStore()
    conn = conn_store.create_connection(
        ORG_ID,
        name="loki",
        plugin="loki",
        environments=["prod"],
        config={},
    )
    conn_store.add_destination(ORG_ID, conn.id, host="lgtm", port=3100, scheme="http", approved_by="admin-1")
    secret_store.put(ORG_ID, conn.id, "write", "WRITE_ONLY_SECRET_123", name="WRITE_KEY")

    called = False

    def fake_loki(_ctx: ConnectorCallContext) -> ConnectorReadOutput:
        nonlocal called
        called = True
        return ConnectorReadOutput(text="nope", row_count=1)

    server, _reg, store = _make_server(
        connectors={"loki_query_range": fake_loki},
        secret_store=secret_store,
        connection_store=conn_store,
        header_templates={"loki": {"Authorization": "Bearer $.load.WRITE_KEY"}},
    )
    token = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)

    with pytest.raises(InjectionError):
        server.read(token=token, connection="loki", tool="loki_query_range", arguments={"query": '{job="a"}'})
    assert called is False
    assert list_evidence_by_investigation(store, ORG_ID, INV_A) == []


def test_evidence_write_failure_prevents_returning_result(monkeypatch):
    def fail_write(*args, **kwargs):
        raise RuntimeError("db write failed")

    monkeypatch.setattr("tools.server.add_evidence", fail_write)
    registry = InMemoryToolRegistry()
    register_builtin_read_tools(registry, ORG_ID)
    server = ToolServer(
        tool_registry=registry,
        evidence_store=MemoryStore(),
        token_secret=TOKEN_SECRET,
        connectors={"loki_query_range": lambda _ctx: ConnectorReadOutput(text="data", row_count=1)},
    )
    token = mint_turn_token(ORG_ID, INV_A, secret=TOKEN_SECRET)

    with pytest.raises(RuntimeError, match="db write failed"):
        server.read(token=token, connection="loki", tool="loki_query_range", arguments={"query": '{job="a"}'})


def test_a_write_tool_with_the_same_name_does_not_hide_a_read_tool():
    registry = InMemoryToolRegistry()
    server = ToolServer(tool_registry=registry, evidence_store=MemoryStore())
    registry.register(ToolSpec(org_id="org", connection_id="00000000-0000-4000-8000-000000000000",
                               name="loki_query_range", is_mcp=True))
    read = registry.register(ToolSpec(org_id="org", connection_id="ffffffff-ffff-4fff-bfff-ffffffffffff",
                                      name="loki_query_range", kind=ToolKind.READ))
    assert server._lookup_tool("org", "loki", "loki_query_range") == read
