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

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
import threading
from typing import Any
import uuid

from control.policy.approval import missing_required_permissions
from tools.policy_resolve import TaskOverride, can_set_override, effective_permission as resolve_tool_permission
from connectors.store import connection_exposes_write_capability, resolve_access_level
from secrets_store import SecretStore
from tools.registry import (
    ClassifiedBy,
    DEFAULT_ORG_ID,
    ToolKind,
    ToolPermission,
    ToolRecord,
    ToolSpec,
    classify_spec,
    coerce_kind,
    default_permission,
    demo_fix_action_view,
)

from .actor import ALLOWED_SLACK_ROLES, ActorResult
from .store import write_access
from .store.proposals import args_hash

VALID_PERMISSIONS = frozenset(p.value for p in ToolPermission)
_BUILTIN_FIX_ACTIONS = frozenset(demo_fix_action_view())


class PolicyScope(str, Enum):
    ORG = "org"
    TASK = "task"


class PolicyStage(str, Enum):
    REQUEST = "request"
    APPROVE = "approve"
    RUN = "run"


class PolicyDecision(str, Enum):
    ALLOW = "allow"
    NEEDS_APPROVAL = "needs_approval"
    DENY = "deny"


class PolicyValidationError(ValueError):
    """Raised when a policy row carries an invalid permission, scope, or identifier."""


@dataclass(frozen=True)
class CheckResult:
    """Result of a single M03-03 policy check at request, approve, or run."""

    decision: PolicyDecision
    reason: str
    stage: PolicyStage
    tool_id: str
    org_id: str
    task_id: str | None = None
    permission: ToolPermission = ToolPermission.BLOCKED
    tool_kind: ToolKind | None = None
    actor_id: str | None = None
    source: str = "org_default"

    @property
    def allowed(self) -> bool:
        return self.decision is PolicyDecision.ALLOW

    @property
    def denied(self) -> bool:
        return self.decision is PolicyDecision.DENY

    @property
    def requires_approval(self) -> bool:
        return self.decision is PolicyDecision.NEEDS_APPROVAL

    @property
    def identity(self) -> str:
        return "shared" if self.permission is ToolPermission.ALWAYS_ALLOW else "user"

    def to_event_data(self) -> dict[str, Any]:
        return {
            "org_id": self.org_id,
            "tool": self.tool_id,
            "stage": self.stage.value,
            "decision": self.decision.value,
            "permission": self.permission.value,
            "identity": self.identity,
            "reason": self.reason,
            "task_id": self.task_id,
            "actor": self.actor_id,
            "source": self.source,
        }


_FIELD_MISSING = object()


def _actor_field(actor: Any, name: str) -> Any:
    if isinstance(actor, Mapping):
        return actor[name] if name in actor else _FIELD_MISSING
    return getattr(actor, name, _FIELD_MISSING)


def _actor_value(actor: Any, *names: str, default: Any = None) -> Any:
    for name in names:
        value = _actor_field(actor, name)
        if value is not _FIELD_MISSING and value is not None:
            return value
    return default


def _request_value(request: Any, *names: str, default: Any = None) -> Any:
    if request is None:
        return default
    return _actor_value(request, *names, default=default)


def approver_denial_reason(
    approver: Any,
    request: Any = None,
    *,
    surface: str | None = None,
    require_confirmed_slack: bool = False,
) -> str:
    """The approver-rule failure for `approver`, or an empty string when they may approve.

    The rule is deliberately independent of who requested the action: the requester is
    allowed only by passing the same person/role checks as everyone else (INT-066).
    Confirmation of a chat account is a surface check and is optional here so web and API
    approvals can use the same identity rules without a Slack confirmation.
    """
    if approver is None:
        return "missing_actor"
    if isinstance(approver, str):
        # A bare id carries no proof of personhood, role, or account state.
        return "bot" if approver.strip() == "USLACKBOT" else "no_run_right"

    actor_id = str(
        _actor_value(approver, "user_id", "id", "slack_user_id", "email", default="") or ""
    ).strip()
    if bool(_actor_value(approver, "is_bot", default=False)) or actor_id == "USLACKBOT":
        return "bot"
    mapped_value = _actor_field(approver, "mapped")
    mapped = bool(actor_id) if mapped_value is _FIELD_MISSING else bool(mapped_value)
    if not mapped:
        return str(_actor_value(approver, "reason", default="") or "not_linked")

    status = str(_actor_value(approver, "status", default="active") or "active").strip().lower()
    if status != "active":
        return "account_disabled"

    principal_kind = str(
        _actor_value(approver, "principal_kind", "kind", default="person") or "person"
    ).strip().lower()
    if principal_kind != "person":
        return "not_person"

    actor_org = _actor_value(approver, "org_id")
    request_org = _request_value(request, "org_id")
    if actor_org and request_org and str(actor_org) != str(request_org):
        return "wrong_org"

    slack_confirmed = bool(
        _actor_value(approver, "slack_identity_confirmed", "slack_confirmed", default=False)
        or _actor_value(approver, "slack_confirmed_at", default=False)
    )
    surface_key = (surface or "slack").strip().lower()
    if (
        require_confirmed_slack
        and surface_key not in ("web", "api")
        and not slack_confirmed
    ):
        return "slack_unconfirmed"

    role = str(_actor_value(approver, "role", default="") or "").strip().lower()
    if role not in ALLOWED_SLACK_ROLES:
        return "no_run_right"
    can_approve_value = _actor_field(approver, "can_approve")
    if can_approve_value is not _FIELD_MISSING and can_approve_value is not None and not bool(can_approve_value):
        return "missing_action_rights"
    return ""


def can_approve(
    approver: Any,
    request: Any = None,
    *,
    surface: str | None = None,
    require_confirmed_slack: bool = False,
) -> bool:
    """True only for a non-bot person with the Admin or Member approval right.

    Admin and Member are the two roles that can run investigations. Bots, service
    accounts, unlinked users, disabled users, and other roles never pass. When
    `require_confirmed_slack` is on for a chat surface, the chat identity must also
    be confirmed; web/API callers leave it off because sign-in already established identity.
    """
    return not approver_denial_reason(
        approver,
        request,
        surface=surface,
        require_confirmed_slack=require_confirmed_slack,
    )


def validate_stage(value: Any) -> PolicyStage:
    """Accept only the three enforcement stages: request, approve, run."""
    if isinstance(value, PolicyStage):
        return value
    if not isinstance(value, str):
        raise PolicyValidationError(f"invalid policy stage: {value!r}")
    normalized = value.strip().lower()
    try:
        return PolicyStage(normalized)
    except ValueError as exc:
        raise PolicyValidationError(
            f"invalid policy stage {value!r}; expected one of ('approve', 'request', 'run')"
        ) from exc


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
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None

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
            "reviewed_by": self.reviewed_by,
            "reviewed_at": self.reviewed_at,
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

    selected = _matching_policy(candidate_ids, cleaned_org, task_id, policies)
    return selected[0] if selected else tool_default


def _matching_policy(
    candidate_ids: tuple[str, ...], org_id: str, task_id: str | None, policies: Any,
) -> tuple[ToolPermission, str] | None:
    cleaned_task = str(task_id).strip() if task_id is not None else ""
    task_matches: dict[str, ToolPermission] = {}
    org_matches: dict[str, ToolPermission] = {}

    for raw_row in _extract_policy_rows(policies, org_id):
        row_org, row_tool, row_scope, row_scope_id, row_perm = _normalize_row(raw_row)
        if row_org != org_id or row_tool not in candidate_ids:
            continue
        if cleaned_task and row_scope is PolicyScope.TASK and row_scope_id == cleaned_task:
            task_matches[row_tool] = row_perm
        elif row_scope is PolicyScope.ORG and row_scope_id is None:
            org_matches[row_tool] = row_perm

    for cid in candidate_ids:
        if cid in task_matches:
            return task_matches[cid], "task_policy"
    for cid in candidate_ids:
        if cid in org_matches:
            return org_matches[cid], "org_policy"
    return None


def _gate_permission(
    record: ToolRecord | None,
    default: ToolPermission,
    selected: tuple[ToolPermission, str] | None,
    override_task_id: str | None,
    override_lookup: Callable[[ToolRecord, str], TaskOverride | None] | None,
) -> tuple[ToolPermission, str]:
    if record is None:
        return selected or (default, "org_default")
    override = override_lookup(record, override_task_id) if override_lookup and override_task_id else None
    resolved, source = resolve_tool_permission(record, override_task_id, lookup=lambda _record, _task: override)
    if override and source == "task_override" and (
        selected is None or can_set_override(selected[0], resolved, override.set_by_role)
    ):
        return resolved, source
    if selected is None or record.permission is ToolPermission.BLOCKED:
        return record.permission, "org_default"
    return selected


def org_policy_for_tool(tool: ToolRecord, policies: Any) -> ToolPermission | None:
    selected = _matching_policy((tool.id, tool.name), tool.org_id, None, policies)
    return selected[0] if selected else None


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


def _vendor_key(value: Any) -> str:
    return str(value or "").strip().lower().replace("-", "_").replace(".", "_")


def _is_pagerduty_marker(value: Any, *, exact: bool = True) -> bool:
    key = _vendor_key(value).replace(" ", "_")
    if not key:
        return False
    compact = key.replace("_", "")
    if compact == "pagerduty":
        return True
    return not exact and (key.startswith("pagerduty_") or key.startswith("pager_duty_"))


def _pagerduty_marker_on(obj: Any, *, include_name: bool) -> bool:
    if obj is None:
        return False
    for field in (
        "plugin", "plugin_id", "adapter", "provider", "vendor", "integration", "integration_key",
        "connection_plugin", "connection_type",
    ):
        if _is_pagerduty_marker(_actor_value(obj, field)):
            return True
    metadata = _actor_value(obj, "metadata")
    if metadata is not None and metadata is not obj:
        for field in ("plugin", "plugin_id", "adapter", "provider", "vendor", "integration"):
            if _is_pagerduty_marker(_actor_value(metadata, field)):
                return True
    if include_name and _is_pagerduty_marker(
        _actor_value(obj, "name", "tool_id", "id"), exact=False,
    ):
        return True
    return False


def is_pagerduty_action(
    tool: Any = None,
    *,
    connection: Any = None,
    connection_store: Any = None,
    org_id: str | None = None,
    action_args: Mapping[str, Any] | None = None,
) -> bool:
    """True when the write belongs to PagerDuty, including stub adapters before M08.

    The primary signal is the connection plugin. Metadata and the `pagerduty_*` tool-name
    namespace are accepted too so the approval invariant can be tested before the M08 adapter exists.
    """
    if _pagerduty_marker_on(tool, include_name=True) or _pagerduty_marker_on(connection, include_name=False):
        return True
    if action_args:
        for field in ("integration", "integration_key", "provider", "adapter", "target", "service"):
            if _is_pagerduty_marker(action_args.get(field)):
                return True

    connection_id = _actor_value(tool, "connection_id")
    if connection is None and connection_store is not None and connection_id:
        try:
            connection = connection_store.get_connection(str(connection_id), org_id=org_id)
        except (AttributeError, TypeError, ValueError):
            connection = None
    return _pagerduty_marker_on(connection, include_name=False)


def _resolve_tool_metadata(
    tool: Any,
    org_id: str,
    registry: Any = None,
) -> tuple[ToolRecord | None, ToolKind | None, str]:
    """Return `(registry_record, tool_kind, display_tool_id)` for `tool` in `org_id`."""
    if tool is None:
        return None, None, ""
    if isinstance(tool, ToolRecord):
        if tool.org_id != org_id:
            return None, None, tool.name or tool.id
        return tool, tool.kind, tool.name or tool.id
    if isinstance(tool, ToolSpec):
        if tool.org_id != org_id:
            return None, None, tool.name
        return None, classify_spec(tool), tool.name
    if isinstance(tool, Mapping):
        tool_org = tool.get("org_id")
        tid = str(tool.get("id") or tool.get("tool_id") or "").strip()
        tname = str(tool.get("name") or "").strip()
        display = tname or tid
        if tool_org is not None and str(tool_org).strip() != org_id:
            return None, None, display
        if registry is not None:
            record = registry.get(tid, org_id=org_id) if tid else None
            if record is None and tname:
                record = _find_in_registry_by_name(registry, org_id, tname)
            if record is None:
                return None, None, display
            return record, record.kind, record.name or record.id
        if "kind" in tool and tool["kind"] is not None:
            return None, coerce_kind(tool["kind"]), display
        if tname in _BUILTIN_FIX_ACTIONS or tid in _BUILTIN_FIX_ACTIONS:
            return None, ToolKind.WRITE, display
        return None, None, display
    if isinstance(tool, str):
        key = tool.strip()
        if not key:
            return None, None, ""
        if registry is not None:
            record = registry.get(key, org_id=org_id)
            if record is None:
                record = _find_in_registry_by_name(registry, org_id, key)
            if record is None:
                return None, None, key
            return record, record.kind, record.name or record.id
        if key in _BUILTIN_FIX_ACTIONS:
            return None, ToolKind.WRITE, key
        return None, None, key
    return None, None, str(tool)


def _check_connection_state(
    connection: Any,
    connection_store: Any,
    record: ToolRecord | None,
    tool: Any,
    org_id: str,
    tool_kind: ToolKind | None,
    secret_store: SecretStore | None,
    has_write_credential: bool | None,
) -> str | None:
    """Verify M02 connection health, credentials, and write access when connection state is supplied."""
    conn = connection
    if conn is None and connection_store is not None:
        conn_id = (
            record.connection_id
            if record is not None
            else (_row_field(tool, "connection_id") if tool is not None else None)
        )
        if conn_id:
            conn = connection_store.get_connection(str(conn_id), org_id=org_id)
            if conn is None:
                return "connection_not_found"
        elif tool_kind is ToolKind.WRITE:
            return "connection_not_found"
    if conn is None:
        if tool_kind is ToolKind.WRITE and (secret_store is not None or has_write_credential is not None):
            return "connection_not_found"
        return None
    conn_org = _row_field(conn, "org_id")
    if conn_org is not None and str(conn_org).strip() != org_id:
        return "connection_wrong_org"
    access_level = resolve_access_level(_row_field(conn, "access_level"), _row_field(conn, "write_enabled"))
    if tool_kind is ToolKind.WRITE and access_level == "read_only":
        return "connection_write_disabled"
    status = str(_row_field(conn, "status", "") or "").strip().lower()
    if status == "credentials_revoked":
        return "connection_credentials_revoked"
    if status == "unhealthy":
        return "connection_unhealthy"
    cred_state = str(_row_field(conn, "credential_state", "") or "").strip().lower()
    if cred_state in ("revoked", "expired", "invalid", "missing"):
        return "connection_credentials_revoked"
    if _row_field(conn, "credentials_valid", None) is False:
        return "connection_credentials_revoked"
    if tool_kind is ToolKind.WRITE:
        if has_write_credential is None and secret_store is not None:
            conn_id = _row_field(conn, "id")
            has_write_credential = bool(conn_id) and any(
                row.status == "active"
                for row in secret_store.repo.list_for_connection(str(conn_id), org_id=org_id, purpose="write")
            )
        if has_write_credential is not None:
            spec = record if record is not None else tool
            mcp_can_change_systems = (
                _row_field(conn, "plugin") == "mcp"
                or _row_field(spec, "classified_by") == ClassifiedBy.MCP_HINT
                or _row_field(spec, "is_mcp") is True
            )
            if not connection_exposes_write_capability(
                access_level, has_write_credential=has_write_credential,
                mcp_can_change_systems=mcp_can_change_systems,
            ):
                return "connection_write_credential_missing"
    return None


def _check_actor_state(
    actor: Any,
    stage: PolicyStage,
    org_id: str,
) -> tuple[str | None, str | None]:
    """Verify M04 actor identity and roles for `stage`. Returns `(actor_id, deny_reason)`."""
    if actor is None:
        if stage is PolicyStage.APPROVE:
            return None, "missing_actor"
        return None, None
    if isinstance(actor, str):
        cleaned = actor.strip()
        if not cleaned:
            return None, "missing_actor" if stage is PolicyStage.APPROVE else None
        if cleaned == "USLACKBOT":
            return cleaned, "actor_is_bot"
        return cleaned, None
    if isinstance(actor, ActorResult):
        aid = actor.user_id or actor.email or None
        if actor.is_bot:
            return aid, "actor_is_bot"
        if actor.org_id and str(actor.org_id).strip() != org_id:
            return aid, "actor_wrong_org"
        if stage in (PolicyStage.APPROVE, PolicyStage.RUN):
            if not actor.mapped:
                return aid, actor.reason or "actor_not_linked"
            if actor.principal_kind != "person":
                return aid, "actor_not_person"
            if not actor.has_role():
                return aid, actor.reason or "actor_lacks_role"
            if not actor.can_approve:
                return aid, actor.reason or "actor_cannot_approve"
        return aid, None
    if isinstance(actor, Mapping):
        aid = str(actor.get("user_id") or actor.get("id") or actor.get("email") or "").strip() or None
        if actor.get("is_bot") or aid == "USLACKBOT":
            return aid, "actor_is_bot"
        actor_org = actor.get("org_id")
        if actor_org is not None and str(actor_org).strip() != org_id:
            return aid, "actor_wrong_org"
        if stage in (PolicyStage.APPROVE, PolicyStage.RUN):
            if actor.get("mapped") is False:
                return aid, str(actor.get("reason") or "actor_not_linked")
            principal_kind = actor.get("principal_kind") or actor.get("kind")
            if principal_kind is not None and str(principal_kind).strip().lower() != "person":
                return aid, "actor_not_person"
            if "role" in actor:
                role = str(actor.get("role") or "").strip().lower()
                if role not in ALLOWED_SLACK_ROLES:
                    return aid, str(actor.get("reason") or "actor_lacks_role")
            if actor.get("can_approve") is False:
                return aid, str(actor.get("reason") or "actor_cannot_approve")
        return aid, None
    return str(actor), "invalid_actor"


def write_refusal(store, org_id: str, action: str, *, alert_connection_id: str | None = None,
                  require_alert_connection: bool = False) -> str | None:
    settings = write_access.get_settings(store, org_id, action, alert_connection_id or None)
    if settings.blocked:
        return "action_guardrail_blocked"
    if not settings.write_access:
        return "org_write_disabled"
    if not settings.alert_write_enabled and (require_alert_connection or alert_connection_id is not None):
        return "connection_write_disabled"
    if not settings.allowed:
        return "action_not_allowlisted"
    return None


def check(
    stage: PolicyStage | str,
    tool: Any,
    org_id: str = DEFAULT_ORG_ID,
    task_id: str | None = None,
    actor: Any = None,
    *,
    policies: Any = None,
    registry: Any = None,
    connection: Any = None,
    connection_store: Any = None,
    secret_store: SecretStore | None = None,
    has_write_credential: bool | None = None,
    stored_permission: ToolPermission | str | None = None,
    approved: bool | None = None,
    action_args: Mapping[str, Any] | None = None,
    approval_record: Mapping[str, Any] | None = None,
    previous_execution: Mapping[str, Any] | None = None,
    event_sink: Callable[[dict[str, Any]], None] | None = None,
    override_task_id: str | None = None,
    override_lookup: Callable[[ToolRecord, str], TaskOverride | None] | None = None,
    write_settings_store: Any = None,
    alert_connection_id: str | None = None,
) -> CheckResult:
    """Single write-decision authority enforced at `request`, `approve`, and `run` (M03-03).

    Uses M03-02's `effective_permission`, M03-01's tool registry, current M04 actor identity
    and roles, and current M02 connection and credential state. No cached approval or
    connection switch can override a denial. With an `approval_record`, `action_args`
    (`action`, `target`, `params`) must hash to the record's `args_hash`.
    """
    parsed_stage = validate_stage(stage)
    cleaned_org = str(org_id or "").strip()
    cleaned_task = str(task_id).strip() if task_id is not None and str(task_id).strip() else None
    source = "unknown_tool"

    def _emit(res: CheckResult) -> CheckResult:
        res = replace(res, source=source)
        if event_sink is not None:
            event_sink(res.to_event_data())
        return res

    if not cleaned_org:
        return _emit(
            CheckResult(
                decision=PolicyDecision.DENY,
                reason="missing_org_id",
                stage=parsed_stage,
                tool_id=_action_key(tool),
                org_id="",
                task_id=cleaned_task,
                permission=ToolPermission.BLOCKED,
            )
        )

    record, tool_kind, display_tool = _resolve_tool_metadata(tool, cleaned_org, registry=registry)
    candidate_ids, tool_default = _resolve_tool(tool, cleaned_org, registry=registry)
    if tool_default is None or not candidate_ids:
        return _emit(
            CheckResult(
                decision=PolicyDecision.DENY,
                reason="unknown_tool",
                stage=parsed_stage,
                tool_id=display_tool or _action_key(tool),
                org_id=cleaned_org,
                task_id=cleaned_task,
                permission=ToolPermission.BLOCKED,
                tool_kind=tool_kind,
            )
        )

    selected = _matching_policy(candidate_ids, cleaned_org, cleaned_task, policies)
    perm, source = _gate_permission(record, tool_default, selected, override_task_id, override_lookup)
    explicit_allow = source != "org_default"
    pagerduty_action = is_pagerduty_action(
        record or tool,
        connection=connection,
        connection_store=connection_store,
        org_id=cleaned_org,
        action_args=action_args,
    )
    if pagerduty_action and perm is ToolPermission.ALWAYS_ALLOW:
        perm = ToolPermission.NEEDS_APPROVAL
    actor_id, actor_deny = _check_actor_state(actor, parsed_stage, cleaned_org)
    if (actor_deny is None and actor is not None
            and parsed_stage in (PolicyStage.APPROVE, PolicyStage.RUN) and not isinstance(actor, str)):
        approval_subject = {
            "action": display_tool,
            "tool_id": record.id if record is not None else display_tool,
            "org_id": cleaned_org,
            "connection_id": record.connection_id if record is not None else None,
            "kind": tool_kind,
        }
        if missing_required_permissions(actor, approval_subject, registry):
            actor_deny = "missing_action_rights"

    if write_settings_store is not None and tool_kind is ToolKind.WRITE:
        refusal = write_refusal(
            write_settings_store, cleaned_org, display_tool, alert_connection_id=alert_connection_id,
        )
        if refusal is not None:
            source = "write_settings"
            return _emit(CheckResult(
                decision=PolicyDecision.DENY, reason=refusal, stage=parsed_stage,
                tool_id=display_tool, org_id=cleaned_org, task_id=cleaned_task,
                permission=perm, tool_kind=tool_kind, actor_id=actor_id,
            ))

    if parsed_stage is PolicyStage.REQUEST and previous_execution is not None:
        previous_outcome = previous_execution.get("outcome")
        if previous_outcome != "not_applied":
            return _emit(
                CheckResult(
                    decision=PolicyDecision.DENY,
                    reason=("reconcile_required" if previous_outcome in (None, "unknown", "partially_applied")
                            else "retry_requires_not_applied"),
                    stage=parsed_stage, tool_id=display_tool, org_id=cleaned_org,
                    task_id=cleaned_task, permission=perm, tool_kind=tool_kind, actor_id=actor_id,
                )
            )

    if perm is ToolPermission.BLOCKED:
        return _emit(
            CheckResult(
                decision=PolicyDecision.DENY,
                reason="tool_blocked",
                stage=parsed_stage,
                tool_id=display_tool,
                org_id=cleaned_org,
                task_id=cleaned_task,
                permission=ToolPermission.BLOCKED,
                tool_kind=tool_kind,
                actor_id=actor_id,
            )
        )

    # Re-check stored permission from request time: a blocked stored permission stays denied.
    if stored_permission is not None:
        parsed_stored = validate_permission(stored_permission)
        if parsed_stored is ToolPermission.BLOCKED:
            return _emit(
                CheckResult(
                    decision=PolicyDecision.DENY,
                    reason="stored_permission_blocked",
                    stage=parsed_stage,
                    tool_id=display_tool,
                    org_id=cleaned_org,
                    task_id=cleaned_task,
                    permission=perm,
                    tool_kind=tool_kind,
                    actor_id=actor_id,
                )
            )

    # The approval covers only the exact action filed (REQ-INT-048).
    if approval_record is not None:
        args = action_args or {}
        sent = args_hash(args.get("action"), args.get("target"), args.get("params"))
        frozen = approval_record.get("args", args)
        frozen_hash = args_hash(frozen.get("action"), frozen.get("target"), frozen.get("params"))
        if not action_args or approval_record.get("args_hash") != sent or frozen_hash != sent:
            return _emit(
                CheckResult(
                    decision=PolicyDecision.DENY,
                    reason="args_hash_mismatch",
                    stage=parsed_stage,
                    tool_id=display_tool,
                    org_id=cleaned_org,
                    task_id=cleaned_task,
                    permission=perm,
                    tool_kind=tool_kind,
                    actor_id=actor_id,
                )
            )
        if approval_record.get("connection_id") and (
            record is None
            or record.id != approval_record.get("tool_id")
            or record.connection_id != approval_record["connection_id"]
        ):
            return _emit(
                CheckResult(
                    decision=PolicyDecision.DENY,
                    reason="approval_tool_mismatch",
                    stage=parsed_stage,
                    tool_id=display_tool,
                    org_id=cleaned_org,
                    task_id=cleaned_task,
                    permission=perm,
                    tool_kind=tool_kind,
                    actor_id=actor_id,
                )
            )

    # Check current M02 connection and credential state.
    conn_deny = _check_connection_state(
        connection, connection_store, record, tool, cleaned_org, tool_kind, secret_store, has_write_credential,
    )
    if conn_deny is not None:
        return _emit(
            CheckResult(
                decision=PolicyDecision.DENY,
                reason=conn_deny,
                stage=parsed_stage,
                tool_id=display_tool,
                org_id=cleaned_org,
                task_id=cleaned_task,
                permission=perm,
                tool_kind=tool_kind,
                actor_id=actor_id,
            )
        )

    if tool_kind is ToolKind.WRITE and (secret_store is not None or has_write_credential is not None) and not explicit_allow:
        return _emit(
            CheckResult(
                decision=PolicyDecision.DENY, reason="write_policy_missing", stage=parsed_stage,
                tool_id=display_tool, org_id=cleaned_org, task_id=cleaned_task,
                permission=perm, tool_kind=tool_kind, actor_id=actor_id,
            )
        )

    # Check current M04 identity and roles.
    if actor_deny is not None:
        return _emit(
            CheckResult(
                decision=PolicyDecision.DENY,
                reason=actor_deny,
                stage=parsed_stage,
                tool_id=display_tool,
                org_id=cleaned_org,
                task_id=cleaned_task,
                permission=perm,
                tool_kind=tool_kind,
                actor_id=actor_id,
            )
        )

    # PagerDuty writes are never autonomous: even an always-allow policy only proposes them,
    # and approval/run needs a verified person rather than a bare id, Worker, or service account.
    if pagerduty_action and parsed_stage in (PolicyStage.APPROVE, PolicyStage.RUN) and not can_approve(
        actor, {"org_id": cleaned_org},
    ):
        return _emit(
            CheckResult(
                decision=PolicyDecision.DENY,
                reason="pagerduty_requires_person",
                stage=parsed_stage,
                tool_id=display_tool,
                org_id=cleaned_org,
                task_id=cleaned_task,
                permission=perm,
                tool_kind=tool_kind,
                actor_id=actor_id,
            )
        )

    # Stage-specific decision.
    if parsed_stage is PolicyStage.REQUEST:
        if perm is ToolPermission.NEEDS_APPROVAL:
            return _emit(
                CheckResult(
                    decision=PolicyDecision.NEEDS_APPROVAL,
                    reason="pagerduty_requires_approval" if pagerduty_action else "needs_approval",
                    stage=parsed_stage,
                    tool_id=display_tool,
                    org_id=cleaned_org,
                    task_id=cleaned_task,
                    permission=perm,
                    tool_kind=tool_kind,
                    actor_id=actor_id,
                )
            )
        if tool_kind is ToolKind.WRITE and not explicit_allow:
            return _emit(
                CheckResult(
                    decision=PolicyDecision.NEEDS_APPROVAL,
                    reason="always_allow_requires_policy_row",
                    stage=parsed_stage,
                    tool_id=display_tool,
                    org_id=cleaned_org,
                    task_id=cleaned_task,
                    permission=ToolPermission.NEEDS_APPROVAL,
                    tool_kind=tool_kind,
                    actor_id=actor_id,
                )
            )
        return _emit(
            CheckResult(
                decision=PolicyDecision.ALLOW,
                reason="always_allow",
                stage=parsed_stage,
                tool_id=display_tool,
                org_id=cleaned_org,
                task_id=cleaned_task,
                permission=perm,
                tool_kind=tool_kind,
                actor_id=actor_id,
            )
        )

    if parsed_stage is PolicyStage.APPROVE:
        return _emit(
            CheckResult(
                decision=PolicyDecision.ALLOW,
                reason="approval_allowed",
                stage=parsed_stage,
                tool_id=display_tool,
                org_id=cleaned_org,
                task_id=cleaned_task,
                permission=perm,
                tool_kind=tool_kind,
                actor_id=actor_id,
            )
        )

    # PolicyStage.RUN
    if perm is ToolPermission.ALWAYS_ALLOW and not pagerduty_action:
        if tool_kind is ToolKind.WRITE and not explicit_allow:
            perm = ToolPermission.NEEDS_APPROVAL
        else:
            return _emit(
                CheckResult(
                    decision=PolicyDecision.ALLOW,
                    reason="always_allow",
                    stage=parsed_stage,
                    tool_id=display_tool,
                    org_id=cleaned_org,
                    task_id=cleaned_task,
                    permission=perm,
                    tool_kind=tool_kind,
                    actor_id=actor_id,
                )
            )

    # perm is ToolPermission.NEEDS_APPROVAL at run stage: requires human approval (REQ-DEP-203).
    # PagerDuty keeps that requirement even when its effective policy is always_allow (ADM-024).
    if approved is False or (pagerduty_action and approved is not True) or (approved is None and actor_id is None):
        return _emit(
            CheckResult(
                decision=PolicyDecision.DENY,
                reason="approval_required",
                stage=parsed_stage,
                tool_id=display_tool,
                org_id=cleaned_org,
                task_id=cleaned_task,
                permission=perm,
                tool_kind=tool_kind,
                actor_id=actor_id,
            )
        )
    return _emit(
        CheckResult(
            decision=PolicyDecision.ALLOW,
            reason="approved",
            stage=parsed_stage,
            tool_id=display_tool,
            org_id=cleaned_org,
            task_id=cleaned_task,
            permission=perm,
            tool_kind=tool_kind,
            actor_id=actor_id,
        )
    )


def agent_visible_tools(
    org_id: str = DEFAULT_ORG_ID,
    task_id: str | None = None,
    *,
    policies: Any = None,
    registry: Any = None,
    kind: ToolKind | str | None = None,
    override_task_id: str | None = None,
    override_lookup: Callable[[ToolRecord, str], TaskOverride | None] | None = None,
    connection_store: Any = None,
    secret_store: SecretStore | None = None,
    has_write_credential: Callable[[ToolRecord, Any], bool] | None = None,
) -> list[ToolRecord]:
    """Return tools visible to the agent for `(org_id, task_id)`, excluding all blocked tools (GOV-005)."""
    if registry is None:
        return []
    cleaned_org = str(org_id or "").strip()
    if not cleaned_org:
        return []
    visible: list[ToolRecord] = []
    for row in registry.list_tools(cleaned_org, kind=kind):
        if row.kind is ToolKind.WRITE and connection_store is not None:
            conn = connection_store.get_connection(row.connection_id, org_id=cleaned_org)
            if conn is None:
                continue
            allowed = check(
                "request", row, cleaned_org, task_id, policies=policies, registry=registry, connection=conn,
                secret_store=secret_store,
                has_write_credential=has_write_credential(row, conn) if has_write_credential is not None else None,
                override_task_id=override_task_id, override_lookup=override_lookup,
            )
            if not allowed.denied:
                visible.append(row)
            continue
        selected = _matching_policy((row.id, row.name), cleaned_org, task_id, policies)
        perm, _ = _gate_permission(row, row.default_permission, selected, override_task_id, override_lookup)
        if perm is ToolPermission.BLOCKED:
            continue
        visible.append(row)
    visible.sort(key=lambda r: (r.connection_id, r.name))
    return visible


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
        audit: bool = True,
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

    def check(
        self,
        stage: PolicyStage | str,
        tool: Any,
        org_id: str = DEFAULT_ORG_ID,
        task_id: str | None = None,
        actor: Any = None,
        *,
        registry: Any = None,
        connection: Any = None,
        connection_store: Any = None,
        secret_store: SecretStore | None = None,
        has_write_credential: bool | None = None,
        stored_permission: ToolPermission | str | None = None,
        approved: bool | None = None,
        action_args: Mapping[str, Any] | None = None,
        approval_record: Mapping[str, Any] | None = None,
        event_sink: Callable[[dict[str, Any]], None] | None = None,
    ) -> CheckResult:
        return check(
            stage,
            tool,
            org_id,
            task_id,
            actor,
            policies=self,
            registry=registry,
            connection=connection,
            connection_store=connection_store,
            secret_store=secret_store,
            has_write_credential=has_write_credential,
            stored_permission=stored_permission,
            approved=approved,
            action_args=action_args,
            approval_record=approval_record,
            event_sink=event_sink,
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
            reviewed_by=row.get("reviewed_by"),
            reviewed_at=row.get("reviewed_at"),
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
        audit: bool = True,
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
                "reviewed_by": existing.get("reviewed_by") if existing else None,
                "reviewed_at": existing.get("reviewed_at") if existing else None,
            }
            if audit and self._store is not None:
                from .store.audit import insert_in_memory

                insert_in_memory(self._store.db, _policy_change(row, existing))
            self._rows[key] = row
            return self._record(row)

    def mark_reviewed(self, org_id: str, tool_id: str, reviewed_by: str, reviewed_at: datetime) -> None:
        with self._lock:
            row = self._rows[(org_id, tool_id, PolicyScope.ORG.value, None)]
            row.update(reviewed_by=reviewed_by, reviewed_at=reviewed_at)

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


def _policy_change(row: dict, existing: dict | None) -> list[dict]:
    from .audit import tool_permission_change

    return tool_permission_change(
        str(row["org_id"]), row["tool_id"], "organization" if row["scope"] == "org" else "task",
        row["scope_id"], existing["permission"] if existing else None, row["permission"],
        actor_id=row["set_by"], time=row["set_at"], surface="web",
    )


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
            reviewed_by=row.get("reviewed_by"),
            reviewed_at=row.get("reviewed_at"),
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
        audit: bool = True,
    ) -> PolicyRecord:
        cleaned_org = _require_non_empty(org_id, "org_id")
        cleaned_tool = _require_non_empty(tool_id, "tool_id")
        parsed_scope, parsed_scope_id = validate_scope(scope, scope_id)
        parsed_perm = validate_permission(permission)
        timestamp = set_at or datetime.now(timezone.utc)
        cleaned_worker = str(worker_id).strip() if worker_id else None

        with self.store.connection() as conn:
            from .store.audit import insert_in_transaction

            if audit:
                key = (cleaned_org, cleaned_tool, parsed_scope.value, parsed_scope_id)
                conn.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                    (f"tool_policy:{key!r}",),
                )
                existing = conn.execute(
                    """SELECT permission FROM tool_policy
                       WHERE org_id = %s AND tool_id = %s AND scope = %s AND scope_id IS NOT DISTINCT FROM %s
                       FOR UPDATE""",
                    key,
                ).fetchone()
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
                          worker_id, set_by, set_at, reason, reviewed_by, reviewed_at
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
            if audit:
                insert_in_transaction(conn, _policy_change(row, existing))
        return self._record(row)

    def mark_reviewed(self, org_id: str, tool_id: str, reviewed_by: str, reviewed_at: datetime) -> None:
        with self.store.connection() as conn:
            conn.execute(
                """
                UPDATE tool_policy SET reviewed_by = %s, reviewed_at = %s
                WHERE org_id = %s AND tool_id = %s AND scope = 'org' AND scope_id IS NULL
                """,
                (reviewed_by, reviewed_at, org_id, tool_id),
            )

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
                       worker_id, set_by, set_at, reason, reviewed_by, reviewed_at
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
                           worker_id, set_by, set_at, reason, reviewed_by, reviewed_at
                    FROM tool_policy
                    WHERE org_id = %s AND tool_id = %s AND scope = %s AND scope_id IS NULL
                    """,
                    (cleaned_org, cleaned_tool, parsed_scope.value),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT id, org_id, tool_id, scope, scope_id, permission,
                           worker_id, set_by, set_at, reason, reviewed_by, reviewed_at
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
            "worker_id, set_by, set_at, reason, reviewed_by, reviewed_at FROM tool_policy WHERE "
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
