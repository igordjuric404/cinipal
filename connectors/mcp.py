"""The ``mcp`` connection plugin: an external MCP server, accepted only from a trusted allowlist.

Its tools are not declared here. The tool server discovers and registers them (tools/mcp_sync.py).
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

from tools.mcp_auth import OAUTH, OAuthSecrets, build_auth, validate_auth
from tools.mcp_client import MAX_CALL_TIMEOUT_MS, TRANSPORTS, McpClient
from tools.mcp_config import AUTH_TYPES, normalize_mcp_config

from .base import ConfigValidationError, ConnectorPlugin, HealthResult, SecretValues, ToolDef
from .store import ConnectionStoreBase, parse_destination_url


class McpHostNotAllowedError(PermissionError):
    """The server URL's host is not on the org's trusted MCP allowlist."""


def require_allowed_host(connections: ConnectionStoreBase, org_id: str, url: str) -> None:
    host = parse_destination_url(url)[0]
    if host not in {row.host for row in connections.list_mcp_hosts(org_id)}:
        raise McpHostNotAllowedError(f"host {host} is not on the trusted MCP server allowlist")


_TIMEOUT_SCHEMA = {"type": "integer", "minimum": 1, "maximum": MAX_CALL_TIMEOUT_MS}


class McpPlugin(ConnectorPlugin):
    plugin_id = "mcp"
    failed_health_status = "unhealthy"
    config_schema = {
        "type": "object",
        "required": ["url", "transport"],
        "properties": {
            "url": {"type": "string", "minLength": 1},
            "transport": {"type": "string", "enum": list(TRANSPORTS)},
            "timeout_ms": _TIMEOUT_SCHEMA,
            "tool_call_timeout_ms": _TIMEOUT_SCHEMA,
            "auth_type": {"type": "string", "enum": list(AUTH_TYPES) + ["oidc_client_credentials", "custom_header"]},
            "authorization_url": {"type": "string", "minLength": 1},
            "token_url": {"type": "string", "minLength": 1},
            "tools": {
                "type": "object",
                "additionalProperties": {
                    "type": "object",
                    "properties": {"timeout_ms": _TIMEOUT_SCHEMA},
                    "additionalProperties": False,
                },
            },
            "auth": {"type": "object"},
        },
        "additionalProperties": False,
    }

    def __init__(self, connections: ConnectionStoreBase | None = None, org_id: str = "",
                 connection_id: str | None = None):
        self._connections = connections
        self._org_id = org_id
        self._connection_id = connection_id
        self._secret_store = None
        self._secret_connection_id: str | None = None

    def with_secrets(self, secret_store, org_id: str, connection_id: str) -> McpPlugin:
        plugin = McpPlugin(self._connections, org_id, self._connection_id)
        plugin._secret_store, plugin._secret_connection_id = secret_store, connection_id
        return plugin

    def check_auth_url(self, url: str) -> None:
        """Token endpoints are not MCP servers: they need an approved destination, not the allowlist."""
        if self._connection_id is not None:
            self._connections.require_destination(self._org_id, self._connection_id, url)

    def for_connection(self, connections, org_id, connection_id=None) -> McpPlugin:
        return McpPlugin(connections, org_id, connection_id)

    def check_url(self, url: str) -> None:
        if self._connections is None:
            raise McpHostNotAllowedError("no organization allowlist is available")
        require_allowed_host(self._connections, self._org_id, url)
        # A connection being saved has no approved destinations yet.
        if self._connection_id is not None:
            self._connections.require_destination(self._org_id, self._connection_id, url)

    def normalize_config(self, config: Mapping[str, Any]) -> dict[str, Any]:
        try:
            return normalize_mcp_config(config)
        except ValueError as exc:
            raise ConfigValidationError(str(exc)) from exc

    def check_config(self, config: Mapping[str, Any]) -> None:
        try:
            normalized = normalize_mcp_config(config)
            if "auth" in normalized:
                validate_auth(normalized["auth"])
            self.check_url(normalized["url"])
        except (ValueError, PermissionError) as exc:
            raise ConfigValidationError(str(exc)) from exc

    def health(self, config: Mapping[str, Any], secrets: SecretValues) -> HealthResult:
        started = time.monotonic()
        try:
            # A connection being saved cannot have been authorized yet: the flow needs its id.
            if self._connection_id is None and self._awaits_authorization(config):
                self.check_url(config["url"])
                return HealthResult(True, "waiting for OAuth authorization", 0, pending=True)
            normalized = normalize_mcp_config(config)
            auth = build_auth(
                normalized, org_id=self._org_id, connection_id=self._secret_connection_id,
                secret_store=self._secret_store, check_url=self.check_auth_url,
            )
            with McpClient(normalized["url"], normalized["transport"], check_url=self.check_url, auth=auth) as client:
                count = len(client.list_tools())
            ok, detail = count > 0, f"tools/list returned {count} tools"
        except Exception as exc:
            ok, detail = False, f"tools/list failed: {type(exc).__name__}: {exc}"
        return HealthResult(ok, detail, int((time.monotonic() - started) * 1000))

    def _awaits_authorization(self, config: Mapping[str, Any]) -> bool:
        auth_type = (config.get("auth") or {}).get("type") or config.get("auth_type")
        if auth_type != OAUTH or self._secret_store is None:
            return False
        secrets = OAuthSecrets(self._secret_store, self._org_id, self._secret_connection_id)
        return secrets.token_for(config["url"]) is None

    def tools(self) -> list[ToolDef]:
        return []
