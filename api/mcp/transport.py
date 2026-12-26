"""Stateless Streamable HTTP JSON-RPC 2.0 handler for /mcp/v2 (M11-09)."""

from __future__ import annotations

import json
from typing import Any

from ..errors import ApiError
from .tools import McpToolRegistry

SERVER_NAME = "cinipal-mcp"
SERVER_VERSION = "2.0.0"
PROTOCOL_VERSION = "2025-03-26"


def _rpc_result(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_mcp_jsonrpc(
    payload: dict[str, Any],
    *,
    registry: McpToolRegistry,
    org_id: str,
) -> dict[str, Any]:
    """Handle one stateless MCP JSON-RPC request; never relies on Mcp-Session-Id."""
    req_id = payload.get("id")
    method = payload.get("method")
    params = payload.get("params") or {}

    if method == "initialize":
        return _rpc_result(
            req_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        )
    if method == "notifications/initialized":
        return _rpc_result(req_id, {})
    if method == "ping":
        return _rpc_result(req_id, {})
    if method == "tools/list":
        return _rpc_result(req_id, {"tools": registry.list_tools()})
    if method == "tools/call":
        name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        try:
            data = registry.call(name, arguments, org_id=org_id)
        except KeyError as exc:
            return _rpc_error(req_id, -32601, str(exc))
        except (ApiError, ValueError) as exc:
            msg = exc.message if isinstance(exc, ApiError) else str(exc)
            return _rpc_error(req_id, -32602, msg)
        return _rpc_result(
            req_id,
            {
                "content": [{"type": "text", "text": json.dumps(data)}],
                "structuredContent": data,
                "isError": False,
            },
        )
    return _rpc_error(req_id, -32601, f"Method not found: {method}")
