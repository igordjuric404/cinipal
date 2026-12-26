"""The ``mcp`` connection plugin: an external MCP server, accepted only from a trusted allowlist.

Its tools are not declared here. The tool server discovers and registers them (tools/mcp_sync.py).
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

from tools.mcp_client import TRANSPORTS, McpClient

from .base import ConfigValidationError, ConnectorPlugin, HealthResult, SecretValues, ToolDef
from .store import ConnectionStoreBase, parse_destination_url


class McpHostNotAllowedError(PermissionError):
    """The server URL's host is not on the org's trusted MCP allowlist."""


def require_allowed_host(connections: ConnectionStoreBase, org_id: str, url: str) -> None:
    host = parse_destination_url(url)[0]
    if host not in {row.host for row in connections.list_mcp_hosts(org_id)}:
        raise McpHostNotAllowedError(f"host {host} is not on the trusted MCP server allowlist")


class McpPlugin(ConnectorPlugin):
    plugin_id = "mcp"
    failed_health_status = "unhealthy"
    config_schema = {
        "type": "object",
        "required": ["url", "transport"],
        "properties": {
            "url": {"type": "string", "minLength": 1},
            "transport": {"type": "string", "enum": list(TRANSPORTS)},
        },
        "additionalProperties": False,
    }

    def __init__(self, connections: ConnectionStoreBase | None = None, org_id: str = "",
                 connection_id: str | None = None):
        self._connections = connections
        self._org_id = org_id
        self._connection_id = connection_id

    def for_connection(self, connections, org_id, connection_id=None) -> McpPlugin:
        return McpPlugin(connections, org_id, connection_id)

    def check_url(self, url: str) -> None:
        if self._connections is None:
            raise McpHostNotAllowedError("no organization allowlist is available")
        require_allowed_host(self._connections, self._org_id, url)
        # A connection being saved has no approved destinations yet.
        if self._connection_id is not None:
            self._connections.require_destination(self._org_id, self._connection_id, url)

    def check_config(self, config: Mapping[str, Any]) -> None:
        try:
            self.check_url(config["url"])
        except (ValueError, PermissionError) as exc:
            raise ConfigValidationError(str(exc)) from exc

    def health(self, config: Mapping[str, Any], secrets: SecretValues) -> HealthResult:
        started = time.monotonic()
        try:
            with McpClient(config["url"], config["transport"], check_url=self.check_url) as client:
                count = len(client.list_tools())
            ok, detail = count > 0, f"tools/list returned {count} tools"
        except Exception as exc:
            ok, detail = False, f"tools/list failed: {type(exc).__name__}: {exc}"
        return HealthResult(ok, detail, int((time.monotonic() - started) * 1000))

    def tools(self) -> list[ToolDef]:
        return []
