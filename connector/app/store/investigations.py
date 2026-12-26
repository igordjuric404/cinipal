"""Repository functions for investigations and sandbox volume assignments."""

import uuid
from datetime import datetime

from psycopg.types.json import Jsonb

from .db import now_utc, str_uuid

ORIGINS: tuple[str, ...] = ("slack", "web", "api", "mcp")
TRIGGER_CLASSES: tuple[str, ...] = ("human", "auto", "worker")
TRIGGER_SOURCES: tuple[str, ...] = (
    "slack_mention",
    "slack_dm",
    "web",
    "api_user",
    "alert",
    "schedule",
    "worker",
    "judge",
)

_INV_COLS = (
    "id, org_id, owner_id, status, slack_channel_id, thread_ts, "
    "alert_record_id, trigger_class, trigger_source, starter_id, "
    "parent_investigation_id, parent_id, reinvestigation_of, metered, origin, name, started_at, "
    "root_cause_key, investigation_mode, metered_as, created_at, updated_at, closed_at, "
    "stop_requested, stop_requested_at, stop_requested_by, triage_outcome, triage_reason, manual_alert_id"
)


def origin_from_trigger_source(trigger_source: str) -> str:
    if trigger_source == "web":
        return "web"
    if trigger_source == "api_user":
        return "api"
    if trigger_source == "mcp":
        return "mcp"
    return "slack"


def _validate_origin(origin: str) -> None:
    if origin not in ORIGINS:
        raise ValueError(f"invalid origin: {origin!r}")


def _validate_classification(
    trigger_class: str,
    trigger_source: str,
    starter_id: str | None,
) -> None:
    if trigger_class not in TRIGGER_CLASSES:
        raise ValueError(f"invalid trigger_class: {trigger_class!r}")
    if trigger_source not in TRIGGER_SOURCES:
        raise ValueError(f"invalid trigger_source: {trigger_source!r}")
    if trigger_class != "human" and starter_id is not None:
        raise ValueError("starter_id is only allowed for human-triggered investigations")


def _norm_investigation(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "owner_id": row["owner_id"],
        "status": row["status"],
        "slack_channel_id": row["slack_channel_id"],
        "thread_ts": row["thread_ts"],
        "alert_record_id": row["alert_record_id"],
        "manual_alert_id": str_uuid(row.get("manual_alert_id")),
        "trigger_class": row.get("trigger_class", "auto"),
        "trigger_source": row.get("trigger_source", "alert"),
        "starter_id": row.get("starter_id"),
        "parent_investigation_id": str_uuid(row.get("parent_investigation_id")),
        "parent_id": str_uuid(row.get("parent_id")),
        "reinvestigation_of": str_uuid(row.get("reinvestigation_of")),
        "metered": bool(row.get("metered", False)),
        "origin": row.get("origin") or "slack",
        "name": row.get("name") or "",
        "started_at": row.get("started_at") or row["created_at"],
        "root_cause_key": row.get("root_cause_key"),
        "investigation_mode": row.get("investigation_mode"),
        "metered_as": row.get("metered_as"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "closed_at": row["closed_at"],
        "triage_outcome": row.get("triage_outcome"),
        "triage_reason": row.get("triage_reason"),
        "stop_requested": bool(row.get("stop_requested", False)),
        "stop_requested_at": row.get("stop_requested_at"),
        "stop_requested_by": row.get("stop_requested_by"),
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
    manual_alert_id: str | None = None,
    trigger_class: str = "auto",
    trigger_source: str = "alert",
    starter_id: str | None = None,
    parent_investigation_id: str | None = None,
    parent_id: str | None = None,
    reinvestigation_of: str | None = None,
    metered: bool = False,
    origin: str = "slack",
    name: str = "",
    started_at=None,
    root_cause_key: str | None = None,
    investigation_mode: str | None = None,
    metered_as: str | None = None,
) -> dict:
    _validate_classification(trigger_class, trigger_source, starter_id)
    _validate_origin(origin)
    inv_id = str(uuid.uuid4())
    if store.is_memory:
        now = now_utc()
        effective_started_at = started_at if started_at is not None else now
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
                "manual_alert_id": manual_alert_id,
                "trigger_class": trigger_class,
                "trigger_source": trigger_source,
                "starter_id": starter_id,
                "parent_investigation_id": parent_investigation_id,
                "parent_id": parent_id,
                "reinvestigation_of": reinvestigation_of,
                "metered": bool(metered),
                "origin": origin,
                "name": name,
                "started_at": effective_started_at,
                "root_cause_key": root_cause_key,
                "investigation_mode": investigation_mode,
                "metered_as": metered_as,
                "created_at": now,
                "updated_at": now,
                "closed_at": None,
                "stop_requested": False,
                "stop_requested_at": None,
                "stop_requested_by": None,
            }
            store.db.investigations[inv_id] = row
            return dict(row)

    with store.connection() as conn:
        row = conn.execute(
            f"""
            INSERT INTO investigations
                (id, org_id, owner_id, status, slack_channel_id, thread_ts, alert_record_id,
                 trigger_class, trigger_source, starter_id, parent_investigation_id, parent_id,
                 reinvestigation_of, metered,
                 origin, name, started_at, root_cause_key, investigation_mode, metered_as, manual_alert_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s, now()), %s, %s, %s, %s)
            RETURNING {_INV_COLS}
            """,
            (
                inv_id, org_id, owner_id, status, slack_channel_id, thread_ts, alert_record_id,
                trigger_class, trigger_source, starter_id, parent_investigation_id, parent_id,
                reinvestigation_of, bool(metered),
                origin, name, started_at, root_cause_key, investigation_mode, metered_as, manual_alert_id,
            ),
        ).fetchone()
    return _norm_investigation(row)


def get_investigation(store, org_id: str, investigation_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.investigations.get(investigation_id)
            if not row or row["org_id"] != org_id:
                return None
            out = dict(row)
            out.setdefault("stop_requested", False)
            return out
    if not _looks_like_uuid(investigation_id):
        return None
    with store.connection() as conn:
        row = conn.execute(
            f"""
            SELECT {_INV_COLS}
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
                    return _norm_investigation(row)
            return None
    with store.connection() as conn:
        row = conn.execute(
            f"""
            SELECT {_INV_COLS}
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
    trigger_class: str = "auto",
    trigger_source: str = "alert",
    starter_id: str | None = None,
    parent_investigation_id: str | None = None,
    metered: bool = False,
    origin: str = "slack",
    name: str = "",
    started_at=None,
) -> dict:
    existing = get_by_slack_thread(store, org_id, slack_channel_id, thread_ts)
    if existing:
        return existing
    _validate_classification(trigger_class, trigger_source, starter_id)
    _validate_origin(origin)
    if store.is_memory:
        return create_investigation(
            store,
            org_id,
            owner_id=owner_id,
            slack_channel_id=slack_channel_id,
            thread_ts=thread_ts,
            trigger_class=trigger_class,
            trigger_source=trigger_source,
            starter_id=starter_id,
            parent_investigation_id=parent_investigation_id,
            metered=metered,
            origin=origin,
            name=name,
            started_at=started_at,
        )
    inv_id = str(uuid.uuid4())
    with store.connection() as conn:
        row = conn.execute(
            f"""
            INSERT INTO investigations (
                id, org_id, owner_id, status, slack_channel_id, thread_ts,
                trigger_class, trigger_source, starter_id, parent_investigation_id, metered,
                origin, name, started_at
            )
            VALUES (%s, %s, %s, 'open', %s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s, now()))
            ON CONFLICT (org_id, slack_channel_id, thread_ts)
            WHERE slack_channel_id IS NOT NULL AND thread_ts IS NOT NULL
            DO UPDATE SET updated_at = investigations.updated_at
            RETURNING {_INV_COLS}
            """,
            (
                inv_id, org_id, owner_id, slack_channel_id, thread_ts,
                trigger_class, trigger_source, starter_id, parent_investigation_id, bool(metered),
                origin, name, started_at,
            ),
        ).fetchone()
    return _norm_investigation(row)


def get_by_alert(store, org_id: str, alert_record_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            for row in store.db.investigations.values():
                if row["org_id"] == org_id and row["alert_record_id"] == alert_record_id:
                    return _norm_investigation(row)
            return None
    with store.connection() as conn:
        row = conn.execute(
            f"""
            SELECT {_INV_COLS}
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
    slack_channel_id: str | None = None,
    thread_ts: str | None = None,
    trigger_class: str = "auto",
    trigger_source: str = "alert",
    starter_id: str | None = None,
    parent_investigation_id: str | None = None,
    metered: bool = False,
    origin: str = "slack",
    name: str = "",
    started_at=None,
) -> dict:
    existing = get_by_alert(store, org_id, alert_record_id)
    if existing:
        return existing
    _validate_classification(trigger_class, trigger_source, starter_id)
    _validate_origin(origin)
    if store.is_memory:
        return create_investigation(
            store,
            org_id,
            owner_id=owner_id,
            slack_channel_id=slack_channel_id,
            thread_ts=thread_ts,
            alert_record_id=alert_record_id,
            trigger_class=trigger_class,
            trigger_source=trigger_source,
            starter_id=starter_id,
            parent_investigation_id=parent_investigation_id,
            metered=metered,
            origin=origin,
            name=name,
            started_at=started_at,
        )
    inv_id = str(uuid.uuid4())
    with store.connection() as conn:
        row = conn.execute(
            f"""
            INSERT INTO investigations (
                id, org_id, owner_id, status, slack_channel_id, thread_ts, alert_record_id,
                trigger_class, trigger_source, starter_id, parent_investigation_id, metered,
                origin, name, started_at
            )
            VALUES (%s, %s, %s, 'open', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, COALESCE(%s, now()))
            ON CONFLICT (org_id, alert_record_id)
            WHERE alert_record_id IS NOT NULL
            DO UPDATE SET updated_at = investigations.updated_at
            RETURNING {_INV_COLS}
            """,
            (
                inv_id, org_id, owner_id, slack_channel_id, thread_ts, alert_record_id,
                trigger_class, trigger_source, starter_id, parent_investigation_id, bool(metered),
                origin, name, started_at,
            ),
        ).fetchone()
    return _norm_investigation(row)


def list_investigations(
    store,
    org_id: str,
    *,
    slack_channel_id: str | None = None,
    status: str | None = None,
    trigger_class: str | None = None,
    starter_id: str | None = None,
    origin: str | None = None,
) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_investigation(r)
                for r in store.db.investigations.values()
                if r["org_id"] == org_id
                and (slack_channel_id is None or r["slack_channel_id"] == slack_channel_id)
                and (status is None or r["status"] == status)
                and (trigger_class is None or r["trigger_class"] == trigger_class)
                and (starter_id is None or r["starter_id"] == starter_id)
                and (origin is None or (r.get("origin") or "slack") == origin)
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
    if trigger_class is not None:
        clauses.append("trigger_class = %s")
        params.append(trigger_class)
    if starter_id is not None:
        clauses.append("starter_id = %s")
        params.append(starter_id)
    if origin is not None:
        clauses.append("COALESCE(NULLIF(origin, ''), 'slack') = %s")
        params.append(origin)
    sql = (
        f"SELECT {_INV_COLS} "
        f"FROM investigations WHERE {' AND '.join(clauses)} ORDER BY created_at DESC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_investigation(r) for r in rows]


def resumable_slack_investigations(store, org_id):
    from .sessions import _norm_session, list_sessions

    if store.is_memory:
        latest = {}
        for session in list_sessions(store, org_id):
            latest.setdefault(session["investigation_id"], session)
        return [(row, latest.get(row["id"])) for row in list_investigations(store, org_id) if row["slack_channel_id"]]
    with store.connection() as conn:
        rows = conn.execute(
            """SELECT i.*, to_jsonb(s) AS session FROM investigations i
               LEFT JOIN LATERAL (
                    SELECT id, org_id, investigation_id, agent_session_id, status, owner_user_id, started_by, updated_at
                    FROM sessions WHERE org_id = i.org_id AND investigation_id = i.id
                    ORDER BY updated_at DESC, id DESC LIMIT 1
               ) s ON true
               WHERE i.org_id = %s AND i.slack_channel_id IS NOT NULL AND i.raw_purged_at IS NULL
                 AND (i.closed_at IS NULL OR s.agent_session_id <> '')
               ORDER BY i.created_at DESC, i.id DESC""", (org_id,),
        ).fetchall()
    active = []
    for row in rows:
        session = row["session"]
        if session:
            session["updated_at"] = datetime.fromisoformat(session["updated_at"])
        active.append((_norm_investigation(row), _norm_session(session) if session else None))
    return active


def list_root_cause_candidates(store, org_id: str, *, limit: int = 100) -> list[dict]:
    """Recent investigations to inspect for a key or KB-backed earlier finding."""
    limit = max(1, int(limit or 100))
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_investigation(r)
                for r in store.db.investigations.values()
                if r["org_id"] == org_id
            ]
            rows.sort(key=lambda r: str(r["created_at"]), reverse=True)
            return rows[:limit]
    with store.connection() as conn:
        rows = conn.execute(
            f"""
            SELECT {_INV_COLS}
            FROM investigations
            WHERE org_id = %s
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (org_id, limit),
        ).fetchall()
    return [_norm_investigation(r) for r in rows]


def list_by_root_cause_key(store, org_id: str, root_cause_key: str, *, limit: int = 20) -> list[dict]:
    """Exact stored-key lookup; matching is a database query, not a model decision."""
    limit = max(1, int(limit or 20))
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_investigation(r)
                for r in store.db.investigations.values()
                if r["org_id"] == org_id and r.get("root_cause_key") == root_cause_key
            ]
            rows.sort(key=lambda r: str(r["created_at"]), reverse=True)
            return rows[:limit]
    with store.connection() as conn:
        rows = conn.execute(
            f"""
            SELECT {_INV_COLS}
            FROM investigations
            WHERE org_id = %s AND root_cause_key = %s
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (org_id, root_cause_key, limit),
        ).fetchall()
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
    slack_channel_id=_UNSET,
    thread_ts=_UNSET,
    trigger_class=_UNSET,
    trigger_source=_UNSET,
    starter_id=_UNSET,
    parent_investigation_id=_UNSET,
    parent_id=_UNSET,
    reinvestigation_of=_UNSET,
    metered=_UNSET,
    origin=_UNSET,
    name=_UNSET,
    started_at=_UNSET,
    root_cause_key=_UNSET,
    investigation_mode=_UNSET,
    metered_as=_UNSET,
    expected_active_status: str | None = None,
) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.investigations.get(investigation_id)
            if not row or row["org_id"] != org_id:
                return None
            if expected_active_status and (row["status"] != expected_active_status or row.get("stop_requested")):
                return None
            next_class = row["trigger_class"] if trigger_class is _UNSET else trigger_class
            next_source = row["trigger_source"] if trigger_source is _UNSET else trigger_source
            next_starter = row["starter_id"] if starter_id is _UNSET else starter_id
            next_origin = (row.get("origin") or "slack") if origin is _UNSET else origin
            _validate_classification(next_class, next_source, next_starter)
            _validate_origin(next_origin)
            if owner_id is not _UNSET:
                row["owner_id"] = owner_id
            if status is not _UNSET:
                row["status"] = status
            if closed_at is not _UNSET:
                row["closed_at"] = closed_at
            if slack_channel_id is not _UNSET:
                row["slack_channel_id"] = slack_channel_id
            if thread_ts is not _UNSET:
                row["thread_ts"] = thread_ts
            if trigger_class is not _UNSET:
                row["trigger_class"] = trigger_class
            if trigger_source is not _UNSET:
                row["trigger_source"] = trigger_source
            if starter_id is not _UNSET:
                row["starter_id"] = starter_id
            if parent_investigation_id is not _UNSET:
                row["parent_investigation_id"] = parent_investigation_id
            if parent_id is not _UNSET:
                row["parent_id"] = parent_id
            if reinvestigation_of is not _UNSET:
                row["reinvestigation_of"] = reinvestigation_of
            if metered is not _UNSET:
                row["metered"] = bool(metered)
            if origin is not _UNSET:
                row["origin"] = origin
            if name is not _UNSET:
                row["name"] = name
            if started_at is not _UNSET:
                row["started_at"] = started_at
            if root_cause_key is not _UNSET:
                row["root_cause_key"] = root_cause_key
            if investigation_mode is not _UNSET:
                row["investigation_mode"] = investigation_mode
            if metered_as is not _UNSET:
                row["metered_as"] = metered_as
            row["updated_at"] = now_utc()
            return _norm_investigation(row)

    sets = ["updated_at = now()"]
    params: list = []
    if owner_id is not _UNSET:
        sets.append("owner_id = %s")
        params.append(owner_id)
    if status is not _UNSET:
        sets.append("status = %s")
        params.append(status)
    if closed_at is not _UNSET:
        sets.append("raw_purged_at = CASE WHEN closed_at IS DISTINCT FROM %s::timestamptz THEN NULL ELSE raw_purged_at END")
        params.append(closed_at)
        sets.append("closed_at = %s")
        params.append(closed_at)
    if slack_channel_id is not _UNSET:
        sets.append("slack_channel_id = %s")
        params.append(slack_channel_id)
    if thread_ts is not _UNSET:
        sets.append("thread_ts = %s")
        params.append(thread_ts)
    if trigger_class is not _UNSET:
        if trigger_class not in TRIGGER_CLASSES:
            raise ValueError(f"invalid trigger_class: {trigger_class!r}")
        sets.append("trigger_class = %s")
        params.append(trigger_class)
    if trigger_source is not _UNSET:
        if trigger_source not in TRIGGER_SOURCES:
            raise ValueError(f"invalid trigger_source: {trigger_source!r}")
        sets.append("trigger_source = %s")
        params.append(trigger_source)
    if starter_id is not _UNSET:
        sets.append("starter_id = %s")
        params.append(starter_id)
    if parent_investigation_id is not _UNSET:
        sets.append("parent_investigation_id = %s")
        params.append(parent_investigation_id)
    if parent_id is not _UNSET:
        sets.append("parent_id = %s")
        params.append(parent_id)
    if reinvestigation_of is not _UNSET:
        sets.append("reinvestigation_of = %s")
        params.append(reinvestigation_of)
    if metered is not _UNSET:
        sets.append("metered = %s")
        params.append(bool(metered))
    if origin is not _UNSET:
        _validate_origin(origin)
        sets.append("origin = %s")
        params.append(origin)
    if name is not _UNSET:
        sets.append("name = %s")
        params.append(name)
    if started_at is not _UNSET:
        sets.append("started_at = %s")
        params.append(started_at)
    if root_cause_key is not _UNSET:
        sets.append("root_cause_key = %s")
        params.append(root_cause_key)
    if investigation_mode is not _UNSET:
        sets.append("investigation_mode = %s")
        params.append(investigation_mode)
    if metered_as is not _UNSET:
        sets.append("metered_as = %s")
        params.append(metered_as)
    params.extend([org_id, investigation_id])
    condition = ""
    if expected_active_status:
        condition = " AND status = %s AND NOT stop_requested"
        params.append(expected_active_status)
    sql = (
        f"UPDATE investigations SET {', '.join(sets)} "
        f"WHERE org_id = %s AND id = %s{condition} RETURNING {_INV_COLS}"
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


def set_stop_requested(
    store,
    org_id: str,
    investigation_id: str,
    *,
    requested: bool,
    actor_id: str | None = None,
) -> dict | None:
    now = now_utc()
    if store.is_memory:
        with store.db.lock:
            row = store.db.investigations.get(investigation_id)
            if not row or row["org_id"] != org_id:
                return None
            row["stop_requested"] = bool(requested)
            if requested:
                row["stop_requested_at"] = now
            row["stop_requested_by"] = actor_id if requested else None
            row["updated_at"] = now
            out = dict(row)
            out.setdefault("stop_requested", False)
            return out
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE investigations
            SET stop_requested = %s,
                stop_requested_at = CASE WHEN %s THEN now() ELSE stop_requested_at END,
                stop_requested_by = CASE WHEN %s THEN %s ELSE NULL END,
                updated_at = now()
            WHERE org_id = %s AND id = %s
            RETURNING {_INV_COLS}
            """,
            (bool(requested), bool(requested), bool(requested), actor_id, org_id, investigation_id),
        ).fetchone()
    return _norm_investigation(row) if row else None


def is_stop_requested(store, org_id: str, investigation_id: str) -> bool:
    inv = get_investigation(store, org_id, investigation_id)
    return bool(inv and inv.get("stop_requested"))


def complete_channel_less(store, org_id: str, investigation_id: str) -> None:
    """Close a successful standalone investigation without changing resumable sessions."""
    stamp = now_utc()
    if store.is_memory:
        with store.db.lock:
            row = store.db.investigations.get(investigation_id)
            if (row and row["org_id"] == org_id and row["status"] == "open"
                    and not row["slack_channel_id"] and not row.get("stop_requested")):
                row.update(status="closed", closed_at=stamp, updated_at=stamp)
        return
    with store.connection() as conn:
        conn.execute("""UPDATE investigations SET status = 'closed', closed_at = %s, updated_at = %s
                        WHERE org_id = %s AND id = %s AND status = 'open' AND NOT stop_requested
                          AND slack_channel_id IS NULL""", (stamp, stamp, org_id, investigation_id))


def _looks_like_uuid(value: str) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def find_investigation(store, org_id: str, investigation_or_channel: str) -> dict | None:
    """Resolve an investigation UUID, or the channel's root investigation."""
    if store.is_memory or _looks_like_uuid(investigation_or_channel):
        found = get_investigation(store, org_id, investigation_or_channel)
        if found is not None:
            return found
    found = get_by_slack_thread(store, org_id, investigation_or_channel, "")
    if found is not None:
        return found
    if store.is_memory:
        with store.db.lock:
            matches = [
                dict(row)
                for row in store.db.investigations.values()
                if row["org_id"] == org_id and row.get("slack_channel_id") == investigation_or_channel
            ]
        matches.sort(key=lambda r: r["created_at"], reverse=True)
        return matches[0] if matches else None
    with store.connection() as conn:
        row = conn.execute(
            f"""
            SELECT {_INV_COLS}
            FROM investigations
            WHERE org_id = %s AND slack_channel_id = %s
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (org_id, investigation_or_channel),
        ).fetchone()
    return _norm_investigation(row) if row else None


__all__ = [
    "ORIGINS",
    "TRIGGER_CLASSES",
    "TRIGGER_SOURCES",
    "assign_sandbox",
    "create_investigation",
    "get_by_alert",
    "get_by_slack_thread",
    "find_investigation",
    "get_investigation",
    "get_or_create_by_alert",
    "is_stop_requested",
    "set_stop_requested",
    "get_or_create_by_slack_thread",
    "get_sandbox",
    "list_investigations",
    "origin_from_trigger_source",
    "str_uuid",
    "update_investigation",
]


def page_investigations(store, org_id, *, owner_id=None, since=None, until=None, labels=None,
                        cursor=None, limit=50, decision=None):
    """Page newest first with an exclusive (created_at, id) cursor."""
    labels = labels or {}
    if store.is_memory:
        with store.db.lock:
            rows = []
            for row in store.db.investigations.values():
                if row["org_id"] != org_id or (owner_id is not None and row["owner_id"] != owner_id):
                    continue
                key = (row["created_at"], row["id"])
                alert = store.db.alerts.get(row.get("alert_record_id") or row.get("manual_alert_id")) or {}
                alert_labels = (alert.get("labels") or {}) if alert.get("org_id") == org_id else {}
                results = [item for item in store.db.page_decisions.values()
                           if item["org_id"] == org_id and item["investigation_id"] == row["id"]]
                latest = max(results, key=lambda item: (item["decided_at"], item["id"]), default={})
                if ((since and key[0] < since) or (until and key[0] > until) or (cursor and key >= cursor)
                        or any(alert_labels.get(k) != v for k, v in labels.items())
                        or (decision and (latest.get("decision") or "none") != decision)):
                    continue
                rows.append({**_norm_investigation(row), "labels": alert_labels,
                             "decision": latest.get("decision") or "none"})
        rows.sort(key=lambda row: (row["created_at"], row["id"]), reverse=True)
        return rows[:limit + 1]
    where = ["i.org_id = %s"]
    params = [org_id]
    for clause, value in [("i.owner_id = %s", owner_id), ("i.created_at >= %s", since),
                          ("i.created_at <= %s", until), ("COALESCE(d.decision, 'none') = %s", decision)]:
        if value is not None:
            where.append(clause)
            params.append(value)
    if labels:
        where.append("COALESCE(a.labels, '{}'::jsonb) @> %s")
        params.append(Jsonb(labels))
    if cursor:
        where.append("(i.created_at, i.id) < (%s, %s)")
        params.extend(cursor)
    with store.connection() as conn:
        rows = conn.execute(
            f"""SELECT i.*, COALESCE(a.labels, '{{}}'::jsonb) AS labels, COALESCE(d.decision, 'none') AS decision,
                       r.investigation_id IS NOT NULL AND r.dispatched_at IS NULL AS dispatch_pending
                FROM investigations i
                LEFT JOIN investigation_start_requests r ON r.org_id = i.org_id AND r.investigation_id = i.id
                LEFT JOIN LATERAL (
                    SELECT labels FROM alerts WHERE org_id = i.org_id AND id = COALESCE(i.alert_record_uuid, i.manual_alert_id)
                    ORDER BY alert_time DESC LIMIT 1
                ) a ON true
                LEFT JOIN LATERAL (
                    SELECT decision FROM decisions WHERE org_id = i.org_id AND investigation_id = i.id
                    ORDER BY decided_at DESC, id DESC LIMIT 1
                ) d ON true
                WHERE {' AND '.join(where)} ORDER BY i.created_at DESC, i.id DESC LIMIT %s""",
            (*params, limit + 1),
        ).fetchall()
    return [{**_norm_investigation(row), "labels": row["labels"], "decision": row["decision"],
             "dispatch_pending": row["dispatch_pending"]} for row in rows]


def set_triage_outcome(store, org_id, investigation_id, outcome, reason):
    if outcome not in ("silence", "group", "route", "deeper"):
        raise ValueError("Invalid triage outcome.")
    if store.is_memory:
        with store.db.lock:
            row = store.db.investigations.get(investigation_id)
            if row and row["org_id"] == org_id:
                row.update(triage_outcome=outcome, triage_reason=reason)
        return
    with store.connection() as conn:
        conn.execute(
            "UPDATE investigations SET triage_outcome = %s, triage_reason = %s WHERE org_id = %s AND id = %s",
            (outcome, reason, org_id, investigation_id),
        )
