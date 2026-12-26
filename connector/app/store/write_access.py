"""Org-scoped triage write settings with transactional M06 audit records."""

from dataclasses import dataclass

from psycopg import sql

from ..audit import AuditEvent
from . import audit


@dataclass(frozen=True)
class WriteSettings:
    write_access: bool
    allowed: bool
    blocked: bool
    alert_write_enabled: bool


def get_settings(store, org_id: str, action: str, alert_connection_id: str | None = None) -> WriteSettings:
    if store.is_memory:
        with store.db.lock:
            return WriteSettings(
                store.db.orgs.get(org_id, {}).get("write_access", False),
                store.db.action_allowlist.get((org_id, action), False),
                store.db.action_guardrails.get((org_id, action), False),
                store.db.alert_write_enabled.get((org_id, alert_connection_id), False),
            )
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT o.write_access,
                   COALESCE(a.allowed, false) AS allowed,
                   COALESCE(g.blocked, false) AS blocked,
                   COALESCE(c.write_enabled AND c.disabled_at IS NULL, false) AS alert_write_enabled
            FROM orgs o
            LEFT JOIN action_allowlist a ON a.org_id = o.id AND a.action = %s
            LEFT JOIN action_guardrails g ON g.org_id = o.id AND g.action = %s
            LEFT JOIN alert_connections c ON c.org_id = o.id AND c.id = %s
            WHERE o.id = %s
            """,
            (action, action, alert_connection_id, org_id),
        ).fetchone()
    return WriteSettings(**row) if row is not None else WriteSettings(False, False, False, False)


def _audit_row(org_id: str, actor_id: str, setting: str, value: bool, *,
               action: str | None = None, connection_id: str | None = None) -> dict:
    return AuditEvent(
        org_id=org_id, category="policy", activity_type="write_setting_changed",
        actor_type="user", actor_id=actor_id, actor_surface="web", outcome="applied",
        tool=action, integration_key=connection_id,
        payload={"setting": setting, "enabled": value},
    ).to_row()


def set_write_access(store, org_id: str, enabled: bool, *, actor_id: str) -> None:
    event = _audit_row(org_id, actor_id, "write_access", enabled)
    if store.is_memory:
        with store.db.lock:
            org = store.db.orgs[org_id]
            audit.insert_in_memory(store.db, [event])
            org["write_access"] = enabled
        return
    with store.connection() as conn:
        if not conn.execute("UPDATE orgs SET write_access = %s WHERE id = %s", (enabled, org_id)).rowcount:
            raise KeyError(org_id)
        audit.insert_in_transaction(conn, [event])


def set_alert_write_enabled(store, org_id: str, connection_id: str, enabled: bool, *, actor_id: str) -> None:
    event = _audit_row(org_id, actor_id, "write_enabled", enabled, connection_id=connection_id)
    if store.is_memory:
        with store.db.lock:
            if org_id not in store.db.orgs:
                raise KeyError(org_id)
            audit.insert_in_memory(store.db, [event])
            store.db.alert_write_enabled[(org_id, connection_id)] = enabled
        return
    with store.connection() as conn:
        changed = conn.execute(
            "UPDATE alert_connections SET write_enabled = %s WHERE org_id = %s AND id = %s",
            (enabled, org_id, connection_id),
        ).rowcount
        if not changed:
            raise KeyError(connection_id)
        audit.insert_in_transaction(conn, [event])


def _set_action(store, org_id: str, action: str, value: bool, *, actor_id: str, table: str, column: str) -> None:
    action = action.strip()
    if not action or "\x00" in action:
        raise ValueError("Action must be a non-empty identifier.")
    event = _audit_row(org_id, actor_id, table, value, action=action)
    if store.is_memory:
        with store.db.lock:
            if org_id not in store.db.orgs:
                raise KeyError(org_id)
            audit.insert_in_memory(store.db, [event])
            getattr(store.db, table)[org_id, action] = value
        return
    with store.connection() as conn:
        conn.execute(
            sql.SQL("""
                INSERT INTO {table} (org_id, action, {column}) VALUES (%s, %s, %s)
                ON CONFLICT (org_id, action) DO UPDATE SET {column} = EXCLUDED.{column}
            """).format(table=sql.Identifier(table), column=sql.Identifier(column)),
            (org_id, action, value),
        )
        audit.insert_in_transaction(conn, [event])


def set_action_allowed(store, org_id: str, action: str, allowed: bool, *, actor_id: str) -> None:
    _set_action(store, org_id, action, allowed, actor_id=actor_id, table="action_allowlist", column="allowed")


def set_action_blocked(store, org_id: str, action: str, blocked: bool, *, actor_id: str) -> None:
    _set_action(store, org_id, action, blocked, actor_id=actor_id, table="action_guardrails", column="blocked")
