"""Repository functions for issues, their investigation links and `issue_create` proposals (M10-12)."""

import uuid
from typing import Callable

from .db import now_utc

_ISSUE_COLS = "id, org_id, title, component, status, root_cause_summary, created_at, updated_at"
_LINK_COLS = "org_id, issue_id, investigation_id, match_reason, linked_by, created_at"
_PROPOSAL_COLS = (
    "id, org_id, kind, investigation_id, slack_channel_id, slack_ts, root_cause_ts, title, component, "
    "root_cause_summary, state, issue_id, decided_by, decided_at, created_at"
)
_UUID_COLS = ("id", "org_id", "issue_id", "investigation_id")


def _norm(row: dict | None) -> dict | None:
    if row is None:
        return None
    return {k: str(v) if k in _UUID_COLS and v is not None else v for k, v in row.items()}


def list_unresolved_issues(store, org_id: str, component: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            return _memory_unresolved(store, org_id, component)
    with store.connection() as conn:
        return _pg_unresolved(conn, org_id, component)


def _memory_unresolved(store, org_id: str, component: str) -> list[dict]:
    return [
        dict(i) for i in store.db.issues.values()
        if i["org_id"] == org_id and i["component"] == component and i["status"] != "resolved"
    ]


def _pg_unresolved(conn, org_id: str, component: str) -> list[dict]:
    rows = conn.execute(
        f"SELECT {_ISSUE_COLS} FROM issues "
        "WHERE org_id = %s AND component = %s AND status <> 'resolved' ORDER BY created_at",
        (org_id, component),
    ).fetchall()
    return [_norm(r) for r in rows]


def list_issues(store, org_id: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            return [dict(i) for i in store.db.issues.values() if i["org_id"] == org_id]
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT {_ISSUE_COLS} FROM issues WHERE org_id = %s ORDER BY created_at", (org_id,)
        ).fetchall()
    return [_norm(r) for r in rows]


def link_investigation(
    store, org_id: str, issue_id: str, investigation_id: str, *, match_reason: str, linked_by: str
) -> None:
    """Link once: a second call for the same pair keeps the first link."""
    args = (org_id, issue_id, investigation_id, match_reason, linked_by)
    if store.is_memory:
        with store.db.lock:
            _memory_link(store, *args)
        return
    with store.connection() as conn:
        _pg_link(conn, *args)


def _memory_link(store, org_id, issue_id, investigation_id, match_reason, linked_by) -> None:
    issue = store.db.issues.get(issue_id)
    inv = store.db.investigations.get(investigation_id)
    if not issue or issue["org_id"] != org_id or not inv or inv["org_id"] != org_id:
        raise ValueError("the issue and the investigation must belong to the org")
    store.db.issue_links.setdefault((issue_id, investigation_id), {
        "org_id": org_id, "issue_id": issue_id, "investigation_id": investigation_id,
        "match_reason": match_reason, "linked_by": linked_by, "created_at": now_utc(),
    })


def _pg_link(conn, org_id, issue_id, investigation_id, match_reason, linked_by) -> None:
    owned = conn.execute(
        "SELECT 1 FROM issues i, investigations v WHERE i.org_id = %s AND i.id = %s AND v.org_id = %s AND v.id = %s",
        (org_id, issue_id, org_id, investigation_id),
    ).fetchone()
    if not owned:
        raise ValueError("the issue and the investigation must belong to the org")
    conn.execute(
        f"INSERT INTO issue_links ({_LINK_COLS}) VALUES (%s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (issue_id, investigation_id) DO NOTHING",
        (org_id, issue_id, investigation_id, match_reason, linked_by, now_utc()),
    )


def list_links(store, org_id: str, *, investigation_id: str) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            return [
                dict(r) for r in store.db.issue_links.values()
                if r["org_id"] == org_id and r["investigation_id"] == investigation_id
            ]
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT {_LINK_COLS} FROM issue_links WHERE org_id = %s AND investigation_id = %s ORDER BY created_at",
            (org_id, investigation_id),
        ).fetchall()
    return [_norm(r) for r in rows]


def unlink_investigation(store, org_id: str, issue_id: str, investigation_id: str) -> bool:
    """True when a link was removed."""
    if store.is_memory:
        with store.db.lock:
            row = store.db.issue_links.get((issue_id, investigation_id))
            if not row or row["org_id"] != org_id:
                return False
            del store.db.issue_links[(issue_id, investigation_id)]
            return True
    with store.connection() as conn:
        cur = conn.execute(
            "DELETE FROM issue_links WHERE org_id = %s AND issue_id = %s AND investigation_id = %s",
            (org_id, issue_id, investigation_id),
        )
        return cur.rowcount > 0


def create_proposal(
    store,
    org_id: str,
    *,
    investigation_id: str,
    slack_channel_id: str,
    root_cause_ts: str,
    title: str,
    component: str,
    root_cause_summary: str,
) -> dict:
    row = {
        "id": str(uuid.uuid4()), "org_id": org_id, "kind": "issue_create", "investigation_id": investigation_id,
        "slack_channel_id": slack_channel_id, "slack_ts": "", "root_cause_ts": root_cause_ts, "title": title,
        "component": component, "root_cause_summary": root_cause_summary, "state": "proposed",
        "issue_id": None, "decided_by": None, "decided_at": None, "created_at": now_utc(),
    }
    if store.is_memory:
        with store.db.lock:
            store.db.issue_proposals[row["id"]] = row
            return dict(row)
    with store.connection() as conn:
        saved = conn.execute(
            f"INSERT INTO issue_proposals ({_PROPOSAL_COLS}) VALUES ({', '.join(['%s'] * len(row))}) "
            f"RETURNING {_PROPOSAL_COLS}",
            tuple(row.values()),
        ).fetchone()
    return _norm(saved)


def get_proposal(store, org_id: str, proposal_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.issue_proposals.get(proposal_id)
            return dict(row) if row and row["org_id"] == org_id else None
    with store.connection() as conn:
        row = conn.execute(
            f"SELECT {_PROPOSAL_COLS} FROM issue_proposals WHERE org_id = %s AND id = %s", (org_id, proposal_id)
        ).fetchone()
    return _norm(row)


def set_proposal_ts(store, org_id: str, proposal_id: str, slack_ts: str) -> None:
    if store.is_memory:
        with store.db.lock:
            store.db.issue_proposals[proposal_id]["slack_ts"] = slack_ts
        return
    with store.connection() as conn:
        conn.execute(
            "UPDATE issue_proposals SET slack_ts = %s WHERE org_id = %s AND id = %s", (slack_ts, org_id, proposal_id)
        )


def reject_proposal(store, org_id: str, proposal_id: str, *, decided_by: str) -> bool:
    """True when this call decided it; False when it was already decided or does not exist."""
    if store.is_memory:
        with store.db.lock:
            row = store.db.issue_proposals.get(proposal_id)
            if not row or row["org_id"] != org_id or row["state"] != "proposed":
                return False
            row.update(state="rejected", decided_by=decided_by, decided_at=now_utc())
            return True
    with store.connection() as conn:
        cur = conn.execute(
            "UPDATE issue_proposals SET state = 'rejected', decided_by = %s, decided_at = %s "
            "WHERE org_id = %s AND id = %s AND state = 'proposed'",
            (decided_by, now_utc(), org_id, proposal_id),
        )
        return cur.rowcount > 0


def approve_proposal(
    store,
    org_id: str,
    proposal_id: str,
    *,
    decided_by: str,
    find_match: Callable[[dict, list[dict]], tuple[dict, str] | None],
) -> dict | None:
    """Create the issue and link the investigation, in one step.

    An issue for the same cause may have been created since the proposal was posted, so
    `find_match(proposal, unresolved issues)` runs again, one approval per org at a time. A match
    is linked and no issue is created. Returns {"issue", "created"}, or None when the
    proposal was already decided or does not exist."""
    if store.is_memory:
        with store.db.lock:
            prop = store.db.issue_proposals.get(proposal_id)
            if not prop or prop["org_id"] != org_id or prop["state"] != "proposed":
                return None
            match = find_match(dict(prop), _memory_unresolved(store, org_id, prop["component"]))
            issue, reason = match or (_new_issue(prop), f"issue created from this investigation by {decided_by}")
            if match is None:
                store.db.issues[issue["id"]] = issue
            _memory_link(store, org_id, issue["id"], prop["investigation_id"], reason, "person")
            prop.update(state="approved", issue_id=issue["id"], decided_by=decided_by, decided_at=now_utc())
            return {"issue": dict(issue), "created": match is None}

    with store.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('issue_create:' || %s, 0))", (org_id,))
        prop = _norm(conn.execute(
            f"SELECT {_PROPOSAL_COLS} FROM issue_proposals "
            "WHERE org_id = %s AND id = %s AND state = 'proposed' FOR UPDATE",
            (org_id, proposal_id),
        ).fetchone())
        if prop is None:
            return None
        match = find_match(prop, _pg_unresolved(conn, org_id, prop["component"]))
        issue, reason = match or (_new_issue(prop), f"issue created from this investigation by {decided_by}")
        if match is None:
            conn.execute(
                f"INSERT INTO issues ({_ISSUE_COLS}) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", tuple(issue.values())
            )
        _pg_link(conn, org_id, issue["id"], prop["investigation_id"], reason, "person")
        conn.execute(
            "UPDATE issue_proposals SET state = 'approved', issue_id = %s, decided_by = %s, decided_at = %s "
            "WHERE org_id = %s AND id = %s",
            (issue["id"], decided_by, now_utc(), org_id, proposal_id),
        )
    return {"issue": issue, "created": match is None}


def _new_issue(prop: dict) -> dict:
    ts = now_utc()
    return {
        "id": str(uuid.uuid4()), "org_id": prop["org_id"], "title": prop["title"], "component": prop["component"],
        "status": "open", "root_cause_summary": prop["root_cause_summary"], "created_at": ts, "updated_at": ts,
    }
