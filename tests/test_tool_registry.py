"""Unit tests for M02-01 and M03-01: tool registration, classification and permissions."""

import json
import uuid
from unittest.mock import MagicMock

import pytest
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, proposals
from conftest import ROOT

from tools.registry import (
    AGENT_READ_TOOLS,
    DEMO_CONNECTION_IDS,
    DEMO_FIX_TOOLS,
    ClassifiedBy,
    InMemoryToolRegistry,
    ToolBlockedError,
    ToolKind,
    ToolPermission,
    ToolSpec,
    seed_builtin_tools,
    seed_demo_tools,
)

ORG = DEFAULT_ORG_ID

EXPECTED_FIX_ACTION_NAMES = {
    "rebuild_price_cache",
    "lower_sync_rate",
    "restart_worker_pool",
    "disable_flag",
    "restart_consumer",
    "reload_signing_key",
}


def conn_id() -> str:
    return str(uuid.uuid4())


def tool_dict(name: str, kind=None, connection_id: str | None = None) -> dict:
    return {
        "org_id": ORG,
        "connection_id": connection_id or conn_id(),
        "name": name,
        "kind": kind,
    }


def test_read_and_write_registration_defaults():
    registry = InMemoryToolRegistry()
    read_tool = registry.register(tool_dict("query_logs", "read"))
    write_tool = registry.register(tool_dict("restart_service", "write"))

    assert read_tool.kind is ToolKind.READ
    assert read_tool.permission is ToolPermission.ALWAYS_ALLOW
    assert write_tool.kind is ToolKind.WRITE
    assert write_tool.permission is ToolPermission.NEEDS_APPROVAL
    assert read_tool.org_id == ORG
    assert write_tool.org_id == ORG


def test_missing_or_unknown_kind_is_stored_as_write_with_needs_approval():
    registry = InMemoryToolRegistry()
    missing = registry.register(tool_dict("no_kind"))
    unknown = registry.register(tool_dict("unknown_kind", "not-a-kind"))

    for row in (missing, unknown):
        assert row.kind is ToolKind.WRITE
        assert row.permission is ToolPermission.NEEDS_APPROVAL


def test_enums_have_exactly_the_specified_values_and_permission_is_strict():
    assert {item.value for item in ToolKind} == {"read", "write"}
    assert {item.value for item in ToolPermission} == {"blocked", "needs_approval", "always_allow"}
    assert {item.value for item in ClassifiedBy} == {"plugin", "admin", "mcp_hint", "default"}

    with pytest.raises(ValueError):
        ToolPermission("ask-first")


def test_reregistration_preserves_an_admin_permission_change():
    registry = InMemoryToolRegistry()
    spec = tool_dict("restart_worker_pool", "write")
    row = registry.register(spec)
    assert row.permission is ToolPermission.NEEDS_APPROVAL

    updated = registry.set_permission(row.id, "always_allow")
    assert updated.permission is ToolPermission.ALWAYS_ALLOW

    again = registry.register(spec)
    assert again.id == row.id
    assert again.permission is ToolPermission.ALWAYS_ALLOW


def test_explicit_classification_moves_defaults_but_preserves_an_override():
    registry = InMemoryToolRegistry()
    spec = tool_dict("mutable_tool")

    row = registry.register(spec)
    assert row.kind is ToolKind.WRITE
    assert row.permission is ToolPermission.NEEDS_APPROVAL

    row = registry.classify(spec, "read")
    assert row.kind is ToolKind.READ
    assert row.permission is ToolPermission.ALWAYS_ALLOW

    row = registry.classify(spec, "write")
    assert row.kind is ToolKind.WRITE
    assert row.permission is ToolPermission.NEEDS_APPROVAL

    registry.set_permission(row.id, "blocked")
    row = registry.classify(spec, "read")
    assert row.kind is ToolKind.READ
    assert row.permission is ToolPermission.BLOCKED


def test_unknown_tool_and_blocked_tool_cannot_be_requested():
    registry = InMemoryToolRegistry()
    assert registry.permission_for(str(uuid.uuid4()), org_id=ORG) is ToolPermission.BLOCKED
    with pytest.raises(ToolBlockedError):
        registry.request_action(str(uuid.uuid4()), org_id=ORG)

    row = registry.register(tool_dict("dangerous_write", "write"))
    registry.set_permission(row.id, ToolPermission.BLOCKED)
    assert registry.permission_for(row.id, org_id=ORG) is ToolPermission.BLOCKED
    with pytest.raises(ToolBlockedError):
        registry.request_action(row.id, org_id=ORG)


def test_blocked_refusal_happens_before_any_proposal_row_is_written():
    store = MemoryStore()
    registry = InMemoryToolRegistry()
    seed_demo_tools(registry, ORG)
    flow = Flow(
        MagicMock(),
        "UBOT",
        "BBOT",
        EventLog("/tmp/unused-events.jsonl", store=store),
        store=store,
        tool_registry=registry,
    )
    row = registry.find_by_name(
        ORG,
        DEMO_CONNECTION_IDS["orders-sync"],
        "rebuild_price_cache",
    )
    registry.set_permission(row.id, "blocked")

    with pytest.raises(ToolBlockedError):
        flow._request_action_for_plan({"action": "rebuild_price_cache", "service": "orders-sync"})

    assert proposals.list_proposals(store, ORG) == []


def test_non_blocked_request_passes_and_demo_tools_are_registered_as_writes():
    registry = InMemoryToolRegistry()
    rows = seed_demo_tools(registry, ORG)

    assert len(rows) == len(DEMO_FIX_TOOLS) == 6
    assert {tool.name for tool in DEMO_FIX_TOOLS} == EXPECTED_FIX_ACTION_NAMES
    assert {row.name for row in rows} == EXPECTED_FIX_ACTION_NAMES
    for row in rows:
        assert row.org_id == ORG
        assert row.kind is ToolKind.WRITE
        assert row.permission is ToolPermission.NEEDS_APPROVAL
        assert registry.request_action(row.id, org_id=ORG) is ToolPermission.NEEDS_APPROVAL
        assert row.input_schema_sha256 and len(row.input_schema_sha256) == 64


def test_registration_requires_org_connection_and_name():
    registry = InMemoryToolRegistry()
    for missing in ("org_id", "connection_id", "name"):
        spec = tool_dict("some_tool", "write")
        spec[missing] = ""
        with pytest.raises(ValueError):
            registry.register(spec)


def test_migration_creates_tools_table_with_constraints():
    sql = (ROOT / "db" / "migrations" / "0201_tool_registry.sql").read_text(encoding="utf-8")
    compact = " ".join(sql.lower().split())

    assert "create table if not exists tools" in compact
    assert "id uuid primary key" in compact
    assert "org_id uuid not null references orgs(id)" in compact
    assert "connection_id uuid not null" in compact
    assert "check (kind in ('read', 'write'))" in compact
    assert "check (permission in ('blocked', 'needs_approval', 'always_allow'))" in compact
    assert "check (classified_by in ('plugin', 'admin', 'mcp_hint', 'default'))" in compact
    assert "unique (org_id, connection_id, name)" in compact


def test_builtin_read_tools_are_reads_that_are_always_allowed():
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG)
    reads = registry.list_tools(ORG, kind="read")

    assert {row.name for row in reads} == {"cinipal-logs", "cinipal-metrics", "cinipal-knowledge", "kb-read"}
    for row in reads:
        assert row.org_id == ORG
        assert row.default_permission is ToolPermission.ALWAYS_ALLOW
        assert row.permission is ToolPermission.ALWAYS_ALLOW


def test_seeding_twice_adds_no_rows_and_keeps_created_at():
    registry = InMemoryToolRegistry()
    first = {row.id: row.created_at for row in seed_builtin_tools(registry, ORG)}
    second = {row.id: row.created_at for row in seed_builtin_tools(registry, ORG)}
    assert first == second
    assert len(first) == len(DEMO_FIX_TOOLS) + len(AGENT_READ_TOOLS)


def test_a_registration_cannot_set_a_looser_permission():
    registry = InMemoryToolRegistry()
    row = registry.register({
        **tool_dict("new_write", "write"),
        "permission": "always_allow",
        "default_permission": "always_allow",
    })
    assert row.default_permission is ToolPermission.NEEDS_APPROVAL
    assert row.permission is ToolPermission.NEEDS_APPROVAL
    with pytest.raises(TypeError):
        ToolSpec(org_id=ORG, connection_id=conn_id(), name="x", default_permission="always_allow")


def test_unregistered_name_is_blocked():
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG)
    orders = DEMO_CONNECTION_IDS["orders-sync"]
    other_org = str(uuid.uuid4())

    assert registry.permission_for_name(ORG, orders, "rebuild_price_cache") is ToolPermission.NEEDS_APPROVAL
    assert registry.permission_for_name(ORG, orders, "drop_database") is ToolPermission.BLOCKED
    assert registry.permission_for_name(ORG, conn_id(), "rebuild_price_cache") is ToolPermission.BLOCKED
    assert registry.permission_for_name(other_org, orders, "rebuild_price_cache") is ToolPermission.BLOCKED


@pytest.mark.parametrize(("extra", "kind"), [
    ({"is_mcp": True}, ToolKind.WRITE),
    ({"is_mcp": True, "kind": "read"}, ToolKind.WRITE),
    ({"is_mcp": True, "kind": "read", "mcp_confirmed_read_only": False}, ToolKind.WRITE),
    ({"is_mcp": True, "kind": "read", "mcp_confirmed_read_only": "false"}, ToolKind.WRITE),
    ({"classified_by": "mcp_hint", "kind": "read"}, ToolKind.WRITE),
    ({"is_mcp": True, "kind": "write", "mcp_confirmed_read_only": True}, ToolKind.WRITE),
    ({"is_mcp": True, "mcp_confirmed_read_only": True}, ToolKind.READ),
    ({"is_mcp": True, "kind": "read", "mcp_confirmed_read_only": True}, ToolKind.READ),
    ({"mcp_confirmed_read_only": True}, ToolKind.WRITE),
])
def test_mcp_tool_is_a_write_unless_confirmed_read_only(extra, kind):
    fields = {**tool_dict("mcp_tool"), **extra}
    row = InMemoryToolRegistry().register(fields)
    assert row.kind is kind
    assert row.permission is row.default_permission
    assert ToolSpec(**fields).default_permission is row.default_permission


def test_classify_cannot_make_an_unconfirmed_mcp_tool_a_read():
    row = InMemoryToolRegistry().classify({**tool_dict("mcp_tool"), "is_mcp": True}, "read")
    assert row.kind is ToolKind.WRITE
    assert row.permission is ToolPermission.NEEDS_APPROVAL


def test_mcp_tool_that_loses_its_confirmation_needs_approval_again():
    registry = InMemoryToolRegistry()
    spec = {**tool_dict("mcp_tool"), "is_mcp": True}
    assert registry.register({**spec, "mcp_confirmed_read_only": True}).permission is ToolPermission.ALWAYS_ALLOW
    assert registry.register(spec).permission is ToolPermission.NEEDS_APPROVAL


def test_list_write_actions_reports_default_policy_and_approval_requirement():
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG)
    registry.register({**tool_dict("other_org_write", "write"), "org_id": str(uuid.uuid4())})

    actions = registry.list_write_actions(ORG)
    assert {a["name"] for a in actions} == EXPECTED_FIX_ACTION_NAMES
    for action in actions:
        assert action["org_id"] == ORG
        assert action["default_permission"] == "needs_approval"
        assert action["approval_required"] is True
    assert json.loads(json.dumps(actions)) == actions

    by_name = {a["name"]: a["tool_id"] for a in actions}
    registry.set_permission(by_name["disable_flag"], "always_allow")
    registry.set_permission(by_name["restart_consumer"], "blocked")
    after = {a["name"]: a for a in registry.list_write_actions(ORG)}
    for name, permission in (("disable_flag", "always_allow"), ("restart_consumer", "blocked")):
        assert after[name]["default_permission"] == "needs_approval"
        assert after[name]["permission"] == permission
        assert after[name]["approval_required"] is False

    with pytest.raises(ValueError):
        registry.list_write_actions("")


def test_migration_0301_derives_the_default_permission_from_kind():
    sql = (ROOT / "db" / "migrations" / "0301_tool_default_permission.sql").read_text(encoding="utf-8")
    compact = " ".join(sql.lower().split())
    assert "default_permission text not null generated always as" in compact
    assert "case kind when 'read' then 'always_allow' else 'needs_approval' end" in compact
    assert "created_at timestamptz" in compact
