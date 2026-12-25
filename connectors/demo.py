"""Built-in connection rows needed before the built-in tools can be registered."""

from __future__ import annotations

import os

from tools.registry import AGENT_READ_TOOLS, DEMO_CONNECTION_IDS

from .store import ConnectionConflictError, ConnectionRecord, ConnectionStoreBase, PostgresConnectionStore

DEFAULT_ORDERS_SYNC_URL = "http://orders-sync:8080"
AGENT_PLUGIN_ID = "agent"


def _ensure_connection(store: ConnectionStoreBase, org_id: str, connection_id: str, name: str,
                       plugin: str, config: dict) -> ConnectionRecord:
    existing = store.get_connection(connection_id, org_id=org_id)
    if existing is not None:
        return existing
    try:
        return store.create_connection(
            org_id, name, plugin, (), config, write_enabled=False, connection_id=connection_id,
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
    """Create the fixed-id demo connection rows once, without changing existing rows.

    M02-06 owns the write-enabled flag and destination seeding. This minimal seed exists
    because M02-03 adds the foreign key that demo tool registration needs on a fresh database.
    """
    url = (base_url or os.environ.get("ORDERS_SYNC_URL") or DEFAULT_ORDERS_SYNC_URL).rstrip("/")
    return [
        _ensure_connection(store, org_id, connection_id, service, "orders-sync",
                           {"base_url": url, "timeout_s": 5})
        for service, connection_id in sorted(DEMO_CONNECTION_IDS.items())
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
    return ensure_builtin_connections(PostgresConnectionStore(database_url), org_id, base_url)
