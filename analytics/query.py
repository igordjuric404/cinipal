"""Org-scoped analytics query layer over Postgres and in-memory stores (M12-10).

Every query requires ``org_id`` and treats window end timestamps as exclusive:
``started_at >= start AND started_at < end``.

Alert-triggered investigations (no ``starter_id``) are counted as sessions and
in ``by_origin``, but are not counted as users in ``active_users``,
``new_users``, ``top_users``, or ``top_investigators``.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import is_dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

ORIGINS: tuple[str, ...] = ("slack", "web", "api", "mcp")
DEFAULT_TOP_LIMIT = 10
VALID_SORTS: frozenset[str] = frozenset({"-started_at", "started_at", "+started_at"})
_DAYS_WINDOW_RE = re.compile(r"^(\d+)d?$", re.IGNORECASE)


def _as_utc(value: datetime | str) -> datetime:
    if isinstance(value, str):
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    elif isinstance(value, datetime):
        dt = value
    else:
        raise ValueError(f"expected datetime or ISO string, got {type(value).__name__}")
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_utc(dt: datetime) -> str:
    utc = _as_utc(dt)
    return utc.isoformat().replace("+00:00", "Z")


def validate_window(start: datetime | str, end: datetime | str) -> tuple[datetime, datetime]:
    start_utc = _as_utc(start)
    end_utc = _as_utc(end)
    if start_utc >= end_utc:
        raise ValueError("window start must be strictly before end")
    return start_utc, end_utc


def previous_window(start: datetime | str, end: datetime | str) -> tuple[datetime, datetime]:
    """Return the immediately preceding equal-length window ``[start - delta, start)``."""
    start_utc, end_utc = validate_window(start, end)
    delta = end_utc - start_utc
    return start_utc - delta, start_utc


def parse_window(
    window: str | None,
    *,
    now: datetime | None = None,
) -> tuple[datetime, datetime]:
    """Parse a window string like ``7d``, ``30d``, ``90d``, or ``<start_iso>/<end_iso>``.

    End is always exclusive. Defaults to ``7d`` when ``window`` is empty or None.
    """
    ref = _as_utc(now) if now is not None else datetime.now(timezone.utc)
    raw = (window or "7d").strip()
    if "/" in raw:
        parts = raw.split("/", 1)
        if len(parts) != 2 or not parts[0].strip() or not parts[1].strip():
            raise ValueError(f"invalid window range: {window!r}")
        start, end = validate_window(parts[0].strip(), parts[1].strip())
        if end - start > timedelta(days=365):
            raise ValueError("window cannot exceed 365 days")
        return start, end
    match = _DAYS_WINDOW_RE.fullmatch(raw)
    if not match:
        raise ValueError(f"invalid window: {window!r}")
    days = int(match.group(1))
    if days < 1 or days > 365:
        raise ValueError(f"window days must be between 1 and 365, got {days}")
    return ref - timedelta(days=days), ref


def _unwrap_pg_store(store: Any) -> Any | None:
    """Return a PostgresStore (with `.connection()`) if `store` is Postgres-backed, else None."""
    if store is None:
        return None
    if getattr(store, "is_memory", False):
        return None
    if hasattr(store, "connection") and callable(store.connection):
        return store
    inner = getattr(store, "db", None)
    if inner is not None and not getattr(inner, "is_memory", False) and hasattr(inner, "connection"):
        return inner
    return None


def _extract_field(row: Any, key: str, default: Any = None) -> Any:
    if isinstance(row, Mapping):
        return row.get(key, default)
    return getattr(row, key, default)


def _normalize_row(row: Any, user_names: Mapping[str, str] | None = None) -> dict[str, Any]:
    raw_origin = _extract_field(row, "origin")
    origin = (str(raw_origin).strip().lower() if raw_origin else "") or "slack"
    if origin not in ORIGINS:
        origin = "slack"

    raw_starter = _extract_field(row, "starter_id")
    starter_id = str(raw_starter).strip() if raw_starter is not None and str(raw_starter).strip() else None

    raw_channel = _extract_field(row, "slack_channel_id")
    slack_channel_id = (
        str(raw_channel).strip() if raw_channel is not None and str(raw_channel).strip() else None
    )

    raw_name = _extract_field(row, "name")
    name = str(raw_name).strip() if raw_name is not None else ""

    raw_alert = _extract_field(row, "alert_record_id")
    alert_record_id = str(raw_alert).strip() if raw_alert is not None and str(raw_alert).strip() else None

    raw_started = _extract_field(row, "started_at")
    if raw_started is None:
        raw_started = _extract_field(row, "created_at")
    if raw_started is None:
        raise ValueError("investigation row is missing started_at and created_at")
    started_at = _as_utc(raw_started)

    explicit_user_name = _extract_field(row, "user_name")
    if explicit_user_name is not None and str(explicit_user_name).strip():
        user_name: str | None = str(explicit_user_name).strip()
    elif starter_id is not None:
        user_name = (user_names.get(starter_id) if user_names else None) or starter_id
    else:
        user_name = None

    explicit_channel_name = _extract_field(row, "channel_name")
    if explicit_channel_name is not None and str(explicit_channel_name).strip():
        channel_name: str | None = str(explicit_channel_name).strip()
    else:
        channel_name = slack_channel_id

    return {
        "id": str(_extract_field(row, "id", "")),
        "org_id": str(_extract_field(row, "org_id", "")),
        "origin": origin,
        "starter_id": starter_id,
        "user_name": user_name,
        "slack_channel_id": slack_channel_id,
        "channel_name": channel_name,
        "name": name,
        "alert_record_id": alert_record_id,
        "started_at": started_at,
    }


def _load_memory_rows(store: Any, org_id: str) -> list[dict[str, Any]]:
    user_names: dict[str, str] = {}
    raw_rows: Iterable[Any]

    if getattr(store, "is_memory", False) and hasattr(store, "db"):
        with store.db.lock:
            raw_rows = list(store.db.investigations.values())
    elif hasattr(store, "investigations") and isinstance(store.investigations, Mapping):
        lock = getattr(store, "lock", None)
        if lock is not None:
            with lock:
                raw_rows = list(store.investigations.values())
                users = getattr(store, "users", None)
                if isinstance(users, Mapping):
                    for uid, u in users.items():
                        if getattr(u, "org_id", None) == org_id and getattr(u, "email", None):
                            user_names[str(uid)] = str(u.email)
        else:
            raw_rows = list(store.investigations.values())
    elif isinstance(store, Iterable) and not isinstance(store, (str, bytes, Mapping)) and not is_dataclass(store):
        raw_rows = list(store)
    else:
        raise TypeError(f"unsupported analytics store: {type(store).__name__}")

    result: list[dict[str, Any]] = []
    for raw in raw_rows:
        norm = _normalize_row(raw, user_names)
        if norm["org_id"] == org_id:
            result.append(norm)
    return result


def _in_window(rows: list[dict[str, Any]], start: datetime, end: datetime) -> list[dict[str, Any]]:
    return [r for r in rows if start <= r["started_at"] < end]


def _new_user_ids_memory(rows: list[dict[str, Any]], start: datetime, end: datetime) -> set[str]:
    first_seen: dict[str, datetime] = {}
    for r in rows:
        sid = r["starter_id"]
        if sid is None:
            continue
        prev = first_seen.get(sid)
        if prev is None or r["started_at"] < prev:
            first_seen[sid] = r["started_at"]
    return {sid for sid, first_ts in first_seen.items() if start <= first_ts < end}


def _format_session_item(row: dict[str, Any]) -> dict[str, Any]:
    inv_name = row["name"] or row["slack_channel_id"] or row["alert_record_id"] or row["id"]
    return {
        "id": row["id"],
        "investigation_name": inv_name,
        "user": row["user_name"],
        "starter_id": row["starter_id"],
        "started_at": format_utc(row["started_at"]),
        "origin": row["origin"],
        "slack_channel_id": row["slack_channel_id"],
    }


def _parse_metric_filter(metric: str | None, value: str | None = None) -> tuple[str, str | None]:
    raw = (metric or "sessions").strip()
    val = value.strip() if isinstance(value, str) and value.strip() else None

    if raw in ("", "sessions", "all"):
        return "sessions", None
    if raw == "active_users":
        return "active_users", None
    if raw == "sessions_per_user":
        return "sessions_per_user", None
    if raw == "new_users":
        return "new_users", None
    if raw in ORIGINS:
        return "origin", raw

    if ":" in raw:
        prefix, suffix = raw.split(":", 1)
        prefix = prefix.strip().lower()
        suffix = suffix.strip()
        if not suffix:
            raise ValueError(f"metric {raw!r} requires a non-empty filter value")
        if prefix == "origin":
            origin = suffix.lower()
            if origin not in ORIGINS:
                raise ValueError(f"unknown origin: {suffix!r}")
            return "origin", origin
        if prefix in ("user", "top_user", "top_users"):
            return "user", suffix
        if prefix in ("channel", "top_channel", "top_channels"):
            return "channel", suffix
        if prefix in ("investigator", "top_investigator", "top_investigators"):
            return "investigator", suffix
        raise ValueError(f"unknown metric: {metric!r}")

    lowered = raw.lower()
    if lowered == "origin":
        if val is None or val.lower() not in ORIGINS:
            raise ValueError(f"metric 'origin' requires value in {ORIGINS}")
        return "origin", val.lower()
    if lowered in ("user", "top_user", "top_users"):
        if val is None:
            raise ValueError(f"metric {raw!r} requires a value")
        return "user", val
    if lowered in ("channel", "top_channel", "top_channels"):
        if val is None:
            raise ValueError(f"metric {raw!r} requires a value")
        return "channel", val
    if lowered in ("investigator", "top_investigator", "top_investigators"):
        if val is None:
            raise ValueError(f"metric {raw!r} requires a value")
        return "investigator", val

    raise ValueError(f"unknown metric: {metric!r}")


# ---------- Core metric queries ----------


def count_sessions(store: Any, org_id: str, start: datetime | str, end: datetime | str) -> int:
    start_utc, end_utc = validate_window(start, end)
    pg = _unwrap_pg_store(store)
    if pg is not None:
        with pg.connection() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*)::bigint AS count
                FROM investigations
                WHERE org_id = %s AND started_at >= %s AND started_at < %s
                """,
                (org_id, start_utc, end_utc),
            ).fetchone()
        return int(row["count"]) if row else 0
    rows = _in_window(_load_memory_rows(store, org_id), start_utc, end_utc)
    return len(rows)


def count_sessions_by_origin(
    store: Any,
    org_id: str,
    start: datetime | str,
    end: datetime | str,
) -> dict[str, int]:
    start_utc, end_utc = validate_window(start, end)
    counts = {origin: 0 for origin in ORIGINS}
    pg = _unwrap_pg_store(store)
    if pg is not None:
        with pg.connection() as conn:
            rows = conn.execute(
                """
                SELECT COALESCE(NULLIF(origin, ''), 'slack') AS origin, COUNT(*)::bigint AS count
                FROM investigations
                WHERE org_id = %s AND started_at >= %s AND started_at < %s
                GROUP BY COALESCE(NULLIF(origin, ''), 'slack')
                """,
                (org_id, start_utc, end_utc),
            ).fetchall()
        for row in rows:
            key = row["origin"] if row["origin"] in counts else "slack"
            counts[key] += int(row["count"])
        return counts

    rows = _in_window(_load_memory_rows(store, org_id), start_utc, end_utc)
    for r in rows:
        counts[r["origin"]] += 1
    return counts


def count_active_users(store: Any, org_id: str, start: datetime | str, end: datetime | str) -> int:
    start_utc, end_utc = validate_window(start, end)
    pg = _unwrap_pg_store(store)
    if pg is not None:
        with pg.connection() as conn:
            row = conn.execute(
                """
                SELECT COUNT(DISTINCT starter_id)::bigint AS count
                FROM investigations
                WHERE org_id = %s
                  AND started_at >= %s AND started_at < %s
                  AND starter_id IS NOT NULL AND starter_id <> ''
                """,
                (org_id, start_utc, end_utc),
            ).fetchone()
        return int(row["count"]) if row else 0

    rows = _in_window(_load_memory_rows(store, org_id), start_utc, end_utc)
    return len({r["starter_id"] for r in rows if r["starter_id"] is not None})


def sessions_per_user(store: Any, org_id: str, start: datetime | str, end: datetime | str) -> float:
    start_utc, end_utc = validate_window(start, end)
    pg = _unwrap_pg_store(store)
    if pg is not None:
        with pg.connection() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(*)::bigint AS user_sessions,
                    COUNT(DISTINCT starter_id)::bigint AS active_users
                FROM investigations
                WHERE org_id = %s
                  AND started_at >= %s AND started_at < %s
                  AND starter_id IS NOT NULL AND starter_id <> ''
                """,
                (org_id, start_utc, end_utc),
            ).fetchone()
        active = int(row["active_users"]) if row else 0
        if active == 0:
            return 0.0
        return round(int(row["user_sessions"]) / active, 4)

    rows = _in_window(_load_memory_rows(store, org_id), start_utc, end_utc)
    user_rows = [r for r in rows if r["starter_id"] is not None]
    active = len({r["starter_id"] for r in user_rows})
    if active == 0:
        return 0.0
    return round(len(user_rows) / active, 4)


def count_new_users(store: Any, org_id: str, start: datetime | str, end: datetime | str) -> int:
    start_utc, end_utc = validate_window(start, end)
    pg = _unwrap_pg_store(store)
    if pg is not None:
        with pg.connection() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*)::bigint AS count
                FROM (
                    SELECT starter_id, MIN(started_at) AS first_started_at
                    FROM investigations
                    WHERE org_id = %s
                      AND starter_id IS NOT NULL AND starter_id <> ''
                    GROUP BY starter_id
                    HAVING MIN(started_at) >= %s AND MIN(started_at) < %s
                ) firsts
                """,
                (org_id, start_utc, end_utc),
            ).fetchone()
        return int(row["count"]) if row else 0

    all_rows = _load_memory_rows(store, org_id)
    return len(_new_user_ids_memory(all_rows, start_utc, end_utc))


def top_users(
    store: Any,
    org_id: str,
    start: datetime | str,
    end: datetime | str,
    *,
    limit: int = DEFAULT_TOP_LIMIT,
) -> list[dict[str, Any]]:
    if limit < 1:
        raise ValueError("limit must be >= 1")
    start_utc, end_utc = validate_window(start, end)
    pg = _unwrap_pg_store(store)
    if pg is not None:
        with pg.connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    i.starter_id AS id,
                    COALESCE(NULLIF(u.email, ''), i.starter_id) AS name,
                    COUNT(*)::bigint AS sessions
                FROM investigations i
                LEFT JOIN users u
                  ON u.org_id = i.org_id AND u.id::text = i.starter_id
                WHERE i.org_id = %s
                  AND i.started_at >= %s AND i.started_at < %s
                  AND i.starter_id IS NOT NULL AND i.starter_id <> ''
                GROUP BY i.starter_id, COALESCE(NULLIF(u.email, ''), i.starter_id)
                ORDER BY sessions DESC, name ASC, id ASC
                LIMIT %s
                """,
                (org_id, start_utc, end_utc, limit),
            ).fetchall()
        return [{"id": str(r["id"]), "name": str(r["name"]), "sessions": int(r["sessions"])} for r in rows]

    rows = _in_window(_load_memory_rows(store, org_id), start_utc, end_utc)
    counts: Counter[str] = Counter()
    names: dict[str, str] = {}
    for r in rows:
        sid = r["starter_id"]
        if sid is None:
            continue
        counts[sid] += 1
        names[sid] = r["user_name"] or sid
    ranked = [
        {"id": sid, "name": names[sid], "sessions": cnt}
        for sid, cnt in counts.items()
    ]
    ranked.sort(key=lambda item: (-item["sessions"], item["name"], item["id"]))
    return ranked[:limit]


def top_investigators(
    store: Any,
    org_id: str,
    start: datetime | str,
    end: datetime | str,
    *,
    limit: int = DEFAULT_TOP_LIMIT,
) -> list[dict[str, Any]]:
    """Rank top investigators by session count using the starter (M12-10 default)."""
    return top_users(store, org_id, start, end, limit=limit)


def top_channels(
    store: Any,
    org_id: str,
    start: datetime | str,
    end: datetime | str,
    *,
    limit: int = DEFAULT_TOP_LIMIT,
) -> list[dict[str, Any]]:
    if limit < 1:
        raise ValueError("limit must be >= 1")
    start_utc, end_utc = validate_window(start, end)
    pg = _unwrap_pg_store(store)
    if pg is not None:
        with pg.connection() as conn:
            rows = conn.execute(
                """
                SELECT
                    slack_channel_id AS id,
                    slack_channel_id AS name,
                    COUNT(*)::bigint AS sessions
                FROM investigations
                WHERE org_id = %s
                  AND started_at >= %s AND started_at < %s
                  AND slack_channel_id IS NOT NULL AND slack_channel_id <> ''
                GROUP BY slack_channel_id
                ORDER BY sessions DESC, name ASC, id ASC
                LIMIT %s
                """,
                (org_id, start_utc, end_utc, limit),
            ).fetchall()
        return [{"id": str(r["id"]), "name": str(r["name"]), "sessions": int(r["sessions"])} for r in rows]

    rows = _in_window(_load_memory_rows(store, org_id), start_utc, end_utc)
    counts: Counter[str] = Counter()
    names: dict[str, str] = {}
    for r in rows:
        cid = r["slack_channel_id"]
        if cid is None:
            continue
        counts[cid] += 1
        names[cid] = r["channel_name"] or cid
    ranked = [
        {"id": cid, "name": names[cid], "sessions": cnt}
        for cid, cnt in counts.items()
    ]
    ranked.sort(key=lambda item: (-item["sessions"], item["name"], item["id"]))
    return ranked[:limit]


def get_analytics_summary(
    store: Any,
    org_id: str,
    start: datetime | str,
    end: datetime | str,
    *,
    top_limit: int = DEFAULT_TOP_LIMIT,
) -> dict[str, Any]:
    """Return every analytics metric for ``[start, end)`` and its previous equal-length window."""
    start_utc, end_utc = validate_window(start, end)
    prev_start, prev_end = previous_window(start_utc, end_utc)
    pg = _unwrap_pg_store(store)
    if pg is not None:
        with pg.transaction():
            metrics = _summary_metrics(store, org_id, start_utc, end_utc, prev_start, prev_end, top_limit)
    else:
        metrics = _summary_metrics(store, org_id, start_utc, end_utc, prev_start, prev_end, top_limit)
    return {
        "org_id": org_id,
        "window": {
            "start": format_utc(start_utc),
            "end": format_utc(end_utc),
            "previous_start": format_utc(prev_start),
            "previous_end": format_utc(prev_end),
        },
        "metrics": metrics,
    }


def _summary_metrics(store, org_id, start_utc, end_utc, prev_start, prev_end, top_limit):
    periods = {"current": (start_utc, end_utc), "previous": (prev_start, prev_end)}
    pg = _unwrap_pg_store(store)
    if pg is not None:
        with pg.connection() as conn:
            rows = conn.execute(
                """SELECT CASE WHEN started_at >= %s THEN 'current' ELSE 'previous' END AS period,
                          COUNT(*) AS sessions, COUNT(NULLIF(starter_id, '')) AS user_sessions,
                          COUNT(DISTINCT NULLIF(starter_id, '')) AS active_users,
                          COUNT(*) FILTER (WHERE origin = 'web') AS web,
                          COUNT(*) FILTER (WHERE origin = 'api') AS api,
                          COUNT(*) FILTER (WHERE origin = 'mcp') AS mcp
                   FROM investigations WHERE org_id = %s AND started_at >= %s AND started_at < %s
                   GROUP BY 1""", (start_utc, org_id, prev_start, end_utc),
            ).fetchall()
        by_period = {row["period"]: row for row in rows}
        basic = {key: {} for key in ("sessions", "active_users", "sessions_per_user", "by_origin")}
        for period in periods:
            row = by_period.get(period, {})
            users, sessions = row.get("active_users", 0), row.get("sessions", 0)
            origins = {origin: row.get(origin, 0) for origin in ("web", "api", "mcp")}
            basic["sessions"][period] = sessions
            basic["active_users"][period] = users
            basic["sessions_per_user"][period] = round(row["user_sessions"] / users, 4) if users else 0.0
            basic["by_origin"][period] = {"slack": sessions - sum(origins.values()), **origins}
    else:
        basic = {
            key: {period: query(store, org_id, *window) for period, window in periods.items()}
            for key, query in (("sessions", count_sessions), ("active_users", count_active_users),
                               ("sessions_per_user", sessions_per_user), ("by_origin", count_sessions_by_origin))
        }
    ranked = {
        "current": top_users(store, org_id, start_utc, end_utc, limit=top_limit),
        "previous": top_users(store, org_id, prev_start, prev_end, limit=top_limit),
    }
    return {
        **basic,
        "new_users": {
            "current": count_new_users(store, org_id, start_utc, end_utc),
            "previous": count_new_users(store, org_id, prev_start, prev_end),
        },
        "top_users": ranked,
        "top_channels": {
            "current": top_channels(store, org_id, start_utc, end_utc, limit=top_limit),
            "previous": top_channels(store, org_id, prev_start, prev_end, limit=top_limit),
        },
        "top_investigators": ranked,
    }


def list_metric_sessions(
    store: Any,
    org_id: str,
    *,
    metric: str | None = "sessions",
    start: datetime | str,
    end: datetime | str,
    sort: str = "-started_at",
    value: str | None = None,
    period: str = "current",
    limit: int | None = None,
    after: tuple[datetime, str] | None = None,
) -> list[dict[str, Any]]:
    """Return the exact sessions behind an analytics metric, sorted by UTC timestamp."""
    if sort not in VALID_SORTS:
        raise ValueError(f"unsupported sort: {sort!r}; expected one of {sorted(VALID_SORTS)}")
    if period not in ("current", "previous"):
        raise ValueError(f"unsupported period: {period!r}; expected 'current' or 'previous'")

    start_utc, end_utc = validate_window(start, end)
    if period == "previous":
        start_utc, end_utc = previous_window(start_utc, end_utc)

    kind, target = _parse_metric_filter(metric, value)
    descending = sort == "-started_at"

    pg = _unwrap_pg_store(store)
    if pg is not None:
        clauses = ["i.org_id = %s", "i.started_at >= %s", "i.started_at < %s"]
        params: list[Any] = [org_id, start_utc, end_utc]
        if kind in ("active_users", "sessions_per_user"):
            clauses.append("i.starter_id IS NOT NULL AND i.starter_id <> ''")
        elif kind == "new_users":
            clauses.append(
                "i.starter_id IN ("
                "SELECT starter_id FROM investigations "
                "WHERE org_id = %s AND starter_id IS NOT NULL AND starter_id <> '' "
                "GROUP BY starter_id "
                "HAVING MIN(started_at) >= %s AND MIN(started_at) < %s"
                ")"
            )
            params.extend([org_id, start_utc, end_utc])
        elif kind == "origin":
            clauses.append("COALESCE(NULLIF(i.origin, ''), 'slack') = %s")
            params.append(target)
        elif kind in ("user", "investigator"):
            clauses.append("i.starter_id = %s")
            params.append(target)
        elif kind == "channel":
            clauses.append("i.slack_channel_id = %s")
            params.append(target)

        order_sql = "i.started_at DESC, i.id DESC" if descending else "i.started_at ASC, i.id ASC"
        if after is not None:
            operator = "<" if descending else ">"
            clauses.append(f"(i.started_at, i.id) {operator} (%s, %s::uuid)")
            params.extend(after)
        sql = (
            "SELECT "
            "  i.id, i.org_id, i.name, i.slack_channel_id, i.alert_record_id, "
            "  i.starter_id, COALESCE(NULLIF(u.email, ''), i.starter_id) AS user_name, "
            "  COALESCE(NULLIF(i.origin, ''), 'slack') AS origin, "
            "  i.started_at "
            "FROM investigations i "
            "LEFT JOIN users u ON u.org_id = i.org_id AND u.id::text = i.starter_id "
            f"WHERE {' AND '.join(clauses)} "
            f"ORDER BY {order_sql}"
        )
        if limit is not None:
            sql += " LIMIT %s"
            params.append(limit)
        with pg.connection() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        return [_format_session_item(_normalize_row(r)) for r in rows]

    all_rows = _load_memory_rows(store, org_id)
    window_rows = _in_window(all_rows, start_utc, end_utc)

    if kind == "sessions":
        filtered = window_rows
    elif kind in ("active_users", "sessions_per_user"):
        filtered = [r for r in window_rows if r["starter_id"] is not None]
    elif kind == "new_users":
        new_ids = _new_user_ids_memory(all_rows, start_utc, end_utc)
        filtered = [r for r in window_rows if r["starter_id"] in new_ids]
    elif kind == "origin":
        filtered = [r for r in window_rows if r["origin"] == target]
    elif kind in ("user", "investigator"):
        filtered = [r for r in window_rows if r["starter_id"] == target]
    elif kind == "channel":
        filtered = [r for r in window_rows if r["slack_channel_id"] == target]
    else:
        raise ValueError(f"unhandled metric kind: {kind!r}")

    if after is not None:
        filtered = [r for r in filtered if ((r["started_at"], r["id"]) < after if descending
                    else (r["started_at"], r["id"]) > after)]
    filtered.sort(key=lambda r: (r["started_at"], r["id"]), reverse=descending)
    return [_format_session_item(r) for r in filtered[:limit]]
