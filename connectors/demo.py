"""Built-in demo connection rows needed before demo tools can be registered."""

from __future__ import annotations

import os

from tools.registry import DEMO_CONNECTION_IDS

from .store import ConnectionConflictError, ConnectionRecord, ConnectionStoreBase, PostgresConnectionStore

DEFAULT_ORDERS_SYNC_URL = "http://orders-sync:8080"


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
    rows: list[ConnectionRecord] = []
    for service, connection_id in sorted(DEMO_CONNECTION_IDS.items()):
        existing = store.get_connection(connection_id, org_id=org_id)
        if existing is not None:
            rows.append(existing)
            continue
        try:
            rows.append(store.create_connection(
                org_id,
                service,
                "orders-sync",
                (),
                {"base_url": url, "timeout_s": 5},
                write_enabled=False,
                connection_id=connection_id,
            ))
        except ConnectionConflictError:
            raced = store.get_connection(connection_id, org_id=org_id)
            if raced is None:
                raise
            rows.append(raced)
    return rows


def ensure_demo_connections_for_store(store, org_id: str, base_url: str | None = None) -> list[ConnectionRecord]:
    """Postgres-only convenience used by the connector; memory stores need no foreign-key seed."""
    database_url = getattr(store, "database_url", None)
    if not database_url:
        return []
    return ensure_demo_connections(PostgresConnectionStore(database_url), org_id, base_url)
