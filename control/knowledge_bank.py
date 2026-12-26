"""Knowledge Bank web views: wiki, memories, uploads, skills and feedback (M10-16).

Reads the same knowledge store and memory proposal records as Slack. Decide and
Download call the same lifecycle functions as the Slack memory card.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote

from app.store import feedback as store_feedback
from app.store import knowledge as store_knowledge
from app.store import knowledge_proposals as store_proposals
from app.store.knowledge_proposals import (
    InvalidProposalTransitionError,
    ProposalError,
    ProposalStaleError,
)

WIKI_KINDS = frozenset({"runbook", "doc", "guidance"})
WIKI_PREFIXES = ("services/", "runbooks/", "incidents/", "guidance/")
MEMORY_STATUS = {
    "proposed": "pending",
    "approved": "pending",
    "publishing": "pending",
    "published": "approved",
    "rejected": "rejected",
    "stale": "rejected",
}


def knowledge_store(auth_store: Any) -> Any:
    """Return the connector MemoryStore / PostgresStore behind the auth store."""
    if auth_store is None:
        return None
    if getattr(auth_store, "is_memory", False) or hasattr(auth_store, "connection"):
        return auth_store
    return getattr(auth_store, "db", None)


def _kb_roots() -> list[Path]:
    roots: list[Path] = []
    for raw in (
        os.environ.get("KB_DIR", "").strip(),
        os.environ.get("KB_SEED_DIR", "").strip(),
        "/opt/cinipal/kb-seed",
        "/kb",
    ):
        if raw:
            roots.append(Path(raw))
    here = Path(__file__).resolve()
    roots.append(here.parents[1] / "kb")
    roots.append(here.parents[2] / "kb")
    seen: set[str] = set()
    unique: list[Path] = []
    for root in roots:
        key = str(root)
        if key not in seen:
            seen.add(key)
            unique.append(root)
    return unique


def _wiki_path(path: str) -> bool:
    return path.startswith(WIKI_PREFIXES) or path in {"CINIPAL.md", "Resolve.md"}


def _title_of(path: str, title: str | None, body: str | None = None) -> str:
    if title and title.strip() and title.strip() != path.rsplit("/", 1)[-1]:
        return title.strip()
    if body:
        for line in body.splitlines():
            text = line.strip()
            if text.startswith("#"):
                return text.lstrip("#").strip() or path
    return (title or path.rsplit("/", 1)[-1]).strip() or path


def _read_kb_file(rel: str) -> str | None:
    for root in _kb_roots():
        path = root / rel
        try:
            if path.is_file():
                return path.read_text(encoding="utf-8")
        except OSError:
            continue
    return None


def _seed_wiki_rows() -> list[dict]:
    rows: list[dict] = []
    seen: set[str] = set()
    for root in _kb_roots():
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(name for name in dirnames if not name.startswith("."))
            for name in sorted(filenames):
                if name.startswith("."):
                    continue
                full = Path(dirpath) / name
                rel = str(full.relative_to(root)).replace("\\", "/")
                if rel in seen or not _wiki_path(rel) or rel.startswith("runbooks/history/"):
                    continue
                try:
                    body = full.read_text(encoding="utf-8")
                except OSError:
                    continue
                seen.add(rel)
                rows.append({
                    "id": rel,
                    "path": rel,
                    "kind": store_knowledge.infer_kind(rel),
                    "title": _title_of(rel, None, body),
                    "summary": store_knowledge.extract_summary(body),
                    "updated_at": None,
                    "source": "kb",
                })
        if rows:
            break
    rows.sort(key=lambda row: row["path"])
    return rows


def list_wiki_documents(store, org_id: str) -> list[dict]:
    rows: list[dict] = []
    if store is not None:
        for doc in store_knowledge.list_documents(store, org_id):
            if doc["kind"] not in WIKI_KINDS or not _wiki_path(doc["path"]):
                continue
            if doc["path"].startswith("runbooks/history/"):
                continue
            rows.append({
                "id": doc["id"],
                "path": doc["path"],
                "kind": doc["kind"],
                "title": _title_of(doc["path"], doc.get("title")),
                "summary": doc.get("summary") or "",
                "updated_at": doc.get("updated_at"),
                "source": doc.get("source"),
            })
    if rows:
        rows.sort(key=lambda row: row["path"])
        return rows
    return _seed_wiki_rows()


def get_wiki_document(store, org_id: str, doc_id: str) -> dict | None:
    if store is not None:
        for doc in store_knowledge.list_documents(store, org_id):
            if doc["id"] == doc_id or doc["path"] == doc_id:
                if doc["kind"] not in WIKI_KINDS or not _wiki_path(doc["path"]):
                    return None
                body = store_knowledge.get_document_body(store, org_id, doc["path"]) or ""
                return {
                    "id": doc["id"],
                    "path": doc["path"],
                    "kind": doc["kind"],
                    "title": _title_of(doc["path"], doc.get("title"), body),
                    "summary": doc.get("summary") or "",
                    "updated_at": doc.get("updated_at"),
                    "content": body,
                    "read_only": True,
                }
    body = _read_kb_file(doc_id)
    if body is None:
        return None
    return {
        "id": doc_id,
        "path": doc_id,
        "kind": store_knowledge.infer_kind(doc_id),
        "title": _title_of(doc_id, None, body),
        "summary": store_knowledge.extract_summary(body),
        "updated_at": None,
        "content": body,
        "read_only": True,
    }


def _memory_status(state: str) -> str:
    return MEMORY_STATUS.get(state, "pending")


def _investigation_href(investigation_id: str | None, session_url: str | None) -> str | None:
    if investigation_id:
        return f"/investigations/{investigation_id}"
    if session_url and session_url.startswith("/"):
        return session_url
    return None


def memory_row(prop: dict) -> dict:
    status = _memory_status(prop["state"])
    investigation_id = prop.get("investigation_id")
    session_url = (prop.get("metadata") or {}).get("session_url")
    href = _investigation_href(investigation_id, session_url) if status == "approved" else None
    return {
        "id": prop["id"],
        "title": prop.get("title") or PurePosixPath(prop["target_path"]).stem,
        "text": prop.get("body") or "",
        "path": prop["target_path"],
        "status": status,
        "state": prop["state"],
        "investigation_id": investigation_id,
        "related_investigation": (
            {"id": investigation_id, "href": href} if status == "approved" and investigation_id and href else None
        ),
        "decided_by": prop.get("decided_by"),
        "created_at": prop.get("created_at"),
        "published_at": prop.get("published_at"),
    }


def list_memories(store, org_id: str) -> list[dict]:
    if store is None:
        return []
    rows = [memory_row(prop) for prop in store_proposals.list_proposals(store, org_id, kind="memory")]
    rows.sort(key=lambda row: row.get("created_at") or "", reverse=True)
    return rows


def get_memory(store, org_id: str, proposal_id: str) -> dict | None:
    if store is None:
        return None
    prop = store_proposals.get_proposal(store, org_id, proposal_id)
    if not prop or prop["kind"] != "memory":
        return None
    return prop


def download_memory(store, org_id: str, proposal_id: str) -> tuple[str, str]:
    """Same content as Slack Download: Markdown filename and the full memory body."""
    prop = get_memory(store, org_id, proposal_id)
    if prop is None:
        raise KeyError(proposal_id)
    return PurePosixPath(prop["target_path"]).name, prop["body"]


def _connector_decide(proposal_id: str, action: str, actor_id: str, actor_role: str) -> dict | None:
    """Forward a web decide to the connector so the Slack card uses the same functions.

    Returns None when the connector key is unset (unit tests and local store). When the
    key is set, a connector failure is raised instead of writing a second local decision.
    """
    key = os.environ.get("CINIPAL_CONNECTOR_SERVICE_KEY", "").strip()
    if not key:
        return None
    base = os.environ.get("CINIPAL_CONNECTOR_URL", "http://connector:8070").rstrip("/")
    request = urllib.request.Request(
        f"{base}/internal/knowledge/memories/{quote(proposal_id, safe='')}/{action}",
        data=json.dumps({"actor_id": actor_id, "actor_role": actor_role}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        if exc.code == 403:
            raise PermissionError(detail or "an organization member or admin is required to decide proposals") from exc
        if exc.code == 404:
            raise KeyError(proposal_id) from exc
        raise ProposalError(detail or f"connector memory decide failed ({exc.code})") from exc
    except (OSError, ValueError) as exc:
        raise ProposalError("connector memory decide failed") from exc


def decide_memory(
    store,
    org_id: str,
    proposal_id: str,
    action: str,
    *,
    actor_id: str,
    actor_role: str,
    kb_dir: str | None = None,
) -> dict:
    """Approve or reject a memory with the same store functions as the Slack card."""
    role = str(actor_role or "").strip().lower()
    who = str(actor_id or "").strip()
    if not who or role not in ("admin", "member"):
        raise PermissionError("an organization member or admin is required to decide proposals")
    if action not in ("approve", "reject"):
        raise ValueError("unknown memory decision")

    forwarded = _connector_decide(proposal_id, action, who, role)
    if forwarded and forwarded.get("id"):
        return forwarded if "status" in forwarded else memory_row(forwarded)

    prop = get_memory(store, org_id, proposal_id)
    if prop is None:
        raise KeyError(proposal_id)

    if action == "approve":
        if prop["state"] == "published":
            return memory_row(prop)
        if prop["state"] != "approved":
            prop = store_proposals.approve_proposal(store, org_id, prop["id"], decided_by=who)
        try:
            prop = store_proposals.publish_proposal(
                store, org_id, prop["id"], kb_dir=kb_dir or os.environ.get("KB_DIR") or None,
            )
        except ProposalStaleError:
            prop = store_proposals.get_proposal(store, org_id, prop["id"])
    else:
        if prop["state"] == "rejected":
            return memory_row(prop)
        prop = store_proposals.reject_proposal(store, org_id, prop["id"], decided_by=who)
    return memory_row(prop)


def list_kind_documents(store, org_id: str, kind: str) -> list[dict]:
    if store is None:
        return []
    rows = []
    for doc in store_knowledge.list_documents(store, org_id, kind=kind):
        body = store_knowledge.get_document_body(store, org_id, doc["path"]) or ""
        rows.append({
            "id": doc["id"],
            "path": doc["path"],
            "kind": doc["kind"],
            "title": _title_of(doc["path"], doc.get("title"), body),
            "summary": doc.get("summary") or store_knowledge.extract_summary(body),
            "status": doc.get("status"),
            "updated_at": doc.get("updated_at"),
            "source": doc.get("source"),
        })
    return rows


def skills_payload(store, org_id: str) -> dict:
    skills = []
    for doc in list_kind_documents(store, org_id, "skill"):
        body = ""
        if store is not None:
            body = store_knowledge.get_document_body(store, org_id, doc["path"]) or ""
        skills.append({
            "id": doc["id"],
            "name": doc["title"],
            "slug": PurePosixPath(doc["path"]).parent.name or PurePosixPath(doc["path"]).stem,
            "description": doc["summary"] or doc["title"],
            "source": "custom",
            "source_url": None,
            "tags": [],
            "instructions": body,
            "invocations_30d": 0,
            "success_rate": 100,
            "updated_at": doc.get("updated_at") or "",
            "updated_by": doc.get("source") or "",
        })
    if not skills:
        for root in _kb_roots():
            skill_root = root / "skills"
            if not skill_root.is_dir():
                continue
            for path in sorted(skill_root.rglob("SKILL.md")):
                rel = str(path.relative_to(root)).replace("\\", "/")
                try:
                    body = path.read_text(encoding="utf-8")
                except OSError:
                    continue
                skills.append({
                    "id": rel,
                    "name": _title_of(rel, None, body),
                    "slug": path.parent.name,
                    "description": store_knowledge.extract_summary(body) or path.parent.name,
                    "source": "custom",
                    "source_url": None,
                    "tags": [],
                    "instructions": body,
                    "invocations_30d": 0,
                    "success_rate": 100,
                    "updated_at": "",
                    "updated_by": "kb",
                })
            if skills:
                break
    return {"skills": skills, "templates": [], "heatmap_days": [], "heatmap": []}


def list_feedback(store, org_id: str, *, direction: str | None = None) -> list[dict]:
    if store is None:
        return []
    rows = store_feedback.list_feedback_signals(store, org_id, direction=direction)
    items = []
    for row in rows:
        investigation_id = row["investigation_id"]
        items.append({
            "id": row["id"],
            "investigation_id": investigation_id,
            "investigation_href": f"/investigations/{investigation_id}",
            "direction": row["direction"],
            "description": row.get("description"),
            "user_id": row["user_id"],
            "source": row["source"],
            "created_at": row["created_at"],
            "alert_name": row.get("alert_name"),
            "investigation_status": row.get("investigation_status"),
        })
    return items


# Re-export lifecycle errors for the HTTP layer.
__all__ = [
    "InvalidProposalTransitionError",
    "ProposalError",
    "ProposalStaleError",
    "decide_memory",
    "download_memory",
    "get_wiki_document",
    "knowledge_store",
    "list_feedback",
    "list_kind_documents",
    "list_memories",
    "list_wiki_documents",
    "skills_payload",
]
