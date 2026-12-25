"""Generic MCP client connector with write-by-default classification and exact blocked_tools (M09-08).

Covers:
- REQ-GOV-008: Every MCP tool is classified `write` unless BOTH `annotations.readOnlyHint == True`
  AND an admin has explicitly confirmed the exact tool name in `read_only_confirmed`.
- REQ-GOV-037: Admin-configurable `blocked_tools` list (exact name match, no prefix/wildcard)
  removes tools from the offered list and refuses direct calls.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable, Protocol


class McpToolBlockedError(PermissionError):
    """Raised when a blocked MCP tool is called directly (REQ-GOV-037)."""


class McpWriteToolError(PermissionError):
    """Raised when a write-classified MCP tool is invoked outside the approved M03 executor."""


class McpServerBackend(Protocol):
    def list_tools(self) -> list[dict[str, Any]]: ...
    def call_tool(self, name: str, arguments: dict[str, Any]) -> Any: ...


@dataclass(frozen=True)
class ClassifiedMcpTool:
    name: str
    description: str
    classification: str  # "read" | "write"
    read_only_hint: bool


def config_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["server_url", "environment"],
        "properties": {
            "server_url": {"type": "string", "minLength": 1},
            "read_only_confirmed": {"type": "array", "items": {"type": "string"}, "default": []},
            "blocked_tools": {"type": "array", "items": {"type": "string"}, "default": []},
            "environment": {"type": "string", "minLength": 1},
        },
    }


def classify_mcp_tool(
    name: str,
    annotations: dict[str, Any] | None,
    read_only_confirmed: Iterable[str],
) -> str:
    """REQ-GOV-008: `read` only when `annotations.readOnlyHint is True` AND exact name is admin-confirmed."""
    hint = bool(isinstance(annotations, dict) and annotations.get("readOnlyHint") is True)
    confirmed = set(read_only_confirmed)
    if hint and name in confirmed:
        return "read"
    return "write"


class McpConnector:
    """Generic MCP connector enforcing write-by-default classification, exact blocked_tools, and audit evidence."""

    plugin_type = "mcp"

    def __init__(
        self,
        config: dict[str, Any],
        *,
        backend: McpServerBackend,
        audit_sink: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        server_url = str(config.get("server_url") or "").strip()
        environment = str(config.get("environment") or "").strip()
        if not server_url or not environment:
            raise ValueError("server_url and environment are required")

        self.config = {
            "server_url": server_url,
            "read_only_confirmed": list(config.get("read_only_confirmed") or []),
            "blocked_tools": list(config.get("blocked_tools") or []),
            "environment": environment,
        }
        self._backend = backend
        self._audit_sink = audit_sink
        self.evidence: list[dict[str, Any]] = []

    @staticmethod
    def config_schema() -> dict[str, Any]:
        return config_schema()

    @staticmethod
    def webhook_parsers() -> dict[str, Any]:
        return {}

    def _blocked_set(self) -> set[str]:
        return set(self.config["blocked_tools"])

    def _confirmed_set(self) -> set[str]:
        return set(self.config["read_only_confirmed"])

    def tools(self) -> list[ClassifiedMcpTool]:
        """Return offered tools with exact `blocked_tools` excluded and write-by-default classification."""
        blocked = self._blocked_set()
        confirmed = self._confirmed_set()
        offered: list[ClassifiedMcpTool] = []
        for raw in self._backend.list_tools():
            name = str(raw["name"])
            if name in blocked:
                continue
            ann = raw.get("annotations")
            cls = classify_mcp_tool(name, ann, confirmed)
            offered.append(
                ClassifiedMcpTool(
                    name=name,
                    description=str(raw.get("description") or ""),
                    classification=cls,
                    read_only_hint=bool(isinstance(ann, dict) and ann.get("readOnlyHint") is True),
                )
            )
        return offered

    def _record_evidence(self, payload: dict[str, Any]) -> None:
        self.evidence.append(payload)
        if self._audit_sink is not None:
            self._audit_sink(payload)

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        *,
        allow_write_executor: bool = False,
    ) -> Any:
        if name in self._blocked_set():
            ev = {
                "tool_name": name,
                "classification": "blocked",
                "outcome": "refused_blocked",
                "server_url": self.config["server_url"],
            }
            self._record_evidence(ev)
            raise McpToolBlockedError(f"MCP tool {name!r} is blocked by admin configuration (REQ-GOV-037)")

        all_tools = {str(t["name"]): t for t in self._backend.list_tools()}
        raw = all_tools.get(name)
        if raw is None:
            raise KeyError(f"unknown MCP tool {name!r}")

        cls = classify_mcp_tool(name, raw.get("annotations"), self._confirmed_set())
        if cls == "write" and not allow_write_executor:
            ev = {
                "tool_name": name,
                "classification": cls,
                "outcome": "refused_write_policy",
                "server_url": self.config["server_url"],
            }
            self._record_evidence(ev)
            raise McpWriteToolError(
                f"MCP tool {name!r} is classified 'write' and must go through M03 policy/executor (REQ-GOV-008)"
            )

        result = self._backend.call_tool(name, dict(arguments or {}))
        self._record_evidence({
            "tool_name": name,
            "classification": cls,
            "outcome": "ok",
            "server_url": self.config["server_url"],
        })
        return result
