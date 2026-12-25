"""Unit tests for M09-01 connection registry, secret rotation, source gate, and environment scoping."""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path

import pytest

from common.crypto import EnvelopeCrypto, LocalFileKekProvider
from common.integration_registry import (
    INTEGRATION_TYPES,
    ConnectionNotReadyError,
    ConnectionRegistryError,
    EnvironmentMismatchError,
    IntegrationRegistry,
    join_by_environment,
)
from connector.app.audit_redact import redact_payload
from connector.app.messages import redact as slack_redact
from secrets_store import MemorySecretRepo, SecretRevokedError, SecretStore

REPO_ROOT = Path(__file__).resolve().parents[1]
ORG_A = str(uuid.uuid4())
ORG_B = str(uuid.uuid4())


def _make_registry(tmp_path: Path) -> tuple[IntegrationRegistry, SecretStore]:
    crypto = EnvelopeCrypto(LocalFileKekProvider(tmp_path / "kek.key"))
    secret_store = SecretStore(crypto, MemorySecretRepo())
    return IntegrationRegistry(secret_store=secret_store), secret_store


@pytest.mark.parametrize("itype", sorted(INTEGRATION_TYPES))
def test_every_integration_type_follows_satellite_shape(tmp_path: Path, itype: str):
    reg, _ = _make_registry(tmp_path)
    conn = reg.create(
        ORG_A,
        type=itype,
        create_flag=True,
        secret_ref=f"{itype}-prod-secret",
        connection={"url": f"https://{itype}.internal"},
        environment="prod",
        status="connected",
        secret_value=f"sk-fake-{itype}-token-1234567890",
    )
    block = conn.to_satellite_block()
    assert set(block.keys()) == {"type", "create", "secretName", "connection"}
    assert block["type"] == itype
    assert block["create"] is True
    assert block["secretName"] == f"{itype}-prod-secret"
    assert conn.disable_writes is True
    assert conn.environment == "prod"
    assert conn.org_id == ORG_A


def test_refuses_unknown_type_or_missing_environment_or_org(tmp_path: Path):
    reg, _ = _make_registry(tmp_path)
    with pytest.raises(ConnectionRegistryError):
        reg.create(
            ORG_A,
            type="not-a-vendor",
            secret_ref="sec",
            connection={},
            environment="prod",
        )
    with pytest.raises(ConnectionRegistryError):
        reg.create(
            ORG_A,
            type="grafana",
            secret_ref="sec",
            connection={},
            environment="   ",
        )
    with pytest.raises(ConnectionRegistryError):
        reg.create(
            "",
            type="grafana",
            secret_ref="sec",
            connection={},
            environment="prod",
        )


def test_secret_rotation_updates_next_call_without_restart_and_revokes_old(tmp_path: Path):
    reg, secret_store = _make_registry(tmp_path)
    conn = reg.create(
        ORG_A,
        type="datadog",
        secret_ref="dd-api-key",
        connection={"site": "datadoghq.com"},
        environment="prod",
        status="connected",
        secret_value="dd-secret-v1-token-aaaa1111",
    )
    old_secret_id = conn.secret_id
    assert old_secret_id is not None
    assert reg.read_secret(ORG_A, conn.id) == b"dd-secret-v1-token-aaaa1111"

    conn, new_ver = reg.rotate_secret(ORG_A, conn.id, "dd-secret-v2-token-bbbb2222")
    assert new_ver == 2
    assert conn.secret_version == 2
    assert reg.read_secret(ORG_A, conn.id) == b"dd-secret-v2-token-bbbb2222"

    # Old secret version is revoked and unreadable
    with pytest.raises(SecretRevokedError):
        secret_store.get_for_use(old_secret_id, "tool_server")


def test_fake_token_never_leaks_in_api_logs_audit_or_slack(tmp_path: Path, caplog):
    fake_token = "sk-ant-api03-fakeintegrationtoken9999888877776666"
    reg, _ = _make_registry(tmp_path)
    with caplog.at_level(logging.INFO, logger="cinipal.integrations"):
        conn = reg.create(
            ORG_A,
            type="sentry",
            secret_ref="sentry-prod-token",
            connection={"url": "https://sentry.internal"},
            environment="prod",
            status="connected",
            secret_value=fake_token,
        )
        reg.rotate_secret(ORG_A, conn.id, fake_token)

    # 1. API public dict
    api_json = json.dumps(conn.to_public_dict())
    assert fake_token not in api_json

    # 2. Logs
    assert fake_token not in caplog.text

    # 3. Audit payload redaction
    redacted_audit = redact_payload(
        "integration",
        "http_request",
        {"audit": True, "method": "GET", "url": f"https://sentry.internal?token={fake_token}", "outcome": "applied"},
    )
    assert fake_token not in json.dumps(redacted_audit)

    # 4. Slack text redaction
    assert fake_token not in slack_redact(f"Integration failed with token {fake_token}")


def test_require_connected_refuses_missing_or_failed_and_allows_connected(tmp_path: Path):
    reg, _ = _make_registry(tmp_path)
    with pytest.raises(ConnectionNotReadyError) as exc_missing:
        reg.require_connected("github", ORG_A)
    assert "github" in str(exc_missing.value)

    conn = reg.create(
        ORG_A,
        type="github",
        secret_ref="gh-token",
        connection={"org": "acme"},
        environment="prod",
        status="failed",
    )
    with pytest.raises(ConnectionNotReadyError) as exc_failed:
        reg.require_connected("github", ORG_A)
    assert "github" in str(exc_failed.value)

    reg.set_status(ORG_A, conn.id, "connected")
    assert reg.require_connected("github", ORG_A).id == conn.id

    # Org isolation: ORG_B still refused
    with pytest.raises(ConnectionNotReadyError):
        reg.require_connected("github", ORG_B)


def test_environment_join_guard_refuses_cross_environment_joins():
    alert = {"id": "alert-1", "org_id": ORG_A, "environment": "prod", "rule": "StalePrices"}
    prod_logs = [
        {"org_id": ORG_A, "environment": "prod", "msg": "timeout"},
        {"org_id": ORG_A, "environment": "prod", "msg": "retry"},
    ]
    assert len(join_by_environment(alert, prod_logs)) == 2

    mixed_logs = [
        {"org_id": ORG_A, "environment": "prod", "msg": "ok"},
        {"org_id": ORG_A, "environment": "staging", "msg": "wrong env"},
    ]
    with pytest.raises(EnvironmentMismatchError):
        join_by_environment(alert, mixed_logs)

    with pytest.raises(EnvironmentMismatchError):
        join_by_environment({"id": "alert-2", "org_id": ORG_A, "environment": ""}, prod_logs)


def test_migration_0901_and_env_example_deprecation():
    sql = (REPO_ROOT / "db" / "migrations" / "0901_integration_connections.sql").read_text(encoding="utf-8")
    for col in ("org_id", "type", "create_flag", "secret_ref", "connection", "environment", "disable_writes", "status"):
        assert col in sql
    env_example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    assert "DEPRECATED" in env_example.upper()
