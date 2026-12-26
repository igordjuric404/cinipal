"""Unit tests for M02-03: connections, save-verify-rollback, health and destinations."""

import logging
import os
import tempfile
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any, Mapping

import pytest
from fastapi.testclient import TestClient

from app.store import PostgresStore, migrate
from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from connectors import OrdersSyncPlugin, validate_json_schema, validate_schema_document
from connectors.base import ConnectorPlugin, HealthResult, SecretValues, ToolDef
from connectors.demo import ensure_builtin_connections, ensure_builtin_connections_for_store, ensure_demo_connections
from connectors.plugins import built_in_plugins
from connectors.service import ConnectionService, ConnectionValidationError
from connectors.store import (
    DestinationNotApprovedError,
    InMemoryConnectionStore,
    require_destination,
)
from control.app import create_app
from control.authz import check_route_permissions
from control.passwords import hash_password
from control.settings import Settings
from control.store import DEFAULT_ORG_ID, MemoryAuthStore
from secrets_store import MemorySecretRepo, SecretStore
from tools.registry import DEMO_CONNECTION_IDS, InMemoryToolRegistry, PostgresToolRegistry, seed_builtin_tools

ORG = DEFAULT_ORG_ID
GOOD_SECRET = "good-token-MARKER-7d31"
BAD_SECRET = "bad-token-MARKER-91ac"


@dataclass
class FakePlugin(ConnectorPlugin):
    """Deterministic fake whose health probe can inspect the store write order."""

    connection_store: InMemoryConnectionStore
    plugin_id: str = "fake"
    config_schema: Mapping[str, Any] = field(default_factory=lambda: {
        "type": "object",
        "required": ["url"],
        "additionalProperties": False,
        "properties": {
            "url": {"type": "string", "pattern": "^https?://"},
            "timeout_s": {"type": "number", "minimum": 0.1, "maximum": 30},
        },
    })
    calls: list[tuple[dict, dict]] = field(default_factory=list)
    rows_seen_during_health: list[list] = field(default_factory=list)
    fail_on_call: int | None = None

    def health(self, config: Mapping[str, Any], secrets: SecretValues) -> HealthResult:
        self.calls.append((dict(config), dict(secrets)))
        self.rows_seen_during_health.append(list(self.connection_store.connections.values()))
        if len(self.calls) == self.fail_on_call:
            leaked = secrets.get("read", "")
            return HealthResult(False, f"remote rejected credential {leaked}", 12)
        return HealthResult(True, "fake endpoint healthy", 12)

    def tools(self):
        return []

    def webhook_parsers(self):
        return {}


def make_service() -> tuple[ConnectionService, InMemoryConnectionStore, SecretStore, FakePlugin]:
    connections = InMemoryConnectionStore()
    kek_dir = Path(tempfile.mkdtemp(prefix="cinipal-conn-test-"))
    provider = LocalFileKekProvider(kek_dir / "test.kek")
    crypto = EnvelopeCrypto(provider)
    secrets = SecretStore(crypto, MemorySecretRepo())
    plugin = FakePlugin(connections)
    service = ConnectionService(connections, secrets, {plugin.plugin_id: plugin})
    return service, connections, secrets, plugin


def save_kwargs(secret: str = GOOD_SECRET) -> dict:
    return {
        "name": "fake-prod",
        "plugin_id": "fake",
        "environments": [],
        "config": {"url": "https://fake.example", "timeout_s": 2},
        "credentials": {"read": secret},
    }


def test_save_order_row_is_unverified_before_health_and_write_defaults_false():
    service, connections, _secrets, plugin = make_service()

    result = service.save(ORG, **save_kwargs())

    assert result.ok is True
    assert len(plugin.rows_seen_during_health) == 1
    seen = plugin.rows_seen_during_health[0]
    assert len(seen) == 1
    assert seen[0].id == result.connection.id
    assert seen[0].status == "unverified"
    assert result.connection.status == "healthy"
    assert result.connection.last_health_at is not None
    assert result.connection.write_enabled is False
    assert connections.latest_health(ORG, result.connection.id).ok is True


def test_failed_update_rolls_back_to_previous_secret_and_redacts_error():
    service, _connections, secrets, plugin = make_service()
    first = service.save(ORG, **save_kwargs(GOOD_SECRET))
    assert first.ok
    first_active = secrets.active_secret(first.connection.id, "read", org=ORG)
    plugin.fail_on_call = 2

    second = service.save(
        ORG,
        **{
            **save_kwargs(BAD_SECRET),
            "connection_id": first.connection.id,
        },
    )

    assert second.ok is False
    assert second.rolled_back == {"read": 1}
    active = secrets.active_secret(first.connection.id, "read", org=ORG)
    assert active is not None
    assert active.id == first_active.id
    assert secrets.get_for_use(active.id, "tool_server") == GOOD_SECRET.encode()
    assert BAD_SECRET not in second.error
    assert "[redacted]" in second.error
    assert second.connection.status == "unverified"


def test_repeated_failed_updates_restore_the_pre_save_working_credential():
    service, _connections, secrets, plugin = make_service()
    first = service.save(ORG, **save_kwargs(GOOD_SECRET))
    first_active = secrets.active_secret(first.connection.id, "read", org=ORG)

    plugin.fail_on_call = 2
    second = service.save(ORG, **{**save_kwargs(BAD_SECRET), "connection_id": first.connection.id})
    assert second.ok is False

    plugin.fail_on_call = 3
    third = service.save(
        ORG,
        **{**save_kwargs("bad-token-MARKER-52cf"), "connection_id": first.connection.id},
    )

    assert third.ok is False
    assert third.rolled_back == {"read": 1}
    active = secrets.active_secret(first.connection.id, "read", org=ORG)
    assert active is not None
    assert active.id == first_active.id
    assert secrets.get_for_use(active.id, "tool_server") == GOOD_SECRET.encode()


def test_failed_first_save_leaves_no_active_secret():
    service, _connections, secrets, plugin = make_service()
    plugin.fail_on_call = 1

    result = service.save(ORG, **save_kwargs(BAD_SECRET))

    assert result.ok is False
    assert result.rolled_back == {"read": None}
    assert secrets.active_secret(result.connection.id, "read", org=ORG) is None
    assert result.connection.status == "unverified"


def test_environments_blank_means_all_and_non_empty_is_stored_as_given():
    service, _connections, _secrets, _plugin = make_service()
    blank = service.save(ORG, **{**save_kwargs(), "name": "all-envs", "environments": []})
    scoped = service.save(
        ORG,
        **{**save_kwargs(), "name": "scoped", "environments": ["prod", "eu-central"]},
    )

    assert blank.connection.environments == ()
    assert scoped.connection.environments == ("prod", "eu-central")


def test_invalid_plugin_config_is_rejected_before_connection_or_secret_rows():
    service, connections, secrets, _plugin = make_service()

    with pytest.raises(ConnectionValidationError):
        service.save(
            ORG,
            **{
                **save_kwargs(),
                "config": {"timeout_s": 2, "unexpected": True},
            },
        )

    assert connections.list_connections(ORG) == []
    assert secrets.repo.rows == {}


def test_destination_check_allows_exact_tuple_and_refuses_unapproved_host_scheme_or_port():
    _service, connections, _secrets, _plugin = make_service()
    connection = connections.create_connection(
        ORG, "destinations-test", "fake", (), {"url": "https://orders-sync.example"}
    )
    connections.add_destination(
        ORG,
        connection.id,
        host="orders-sync.example",
        port=443,
        scheme="https",
        approved_by="admin-user",
    )

    approved = connections.require_destination(ORG, connection.id, "https://orders-sync.example")
    assert approved.host == "orders-sync.example"
    assert require_destination(connections.list_destinations(ORG, connection.id), "https://orders-sync.example")

    for url in (
        "http://orders-sync.example",
        "https://orders-sync.example:8443",
        "https://other.example",
    ):
        with pytest.raises(DestinationNotApprovedError):
            connections.require_destination(ORG, connection.id, url)


def test_demo_connection_seed_uses_fixed_ids_and_keeps_write_disabled():
    connections = InMemoryConnectionStore()

    rows = ensure_demo_connections(connections, ORG, "http://orders-sync:8080")
    again = ensure_demo_connections(connections, ORG, "http://orders-sync:8080")

    assert {row.id for row in rows} == set(DEMO_CONNECTION_IDS.values())
    assert len(again) == 2
    for row in rows:
        assert row.plugin == "orders-sync"
        assert row.status == "unverified"
        assert row.write_enabled is False
        assert row.config["base_url"] == "http://orders-sync:8080"
        assert row.environments == ()


def test_every_builtin_tool_has_a_seeded_connection():
    connections = InMemoryConnectionStore()

    rows = ensure_builtin_connections(connections, ORG)
    again = ensure_builtin_connections(connections, ORG)

    assert rows == again
    assert all(row.write_enabled is False for row in rows)
    tools = seed_builtin_tools(InMemoryToolRegistry(), ORG)
    assert {tool.connection_id for tool in tools} == {row.id for row in rows}


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")
def test_builtin_tools_satisfy_the_connection_foreign_key_on_postgres():
    url = os.environ["DATABASE_URL"]
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    for _ in range(2):
        ensure_builtin_connections_for_store(store, DEFAULT_ORG_ID)
        seed_builtin_tools(PostgresToolRegistry(store), DEFAULT_ORG_ID)

    names = {row["name"] for row in PostgresToolRegistry(store).list_write_actions(DEFAULT_ORG_ID)}
    assert "rebuild_price_cache" in names


def test_orders_sync_config_schema_is_valid_and_enforced():
    schema = OrdersSyncPlugin.config_schema
    assert validate_schema_document(schema) == []
    assert validate_json_schema(schema, {"base_url": "http://orders-sync:8080"}) == []
    assert validate_json_schema(schema, {"base_url": "https://orders-sync.example", "timeout_s": 2.5}) == []
    assert validate_json_schema(schema, {"base_url": "http://orders-sync:8080/path"})
    assert validate_json_schema(schema, {"base_url": "http://orders-sync:8080", "token": "secret"})
    assert validate_json_schema(schema, {"timeout_s": 2})


def test_orders_sync_plugin_declares_write_tools_and_no_webhook_parsers():
    plugin = OrdersSyncPlugin()
    declarations = [item for item in plugin.tools() if item.kind == "write"]

    assert len(declarations) == 6
    assert {item.name for item in declarations} == {
        "rebuild_price_cache",
        "lower_sync_rate",
        "restart_worker_pool",
        "disable_flag",
        "restart_consumer",
        "reload_signing_key",
    }
    assert all(item.kind == "write" for item in declarations)
    assert all(item.input_schema for item in declarations)
    assert plugin.webhook_parsers() == {}


def test_migration_contains_connections_destinations_health_and_foreign_keys():
    sql = open("db/migrations/0203_connections.sql", encoding="utf-8").read().lower()
    compact = " ".join(sql.split())

    assert "create table if not exists connections" in compact
    assert "environments text[] not null default '{}'::text[]" in compact
    assert "config jsonb not null default '{}'::jsonb" in compact
    assert "check (status in ('unverified', 'healthy', 'unhealthy', 'credentials_revoked'))" in compact
    assert "write_enabled boolean not null default false" in compact
    assert "unique (org_id, name)" in compact
    assert "create table if not exists destinations" in compact
    assert "approved_by uuid not null" in compact
    assert "unique (connection_id, host, port, scheme)" in compact
    assert "create table if not exists connection_health" in compact
    assert "detail_redacted text not null" in compact
    assert "foreign key (connection_id) references connections(id)" in compact


class UnscopedWritePlugin(FakePlugin):
    def tools(self):
        return [ToolDef(name="drop_queue", description="", input_schema={"type": "object"}, kind="write")]


def test_write_capable_plugin_without_scope_text_fails_validation():
    service, connections, _secrets, fake = make_service()
    service.plugins["fake"] = UnscopedWritePlugin(connections)

    with pytest.raises(ConnectionValidationError, match="no scope_text"):
        service.save(ORG, **save_kwargs())
    assert connections.list_connections(ORG) == []

    service.plugins["fake"].scope_text = "role: queue-operator"
    assert service.save(ORG, **save_kwargs()).connection.scope_text == "role: queue-operator"


def test_demo_connection_seed_writes_the_plugin_scope_text_on_old_rows(monkeypatch):
    monkeypatch.delenv("CINIPAL_DEMO_MODE", raising=False)
    connections = InMemoryConnectionStore()
    first = ensure_demo_connections(connections, ORG, "http://orders-sync:8080")
    assert [row.scope_text for row in first] == [OrdersSyncPlugin.scope_text] * 2
    for row in first:
        connections.update_connection(row.id, ORG, name=row.name, plugin=row.plugin,
                                      environments=row.environments, config=row.config,
                                      status="healthy", scope_text="")

    again = ensure_demo_connections(connections, ORG, "http://orders-sync:8080")

    assert [(row.scope_text, row.status) for row in again] == [(OrdersSyncPlugin.scope_text, "healthy")] * 2


def test_migration_adds_connection_scope_text():
    sql = open("db/migrations/0209_connection_scope_text.sql", encoding="utf-8").read().lower()

    assert "add column if not exists scope_text text not null default ''" in " ".join(sql.split())


def _signed_in_client(app, email: str, password: str) -> TestClient:
    client = TestClient(app, base_url="http://localhost:3100", follow_redirects=False)
    assert client.get("/auth/providers").status_code == 200
    csrf = client.cookies.get("cinipal_csrf", "")
    response = client.post(
        "/auth/local/login",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    return client


def _post_json(client: TestClient, path: str, body: dict):
    return client.post(path, json=body, headers={"X-CSRF-Token": client.cookies.get("cinipal_csrf", "")})


def test_connections_api_lists_status_and_health_without_secret_values(tmp_path, caplog):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    service, connections, secrets, plugin = make_service()
    plugin.scope_text = "role: fake-reader"
    auth_store = MemoryAuthStore()
    auth_store.set_org_sign_in(ORG, local_sign_in_enabled=True)
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(
        settings,
        auth_store,
        ORG,
        secret_store=secrets,
        connection_store=connections,
        connection_service=service,
    )
    assert check_route_permissions(app) == []
    auth_store.create_local_user(ORG, "admin@example.test", hash_password("admin-pass-1234"), role="admin")
    auth_store.create_local_user(ORG, "member@example.test", hash_password("member-pass-1234"), role="member")
    admin = _signed_in_client(app, "admin@example.test", "admin-pass-1234")

    body = {
        "name": "api-fake",
        "plugin": "fake",
        "environments": ["prod"],
        "config": {"url": "https://fake.example"},
        "credentials": {"read": GOOD_SECRET},
    }
    with caplog.at_level(logging.DEBUG):
        created = _post_json(admin, "/api/v1/connections", body)
    assert created.status_code == 200, created.text
    created_body = created.json()
    assert created_body["status"] == "healthy"
    assert created_body["write_enabled"] is False
    assert created_body["last_health_at"] is not None
    assert GOOD_SECRET not in created.text
    assert GOOD_SECRET not in caplog.text

    one = admin.get(f"/connections/{created_body['id']}")
    assert one.status_code == 200, one.text
    assert one.json()["scope_text"] == "role: fake-reader"
    assert one.json()["last_health"]["ok"] is True
    assert GOOD_SECRET not in one.text
    assert admin.get("/connections/00000000-0000-0000-0000-000000000000").status_code == 404
    assert admin.get("/connections/not-a-uuid").status_code == 400

    listed = admin.get("/api/v1/connections")
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    assert items[0]["status"] == "healthy"
    assert items[0]["last_health_at"] is not None
    assert items[0]["last_health"]["ok"] is True
    assert GOOD_SECRET not in listed.text

    member = _signed_in_client(app, "member@example.test", "member-pass-1234")
    assert member.get(f"/connections/{created_body['id']}").status_code == 403
    destination_path = f"/api/v1/connections/{created_body['id']}/destinations"
    assert _post_json(member, destination_path, {"url": "https://fake.example"}).status_code == 403
    destination = _post_json(admin, destination_path, {"url": "https://fake.example"})
    assert destination.status_code == 200, destination.text
    assert destination.json()["host"] == "fake.example"
    assert destination.json()["port"] == 443

    listed_direct = admin.get("/connections")
    assert listed_direct.status_code == 200
    assert listed_direct.json()["items"] == items
    assert GOOD_SECRET not in listed_direct.text

    invalid = _post_json(admin, "/api/v1/connections", {**body, "name": "invalid", "config": {"unexpected": True}})
    assert invalid.status_code == 400
    assert [row.name for row in connections.list_connections(ORG)] == ["api-fake"]


def test_mcp_allowlist_api_is_admin_only_and_gates_saving(tmp_path):
    (tmp_path / "index.html").write_text("<title>Cinipal</title>")
    service, connections, secrets, _plugin = make_service()
    service.plugins = built_in_plugins()
    auth_store = MemoryAuthStore()
    auth_store.set_org_sign_in(ORG, local_sign_in_enabled=True)
    settings = Settings(public_url="http://localhost:3100", dev_insecure_cookies=True, web_dist=tmp_path)
    app = create_app(settings, auth_store, ORG, secret_store=secrets,
                     connection_store=connections, connection_service=service)
    assert check_route_permissions(app) == []
    auth_store.create_local_user(ORG, "admin@example.test", hash_password("admin-pass-1234"), role="admin")
    auth_store.create_local_user(ORG, "member@example.test", hash_password("member-pass-1234"), role="member")
    admin = _signed_in_client(app, "admin@example.test", "admin-pass-1234")
    member = _signed_in_client(app, "member@example.test", "member-pass-1234")
    path = "/api/v1/connections/mcp-allowlist"

    body = {"name": "ext", "plugin": "mcp",
            "config": {"url": "https://mcp.example.test/mcp", "transport": "streamable_http"}}
    refused = _post_json(admin, "/api/v1/connections", body)
    assert refused.status_code == 400 and "allowlist" in refused.text
    assert connections.list_connections(ORG) == []

    assert _post_json(member, path, {"host": "mcp.example.test"}).status_code == 403
    assert member.get(path).status_code == 403
    assert _post_json(admin, path, {"host": "https://mcp.example.test"}).status_code == 400
    added = _post_json(admin, path, {"host": "MCP.example.test."})
    assert added.status_code == 200 and added.json()["host"] == "mcp.example.test"
    assert [row["host"] for row in admin.get(path).json()["items"]] == ["mcp.example.test"]
    csrf = {"X-CSRF-Token": admin.cookies.get("cinipal_csrf", "")}
    assert admin.delete(f"{path}/mcp.example.test", headers=csrf).status_code == 200
    assert admin.delete(f"{path}/mcp.example.test", headers=csrf).status_code == 404
