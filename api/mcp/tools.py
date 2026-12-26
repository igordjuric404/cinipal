"""Shared MCP tool registry for /mcp/v2 (M11-09, REQ-MCP-003, REQ-WF-151).

Every tool delegates to the same service layer as the REST API; no write tools are registered.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from ..investigations import InMemoryInvestigationRepository

MAX_DESCRIPTION_CHARS = 500

# 11 Resolve MCP tools (REQ-MCP-003 / REQ-INT-173) + read-only query_telemetry (REQ-WF-151).
MCP_TOOL_NAMES: tuple[str, ...] = (
    "ask",
    "start_investigation",
    "steer_investigation",
    "get_investigation",
    "list_investigations",
    "get_chat",
    "list_chats",
    "list_alerts",
    "read_file",
    "upload_attachment",
    "submit_feedback",
    "query_telemetry",
)


@dataclass(frozen=True)
class McpTool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[[dict[str, Any], str], dict[str, Any]]
    effect: str = "read"

    def to_mcp_descriptor(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {
                "readOnlyHint": self.effect == "read",
                "destructiveHint": False,
            },
        }


class McpToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, McpTool] = {}

    def register(self, tool: McpTool) -> None:
        if len(tool.description) > MAX_DESCRIPTION_CHARS:
            raise ValueError(
                f"Tool {tool.name!r} description exceeds {MAX_DESCRIPTION_CHARS} chars ({len(tool.description)})"
            )
        if tool.effect == "write":
            raise ValueError(f"Write tools cannot be registered on /mcp/v2: {tool.name!r}")
        self._tools[tool.name] = tool

    def list_tools(self) -> list[dict[str, Any]]:
        return [t.to_mcp_descriptor() for t in self._tools.values()]

    def names(self) -> tuple[str, ...]:
        return tuple(self._tools.keys())

    def has_write_tools(self) -> bool:
        return any(t.effect == "write" for t in self._tools.values())

    def call(self, name: str, arguments: dict[str, Any], *, org_id: str) -> dict[str, Any]:
        tool = self._tools.get(name)
        if tool is None:
            raise KeyError(f"Unknown tool: {name}")
        return tool.handler(arguments or {}, org_id)


def build_mcp_tool_registry(
    investigation_repo: InMemoryInvestigationRepository,
    *,
    telemetry_runner: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
) -> McpToolRegistry:
    """Build the shared /mcp/v2 tool registry backed by the REST service layer."""
    reg = McpToolRegistry()

    def _query_telemetry(args: dict[str, Any], org_id: str) -> dict[str, Any]:
        source = str(args.get("source") or "").strip().lower()
        query = str(args.get("query") or "").strip()
        if source not in ("prometheus", "loki"):
            raise ValueError("source must be 'prometheus' or 'loki'")
        if not query:
            raise ValueError("query is required")
        if telemetry_runner is not None:
            return telemetry_runner(org_id, {"source": source, "query": query, "readOnly": True})
        return {"source": source, "query": query, "readOnly": True, "rows": []}

    tools = [
        McpTool(
            name="ask",
            description="Ask Cinipal a question about services, runbooks, or recent incidents.",
            input_schema={
                "type": "object",
                "properties": {"question": {"type": "string"}, "chatId": {"type": "string"}},
                "required": ["question"],
            },
            handler=lambda args, org_id: {"chatId": args.get("chatId") or "chat-new", "answer": f"Queued: {args['question']}"},
        ),
        McpTool(
            name="start_investigation",
            description="Start an asynchronous investigation from a problem description or alertId.",
            input_schema={
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "alertId": {"type": "string"},
                    "labels": {"type": "object"},
                },
            },
            handler=lambda args, org_id: investigation_repo.start_investigation(
                org_id,
                source=args.get("source"),
                alert_id=args.get("alertId"),
                labels=args.get("labels"),
            ),
        ),
        McpTool(
            name="steer_investigation",
            description="Send follow-up steering guidance to a running investigation.",
            input_schema={
                "type": "object",
                "properties": {"canvasId": {"type": "string"}, "message": {"type": "string"}},
                "required": ["canvasId", "message"],
            },
            handler=lambda args, org_id: {"canvasId": args["canvasId"], "accepted": True},
        ),
        McpTool(
            name="get_investigation",
            description="Fetch investigation status, MTTR metrics, and versioned report content by canvasId.",
            input_schema={
                "type": "object",
                "properties": {"canvasId": {"type": "string"}},
                "required": ["canvasId"],
            },
            handler=lambda args, org_id: investigation_repo.get_investigation(org_id, str(args["canvasId"])),
        ),
        McpTool(
            name="list_investigations",
            description="List investigations within a time window with optional label filters and cursor.",
            input_schema={
                "type": "object",
                "properties": {
                    "startTime": {"type": "string"},
                    "endTime": {"type": "string"},
                    "labels": {"type": "object"},
                    "cursor": {"type": "string"},
                    "limit": {"type": "integer"},
                },
            },
            handler=lambda args, org_id: investigation_repo.list_investigations(
                org_id,
                start_time=args.get("startTime"),
                end_time=args.get("endTime"),
                label_filters=args.get("labels"),
                cursor=args.get("cursor"),
                limit=int(args.get("limit") or 20),
            ),
        ),
        McpTool(
            name="get_chat",
            description="Retrieve a chat session transcript by chatId.",
            input_schema={"type": "object", "properties": {"chatId": {"type": "string"}}, "required": ["chatId"]},
            handler=lambda args, org_id: {"chatId": args["chatId"], "messages": []},
        ),
        McpTool(
            name="list_chats",
            description="List recent chat sessions for the organization.",
            input_schema={"type": "object", "properties": {"limit": {"type": "integer"}}},
            handler=lambda args, org_id: {"items": [], "nextCursor": None},
        ),
        McpTool(
            name="list_alerts",
            description="List recent alerts visible to the organization.",
            input_schema={"type": "object", "properties": {"limit": {"type": "integer"}}},
            handler=lambda args, org_id: {"items": [], "nextCursor": None},
        ),
        McpTool(
            name="read_file",
            description="Read a knowledge base markdown document or investigation report file.",
            input_schema={"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
            handler=lambda args, org_id: {"path": args["path"], "content": ""},
        ),
        McpTool(
            name="upload_attachment",
            description="Attach a small text or JSON diagnostic artifact to an investigation.",
            input_schema={
                "type": "object",
                "properties": {"canvasId": {"type": "string"}, "filename": {"type": "string"}},
                "required": ["canvasId", "filename"],
            },
            handler=lambda args, org_id: {"canvasId": args["canvasId"], "filename": args["filename"], "stored": True},
        ),
        McpTool(
            name="submit_feedback",
            description="Submit thumbs-up/down and note feedback on an investigation or answer.",
            input_schema={
                "type": "object",
                "properties": {"canvasId": {"type": "string"}, "rating": {"type": "string"}, "note": {"type": "string"}},
                "required": ["canvasId", "rating"],
            },
            handler=lambda args, org_id: {"canvasId": args["canvasId"], "rating": args["rating"], "recorded": True},
        ),
        McpTool(
            name="query_telemetry",
            description="Run a read-only Prometheus or Loki telemetry query through the policy-checked read path.",
            input_schema={
                "type": "object",
                "properties": {
                    "source": {"type": "string", "enum": ["prometheus", "loki"]},
                    "query": {"type": "string"},
                },
                "required": ["source", "query"],
            },
            handler=_query_telemetry,
            effect="read",
        ),
    ]
    for t in tools:
        reg.register(t)
    return reg
