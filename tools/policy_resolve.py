"""Task overrides and the M02 organization-level tool permission."""

from collections.abc import Callable
from dataclasses import dataclass

from tools.registry import ToolPermission, ToolRecord

_RESTRICTIVENESS = {
    ToolPermission.BLOCKED: 0,
    ToolPermission.NEEDS_APPROVAL: 1,
    ToolPermission.ALWAYS_ALLOW: 2,
}


@dataclass(frozen=True)
class TaskOverride:
    permission: ToolPermission
    set_by: str
    set_by_role: str


def effective_permission(
    tool: ToolRecord,
    task_id: str | None,
    *,
    lookup: Callable[[ToolRecord, str], TaskOverride | None] | None = None,
) -> tuple[ToolPermission, str]:
    override = lookup(tool, task_id) if lookup is not None and task_id else None
    if override is not None and can_set_override(tool.permission, override.permission, override.set_by_role):
        return override.permission, "task_override"
    return tool.permission, "org_default"


def can_set_override(inherited: ToolPermission, permission: ToolPermission, role: str) -> bool:
    return role == "admin" or (
        role == "member" and _RESTRICTIVENESS[permission] <= _RESTRICTIVENESS[inherited]
    )
