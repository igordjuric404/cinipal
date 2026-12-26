"""Organization-wide enablement and per-server blocking for discovered MCP tools."""

from copy import deepcopy

from psycopg.types.json import Jsonb

from .registry import ToolPermission

MAX_ENABLED = 20
MAX_DESCRIPTION = 500


def _update(servers, server_id, enabled, blocked):
    configured = {**servers, server_id: {"enabled": sorted(set(enabled)), "blocked": sorted(set(blocked))}}
    if sum(len(server["enabled"]) for server in configured.values()) > MAX_ENABLED:
        raise ValueError(f"At most {MAX_ENABLED} MCP tools may be enabled across all servers.")
    return configured


def configure(store, registry, org_id, server_id, *, enabled, blocked):
    catalog = {
        row.name for row in registry.list_tools(org_id, connection_id=server_id)
        if row.metadata.get("source") == f"mcp:{server_id}"
    }
    if not catalog:
        raise LookupError("MCP server or discovered tools not found.")
    if not set(enabled) <= catalog:
        raise ValueError("Only discovered MCP tools may be enabled.")
    if store.is_memory:
        with store.db.lock:
            config = _update(store.db.mcp_exposure.get(org_id, {}), server_id, enabled, blocked)
            store.db.mcp_exposure[org_id] = config
    else:
        with store.connection() as conn:
            conn.execute("INSERT INTO mcp_tool_exposure (org_id) VALUES (%s) ON CONFLICT DO NOTHING", (org_id,))
            row = conn.execute("SELECT servers FROM mcp_tool_exposure WHERE org_id = %s FOR UPDATE", (org_id,)).fetchone()
            config = _update(row["servers"], server_id, enabled, blocked)
            conn.execute("UPDATE mcp_tool_exposure SET servers = %s WHERE org_id = %s", (Jsonb(config), org_id))
    return deepcopy(config[server_id])


def exposed_tools(store, registry, org_id):
    """Build a new snapshot so policy edits do not rewrite existing turn input."""
    if store.is_memory:
        with store.db.lock:
            servers = deepcopy(store.db.mcp_exposure.get(org_id, {}))
    else:
        with store.connection() as conn:
            row = conn.execute("SELECT servers FROM mcp_tool_exposure WHERE org_id = %s", (org_id,)).fetchone()
        servers = row["servers"] if row else {}
    visible = []
    if not servers:
        return visible
    for row in registry.list_tools(org_id):
        if row.metadata.get("source") != f"mcp:{row.connection_id}" or row.permission is ToolPermission.BLOCKED:
            continue
        settings = servers.get(row.connection_id, {})
        description = row.metadata.get("description")
        if (row.name in settings.get("enabled", ()) and row.name not in settings.get("blocked", ())
                and row.metadata.get("available", True)
                and isinstance(description, str) and description.strip() and len(description) <= MAX_DESCRIPTION):
            visible.append({"name": row.name, "server_id": row.connection_id, "description": description})
    return sorted(visible, key=lambda tool: (tool["server_id"], tool["name"]))
