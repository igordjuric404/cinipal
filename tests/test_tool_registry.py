"""Unit tests for M02-01: tool registration, classification defaults and permissions."""

import uuid
from unittest.mock import MagicMock

import pytest
from app.eventlog import EventLog
from app.flow import Flow
from app.store import DEFAULT_ORG_ID, MemoryStore, proposals
from conftest import ROOT

from tools.registry import (
    DEMO_CONNECTION_IDS,
    DEMO_FIX_TOOLS,
    ClassifiedBy,
    InMemoryToolRegistry,
    ToolBlockedError,
    ToolKind,
    ToolPermission,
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
