"""Registry of integration tools and their org-level permissions.

The registry owns two safety decisions: whether a tool is a read or a write, and
which one of the three permission values it currently has. Registration is
idempotent on (org_id, connection_id, name). Re-registering a tool refreshes its
classification and schema hash, while a non-default permission value is preserved
as an org-level override.
"""

import hashlib
import json
import threading
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping

DEFAULT_ORG_ID = "00000000-0000-4000-8000-000000000001"


class ToolKind(str, Enum):
    READ = "read"
    WRITE = "write"


class ToolPermission(str, Enum):
    BLOCKED = "blocked"
    NEEDS_APPROVAL = "needs_approval"
    ALWAYS_ALLOW = "always_allow"


class ClassifiedBy(str, Enum):
    PLUGIN = "plugin"
    ADMIN = "admin"
    MCP_HINT = "mcp_hint"
    DEFAULT = "default"


class ToolBlockedError(PermissionError):
    """Raised before a proposal is written for a blocked or unknown tool."""

    def __init__(self, tool_id: str | None, org_id: str | None = None):
        self.tool_id = str(tool_id) if tool_id else None
        self.org_id = org_id
        which = self.tool_id or "<unknown>"
        super().__init__(f"tool {which} is blocked")


BlockedToolError = ToolBlockedError


@dataclass(frozen=True)
class ToolSpec:
    """Input record for registering one tool.

    `metadata` is connector-specific data that is not part of the SQL row (for the
    demo actions: path, parameter name and service). The registry schema intentionally
    stores only the security classification and identity of a tool.
    """

    org_id: str
    connection_id: str
    name: str
    kind: ToolKind | str | None = None
    classified_by: ClassifiedBy | str = ClassifiedBy.DEFAULT
    input_schema_sha256: str | None = None
    input_schema: Mapping[str, Any] | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolRecord:
    """One registered tool. Supports both attribute and mapping-style reads."""

    id: str
    org_id: str
    connection_id: str
    name: str
    kind: ToolKind
    permission: ToolPermission
    classified_by: ClassifiedBy
    classified_at: datetime
    input_schema_sha256: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __getitem__(self, key: str):
        try:
            return getattr(self, key)
        except AttributeError as e:
            raise KeyError(key) from e

    def get(self, key: str, default=None):
        return getattr(self, key, default)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "org_id": self.org_id,
            "connection_id": self.connection_id,
            "name": self.name,
            "kind": self.kind,
            "permission": self.permission,
            "classified_by": self.classified_by,
            "classified_at": self.classified_at,
            "input_schema_sha256": self.input_schema_sha256,
            "metadata": dict(self.metadata),
        }


def schema_sha256(schema: Mapping[str, Any] | None) -> str | None:
    if schema is None:
        return None
    canonical = json.dumps(schema, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def coerce_kind(value) -> ToolKind:
    """A missing or unrecognized classification fails closed as a write."""
    if isinstance(value, ToolKind):
        return value
    if value is None or str(value).strip() == "":
        return ToolKind.WRITE
    try:
        return ToolKind(str(value).strip().lower())
    except ValueError:
        return ToolKind.WRITE


def coerce_permission(value) -> ToolPermission:
    if isinstance(value, ToolPermission):
        return value
    return ToolPermission(str(value).strip().lower())


def coerce_classified_by(value) -> ClassifiedBy:
    if value is None or str(value).strip() == "":
        return ClassifiedBy.DEFAULT
    if isinstance(value, ClassifiedBy):
        return value
    return ClassifiedBy(str(value).strip().lower())


def default_permission(kind: ToolKind) -> ToolPermission:
    return ToolPermission.ALWAYS_ALLOW if kind is ToolKind.READ else ToolPermission.NEEDS_APPROVAL


def _field(tool, name: str, default=None):
    if isinstance(tool, Mapping):
        return tool.get(name, default)
    return getattr(tool, name, default)


def normalize_tool(tool) -> ToolSpec:
    if isinstance(tool, ToolSpec):
        raw = tool
    else:
        raw = ToolSpec(
            org_id=_field(tool, "org_id"),
            connection_id=_field(tool, "connection_id"),
            name=_field(tool, "name"),
            kind=_field(tool, "kind"),
            classified_by=_field(tool, "classified_by", ClassifiedBy.DEFAULT),
            input_schema_sha256=_field(tool, "input_schema_sha256"),
            input_schema=_field(tool, "input_schema"),
            metadata=_field(tool, "metadata", {}) or {},
        )
    org_id = str(raw.org_id or "").strip()
    connection_id = str(raw.connection_id or "").strip()
    name = str(raw.name or "").strip()
    if not org_id:
        raise ValueError("tool registration requires a non-empty org_id")
    if not connection_id:
        raise ValueError("tool registration requires a non-empty connection_id")
    if not name:
        raise ValueError("tool registration requires a non-empty name")
    sha = raw.input_schema_sha256 or schema_sha256(raw.input_schema)
    return ToolSpec(
        org_id=org_id,
        connection_id=connection_id,
        name=name,
        kind=coerce_kind(raw.kind),
        classified_by=coerce_classified_by(raw.classified_by),
        input_schema_sha256=sha,
        input_schema=raw.input_schema,
        metadata=dict(raw.metadata or {}),
    )


class ToolRegistryBase:
    """Shared behavior of the in-memory and Postgres-backed registries."""

    def register(self, tool) -> ToolRecord:
        raise NotImplementedError

    def classify(self, tool, kind) -> ToolRecord:
        spec = normalize_tool(tool)
        return self.register(replace(spec, kind=coerce_kind(kind)))

    def permission_for(self, tool_id: str | None, org_id: str | None = None) -> ToolPermission:
        raise NotImplementedError

    def request_action(self, tool_id: str | None, org_id: str | None = None) -> ToolPermission:
        """Return the permission when an action may be proposed; blocked is a hard stop."""
        permission = self.permission_for(tool_id, org_id=org_id)
        if permission is ToolPermission.BLOCKED:
            raise ToolBlockedError(tool_id, org_id)
        return permission


class InMemoryToolRegistry(ToolRegistryBase):
    """Thread-safe in-memory registry used by unit tests and the connector test fake."""

    def __init__(self):
        self.lock = threading.Lock()
        self._by_key: dict[tuple[str, str, str], ToolRecord] = {}
        self._by_id: dict[str, ToolRecord] = {}

    def register(self, tool) -> ToolRecord:
        spec = normalize_tool(tool)
        key = (spec.org_id, spec.connection_id, spec.name)
        now = datetime.now(timezone.utc)
        with self.lock:
            existing = self._by_key.get(key)
            if existing is None:
                row = ToolRecord(
                    id=str(uuid.uuid4()),
                    org_id=spec.org_id,
                    connection_id=spec.connection_id,
                    name=spec.name,
                    kind=spec.kind,
                    permission=default_permission(spec.kind),
                    classified_by=spec.classified_by,
                    classified_at=now,
                    input_schema_sha256=spec.input_schema_sha256,
                    metadata=dict(spec.metadata),
                )
            else:
                permission = existing.permission
                if permission == default_permission(existing.kind):
                    # No org-level override is visible: a changed classification gets that kind's
                    # default. A non-default value is preserved as the admin's decision.
                    permission = default_permission(spec.kind)
                row = replace(
                    existing,
                    kind=spec.kind,
                    permission=permission,
                    classified_by=spec.classified_by,
                    classified_at=now,
                    input_schema_sha256=spec.input_schema_sha256,
                    metadata={**existing.metadata, **spec.metadata},
                )
            self._by_key[key] = row
            self._by_id[row.id] = row
            return row

    def get(self, tool_id: str | None, org_id: str | None = None) -> ToolRecord | None:
        if tool_id is None:
            return None
        with self.lock:
            row = self._by_id.get(str(tool_id))
        if row is None or (org_id is not None and row.org_id != org_id):
            return None
        return row

    def find_by_name(self, org_id: str, connection_id: str, name: str) -> ToolRecord | None:
        with self.lock:
            return self._by_key.get((org_id, connection_id, name))

    def list_tools(
        self,
        org_id: str | None = None,
        *,
        connection_id: str | None = None,
        kind: ToolKind | str | None = None,
    ) -> list[ToolRecord]:
        wanted_kind = coerce_kind(kind) if kind is not None else None
        with self.lock:
            rows = list(self._by_key.values())
        return [
            row for row in rows
            if (org_id is None or row.org_id == org_id)
            and (connection_id is None or row.connection_id == connection_id)
            and (wanted_kind is None or row.kind is wanted_kind)
        ]

    def set_permission(self, tool_id: str, permission, org_id: str | None = None) -> ToolRecord:
        value = coerce_permission(permission)
        with self.lock:
            row = self._by_id.get(str(tool_id))
            if row is None or (org_id is not None and row.org_id != org_id):
                raise KeyError(f"unknown tool: {tool_id}")
            updated = replace(row, permission=value)
            self._by_id[updated.id] = updated
            self._by_key[(updated.org_id, updated.connection_id, updated.name)] = updated
            return updated

    def permission_for(self, tool_id: str | None, org_id: str | None = None) -> ToolPermission:
        row = self.get(tool_id, org_id=org_id)
        return row.permission if row else ToolPermission.BLOCKED


class PostgresToolRegistry(ToolRegistryBase):
    """Postgres-backed registry. `store` is the M01 store object with connection()."""

    def __init__(self, store):
        self.store = store

    @staticmethod
    def _record(row) -> ToolRecord:
        return ToolRecord(
            id=str(row["id"]),
            org_id=str(row["org_id"]),
            connection_id=str(row["connection_id"]),
            name=row["name"],
            kind=ToolKind(row["kind"]),
            permission=ToolPermission(row["permission"]),
            classified_by=ClassifiedBy(row["classified_by"]),
            classified_at=row["classified_at"],
            input_schema_sha256=row["input_schema_sha256"],
            metadata={},
        )

    def register(self, tool) -> ToolRecord:
        spec = normalize_tool(tool)
        with self.store.connection() as conn:
            row = conn.execute(
                """
                INSERT INTO tools (
                    org_id, connection_id, name, kind, permission,
                    classified_by, input_schema_sha256
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (org_id, connection_id, name) DO UPDATE SET
                    kind = EXCLUDED.kind,
                    permission = CASE
                        WHEN tools.permission <> CASE tools.kind
                            WHEN 'read' THEN 'always_allow'
                            ELSE 'needs_approval'
                        END THEN tools.permission
                        ELSE CASE EXCLUDED.kind
                            WHEN 'read' THEN 'always_allow'
                            ELSE 'needs_approval'
                        END
                    END,
                    classified_by = EXCLUDED.classified_by,
                    classified_at = now(),
                    input_schema_sha256 = EXCLUDED.input_schema_sha256
                RETURNING id, org_id, connection_id, name, kind, permission,
                          classified_by, classified_at, input_schema_sha256
                """,
                (
                    spec.org_id,
                    spec.connection_id,
                    spec.name,
                    spec.kind.value,
                    default_permission(spec.kind).value,
                    spec.classified_by.value,
                    spec.input_schema_sha256,
                ),
            ).fetchone()
        return self._record(row)

    def get(self, tool_id: str | None, org_id: str | None = None) -> ToolRecord | None:
        if tool_id is None:
            return None
        clauses = ["id = %s"]
        params: list[Any] = [str(tool_id)]
        if org_id is not None:
            clauses.append("org_id = %s")
            params.append(org_id)
        with self.store.connection() as conn:
            row = conn.execute(
                """
                SELECT id, org_id, connection_id, name, kind, permission,
                       classified_by, classified_at, input_schema_sha256
                FROM tools
                """
                + " WHERE " + " AND ".join(clauses),
                params,
            ).fetchone()
        return self._record(row) if row else None

    def find_by_name(self, org_id: str, connection_id: str, name: str) -> ToolRecord | None:
        with self.store.connection() as conn:
            row = conn.execute(
                """
                SELECT id, org_id, connection_id, name, kind, permission,
                       classified_by, classified_at, input_schema_sha256
                FROM tools
                WHERE org_id = %s AND connection_id = %s AND name = %s
                """,
                (org_id, connection_id, name),
            ).fetchone()
        return self._record(row) if row else None

    def list_tools(
        self,
        org_id: str | None = None,
        *,
        connection_id: str | None = None,
        kind: ToolKind | str | None = None,
    ) -> list[ToolRecord]:
        clauses = ["TRUE"]
        params: list[Any] = []
        if org_id is not None:
            clauses.append("org_id = %s")
            params.append(org_id)
        if connection_id is not None:
            clauses.append("connection_id = %s")
            params.append(connection_id)
        if kind is not None:
            clauses.append("kind = %s")
            params.append(coerce_kind(kind).value)
        sql = (
            "SELECT id, org_id, connection_id, name, kind, permission, "
            "classified_by, classified_at, input_schema_sha256 FROM tools WHERE "
            + " AND ".join(clauses)
            + " ORDER BY connection_id, name"
        )
        with self.store.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._record(row) for row in rows]

    def set_permission(self, tool_id: str, permission, org_id: str | None = None) -> ToolRecord:
        value = coerce_permission(permission)
        clauses = ["id = %s"]
        params: list[Any] = [value.value, str(tool_id)]
        if org_id is not None:
            clauses.append("org_id = %s")
            params.append(org_id)
        with self.store.connection() as conn:
            row = conn.execute(
                """
                UPDATE tools
                SET permission = %s
                """
                + " WHERE " + " AND ".join(clauses)
                + """
                RETURNING id, org_id, connection_id, name, kind, permission,
                          classified_by, classified_at, input_schema_sha256
                """,
                params,
            ).fetchone()
        if row is None:
            raise KeyError(f"unknown tool: {tool_id}")
        return self._record(row)

    def permission_for(self, tool_id: str | None, org_id: str | None = None) -> ToolPermission:
        row = self.get(tool_id, org_id=org_id)
        return row.permission if row else ToolPermission.BLOCKED


def registry_for_store(store):
    """Choose the registry implementation matching the M01 store implementation."""
    if getattr(store, "is_memory", False):
        return InMemoryToolRegistry()
    return PostgresToolRegistry(store)


DEMO_CONNECTION_IDS = {
    "orders-sync": "6db065bf-cebe-5ed7-9f8c-768bbd9d1a24",
    "payment-webhook": "d9c6b0fa-23c8-52da-a58c-0972eb806af5",
}


@dataclass(frozen=True)
class DemoFixTool:
    name: str
    path: str
    param: str | None
    service: str


# Canonical declarations of the six existing demo write actions. connector/app/messages.py
# builds FIX_ACTIONS from these records, so the action names have one owner.
DEMO_FIX_TOOLS = (
    DemoFixTool("rebuild_price_cache", "rebuild-price-cache", None, "orders-sync"),
    DemoFixTool("lower_sync_rate", "lower-sync-rate", "supplier", "orders-sync"),
    DemoFixTool("restart_worker_pool", "restart-worker-pool", "pool", "orders-sync"),
    DemoFixTool("disable_flag", "disable-flag", "flag", "orders-sync"),
    DemoFixTool("restart_consumer", "restart-consumer", "consumer", "orders-sync"),
    DemoFixTool("reload_signing_key", "reload-signing-key", "key_id", "payment-webhook"),
)


def demo_connection_id(service: str | None) -> str | None:
    return DEMO_CONNECTION_IDS.get(str(service or ""))


def _demo_input_schema(param: str | None) -> dict:
    if param is None:
        return {"type": "object", "additionalProperties": False}
    return {
        "type": "object",
        "properties": {
            param: {"type": "string", "pattern": "^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"},
        },
        "required": [param],
        "additionalProperties": False,
    }


def demo_tool_specs(org_id: str = DEFAULT_ORG_ID) -> list[ToolSpec]:
    return [
        ToolSpec(
            org_id=org_id,
            connection_id=DEMO_CONNECTION_IDS[tool.service],
            name=tool.name,
            kind=ToolKind.WRITE,
            classified_by=ClassifiedBy.PLUGIN,
            input_schema=_demo_input_schema(tool.param),
            metadata={"path": tool.path, "param": tool.param, "service": tool.service},
        )
        for tool in DEMO_FIX_TOOLS
    ]


def seed_demo_tools(registry, org_id: str = DEFAULT_ORG_ID) -> list[ToolRecord]:
    """Idempotently register the six demo write actions in a registry."""
    return [registry.register(spec) for spec in demo_tool_specs(org_id)]


def demo_fix_action_view() -> dict[str, dict]:
    """The connector-facing endpoint metadata generated from the canonical demo tool records."""
    return {
        tool.name: {"path": tool.path, "param": tool.param, "service": tool.service}
        for tool in DEMO_FIX_TOOLS
    }


_default_registry = InMemoryToolRegistry()


def reset_default_registry() -> InMemoryToolRegistry:
    """Replace the module-level registry (useful for isolated tests)."""
    global _default_registry
    _default_registry = InMemoryToolRegistry()
    return _default_registry


def register(tool, registry=None) -> ToolRecord:
    return (registry or _default_registry).register(tool)


def classify(tool, kind, registry=None) -> ToolRecord:
    return (registry or _default_registry).classify(tool, kind)


def permission_for(tool_id: str | None, org_id: str | None = None, registry=None) -> ToolPermission:
    return (registry or _default_registry).permission_for(tool_id, org_id=org_id)


def request_action(tool_id: str | None, org_id: str | None = None, registry=None) -> ToolPermission:
    return (registry or _default_registry).request_action(tool_id, org_id=org_id)
