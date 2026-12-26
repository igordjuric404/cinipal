"""Persistence for task overrides."""

import threading

from tools.policy_resolve import TaskOverride
from tools.registry import ToolPermission, ToolRecord


class InMemoryToolOverrides:
    def __init__(self, db=None):
        self._db = db
        self._lock = db.lock if db is not None else threading.Lock()
        self._rows: dict[tuple[str, str, str], TaskOverride] = {}

    def get(self, tool: ToolRecord, task_id: str) -> TaskOverride | None:
        with self._lock:
            return self._rows.get((tool.org_id, tool.id, task_id))

    def list_for_tool(self, tool: ToolRecord) -> list[tuple[str, TaskOverride]]:
        with self._lock:
            return [(k[2], v) for k, v in self._rows.items() if k[:2] == (tool.org_id, tool.id)]

    def put(self, tool: ToolRecord, task_id: str, override: TaskOverride) -> None:
        from app.store.audit import insert_in_memory

        with self._lock:
            key = (tool.org_id, tool.id, task_id)
            previous = self._rows.get(key)
            if self._db is not None:
                insert_in_memory(self._db, _override_change(
                    tool, task_id, previous.permission.value if previous else None, override,
                ))
            self._rows[key] = override


def _override_change(tool: ToolRecord, task_id: str, previous: str | None, override: TaskOverride) -> list[dict]:
    from app.audit import tool_permission_change
    from app.store.db import now_utc

    return tool_permission_change(
        tool.org_id, tool.name, "task", task_id, previous, override.permission.value,
        actor_id=override.set_by, time=now_utc(), surface="api",
    )


class PostgresToolOverrides:
    def __init__(self, store):
        self._store = store

    def get(self, tool: ToolRecord, task_id: str) -> TaskOverride | None:
        with self._store.connection() as conn:
            row = conn.execute(
                """
                SELECT permission, set_by, set_by_role FROM tool_overrides
                WHERE org_id = %s AND tool_id = %s AND scope = 'task' AND scope_id = %s
                """,
                (tool.org_id, tool.id, task_id),
            ).fetchone()
        if row is None:
            return None
        return TaskOverride(ToolPermission(row["permission"]), str(row["set_by"]), row["set_by_role"])

    def list_for_tool(self, tool: ToolRecord) -> list[tuple[str, TaskOverride]]:
        with self._store.connection() as conn:
            rows = conn.execute(
                """
                SELECT scope_id, permission, set_by, set_by_role FROM tool_overrides
                WHERE org_id = %s AND tool_id = %s AND scope = 'task'
                """,
                (tool.org_id, tool.id),
            ).fetchall()
        return [
            (row["scope_id"], TaskOverride(ToolPermission(row["permission"]), str(row["set_by"]), row["set_by_role"]))
            for row in rows
        ]

    def put(self, tool: ToolRecord, task_id: str, override: TaskOverride) -> None:
        from app.store.audit import insert_in_transaction

        with self._store.connection() as conn:
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"tool_overrides:{(tool.org_id, tool.id, task_id)!r}",),
            )
            previous = conn.execute(
                """SELECT permission FROM tool_overrides
                   WHERE org_id = %s AND tool_id = %s AND scope = 'task' AND scope_id = %s
                   FOR UPDATE""",
                (tool.org_id, tool.id, task_id),
            ).fetchone()
            conn.execute(
                """
                INSERT INTO tool_overrides (org_id, tool_id, scope_id, permission, set_by, set_by_role)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (tool_id, scope, scope_id) DO UPDATE SET
                    permission = EXCLUDED.permission, set_by = EXCLUDED.set_by,
                    set_by_role = EXCLUDED.set_by_role
                """,
                (tool.org_id, tool.id, task_id, override.permission.value, override.set_by, override.set_by_role),
            )
            insert_in_transaction(conn, _override_change(tool, task_id, previous["permission"] if previous else None,
                                                         override))


def overrides_for_store(store):
    if store.is_memory:
        return store.db.tool_overrides
    return PostgresToolOverrides(store)
