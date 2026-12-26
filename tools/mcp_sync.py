"""Keeps the tool registry and connection health in step with every ``mcp`` connection (M02-12)."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from threading import Event
from typing import Any

from connectors.mcp import require_allowed_host
from connectors.store import ConnectionConflictError, ConnectionRecord, ConnectionStoreBase
from secrets_store import SecretStore, redact_text

from .classify import mcp_tool_spec
from .mcp_auth import build_auth
from .mcp_client import McpClient, call_timeouts, refresh_period_s
from .registry import ToolRegistryBase, ToolSpec, schema_sha256

log = logging.getLogger(__name__)

# How often new and changed connections are picked up.
TICK_S = 5


class McpSync:
    """Lists each MCP server's tools on first connect and again every ``refresh_s`` seconds."""

    def __init__(
        self,
        connections: ConnectionStoreBase,
        registry: ToolRegistryBase,
        *,
        check_outbound: Callable[[str, str, str], None] | None = None,
        refresh_s: float | None = None,
        timeout_s: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
        secret_store: SecretStore | None = None,
        mcp_servers=None,
    ):
        self._connections = connections
        self._registry = registry
        self._check_outbound = check_outbound
        self._refresh_s = refresh_period_s() if refresh_s is None else refresh_s
        self._timeout_s = timeout_s
        self._clock = clock
        self._secret_store = secret_store
        self._mcp_servers = mcp_servers
        self._clients: dict[str, McpClient] = {}
        self._configs: dict[str, str] = {}

    def client(self, row: ConnectionRecord, *, max_call_timeout_s: float | None = None) -> McpClient:
        url, transport = row.config["url"], row.config["transport"]
        config = json.dumps(row.config, sort_keys=True)
        client = self._clients.get(row.id)
        if client is not None and self._configs[row.id] == config:
            return client
        if client is not None:
            client.close()

        def check_url(target: str) -> None:
            require_allowed_host(self._connections, row.org_id, target)
            self._connections.require_destination(row.org_id, row.id, target)
            if self._check_outbound is not None:
                self._check_outbound(row.org_id, row.id, target)

        def check_auth_url(target: str) -> None:
            self._connections.require_destination(row.org_id, row.id, target)
            if self._check_outbound is not None:
                self._check_outbound(row.org_id, row.id, target)

        auth = build_auth(
            row.config, org_id=row.org_id, connection_id=row.id, secret_store=self._secret_store,
            check_url=check_auth_url, timeout_s=self._timeout_s,
        )
        call_timeout_ms, tool_timeouts_ms = call_timeouts(row.config)
        if max_call_timeout_s is not None:
            limit_ms = int(max_call_timeout_s * 1000)
            call_timeout_ms = min(call_timeout_ms, limit_ms)
            tool_timeouts_ms = {name: min(timeout, limit_ms) for name, timeout in tool_timeouts_ms.items()}
        client = McpClient(url, transport, check_url=check_url, timeout_s=self._timeout_s,
                           refresh_s=self._refresh_s, clock=self._clock, auth=auth,
                           call_timeout_ms=call_timeout_ms, tool_timeouts_ms=tool_timeouts_ms)
        self._clients[row.id] = client
        self._configs[row.id] = config
        return client

    def run_due(self) -> None:
        rows = [row for row in self._connections.connections_for_health() if row.plugin == "mcp"]
        for stale in self._clients.keys() - {row.id for row in rows}:
            self._clients.pop(stale).close()
        for row in rows:
            try:
                client = self.client(row)
                if client.due():
                    self._refresh(row, client)
            except ConnectionConflictError:
                self._clients.pop(row.id).close()  # edited meanwhile: list again on the next tick
            except Exception as exc:
                log.warning("Could not refresh MCP connection %s: %s", row.id, type(exc).__name__)

    def _refresh(self, row: ConnectionRecord, client: McpClient) -> None:
        started = time.monotonic()
        try:
            tools = client.list_tools()
            ok, detail = bool(tools), f"tools/list returned {len(tools)} tools"
        except Exception as exc:
            client.close()
            tools, ok, detail = [], False, f"tools/list failed: {type(exc).__name__}: {exc}"
        latency_ms = int((time.monotonic() - started) * 1000)
        names = {tool["name"] for tool in tools}
        for tool in tools:
            self._register(row, tool)
        for old in self._registry.list_tools(row.org_id, connection_id=row.id):
            if (old.metadata.get("source") == f"mcp:{row.id}" and old.name not in names
                    and old.metadata.get("available", True)):
                self._registry.register(ToolSpec(
                    org_id=old.org_id, connection_id=old.connection_id, name=old.name,
                    kind=old.kind, classified_by=old.classified_by, input_schema_sha256=old.input_schema_sha256,
                    metadata={**old.metadata, "available": False}, destructive_hint=old.destructive_hint,
                ))
        self._connections.record_health(
            row.org_id, row.id, ok=ok, detail_redacted=redact_text(detail), latency_ms=latency_ms,
            status="healthy" if ok else "unhealthy", expected_updated_at=row.updated_at,
        )
        if self._mcp_servers is not None:
            from .mcp_servers import record_from_connection
            current = self._connections.get_connection(row.id, org_id=row.org_id) or row
            existing = self._mcp_servers.get(row.org_id, row.id)
            if existing is None:
                self._mcp_servers.upsert(record_from_connection(
                    current, health="healthy" if ok else "unhealthy",
                    last_error=None if ok else redact_text(detail),
                ))
            else:
                self._mcp_servers.record_health(
                    row.org_id, row.id, health="healthy" if ok else "unhealthy",
                    last_error=None if ok else redact_text(detail),
                )

    def _register(self, row: ConnectionRecord, tool: dict[str, Any]) -> None:
        spec = mcp_tool_spec(row.org_id, row.id, tool)
        existing = self._registry.find_by_name(row.org_id, row.id, spec.name)
        if existing is None:
            self._registry.register(spec)
            return
        new_sha = schema_sha256(spec.input_schema)
        if new_sha != existing.input_schema_sha256:
            # Input schema changed: re-register with mcp_hint and reset permission to needs_approval.
            self._registry.register(spec)
            return
        if spec.metadata != existing.metadata or (spec.destructive_hint and not existing.destructive_hint):
            self._registry.register(spec)

    def run(self, stop: Event) -> None:
        while not stop.is_set():
            try:
                self.run_due()
            except Exception as exc:
                log.warning("Could not list MCP connections: %s", type(exc).__name__)
            stop.wait(min(TICK_S, self._refresh_s))
