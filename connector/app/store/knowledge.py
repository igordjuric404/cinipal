"""Repository functions for versioned knowledge documents."""

import hashlib
import mimetypes
import re
import uuid

from .db import now_utc, str_uuid, to_iso
from .encrypted import decrypt_text_field, encrypt_text_field

KNOWLEDGE_KINDS = ("runbook", "doc", "skill", "guidance", "memory", "upload")
KNOWLEDGE_STATUSES = ("active", "publishing")
SUMMARY_MAX_CHARS = 240
SNIPPET_MAX_CHARS = 240
SEARCH_LIMIT_MAX = 20


def extract_summary(body: str, limit: int = SUMMARY_MAX_CHARS) -> str:
    """The first plain-text line of a Markdown document, capped to one line.

    Front matter and headings are skipped. This is the summary used by the relevance
    index; the body itself is not indexed.
    """
    lines = str(body or "").splitlines()
    fm_summary = ""
    if lines and lines[0].strip() == "---":
        for i, line in enumerate(lines[1:], 1):
            if line.strip() == "---":
                lines = lines[i + 1:]
                break
            key, sep, value = line.partition(":")
            if sep and key.strip().lower() == "summary":
                fm_summary = " ".join(value.strip().strip("\"'").split())
    if fm_summary:
        return fm_summary[:limit]
    for line in lines:
        text = " ".join(line.strip().split())
        if not text or text.startswith("<!--") or text.startswith("---"):
            continue
        if text.startswith("#"):
            continue
        text = re.sub(r"^[>*\-\s]+", "", text).strip()
        if text:
            return text[:limit]
    return ""


def clean_path(path: str) -> str:
    """A normalized relative knowledge path, or ValueError for an unsafe one."""
    value = str(path or "").strip().replace("\\", "/").lstrip("/")
    parts = [part for part in value.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise ValueError(f"bad knowledge path {path!r}")
    return "/".join(parts)


def infer_kind(path: str) -> str:
    if path.startswith("runbooks/"):
        return "runbook"
    if path.startswith("skills/") or path.endswith("/SKILL.md") or path == "SKILL.md":
        return "skill"
    if path.startswith("memories/"):
        return "memory"
    if path.startswith("uploads/"):
        return "upload"
    if path in ("CINIPAL.md", "Resolve.md") or path.startswith("guidance/"):
        return "guidance"
    return "doc"


def content_type_for_path(path: str) -> str:
    suffix = "." + path.rsplit(".", 1)[-1].lower() if "." in path.rsplit("/", 1)[-1] else ""
    known = {
        ".md": "text/markdown",
        ".markdown": "text/markdown",
        ".json": "application/json",
        ".txt": "text/plain",
        ".yaml": "application/yaml",
        ".yml": "application/yaml",
    }
    return known.get(suffix) or mimetypes.types_map.get(suffix) or "application/octet-stream"


def sha256_text(body: str) -> str:
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _norm_document(row: dict, store=None) -> dict:
    title = row["title"]
    summary = row.get("summary") or ""
    if store is not None:
        org_id = str(row["org_id"])
        record_id = str(row["path"])
        title = decrypt_text_field(store, org_id, "knowledge_documents.title", title, expected_record_id=record_id)
        summary = decrypt_text_field(store, org_id, "knowledge_documents.summary", summary, expected_record_id=record_id)
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "kind": row["kind"],
        "path": row["path"],
        "title": title,
        "summary": summary,
        "content_type": row["content_type"],
        "size_bytes": row["size_bytes"],
        "sha256": row["sha256"],
        "etag": row["etag"],
        "source": row["source"],
        "status": row["status"],
        "version": row["version"],
        "created_at": to_iso(row["created_at"]),
        "updated_at": to_iso(row["updated_at"]),
    }


def _norm_version(row: dict, store=None) -> dict:
    body = row["body"]
    if store is not None:
        body = decrypt_text_field(
            store, str(row["org_id"]), "knowledge_versions.body", body, expected_record_id=str(row["id"])
        )
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "document_id": str_uuid(row["document_id"]),
        "version": row["version"],
        "sha256": row["sha256"],
        "body": body,
        "created_by": row["created_by"],
        "created_at": to_iso(row["created_at"]),
    }


def _validate(kind: str, status: str) -> None:
    if kind not in KNOWLEDGE_KINDS:
        raise ValueError(f"bad knowledge kind {kind!r}")
    if status not in KNOWLEDGE_STATUSES:
        raise ValueError(f"bad knowledge status {status!r}")


def put_document_version(
    store,
    org_id: str,
    *,
    path: str,
    body: str,
    kind: str | None = None,
    title: str | None = None,
    summary: str | None = None,
    content_type: str | None = None,
    source: str | None = None,
    status: str = "active",
    created_by: str | None = None,
    skip_if_same: bool = False,
) -> dict:
    """Append one version of a document and update its current metadata.

    With `skip_if_same`, unchanged bytes are a no-op (used by seeding). Returns
    {document, version, created_document, created_version}; version is None for a no-op.
    """
    rel = clean_path(path)
    text = str(body or "")
    kind = kind or infer_kind(rel)
    _validate(kind, status)
    sha = sha256_text(text)
    size = len(text.encode("utf-8"))
    etag = f'"{sha}"'
    title = title if title is not None else rel.rsplit("/", 1)[-1]
    summary = extract_summary(text) if summary is None else str(summary or "")[:SUMMARY_MAX_CHARS]
    content_type = content_type or content_type_for_path(rel)
    stored_title = encrypt_text_field(store, org_id, "knowledge_documents.title", rel, title)
    stored_summary = encrypt_text_field(store, org_id, "knowledge_documents.summary", rel, summary)

    if store.is_memory:
        with store.db.lock:
            key = (org_id, rel)
            doc = store.db.knowledge_documents.get(key)
            created_document = doc is None
            if doc and skip_if_same and doc["sha256"] == sha:
                if decrypt_text_field(store, org_id, "knowledge_documents.summary", doc.get("summary") or "",
                                      expected_record_id=rel) != summary:
                    doc["summary"] = stored_summary
                    doc["updated_at"] = now_utc()
                return {
                    "document": _norm_document(doc, store),
                    "version": None,
                    "created_document": False,
                    "created_version": False,
                }
            number = (doc["version"] if doc else 0) + 1
            now = now_utc()
            if doc is None:
                doc = {
                    "id": str(uuid.uuid4()),
                    "org_id": org_id,
                    "kind": kind,
                    "path": rel,
                    "created_at": now,
                }
                store.db.knowledge_documents[key] = doc
            doc.update({
                "kind": kind,
                "title": stored_title,
                "summary": stored_summary,
                "content_type": content_type,
                "size_bytes": size,
                "sha256": sha,
                "etag": etag,
                "source": source,
                "status": status,
                "version": number,
                "updated_at": now,
            })
            version_id = str(uuid.uuid4())
            version_row = {
                "id": version_id,
                "org_id": org_id,
                "document_id": doc["id"],
                "version": number,
                "sha256": sha,
                "body": encrypt_text_field(store, org_id, "knowledge_versions.body", version_id, text),
                "created_by": created_by,
                "created_at": now,
            }
            store.db.knowledge_versions.append(version_row)
            return {
                "document": _norm_document(doc, store),
                "version": _norm_version(version_row, store),
                "created_document": created_document,
                "created_version": True,
            }

    with store.connection() as conn:
        with conn.transaction():
            inserted = conn.execute(
                """
                INSERT INTO knowledge_documents (
                    id, org_id, kind, path, title, summary, content_type, source, status, version
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 0)
                ON CONFLICT (org_id, path) DO NOTHING
                RETURNING id
                """,
                (str(uuid.uuid4()), org_id, kind, rel, stored_title, stored_summary, content_type, source, status),
            ).fetchone()
            created_document = inserted is not None
            doc = conn.execute(
                """
                SELECT id, org_id, kind, path, title, summary, content_type, size_bytes, sha256, etag,
                       source, status, version, created_at, updated_at
                FROM knowledge_documents
                WHERE org_id = %s AND path = %s
                FOR UPDATE
                """,
                (org_id, rel),
            ).fetchone()
            if not created_document and skip_if_same and doc["sha256"] == sha:
                if decrypt_text_field(store, org_id, "knowledge_documents.summary", doc.get("summary") or "",
                                      expected_record_id=rel) != summary:
                    doc = conn.execute(
                        """
                        UPDATE knowledge_documents
                        SET summary = %s, updated_at = now()
                        WHERE org_id = %s AND id = %s
                        RETURNING id, org_id, kind, path, title, summary, content_type, size_bytes,
                                  sha256, etag, source, status, version, created_at, updated_at
                        """,
                        (stored_summary, org_id, doc["id"]),
                    ).fetchone()
                return {
                    "document": _norm_document(doc, store),
                    "version": None,
                    "created_document": False,
                    "created_version": False,
                }
            number = int(doc["version"] or 0) + 1
            version_id = str(uuid.uuid4())
            stored_body = encrypt_text_field(store, org_id, "knowledge_versions.body", version_id, text)
            conn.execute(
                """
                INSERT INTO knowledge_versions (id, org_id, document_id, version, sha256, body, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (version_id, org_id, doc["id"], number, sha, stored_body, created_by),
            )
            updated = conn.execute(
                """
                UPDATE knowledge_documents
                SET kind = %s, title = %s, summary = %s, content_type = %s, size_bytes = %s,
                    sha256 = %s, etag = %s, source = %s, status = %s,
                    version = %s, updated_at = now()
                WHERE org_id = %s AND id = %s
                RETURNING id, org_id, kind, path, title, summary, content_type, size_bytes, sha256, etag,
                          source, status, version, created_at, updated_at
                """,
                (kind, stored_title, stored_summary, content_type, size, sha, etag, source, status, number, org_id, doc["id"]),
            ).fetchone()
            version_row = conn.execute(
                """
                SELECT id, org_id, document_id, version, sha256, body, created_by, created_at
                FROM knowledge_versions
                WHERE id = %s
                """,
                (version_id,),
            ).fetchone()
    return {
        "document": _norm_document(updated, store),
        "version": _norm_version(version_row, store),
        "created_document": created_document,
        "created_version": True,
    }


def get_document(store, org_id: str, path: str) -> dict | None:
    rel = clean_path(path)
    if store.is_memory:
        with store.db.lock:
            row = store.db.knowledge_documents.get((org_id, rel))
            return _norm_document(row, store) if row else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, kind, path, title, summary, content_type, size_bytes, sha256, etag,
                   source, status, version, created_at, updated_at
            FROM knowledge_documents
            WHERE org_id = %s AND path = %s
            """,
            (org_id, rel),
        ).fetchone()
    return _norm_document(row, store) if row else None


def list_documents(
    store,
    org_id: str,
    *,
    prefix: str | None = None,
    kind: str | None = None,
    status: str | None = None,
) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm_document(row, store)
                for (row_org, path), row in store.db.knowledge_documents.items()
                if row_org == org_id
                and (prefix is None or path.startswith(prefix))
                and (kind is None or row["kind"] == kind)
                and (status is None or row["status"] == status)
            ]
            rows.sort(key=lambda row: row["path"])
            return rows

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if prefix is not None:
        clauses.append("starts_with(path, %s)")
        params.append(prefix)
    if kind is not None:
        clauses.append("kind = %s")
        params.append(kind)
    if status is not None:
        clauses.append("status = %s")
        params.append(status)
    sql = (
        "SELECT id, org_id, kind, path, title, summary, content_type, size_bytes, sha256, etag, "
        "source, status, version, created_at, updated_at FROM knowledge_documents "
        f"WHERE {' AND '.join(clauses)} ORDER BY path ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_document(row, store) for row in rows]


def get_document_version(
    store,
    org_id: str,
    *,
    path: str | None = None,
    document_id: str | None = None,
    version: int | None = None,
) -> dict | None:
    """One stored version. Without a version number, the document's current version."""
    if document_id is None:
        doc = get_document(store, org_id, path or "")
        if not doc:
            return None
        document_id = doc["id"]
        if version is None:
            version = doc["version"]
    if version is None:
        return None

    if store.is_memory:
        with store.db.lock:
            matches = [
                row for row in store.db.knowledge_versions
                if row["org_id"] == org_id and row["document_id"] == document_id and row["version"] == version
            ]
            return _norm_version(matches[-1], store) if matches else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, document_id, version, sha256, body, created_by, created_at
            FROM knowledge_versions
            WHERE org_id = %s AND document_id = %s AND version = %s
            """,
            (org_id, document_id, version),
        ).fetchone()
    return _norm_version(row, store) if row else None


def get_document_body(store, org_id: str, path: str, version: int | None = None) -> str | None:
    row = get_document_version(store, org_id, path=path, version=version)
    return row["body"] if row else None


# ---------- alert links and relevance retrieval ----------

def clean_alert_rule(value) -> str | None:
    """A non-empty alert rule name safe to store, or None."""
    text = str(value or "").strip().strip("`")
    if not text or len(text) > 200 or any(ord(ch) < 32 for ch in text):
        return None
    return text


def sync_alert_links(store, org_id: str, path: str, alert_rules: list[str] | tuple[str, ...] | set[str]) -> list[str]:
    """Make the links of one document exactly its front-matter alert list.

    Returns the clean alert names that are linked. Links removed from the front matter
    are removed from the table; repeated seeding is idempotent.
    """
    doc = get_document(store, org_id, path)
    if not doc:
        return []
    document_id = doc["id"]
    wanted = sorted({rule for rule in (clean_alert_rule(v) for v in alert_rules) if rule})

    if store.is_memory:
        with store.db.lock:
            for key, row in list(store.db.knowledge_alert_links.items()):
                if key[0] == org_id and row["document_id"] == document_id and key[1] not in wanted:
                    del store.db.knowledge_alert_links[key]
            for rule in wanted:
                store.db.knowledge_alert_links[(org_id, rule)] = {
                    "org_id": org_id,
                    "alert_rule": rule,
                    "document_id": document_id,
                }
        return wanted

    with store.connection() as conn:
        with conn.transaction():
            rows = conn.execute(
                "SELECT alert_rule FROM knowledge_alert_links WHERE org_id = %s AND document_id = %s",
                (org_id, document_id),
            ).fetchall()
            existing = {row["alert_rule"] for row in rows}
            for stale in sorted(existing - set(wanted)):
                conn.execute(
                    "DELETE FROM knowledge_alert_links WHERE org_id = %s AND alert_rule = %s AND document_id = %s",
                    (org_id, stale, document_id),
                )
            for rule in wanted:
                conn.execute(
                    """
                    INSERT INTO knowledge_alert_links (org_id, alert_rule, document_id)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (org_id, alert_rule)
                    DO UPDATE SET document_id = EXCLUDED.document_id
                    """,
                    (org_id, rule, document_id),
                )
    return wanted


def alert_link(store, org_id: str, alert_rule: str) -> dict | None:
    rule = clean_alert_rule(alert_rule)
    if not rule:
        return None
    if store.is_memory:
        with store.db.lock:
            row = store.db.knowledge_alert_links.get((org_id, rule))
            return dict(row) if row else None
    with store.connection() as conn:
        row = conn.execute(
            "SELECT org_id, alert_rule, document_id FROM knowledge_alert_links WHERE org_id = %s AND alert_rule = %s",
            (org_id, rule),
        ).fetchone()
    if not row:
        return None
    return {"org_id": str(row["org_id"]), "alert_rule": row["alert_rule"], "document_id": str(row["document_id"])}


def linked_document_for_alert(store, org_id: str, alert_rule: str) -> dict | None:
    """The active document linked to an alert, with its current body."""
    rule = clean_alert_rule(alert_rule)
    if not rule:
        return None
    link = alert_link(store, org_id, rule)
    if not link:
        return None
    document_id = link["document_id"]

    if store.is_memory:
        with store.db.lock:
            doc = next(
                (row for row in store.db.knowledge_documents.values()
                 if row["org_id"] == org_id and row["id"] == document_id),
                None,
            )
            if not doc or doc.get("status") != "active":
                return None
            versions = [
                row for row in store.db.knowledge_versions
                if row["org_id"] == org_id and row["document_id"] == document_id and row["version"] == doc["version"]
            ]
            if not versions:
                return None
            plain_doc = _norm_document(doc, store)
            plain_version = _norm_version(versions[-1], store)
            return {
                "document_id": document_id,
                "alert_rule": rule,
                "path": plain_doc["path"],
                "title": plain_doc["title"],
                "summary": plain_doc.get("summary") or "",
                "text": plain_version["body"],
            }

    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT d.id AS document_id, d.path, d.title, d.summary, v.id AS version_id, v.body
            FROM knowledge_alert_links l
            JOIN knowledge_documents d ON d.id = l.document_id AND d.org_id = l.org_id
            JOIN knowledge_versions v ON v.document_id = d.id AND v.version = d.version
            WHERE l.org_id = %s AND l.alert_rule = %s AND d.status = 'active'
            """,
            (org_id, rule),
        ).fetchone()
    if not row:
        return None
    record_id = str(row["path"])
    return {
        "document_id": str(row["document_id"]),
        "alert_rule": rule,
        "path": row["path"],
        "title": decrypt_text_field(store, org_id, "knowledge_documents.title", row["title"], expected_record_id=record_id),
        "summary": decrypt_text_field(store, org_id, "knowledge_documents.summary", row.get("summary") or "",
                                      expected_record_id=record_id),
        "text": decrypt_text_field(store, org_id, "knowledge_versions.body", row["body"],
                                   expected_record_id=str(row["version_id"])),
    }


def split_search_text(text: str) -> str:
    """Search text with path punctuation split into words (camel-case words stay whole)."""
    return re.sub(r"[^A-Za-z0-9]+", " ", str(text or ""))


def _query_terms(query: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", split_search_text(query).lower())


def make_snippet(row: dict, query: str, limit: int = SNIPPET_MAX_CHARS) -> str:
    """A capped metadata snippet; never document body text."""
    source = " ".join((row.get("summary") or row.get("title") or row.get("path") or "").split())
    if not source:
        source = str(row.get("path") or "")
    terms = _query_terms(query)
    lower = source.lower()
    starts = [lower.find(term) for term in terms if term and lower.find(term) >= 0]
    start = 0
    if starts:
        start = max(0, min(starts) - 60)
    snippet = source[start:start + limit].strip()
    if start:
        snippet = snippet.lstrip("… ").strip()
    return snippet[:limit]


def _memory_search_score(row: dict, terms: list[str]) -> int:
    haystacks = (
        (str(row.get("title") or "").lower(), 8),
        (str(row.get("path") or "").lower(), 4),
        (str(row.get("summary") or "").lower(), 2),
    )
    score = 0
    for term in terms:
        matched = False
        for text, weight in haystacks:
            count = text.count(term)
            if count:
                matched = True
                score += count * weight
        if not matched:
            return 0  # plainto_tsquery semantics: every term must match
    return score


def search_documents(store, org_id: str, query: str, limit: int = 5) -> list[dict]:
    """Rank knowledge metadata by relevance and return path, title and snippets only."""
    text = str(query or "").strip()
    if not text:
        return []
    try:
        number = int(limit)
    except (TypeError, ValueError):
        number = 5
    number = max(1, min(SEARCH_LIMIT_MAX, number))

    if store.is_memory:
        terms = _query_terms(text)
        if not terms:
            return []
        with store.db.lock:
            scored = []
            for raw_row in store.db.knowledge_documents.values():
                if raw_row["org_id"] != org_id or raw_row.get("status") != "active":
                    continue
                row = _norm_document(raw_row, store)
                score = _memory_search_score(row, terms)
                if score:
                    scored.append((score, row))
            scored.sort(key=lambda item: (-item[0], item[1]["path"]))
            return [
                {"path": row["path"], "title": row.get("title") or "", "snippet": make_snippet(row, text)}
                for _score, row in scored[:number]
            ]

    terms = _query_terms(text)
    if not terms:
        return []
    rows = list_documents(store, org_id, status="active")
    scored = []
    for row in rows:
        score = _memory_search_score(row, terms)
        if score:
            scored.append((score, row))
    scored.sort(key=lambda item: (-item[0], item[1]["path"]))
    rows = [row for _score, row in scored[:number]]
    return [
        {"path": row["path"], "title": row.get("title") or "", "snippet": make_snippet(row, text)}
        for row in rows
    ]
