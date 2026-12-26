"""Runs an approved write action: the only place that loads `write` secrets (M02-04, REQ-DEP-094).

The request is built from the connection plugin's write tool. The caller runs the policy check
(connector/app/policy.py) right before `execute`.
"""

from __future__ import annotations

import errno
import json
import re
import socket
import urllib.error
from collections.abc import Callable, Mapping
from typing import Any

from connectors.base import ConnectorPlugin, ToolDef
from connectors.plugins import UnknownPluginError, built_in_plugins, get_plugin
from secrets_store import SecretStore, SecretStoreError

from .inject import InjectionError, ResolvedHeaders, describe_placeholders, placeholder_names, resolve_write_headers


class ActionNotSentError(Exception):
    """The action was refused before any request left. The text never holds a secret value."""


def request_not_sent(exc: BaseException) -> bool:
    while isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, BaseException):
        exc = exc.reason
    return isinstance(exc, (ActionNotSentError, ConnectionRefusedError, socket.gaierror)) or (
        isinstance(exc, OSError) and exc.errno == errno.ECONNREFUSED
    )


def execution_outcome(
    status: int | None = None,
    body: bytes = b"",
    *,
    error: BaseException | None = None,
    change_verified: bool | None = None,
) -> str | None:
    """Classify the target receipt. None means an acknowledged change still needs verification."""
    if error is not None:
        return "not_applied" if request_not_sent(error) else "unknown"
    try:
        receipt = json.loads(body)
    except (ValueError, UnicodeError, RecursionError):
        return "unknown"
    if not isinstance(receipt, dict) or status is None:
        return "unknown"
    result = receipt.get("outcome", receipt.get("result"))
    if result in ("partial", "partially_applied"):
        return "partially_applied"
    if 200 <= status < 300:
        if result in ("no_op", "already in place"):
            return "no_op"
        if result == "applied":
            return "applied" if change_verified else "unknown" if change_verified is False else None
    if 400 <= status < 600 and (
        result in ("not_applied", "not found", "not changed")
        or (isinstance(result, str) and result.startswith("refused: "))
    ):
        return "not_applied"
    return "unknown"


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
        before_send: Callable[[], None] | None = None,
        user_token: str | None = None,
        require_user_token: bool = False,
    ) -> Any:
        """Send the action once. Raises ActionNotSentError when it was refused; a transport error passes."""
        if not action_id or not self._is_approved(action_id):
            raise ActionNotSentError("the action has no approval")
        base_url = config.get("base_url")
        if not isinstance(base_url, str) or not base_url:
            raise ActionNotSentError("the connection has no base URL")
        tool = self._write_tool(plugin_id, tool_name)
        templates = self._header_templates(tool, config)
        github_write = require_user_token or plugin_id == "github" or str(tool_name).startswith("github_")
        if github_write:
            if not user_token:
                raise ActionNotSentError("Connect GitHub to approve this action")
            if not re.fullmatch(r"[A-Za-z0-9_-]+", user_token):
                raise ActionNotSentError("The approver's GitHub token is invalid")
            templates = {
                name: value for name, value in templates.items()
                if name.lower() != "authorization" and "$.load." not in str(value)
            }
            templates["Authorization"] = "Bearer $.load.APPROVER_GITHUB_TOKEN"
            injection = ResolvedHeaders(templates, {"APPROVER_GITHUB_TOKEN": user_token})
        else:
            try:
                injection = resolve_write_headers(self._secret_store, self.org_id, connection_id, templates)
            except (InjectionError, SecretStoreError) as exc:
                raise ActionNotSentError(str(exc)) from None
        body = json.dumps(dict(params)).encode()
        if before_send is not None:
            before_send()
        return self._send(
            "POST",
            f"{base_url.rstrip('/')}/admin/fix/{tool.metadata['path']}",
            body=body,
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
