"""Admin view and change of each tool's org permission (M03-10), shared by the web API,
the Slack tool list and the agent's read allowlist."""

from datetime import datetime, timezone

from tools.registry import (
    AGENT_READ_TOOLS,
    ToolKind,
    ToolPermission,
    ToolRecord,
    builtin_connection_id,
    coerce_permission,
    demo_fix_action_view,
)

from .audit import record_tool_permissions_updated, tool_permission_change
from .policy import PolicyScope, effective_permission
from .store.audit import insert_audit_events

NEEDS_ADMIN = "Needs an admin role"
NEEDS_REVIEW = "An admin must review this action first"
READS_HAVE_NO_APPROVAL = "Built-in reads cannot ask for approval: use Always allow or Blocked"

_FIX_ACTIONS = frozenset(demo_fix_action_view())
_BUILTIN_READS = tuple(tool.name for tool in AGENT_READ_TOOLS)


class ToolChangeRefused(ValueError):
    """A change that is not allowed. `kind` is forbidden, not_found or invalid."""

    def __init__(self, message: str, kind: str = "invalid"):
        super().__init__(message)
        self.kind = kind


def _require_admin(role: str | None) -> None:
    if role != "admin":
        raise ToolChangeRefused(NEEDS_ADMIN, "forbidden")


def _org_rows(policies, org_id: str) -> dict:
    return {row.tool_id: row for row in policies.list_policies(org_id) if row.scope is PolicyScope.ORG}


def _policy_key(tool: ToolRecord, rows: dict) -> str:
    """The tool_policy key that wins for `tool`: its id, or its name for a built-in fix action."""
    return tool.name if tool.id not in rows and tool.name in _FIX_ACTIONS else tool.id


def org_permission(tool: ToolRecord, policies) -> ToolPermission:
    if tool.permission is ToolPermission.BLOCKED:
        return ToolPermission.BLOCKED
    rows = _org_rows(policies, tool.org_id)
    row = rows.get(_policy_key(tool, rows))
    return row.permission if row else tool.permission


def _is_builtin_read(tool: ToolRecord) -> bool:
    return tool.kind is ToolKind.READ and tool.name in _BUILTIN_READS


def _disabled_reason(tool: ToolRecord, value: ToolPermission, row, role: str | None) -> str | None:
    if role != "admin":
        return NEEDS_ADMIN
    if value is ToolPermission.NEEDS_APPROVAL and _is_builtin_read(tool):
        return READS_HAVE_NO_APPROVAL
    reviewed = row is not None and row.reviewed_by and row.reviewed_at
    if value is ToolPermission.ALWAYS_ALLOW and tool.kind is ToolKind.WRITE and not reviewed:
        return NEEDS_REVIEW
    return None


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def tool_view(tool: ToolRecord, policies, overrides, *, role: str | None) -> dict:
    rows = _org_rows(policies, tool.org_id)
    row = rows.get(_policy_key(tool, rows))
    keys = {tool.id, tool.name}
    task_overrides = {
        item.scope_id: item.permission.value
        for item in policies.list_policies(tool.org_id)
        if item.scope is PolicyScope.TASK and item.tool_id in keys
    }
    for task_id, override in overrides.list_for_tool(tool):
        task_overrides.setdefault(task_id, override.permission.value)
    return {
        "id": tool.id,
        "name": tool.name,
        "kind": tool.kind.value,
        "permission": org_permission(tool, policies).value,
        "default_permission": tool.default_permission.value,
        "required_permissions": list(tool.required_permissions),
        "task_overrides": [{"task_id": k, "permission": v} for k, v in sorted(task_overrides.items())],
        "set_by": row.set_by if row else None,
        "set_at": _iso(row.set_at) if row else None,
        "reason": row.reason if row else "",
        "reviewed_by": row.reviewed_by if row else None,
        "reviewed_at": _iso(row.reviewed_at) if row else None,
        "options": [
            {"value": value.value, "disabled_reason": _disabled_reason(tool, value, row, role)}
            for value in ToolPermission
        ],
    }


def list_tool_views(registry, policies, overrides, org_id: str, *, role: str | None) -> list[dict]:
    tools = sorted(registry.list_tools(org_id), key=lambda t: (t.kind.value, t.name, t.id))
    return [tool_view(tool, policies, overrides, role=role) for tool in tools]


def _tool(registry, org_id: str, tool_id: str) -> ToolRecord:
    tool = next((t for t in registry.list_tools(org_id) if t.id == tool_id), None)
    if tool is None:
        raise ToolChangeRefused("Tool not found.", "not_found")
    return tool


def set_tool_permission(
    registry, policies, overrides, store, org_id: str, tool_id: str, permission: str, *,
    actor_id: str, role: str | None, confirm_name: str = "", reason: str = "",
) -> dict:
    _require_admin(role)
    tool = _tool(registry, org_id, tool_id)
    try:
        value = coerce_permission(permission)
    except ValueError:
        raise ToolChangeRefused("Unknown permission.") from None
    rows = _org_rows(policies, org_id)
    key = _policy_key(tool, rows)
    blocked_by = _disabled_reason(tool, value, rows.get(key), role)
    if blocked_by:
        raise ToolChangeRefused(blocked_by)
    reason = (reason or "").strip()
    if value is ToolPermission.ALWAYS_ALLOW:
        if (confirm_name or "").strip() != tool.name:
            raise ToolChangeRefused("Type the tool name to confirm Always allow.")
        if not reason:
            raise ToolChangeRefused("Give a reason for Always allow.")
    before = org_permission(tool, policies)
    registry.set_permission(tool.id, value, org_id=org_id)
    saved = policies.set_policy(org_id, key, value, set_by=actor_id, reason=reason, audit=False)
    changes = tool_permission_change(
        org_id, tool.name, "organization", None, before.value, value.value,
        actor_id=actor_id, time=saved.set_at, surface="web",
    )
    if changes:
        insert_audit_events(store, changes)
    return tool_view(_tool(registry, org_id, tool_id), policies, overrides, role=role)


def review_tool(registry, policies, overrides, store, org_id: str, tool_id: str, *,
                actor_id: str, role: str | None) -> dict:
    """Record that an admin reviewed a write action, which Always allow needs."""
    _require_admin(role)
    tool = _tool(registry, org_id, tool_id)
    if tool.kind is not ToolKind.WRITE:
        raise ToolChangeRefused("Only write actions are reviewed.")
    key = _policy_key(tool, _org_rows(policies, org_id))
    policies.ensure_default_policy(org_id, key, tool.permission)
    before = _org_rows(policies, org_id)[key].reviewed_by
    policies.mark_reviewed(org_id, key, actor_id, datetime.now(timezone.utc))
    record_tool_permissions_updated(
        store, org_id, actor_id, [{"field": "reviewed_by", "from": before, "to": actor_id}], tool=tool.name,
    )
    return tool_view(tool, policies, overrides, role=role)


def blocked_read_tools(
    registry, policies, org_id: str, *, task_id: str | None = None,
    override_task_id: str | None = None, override_lookup=None,
) -> list[str]:
    """Names of the built-in read tools the next agent turn must not get (REQ-GOV-020)."""
    blocked = []
    for read in AGENT_READ_TOOLS:
        scoped = builtin_connection_id(read.connection_id, org_id)
        tool = registry.find_by_name(org_id, scoped, read.name)
        if tool is None and scoped != read.connection_id:
            tool = registry.find_by_name(org_id, read.connection_id, read.name)
        if tool is None:
            continue
        override = override_lookup(tool, override_task_id) if override_lookup and override_task_id else None
        if (
            tool.permission is ToolPermission.BLOCKED
            or effective_permission(tool, task_id, org_id, policies=policies) is ToolPermission.BLOCKED
            or (override is not None and override.permission is ToolPermission.BLOCKED)
        ):
            blocked.append(read.name)
    return blocked
