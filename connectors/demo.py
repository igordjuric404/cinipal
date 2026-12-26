"""Built-in connection rows needed before the built-in tools can be registered."""

from __future__ import annotations

import os
from collections.abc import Mapping

from tools.registry import AGENT_READ_TOOLS, DEMO_CONNECTION_IDS

from .orders_sync import OrdersSyncPlugin
from .store import (
    ConnectionConflictError, ConnectionRecord, ConnectionStoreBase, PostgresConnectionStore, parse_destination_url,
)

DEFAULT_ORDERS_SYNC_URL = "http://orders-sync:8080"
AGENT_PLUGIN_ID = "agent"


def demo_writes_enabled(env: Mapping[str, str] | None = None) -> bool:
    """Demo writes are on only for the demo profile or the e2e test hooks (D22)."""
    env = os.environ if env is None else env
    return env.get("CINIPAL_DEMO_PROFILE") == "1" or env.get("E2E_TEST_HOOKS") == "1"


def _ensure_connection(store: ConnectionStoreBase, org_id: str, connection_id: str, name: str,
                       plugin: str, config: dict,
                       scope_text: str = "") -> ConnectionRecord:
    existing = store.get_connection(connection_id, org_id=org_id)
    if existing is not None:
        return existing
    try:
        return store.create_connection(
            org_id, name, plugin, (), config, write_enabled=False, connection_id=connection_id,
            scope_text=scope_text,
        )
    except ConnectionConflictError:
        raced = store.get_connection(connection_id, org_id=org_id)
        if raced is None:
            raise
        return raced


def ensure_demo_connections(
    store: ConnectionStoreBase,
    org_id: str,
    base_url: str | None = None,
) -> list[ConnectionRecord]:
    """Create the fixed-id demo connection rows once.

    Existing rows are left as they are, except that the plugin's current scope text is written
    and demo mode (D22) grants them write access.
    """
    url = (base_url or os.environ.get("ORDERS_SYNC_URL") or DEFAULT_ORDERS_SYNC_URL).rstrip("/")
    rows = [
        _ensure_connection(store, org_id, connection_id, service, "orders-sync",
                           {"base_url": url, "timeout_s": 5}, OrdersSyncPlugin.scope_text)
        for service, connection_id in sorted(DEMO_CONNECTION_IDS.items())
    ]
    writes = demo_writes_enabled()
    return [
        row if row.scope_text == OrdersSyncPlugin.scope_text and (row.write_enabled or not writes)
        else store.update_connection(
            row.id, org_id, name=row.name, plugin=row.plugin, environments=row.environments,
            config=row.config, status=row.status, write_enabled=True if writes else None,
            scope_text=OrdersSyncPlugin.scope_text,
        )
        for row in rows
    ]


def ensure_builtin_connections(
    store: ConnectionStoreBase,
    org_id: str,
    base_url: str | None = None,
) -> list[ConnectionRecord]:
    """The demo connections plus one row for each of the agent's own read tools.

    The agent's reads run inside its container, so their rows have no config, and no
    connector plugin can edit or verify them.
    """
    return ensure_demo_connections(store, org_id, base_url) + [
        _ensure_connection(store, org_id, tool.connection_id, tool.name, AGENT_PLUGIN_ID, {})
        for tool in AGENT_READ_TOOLS
    ]


def ensure_builtin_connections_for_store(store, org_id: str, base_url: str | None = None) -> list[ConnectionRecord]:
    """Postgres-only convenience used by the connector; memory stores need no foreign-key seed."""
    database_url = getattr(store, "database_url", None)
    if not database_url:
        return []
    connections = PostgresConnectionStore(database_url)
    rows = ensure_builtin_connections(connections, org_id, base_url)
    url = (base_url or os.environ.get("ORDERS_SYNC_URL") or DEFAULT_ORDERS_SYNC_URL).rstrip("/")
    for row in rows:
        if row.plugin == "orders-sync" and row.config.get("base_url") == url and not connections.destination_for(
            org_id, row.id, url,
        ):
            host, port, scheme = parse_destination_url(url)
            connections.add_destination(org_id, row.id, host=host, port=port, scheme=scheme, approved_by=org_id)
    return rows
