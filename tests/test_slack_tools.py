"""M03-10: `/cinipal tools` lists only the write tools that are switched on (REQ-SLK-017)."""

from types import SimpleNamespace

from app.flow import Flow
from app.policy import InMemoryPolicyStore, seed_default_policies
from app.store import DEFAULT_ORG_ID as ORG
from tools.registry import InMemoryToolRegistry, ToolPermission, seed_builtin_tools


def listing(registry, policies):
    flow = SimpleNamespace(
        actor_client=None, org_id=ORG, tool_registry=registry, policy_store=policies,
        connection_store=None, _has_write_credential=None,
    )
    flow._respond_tool_list = lambda command, respond: Flow._respond_tool_list(flow, command, respond)
    replies = []
    Flow.on_slash_command(flow, {"text": "tools"}, lambda **reply: replies.append(reply))
    assert replies[0]["response_type"] == "ephemeral"
    return replies[0]["text"]


def test_lists_only_enabled_write_tools():
    registry, policies = InMemoryToolRegistry(), InMemoryPolicyStore()
    seed_builtin_tools(registry, ORG)
    seed_default_policies(policies, ORG, registry=registry)
    flag = next(t for t in registry.list_tools(ORG) if t.name == "disable_flag")
    registry.set_permission(flag.id, ToolPermission.BLOCKED, org_id=ORG)

    text = listing(registry, policies)
    assert "`restart_consumer`: Needs approval" in text
    assert "disable_flag" not in text
    assert "cinipal-logs" not in text


def test_no_enabled_tools():
    assert "No write tools are switched on." in listing(InMemoryToolRegistry(), InMemoryPolicyStore())
