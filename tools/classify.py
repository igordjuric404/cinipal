"""MCP tool classification from hints, name, and description (M02-13).

A tool is classified as ``read`` only when ``annotations.readOnlyHint`` is ``True``,
``annotations.destructiveHint`` is not ``True`` (and not a non-boolean), and no token
in its name or description matches ``WRITE_VERBS``. Missing or conflicting hints fail
closed as ``write``. Name and description tokens only downgrade to ``write`` and never
upgrade a tool to ``read``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from .registry import ClassifiedBy, ToolKind, ToolSpec

WRITE_VERBS: frozenset[str] = frozenset({
    "create",
    "update",
    "delete",
    "write",
    "post",
    "put",
    "patch",
    "restart",
    "scale",
    "set",
    "send",
    "merge",
    "close",
    "apply",
    "exec",
})

_TOKEN_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z]|[^A-Za-z]|$)|[A-Z]?[a-z]+|[0-9]+")


def _field(tool: Any, name: str, default: Any = None) -> Any:
    if isinstance(tool, Mapping):
        return tool.get(name, default)
    return getattr(tool, name, default)


def _tokens(text: Any) -> list[str]:
    if not isinstance(text, str) or not text:
        return []
    return [match.lower() for match in _TOKEN_RE.findall(text)]


def has_destructive_hint(tool: Any) -> bool:
    """Return True only when ``annotations.destructiveHint`` is literally ``True``."""
    annotations = _field(tool, "annotations")
    return isinstance(annotations, Mapping) and annotations.get("destructiveHint") is True


def classify_mcp(tool: Any) -> tuple[ToolKind, str]:
    """Classify an MCP tool declaration as ``(kind, reason)``."""
    if tool is None:
        return ToolKind.WRITE, "missing tool metadata"

    annotations = _field(tool, "annotations")
    if not isinstance(annotations, Mapping):
        return ToolKind.WRITE, "missing annotations"

    destructive = annotations.get("destructiveHint")
    if destructive is True:
        return ToolKind.WRITE, "annotations.destructiveHint is true"
    if destructive is not None and destructive is not False:
        return ToolKind.WRITE, "annotations.destructiveHint is not a boolean"

    read_only = annotations.get("readOnlyHint")
    if read_only is not True:
        if "readOnlyHint" not in annotations or read_only is None:
            return ToolKind.WRITE, "annotations.readOnlyHint is missing"
        if read_only is False:
            return ToolKind.WRITE, "annotations.readOnlyHint is false"
        return ToolKind.WRITE, "annotations.readOnlyHint is not a boolean"

    for token in _tokens(_field(tool, "name")):
        if token in WRITE_VERBS:
            return ToolKind.WRITE, f"name contains write verb '{token}'"

    for token in _tokens(_field(tool, "description")):
        if token in WRITE_VERBS:
            return ToolKind.WRITE, f"description contains write verb '{token}'"

    return ToolKind.READ, "annotations.readOnlyHint is true with no destructive hint or write verb"


def mcp_tool_spec(org_id: str, connection_id: str, tool: Mapping[str, Any]) -> ToolSpec:
    """Build a ``ToolSpec`` from an MCP ``tools/list`` entry using ``classify_mcp``."""
    kind, _reason = classify_mcp(tool)
    return ToolSpec(
        org_id=org_id,
        connection_id=connection_id,
        name=tool["name"],
        kind=kind,
        classified_by=ClassifiedBy.MCP_HINT,
        input_schema=tool.get("inputSchema"),
        metadata={"source": f"mcp:{connection_id}", "description": tool.get("description"), "available": True},
        is_mcp=True,
        mcp_confirmed_read_only=(kind is ToolKind.READ),
        destructive_hint=has_destructive_hint(tool),
    )
