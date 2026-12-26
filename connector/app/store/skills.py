"""Repository functions for skills and their supporting files. The rules are in app/skills.py."""

import hashlib
import uuid
from datetime import datetime, timezone

from . import knowledge, knowledge_proposals
from .db import now_utc, to_iso

PUBLISHED = "published"


class SkillNameTaken(Exception):
    """The org already has a skill, or a knowledge document, at this name."""


def _norm(row: dict) -> dict:
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "name": row["name"],
        "description": row["description"],
        "body": row["body"],
        "status": row["status"],
        "created_at": to_iso(row["created_at"]),
        "updated_at": to_iso(row["updated_at"]),
        "last_used_at": to_iso(row.get("last_used_at")),
    }


def create_skill(store, org_id: str, *, name: str, description: str, body: str, path: str, text: str,
                 created_by: str | None = None, source: str = "skill") -> dict:
    """Insert the skill and version 1 of its document together, or raise SkillNameTaken."""
    document = {"path": path, "body": text, "kind": "skill", "title": name, "source": source,
                "created_by": created_by}
    if store.is_memory:
        with store.db.lock:
            if (org_id, name) in store.db.skills or (org_id, path) in store.db.knowledge_documents:
                raise SkillNameTaken(name)
            now = now_utc()
            row = {"id": str(uuid.uuid4()), "org_id": org_id, "name": name, "description": description,
                   "body": body, "status": PUBLISHED, "created_at": now, "updated_at": now,
                   "last_used_at": None}
            store.db.skills[(org_id, name)] = row
            knowledge.put_document_version(store, org_id, memory_locked=True, **document)
            return _norm(row)

    with store.connection() as conn, conn.transaction():
        if not knowledge.put_document_version(store, org_id, conn=conn, **document)["created_document"]:
            raise SkillNameTaken(name)
        row = conn.execute(
            """
            INSERT INTO skills (org_id, name, description, body, status)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (org_id, name) DO NOTHING
            RETURNING id, org_id, name, description, body, status, created_at, updated_at, last_used_at
            """,
            (org_id, name, description, body, PUBLISHED),
        ).fetchone()
        if row is None:
            raise SkillNameTaken(name)
    return _norm(row)


def get_skill(store, org_id: str, name: str) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.skills.get((org_id, name))
            return _norm(row) if row else None
    with store.connection() as conn:
        row = conn.execute(
            """
            SELECT id, org_id, name, description, body, status, created_at, updated_at, last_used_at
            FROM skills
            WHERE org_id = %s AND name = %s
            """,
            (org_id, name),
        ).fetchone()
    return _norm(row) if row else None


def publish_edit(store, org_id: str, *, name: str, description: str, body: str,
                 proposal: dict) -> dict:
    """Keep the skill catalogue and its versioned document in sync on an approved edit."""
    path = proposal["target_path"]
    expected = proposal["base_sha256"]
    document = {"path": path, "body": proposal["body"], "kind": "skill", "title": name,
                "source": proposal["source"], "status": PUBLISHED, "created_by": proposal["decided_by"]}
    if store.is_memory:
        with store.db.lock:
            if store.db.knowledge_documents[(org_id, path)]["sha256"] != expected:
                raise knowledge_proposals.ProposalStaleError(path)
            row = store.db.skills.get((org_id, name))
            if row is not None and expected is None:
                raise knowledge_proposals.ProposalStaleError(path)
            now = now_utc()
            result = knowledge.put_document_version(store, org_id, memory_locked=True, **document)
            if row is None:
                row = {"id": str(uuid.uuid4()), "org_id": org_id, "name": name,
                       "created_at": now, "last_used_at": None}
                store.db.skills[(org_id, name)] = row
            row.update(description=description, body=body, status=PUBLISHED, updated_at=now)
            return result

    with store.connection() as conn, conn.transaction():
        current = conn.execute(
            "SELECT sha256 FROM knowledge_documents WHERE org_id = %s AND path = %s FOR UPDATE",
            (org_id, path),
        ).fetchone()
        if current is None or current["sha256"] != expected:
            raise knowledge_proposals.ProposalStaleError(path)
        row = conn.execute(
            """
            INSERT INTO skills (org_id, name, description, body, status)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (org_id, name) DO UPDATE
            SET description = EXCLUDED.description, body = EXCLUDED.body, status = EXCLUDED.status, updated_at = now()
            WHERE %s
            RETURNING id
            """,
            (org_id, name, description, body, PUBLISHED, expected is not None),
        ).fetchone()
        if row is None:
            raise knowledge_proposals.ProposalStaleError(path)
        return knowledge.put_document_version(store, org_id, conn=conn, **document)


def list_published_rows(store, org_id: str) -> list[dict]:
    """Every published skill row, ordered by name."""
    if store.is_memory:
        with store.db.lock:
            rows = [_norm(row) for (row_org, _), row in store.db.skills.items()
                    if row_org == org_id and row["status"] == PUBLISHED]
        rows.sort(key=lambda row: row["name"])
        return rows
    with store.connection() as conn:
        rows = conn.execute(
            """
            SELECT id, org_id, name, description, body, status, created_at, updated_at, last_used_at
            FROM skills
            WHERE org_id = %s AND status = %s
            ORDER BY name COLLATE "C" ASC
            """,
            (org_id, PUBLISHED),
        ).fetchall()
    return [_norm(row) for row in rows]


def list_published(store, org_id: str, *, limit: int | None = 200) -> list[tuple[str, str]]:
    """(name, description) of published skills: most recently used first, then by name."""
    if store.is_memory:
        epoch = datetime.min.replace(tzinfo=timezone.utc)
        with store.db.lock:
            rows = [row for (row_org, _), row in store.db.skills.items()
                    if row_org == org_id and row["status"] == PUBLISHED]
            rows.sort(key=lambda row: row["name"])
            rows.sort(key=lambda row: row.get("last_used_at") or epoch, reverse=True)
            return [(row["name"], row["description"]) for row in rows[:limit]]
    with store.connection() as conn:
        rows = conn.execute(
            '''SELECT name, description FROM skills
               WHERE org_id = %s AND status = %s
               ORDER BY last_used_at DESC NULLS LAST, name COLLATE "C" ASC
               LIMIT %s''',
            (org_id, PUBLISHED, limit),
        ).fetchall()
    return [(row["name"], row["description"]) for row in rows]


def is_published(store, org_id: str, name: str) -> bool:
    if store.is_memory:
        with store.db.lock:
            row = store.db.skills.get((org_id, name))
            return bool(row and row["status"] == PUBLISHED)
    with store.connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM skills WHERE org_id = %s AND name = %s AND status = %s",
            (org_id, name, PUBLISHED),
        ).fetchone()
    return row is not None


def mark_used(store, org_id: str, name: str) -> bool:
    """Record one activation for discovery ordering. Returns False when the skill is unknown."""
    now = now_utc()
    if store.is_memory:
        with store.db.lock:
            row = store.db.skills.get((org_id, name))
            if row is None:
                return False
            row["last_used_at"] = now
            return True
    with store.connection() as conn:
        row = conn.execute(
            "UPDATE skills SET last_used_at = %s WHERE org_id = %s AND name = %s RETURNING id",
            (now, org_id, name),
        ).fetchone()
    return row is not None


def put_file(store, org_id: str, skill_id: str, *, path: str, content: bytes,
             created_by: str | None = None) -> dict:
    """Create or replace one supporting file. `path` is relative to the skill folder."""
    sha = hashlib.sha256(content).hexdigest()
    if store.is_memory:
        with store.db.lock:
            created = (skill_id, path) not in store.db.skill_files
            store.db.skill_files[(skill_id, path)] = {
                "org_id": org_id, "skill_id": skill_id, "path": path, "content": content,
                "size_bytes": len(content), "sha256": sha, "created_by": created_by,
            }
    else:
        with store.connection() as conn:
            created = conn.execute(
                """
                INSERT INTO skill_files (org_id, skill_id, path, content, size_bytes, sha256, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (skill_id, path) DO UPDATE
                SET content = EXCLUDED.content, size_bytes = EXCLUDED.size_bytes,
                    sha256 = EXCLUDED.sha256, created_by = EXCLUDED.created_by, updated_at = now()
                RETURNING (xmax = 0) AS created
                """,
                (org_id, skill_id, path, content, len(content), sha, created_by),
            ).fetchone()["created"]
    return {"path": path, "size_bytes": len(content), "sha256": sha, "created": created}


def get_file(store, org_id: str, skill_id: str, path: str) -> bytes | None:
    if store.is_memory:
        with store.db.lock:
            row = store.db.skill_files.get((skill_id, path))
            return row["content"] if row and row["org_id"] == org_id else None
    with store.connection() as conn:
        row = conn.execute(
            "SELECT content FROM skill_files WHERE org_id = %s AND skill_id = %s AND path = %s",
            (org_id, skill_id, path),
        ).fetchone()
    return bytes(row["content"]) if row else None
