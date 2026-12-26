"""Runs an approved write action: the only place that loads `write` secrets (M02-04, REQ-DEP-094).

The request is built from the connection plugin's write tool. The caller runs the policy check
(connector/app/policy.py) right before `execute`.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from typing import Any

from connectors.base import ConnectorPlugin, ToolDef
from connectors.plugins import UnknownPluginError, built_in_plugins, get_plugin
from secrets_store import SecretStore, SecretStoreError

from .inject import InjectionError, describe_placeholders, placeholder_names, resolve_write_headers


class ActionNotSentError(Exception):
    """The action was refused before any request left. The text never holds a secret value."""


class ActionExecutor:
    def __init__(
        self,
        *,
        org_id: str,
        send: Callable[..., Any],
        is_approved: Callable[[str], bool],
        secret_store: SecretStore | None = None,
        plugins: Mapping[str, ConnectorPlugin] | None = None,
    ):
        """`send` is OutboundClient.request (connector/app/outbound.py) or has the same signature."""
        self.org_id = org_id
        self._send = send
        self._is_approved = is_approved
        self._secret_store = secret_store
        self._plugins = dict(plugins if plugins is not None else built_in_plugins())

    def _write_tool(self, plugin_id: str, tool_name: str) -> ToolDef:
        try:
            plugin = get_plugin(plugin_id, self._plugins)
        except UnknownPluginError as exc:
            raise ActionNotSentError(str(exc)) from None
        for tool in plugin.tools():
            if tool.name == tool_name and tool.kind == "write" and tool.metadata.get("path"):
                return tool
        raise ActionNotSentError(f"plugin {plugin_id} has no write tool {tool_name!r}")

    @staticmethod
    def _header_templates(tool: ToolDef, config: Mapping[str, Any]) -> dict[str, str]:
        return {**(config.get("headers") or {}), **tool.headers}

    def secret_names(self, plugin_id: str, tool_name: str, config: Mapping[str, Any]) -> list[str]:
        """The secret names the action asks for. Empty when the action cannot run."""
        try:
            tool = self._write_tool(plugin_id, tool_name)
            return placeholder_names(self._header_templates(tool, config))
        except (ActionNotSentError, InjectionError):
            return []

    def placeholders(self, plugin_id: str, tool_name: str, config: Mapping[str, Any]) -> list[str]:
        """The placeholders the action uses, for the event log."""
        return describe_placeholders(self.secret_names(plugin_id, tool_name, config))

    def execute(
        self,
        *,
        action_id: str | None,
        approved_by: str,
        proposed_by_agent: str = "cinipal-agent",
        connection_id: str | None,
        plugin_id: str,
        config: Mapping[str, Any],
        tool_name: str,
        params: Mapping[str, Any],
        integration_key: str,
        incident_id: str = "",
        investigation_id: str | None = None,
        result_limit: int | None = None,
    ) -> Any:
        """Send the action once. Raises ActionNotSentError when it was refused; a transport error passes."""
        if not action_id or not self._is_approved(action_id):
            raise ActionNotSentError("the action has no approval")
        base_url = config.get("base_url")
        if not isinstance(base_url, str) or not base_url:
            raise ActionNotSentError("the connection has no base URL")
        tool = self._write_tool(plugin_id, tool_name)
        templates = self._header_templates(tool, config)
        try:
            injection = resolve_write_headers(self._secret_store, self.org_id, connection_id, templates)
        except (InjectionError, SecretStoreError) as exc:
            raise ActionNotSentError(str(exc)) from None
        return self._send(
            "POST",
            f"{base_url.rstrip('/')}/admin/fix/{tool.metadata['path']}",
            body=json.dumps(dict(params)).encode(),
            headers={
                "Content-Type": "application/json",
                "X-Approved-By": approved_by,
                "X-Agent-Id": proposed_by_agent,
                "X-Proposal-Id": action_id,
            },
            injection=injection,
            integration_key=integration_key,
            action_id=action_id,
            incident_id=incident_id,
            investigation_id=investigation_id,
            result_limit=result_limit,
        )
