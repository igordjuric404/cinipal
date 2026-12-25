"""Repository functions for issues and deterministic investigation-to-issue matching."""

import re
import uuid

from .db import now_utc
from .encrypted import decrypt_text_field, encrypt_text_field

ISSUE_STATUSES = ("open", "fix_in_progress", "resolved")
LINKED_BY = ("agent", "person")

_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "because", "by", "due", "for", "from",
    "in", "into", "is", "it", "its", "of", "on", "or", "since", "so", "that", "the", "then",
    "these", "this", "those", "to", "was", "were", "when", "while", "with",
    # Function-like words that often differ only because two reports phrase the same cause differently.
    "back", "them", "itself", "can", "cannot", "could", "would", "should", "may", "might",
}

# Canonical forms for close synonyms in incident language. Failure classes stay distinct:
# an outage/down synonym never canonicalizes to rate limiting, for example.
_CANONICAL_TOKENS = {
    "old": "stale",
    "outdated": "stale",
    "outage": "down",
    "offline": "down",
    "unavailable": "down",
    "unreachable": "down",
}

# Incident causes are more significant than shared impact wording. These weights are for
# stemmed tokens: "exhausted" becomes "exhaust", for example. They are generic failure-mode
# words, not incident-kind identifiers.
_CAUSE_TOKEN_WEIGHTS = {
    "rate": 3,
    "limit": 3,
    "down": 3,
    "exhaust": 2,
    "reset": 2,
    "stuck": 2,
    "fail": 2,
    "failure": 2,
    "error": 2,
    "timeout": 2,
    "reject": 2,
    "corrupt": 2,
    "leak": 2,
    "rotation": 2,
}
_NUMBER_RE = re.compile(r"\b(?:\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?|\d+(?:\.\d+)?)\b")
_NON_WORD_RE = re.compile(r"[^a-z0-9]+")
_SPACE_RE = re.compile(r"\s+")


def normalize_summary(text: str) -> str:
    """Lower-case root-cause text with volatile numbers, times and punctuation removed."""
    value = _NUMBER_RE.sub(" ", str(text or "").lower())
    value = _NON_WORD_RE.sub(" ", value)
    return _SPACE_RE.sub(" ", value).strip()


def _stem(token: str) -> str:
    """A deliberately small English stemmer: enough for plurals and common verb endings."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    for suffix in ("ing", "ed"):
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            stem = token[: -len(suffix)]
            if len(stem) > 2 and stem[-1] == stem[-2]:
                stem = stem[:-1]
            return stem
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _component_terms(component: str) -> set[str]:
    return {
        _stem(token)
        for token in normalize_summary(component).split()
        if token not in _STOP_WORDS and len(token) > 1
    }


def _tokens(text: str, ignore_terms: set[str] | None = None) -> set[str]:
    ignored = ignore_terms or set()
    return {
        stem
        for token in normalize_summary(text).split()
        if token not in _STOP_WORDS and len(token) > 1
        for stem in [_stem(_CANONICAL_TOKENS.get(token, token))]
        if stem not in ignored
    }


def summary_similarity(a: str, b: str, *, ignore_terms: set[str] | None = None) -> float:
    """Deterministic token-overlap similarity in [0, 1] for two root-cause summaries.

    Numbers and times are normalized away, so two reports of the same recurring fault do
    not become dissimilar only because the incident happened at a different minute. The
    score is the weighted Jaccard overlap of stemmed content words. It is intentionally
    stricter than cosine or a fuzzy contains ratio: two faults in one component often share
    symptom wording, and that shared wording must not outweigh different cause words (for
    example rate limiting versus a dependency being down). Failure-mode terms carry more
    weight than impact and context terms for that reason.
    """
    norm_a, norm_b = normalize_summary(a), normalize_summary(b)
    if not norm_a or not norm_b:
        return 0.0
    if norm_a == norm_b:
        return 1.0
    tokens_a, tokens_b = _tokens(a, ignore_terms), _tokens(b, ignore_terms)
    if not tokens_a or not tokens_b:
        return 0.0
    def weight(token: str) -> int:
        return _CAUSE_TOKEN_WEIGHTS.get(token, 1)

    union = tokens_a | tokens_b
    shared_weight = sum(weight(token) for token in tokens_a & tokens_b)
    union_weight = sum(weight(token) for token in union)
    return shared_weight / union_weight


def validate_status(status: str) -> None:
    if status not in ISSUE_STATUSES:
        raise ValueError(f"bad issue status {status!r}")


def validate_linked_by(linked_by: str) -> None:
    if linked_by not in LINKED_BY:
        raise ValueError(f"bad issue linked_by {linked_by!r}")


def _norm_issue(row: dict, store=None) -> dict:
    title = row["title"]
    root_cause = row["root_cause_summary"]
    if store is not None:
        org_id = str(row["org_id"])
        record_id = str(row["id"])
        title = decrypt_text_field(store, org_id, "issues.title", title, expected_record_id=record_id)
        root_cause = decrypt_text_field(store, org_id, "issues.root_cause_summary", root_cause,
                                        expected_record_id=record_id)
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "title": title,
        "component": row["component"],
        "status": row["status"],
        "root_cause_summary": root_cause,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _norm_link(row: dict, *, created: bool | None = None, store=None) -> dict:
    match_reason = row["match_reason"]
    if store is not None:
        record_id = f'{row["issue_id"]}:{row["investigation_id"]}'
        match_reason = decrypt_text_field(store, str(row["org_id"]), "issue_links.match_reason", match_reason,
                                          expected_record_id=record_id)
    out = {
        "org_id": str(row["org_id"]),
        "issue_id": str(row["issue_id"]),
        "investigation_id": str(row["investigation_id"]),
        "match_reason": match_reason,
        "linked_by": row["linked_by"],
        "created_at": row["created_at"],
    }
    if created is not None:
        out["created"] = created
    return out


def create_issue(
    store,
    org_id: str,
    *,
    title: str,
    component: str,
    root_cause_summary: str,
    status: str = "open",
) -> dict:
    validate_status(status)
    issue_id = str(uuid.uuid4())
    stored_title = encrypt_text_field(store, org_id, "issues.title", issue_id, str(title or ""))
    stored_root_cause = encrypt_text_field(store, org_id, "issues.root_cause_summary", issue_id,
                                           str(root_cause_summary or ""))
    if store.is_memory:
        now = now_utc()
        row = {
            "id": issue_id,
            "org_id": org_id,
            "title": stored_title,
            "component": str(component or ""),
            "status": status,
            "root_cause_summary": stored_root_cause,
            "created_at": now,
            "updated_at": now,
        }
        with store.db.lock:
            store.db.issues[issue_id] = row
        return _norm_issue(row, store)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO issues (id, org_id, title, component, status, root_cause_summary)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, org_id, title, component, status, root_cause_summary, created_at, updated_at
            """,
            (issue_id, org_id, stored_title, str(component or ""), status, stored_root_cause),
        ).fetchone()
    return _norm_issue(row, store)


def get_issue(store, org_id: str, issue_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.issues.get(issue_id)
            return _norm_issue(row, store) if row and row["org_id"] == org_id else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, title, component, status, root_cause_summary, created_at, updated_at
            FROM issues WHERE org_id = %s AND id = %s
            """,
            (org_id, issue_id),
        ).fetchone()
    return _norm_issue(row, store) if row else None


def list_issues(
    store,
    org_id: str,
    *,
    status: str | None = None,
    component: str | None = None,
) -> list[dict]:
    if status is not None:
        validate_status(status)
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_issue(row, store)
                for row in store.db.issues.values()
                if row["org_id"] == org_id
                and (status is None or row["status"] == status)
                and (component is None or row["component"] == component)
            ]
        rows.sort(key=lambda row: (row["created_at"], row["id"]), reverse=True)
        return rows

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if status is not None:
        clauses.append("status = %s")
        params.append(status)
    if component is not None:
        clauses.append("component = %s")
        params.append(component)
    sql = (
        "SELECT id, org_id, title, component, status, root_cause_summary, created_at, updated_at "
        f"FROM issues WHERE {' AND '.join(clauses)} ORDER BY created_at DESC, id DESC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_issue(row, store) for row in rows]


def update_issue_status(store, org_id: str, issue_id: str, status: str) -> dict | None:
    validate_status(status)
    if store.is_memory:
        with store.db.lock:
            row = store.db.issues.get(issue_id)
            if not row or row["org_id"] != org_id:
                return None
            row["status"] = status
            row["updated_at"] = now_utc()
            return _norm_issue(row, store)
    with store.connection() as conn:
        row = conn.execute(
            """
            UPDATE issues SET status = %s, updated_at = now()
            WHERE org_id = %s AND id = %s
            RETURNING id, org_id, title, component, status, root_cause_summary, created_at, updated_at
            """,
            (status, org_id, issue_id),
        ).fetchone()
    return _norm_issue(row, store) if row else None


def match_open_issue(
    store,
    org_id: str,
    *,
    component: str,
    root_cause_summary: str,
    threshold: float,
) -> tuple[dict | None, float]:
    """Best unresolved issue in the same component, or None when it is below threshold."""
    best_issue, best_score = None, 0.0
    if not component or not root_cause_summary:
        return None, 0.0
    component_terms = _component_terms(component)
    candidates = [
        issue
        for status in ("open", "fix_in_progress")
        for issue in list_issues(store, org_id, status=status, component=component)
    ]
    for issue in candidates:
        score = summary_similarity(
            root_cause_summary,
            issue.get("root_cause_summary") or "",
            ignore_terms=component_terms,
        )
        if score > best_score:
            best_issue, best_score = issue, score
    if best_issue is not None and best_score >= threshold:
        return best_issue, best_score
    return None, best_score


def link_issue(
    store,
    org_id: str,
    *,
    issue_id: str,
    investigation_id: str,
    match_reason: str,
    linked_by: str = "agent",
) -> dict:
    """Create or return the (issue, investigation) link. The row has a `created` flag."""
    validate_linked_by(linked_by)
    link_record_id = f"{issue_id}:{investigation_id}"
    stored_match_reason = encrypt_text_field(store, org_id, "issue_links.match_reason", link_record_id,
                                             str(match_reason or ""))
    if store.is_memory:
        with store.db.lock:
            key = (issue_id, investigation_id)
            existing = store.db.issue_links.get(key)
            if existing and existing["org_id"] == org_id:
                return _norm_link(existing, created=False, store=store)
            row = {
                "org_id": org_id,
                "issue_id": issue_id,
                "investigation_id": investigation_id,
                "match_reason": stored_match_reason,
                "linked_by": linked_by,
                "created_at": now_utc(),
            }
            store.db.issue_links[key] = row
            return _norm_link(row, created=True, store=store)

    with store.connection() as conn:
        row = conn.execute(
            """
            INSERT INTO issue_links (org_id, issue_id, investigation_id, match_reason, linked_by)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (issue_id, investigation_id) DO NOTHING
            RETURNING org_id, issue_id, investigation_id, match_reason, linked_by, created_at
            """,
            (org_id, issue_id, investigation_id, stored_match_reason, linked_by),
        ).fetchone()
        if row is not None:
            return _norm_link(row, created=True, store=store)
        row = conn.execute(
            """
            SELECT org_id, issue_id, investigation_id, match_reason, linked_by, created_at
            FROM issue_links WHERE org_id = %s AND issue_id = %s AND investigation_id = %s
            """,
            (org_id, issue_id, investigation_id),
        ).fetchone()
    return _norm_link(row, created=False, store=store) if row else None


def get_link(store, org_id: str, *, issue_id: str, investigation_id: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.issue_links.get((issue_id, investigation_id))
            return _norm_link(row, store=store) if row and row["org_id"] == org_id else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT org_id, issue_id, investigation_id, match_reason, linked_by, created_at
            FROM issue_links WHERE org_id = %s AND issue_id = %s AND investigation_id = %s
            """,
            (org_id, issue_id, investigation_id),
        ).fetchone()
    return _norm_link(row, store=store) if row else None


def list_issue_links(
    store,
    org_id: str,
    *,
    issue_id: str | None = None,
    investigation_id: str | None = None,
) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_link(row, store=store)
                for row in store.db.issue_links.values()
                if row["org_id"] == org_id
                and (issue_id is None or row["issue_id"] == issue_id)
                and (investigation_id is None or row["investigation_id"] == investigation_id)
            ]
        rows.sort(key=lambda row: row["created_at"])
        return rows

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if issue_id is not None:
        clauses.append("issue_id = %s")
        params.append(issue_id)
    if investigation_id is not None:
        clauses.append("investigation_id = %s")
        params.append(investigation_id)
    sql = (
        "SELECT org_id, issue_id, investigation_id, match_reason, linked_by, created_at "
        f"FROM issue_links WHERE {' AND '.join(clauses)} ORDER BY created_at ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_link(row, store=store) for row in rows]


def unlink_issue(store, org_id: str, *, issue_id: str, investigation_id: str) -> dict | None:
    """Remove and return one active link; None when the link does not exist."""
    if store.is_memory:
        with store.db.lock:
            key = (issue_id, investigation_id)
            row = store.db.issue_links.get(key)
            if not row or row["org_id"] != org_id:
                return None
            del store.db.issue_links[key]
            return _norm_link(row, store=store)
    with store.connection() as conn:
        row = conn.execute(
            """
            DELETE FROM issue_links
            WHERE org_id = %s AND issue_id = %s AND investigation_id = %s
            RETURNING org_id, issue_id, investigation_id, match_reason, linked_by, created_at
            """,
            (org_id, issue_id, investigation_id),
        ).fetchone()
    return _norm_link(row, store=store) if row else None
