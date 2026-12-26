"""Tests for MCP tool classification, schema-change reset, and admin override (M02-13)."""

from pathlib import Path

import pytest

from tests.test_mcp_client import ORG, setup, stub_server
from tools.classify import WRITE_VERBS, classify_mcp, has_destructive_hint, mcp_tool_spec
from tools.registry import (
    ClassifiedBy,
    DestructiveToolError,
    InMemoryToolRegistry,
    ToolKind,
    ToolPermission,
    schema_sha256,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("tool", "expected_kind"),
    [
        # Confirmed read-only: readOnlyHint=True, no destructiveHint, no write verbs.
        (
            {
                "name": "get_pod",
                "description": "Read pod status and logs.",
                "annotations": {"readOnlyHint": True},
            },
            ToolKind.READ,
        ),
        (
            {
                "name": "list_namespaces",
                "description": "List all namespaces.",
                "annotations": {"readOnlyHint": True, "destructiveHint": False},
            },
            ToolKind.READ,
        ),
        # Token boundary checks: substrings of write verbs must not trigger a false downgrade.
        (
            {
                "name": "get_offset_settings",
                "description": "Read input for closed and merged items sorted by updated time.",
                "annotations": {"readOnlyHint": True},
            },
            ToolKind.READ,
        ),
        # Missing annotations or missing/false/non-bool readOnlyHint -> write.
        ({"name": "get_pod"}, ToolKind.WRITE),
        ({"name": "get_pod", "annotations": None}, ToolKind.WRITE),
        ({"name": "get_pod", "annotations": {}}, ToolKind.WRITE),
        (
            {"name": "get_pod", "description": "Read only fetch.", "annotations": {"readOnlyHint": False}},
            ToolKind.WRITE,
        ),
        (
            {"name": "get_pod", "annotations": {"readOnlyHint": "true"}},
            ToolKind.WRITE,
        ),
        (
            {"name": "get_pod", "annotations": {"readOnlyHint": 1}},
            ToolKind.WRITE,
        ),
        # Conflicting or invalid destructiveHint -> write.
        (
            {
                "name": "get_pod",
                "annotations": {"readOnlyHint": True, "destructiveHint": True},
            },
            ToolKind.WRITE,
        ),
        (
            {
                "name": "get_pod",
                "annotations": {"readOnlyHint": True, "destructiveHint": "false"},
            },
            ToolKind.WRITE,
        ),
        # Read-only hint with a write verb in name or description -> downgraded to write.
        (
            {
                "name": "delete_pod",
                "annotations": {"readOnlyHint": True},
            },
            ToolKind.WRITE,
        ),
        (
            {
                "name": "podDelete",
                "annotations": {"readOnlyHint": True},
            },
            ToolKind.WRITE,
        ),
        (
            {
                "name": "inspect_pod",
                "description": "Restart the pod if it appears unhealthy.",
                "annotations": {"readOnlyHint": True},
            },
            ToolKind.WRITE,
        ),
        # Name/description never upgrades an unconfirmed tool to read.
        (
            {
                "name": "read_only_fetch",
                "description": "Strictly read-only query.",
                "annotations": {"destructiveHint": False},
            },
            ToolKind.WRITE,
        ),
    ],
)
def test_classify_mcp_hint_combinations(tool, expected_kind):
    kind, reason = classify_mcp(tool)
    assert kind is expected_kind
    assert isinstance(reason, str) and reason


@pytest.mark.parametrize("verb", sorted(WRITE_VERBS))
def test_every_write_verb_downgrades_name_and_description(verb):
    by_name = {
        "name": f"service_{verb}_item",
        "description": "Inspect service item.",
        "annotations": {"readOnlyHint": True},
    }
    kind, reason = classify_mcp(by_name)
    assert kind is ToolKind.WRITE
    assert verb in reason

    by_desc = {
        "name": "inspect_item",
        "description": f"Will {verb} the target item.",
        "annotations": {"readOnlyHint": True},
    }
    kind, reason = classify_mcp(by_desc)
    assert kind is ToolKind.WRITE
    assert verb in reason


def test_first_sight_registration_through_stub_mcp_server():
    tools = [
        {
            "name": "get_pod",
            "description": "Fetch pod status",
            "inputSchema": {"type": "object", "properties": {"pod": {"type": "string"}}},
            "annotations": {"readOnlyHint": True},
        },
        {
            "name": "restart_pod",
            "description": "Restart a pod",
            "inputSchema": {"type": "object", "properties": {"pod": {"type": "string"}}},
            "annotations": {"readOnlyHint": True},
        },
        {
            "name": "echo",
            "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}}},
        },
        {
            "name": "drop_table",
            "inputSchema": {"type": "object", "properties": {"table": {"type": "string"}}},
            "annotations": {"readOnlyHint": False, "destructiveHint": True},
        },
    ]
    with stub_server(tools=tools) as (url, _state):
        _connections, registry, sync, _clock, connection_id = setup(url)
        sync.run_due()

    get_pod = registry.find_by_name(ORG, connection_id, "get_pod")
    assert get_pod.kind is ToolKind.READ
    assert get_pod.permission is ToolPermission.ALWAYS_ALLOW
    assert get_pod.classified_by is ClassifiedBy.MCP_HINT
    assert get_pod.destructive_hint is False

    restart_pod = registry.find_by_name(ORG, connection_id, "restart_pod")
    assert restart_pod.kind is ToolKind.WRITE
    assert restart_pod.permission is ToolPermission.NEEDS_APPROVAL
    assert restart_pod.classified_by is ClassifiedBy.MCP_HINT

    echo = registry.find_by_name(ORG, connection_id, "echo")
    assert echo.kind is ToolKind.WRITE
    assert echo.permission is ToolPermission.NEEDS_APPROVAL
    assert echo.classified_by is ClassifiedBy.MCP_HINT

    drop_table = registry.find_by_name(ORG, connection_id, "drop_table")
    assert drop_table.kind is ToolKind.WRITE
    assert drop_table.permission is ToolPermission.NEEDS_APPROVAL
    assert drop_table.classified_by is ClassifiedBy.MCP_HINT
    assert drop_table.destructive_hint is True


def test_changed_input_schema_resets_permission_to_needs_approval():
    schema_v1 = {"type": "object", "properties": {"pod": {"type": "string"}}}
    schema_v2 = {
        "type": "object",
        "properties": {"pod": {"type": "string"}, "force": {"type": "boolean"}},
    }
    tools = [
        {
            "name": "get_pod",
            "inputSchema": schema_v1,
            "annotations": {"readOnlyHint": True},
        },
        {
            "name": "scale_deploy",
            "inputSchema": schema_v1,
        },
        {
            "name": "blocked_tool",
            "inputSchema": schema_v1,
        },
    ]
    with stub_server(tools=tools) as (url, state):
        _connections, registry, sync, clock, connection_id = setup(url)
        sync.run_due()

        # Admin allows scale_deploy and blocks blocked_tool.
        scale = registry.find_by_name(ORG, connection_id, "scale_deploy")
        registry.set_permission(scale.id, ToolPermission.ALWAYS_ALLOW, org_id=ORG)
        blocked = registry.find_by_name(ORG, connection_id, "blocked_tool")
        registry.set_permission(blocked.id, ToolPermission.BLOCKED, org_id=ORG)
        assert registry.find_by_name(ORG, connection_id, "get_pod").permission is ToolPermission.ALWAYS_ALLOW

        # Update inputSchema for all three tools and refresh.
        state["tools"] = [{**t, "inputSchema": schema_v2} for t in tools]
        clock.now = 600
        sync.run_due()

        get_pod = registry.find_by_name(ORG, connection_id, "get_pod")
        assert get_pod.input_schema_sha256 == schema_sha256(schema_v2)
        assert get_pod.permission is ToolPermission.NEEDS_APPROVAL
        assert get_pod.classified_by is ClassifiedBy.MCP_HINT

        scale = registry.find_by_name(ORG, connection_id, "scale_deploy")
        assert scale.input_schema_sha256 == schema_sha256(schema_v2)
        assert scale.permission is ToolPermission.NEEDS_APPROVAL
        assert scale.classified_by is ClassifiedBy.MCP_HINT

        # A blocked tool is never loosened by a schema change.
        blocked = registry.find_by_name(ORG, connection_id, "blocked_tool")
        assert blocked.input_schema_sha256 == schema_sha256(schema_v2)
        assert blocked.permission is ToolPermission.BLOCKED

        # A subsequent refresh with the unchanged v2 schema keeps needs_approval until an admin acts.
        clock.now = 1200
        sync.run_due()
        assert registry.find_by_name(ORG, connection_id, "get_pod").permission is ToolPermission.NEEDS_APPROVAL

        # Once an admin restores always_allow, unchanged refreshes preserve it.
        registry.set_permission(get_pod.id, ToolPermission.ALWAYS_ALLOW, org_id=ORG)
        clock.now = 1800
        sync.run_due()
        assert registry.find_by_name(ORG, connection_id, "get_pod").permission is ToolPermission.ALWAYS_ALLOW


def test_admin_can_override_non_destructive_tool_but_not_destructive_hint():
    registry = InMemoryToolRegistry()
    conn_id = "11111111-1111-4111-8111-111111111111"

    safe_write = registry.register(
        mcp_tool_spec(
            ORG,
            conn_id,
            {
                "name": "custom_query",
                "description": "No annotations yet",
                "inputSchema": {"type": "object"},
            },
        )
    )
    assert safe_write.kind is ToolKind.WRITE
    assert safe_write.classified_by is ClassifiedBy.MCP_HINT
    assert safe_write.destructive_hint is False

    overridden = registry.override_classification(safe_write.id, ToolKind.READ, org_id=ORG)
    assert overridden.kind is ToolKind.READ
    assert overridden.classified_by is ClassifiedBy.ADMIN
    assert overridden.permission is ToolPermission.ALWAYS_ALLOW

    destructive = registry.register(
        mcp_tool_spec(
            ORG,
            conn_id,
            {
                "name": "purge_cluster",
                "inputSchema": {"type": "object"},
                "annotations": {"readOnlyHint": True, "destructiveHint": True},
            },
        )
    )
    assert has_destructive_hint({"annotations": {"destructiveHint": True}}) is True
    assert destructive.kind is ToolKind.WRITE
    assert destructive.destructive_hint is True

    with pytest.raises(DestructiveToolError):
        registry.override_classification(destructive.id, ToolKind.READ, org_id=ORG)

    stored = registry.get(destructive.id, org_id=ORG)
    assert stored.kind is ToolKind.WRITE
    assert stored.classified_by is ClassifiedBy.MCP_HINT
    assert stored.permission is ToolPermission.NEEDS_APPROVAL

    # Admin can still explicitly classify a destructive tool as write.
    marked_write = registry.override_classification(destructive.id, ToolKind.WRITE, org_id=ORG)
    assert marked_write.kind is ToolKind.WRITE
    assert marked_write.classified_by is ClassifiedBy.ADMIN


def test_migration_0213_adds_destructive_hint_and_check_constraint():
    sql = (ROOT / "db" / "migrations" / "0213_mcp_tool_classification.sql").read_text(encoding="utf-8")
    compact = " ".join(sql.lower().split())
    assert "add column if not exists destructive_hint boolean not null default false" in compact
    assert "check (not (destructive_hint and kind = 'read'))" in compact
