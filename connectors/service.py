"""Connection save-verify-rollback application flow."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Mapping

from secrets_store import SECRET_PURPOSES, SecretStore, redact_text

from .base import (
    ConfigValidationError,
    ConnectorPlugin,
    HealthResult,
    SecretValues,
    redact_with_secrets,
    validate_plugin_config,
    validate_plugin_scope,
)
from .plugins import built_in_plugins, register_plugins
from .store import (
    ConnectionNotFoundError, ConnectionRecord, ConnectionStoreBase, normalize_environments, resolve_access_level,
)


class ConnectionValidationError(ValueError):
    """A connection request failed validation before persistence."""


@dataclass(frozen=True)
class ConnectionSaveResult:
    """Outcome of one save. ``error`` and ``health.detail`` are redacted and contain no secret."""

    connection: ConnectionRecord
    ok: bool
    health: HealthResult | None = None
    error: str = ""
    rolled_back: Mapping[str, int | None] = field(default_factory=dict)
    created: bool = False

    def public_dict(self) -> dict[str, Any]:
        return {
            "connection": self.connection.public_dict(),
            "ok": self.ok,
            "health": {
                "ok": self.health.ok,
                "detail": self.health.detail,
                "latency_ms": self.health.latency_ms,
            } if self.health else None,
            "error": self.error,
            "rolled_back": dict(self.rolled_back),
            "created": self.created,
        }


def normalize_credentials(credentials: Mapping[str, str | bytes] | None) -> dict[str, str | bytes]:
    if credentials is None:
        return {}
    if not isinstance(credentials, Mapping):
        raise ConnectionValidationError("credentials must be an object keyed by purpose")
    normalized: dict[str, str | bytes] = {}
    for raw_purpose, value in credentials.items():
        purpose = str(raw_purpose or "").strip().lower()
        if purpose not in SECRET_PURPOSES:
            raise ConnectionValidationError("credential purpose must be one of read, write or mcp_auth")
        if isinstance(value, bytes):
            if not value:
                raise ConnectionValidationError(f"credential {purpose} must not be empty")
            normalized[purpose] = value
        elif isinstance(value, str):
            if not value.strip():
                raise ConnectionValidationError(f"credential {purpose} must not be empty")
            normalized[purpose] = value
        else:
            raise ConnectionValidationError(f"credential {purpose} must be text or bytes")
    return normalized


def validate_connection_input(name: str, environments) -> tuple[str, tuple[str, ...]]:
    clean_name = str(name or "").strip()
    if not clean_name:
        raise ConnectionValidationError("connection name must not be blank")
    if len(clean_name) > 120:
        raise ConnectionValidationError("connection name must be at most 120 characters")
    try:
        envs = normalize_environments(environments)
    except ValueError as exc:
        raise ConnectionValidationError(str(exc)) from exc
    return clean_name, envs


def redact_health_text(text: object, secrets: SecretValues) -> str:
    """Apply exact-credential redaction first, then the shared token/env redactor."""
    return redact_text(redact_with_secrets(text, secrets))


class ConnectionService:
    """Application service implementing REQ-INT-001 and REQ-INT-004."""

    def __init__(
        self,
        connections: ConnectionStoreBase,
        secret_store: SecretStore | None,
        plugins: Mapping[str, ConnectorPlugin] | None = None,
        *,
        secret_repo=None,
        audit_store=None,
        mcp_servers=None,
    ):
        self.connections = connections
        self.secret_store = secret_store
        self.secret_repo = secret_store.repo if secret_store is not None else secret_repo
        self.plugins = built_in_plugins() if plugins is None else register_plugins(plugins)
        self.audit_store = audit_store
        self.mcp_servers = mcp_servers

    def _record_integration(self, org_id: str, connection: ConnectionRecord, operation: str, actor_id: str | None) -> None:
        if self.audit_store is None:
            return
        from app.audit import integration_lifecycle_event
        from app.store.audit import insert_audit_events

        event = integration_lifecycle_event(
            org_id, operation,
            integration_id=connection.id, name=connection.name, plugin=connection.plugin,
            created_by=actor_id or connection.created_by,
        )
        insert_audit_events(self.audit_store, [event.to_row()])

    def plugin_for(self, plugin_id: str) -> ConnectorPlugin:
        key = str(plugin_id or "").strip()
        plugin = self.plugins.get(key)
        if plugin is None:
            raise ConnectionValidationError(f"unknown connection plugin: {key or '<empty>'}")
        return plugin

    def validate(self, *, name: str, plugin_id: str, environments, config: Mapping[str, Any],
                 credentials: Mapping[str, str | bytes] | None) -> tuple[str, tuple[str, ...], ConnectorPlugin, dict[str, str | bytes]]:
        clean_name, envs = validate_connection_input(name, environments)
        plugin = self.plugin_for(plugin_id)
        try:
            validate_plugin_config(plugin, config)
            validate_plugin_scope(plugin)
        except ConfigValidationError as exc:
            raise ConnectionValidationError(str(exc)) from exc
        return clean_name, envs, plugin, normalize_credentials(credentials)

    def save(
        self,
        org_id: str,
        *,
        name: str,
        plugin_id: str,
        environments=None,
        config: Mapping[str, Any] | None = None,
        credentials: Mapping[str, str | bytes] | None = None,
        connection_id: str | None = None,
        write_enabled: bool | None = None,
        access_level: str | None = None,
        actor_role: str | None = None,
        actor_id: str | None = None,
        audit_access_change: Callable[[str, str, str], None] | None = None,
    ) -> ConnectionSaveResult:
        """Validate, persist, verify, then either mark healthy or roll credentials back.

        Schema and input validation happen before the first write. The connection row is
        deliberately committed as ``unverified`` before ``health()`` runs, so a plugin can
        observe the row and a crashed verification never looks like a verified save.
        """
        level = resolve_access_level(access_level, write_enabled)
        if level == "read_write" and actor_role != "admin":
            raise PermissionError("Only admins can enable connection write access.")
        raw_config = dict(config) if config is not None else {}
        plugin_key = str(plugin_id or "").strip()
        plugin = self.plugin_for(plugin_id)
        if hasattr(plugin, "normalize_config"):
            try:
                raw_config = plugin.normalize_config(raw_config)
            except ConfigValidationError as exc:
                raise ConnectionValidationError(str(exc)) from exc
        clean_name, envs, plugin, secret_values = self.validate(
            name=name,
            plugin_id=plugin_id,
            environments=environments,
            config=raw_config,
            credentials=credentials,
        )
        config = dict(raw_config)
        plugin = plugin.for_connection(self.connections, org_id)
        try:
            plugin.check_config(config)
        except ConfigValidationError as exc:
            raise ConnectionValidationError(str(exc)) from exc
        if self.secret_store is None:
            raise ConnectionValidationError("The connection credential service is unavailable.")

        created = connection_id is None
        previous_level = "read_only"
        if created:
            connection = self.connections.create_connection(
                org_id,
                clean_name,
                plugin_key,
                envs,
                config,
                access_level=level,
                scope_text=plugin.scope_text,
                created_by=actor_id,
            )
        else:
            if level is not None:
                previous = self.connections.get_connection(str(connection_id), org_id=org_id)
                if previous is None:
                    raise ConnectionNotFoundError(connection_id)
                previous_level = previous.access_level
            connection = self.connections.update_connection(
                str(connection_id),
                org_id,
                name=clean_name,
                plugin=plugin_key,
                environments=envs,
                config=config,
                status="unverified",
                access_level=level,
                scope_text=plugin.scope_text,
            )
        if level is not None and level != previous_level and audit_access_change is not None:
            audit_access_change(connection.id, previous_level, level)
        self._record_integration(org_id, connection, "created" if created else "updated", actor_id)

        previous_active = {
            purpose: self.secret_store.active_secret(connection.id, purpose, org=org_id)
            for purpose in secret_values
        }
        for purpose, value in secret_values.items():
            self.secret_store.put(org_id, connection.id, purpose, value)

        plugin = plugin.with_secrets(self.secret_store, org_id, connection.id)
        started = time.monotonic()
        try:
            health = plugin.health(config, {purpose: value for purpose, value in secret_values.items() if purpose != "write"})
        except Exception as exc:
            elapsed = int((time.monotonic() - started) * 1000)
            health = HealthResult(False, f"health check raised {type(exc).__name__}: {exc}", elapsed)
        if health.latency_ms <= 0:
            health = HealthResult(health.ok, health.detail, int((time.monotonic() - started) * 1000), health.pending)
        detail = redact_health_text(health.detail or ("ok" if health.ok else "health check failed"), secret_values)
        health = HealthResult(bool(health.ok), detail, max(0, int(health.latency_ms)), health.pending)

        if health.ok:
            # A pending check proves nothing: the row stays unverified, with no health result.
            if not health.pending:
                self.connections.record_health(
                    org_id,
                    connection.id,
                    ok=True,
                    detail_redacted=detail,
                    latency_ms=health.latency_ms,
                    status="healthy",
                )
            connection = self.connections.get_connection(connection.id, org_id=org_id) or connection
            self._sync_mcp_server(connection, health_ok=health.ok and not health.pending, last_error=None)
            return ConnectionSaveResult(connection, True, health, created=created)

        rolled_back: dict[str, int | None] = {}
        for purpose in secret_values:
            self.secret_store.rollback(connection.id, purpose, org=org_id)
            previous = previous_active.get(purpose)
            if previous is not None:
                self.secret_store.activate(previous.id)
            rolled_back[purpose] = previous.version if previous is not None else None
        self.connections.record_health(
            org_id,
            connection.id,
            ok=False,
            detail_redacted=detail,
            latency_ms=health.latency_ms,
            status=plugin.failed_health_status,
        )
        connection = self.connections.get_connection(connection.id, org_id=org_id) or connection
        self._sync_mcp_server(connection, health_ok=False, last_error=detail)
        return ConnectionSaveResult(connection, False, health, error=detail, rolled_back=rolled_back, created=created)

    def set_access_level(
        self, org_id: str, connection_id: str, access_level: str, *, actor_role: str,
        audit_access_change: Callable[[str, str, str], None] | None = None,
    ) -> ConnectionRecord:
        if actor_role != "admin":
            raise PermissionError("Only admins can change connection access.")
        row = self.connections.get_connection(connection_id, org_id=org_id)
        if row is None:
            raise ConnectionNotFoundError(connection_id)
        if row.access_level == access_level:
            return row
        updated = self.connections.set_access_level(org_id, connection_id, access_level)
        if audit_access_change is not None:
            audit_access_change(connection_id, row.access_level, access_level)
        self._record_integration(org_id, updated, "updated", None)
        return updated

    def delete(self, org_id: str, connection_id: str, *, actor_id: str | None = None) -> ConnectionRecord:
        row = self.connections.get_connection(connection_id, org_id=org_id)
        if row is None:
            raise ConnectionNotFoundError(connection_id)
        deleted = self.connections.delete_connection(org_id, connection_id)
        if deleted is None:
            raise ConnectionNotFoundError(connection_id)
        self._record_integration(org_id, deleted, "deleted", actor_id)
        return deleted

    def check_health(self, org_id: str, connection_id: str) -> ConnectionSaveResult:
        """Re-run health using the active read credential and store healthy/unhealthy status.

        Save failures intentionally leave the row unverified. This separate check is the
        operation that classifies an existing connection as healthy or unhealthy.
        """
        connection = self.connections.get_connection(connection_id, org_id=org_id)
        if connection is None:
            raise KeyError(connection_id)
        if connection.status == "credentials_revoked":
            return ConnectionSaveResult(connection, False, error="Connection credentials are revoked.")
        plugin = self.plugin_for(connection.plugin).for_connection(self.connections, org_id, connection.id)
        plugin = plugin.with_secrets(self.secret_store, org_id, connection.id)
        secret_values: dict[str, bytes] = {}
        started = time.monotonic()
        try:
            url = connection.config.get("base_url") or connection.config.get("url")
            if url:
                self.connections.require_destination(org_id, connection.id, str(url))
            if self.secret_store is not None:
                active = self.secret_store.active_secret(connection.id, "read", org=org_id)
                if active is not None:
                    secret_values["read"] = self.secret_store.get_for_use(active.id, "tool_server", org_id=org_id)
            elif self.secret_repo is not None and any(
                row.status == "active" for row in self.secret_repo.list_for_connection(
                    connection.id, org_id=org_id, purpose="read",
                )
            ):
                raise RuntimeError("read credential store is unavailable")
            health = plugin.health(connection.config, secret_values)
        except Exception as exc:
            health = HealthResult(False, f"health check raised {type(exc).__name__}",
                                  int((time.monotonic() - started) * 1000))
        detail = redact_health_text(health.detail or ("ok" if health.ok else "health check failed"), secret_values)
        health = HealthResult(bool(health.ok), detail, max(0, int(health.latency_ms)))
        self.connections.record_health(
            org_id,
            connection.id,
            ok=health.ok,
            detail_redacted=detail,
            latency_ms=health.latency_ms,
            status="healthy" if health.ok else "unhealthy",
            expected_updated_at=connection.updated_at,
        )
        updated = self.connections.get_connection(connection.id, org_id=org_id) or connection
        self._sync_mcp_server(updated, health_ok=health.ok, last_error=None if health.ok else detail)
        return ConnectionSaveResult(updated, health.ok, health, error="" if health.ok else detail)

    def _sync_mcp_server(self, connection: ConnectionRecord, *, health_ok: bool, last_error: str | None) -> None:
        if self.mcp_servers is None or connection.plugin != "mcp":
            return
        from tools.mcp_servers import record_from_connection

        credential_ref = None
        if self.secret_store is not None:
            active = self.secret_store.active_secret(connection.id, "mcp_auth", org=connection.org_id)
            if active is not None:
                credential_ref = active.id
        self.mcp_servers.upsert(record_from_connection(
            connection, credential_ref=credential_ref,
            health="healthy" if health_ok else "unhealthy", last_error=last_error,
        ))
