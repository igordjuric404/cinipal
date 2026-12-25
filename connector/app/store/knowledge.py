"""Repository functions for versioned knowledge documents."""

import hashlib
import mimetypes
import uuid
from contextlib import nullcontext

from .db import now_utc, str_uuid, to_iso

KNOWLEDGE_KINDS = ("runbook", "doc", "skill", "guidance", "memory", "upload")
KNOWLEDGE_STATUSES = ("active", "publishing")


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


def _norm_document(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "kind": row["kind"],
        "path": row["path"],
        "title": row["title"],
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


def _norm_version(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "document_id": str_uuid(row["document_id"]),
        "version": row["version"],
        "sha256": row["sha256"],
        "body": row["body"],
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
    content_type: str | None = None,
    source: str | None = None,
    status: str = "active",
    created_by: str | None = None,
    skip_if_same: bool = False,
    conn=None,
) -> dict:
    """Append one version of a document and update its current metadata.

    With `conn`, the write joins the caller's open Postgres transaction.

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
    content_type = content_type or content_type_for_path(rel)

    if store.is_memory:
        with store.db.lock:
            key = (org_id, rel)
            doc = store.db.knowledge_documents.get(key)
            created_document = doc is None
            if doc and skip_if_same and doc["sha256"] == sha:
                return {
                    "document": _norm_document(doc),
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
                "title": title,
                "content_type": content_type,
                "size_bytes": size,
                "sha256": sha,
                "etag": etag,
                "source": source,
                "status": status,
                "version": number,
                "updated_at": now,
            })
            version_row = {
                "id": str(uuid.uuid4()),
                "org_id": org_id,
                "document_id": doc["id"],
                "version": number,
                "sha256": sha,
                "body": text,
                "created_by": created_by,
                "created_at": now,
            }
            store.db.knowledge_versions.append(version_row)
            return {
                "document": _norm_document(doc),
                "version": _norm_version(version_row),
                "created_document": created_document,
                "created_version": True,
            }

    with (nullcontext(conn) if conn is not None else store.connection()) as conn:
        with conn.transaction():
            inserted = conn.execute(
                """
                INSERT INTO knowledge_documents (
                    id, org_id, kind, path, title, content_type, source, status, version
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 0)
                ON CONFLICT (org_id, path) DO NOTHING
                RETURNING id
                """,
                (str(uuid.uuid4()), org_id, kind, rel, title, content_type, source, status),
            ).fetchone()
            created_document = inserted is not None
            doc = conn.execute(
                """
                SELECT id, org_id, kind, path, title, content_type, size_bytes, sha256, etag,
                       source, status, version, created_at, updated_at
                FROM knowledge_documents
                WHERE org_id = %s AND path = %s
                FOR UPDATE
                """,
                (org_id, rel),
            ).fetchone()
            if not created_document and skip_if_same and doc["sha256"] == sha:
                return {
                    "document": _norm_document(doc),
                    "version": None,
                    "created_document": False,
                    "created_version": False,
                }
            number = int(doc["version"] or 0) + 1
            version_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO knowledge_versions (id, org_id, document_id, version, sha256, body, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (version_id, org_id, doc["id"], number, sha, text, created_by),
            )
            updated = conn.execute(
                """
                UPDATE knowledge_documents
                SET kind = %s, title = %s, content_type = %s, size_bytes = %s,
                    sha256 = %s, etag = %s, source = %s, status = %s,
                    version = %s, updated_at = now()
                WHERE org_id = %s AND id = %s
                RETURNING id, org_id, kind, path, title, content_type, size_bytes, sha256, etag,
                          source, status, version, created_at, updated_at
                """,
                (kind, title, content_type, size, sha, etag, source, status, number, org_id, doc["id"]),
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
        "document": _norm_document(updated),
        "version": _norm_version(version_row),
        "created_document": created_document,
        "created_version": True,
    }


def get_document(store, org_id: str, path: str) -> dict | None:
    rel = clean_path(path)
    if store.is_memory:
        with store.db.lock:
            row = store.db.knowledge_documents.get((org_id, rel))
            return _norm_document(row) if row else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, kind, path, title, content_type, size_bytes, sha256, etag,
                   source, status, version, created_at, updated_at
            FROM knowledge_documents
            WHERE org_id = %s AND path = %s
            """,
            (org_id, rel),
        ).fetchone()
    return _norm_document(row) if row else None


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
                _norm_document(row)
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
        "SELECT id, org_id, kind, path, title, content_type, size_bytes, sha256, etag, "
        "source, status, version, created_at, updated_at FROM knowledge_documents "
        f"WHERE {' AND '.join(clauses)} ORDER BY path ASC"
    )
    with store.connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_norm_document(row) for row in rows]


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
            return _norm_version(matches[-1]) if matches else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, document_id, version, sha256, body, created_by, created_at
            FROM knowledge_versions
            WHERE org_id = %s AND document_id = %s AND version = %s
            """,
            (org_id, document_id, version),
        ).fetchone()
    return _norm_version(row) if row else None


def get_document_body(store, org_id: str, path: str, version: int | None = None) -> str | None:
    row = get_document_version(store, org_id, path=path, version=version)
    return row["body"] if row else None
