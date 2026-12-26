import hashlib
import os
from uuid import uuid4

import pytest
from psycopg import errors

from app.store import DEFAULT_ORG_ID, PostgresStore, create_org, migrate
from conftest import ROOT
from connectors.demo import ensure_builtin_connections_for_store
from tools.mcp_app import _personal_key_actor
from tools.overrides import PostgresToolOverrides
from tools.policy_resolve import TaskOverride
from tools.registry import DEMO_CONNECTION_IDS, PostgresToolRegistry, ToolPermission


def test_migration_declares_scope_permission_role_and_tenant_constraints():
    sql = (ROOT / "db/migrations/0208_tool_overrides.sql").read_text()
    assert "CHECK (scope = 'task')" in sql
    assert "CHECK (length(trim(scope_id)) > 0)" in sql
    assert "CHECK (permission IN ('blocked', 'needs_approval', 'always_allow'))" in sql
    assert "CHECK (set_by_role IN ('admin', 'member'))" in sql
    assert "FOREIGN KEY (org_id, tool_id) REFERENCES tools (org_id, id)" in sql
    assert "UNIQUE (tool_id, scope, scope_id)" in sql


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")
def test_postgres_override_round_trip_and_constraints():
    url = os.environ["DATABASE_URL"]
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    ensure_builtin_connections_for_store(store, DEFAULT_ORG_ID)
    tool = PostgresToolRegistry(store).register({
        "org_id": DEFAULT_ORG_ID, "connection_id": DEMO_CONNECTION_IDS["orders-sync"],
        "name": f"override-test-{uuid4()}", "kind": "write",
    })
    actor_id = str(uuid4())
    task_id = f"C_{uuid4().hex}"
    other_org = create_org(store, f"override-test-{uuid4()}")["id"]
    overrides = PostgresToolOverrides(store)
    row = TaskOverride(ToolPermission.BLOCKED, actor_id, "member")
    assert overrides.get(tool, task_id) is None
    overrides.put(tool, task_id, row)
    assert overrides.get(tool, task_id) == row
    updated = TaskOverride(ToolPermission.ALWAYS_ALLOW, actor_id, "admin")
    overrides.put(tool, task_id, updated)
    assert overrides.get(tool, task_id) == updated
    sql = """
        INSERT INTO tool_overrides (org_id, tool_id, scope, scope_id, permission, set_by, set_by_role)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """
    for error, values in (
        (errors.UniqueViolation, (DEFAULT_ORG_ID, "task", task_id, "blocked", "member")),
        (errors.CheckViolation, (DEFAULT_ORG_ID, "org", task_id, "blocked", "member")),
        (errors.CheckViolation, (DEFAULT_ORG_ID, "task", " ", "blocked", "member")),
        (errors.CheckViolation, (DEFAULT_ORG_ID, "task", task_id, "invalid", "member")),
        (errors.CheckViolation, (DEFAULT_ORG_ID, "task", task_id, "blocked", "viewer")),
        (errors.ForeignKeyViolation, (other_org, "task", f"{task_id}_other", "blocked", "member")),
    ):
        org, scope, scope_id, permission, role = values
        with pytest.raises(error), store.connection() as conn:
            conn.execute(sql, (org, tool.id, scope, scope_id, permission, actor_id, role))


@pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL not set")
def test_personal_key_actor_uses_current_active_user_role():
    url = os.environ["DATABASE_URL"]
    migrate.apply_migrations(url)
    store = PostgresStore(url)
    actor_id = str(uuid4())
    token = f"nk_personal_{uuid4().hex}{'a' * 11}"
    with store.connection() as conn:
        conn.execute(
            "INSERT INTO users (id, org_id, email) VALUES (%s, %s, %s)",
            (actor_id, DEFAULT_ORG_ID, f"{actor_id}@example.test"),
        )
        conn.execute(
            """
            INSERT INTO api_keys (org_id, kind, owner_user_id, prefix, key_hash, created_by)
            VALUES (%s, 'personal', %s, %s, %s, %s)
            """,
            (DEFAULT_ORG_ID, actor_id, token[:8], hashlib.sha256(token.encode()).hexdigest(), actor_id),
        )
    assert _personal_key_actor(store, f"Bearer {token}") == (DEFAULT_ORG_ID, actor_id, "member")
    with store.connection() as conn:
        conn.execute("UPDATE users SET role = 'admin' WHERE id = %s", (actor_id,))
    assert _personal_key_actor(store, f"Bearer {token}") == (DEFAULT_ORG_ID, actor_id, "admin")
    with store.connection() as conn:
        conn.execute("UPDATE api_keys SET revoked_at = now() WHERE owner_user_id = %s", (actor_id,))
    assert _personal_key_actor(store, f"Bearer {token}") is None
