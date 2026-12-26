"""Unit tests for M03-02: policy table, effective permission, org isolation, and Worker hook."""

from datetime import datetime, timezone
import uuid
from unittest.mock import MagicMock

import pytest
from app import messages as M
from app import policy
from app.eventlog import EventLog
from app.flow import Flow
from app.policy import (
    InMemoryPolicyStore,
    PolicyRecord,
    PolicyScope,
    PolicyValidationError,
    allows,
    effective_permission,
    seed_default_policies,
    validate_permission,
)
from app.store import DEFAULT_ORG_ID, MemoryStore, investigations, proposals
from conftest import ROOT, enable_fix_writes
from tools.registry import (
    DEMO_FIX_TOOLS,
    InMemoryToolRegistry,
    ToolBlockedError,
    ToolKind,
    ToolPermission,
    seed_builtin_tools,
)

ORG_A = DEFAULT_ORG_ID
ORG_B = "00000000-0000-4000-8000-000000000002"

EXPECTED_FIX_ACTIONS = {
    "rebuild_price_cache",
    "lower_sync_rate",
    "restart_worker_pool",
    "disable_flag",
    "restart_consumer",
    "reload_signing_key",
}


def _policy_row(
    org_id: str,
    tool_id: str,
    permission: str,
    *,
    scope: str = "org",
    scope_id: str | None = None,
) -> dict:
    return {
        "org_id": org_id,
        "tool_id": tool_id,
        "scope": scope,
        "scope_id": scope_id,
        "permission": permission,
    }


def test_effective_permission_precedence_task_then_org_then_tool_default():
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG_A)
    write_tool = registry.register({
        "org_id": ORG_A,
        "connection_id": str(uuid.uuid4()),
        "name": "scale_deployment",
        "kind": "write",
    })
    read_tool = registry.register({
        "org_id": ORG_A,
        "connection_id": str(uuid.uuid4()),
        "name": "describe_pod",
        "kind": "read",
    })

    # Branch 3: no rows -> M03-01 tool default (read=always_allow, write=needs_approval).
    assert effective_permission(read_tool, None, ORG_A, policies=[]) is ToolPermission.ALWAYS_ALLOW
    assert effective_permission(write_tool, None, ORG_A, policies=[]) is ToolPermission.NEEDS_APPROVAL
    assert effective_permission(write_tool.id, "task-1", ORG_A, policies=[], registry=registry) is (
        ToolPermission.NEEDS_APPROVAL
    )

    # Branch 2: org row overrides tool default.
    org_rows = [_policy_row(ORG_A, write_tool.id, "blocked", scope="org")]
    assert effective_permission(write_tool, None, ORG_A, policies=org_rows) is ToolPermission.BLOCKED
    assert effective_permission(write_tool, "task-1", ORG_A, policies=org_rows) is ToolPermission.BLOCKED

    # Branch 1: task row overrides org row (and only for that task_id).
    both_rows = [
        _policy_row(ORG_A, write_tool.id, "blocked", scope="org"),
        _policy_row(ORG_A, write_tool.id, "always_allow", scope="task", scope_id="task-1"),
    ]
    assert effective_permission(write_tool, "task-1", ORG_A, policies=both_rows) is ToolPermission.ALWAYS_ALLOW
    assert effective_permission(write_tool, "task-2", ORG_A, policies=both_rows) is ToolPermission.BLOCKED
    assert effective_permission(write_tool, None, ORG_A, policies=both_rows) is ToolPermission.BLOCKED

    # Task override without org row also overrides tool default.
    task_only = [_policy_row(ORG_A, read_tool.id, "needs_approval", scope="task", scope_id="task-9")]
    assert effective_permission(read_tool, "task-9", ORG_A, policies=task_only) is ToolPermission.NEEDS_APPROVAL
    assert effective_permission(read_tool, None, ORG_A, policies=task_only) is ToolPermission.ALWAYS_ALLOW


def test_unknown_tool_resolves_to_blocked_even_with_stray_policy_rows():
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG_A)
    stray = [_policy_row(ORG_A, "drop_database", "always_allow", scope="org")]

    assert effective_permission("drop_database", None, ORG_A, policies=stray) is ToolPermission.BLOCKED
    assert effective_permission("drop_database", None, ORG_A, policies=stray, registry=registry) is (
        ToolPermission.BLOCKED
    )
    assert effective_permission(str(uuid.uuid4()), "task-1", ORG_A, policies=stray, registry=registry) is (
        ToolPermission.BLOCKED
    )
    assert effective_permission(None, None, ORG_A, policies=stray) is ToolPermission.BLOCKED
    assert effective_permission("", None, ORG_A, policies=stray) is ToolPermission.BLOCKED

    # A ToolRecord belonging to ORG_B is unknown in ORG_A.
    other_tool = registry.register({
        "org_id": ORG_B,
        "connection_id": str(uuid.uuid4()),
        "name": "other_org_tool",
        "kind": "read",
    })
    assert effective_permission(other_tool, None, ORG_A, policies=[]) is ToolPermission.BLOCKED


def test_six_fix_actions_default_to_needs_approval_and_have_policy_field():
    assert set(M.FIX_ACTIONS) == EXPECTED_FIX_ACTIONS
    assert len(DEMO_FIX_TOOLS) == 6
    for action_name, spec in M.FIX_ACTIONS.items():
        assert spec["policy"] == "needs_approval"
        assert effective_permission(action_name, None, ORG_A) is ToolPermission.NEEDS_APPROVAL

    store = InMemoryPolicyStore()
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG_A)
    seeded = seed_default_policies(store, ORG_A, registry=registry)

    assert len(seeded) == 6
    assert {r.tool_id for r in seeded} == EXPECTED_FIX_ACTIONS
    for row in seeded:
        assert row.org_id == ORG_A
        assert row.scope is PolicyScope.ORG
        assert row.scope_id is None
        assert row.permission is ToolPermission.NEEDS_APPROVAL
        assert store.effective_permission(row.tool_id, None, ORG_A, registry=registry) is (
            ToolPermission.NEEDS_APPROVAL
        )

    # Re-seeding does not overwrite an admin override.
    store.set_policy(ORG_A, "disable_flag", "blocked", set_by="admin-1", reason="freeze flags")
    seed_default_policies(store, ORG_A, registry=registry)
    assert store.effective_permission("disable_flag", None, ORG_A, registry=registry) is ToolPermission.BLOCKED


def test_seed_default_policies_creates_one_org_row_for_additional_write_tools():
    store = InMemoryPolicyStore()
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG_A)
    extra_write = registry.register({
        "org_id": ORG_A,
        "connection_id": str(uuid.uuid4()),
        "name": "restart_pod",
        "kind": ToolKind.WRITE,
    })

    seed_default_policies(store, ORG_A, registry=registry)
    org_rows = store.list_policies(ORG_A, scope="org")
    assert len(org_rows) == 7
    extra_row = store.get_policy(ORG_A, extra_write.id, scope="org")
    assert extra_row is not None
    assert extra_row.permission is ToolPermission.NEEDS_APPROVAL


@pytest.mark.parametrize(
    "bad_value",
    ["ask_first", "Ask first", "run", "never_run", "never run", "allow", "deny", "", "   ", None, 123],
)
def test_invalid_permission_values_are_rejected(bad_value):
    store = InMemoryPolicyStore()
    with pytest.raises(PolicyValidationError):
        validate_permission(bad_value)
    with pytest.raises(PolicyValidationError):
        store.set_policy(ORG_A, "rebuild_price_cache", bad_value, set_by="admin-1")


def test_invalid_scopes_and_identifiers_are_rejected():
    store = InMemoryPolicyStore()
    with pytest.raises(PolicyValidationError):
        store.set_policy(ORG_A, "rebuild_price_cache", "blocked", scope="team", scope_id="team-1")
    with pytest.raises(PolicyValidationError):
        store.set_policy(ORG_A, "rebuild_price_cache", "blocked", scope="org", scope_id="unexpected")
    with pytest.raises(PolicyValidationError):
        store.set_policy(ORG_A, "rebuild_price_cache", "blocked", scope="task", scope_id=None)
    with pytest.raises(PolicyValidationError):
        store.set_policy(ORG_A, "rebuild_price_cache", "blocked", scope="task", scope_id="   ")
    with pytest.raises(PolicyValidationError):
        store.set_policy("", "rebuild_price_cache", "blocked")
    with pytest.raises(PolicyValidationError):
        store.set_policy(ORG_A, "", "blocked")


def test_policy_change_records_set_by_set_at_and_isolates_orgs():
    store = InMemoryPolicyStore()
    t1 = datetime(2026, 12, 25, 10, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 25, 11, 30, 0, tzinfo=timezone.utc)

    row_a = store.set_policy(
        ORG_A,
        "rebuild_price_cache",
        "always_allow",
        set_by="user-admin-a",
        reason="low-risk cache rebuild",
        set_at=t1,
    )
    row_b = store.set_policy(
        ORG_B,
        "rebuild_price_cache",
        "blocked",
        set_by="user-admin-b",
        reason="disabled in org B",
        set_at=t1,
    )

    assert isinstance(row_a, PolicyRecord)
    assert row_a.set_by == "user-admin-a"
    assert row_a.set_at == t1
    assert row_a.reason == "low-risk cache rebuild"

    # Update ORG_A; ORG_B must remain untouched.
    updated_a = store.set_policy(
        ORG_A,
        "rebuild_price_cache",
        "needs_approval",
        set_by="user-admin-a2",
        reason="require review during peak",
        set_at=t2,
    )
    assert updated_a.id == row_a.id
    assert updated_a.permission is ToolPermission.NEEDS_APPROVAL
    assert updated_a.set_by == "user-admin-a2"
    assert updated_a.set_at == t2

    still_b = store.get_policy(ORG_B, "rebuild_price_cache")
    assert still_b is not None
    assert still_b.id == row_b.id
    assert still_b.permission is ToolPermission.BLOCKED
    assert still_b.set_by == "user-admin-b"
    assert still_b.set_at == t1

    # effective_permission strictly ignores rows from another org.
    mixed_rows = [
        _policy_row(ORG_B, "rebuild_price_cache", "blocked", scope="org"),
        _policy_row(ORG_B, "rebuild_price_cache", "blocked", scope="task", scope_id="task-1"),
    ]
    assert effective_permission("rebuild_price_cache", "task-1", ORG_A, policies=mixed_rows) is (
        ToolPermission.NEEDS_APPROVAL
    )
    assert effective_permission("rebuild_price_cache", "task-1", ORG_B, policies=mixed_rows) is (
        ToolPermission.BLOCKED
    )


def test_worker_allows_enforces_org_policy_and_worker_rules():
    store = InMemoryPolicyStore()
    seed_default_policies(store, ORG_A)

    # Default org policy is needs_approval -> allowed for a worker with no extra restrictions.
    assert allows("worker-triage-1", "rebuild_price_cache", org_id=ORG_A, policies=store) is True
    assert store.allows("worker-triage-1", "rebuild_price_cache", org_id=ORG_A) is True

    # Unknown action is always blocked for workers.
    assert allows("worker-triage-1", "drop_database", org_id=ORG_A, policies=store) is False

    # Org-level blocked applies across the whole org including Worker investigations (INT-062).
    store.set_policy(ORG_A, "disable_flag", "blocked", set_by="admin-1")
    store.set_worker_policy(
        ORG_A,
        "worker-triage-1",
        allowed_actions=["rebuild_price_cache", "disable_flag"],
    )
    assert store.allows("worker-triage-1", "disable_flag", org_id=ORG_A) is False
    assert store.allows("worker-triage-1", "rebuild_price_cache", org_id=ORG_A) is True
    # Action not in worker's allowed_actions is denied (DEP-202).
    assert store.allows("worker-triage-1", "restart_consumer", org_id=ORG_A) is False

    # Worker blocked_actions also denies even when org policy is always_allow.
    store.set_policy(ORG_A, "lower_sync_rate", "always_allow", set_by="admin-1")
    store.set_worker_policy(
        ORG_A,
        "worker-readonly",
        blocked_actions=["lower_sync_rate"],
    )
    assert store.allows("worker-readonly", "lower_sync_rate", org_id=ORG_A) is False
    assert store.allows("worker-readonly", "rebuild_price_cache", org_id=ORG_A) is True


def test_policy_change_affects_next_request_while_pending_proposal_keeps_frozen_permission():
    mem_store = MemoryStore()
    registry = InMemoryToolRegistry()
    seed_builtin_tools(registry, ORG_A)
    pol_store = InMemoryPolicyStore(mem_store)
    seed_default_policies(pol_store, ORG_A, registry=registry)

    client = MagicMock()
    client.chat_postMessage.return_value = {"ts": "1700000000.000100"}
    flow = Flow(
        client,
        "UBOT",
        "BBOT",
        EventLog("/tmp/unused-policy-events.jsonl", store=mem_store),
        store=mem_store,
        org_id=ORG_A,
        tool_registry=registry,
        policy_store=pol_store,
    )

    enable_fix_writes(mem_store, ORG_A)
    inv = investigations.create_investigation(mem_store, ORG_A, slack_channel_id="C1")
    inv_id = inv["id"]
    body = {
        "fix": {
            "action": "rebuild_price_cache",
            "target": "orders-sync",
            "params": {},
            "reason": "stale cache",
        },
        "root_cause": {"summary": "stale prices"},
    }
    res = flow._run_propose_fix_step("C1", inv_id, body, "1700000000.000010", {"ok": True}, {})
    assert res["ok"] is True
    prop_id = res["proposal_id"]

    # Pending proposal recorded its frozen permission at request time.
    pending = proposals.get_proposal(mem_store, ORG_A, prop_id)
    assert pending is not None
    assert pending["state"] == "needs_approval"
    assert pending["frozen_permission"] == "needs_approval"
    assert proposals.get_proposal(mem_store, ORG_A, prop_id)["permission_at_request"] == "needs_approval"

    # Change policy to blocked: next request sees blocked immediately.
    pol_store.set_policy(ORG_A, "rebuild_price_cache", "blocked", set_by="admin-1", reason="incident freeze")
    assert pol_store.effective_permission("rebuild_price_cache", None, ORG_A, registry=registry) is (
        ToolPermission.BLOCKED
    )
    with pytest.raises(ToolBlockedError):
        flow._request_action_for_plan({"action": "rebuild_price_cache", "service": "orders-sync"})

    # Already-pending proposal still carries its original frozen permission until M03-03 re-checks it.
    still_pending = proposals.get_proposal(mem_store, ORG_A, prop_id)
    assert still_pending is not None
    assert still_pending["frozen_permission"] == "needs_approval"
    assert proposals.get_proposal(mem_store, ORG_A, prop_id)["permission_at_request"] == "needs_approval"


def test_module_docstring_documents_eng_199_term_mapping():
    doc = (policy.__doc__ or "").lower()
    assert "never run" in doc
    assert "ask first" in doc
    assert "run" in doc
    assert "blocked" in doc
    assert "needs_approval" in doc
    assert "always_allow" in doc


def test_migration_0302_defines_tool_policy_table_and_constraints():
    sql = (ROOT / "db" / "migrations" / "0302_tool_policy.sql").read_text(encoding="utf-8")
    compact = " ".join(sql.lower().split())

    assert "create table if not exists tool_policy" in compact
    assert "org_id uuid not null references orgs(id)" in compact
    assert "tool_id text not null" in compact
    assert "scope text not null" in compact
    assert "scope_id text" in compact
    assert "permission text not null" in compact
    assert "set_by text" in compact
    assert "set_at timestamptz not null default now()" in compact
    assert "reason text not null default ''" in compact
    assert "check (scope in ('org', 'task'))" in compact
    assert "check ( permission in ('blocked', 'needs_approval', 'always_allow') )" in compact
    assert "unique nulls not distinct (org_id, tool_id, scope, scope_id)" in compact
    assert "add column if not exists frozen_permission text" in compact
