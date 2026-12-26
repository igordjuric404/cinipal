"""Built-in connection rows needed before the built-in tools can be registered."""

from __future__ import annotations

import os
import secrets
from collections.abc import Mapping
from pathlib import Path

from common.crypto import EnvelopeCrypto, kek_provider_from_env
from secrets_store import SecretStore

from tools.registry import AGENT_READ_TOOLS, DEMO_CONNECTION_IDS, builtin_connection_id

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


def execution_secret_store(store) -> SecretStore | None:
    """Use the owner-provisioned key, or a local key only for the synthetic demo."""
    if not getattr(store, "database_url", None):
        return None
    key_path = os.environ.get("CINIPAL_KEK_FILE") or os.environ.get("CINIPAL_KEK_PATH")
    if (os.environ.get("CINIPAL_KMS_KEY_ID") or os.environ.get("CINIPAL_RUNTIME_DATABASE_URL")
            or (key_path and Path(key_path).is_file())):
        provider = kek_provider_from_env(create_if_missing=False)
    elif demo_writes_enabled():
        provider = kek_provider_from_env(
            {"CINIPAL_KEK_FILE": str(Path(os.environ.get("EVENT_LOG_PATH", "/data/events.jsonl")).with_name("demo.kek"))},
        )
    else:
        return None
    return SecretStore(EnvelopeCrypto(provider, store), store)


def _ensure_connection(store: ConnectionStoreBase, org_id: str, base_id: str, name: str,
                       plugin: str, config: dict,
                       scope_text: str = "") -> ConnectionRecord:
    connection_id = builtin_connection_id(base_id, org_id)
    for candidate in dict.fromkeys((connection_id, base_id)):
        existing = store.get_connection(candidate, org_id=org_id)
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
    *,
    secret_store: SecretStore | None = None,
) -> list[ConnectionRecord]:
    """Create the organization's demo connection rows once.

    Backfill legacy rows without a URL, and grant synthetic demo write access once (D22).
    """
    url = (base_url or os.environ.get("ORDERS_SYNC_URL") or DEFAULT_ORDERS_SYNC_URL).rstrip("/")
    rows = [
        _ensure_connection(store, org_id, connection_id, service, "orders-sync",
                           {"base_url": url, "timeout_s": 5}, OrdersSyncPlugin.scope_text)
        for service, connection_id in sorted(DEMO_CONNECTION_IDS.items())
    ]
    writes = demo_writes_enabled()
    updated = []
    for row in rows:
        config = dict(row.config)
        if not config.get("base_url"):
            config["base_url"] = url
        seed_write = writes and row.status != "credentials_revoked"
        if seed_write and secret_store is not None:
            seed_write = not secret_store.repo.list_for_connection(row.id, org_id=org_id, purpose="write")
        if config != row.config or row.scope_text != OrdersSyncPlugin.scope_text or (seed_write and not row.write_enabled):
            row = store.update_connection(
                row.id, org_id, name=row.name, plugin=row.plugin, environments=row.environments,
                config=config, status=row.status, write_enabled=True if seed_write else None,
                scope_text=OrdersSyncPlugin.scope_text,
            )
        if seed_write and secret_store is not None:
            # The demo endpoint does not authenticate tokens; this exercises the encrypted write path.
            secret_store.put(org_id, row.id, "write", secrets.token_urlsafe(32))
        updated.append(row)
    return updated


def ensure_builtin_connections(
    store: ConnectionStoreBase,
    org_id: str,
    base_url: str | None = None,
    *,
    secret_store: SecretStore | None = None,
) -> list[ConnectionRecord]:
    """The demo connections plus one row for each of the agent's own read tools.

    The agent's reads run inside its container, so their rows have no config, and no
    connector plugin can edit or verify them.
    """
    return ensure_demo_connections(store, org_id, base_url, secret_store=secret_store) + [
        _ensure_connection(store, org_id, tool.connection_id, tool.name, AGENT_PLUGIN_ID, {})
        for tool in AGENT_READ_TOOLS
    ]


def ensure_builtin_connections_for_store(
    store, org_id: str, base_url: str | None = None, *, secret_store: SecretStore | None = None,
) -> list[ConnectionRecord]:
    """Postgres-only convenience used by the connector; memory stores need no foreign-key seed."""
    database_url = getattr(store, "database_url", None)
    if not database_url:
        return []
    connections = PostgresConnectionStore(database_url)
    rows = ensure_builtin_connections(connections, org_id, base_url, secret_store=secret_store)
    url = (base_url or os.environ.get("ORDERS_SYNC_URL") or DEFAULT_ORDERS_SYNC_URL).rstrip("/")
    for row in rows:
        if row.plugin == "orders-sync" and row.config.get("base_url") == url and not connections.destination_for(
            org_id, row.id, url,
        ):
            host, port, scheme = parse_destination_url(url)
            connections.add_destination(org_id, row.id, host=host, port=port, scheme=scheme, approved_by=org_id)
    return rows
