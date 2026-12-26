"""Registry of integration tools and their org-level permissions.

The registry owns two safety decisions: whether a tool is a read or a write, and
which one of the three permission values it currently has. Registration is
idempotent on (org_id, connection_id, name). Re-registering a tool refreshes its
classification and schema hash, while a non-default permission value is preserved
as an org-level override.

A tool is a write unless its spec says read. An MCP tool is a write unless its spec also
sets `mcp_confirmed_read_only`. A tool that is not in the registry is blocked.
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


class DestructiveToolError(ValueError):
    """Raised when an admin tries to classify a destructiveHint=true tool as read."""


@dataclass(frozen=True)
class ToolSpec:
    """Input record for registering one tool.

    `metadata` is connector-specific catalog data (for the demo actions: path,
    parameter name and service). It is persisted so approval-authority declarations
    such as `required_permissions` survive the registry lookup. `input_schema` is the
    schema of the tool's parameters. There is no permission field: the default follows
    from the classification, so a registration cannot choose a looser one.
    """

    org_id: str
    connection_id: str
    name: str
    kind: ToolKind | str | None = None
    classified_by: ClassifiedBy | str = ClassifiedBy.DEFAULT
    input_schema_sha256: str | None = None
    input_schema: Mapping[str, Any] | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)
    is_mcp: bool = False
    mcp_confirmed_read_only: bool = False
    destructive_hint: bool = False

    @property
    def default_permission(self) -> ToolPermission:
        return default_permission(classify_spec(self))

    @property
    def required_permissions(self) -> tuple[str, ...]:
        return tool_required_permissions(classify_spec(self), self.metadata)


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
    created_at: datetime | None = None
    destructive_hint: bool = False

    @property
    def default_permission(self) -> ToolPermission:
        return default_permission(self.kind)

    @property
    def required_permissions(self) -> tuple[str, ...]:
        return tool_required_permissions(self.kind, self.metadata)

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
            "default_permission": self.default_permission,
            "permission": self.permission,
            "required_permissions": list(self.required_permissions),
            "classified_by": self.classified_by,
            "classified_at": self.classified_at,
            "created_at": self.created_at,
            "input_schema_sha256": self.input_schema_sha256,
            "destructive_hint": self.destructive_hint,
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


def tool_required_permissions(kind: ToolKind | str | None, metadata: Mapping[str, Any] | None = None) -> tuple[str, ...]:
    """Approval rights declared by the action catalog (M04-07).

    Registry metadata may override the default. Without metadata, writes need the
    Admin-only `actions.policy` right and reads need the Member-level `investigations.run`
    right. Unknown or unrecognized kinds fail closed as writes.
    """
    explicit = (metadata or {}).get("required_permissions")
    if explicit is not None:
        values = (explicit,) if isinstance(explicit, str) else tuple(explicit)
        return tuple(dict.fromkeys(str(value).strip() for value in values if str(value).strip()))
    return ("investigations.run",) if coerce_kind(kind) is ToolKind.READ else ("actions.policy",)


def classify_spec(spec: ToolSpec) -> ToolKind:
    """The classification rule. Only a literal True confirms that an MCP tool is read-only."""
    if spec.destructive_hint is True:
        return ToolKind.WRITE
    if spec.is_mcp or coerce_classified_by(spec.classified_by) is ClassifiedBy.MCP_HINT:
        if spec.mcp_confirmed_read_only is not True:
            return ToolKind.WRITE
        if spec.kind is None:
            return ToolKind.READ
    return coerce_kind(spec.kind)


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
            is_mcp=bool(_field(tool, "is_mcp", False)),
            mcp_confirmed_read_only=_field(tool, "mcp_confirmed_read_only", False),
            destructive_hint=_field(tool, "destructive_hint", False),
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
        kind=classify_spec(raw),
        classified_by=coerce_classified_by(raw.classified_by),
        input_schema_sha256=sha,
        input_schema=raw.input_schema,
        metadata=dict(raw.metadata or {}),
        is_mcp=raw.is_mcp,
        mcp_confirmed_read_only=raw.mcp_confirmed_read_only is True,
        destructive_hint=raw.destructive_hint is True,
    )


class ToolRegistryBase:
    """Shared behavior of the in-memory and Postgres-backed registries."""

    def register(self, tool, *, if_absent: bool = False) -> ToolRecord:
        raise NotImplementedError

    def classify(self, tool, kind) -> ToolRecord:
        spec = normalize_tool(tool)
        return self.register(replace(spec, kind=coerce_kind(kind)))

    def override_classification(
        self, tool_id: str, kind: ToolKind | str, org_id: str | None = None
    ) -> ToolRecord:
        raise NotImplementedError

    def permission_for(self, tool_id: str | None, org_id: str | None = None) -> ToolPermission:
        raise NotImplementedError

    def find_by_name(self, org_id: str, connection_id: str, name: str) -> ToolRecord | None:
        raise NotImplementedError

    def list_tools(self, org_id=None, *, connection_id=None, kind=None) -> list[ToolRecord]:
        raise NotImplementedError

    def permission_for_name(self, org_id: str, connection_id: str, name: str) -> ToolPermission:
        """The permission of a tool by its name; a name that is not registered is blocked."""
        row = self.find_by_name(org_id, connection_id, name)
        return row.permission if row else ToolPermission.BLOCKED

    def list_write_actions(self, org_id: str) -> list[dict]:
        """The org's write tools with their default policy and approval requirement, as plain
        JSON values for the web app and Slack. `approval_required` follows the current
        permission; a blocked tool cannot run at all, so it is False there."""
        if not org_id:
            raise ValueError("list_write_actions requires an org_id")
        rows = self.list_tools(org_id, kind=ToolKind.WRITE)
        return [
            {
                "tool_id": row.id,
                "org_id": row.org_id,
                "connection_id": row.connection_id,
                "name": row.name,
                "default_permission": row.default_permission.value,
                "permission": row.permission.value,
                "approval_required": row.permission is ToolPermission.NEEDS_APPROVAL,
                "required_permissions": list(row.required_permissions),
            }
            for row in sorted(rows, key=lambda row: (row.connection_id, row.name))
        ]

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

    def register(self, tool, *, if_absent: bool = False) -> ToolRecord:
        spec = normalize_tool(tool)
        key = (spec.org_id, spec.connection_id, spec.name)
        now = datetime.now(timezone.utc)
        with self.lock:
            existing = self._by_key.get(key)
            if existing is not None and if_absent:
                return existing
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
                    created_at=now,
                    destructive_hint=spec.destructive_hint,
                )
            else:
                if (
                    spec.classified_by is ClassifiedBy.ADMIN
                    and spec.kind is ToolKind.READ
                    and (spec.destructive_hint or existing.destructive_hint)
                ):
                    raise DestructiveToolError(
                        f"tool {existing.name} cannot be classified as read because destructiveHint is true"
                    )
                schema_changed = existing.input_schema_sha256 != spec.input_schema_sha256
                permission = existing.permission
                if schema_changed:
                    if permission is not ToolPermission.BLOCKED:
                        permission = ToolPermission.NEEDS_APPROVAL
                elif permission == default_permission(existing.kind):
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
                    destructive_hint=spec.destructive_hint,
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

    def override_classification(
        self, tool_id: str, kind: ToolKind | str, org_id: str | None = None
    ) -> ToolRecord:
        new_kind = kind if isinstance(kind, ToolKind) else ToolKind(str(kind).strip().lower())
        now = datetime.now(timezone.utc)
        with self.lock:
            row = self._by_id.get(str(tool_id))
            if row is None or (org_id is not None and row.org_id != org_id):
                raise KeyError(f"unknown tool: {tool_id}")
            if new_kind is ToolKind.READ and row.destructive_hint:
                raise DestructiveToolError(
                    f"tool {row.name} cannot be classified as read because destructiveHint is true"
                )
            permission = row.permission
            if permission == default_permission(row.kind):
                permission = default_permission(new_kind)
            updated = replace(
                row,
                kind=new_kind,
                permission=permission,
                classified_by=ClassifiedBy.ADMIN,
                classified_at=now,
            )
            self._by_id[updated.id] = updated
            self._by_key[(updated.org_id, updated.connection_id, updated.name)] = updated
            return updated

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
        metadata = row.get("metadata") or {}
        if isinstance(metadata, str):
            metadata = json.loads(metadata)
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
            metadata=dict(metadata),
            created_at=row["created_at"],
            destructive_hint=bool(row.get("destructive_hint", False)),
        )

    def register(self, tool, *, if_absent: bool = False) -> ToolRecord:
        spec = normalize_tool(tool)
        with self.store.connection() as conn:
            if spec.classified_by is ClassifiedBy.ADMIN and spec.kind is ToolKind.READ:
                existing = conn.execute(
                    "SELECT name, destructive_hint FROM tools WHERE org_id = %s AND connection_id = %s AND name = %s",
                    (spec.org_id, spec.connection_id, spec.name),
                ).fetchone()
                if spec.destructive_hint or (existing is not None and existing["destructive_hint"]):
                    raise DestructiveToolError(
                        f"tool {spec.name} cannot be classified as read because destructiveHint is true"
                    )
            row = conn.execute(
                """
                INSERT INTO tools (
                    org_id, connection_id, name, kind, permission,
                    classified_by, input_schema_sha256, destructive_hint, metadata
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (org_id, connection_id, name) DO UPDATE SET
                    kind = EXCLUDED.kind,
                    permission = CASE
                        WHEN tools.input_schema_sha256 IS DISTINCT FROM EXCLUDED.input_schema_sha256
                            THEN CASE
                                WHEN tools.permission = 'blocked' THEN 'blocked'
                                ELSE 'needs_approval'
                            END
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
                    input_schema_sha256 = EXCLUDED.input_schema_sha256,
                    destructive_hint = EXCLUDED.destructive_hint,
                    metadata = EXCLUDED.metadata
                WHERE NOT %s
                RETURNING id, org_id, connection_id, name, kind, permission,
                          classified_by, classified_at, input_schema_sha256, created_at,
                          destructive_hint, metadata
                """,
                (
                    spec.org_id,
                    spec.connection_id,
                    spec.name,
                    spec.kind.value,
                    default_permission(spec.kind).value,
                    spec.classified_by.value,
                    spec.input_schema_sha256,
                    spec.destructive_hint,
                    json.dumps(dict(spec.metadata), sort_keys=True),
                    if_absent,
                ),
            ).fetchone()
            if row is None:
                row = conn.execute(
                    """SELECT id, org_id, connection_id, name, kind, permission,
                              classified_by, classified_at, input_schema_sha256, created_at,
                              destructive_hint, metadata
                       FROM tools WHERE org_id = %s AND connection_id = %s AND name = %s""",
                    (spec.org_id, spec.connection_id, spec.name),
                ).fetchone()
        return self._record(row)

    def get(self, tool_id: str | None, org_id: str | None = None) -> ToolRecord | None:
        if tool_id is None:
            return None
        clauses = ["id = %s"]
        try:
            params: list[Any] = [uuid.UUID(str(tool_id))]
        except ValueError:
            return None
        if org_id is not None:
            clauses.append("org_id = %s")
            params.append(org_id)
        with self.store.connection() as conn:
            row = conn.execute(
                """
                SELECT id, org_id, connection_id, name, kind, permission,
                       classified_by, classified_at, input_schema_sha256, created_at,
                       destructive_hint, metadata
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
                       classified_by, classified_at, input_schema_sha256, created_at,
                       destructive_hint, metadata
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
            "classified_by, classified_at, input_schema_sha256, created_at, destructive_hint, metadata "
            "FROM tools WHERE "
            + " AND ".join(clauses)
            + " ORDER BY connection_id, name"
        )
        with self.store.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._record(row) for row in rows]

    def override_classification(
        self, tool_id: str, kind: ToolKind | str, org_id: str | None = None
    ) -> ToolRecord:
        new_kind = kind if isinstance(kind, ToolKind) else ToolKind(str(kind).strip().lower())
        clauses = ["id = %s"]
        where_params: list[Any] = [str(tool_id)]
        if org_id is not None:
            clauses.append("org_id = %s")
            where_params.append(org_id)
        where_sql = " AND ".join(clauses)
        with self.store.connection() as conn:
            existing = conn.execute(
                f"SELECT name, destructive_hint FROM tools WHERE {where_sql}",
                where_params,
            ).fetchone()
            if existing is None:
                raise KeyError(f"unknown tool: {tool_id}")
            if new_kind is ToolKind.READ and existing["destructive_hint"]:
                raise DestructiveToolError(
                    f"tool {existing['name']} cannot be classified as read because destructiveHint is true"
                )
            row = conn.execute(
                f"""
                UPDATE tools
                SET kind = %s,
                    permission = CASE
                        WHEN permission <> CASE kind
                            WHEN 'read' THEN 'always_allow'
                            ELSE 'needs_approval'
                        END THEN permission
                        ELSE CASE %s
                            WHEN 'read' THEN 'always_allow'
                            ELSE 'needs_approval'
                        END
                    END,
                    classified_by = 'admin',
                    classified_at = now()
                WHERE {where_sql}
                RETURNING id, org_id, connection_id, name, kind, permission,
                          classified_by, classified_at, input_schema_sha256, created_at,
                          destructive_hint, metadata
                """,
                [new_kind.value, new_kind.value, *where_params],
            ).fetchone()
        return self._record(row)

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
                          classified_by, classified_at, input_schema_sha256, created_at,
                          destructive_hint, metadata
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
    risk_level: str


# Canonical declarations of the six existing demo write actions. connector/app/messages.py
# builds FIX_ACTIONS from these records, so the action names have one owner.
DEMO_FIX_TOOLS = (
    DemoFixTool("rebuild_price_cache", "rebuild-price-cache", None, "orders-sync", "low"),
    DemoFixTool("lower_sync_rate", "lower-sync-rate", "supplier", "orders-sync", "medium"),
    DemoFixTool("restart_worker_pool", "restart-worker-pool", "pool", "orders-sync", "medium"),
    DemoFixTool("disable_flag", "disable-flag", "flag", "orders-sync", "medium"),
    DemoFixTool("restart_consumer", "restart-consumer", "consumer", "orders-sync", "medium"),
    DemoFixTool("reload_signing_key", "reload-signing-key", "key_id", "payment-webhook", "high"),
)


def rollback_first(tool: ToolRecord, registry: ToolRegistryBase) -> ToolRecord | None:
    """Find the corresponding registered write rollback on the deployment connection."""
    if tool.kind is not ToolKind.WRITE or not tool.name.startswith("deploy_"):
        return None
    name = "rollback_" + tool.name.removeprefix("deploy_")
    rollback = registry.find_by_name(tool.org_id, tool.connection_id, name)
    return rollback if rollback is not None and rollback.kind is ToolKind.WRITE else None


def demo_fix_risk_level(action: str, proposed: str | None) -> str:
    levels = ("low", "medium", "high")
    baseline = next(tool.risk_level for tool in DEMO_FIX_TOOLS if tool.name == action)
    return max(baseline, proposed, key=levels.index) if proposed in levels else baseline


def builtin_connection_id(base_id: str, org_id: str) -> str:
    """Derive a stable ID per organization, preserving the default organization's IDs."""
    if org_id == DEFAULT_ORG_ID:
        return base_id
    return str(uuid.uuid5(uuid.UUID(base_id), org_id))


def demo_connection_id(service: str | None, org_id: str = DEFAULT_ORG_ID) -> str | None:
    base_id = DEMO_CONNECTION_IDS.get(str(service or ""))
    return builtin_connection_id(base_id, org_id) if base_id else None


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


def demo_tool_specs(org_id: str = DEFAULT_ORG_ID, *, connection_ids: Mapping[str, str] | None = None) -> list[ToolSpec]:
    connection_ids = connection_ids or {}
    return [
        ToolSpec(
            org_id=org_id,
            connection_id=connection_ids.get(tool.service) or builtin_connection_id(DEMO_CONNECTION_IDS[tool.service], org_id),
            name=tool.name,
            kind=ToolKind.WRITE,
            classified_by=ClassifiedBy.PLUGIN,
            input_schema=_demo_input_schema(tool.param),
            metadata={"path": tool.path, "param": tool.param, "service": tool.service},
        )
        for tool in DEMO_FIX_TOOLS
    ]


def seed_demo_tools(registry, org_id: str = DEFAULT_ORG_ID, *, connection_ids: Mapping[str, str] | None = None) -> list[ToolRecord]:
    """Idempotently register the six demo write actions in a registry."""
    return [registry.register(spec) for spec in demo_tool_specs(org_id, connection_ids=connection_ids)]


# The agent's own read commands. `allow_rule` is the matching --allowedTools entry in
# agent/bin/cinipal-agent; tests/test_consistency.py checks that the two lists agree.
@dataclass(frozen=True)
class AgentReadTool:
    name: str
    connection_id: str
    allow_rule: str


AGENT_READ_TOOLS = (
    AgentReadTool("cinipal-logs", "eaccee82-7a71-56cc-834f-6668c51e1f11", "Bash(cinipal-logs *)"),
    AgentReadTool("cinipal-metrics", "d268a8f7-3ab9-5d50-a187-7e23d0321776", "Bash(cinipal-metrics *)"),
    AgentReadTool("cinipal-knowledge", "c57f1399-eaa1-5ce7-ba17-63cf245ab3b9", "Bash(cinipal-knowledge *)"),
    AgentReadTool("kb-read", "8187f121-cda2-5000-8cc6-0501846d64c9", "Read(//kb/**)"),
)


def agent_read_tool_specs(org_id: str = DEFAULT_ORG_ID, *, connection_ids: Mapping[str, str] | None = None) -> list[ToolSpec]:
    connection_ids = connection_ids or {}
    return [
        ToolSpec(
            org_id=org_id,
            connection_id=connection_ids.get(tool.name) or builtin_connection_id(tool.connection_id, org_id),
            name=tool.name,
            kind=ToolKind.READ,
            classified_by=ClassifiedBy.PLUGIN,
            metadata={"allow_rule": tool.allow_rule},
        )
        for tool in AGENT_READ_TOOLS
    ]


def seed_builtin_tools(registry, org_id: str = DEFAULT_ORG_ID, *, connection_ids: Mapping[str, str] | None = None) -> list[ToolRecord]:
    """Idempotently register every built-in tool: the demo writes and the agent's reads."""
    reads = [registry.register(spec) for spec in agent_read_tool_specs(org_id, connection_ids=connection_ids)]
    return seed_demo_tools(registry, org_id, connection_ids=connection_ids) + reads


def demo_fix_action_view() -> dict[str, dict]:
    """The connector-facing endpoint metadata generated from the canonical demo tool records."""
    return {
        tool.name: {
            "path": tool.path,
            "param": tool.param,
            "service": tool.service,
            "policy": ToolPermission.NEEDS_APPROVAL.value,
        }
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


def override_classification(
    tool_id: str, kind: ToolKind | str, org_id: str | None = None, registry=None
) -> ToolRecord:
    return (registry or _default_registry).override_classification(tool_id, kind, org_id=org_id)


def permission_for(tool_id: str | None, org_id: str | None = None, registry=None) -> ToolPermission:
    return (registry or _default_registry).permission_for(tool_id, org_id=org_id)


def request_action(tool_id: str | None, org_id: str | None = None, registry=None) -> ToolPermission:
    return (registry or _default_registry).request_action(tool_id, org_id=org_id)


def list_write_actions(org_id: str, registry=None) -> list[dict]:
    return (registry or _default_registry).list_write_actions(org_id)
