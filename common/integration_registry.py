"""Integration connection registry, secret rotation, source gate, and environment scoping (M09-01).

Covers:
- REQ-KNW-186: Integration tokens live in the M02 encrypted secret store and rotate without restart.
- REQ-KNW-175: Unified connection block shape (`type`, `create`, `secretName`, `connection`).
- REQ-KNW-024: `require_connected(type, org_id)` refuses external sources until connected.
- REQ-INT-096: `join_by_environment` refuses cross-environment joins with an error and no data.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

from common.github_identity import GitHubPermissionError, check_github_write_connection
from secrets_store import SecretStore

log = logging.getLogger("cinipal.integrations")

INTEGRATION_TYPES: frozenset[str] = frozenset({
    "grafana",
    "loki",
    "mimir",
    "prometheus",
    "datadog",
    "elasticsearch",
    "sentry",
    "kubernetes",
    "aws",
    "github",
    "mcp",
})

CONNECTION_STATUSES: frozenset[str] = frozenset({"connected", "failed", "unknown"})


class ConnectionRegistryError(ValueError):
    """Base error for connection registry validation or lookup failures."""


class ConnectionNotReadyError(ConnectionRegistryError):
    """Raised by `require_connected` when the underlying integration is not connected."""


class EnvironmentMismatchError(ConnectionRegistryError):
    """Raised when attempting to join alerts, logs, or dashboards across different environments."""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def validate_connection_spec(
    *,
    org_id: str,
    type: str,
    create_flag: bool,
    secret_ref: str,
    connection: dict[str, Any],
    environment: str,
    status: str = "unknown",
) -> None:
    """Validate required fields and the REQ-KNW-175 connection block shape."""
    if not org_id or not str(org_id).strip():
        raise ConnectionRegistryError("org_id is required")
    if type not in INTEGRATION_TYPES:
        raise ConnectionRegistryError(
            f"unknown integration type {type!r}; expected one of {sorted(INTEGRATION_TYPES)}"
        )
    if not isinstance(create_flag, bool):
        raise ConnectionRegistryError("create_flag must be a boolean")
    if not secret_ref or not str(secret_ref).strip():
        raise ConnectionRegistryError("secret_ref (secretName) is required")
    if not isinstance(connection, dict):
        raise ConnectionRegistryError("connection block must be a JSON object")
    if not environment or not str(environment).strip():
        raise ConnectionRegistryError("environment is required and cannot be empty")
    if status not in CONNECTION_STATUSES:
        raise ConnectionRegistryError(f"invalid status {status!r}")


@dataclass
class IntegrationConnection:
    id: str
    org_id: str
    type: str
    create_flag: bool
    secret_ref: str
    connection: dict[str, Any]
    environment: str
    disable_writes: bool = True
    status: str = "unknown"
    secret_version: int = 1
    secret_id: str | None = None
    created_at: str = field(default_factory=_now_iso)
    updated_at: str = field(default_factory=_now_iso)

    def to_satellite_block(self) -> dict[str, Any]:
        """REQ-KNW-175 unified shape: type, create, secretName, connection (never raw secrets)."""
        return {
            "type": self.type,
            "create": self.create_flag,
            "secretName": self.secret_ref,
            "connection": dict(self.connection),
        }

    def to_public_dict(self) -> dict[str, Any]:
        """API-safe representation; never contains plaintext secret values."""
        return {
            "id": self.id,
            "org_id": self.org_id,
            "type": self.type,
            "create": self.create_flag,
            "secretName": self.secret_ref,
            "secret_ref": self.secret_ref,
            "secret_version": self.secret_version,
            "connection": dict(self.connection),
            "environment": self.environment,
            "disable_writes": self.disable_writes,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class IntegrationRegistry:
    """Org-scoped connection registry backed by M02 `SecretStore` for live rotation."""

    def __init__(self, secret_store: SecretStore | None = None) -> None:
        self._secret_store = secret_store
        self._rows: dict[tuple[str, str], IntegrationConnection] = {}
        self._secret_ids_by_version: dict[tuple[str, str, int], str] = {}

    def create(
        self,
        org_id: str,
        *,
        type: str,
        create_flag: bool = True,
        secret_ref: str,
        connection: dict[str, Any],
        environment: str,
        disable_writes: bool = True,
        status: str = "unknown",
        secret_value: bytes | str | None = None,
    ) -> IntegrationConnection:
        validate_connection_spec(
            org_id=org_id,
            type=type,
            create_flag=create_flag,
            secret_ref=secret_ref,
            connection=connection,
            environment=environment,
            status=status,
        )
        try:
            check_github_write_connection(
                integration_type=type, disable_writes=disable_writes, connection=connection,
            )
        except GitHubPermissionError as exc:
            raise ConnectionRegistryError(str(exc)) from None
        conn_id = str(uuid.uuid4())
        secret_id: str | None = None
        secret_version = 1
        if secret_value is not None:
            if self._secret_store is None:
                raise ConnectionRegistryError("secret_store is required to store a secret value")
            raw = secret_value.encode("utf-8") if isinstance(secret_value, str) else bytes(secret_value)
            ver = self._secret_store.put(org_id, conn_id, "read", raw)
            secret_id = ver.secret_id
            secret_version = int(ver)
            self._secret_ids_by_version[(org_id, conn_id, secret_version)] = secret_id

        row = IntegrationConnection(
            id=conn_id,
            org_id=org_id,
            type=type,
            create_flag=create_flag,
            secret_ref=secret_ref.strip(),
            connection=dict(connection),
            environment=environment.strip(),
            disable_writes=bool(disable_writes),
            status=status,
            secret_version=secret_version,
            secret_id=secret_id,
        )
        self._rows[(org_id, conn_id)] = row
        log.info(
            "integration connection created: id=%s org=%s type=%s env=%s secret_ref=%s",
            conn_id,
            org_id,
            type,
            row.environment,
            row.secret_ref,
        )
        return row

    def get(self, org_id: str, connection_id: str) -> IntegrationConnection | None:
        return self._rows.get((org_id, connection_id))

    def list(
        self,
        org_id: str,
        *,
        type: str | None = None,
        environment: str | None = None,
    ) -> list[IntegrationConnection]:
        out: list[IntegrationConnection] = []
        for (row_org, _), row in self._rows.items():
            if row_org != org_id:
                continue
            if type is not None and row.type != type:
                continue
            if environment is not None and row.environment != environment:
                continue
            out.append(row)
        return out

    def set_status(self, org_id: str, connection_id: str, status: str) -> IntegrationConnection:
        if status not in CONNECTION_STATUSES:
            raise ConnectionRegistryError(f"invalid status {status!r}")
        row = self._rows.get((org_id, connection_id))
        if row is None:
            raise ConnectionRegistryError(f"connection {connection_id} not found for org {org_id}")
        row.status = status
        row.updated_at = _now_iso()
        return row

    def rotate_secret(
        self,
        org_id: str,
        connection_id: str,
        new_value: bytes | str,
    ) -> tuple[IntegrationConnection, int]:
        """Rotate token in place (no restart), bump secret_version, and revoke old value."""
        if self._secret_store is None:
            raise ConnectionRegistryError("secret_store is required to rotate secrets")
        row = self._rows.get((org_id, connection_id))
        if row is None:
            raise ConnectionRegistryError(f"connection {connection_id} not found for org {org_id}")

        # Revoke prior versions so old values are never kept readable after rotation (REQ-KNW-186).
        self._secret_store.revoke_all(connection_id, org=org_id)

        raw = new_value.encode("utf-8") if isinstance(new_value, str) else bytes(new_value)
        ver = self._secret_store.put(org_id, connection_id, "read", raw)
        row.secret_id = ver.secret_id
        row.secret_version = int(ver)
        row.updated_at = _now_iso()
        self._secret_ids_by_version[(org_id, connection_id, row.secret_version)] = ver.secret_id
        log.info(
            "integration secret rotated: id=%s org=%s secret_ref=%s version=%d",
            connection_id,
            org_id,
            row.secret_ref,
            row.secret_version,
        )
        return row, row.secret_version

    def read_secret(
        self,
        org_id: str,
        connection_id: str,
        *,
        caller: str = "tool_server",
    ) -> bytes:
        """Read the current active secret value at call time (never cached across rotations)."""
        if self._secret_store is None:
            raise ConnectionRegistryError("secret_store is not configured")
        row = self._rows.get((org_id, connection_id))
        if row is None or not row.secret_id:
            raise ConnectionRegistryError(f"no active secret for connection {connection_id}")
        return self._secret_store.get_for_use(row.secret_id, caller)

    def require_connected(self, integration_type: str, org_id: str) -> IntegrationConnection:
        """REQ-KNW-024 source gate: refuse external sources unless an active connection is `connected`."""
        if integration_type not in INTEGRATION_TYPES:
            raise ConnectionNotReadyError(
                f"cannot add source: unknown integration connection '{integration_type}'"
            )
        matches = self.list(org_id, type=integration_type)
        for row in matches:
            if row.status == "connected":
                return row
        if matches:
            statuses = ", ".join(sorted({m.status for m in matches}))
            raise ConnectionNotReadyError(
                f"cannot add source: integration connection '{integration_type}' is not connected (status: {statuses})"
            )
        raise ConnectionNotReadyError(
            f"cannot add source: integration connection '{integration_type}' is missing"
        )


def join_by_environment(
    alert_row: dict[str, Any],
    records: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """REQ-INT-096 environment join guard: refuse to link alerts with logs/dashboards from another env."""
    alert_env = str(alert_row.get("environment") or "").strip()
    alert_org = str(alert_row.get("org_id") or "").strip()
    if not alert_env or not alert_org:
        raise EnvironmentMismatchError("alert row must carry non-empty 'environment' and 'org_id'")

    joined: list[dict[str, Any]] = []
    for rec in records:
        rec_env = str(rec.get("environment") or "").strip()
        rec_org = str(rec.get("org_id") or alert_org).strip()
        if not rec_env:
            raise EnvironmentMismatchError("record is missing required 'environment' field")
        if rec_org != alert_org:
            raise EnvironmentMismatchError(
                f"cross-org join refused: alert org={alert_org!r} vs record org={rec_org!r}"
            )
        if rec_env != alert_env:
            raise EnvironmentMismatchError(
                f"cross-environment join refused: alert environment={alert_env!r} vs record environment={rec_env!r}"
            )
        joined.append(rec)
    return joined
