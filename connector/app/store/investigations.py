"""Repository functions for investigations and sandbox volume assignments."""

import uuid

from .db import now_utc, str_uuid


def _norm_investigation(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "owner_id": row["owner_id"],
        "status": row["status"],
        "slack_channel_id": row["slack_channel_id"],
        "thread_ts": row["thread_ts"],
        "alert_record_id": row["alert_record_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "closed_at": row["closed_at"],
    }


def _norm_sandbox(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "volume_name": row["volume_name"],
        "created_at": row["created_at"],
    }


def create_investigation(
    store,
    org_id: str,
    *,
    owner_id: str | None = None,
    status: str = "open",
    slack_channel_id: str | None = None,
    thread_ts: str | None = None,
    alert_record_id: str | None = None,
) -> dict:
    inv_id = str(uuid.uuid4())
    if store.is_memory:
        now = now_utc()
        with store.db.lock:
            for existing in store.db.investigations.values():
                if existing["org_id"] != org_id:
                    continue
                if (
                    slack_channel_id is not None
                    and thread_ts is not None
                    and existing["slack_channel_id"] == slack_channel_id
                    and existing["thread_ts"] == thread_ts
                ):
                    raise ValueError("duplicate (org_id, slack_channel_id, thread_ts)")
                if alert_record_id is not None and existing["alert_record_id"] == alert_record_id:
                    raise ValueError("duplicate (org_id, alert_record_id)")
            row = {
                "id": inv_id,
                "org_id": org_id,
                "owner_id": owner_id,
                "status": status,
                "slack_channel_id": slack_channel_id,
                "thread_ts": thread_ts,
                "alert_record_id": alert_record_id,
                "created_at": now,
                "updated_at": now,
                "closed_at": None,
            }
            store.db.investigations[inv_id] = row
            return dict(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO investigations
                (id, org_id, owner_id, status, slack_channel_id, thread_ts, alert_record_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, org_id, owner_id, status, slack_channel_id, thread_ts,
                      alert_record_id, created_at, updated_at, closed_at
            """,
            (inv_id, org_id, owner_id, status, slack_channel_id, thread_ts, alert_record_id),
        ).fetchone()
    return _norm_investigation(row)


def get_investigation(store, org_id: str, investigation_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.investigations.get(investigation_id)
            if not row or row["org_id"] != org_id:
                return None
            return dict(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, owner_id, status, slack_channel_id, thread_ts,
                   alert_record_id, created_at, updated_at, closed_at
            FROM investigations
            WHERE org_id = %s AND id = %s
            """,
            (org_id, investigation_id),
        ).fetchone()
    return _norm_investigation(row) if row else None


def get_by_slack_thread(store, org_id: str, slack_channel_id: str, thread_ts: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            for row in store.db.investigations.values():
                if (
                    row["org_id"] == org_id
                    and row["slack_channel_id"] == slack_channel_id
                    and row["thread_ts"] == thread_ts
                ):
                    return dict(row)
            return None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, owner_id, status, slack_channel_id, thread_ts,
                   alert_record_id, created_at, updated_at, closed_at
            FROM investigations
            WHERE org_id = %s AND slack_channel_id = %s AND thread_ts = %s
            """,
            (org_id, slack_channel_id, thread_ts),
        ).fetchone()
    return _norm_investigation(row) if row else None


def get_or_create_by_slack_thread(
    store,
    org_id: str,
    slack_channel_id: str,
    thread_ts: str = "",
    *,
    owner_id: str | None = None,
) -> dict:
    existing = get_by_slack_thread(store, org_id, slack_channel_id, thread_ts)
    if existing:
        return existing
    if store.is_memory:
        return create_investigation(
            store,
            org_id,
            owner_id=owner_id,
            slack_channel_id=slack_channel_id,
            thread_ts=thread_ts,
        )
    inv_id = str(uuid.uuid4())
    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO investigations (id, org_id, owner_id, status, slack_channel_id, thread_ts)
            VALUES (%s, %s, %s, 'open', %s, %s)
            ON CONFLICT (org_id, slack_channel_id, thread_ts)
            WHERE slack_channel_id IS NOT NULL AND thread_ts IS NOT NULL
            DO UPDATE SET updated_at = investigations.updated_at
            RETURNING id, org_id, owner_id, status, slack_channel_id, thread_ts,
                      alert_record_id, created_at, updated_at, closed_at
            """,
            (inv_id, org_id, owner_id, slack_channel_id, thread_ts),
        ).fetchone()
    return _norm_investigation(row)


def get_by_alert(store, org_id: str, alert_record_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            for row in store.db.investigations.values():
                if row["org_id"] == org_id and row["alert_record_id"] == alert_record_id:
                    return dict(row)
            return None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, owner_id, status, slack_channel_id, thread_ts,
                   alert_record_id, created_at, updated_at, closed_at
            FROM investigations
            WHERE org_id = %s AND alert_record_id = %s
            """,
            (org_id, alert_record_id),
        ).fetchone()
    return _norm_investigation(row) if row else None


def get_or_create_by_alert(
    store,
    org_id: str,
    alert_record_id: str,
    *,
    owner_id: str | None = None,
) -> dict:
    existing = get_by_alert(store, org_id, alert_record_id)
    if existing:
        return existing
    if store.is_memory:
        return create_investigation(store, org_id, owner_id=owner_id, alert_record_id=alert_record_id)
    inv_id = str(uuid.uuid4())
    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO investigations (id, org_id, owner_id, status, alert_record_id)
            VALUES (%s, %s, %s, 'open', %s)
            ON CONFLICT (org_id, alert_record_id)
            WHERE alert_record_id IS NOT NULL
            DO UPDATE SET updated_at = investigations.updated_at
            RETURNING id, org_id, owner_id, status, slack_channel_id, thread_ts,
                      alert_record_id, created_at, updated_at, closed_at
            """,
            (inv_id, org_id, owner_id, alert_record_id),
        ).fetchone()
    return _norm_investigation(row)


def list_investigations(
    store,
    org_id: str,
    *,
    slack_channel_id: str | None = None,
    status: str | None = None,
) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                dict(r)
                for r in store.db.investigations.values()
                if r["org_id"] == org_id
                and (slack_channel_id is None or r["slack_channel_id"] == slack_channel_id)
                and (status is None or r["status"] == status)
            ]
            rows.sort(key=lambda r: r["created_at"], reverse=True)
            return rows

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if slack_channel_id is not None:
        clauses.append("slack_channel_id = %s")
        params.append(slack_channel_id)
    if status is not None:
        clauses.append("status = %s")
        params.append(status)
    sql = (
        "SELECT id, org_id, owner_id, status, slack_channel_id, thread_ts, "
        "alert_record_id, created_at, updated_at, closed_at "
        f"FROM investigations WHERE {' AND '.join(clauses)} ORDER BY created_at DESC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_investigation(r) for r in rows]


_UNSET = object()


def update_investigation(
    store,
    org_id: str,
    investigation_id: str,
    *,
    owner_id=_UNSET,
    status=_UNSET,
    closed_at=_UNSET,
) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.investigations.get(investigation_id)
            if not row or row["org_id"] != org_id:
                return None
            if owner_id is not _UNSET:
                row["owner_id"] = owner_id
            if status is not _UNSET:
                row["status"] = status
            if closed_at is not _UNSET:
                row["closed_at"] = closed_at
            row["updated_at"] = now_utc()
            return dict(row)

    sets = ["updated_at = now()"]
    params: list = []
    if owner_id is not _UNSET:
        sets.append("owner_id = %s")
        params.append(owner_id)
    if status is not _UNSET:
        sets.append("status = %s")
        params.append(status)
    if closed_at is not _UNSET:
        sets.append("closed_at = %s")
        params.append(closed_at)
    params.extend([org_id, investigation_id])
    sql = (
        f"UPDATE investigations SET {', '.join(sets)} "
        "WHERE org_id = %s AND id = %s "
        "RETURNING id, org_id, owner_id, status, slack_channel_id, thread_ts, "
        "alert_record_id, created_at, updated_at, closed_at"
    )
    with store.connection() as conn:
        row = conn.execute(sql, params).fetchone()
    return _norm_investigation(row) if row else None


def assign_sandbox(store, org_id: str, investigation_id: str, volume_name: str) -> dict:
    sb_id = str(uuid.uuid4())
    if store.is_memory:
        with store.db.lock:
            key = (org_id, investigation_id)
            existing = store.db.sandboxes.get(key)
            if existing:
                existing["volume_name"] = volume_name
                return dict(existing)
            row = {
                "id": sb_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "volume_name": volume_name,
                "created_at": now_utc(),
            }
            store.db.sandboxes[key] = row
            return dict(row)
    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO sandboxes (id, org_id, investigation_id, volume_name)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (org_id, investigation_id)
            DO UPDATE SET volume_name = EXCLUDED.volume_name
            RETURNING id, org_id, investigation_id, volume_name, created_at
            """,
            (sb_id, org_id, investigation_id, volume_name),
        ).fetchone()
    return _norm_sandbox(row)


def get_sandbox(store, org_id: str, investigation_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.sandboxes.get((org_id, investigation_id))
            return dict(row) if row else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, investigation_id, volume_name, created_at
            FROM sandboxes
            WHERE org_id = %s AND investigation_id = %s
            """,
            (org_id, investigation_id),
        ).fetchone()
    return _norm_sandbox(row) if row else None


__all__ = [
    "assign_sandbox",
    "create_investigation",
    "get_by_alert",
    "get_by_slack_thread",
    "get_investigation",
    "get_or_create_by_alert",
    "get_or_create_by_slack_thread",
    "get_sandbox",
    "list_investigations",
    "str_uuid",
    "update_investigation",
]
