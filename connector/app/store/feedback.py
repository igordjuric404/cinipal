"""Repository functions for per-investigation thumbs feedback (M10-13)."""

import uuid

from . import investigations as store_investigations
from .db import now_utc
from .encrypted import decrypt_text_field, encrypt_text_field

DIRECTIONS = ("up", "down")
SOURCES = ("slack_button", "slack_reaction", "web", "mcp")

_COLS = (
    "id, org_id, investigation_id, session_id, direction, description, user_id, source, "
    "created_at, superseded_by"
)


def validate_signal(direction: str, description: str | None, source: str, user_id: str) -> str | None:
    """Validate one signal and return its normalized description (empty means None)."""
    if direction not in DIRECTIONS:
        raise ValueError(f"bad feedback direction {direction!r}")
    if source not in SOURCES:
        raise ValueError(f"bad feedback source {source!r}")
    if not str(user_id or "").strip():
        raise ValueError("feedback user_id is empty")
    text = None if description is None else str(description).strip()
    if text == "":
        text = None
    if direction == "down" and text is None:
        raise ValueError("thumbs down requires a description")
    return text


def _norm(row: dict, store=None) -> dict:
    description = row.get("description")
    if description is not None and store is not None:
        description = decrypt_text_field(
            store,
            str(row["org_id"]),
            "feedback.description",
            description,
            expected_record_id=str(row["id"]),
        )
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "investigation_id": str(row["investigation_id"]),
        "session_id": str(row["session_id"]) if row.get("session_id") is not None else None,
        "direction": row["direction"],
        "description": description,
        "user_id": row["user_id"],
        "source": row["source"],
        "created_at": row["created_at"],
        "superseded_by": str(row["superseded_by"]) if row.get("superseded_by") is not None else None,
    }


def _same_signal(row: dict, direction: str, description: str | None) -> bool:
    return row["direction"] == direction and (row.get("description") or None) == description


def _memory_current(store, org_id: str, investigation_id: str, user_id: str) -> dict | None:
    rows = [
        row for row in store.db.feedback.values()
        if row["org_id"] == org_id
        and row["investigation_id"] == investigation_id
        and row["user_id"] == user_id
        and row.get("superseded_by") is None
    ]
    rows.sort(key=lambda row: row["created_at"])
    return rows[-1] if rows else None


def record_feedback(
    store,
    org_id: str,
    *,
    investigation_id: str,
    user_id: str,
    direction: str,
    source: str,
    session_id: str | None = None,
    description: str | None = None,
) -> dict:
    """Record one user's current signal, replacing a changed earlier vote.

    The replacement is a new row; the old row remains in the table with `superseded_by`
    pointing at the new row. Repeating the unchanged current vote is idempotent and writes
    no duplicate. The returned row has `created` and `replaced` metadata in addition to
    the stored columns.
    """
    user_id = str(user_id or "").strip()
    investigation_id = str(investigation_id or "")
    session_id = str(session_id) if session_id is not None else None
    description = validate_signal(direction, description, source, user_id)
    investigation = store_investigations.get_investigation(store, org_id, investigation_id)
    if investigation is None:
        raise KeyError(f"unknown investigation {investigation_id}")
    feedback_id = str(uuid.uuid4())
    stored_description = (
        None if description is None
        else encrypt_text_field(store, org_id, "feedback.description", feedback_id, description)
    )

    if store.is_memory:
        with store.db.lock:
            current = _memory_current(store, org_id, investigation_id, user_id)
            if current and _same_signal(_norm(current, store), direction, description):
                out = _norm(current, store)
                out.update(created=False, replaced=False)
                return out
            now = now_utc()
            row = {
                "id": feedback_id,
                "org_id": org_id,
                "investigation_id": investigation_id,
                "session_id": session_id,
                "direction": direction,
                "description": stored_description,
                "user_id": user_id,
                "source": source,
                "created_at": now,
                "superseded_by": None,
            }
            if current is not None:
                current["superseded_by"] = feedback_id
            store.db.feedback[feedback_id] = row
            out = _norm(row, store)
            out.update(created=True, replaced=current is not None)
            return out

    with store.connection() as conn:
        with conn.transaction():
            # Double clicks often arrive in parallel. Serialize the read/replace/insert for
            # one voter and investigation, so the second click sees the first row instead of
            # losing to the partial unique index.
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"{org_id}|{investigation_id}|{user_id}",),
            )
            current = conn.execute(
                f"""
                SELECT {_COLS}
                FROM feedback
                WHERE org_id = %s AND investigation_id = %s AND user_id = %s AND superseded_by IS NULL
                ORDER BY created_at DESC
                LIMIT 1
                FOR UPDATE
                """,
                (org_id, investigation_id, user_id),
            ).fetchone()
            if current and _same_signal(_norm(current, store), direction, description):
                out = _norm(current, store)
                out.update(created=False, replaced=False)
                return out
            if current is not None:
                conn.execute(
                    "UPDATE feedback SET superseded_by = %s WHERE id = %s",
                    (feedback_id, current["id"]),
                )
            row = conn.execute(
                f"""
                INSERT INTO feedback
                    (id, org_id, investigation_id, session_id, direction, description, user_id, source)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING {_COLS}
                """,
                (
                    feedback_id, org_id, investigation_id, session_id, direction,
                    stored_description, user_id, source,
                ),
            ).fetchone()
    out = _norm(row, store)
    out.update(created=True, replaced=current is not None)
    return out


def get_feedback(store, org_id: str, feedback_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.feedback.get(feedback_id)
            return _norm(row, store) if row and row["org_id"] == org_id else None
    with store.connection() as conn:
        row = conn.execute(
            f"SELECT {_COLS} FROM feedback WHERE org_id = %s AND id = %s",
            (org_id, feedback_id),
        ).fetchone()
    return _norm(row, store) if row else None


def list_feedback(
    store,
    org_id: str,
    *,
    investigation_id: str | None = None,
    user_id: str | None = None,
    include_superseded: bool = True,
) -> list[dict]:
    """Feedback rows, oldest first. By default history rows are included."""
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm(row, store) for row in store.db.feedback.values()
                if row["org_id"] == org_id
                and (investigation_id is None or row["investigation_id"] == investigation_id)
                and (user_id is None or row["user_id"] == user_id)
                and (include_superseded or row.get("superseded_by") is None)
            ]
            rows.sort(key=lambda row: row["created_at"])
            return rows

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if investigation_id is not None:
        clauses.append("investigation_id = %s")
        params.append(investigation_id)
    if user_id is not None:
        clauses.append("user_id = %s")
        params.append(user_id)
    if not include_superseded:
        clauses.append("superseded_by IS NULL")
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT {_COLS} FROM feedback WHERE {' AND '.join(clauses)} ORDER BY created_at",
            params,
        ).fetchall()
    return [_norm(row, store) for row in rows]


def investigation_lineage_ids(store, org_id: str, investigation_id: str) -> list[str]:
    """The investigation's re-run chain, using `parent_investigation_id` until M07-07 lands.

    The result includes ancestors and descendants. Follow-up links are not perfect re-run
    lineage, but they are the durable parent link available today; M07-07 can replace this
    reader without changing the feedback rows.
    """
    rows = store_investigations.list_investigations(store, org_id)
    by_id = {row["id"]: row for row in rows}
    if investigation_id not in by_id:
        return []

    ancestors: list[str] = []
    seen = {investigation_id}
    current = by_id[investigation_id]
    while current.get("parent_investigation_id"):
        parent_id = current["parent_investigation_id"]
        if parent_id in seen or parent_id not in by_id:
            break
        ancestors.append(parent_id)
        seen.add(parent_id)
        current = by_id[parent_id]
    root_id = ancestors[-1] if ancestors else investigation_id

    children: dict[str, list[str]] = {}
    for row in rows:
        parent = row.get("parent_investigation_id")
        if parent:
            children.setdefault(parent, []).append(row["id"])
    created = {row["id"]: row["created_at"] for row in rows}
    for ids in children.values():
        ids.sort(key=lambda item: (created[item], item))

    lineage: list[str] = []
    visiting: set[str] = set()

    def walk(item_id: str) -> None:
        if item_id in visiting:
            return
        visiting.add(item_id)
        lineage.append(item_id)
        for child_id in children.get(item_id, []):
            walk(child_id)

    walk(root_id)
    return lineage


def list_lineage_feedback(store, org_id: str, investigation_id: str) -> list[dict]:
    """All feedback rows across the investigation's lineage, oldest first.

    Each row keeps its own `investigation_id`, so feedback given for the first run remains
    attributed to that run while a reader of a later re-investigation can still see it.
    """
    rows: list[dict] = []
    for item_id in investigation_lineage_ids(store, org_id, investigation_id):
        rows.extend(list_feedback(store, org_id, investigation_id=item_id))
    rows.sort(key=lambda row: row["created_at"])
    return rows
