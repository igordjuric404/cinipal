"""Tool and action policy store and effective-permission resolution (M03-02).

One canonical set of permission values is used everywhere in code and SQL:

    Spec term(s)                         Canonical value
    -----------------------------------  ---------------
    "Blocked", "never run" (ENG-199)     blocked
    "Needs approval", "Ask first"        needs_approval
    "Always allow", "run" (ENG-199)      always_allow

Resolution order for `effective_permission(tool, task_id, org_id)`:
    1. Task override (`scope='task'`, `scope_id=task_id`) when `task_id` is given.
    2. Org default (`scope='org'`, `scope_id=None`).
    3. Tool default from M03-01 (`always_allow` for reads, `needs_approval` for writes).
    4. Unknown tools (or tools belonging to another org) always resolve to `blocked`.

Team-level policy scope is excluded (no enterprise features). Task rows are stored now
and take effect as soon as callers supply `task_id`.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import threading
from typing import Any
import uuid

from tools.registry import (
    DEFAULT_ORG_ID,
    ToolKind,
    ToolPermission,
    ToolRecord,
    ToolSpec,
    coerce_kind,
    default_permission,
    demo_fix_action_view,
)

VALID_PERMISSIONS = frozenset(p.value for p in ToolPermission)
_BUILTIN_FIX_ACTIONS = frozenset(demo_fix_action_view())


class PolicyScope(str, Enum):
    ORG = "org"
    TASK = "task"


class PolicyValidationError(ValueError):
    """Raised when a policy row carries an invalid permission, scope, or identifier."""


@dataclass(frozen=True)
class PolicyRecord:
    """One row from the `tool_policy` table."""

    id: str
    org_id: str
    tool_id: str
    scope: PolicyScope
    scope_id: str | None
    permission: ToolPermission
    set_by: str | None
    set_at: datetime
    reason: str = ""
    worker_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "org_id": self.org_id,
            "tool_id": self.tool_id,
            "scope": self.scope.value,
            "scope_id": self.scope_id,
            "permission": self.permission.value,
            "worker_id": self.worker_id,
            "set_by": self.set_by,
            "set_at": self.set_at,
            "reason": self.reason,
        }


def validate_permission(value: Any) -> ToolPermission:
    """Accept only the three canonical permission values; reject everything else."""
    if isinstance(value, ToolPermission):
        return value
    if not isinstance(value, str):
        raise PolicyValidationError(f"invalid permission value: {value!r}")
    normalized = value.strip().lower()
    if normalized not in VALID_PERMISSIONS:
        raise PolicyValidationError(
            f"invalid permission {value!r}; expected one of {sorted(VALID_PERMISSIONS)}"
        )
    return ToolPermission(normalized)


def validate_scope(scope: Any, scope_id: str | None) -> tuple[PolicyScope, str | None]:
    """Validate `(scope, scope_id)`: org rows require `scope_id=None`, task rows require non-empty."""
    if isinstance(scope, PolicyScope):
        parsed_scope = scope
    elif isinstance(scope, str):
        try:
            parsed_scope = PolicyScope(scope.strip().lower())
        except ValueError as exc:
            raise PolicyValidationError(
                f"invalid scope {scope!r}; expected 'org' or 'task'"
            ) from exc
    else:
        raise PolicyValidationError(f"invalid scope: {scope!r}")

    if parsed_scope is PolicyScope.ORG:
        if scope_id is not None and str(scope_id).strip() != "":
            raise PolicyValidationError("org-scoped policy must have scope_id=None")
        return parsed_scope, None

    cleaned_id = str(scope_id or "").strip()
    if not cleaned_id:
        raise PolicyValidationError("task-scoped policy requires a non-empty scope_id")
    return parsed_scope, cleaned_id


def _require_non_empty(value: Any, field_name: str) -> str:
    cleaned = str(value or "").strip()
    if not cleaned:
        raise PolicyValidationError(f"{field_name} must be a non-empty string")
    return cleaned


def _row_field(row: Any, name: str, default: Any = None) -> Any:
    if isinstance(row, Mapping):
        return row.get(name, default)
    return getattr(row, name, default)


def _normalize_row(row: Any) -> tuple[str, str, PolicyScope, str | None, ToolPermission]:
    org_id = str(_row_field(row, "org_id", "") or "").strip()
    tool_id = str(_row_field(row, "tool_id", "") or "").strip()
    scope, scope_id = validate_scope(
        _row_field(row, "scope", PolicyScope.ORG),
        _row_field(row, "scope_id", None),
    )
    permission = validate_permission(_row_field(row, "permission"))
    return org_id, tool_id, scope, scope_id, permission


def _resolve_tool(
    tool: Any,
    org_id: str,
    registry: Any = None,
) -> tuple[tuple[str, ...], ToolPermission | None]:
    """Return `(ordered_candidate_tool_ids, m03_01_default_permission)` or `((), None)` if unknown."""
    if tool is None:
        return (), None

    if isinstance(tool, ToolRecord):
        if tool.org_id != org_id:
            return (), None
        ids = (tool.id, tool.name) if tool.id != tool.name else (tool.id,)
        return ids, tool.default_permission

    if isinstance(tool, ToolSpec):
        if tool.org_id != org_id:
            return (), None
        return (tool.name,), tool.default_permission

    if isinstance(tool, Mapping):
        tool_org = tool.get("org_id")
        if tool_org is not None and str(tool_org).strip() != org_id:
            return (), None
        tid = str(tool.get("id") or tool.get("tool_id") or "").strip()
        tname = str(tool.get("name") or "").strip()
        if registry is not None:
            record = registry.get(tid, org_id=org_id) if tid else None
            if record is None and tname:
                record = _find_in_registry_by_name(registry, org_id, tname)
            if record is None:
                return (), None
            ids = (record.id, record.name) if record.id != record.name else (record.id,)
            return ids, record.default_permission
        ids_list = [x for x in (tid, tname) if x]
        if not ids_list:
            return (), None
        if "default_permission" in tool and tool["default_permission"] is not None:
            return tuple(dict.fromkeys(ids_list)), validate_permission(tool["default_permission"])
        if "kind" in tool and tool["kind"] is not None:
            return tuple(dict.fromkeys(ids_list)), default_permission(coerce_kind(tool["kind"]))
        if tname in _BUILTIN_FIX_ACTIONS or tid in _BUILTIN_FIX_ACTIONS:
            return tuple(dict.fromkeys(ids_list)), ToolPermission.NEEDS_APPROVAL
        return (), None

    if isinstance(tool, str):
        key = tool.strip()
        if not key:
            return (), None
        if registry is not None:
            record = registry.get(key, org_id=org_id)
            if record is None:
                record = _find_in_registry_by_name(registry, org_id, key)
            if record is None:
                return (), None
            ids = tuple(dict.fromkeys((key, record.id, record.name)))
            return ids, record.default_permission
        if key in _BUILTIN_FIX_ACTIONS:
            return (key,), ToolPermission.NEEDS_APPROVAL
        return (), None

    return (), None


def _find_in_registry_by_name(registry: Any, org_id: str, name: str) -> ToolRecord | None:
    for row in registry.list_tools(org_id):
        if row.name == name:
            return row
    return None


def _extract_policy_rows(policies: Any, org_id: str) -> Iterable[Any]:
    if policies is None:
        return ()
    if isinstance(policies, PolicyStoreBase):
        return policies.list_policies(org_id)
    if hasattr(policies, "is_memory"):
        return policy_store_for_store(policies).list_policies(org_id)
    return policies


def effective_permission(
    tool: Any,
    task_id: str | None = None,
    org_id: str = DEFAULT_ORG_ID,
    *,
    policies: Any = None,
    registry: Any = None,
) -> ToolPermission:
    """Pure function: compute effective permission for `tool` in `(org_id, task_id)`.

    Resolution order:
        1. Task override (`scope='task'`, `scope_id=task_id`) when `task_id` is non-empty.
        2. Org default (`scope='org'`, `scope_id=None`).
        3. Tool default from M03-01.

    An unknown tool (or one belonging to another org) always resolves to `blocked`.
    Rows belonging to any other `org_id` are ignored.
    """
    cleaned_org = str(org_id or "").strip()
    if not cleaned_org:
        return ToolPermission.BLOCKED

    candidate_ids, tool_default = _resolve_tool(tool, cleaned_org, registry=registry)
    if tool_default is None or not candidate_ids:
        return ToolPermission.BLOCKED

    cleaned_task = str(task_id).strip() if task_id is not None else ""
    task_matches: dict[str, ToolPermission] = {}
    org_matches: dict[str, ToolPermission] = {}

    for raw_row in _extract_policy_rows(policies, cleaned_org):
        row_org, row_tool, row_scope, row_scope_id, row_perm = _normalize_row(raw_row)
        if row_org != cleaned_org or row_tool not in candidate_ids:
            continue
        if cleaned_task and row_scope is PolicyScope.TASK and row_scope_id == cleaned_task:
            task_matches[row_tool] = row_perm
        elif row_scope is PolicyScope.ORG and row_scope_id is None:
            org_matches[row_tool] = row_perm

    for cid in candidate_ids:
        if cid in task_matches:
            return task_matches[cid]
    for cid in candidate_ids:
        if cid in org_matches:
            return org_matches[cid]
    return tool_default


def allows(
    worker_id: str | None,
    action: Any,
    *,
    org_id: str = DEFAULT_ORG_ID,
    task_id: str | None = None,
    policies: Any = None,
    registry: Any = None,
    worker_rules: Mapping[str, Any] | None = None,
) -> bool:
    """Enforce org/task policy and Worker rules (REQ-INT-062, REQ-DEP-202).

    Org-level action policy applies across the whole org including Worker investigations:
    a `blocked` effective permission is always denied. When `worker_id` has a Worker
    policy rule (stub until M15), `blocked_actions` and `allowed_actions` are enforced
    on top of the org/task decision.
    """
    perm = effective_permission(
        action,
        task_id,
        org_id,
        policies=policies,
        registry=registry,
    )
    if perm is ToolPermission.BLOCKED:
        return False

    cleaned_worker = str(worker_id or "").strip()
    if not cleaned_worker:
        return True

    action_key = _action_key(action)
    rule = None
    if worker_rules is not None:
        rule = worker_rules.get(cleaned_worker)
    elif isinstance(policies, PolicyStoreBase):
        rule = policies.get_worker_policy(org_id, cleaned_worker)
    elif hasattr(policies, "is_memory"):
        rule = policy_store_for_store(policies).get_worker_policy(org_id, cleaned_worker)

    if rule is None:
        return True

    blocked_actions = rule.get("blocked_actions")
    if blocked_actions is not None and action_key in set(blocked_actions):
        return False

    allowed_actions = rule.get("allowed_actions")
    if allowed_actions is not None and action_key not in set(allowed_actions):
        return False

    per_action = rule.get("action_permissions")
    if isinstance(per_action, Mapping) and action_key in per_action:
        if validate_permission(per_action[action_key]) is ToolPermission.BLOCKED:
            return False

    return True


def _action_key(action: Any) -> str:
    if isinstance(action, (ToolRecord, ToolSpec)):
        return action.name
    if isinstance(action, Mapping):
        return str(action.get("name") or action.get("tool_id") or action.get("id") or "").strip()
    return str(action or "").strip()


class PolicyStoreBase:
    """Shared interface for in-memory and Postgres `tool_policy` stores."""

    def set_policy(
        self,
        org_id: str,
        tool_id: str,
        permission: ToolPermission | str,
        *,
        scope: PolicyScope | str = PolicyScope.ORG,
        scope_id: str | None = None,
        set_by: str | None = None,
        reason: str = "",
        set_at: datetime | None = None,
        worker_id: str | None = None,
    ) -> PolicyRecord:
        raise NotImplementedError

    def get_policy(
        self,
        org_id: str,
        tool_id: str,
        *,
        scope: PolicyScope | str = PolicyScope.ORG,
        scope_id: str | None = None,
    ) -> PolicyRecord | None:
        raise NotImplementedError

    def list_policies(
        self,
        org_id: str,
        *,
        tool_id: str | None = None,
        scope: PolicyScope | str | None = None,
        scope_id: str | None = None,
    ) -> list[PolicyRecord]:
        raise NotImplementedError

    def delete_policy(
        self,
        org_id: str,
        tool_id: str,
        *,
        scope: PolicyScope | str = PolicyScope.ORG,
        scope_id: str | None = None,
    ) -> bool:
        raise NotImplementedError

    def ensure_default_policy(
        self,
        org_id: str,
        tool_id: str,
        permission: ToolPermission | str = ToolPermission.NEEDS_APPROVAL,
        *,
        set_by: str | None = "system",
        reason: str = "default policy",
    ) -> PolicyRecord:
        """Insert an org-level default policy row only if none exists yet."""
        raise NotImplementedError

    def set_worker_policy(
        self,
        org_id: str,
        worker_id: str,
        *,
        allowed_actions: Iterable[str] | None = None,
        blocked_actions: Iterable[str] | None = None,
        action_permissions: Mapping[str, ToolPermission | str] | None = None,
        set_by: str | None = None,
        reason: str = "",
    ) -> dict[str, Any]:
        """Register a stub Worker policy for M03-02/M03-03 until M15 adds Worker records."""
        raise NotImplementedError

    def get_worker_policy(self, org_id: str, worker_id: str) -> dict[str, Any] | None:
        raise NotImplementedError

    def effective_permission(
        self,
        tool: Any,
        task_id: str | None = None,
        org_id: str = DEFAULT_ORG_ID,
        *,
        registry: Any = None,
    ) -> ToolPermission:
        return effective_permission(tool, task_id, org_id, policies=self, registry=registry)

    def allows(
        self,
        worker_id: str | None,
        action: Any,
        *,
        org_id: str = DEFAULT_ORG_ID,
        task_id: str | None = None,
        registry: Any = None,
    ) -> bool:
        return allows(
            worker_id,
            action,
            org_id=org_id,
            task_id=task_id,
            policies=self,
            registry=registry,
        )


def _normalize_worker_policy(
    org_id: str,
    worker_id: str,
    *,
    allowed_actions: Iterable[str] | None = None,
    blocked_actions: Iterable[str] | None = None,
    action_permissions: Mapping[str, ToolPermission | str] | None = None,
    set_by: str | None = None,
    reason: str = "",
) -> dict[str, Any]:
    cleaned_org = _require_non_empty(org_id, "org_id")
    cleaned_worker = _require_non_empty(worker_id, "worker_id")
    validated_perms = (
        {str(k).strip(): validate_permission(v) for k, v in action_permissions.items()}
        if action_permissions is not None
        else None
    )
    return {
        "org_id": cleaned_org,
        "worker_id": cleaned_worker,
        "allowed_actions": frozenset(str(a).strip() for a in allowed_actions) if allowed_actions is not None else None,
        "blocked_actions": frozenset(str(a).strip() for a in blocked_actions) if blocked_actions is not None else None,
        "action_permissions": validated_perms,
        "set_by": set_by,
        "set_at": datetime.now(timezone.utc),
        "reason": str(reason or ""),
    }


class InMemoryPolicyStore(PolicyStoreBase):
    """Thread-safe in-memory policy store for unit tests and MemoryStore."""

    def __init__(self, store=None):
        self._store = store
        if store is not None and getattr(store, "is_memory", False):
            self._lock = store.db.lock
            self._rows: dict[tuple[str, str, str, str | None], dict] = store.db.tool_policies
            self._worker_rows: dict[tuple[str, str], dict] = store.db.worker_policies
        else:
            self._lock = threading.Lock()
            self._rows = {}
            self._worker_rows = {}

    @staticmethod
    def _record(row: dict) -> PolicyRecord:
        return PolicyRecord(
            id=str(row["id"]),
            org_id=str(row["org_id"]),
            tool_id=str(row["tool_id"]),
            scope=PolicyScope(row["scope"]),
            scope_id=row["scope_id"],
            permission=ToolPermission(row["permission"]),
            worker_id=row.get("worker_id"),
            set_by=row.get("set_by"),
            set_at=row["set_at"],
            reason=str(row.get("reason") or ""),
        )

    def set_policy(
        self,
        org_id: str,
        tool_id: str,
        permission: ToolPermission | str,
        *,
        scope: PolicyScope | str = PolicyScope.ORG,
        scope_id: str | None = None,
        set_by: str | None = None,
        reason: str = "",
        set_at: datetime | None = None,
        worker_id: str | None = None,
    ) -> PolicyRecord:
        cleaned_org = _require_non_empty(org_id, "org_id")
        cleaned_tool = _require_non_empty(tool_id, "tool_id")
        parsed_scope, parsed_scope_id = validate_scope(scope, scope_id)
        parsed_perm = validate_permission(permission)
        timestamp = set_at or datetime.now(timezone.utc)
        key = (cleaned_org, cleaned_tool, parsed_scope.value, parsed_scope_id)

        with self._lock:
            existing = self._rows.get(key)
            row = {
                "id": existing["id"] if existing else str(uuid.uuid4()),
                "org_id": cleaned_org,
                "tool_id": cleaned_tool,
                "scope": parsed_scope.value,
                "scope_id": parsed_scope_id,
                "permission": parsed_perm.value,
                "worker_id": str(worker_id).strip() if worker_id else None,
                "set_by": set_by,
                "set_at": timestamp,
                "reason": str(reason or ""),
            }
            self._rows[key] = row
            return self._record(row)

    def ensure_default_policy(
        self,
        org_id: str,
        tool_id: str,
        permission: ToolPermission | str = ToolPermission.NEEDS_APPROVAL,
        *,
        set_by: str | None = "system",
        reason: str = "default policy",
    ) -> PolicyRecord:
        cleaned_org = _require_non_empty(org_id, "org_id")
        cleaned_tool = _require_non_empty(tool_id, "tool_id")
        parsed_perm = validate_permission(permission)
        key = (cleaned_org, cleaned_tool, PolicyScope.ORG.value, None)

        with self._lock:
            existing = self._rows.get(key)
            if existing is not None:
                return self._record(existing)
            row = {
                "id": str(uuid.uuid4()),
                "org_id": cleaned_org,
                "tool_id": cleaned_tool,
                "scope": PolicyScope.ORG.value,
                "scope_id": None,
                "permission": parsed_perm.value,
                "worker_id": None,
                "set_by": set_by,
                "set_at": datetime.now(timezone.utc),
                "reason": str(reason or ""),
            }
            self._rows[key] = row
            return self._record(row)

    def get_policy(
        self,
        org_id: str,
        tool_id: str,
        *,
        scope: PolicyScope | str = PolicyScope.ORG,
        scope_id: str | None = None,
    ) -> PolicyRecord | None:
        cleaned_org = _require_non_empty(org_id, "org_id")
        cleaned_tool = _require_non_empty(tool_id, "tool_id")
        parsed_scope, parsed_scope_id = validate_scope(scope, scope_id)
        key = (cleaned_org, cleaned_tool, parsed_scope.value, parsed_scope_id)
        with self._lock:
            row = self._rows.get(key)
        return self._record(row) if row else None

    def list_policies(
        self,
        org_id: str,
        *,
        tool_id: str | None = None,
        scope: PolicyScope | str | None = None,
        scope_id: str | None = None,
    ) -> list[PolicyRecord]:
        cleaned_org = _require_non_empty(org_id, "org_id")
        wanted_scope = PolicyScope(str(scope).strip().lower()).value if scope is not None else None
        wanted_tool = str(tool_id).strip() if tool_id is not None else None
        with self._lock:
            rows = [
                self._record(row)
                for row in self._rows.values()
                if row["org_id"] == cleaned_org
                and (wanted_tool is None or row["tool_id"] == wanted_tool)
                and (wanted_scope is None or row["scope"] == wanted_scope)
                and (scope_id is None or row["scope_id"] == scope_id)
            ]
        rows.sort(key=lambda r: (r.tool_id, r.scope.value, r.scope_id or ""))
        return rows

    def delete_policy(
        self,
        org_id: str,
        tool_id: str,
        *,
        scope: PolicyScope | str = PolicyScope.ORG,
        scope_id: str | None = None,
    ) -> bool:
        cleaned_org = _require_non_empty(org_id, "org_id")
        cleaned_tool = _require_non_empty(tool_id, "tool_id")
        parsed_scope, parsed_scope_id = validate_scope(scope, scope_id)
        key = (cleaned_org, cleaned_tool, parsed_scope.value, parsed_scope_id)
        with self._lock:
            return self._rows.pop(key, None) is not None

    def set_worker_policy(
        self,
        org_id: str,
        worker_id: str,
        *,
        allowed_actions: Iterable[str] | None = None,
        blocked_actions: Iterable[str] | None = None,
        action_permissions: Mapping[str, ToolPermission | str] | None = None,
        set_by: str | None = None,
        reason: str = "",
    ) -> dict[str, Any]:
        entry = _normalize_worker_policy(
            org_id,
            worker_id,
            allowed_actions=allowed_actions,
            blocked_actions=blocked_actions,
            action_permissions=action_permissions,
            set_by=set_by,
            reason=reason,
        )
        with self._lock:
            self._worker_rows[(entry["org_id"], entry["worker_id"])] = entry
        return dict(entry)

    def get_worker_policy(self, org_id: str, worker_id: str) -> dict[str, Any] | None:
        cleaned_org = str(org_id or "").strip()
        cleaned_worker = str(worker_id or "").strip()
        if not cleaned_org or not cleaned_worker:
            return None
        with self._lock:
            row = self._worker_rows.get((cleaned_org, cleaned_worker))
        return dict(row) if row is not None else None


class PostgresPolicyStore(PolicyStoreBase):
    """Postgres-backed `tool_policy` store using the M01 PostgresStore."""

    def __init__(self, store):
        self.store = store
        self._lock = threading.Lock()
        self._worker_rows: dict[tuple[str, str], dict] = {}

    @staticmethod
    def _record(row: Mapping[str, Any]) -> PolicyRecord:
        return PolicyRecord(
            id=str(row["id"]),
            org_id=str(row["org_id"]),
            tool_id=str(row["tool_id"]),
            scope=PolicyScope(row["scope"]),
            scope_id=row["scope_id"],
            permission=ToolPermission(row["permission"]),
            worker_id=row.get("worker_id"),
            set_by=row.get("set_by"),
            set_at=row["set_at"],
            reason=str(row.get("reason") or ""),
        )

    def set_policy(
        self,
        org_id: str,
        tool_id: str,
        permission: ToolPermission | str,
        *,
        scope: PolicyScope | str = PolicyScope.ORG,
        scope_id: str | None = None,
        set_by: str | None = None,
        reason: str = "",
        set_at: datetime | None = None,
        worker_id: str | None = None,
    ) -> PolicyRecord:
        cleaned_org = _require_non_empty(org_id, "org_id")
        cleaned_tool = _require_non_empty(tool_id, "tool_id")
        parsed_scope, parsed_scope_id = validate_scope(scope, scope_id)
        parsed_perm = validate_permission(permission)
        timestamp = set_at or datetime.now(timezone.utc)
        cleaned_worker = str(worker_id).strip() if worker_id else None

        with self.store.connection() as conn:
            row = conn.execute(
                """
                INSERT INTO tool_policy (
                    org_id, tool_id, scope, scope_id, permission,
                    worker_id, set_by, set_at, reason
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (org_id, tool_id, scope, scope_id) DO UPDATE SET
                    permission = EXCLUDED.permission,
                    worker_id = EXCLUDED.worker_id,
                    set_by = EXCLUDED.set_by,
                    set_at = EXCLUDED.set_at,
                    reason = EXCLUDED.reason
                RETURNING id, org_id, tool_id, scope, scope_id, permission,
                          worker_id, set_by, set_at, reason
                """,
                (
                    cleaned_org,
                    cleaned_tool,
                    parsed_scope.value,
                    parsed_scope_id,
                    parsed_perm.value,
                    cleaned_worker,
                    set_by,
                    timestamp,
                    str(reason or ""),
                ),
            ).fetchone()
        return self._record(row)

    def ensure_default_policy(
        self,
        org_id: str,
        tool_id: str,
        permission: ToolPermission | str = ToolPermission.NEEDS_APPROVAL,
        *,
        set_by: str | None = "system",
        reason: str = "default policy",
    ) -> PolicyRecord:
        cleaned_org = _require_non_empty(org_id, "org_id")
        cleaned_tool = _require_non_empty(tool_id, "tool_id")
        parsed_perm = validate_permission(permission)
        with self.store.connection() as conn:
            conn.execute(
                """
                INSERT INTO tool_policy (
                    org_id, tool_id, scope, scope_id, permission, set_by, reason
                )
                VALUES (%s, %s, 'org', NULL, %s, %s, %s)
                ON CONFLICT (org_id, tool_id, scope, scope_id) DO NOTHING
                """,
                (cleaned_org, cleaned_tool, parsed_perm.value, set_by, str(reason or "")),
            )
            row = conn.execute(
                """
                SELECT id, org_id, tool_id, scope, scope_id, permission,
                       worker_id, set_by, set_at, reason
                FROM tool_policy
                WHERE org_id = %s AND tool_id = %s AND scope = 'org' AND scope_id IS NULL
                """,
                (cleaned_org, cleaned_tool),
            ).fetchone()
        return self._record(row)

    def get_policy(
        self,
        org_id: str,
        tool_id: str,
        *,
        scope: PolicyScope | str = PolicyScope.ORG,
        scope_id: str | None = None,
    ) -> PolicyRecord | None:
        cleaned_org = _require_non_empty(org_id, "org_id")
        cleaned_tool = _require_non_empty(tool_id, "tool_id")
        parsed_scope, parsed_scope_id = validate_scope(scope, scope_id)
        with self.store.connection() as conn:
            if parsed_scope_id is None:
                row = conn.execute(
                    """
                    SELECT id, org_id, tool_id, scope, scope_id, permission,
                           worker_id, set_by, set_at, reason
                    FROM tool_policy
                    WHERE org_id = %s AND tool_id = %s AND scope = %s AND scope_id IS NULL
                    """,
                    (cleaned_org, cleaned_tool, parsed_scope.value),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT id, org_id, tool_id, scope, scope_id, permission,
                           worker_id, set_by, set_at, reason
                    FROM tool_policy
                    WHERE org_id = %s AND tool_id = %s AND scope = %s AND scope_id = %s
                    """,
                    (cleaned_org, cleaned_tool, parsed_scope.value, parsed_scope_id),
                ).fetchone()
        return self._record(row) if row else None

    def list_policies(
        self,
        org_id: str,
        *,
        tool_id: str | None = None,
        scope: PolicyScope | str | None = None,
        scope_id: str | None = None,
    ) -> list[PolicyRecord]:
        cleaned_org = _require_non_empty(org_id, "org_id")
        clauses = ["org_id = %s"]
        params: list[Any] = [cleaned_org]
        if tool_id is not None:
            clauses.append("tool_id = %s")
            params.append(str(tool_id).strip())
        if scope is not None:
            clauses.append("scope = %s")
            params.append(PolicyScope(str(scope).strip().lower()).value)
        if scope_id is not None:
            clauses.append("scope_id = %s")
            params.append(scope_id)
        sql = (
            "SELECT id, org_id, tool_id, scope, scope_id, permission, "
            "worker_id, set_by, set_at, reason FROM tool_policy WHERE "
            + " AND ".join(clauses)
            + " ORDER BY tool_id, scope, COALESCE(scope_id, '')"
        )
        with self.store.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._record(row) for row in rows]

    def delete_policy(
        self,
        org_id: str,
        tool_id: str,
        *,
        scope: PolicyScope | str = PolicyScope.ORG,
        scope_id: str | None = None,
    ) -> bool:
        cleaned_org = _require_non_empty(org_id, "org_id")
        cleaned_tool = _require_non_empty(tool_id, "tool_id")
        parsed_scope, parsed_scope_id = validate_scope(scope, scope_id)
        with self.store.connection() as conn:
            if parsed_scope_id is None:
                cur = conn.execute(
                    """
                    DELETE FROM tool_policy
                    WHERE org_id = %s AND tool_id = %s AND scope = %s AND scope_id IS NULL
                    """,
                    (cleaned_org, cleaned_tool, parsed_scope.value),
                )
            else:
                cur = conn.execute(
                    """
                    DELETE FROM tool_policy
                    WHERE org_id = %s AND tool_id = %s AND scope = %s AND scope_id = %s
                    """,
                    (cleaned_org, cleaned_tool, parsed_scope.value, parsed_scope_id),
                )
        return cur.rowcount > 0

    def set_worker_policy(
        self,
        org_id: str,
        worker_id: str,
        *,
        allowed_actions: Iterable[str] | None = None,
        blocked_actions: Iterable[str] | None = None,
        action_permissions: Mapping[str, ToolPermission | str] | None = None,
        set_by: str | None = None,
        reason: str = "",
    ) -> dict[str, Any]:
        entry = _normalize_worker_policy(
            org_id,
            worker_id,
            allowed_actions=allowed_actions,
            blocked_actions=blocked_actions,
            action_permissions=action_permissions,
            set_by=set_by,
            reason=reason,
        )
        with self._lock:
            self._worker_rows[(entry["org_id"], entry["worker_id"])] = entry
        return dict(entry)

    def get_worker_policy(self, org_id: str, worker_id: str) -> dict[str, Any] | None:
        cleaned_org = str(org_id or "").strip()
        cleaned_worker = str(worker_id or "").strip()
        if not cleaned_org or not cleaned_worker:
            return None
        with self._lock:
            row = self._worker_rows.get((cleaned_org, cleaned_worker))
        return dict(row) if row is not None else None


def policy_store_for_store(store) -> PolicyStoreBase:
    """Choose the policy store implementation matching the M01 store implementation."""
    if store is None or getattr(store, "is_memory", False):
        return InMemoryPolicyStore(store)
    return PostgresPolicyStore(store)


def seed_default_policies(
    policy_store: PolicyStoreBase,
    org_id: str = DEFAULT_ORG_ID,
    *,
    registry: Any = None,
    set_by: str | None = "system",
    reason: str = "default policy",
) -> list[PolicyRecord]:
    """Idempotently ensure one org-level policy row per fix action and per registered write tool.

    Each of the six built-in fix actions uses its FIX_ACTIONS key as `tool_id` and defaults
    to `needs_approval` (preserving today's behaviour). Existing rows are never overwritten.
    """
    seeded: list[PolicyRecord] = []
    for action_name in sorted(_BUILTIN_FIX_ACTIONS):
        seeded.append(
            policy_store.ensure_default_policy(
                org_id,
                action_name,
                ToolPermission.NEEDS_APPROVAL,
                set_by=set_by,
                reason=reason,
            )
        )
    if registry is not None:
        for row in registry.list_tools(org_id, kind=ToolKind.WRITE):
            if row.name in _BUILTIN_FIX_ACTIONS:
                continue
            seeded.append(
                policy_store.ensure_default_policy(
                    org_id,
                    row.id,
                    row.default_permission,
                    set_by=set_by,
                    reason=reason,
                )
            )
    return seeded
