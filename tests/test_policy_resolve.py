from itertools import product

import pytest

from tools.policy_resolve import TaskOverride, can_set_override, effective_permission
from tools.registry import DEFAULT_ORG_ID, InMemoryToolRegistry, ToolPermission

BLOCKED, NEEDS_APPROVAL, ALWAYS_ALLOW = ToolPermission
ORDER = (BLOCKED, NEEDS_APPROVAL, ALWAYS_ALLOW)


def _tool(permission):
    registry = InMemoryToolRegistry()
    tool = registry.register({
        "org_id": DEFAULT_ORG_ID, "name": "inspect", "kind": "read",
        "connection_id": "11111111-1111-4111-8111-111111111111",
    })
    return registry.set_permission(tool.id, permission)


@pytest.mark.parametrize("inherited,overridden", product(ORDER, ORDER))
def test_task_precedence_and_ordering(inherited, overridden):
    tool = _tool(inherited)
    override = TaskOverride(overridden, "actor", "admin")
    assert effective_permission(tool, "C_TASK", lookup=lambda row, task: {
        (tool.id, "C_TASK"): override,
    }.get((row.id, task))) == (overridden, "task_override")
    assert can_set_override(inherited, overridden, "admin")
    assert can_set_override(inherited, overridden, "member") == (ORDER.index(overridden) <= ORDER.index(inherited))


@pytest.mark.parametrize("inherited", ORDER)
def test_org_default_without_matching_override(inherited):
    tool = _tool(inherited)
    assert effective_permission(tool, None) == (inherited, "org_default")
    assert effective_permission(tool, "C_OTHER", lookup=lambda row, task: None) == (inherited, "org_default")


def test_member_override_does_not_loosen_a_newly_tightened_org_default():
    tool = _tool(BLOCKED)
    override = TaskOverride(NEEDS_APPROVAL, "actor", "member")
    assert effective_permission(tool, "C_TASK", lookup=lambda row, task: override) == (BLOCKED, "org_default")


def test_unknown_role_cannot_set_override():
    assert not can_set_override(ALWAYS_ALLOW, BLOCKED, "viewer")
