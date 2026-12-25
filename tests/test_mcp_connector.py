"""Unit tests for M09-08 Generic MCP client and write classification (REQ-GOV-008, REQ-GOV-037)."""

from __future__ import annotations

from typing import Any

import pytest

from control.connectors.mcp_connector import (
    McpConnector,
    McpToolBlockedError,
    McpWriteToolError,
    classify_mcp_tool,
)


class FakeMcpServer:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self._tools: list[dict[str, Any]] = [
            {"name": "no_annotations_tool", "description": "No annotations"},
            {"name": "hint_only_read", "description": "Hint only", "annotations": {"readOnlyHint": True}},
            {"name": "confirmed_read", "description": "Confirmed read", "annotations": {"readOnlyHint": True}},
            {"name": "confirmed_but_false_hint", "description": "False hint", "annotations": {"readOnlyHint": False}},
            {"name": "drop_table", "description": "Dangerous", "annotations": {"readOnlyHint": False}},
            {"name": "drop_table_v2", "description": "Near name", "annotations": {"readOnlyHint": True}},
        ]

    def list_tools(self) -> list[dict[str, Any]]:
        return list(self._tools)

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, arguments))
        return {"tool": name, "args": arguments}


def test_classification_table():
    assert classify_mcp_tool("a", None, ["a"]) == "write"
    assert classify_mcp_tool("a", {}, ["a"]) == "write"
    assert classify_mcp_tool("a", {"readOnlyHint": True}, []) == "write"
    assert classify_mcp_tool("a", {"readOnlyHint": False}, ["a"]) == "write"
    assert classify_mcp_tool("a", {"readOnlyHint": True}, ["a"]) == "read"


def test_offered_tools_classification_and_exact_blocked_list():
    srv = FakeMcpServer()
    audit_events: list[dict[str, Any]] = []
    conn = McpConnector(
        {
            "server_url": "https://mcp.internal",
            "read_only_confirmed": ["confirmed_read", "confirmed_but_false_hint", "drop_table_v2"],
            "blocked_tools": ["drop_table"],
            "environment": "prod",
        },
        backend=srv,
        audit_sink=audit_events.append,
    )

    offered = {t.name: t for t in conn.tools()}
    assert "drop_table" not in offered
    # Exact match only: near-name `drop_table_v2` is NOT blocked
    assert "drop_table_v2" in offered
    assert offered["no_annotations_tool"].classification == "write"
    assert offered["hint_only_read"].classification == "write"
    assert offered["confirmed_but_false_hint"].classification == "write"
    assert offered["confirmed_read"].classification == "read"
    assert offered["drop_table_v2"].classification == "read"

    # Direct call to blocked tool is refused and never hits server
    with pytest.raises(McpToolBlockedError):
        conn.call_tool("drop_table", {"table": "users"})
    assert srv.calls == []

    # Direct call to unconfirmed readOnlyHint tool is refused as write
    with pytest.raises(McpWriteToolError):
        conn.call_tool("hint_only_read", {})
    assert srv.calls == []

    # Confirmed read tool succeeds and records classification in evidence/audit
    res = conn.call_tool("confirmed_read", {"id": "1"})
    assert res["tool"] == "confirmed_read"
    assert len(srv.calls) == 1
    assert audit_events[-1]["tool_name"] == "confirmed_read"
    assert audit_events[-1]["classification"] == "read"
    assert audit_events[-1]["outcome"] == "ok"

    # Write tool via M03 executor records `classification="write"` in audit
    res_w = conn.call_tool("no_annotations_tool", {"k": "v"}, allow_write_executor=True)
    assert res_w["tool"] == "no_annotations_tool"
    assert audit_events[-1]["classification"] == "write"
