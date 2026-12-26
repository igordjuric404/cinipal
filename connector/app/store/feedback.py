"""Repository functions for investigation thumbs feedback and re-investigation lineage (M10-13, M07-10)."""

from collections import deque
from datetime import datetime, timezone
import uuid

from ..messages import redact_all
from . import events as store_events
from .db import now_utc, str_uuid, to_iso

FEEDBACK_DIRECTIONS: tuple[str, ...] = ("up", "down")
FEEDBACK_SOURCES: tuple[str, ...] = ("slack_button", "slack_reaction", "web", "mcp")
FEEDBACK_COMMENT_MAX = 2000
_SLACK_SOURCES = frozenset({"slack_button", "slack_reaction"})


class FeedbackValidationError(ValueError):
    """Raised when a feedback signal fails direction, source, user, or description validation."""


def _norm_feedback(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "session_id": str_uuid(row.get("session_id")),
        "direction": row["direction"],
        "description": row.get("description"),
        "user_id": row["user_id"],
        "source": row["source"],
        "created_at": to_iso(row["created_at"]) if row.get("created_at") is not None else None,
        "superseded_by": str_uuid(row.get("superseded_by")),
    }


def _norm_lineage(row: dict) -> dict:
    return {
        "org_id": str(row["org_id"]),
        "parent_id": str(row["parent_id"]),
        "child_id": str(row["child_id"]),
        "created_at": to_iso(row["created_at"]) if row.get("created_at") is not None else None,
    }


def validate_feedback_input(
    *,
    investigation_id: str,
    user_id: str,
    direction: str,
    source: str,
    description: str | None = None,
) -> str | None:
    """Validate feedback fields and return the normalized description (or None)."""
    if not isinstance(investigation_id, str) or not investigation_id.strip():
        raise FeedbackValidationError("investigation_id is required")
    if not isinstance(user_id, str) or not user_id.strip():
        raise FeedbackValidationError("user_id is required")
    if direction not in FEEDBACK_DIRECTIONS:
        raise FeedbackValidationError(f"invalid direction: {direction!r}; expected one of {FEEDBACK_DIRECTIONS}")
    if source not in FEEDBACK_SOURCES:
        raise FeedbackValidationError(f"invalid source: {source!r}; expected one of {FEEDBACK_SOURCES}")
    clean_desc: str | None = None
    if description is not None:
        if not isinstance(description, str):
            raise FeedbackValidationError("description must be a string or None")
        stripped = description.strip()
        if stripped:
            redacted = str(redact_all(stripped)).strip()
            clean_desc = redacted[:FEEDBACK_COMMENT_MAX] if redacted else None
    # Slack thumbs-down requires a written description (M10-13). Web and MCP may omit it (M07-10).
    if direction == "down" and source in _SLACK_SOURCES and not clean_desc:
        raise FeedbackValidationError("a non-empty description is required for thumbs down feedback")
    return clean_desc


def _clean_optional_uuid(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return str(uuid.UUID(text))
    except ValueError:
        return None


def record_feedback(
    store,
    org_id: str,
    investigation_id: str,
    *,
    user_id: str,
    direction: str,
    source: str,
    description: str | None = None,
    session_id: str | None = None,
) -> dict:
    """Record a thumbs-up or thumbs-down signal for (org_id, investigation_id, user_id).

    Idempotency:
    - One current signal (`superseded_by IS NULL`) per user per investigation.
    - Repeating the exact same direction and description returns the existing current row.
    - Changing the vote (direction or description) inserts a new current row and marks the
      previous current row's `superseded_by` with the new row's id, keeping history intact.
    """
    clean_desc = validate_feedback_input(
        investigation_id=investigation_id,
        user_id=user_id,
        direction=direction,
        source=source,
        description=description,
    )
    clean_user = user_id.strip()
    clean_inv = investigation_id.strip()
    clean_session = _clean_optional_uuid(session_id)

    if store.is_memory:
        now = now_utc()
        with store.db.lock:
            current = None
            for row in store.db.feedback.values():
                if (
                    row["org_id"] == org_id
                    and row["investigation_id"] == clean_inv
                    and row["user_id"] == clean_user
                    and row["superseded_by"] is None
                ):
                    current = row
                    break
            if current is not None:
                if current["direction"] == direction and current["description"] == clean_desc:
                    return _norm_feedback(current)
            new_id = str(uuid.uuid4())
            new_row = {
                "id": new_id,
                "org_id": org_id,
                "investigation_id": clean_inv,
                "session_id": clean_session,
                "direction": direction,
                "description": clean_desc,
                "user_id": clean_user,
                "source": source,
                "created_at": now,
                "superseded_by": None,
            }
            if current is not None:
                current["superseded_by"] = new_id
            store.db.feedback[new_id] = new_row
            _append_feedback_event(
                store,
                org_id=org_id,
                investigation_id=clean_inv,
                feedback_id=new_id,
                user_id=clean_user,
                vote=direction,
                comment=clean_desc,
                previous_vote=current["direction"] if current is not None else None,
                previous_comment=current["description"] if current is not None else None,
                source=source,
                created_at=now,
            )
            return _norm_feedback(new_row)

    new_id = str(uuid.uuid4())
    now = now_utc()
    with store.connection() as conn:
        with conn.transaction():
            # Lock the investigation even for a user's first vote, when no vote row exists.
            conn.execute(
                "SELECT id FROM investigations WHERE org_id = %s AND id = %s FOR NO KEY UPDATE",
                (org_id, clean_inv),
            )
            current = conn.execute(
                """
                SELECT id, org_id, investigation_id, session_id, direction,
                       description, user_id, source, created_at, superseded_by
                FROM feedback
                WHERE org_id = %s
                  AND investigation_id = %s
                  AND user_id = %s
                  AND superseded_by IS NULL
                FOR UPDATE
                """,
                (org_id, clean_inv, clean_user),
            ).fetchone()
            if current is not None:
                if current["direction"] == direction and current["description"] == clean_desc:
                    return _norm_feedback(current)
                # Insert with temporary self-reference so the partial unique index
                # (WHERE superseded_by IS NULL) and FK are both satisfied atomically.
                conn.execute(
                    """
                    INSERT INTO feedback (
                        id, org_id, investigation_id, session_id, direction,
                        description, user_id, source, created_at, superseded_by
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        new_id,
                        org_id,
                        clean_inv,
                        clean_session,
                        direction,
                        clean_desc,
                        clean_user,
                        source,
                        now,
                        new_id,
                    ),
                )
                conn.execute(
                    """
                    UPDATE feedback
                    SET superseded_by = %s
                    WHERE id = %s AND org_id = %s
                    """,
                    (new_id, current["id"], org_id),
                )
                row = conn.execute(
                    """
                    UPDATE feedback
                    SET superseded_by = NULL
                    WHERE id = %s AND org_id = %s
                    RETURNING id, org_id, investigation_id, session_id, direction,
                              description, user_id, source, created_at, superseded_by
                    """,
                    (new_id, org_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    INSERT INTO feedback (
                        id, org_id, investigation_id, session_id, direction,
                        description, user_id, source, created_at, superseded_by
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NULL)
                    RETURNING id, org_id, investigation_id, session_id, direction,
                              description, user_id, source, created_at, superseded_by
                    """,
                    (
                        new_id,
                        org_id,
                        clean_inv,
                        clean_session,
                        direction,
                        clean_desc,
                        clean_user,
                        source,
                        now,
                    ),
                ).fetchone()
            _insert_feedback_event_pg(
                conn,
                org_id=org_id,
                investigation_id=clean_inv,
                feedback_id=new_id,
                user_id=clean_user,
                vote=direction,
                comment=clean_desc,
                previous_vote=current["direction"] if current is not None else None,
                previous_comment=current["description"] if current is not None else None,
                source=source,
                created_at=now,
            )
    return _norm_feedback(row)


def _norm_feedback_event(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "feedback_id": str_uuid(row.get("feedback_id")),
        "user_id": row["user_id"],
        "vote": row["vote"],
        "comment": row.get("comment"),
        "previous_vote": row.get("previous_vote"),
        "previous_comment": row.get("previous_comment"),
        "source": row.get("source"),
        "created_at": to_iso(row["created_at"]) if row.get("created_at") is not None else None,
    }


def _append_feedback_event(
    store,
    *,
    org_id: str,
    investigation_id: str,
    feedback_id: str,
    user_id: str,
    vote: str,
    comment: str | None,
    previous_vote: str | None,
    previous_comment: str | None,
    source: str,
    created_at,
) -> dict:
    event = {
        "id": str(uuid.uuid4()),
        "org_id": org_id,
        "investigation_id": investigation_id,
        "feedback_id": feedback_id,
        "user_id": user_id,
        "vote": vote,
        "comment": comment,
        "previous_vote": previous_vote,
        "previous_comment": previous_comment,
        "source": source,
        "created_at": created_at,
    }
    store.db.feedback_events.append(event)
    return _norm_feedback_event(event)


def _insert_feedback_event_pg(
    conn,
    *,
    org_id: str,
    investigation_id: str,
    feedback_id: str,
    user_id: str,
    vote: str,
    comment: str | None,
    previous_vote: str | None,
    previous_comment: str | None,
    source: str,
    created_at,
) -> None:
    conn.execute(
        """
        INSERT INTO feedback_events (
            org_id, investigation_id, feedback_id, user_id, vote, comment,
            previous_vote, previous_comment, source, created_at
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            org_id,
            investigation_id,
            feedback_id,
            user_id,
            vote,
            comment,
            previous_vote,
            previous_comment,
            source,
            created_at,
        ),
    )


def list_feedback_events(store, org_id: str, investigation_id: str) -> list[dict]:
    """List append-only feedback vote events for one investigation, oldest first."""
    if store.is_memory:
        with store.db.lock:
            rows = [
                row
                for row in store.db.feedback_events
                if row["org_id"] == org_id and row["investigation_id"] == investigation_id
            ]
        rows.sort(key=lambda r: (r["created_at"], r["id"]))
        return [_norm_feedback_event(r) for r in rows]

    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, investigation_id, feedback_id, user_id, vote, comment,
                   previous_vote, previous_comment, source, created_at
            FROM feedback_events
            WHERE org_id = %s AND investigation_id = %s
            ORDER BY created_at ASC, id ASC
            """,
            (org_id, investigation_id),
        ).fetchall()
    return [_norm_feedback_event(r) for r in rows]


def get_feedback(store, org_id: str, feedback_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.feedback.get(feedback_id)
            if not row or row["org_id"] != org_id:
                return None
            return _norm_feedback(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, investigation_id, session_id, direction,
                   description, user_id, source, created_at, superseded_by
            FROM feedback
            WHERE org_id = %s AND id = %s
            """,
            (org_id, feedback_id),
        ).fetchone()
    return _norm_feedback(row) if row is not None else None


def get_user_feedback(store, org_id: str, investigation_id: str, user_id: str) -> dict | None:
    """Return the user's current (non-superseded) feedback row for an investigation."""
    if store.is_memory:
        with store.db.lock:
            for row in store.db.feedback.values():
                if (
                    row["org_id"] == org_id
                    and row["investigation_id"] == investigation_id
                    and row["user_id"] == user_id
                    and row["superseded_by"] is None
                ):
                    return _norm_feedback(row)
            return None

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, investigation_id, session_id, direction,
                   description, user_id, source, created_at, superseded_by
            FROM feedback
            WHERE org_id = %s
              AND investigation_id = %s
              AND user_id = %s
              AND superseded_by IS NULL
            """,
            (org_id, investigation_id, user_id),
        ).fetchone()
    return _norm_feedback(row) if row is not None else None


def list_feedback(
    store,
    org_id: str,
    investigation_id: str,
    *,
    include_history: bool = False,
) -> list[dict]:
    """List feedback rows for a single investigation, oldest first."""
    if store.is_memory:
        with store.db.lock:
            rows = [
                row
                for row in store.db.feedback.values()
                if row["org_id"] == org_id
                and row["investigation_id"] == investigation_id
                and (include_history or row["superseded_by"] is None)
            ]
        rows.sort(key=lambda r: (r["created_at"], r["id"]))
        return [_norm_feedback(r) for r in rows]

    sql = """
        SELECT id, org_id, investigation_id, session_id, direction,
               description, user_id, source, created_at, superseded_by
        FROM feedback
        WHERE org_id = %s AND investigation_id = %s
    """
    if not include_history:
        sql += " AND superseded_by IS NULL"
    sql += " ORDER BY created_at ASC, id ASC"
    with store.connection() as conn:
        rows = conn.execute(sql, (org_id, investigation_id)).fetchall()
    return [_norm_feedback(r) for r in rows]


def list_feedback_signals(
    store,
    org_id: str,
    *,
    direction: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> list[dict]:
    """Current signals across all investigations, newest first (M10-14).

    `since` and `until` are inclusive; a time without a zone is UTC.
    """
    if direction is not None and direction not in FEEDBACK_DIRECTIONS:
        raise FeedbackValidationError(f"invalid direction: {direction!r}; expected one of {FEEDBACK_DIRECTIONS}")
    since, until = (t.replace(tzinfo=timezone.utc) if t and t.tzinfo is None else t for t in (since, until))

    if store.is_memory:
        with store.db.lock:
            rows = []
            for row in store.db.feedback.values():
                inv = store.db.investigations.get(row["investigation_id"])
                if (
                    row["org_id"] == org_id
                    and row["superseded_by"] is None
                    and inv is not None
                    and inv["org_id"] == org_id
                    and (direction is None or row["direction"] == direction)
                    and (since is None or row["created_at"] >= since)
                    and (until is None or row["created_at"] <= until)
                ):
                    rows.append({
                        **row,
                        "investigation_status": inv["status"],
                        "parent_investigation_id": inv.get("parent_investigation_id"),
                    })
        rows.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
    else:
        clauses = ["f.org_id = %s", "f.superseded_by IS NULL"]
        params: list = [org_id]
        for clause, value in (
            ("f.direction = %s", direction),
            ("f.created_at >= %s", since),
            ("f.created_at <= %s", until),
        ):
            if value is not None:
                clauses.append(clause)
                params.append(value)
        with store.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT f.id, f.org_id, f.investigation_id, f.session_id, f.direction,
                       f.description, f.user_id, f.source, f.created_at, f.superseded_by,
                       i.status AS investigation_status, i.parent_investigation_id
                FROM feedback f
                JOIN investigations i ON i.id = f.investigation_id AND i.org_id = f.org_id
                WHERE {' AND '.join(clauses)}
                ORDER BY f.created_at DESC, f.id DESC
                """,
                params,
            ).fetchall()

    alert_names: dict[str, str] = {}
    for event in store_events.list_events(store, org_id, event_type="investigate_input"):
        if event["investigation_id"] and event["data"].get("alert_rule"):
            alert_names[str(event["investigation_id"])] = event["data"]["alert_rule"]
    return [
        {
            **_norm_feedback(row),
            "alert_name": alert_names.get(str(row["investigation_id"])),
            "investigation_status": row["investigation_status"],
            "parent_investigation_id": str_uuid(row["parent_investigation_id"]),
        }
        for row in rows
    ]


def link_investigation_lineage(store, org_id: str, parent_id: str, child_id: str) -> dict:
    """Record a parent -> child re-investigation link in investigation_lineage."""
    if not parent_id or not child_id:
        raise FeedbackValidationError("parent_id and child_id are required")
    if parent_id == child_id:
        raise FeedbackValidationError("parent_id and child_id must be distinct")

    if store.is_memory:
        now = now_utc()
        key = (org_id, parent_id, child_id)
        with store.db.lock:
            existing = store.db.investigation_lineage.get(key)
            if existing is not None:
                return _norm_lineage(existing)
            row = {
                "org_id": org_id,
                "parent_id": parent_id,
                "child_id": child_id,
                "created_at": now,
            }
            store.db.investigation_lineage[key] = row
            return _norm_lineage(row)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO investigation_lineage (org_id, parent_id, child_id)
            VALUES (%s, %s, %s)
            ON CONFLICT (org_id, parent_id, child_id) DO UPDATE
                SET parent_id = EXCLUDED.parent_id
            RETURNING org_id, parent_id, child_id, created_at
            """,
            (org_id, parent_id, child_id),
        ).fetchone()
    return _norm_lineage(row)


def _lineage_edges(store, org_id: str) -> list[tuple[str, str]]:
    """Return all (parent_id, child_id) edges for an org from investigation_lineage and investigations."""
    edges: set[tuple[str, str]] = set()
    if store.is_memory:
        with store.db.lock:
            for row in store.db.investigation_lineage.values():
                if row["org_id"] == org_id:
                    edges.add((str(row["parent_id"]), str(row["child_id"])))
            for inv in store.db.investigations.values():
                if inv["org_id"] == org_id and inv.get("parent_investigation_id"):
                    edges.add((str(inv["parent_investigation_id"]), str(inv["id"])))
        return sorted(edges)

    with store.connection() as conn:
        lineage_rows = conn.execute(
            """
            SELECT parent_id, child_id
            FROM investigation_lineage
            WHERE org_id = %s
            """,
            (org_id,),
        ).fetchall()
        for r in lineage_rows:
            edges.add((str(r["parent_id"]), str(r["child_id"])))
        inv_rows = conn.execute(
            """
            SELECT parent_investigation_id, id
            FROM investigations
            WHERE org_id = %s AND parent_investigation_id IS NOT NULL
            """,
            (org_id,),
        ).fetchall()
        for r in inv_rows:
            edges.add((str(r["parent_investigation_id"]), str(r["id"])))
    return sorted(edges)


def get_investigation_lineage(store, org_id: str, investigation_id: str) -> dict:
    """Walk ancestors and descendants of `investigation_id` across re-investigations."""
    edges = _lineage_edges(store, org_id)
    parents_of: dict[str, list[str]] = {}
    children_of: dict[str, list[str]] = {}
    for parent_id, child_id in edges:
        parents_of.setdefault(child_id, []).append(parent_id)
        children_of.setdefault(parent_id, []).append(child_id)

    ancestors: list[str] = []
    seen_anc = {investigation_id}
    queue: deque[str] = deque([investigation_id])
    while queue:
        cur = queue.popleft()
        for p in parents_of.get(cur, ()):
            if p not in seen_anc:
                seen_anc.add(p)
                ancestors.append(p)
                queue.append(p)
    # Order ancestors oldest-first (furthest ancestor first).
    ancestors.reverse()

    descendants: list[str] = []
    seen_desc = {investigation_id}
    queue = deque([investigation_id])
    while queue:
        cur = queue.popleft()
        for c in children_of.get(cur, ()):
            if c not in seen_desc:
                seen_desc.add(c)
                descendants.append(c)
                queue.append(c)

    all_ids = [*ancestors, investigation_id, *descendants]
    return {
        "investigation_id": investigation_id,
        "ancestors": ancestors,
        "descendants": descendants,
        "all_ids": all_ids,
    }


def list_feedback_for_lineage(
    store,
    org_id: str,
    investigation_id: str,
    *,
    include_history: bool = False,
) -> list[dict]:
    """Return feedback across an investigation and all its linked re-investigations.

    Each returned row keeps its original `investigation_id` so earlier feedback remains
    attributable to the first investigation while visible from any re-investigation.
    """
    lineage = get_investigation_lineage(store, org_id, investigation_id)
    inv_ids = lineage["all_ids"]
    if not inv_ids:
        return []

    if store.is_memory:
        id_set = set(inv_ids)
        with store.db.lock:
            rows = [
                row
                for row in store.db.feedback.values()
                if row["org_id"] == org_id
                and row["investigation_id"] in id_set
                and (include_history or row["superseded_by"] is None)
            ]
        rows.sort(key=lambda r: (r["created_at"], r["id"]))
        return [_norm_feedback(r) for r in rows]

    sql = """
        SELECT id, org_id, investigation_id, session_id, direction,
               description, user_id, source, created_at, superseded_by
        FROM feedback
        WHERE org_id = %s AND investigation_id = ANY(%s)
    """
    if not include_history:
        sql += " AND superseded_by IS NULL"
    sql += " ORDER BY created_at ASC, id ASC"
    with store.connection() as conn:
        rows = conn.execute(sql, (org_id, inv_ids)).fetchall()
    return [_norm_feedback(r) for r in rows]
