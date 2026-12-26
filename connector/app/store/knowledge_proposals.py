"""Repository and lifecycle functions for knowledge proposals (M10-03).

Every knowledge change (runbook draft, doc edit, memory, guidance edit) moves through:
    proposed -> approved -> publishing -> published
or terminates in `rejected` or `stale`.

No proposal may enter `publishing` or `published` without first being `approved` with a
non-empty human `decided_by` and `decided_at` (enforced here and by Postgres CHECK + trigger).
"""

import copy
import difflib
import os
import re
import uuid

from psycopg.types.json import Jsonb

from . import instructions, investigations, knowledge
from .db import now_utc, str_uuid, to_iso

PROPOSAL_KINDS = ("runbook_draft", "doc_edit", "memory", "guidance_edit", "postmortem")
PROPOSAL_SOURCES = ("investigation", "chat", "integration")
PROPOSAL_STATES = ("proposed", "approved", "rejected", "publishing", "published", "stale")
CHAT_PROPOSAL_KINDS = ("doc_edit", "guidance_edit")

ALLOWED_PROPOSAL_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "proposed": ("approved", "rejected", "stale"),
    "approved": ("publishing", "stale"),
    "publishing": ("published", "approved", "stale"),
    "published": (),
    "rejected": (),
    "stale": (),
}

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

_COLUMNS = (
    "id, org_id, document_id, legacy_draft_id, kind, source, investigation_id, "
    "slack_channel_id, slack_ts, target_path, title, base_sha256, body, diff, "
    "state, decided_by, decided_at, published_at, metadata, created_at"
)


class ProposalError(Exception):
    """Base error for knowledge proposal lifecycle violations."""


class ProposalApprovalRequiredError(ProposalError):
    """Raised when an operation requires an explicit human approval (`decided_by`)."""


class InvalidProposalTransitionError(ProposalError):
    """Raised on an illegal proposal state transition."""


class ProposalStaleError(ProposalError):
    """Raised when `base_sha256` no longer matches the current document."""


def _is_uuid(value: str | None) -> bool:
    if not value:
        return False
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


def _clean_sha(value: str | None) -> str | None:
    if value is None:
        return None
    s = str(value).strip().lower()
    if not s or s == "new":
        return None
    if not _SHA256_RE.fullmatch(s):
        raise ValueError(f"bad base_sha256 {value!r}")
    return s


def _require_decider(decided_by: str | None) -> str:
    who = str(decided_by or "").strip()
    if not who:
        raise ProposalApprovalRequiredError("decided_by is required for proposal approval")
    return who


def document_kind_for_proposal(proposal_kind: str, target_path: str) -> str:
    if proposal_kind == "runbook_draft":
        return "runbook"
    if proposal_kind == "memory":
        return "memory"
    if proposal_kind == "guidance_edit":
        return "guidance"
    return knowledge.infer_kind(target_path)


def compute_unified_diff(old_text: str | None, new_text: str, *, path: str = "document") -> str:
    """Return a unified diff between `old_text` (or empty/new file) and `new_text`."""
    new_norm = str(new_text or "").replace("\r\n", "\n")
    new_lines = new_norm.splitlines()
    if old_text is None:
        old_lines: list[str] = []
        fromfile = "/dev/null"
    else:
        old_lines = str(old_text).replace("\r\n", "\n").splitlines()
        fromfile = f"a/{path}"
    diff_lines = list(
        difflib.unified_diff(
            old_lines,
            new_lines,
            fromfile=fromfile,
            tofile=f"b/{path}",
            lineterm="",
        )
    )
    return "\n".join(diff_lines)


def _norm(row: dict) -> dict:
    meta = row.get("metadata")
    return {
        "id": str(row["id"]),
        "org_id": str(row["org_id"]),
        "document_id": str_uuid(row.get("document_id")),
        "legacy_draft_id": row.get("legacy_draft_id"),
        "kind": row["kind"],
        "source": row["source"],
        "investigation_id": str_uuid(row.get("investigation_id")),
        "slack_channel_id": row.get("slack_channel_id"),
        "slack_ts": row.get("slack_ts"),
        "target_path": row["target_path"],
        "title": row.get("title"),
        "base_sha256": row.get("base_sha256"),
        "body": row["body"],
        "diff": row.get("diff"),
        "state": row["state"],
        "decided_by": row.get("decided_by"),
        "decided_at": to_iso(row.get("decided_at")),
        "published_at": to_iso(row.get("published_at")),
        "metadata": copy.deepcopy(meta) if isinstance(meta, dict) else {},
        "created_at": to_iso(row.get("created_at")),
    }


def _find_memory_row(store, org_id: str, proposal_id: str) -> dict | None:
    row = store.db.knowledge_proposals.get(proposal_id)
    if row and row["org_id"] == org_id:
        return row
    for candidate in store.db.knowledge_proposals.values():
        if candidate["org_id"] == org_id and candidate.get("legacy_draft_id") == proposal_id:
            return candidate
    return None


def _check_transition(old_state: str, new_state: str) -> None:
    if old_state == new_state:
        return
    if new_state not in ALLOWED_PROPOSAL_TRANSITIONS.get(old_state, ()):
        raise InvalidProposalTransitionError(
            f"invalid proposal transition: {old_state!r} -> {new_state!r}"
        )


def create_proposal(
    store,
    org_id: str,
    *,
    kind: str,
    source: str,
    target_path: str,
    body: str,
    title: str | None = None,
    document_id: str | None = None,
    investigation_id: str | None = None,
    slack_channel_id: str | None = None,
    slack_ts: str | None = None,
    base_sha256: str | None = None,
    diff: str | None = None,
    metadata: dict | None = None,
    legacy_draft_id: str | None = None,
) -> dict:
    """Create a new knowledge proposal in `proposed` state. Never publishes or writes files."""
    if kind not in PROPOSAL_KINDS:
        raise ValueError(f"bad proposal kind {kind!r}")
    if source not in PROPOSAL_SOURCES:
        raise ValueError(f"bad proposal source {source!r}")
    rel = knowledge.clean_path(target_path)
    if kind == "memory":
        if (
            source != "investigation" or not rel.startswith("memories/") or not rel.endswith(".md")
            or not _is_uuid(investigation_id)
            or not investigations.get_investigation(store, org_id, investigation_id)
        ):
            raise ValueError("memories must be proposed by an investigation under memories/")
    elif rel.startswith("memories/"):
        raise ValueError("only memory proposals may target memories/")
    text = str(body or "")
    sha = _clean_sha(base_sha256)
    inv_id = str(investigation_id) if _is_uuid(investigation_id) else None
    doc_id = str(document_id) if _is_uuid(document_id) else None

    existing_doc = knowledge.get_published_document(store, org_id, rel)
    if doc_id is None and existing_doc is not None:
        doc_id = existing_doc["id"]

    if diff is None and (
        kind in ("doc_edit", "guidance_edit") or (kind == "runbook_draft" and sha is not None)
    ):
        old_body = knowledge.get_published_document_body(store, org_id, rel) if existing_doc else None
        diff = compute_unified_diff(old_body, text, path=rel)

    meta = copy.deepcopy(metadata) if isinstance(metadata, dict) else {}
    now = now_utc()
    pid = str(uuid.uuid4())

    if store.is_memory:
        with store.db.lock:
            row = {
                "id": pid,
                "org_id": org_id,
                "document_id": doc_id,
                "legacy_draft_id": legacy_draft_id,
                "kind": kind,
                "source": source,
                "investigation_id": inv_id,
                "slack_channel_id": slack_channel_id,
                "slack_ts": slack_ts,
                "target_path": rel,
                "title": title,
                "base_sha256": sha,
                "body": text,
                "diff": diff,
                "state": "proposed",
                "decided_by": None,
                "decided_at": None,
                "published_at": None,
                "metadata": meta,
                "created_at": now,
            }
            store.db.knowledge_proposals[pid] = row
            return _norm(row)

    with store.connection() as conn:
        row = conn.execute(
            f"""
            INSERT INTO knowledge_proposals (
                id, org_id, document_id, legacy_draft_id, kind, source, investigation_id,
                slack_channel_id, slack_ts, target_path, title, base_sha256, body, diff,
                state, metadata
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'proposed', %s)
            RETURNING {_COLUMNS}
            """,
            (
                pid,
                org_id,
                doc_id,
                legacy_draft_id,
                kind,
                source,
                inv_id,
                slack_channel_id,
                slack_ts,
                rel,
                title,
                sha,
                text,
                diff,
                Jsonb(meta),
            ),
        ).fetchone()
    return _norm(row)


def get_proposal(store, org_id: str, proposal_id: str) -> dict | None:
    if not proposal_id:
        return None
    if store.is_memory:
        with store.db.lock:
            row = _find_memory_row(store, org_id, proposal_id)
            return _norm(row) if row else None
    with store.connection() as conn:
        if _is_uuid(proposal_id):
            row = conn.execute(
                f"SELECT {_COLUMNS} FROM knowledge_proposals WHERE org_id = %s AND id = %s",
                (org_id, proposal_id),
            ).fetchone()
        else:
            row = conn.execute(
                f"SELECT {_COLUMNS} FROM knowledge_proposals WHERE org_id = %s AND legacy_draft_id = %s",
                (org_id, proposal_id),
            ).fetchone()
    return _norm(row) if row else None


def list_proposals(
    store,
    org_id: str,
    *,
    kind: str | None = None,
    source: str | None = None,
    state: str | None = None,
    investigation_id: str | None = None,
    slack_channel_id: str | None = None,
    target_path: str | None = None,
) -> list[dict]:
    if store.is_memory:
        with store.db.lock:
            rows = [
                _norm(r)
                for r in store.db.knowledge_proposals.values()
                if r["org_id"] == org_id
                and (kind is None or r["kind"] == kind)
                and (source is None or r["source"] == source)
                and (state is None or r["state"] == state)
                and (investigation_id is None or str(r.get("investigation_id") or "") == str(investigation_id))
                and (slack_channel_id is None or r.get("slack_channel_id") == slack_channel_id)
                and (target_path is None or r["target_path"] == target_path)
            ]
            rows.sort(key=lambda r: r["created_at"] or "")
            return rows

    clauses = ["org_id = %s"]
    params: list = [org_id]
    if kind is not None:
        clauses.append("kind = %s")
        params.append(kind)
    if source is not None:
        clauses.append("source = %s")
        params.append(source)
    if state is not None:
        clauses.append("state = %s")
        params.append(state)
    if investigation_id is not None:
        clauses.append("investigation_id = %s")
        params.append(investigation_id)
    if slack_channel_id is not None:
        clauses.append("slack_channel_id = %s")
        params.append(slack_channel_id)
    if target_path is not None:
        clauses.append("target_path = %s")
        params.append(target_path)
    with store.connection() as conn:
        rows = conn.execute(
            f"SELECT {_COLUMNS} FROM knowledge_proposals WHERE {' AND '.join(clauses)} ORDER BY created_at ASC",
            params,
        ).fetchall()
    return [_norm(r) for r in rows]


def update_proposal_metadata(
    store,
    org_id: str,
    proposal_id: str,
    *,
    slack_channel_id: str | None = None,
    slack_ts: str | None = None,
    metadata_patch: dict | None = None,
) -> dict | None:
    if store.is_memory:
        with store.db.lock:
            row = _find_memory_row(store, org_id, proposal_id)
            if not row:
                return None
            if slack_channel_id is not None:
                row["slack_channel_id"] = slack_channel_id
            if slack_ts is not None:
                row["slack_ts"] = slack_ts
            if metadata_patch:
                row["metadata"].update(copy.deepcopy(metadata_patch))
            return _norm(row)

    existing = get_proposal(store, org_id, proposal_id)
    if not existing:
        return None
    meta = dict(existing["metadata"])
    if metadata_patch:
        meta.update(metadata_patch)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE knowledge_proposals
            SET slack_channel_id = COALESCE(%s, slack_channel_id),
                slack_ts = COALESCE(%s, slack_ts),
                metadata = %s
            WHERE org_id = %s AND id = %s
            RETURNING {_COLUMNS}
            """,
            (slack_channel_id, slack_ts, Jsonb(meta), org_id, existing["id"]),
        ).fetchone()
    return _norm(row) if row else None


def revise_proposed_body(
    store,
    org_id: str,
    proposal_id: str,
    *,
    body: str,
    metadata_patch: dict | None = None,
) -> dict:
    """Replace the body of a `proposed` draft and keep the previous text in metadata."""
    text = str(body or "")
    if store.is_memory:
        with store.db.lock:
            row = _find_memory_row(store, org_id, proposal_id)
            if not row:
                raise ProposalError(f"proposal {proposal_id!r} not found")
            if row["state"] != "proposed":
                raise InvalidProposalTransitionError(
                    f"proposal {proposal_id!r} is {row['state']!r}, not 'proposed'"
                )
            row["body"] = text
            if metadata_patch:
                row["metadata"].update(copy.deepcopy(metadata_patch))
            return _norm(row)

    existing = get_proposal(store, org_id, proposal_id)
    if not existing:
        raise ProposalError(f"proposal {proposal_id!r} not found")
    if existing["state"] != "proposed":
        raise InvalidProposalTransitionError(
            f"proposal {proposal_id!r} is {existing['state']!r}, not 'proposed'"
        )
    meta = dict(existing["metadata"])
    if metadata_patch:
        meta.update(metadata_patch)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE knowledge_proposals
            SET body = %s, metadata = %s
            WHERE org_id = %s AND id = %s AND state = 'proposed'
            RETURNING {_COLUMNS}
            """,
            (text, Jsonb(meta), org_id, existing["id"]),
        ).fetchone()
    if row is None:
        raise InvalidProposalTransitionError(f"proposal {proposal_id!r} is no longer in 'proposed' state")
    return _norm(row)


def approve_proposal(
    store,
    org_id: str,
    proposal_id: str,
    *,
    decided_by: str,
    body: str | None = None,
    diff: str | None = None,
    metadata_patch: dict | None = None,
) -> dict:
    """Move a `proposed` proposal to `approved` with a person's `decided_by`."""
    who = _require_decider(decided_by)
    now = now_utc()

    if store.is_memory:
        with store.db.lock:
            row = _find_memory_row(store, org_id, proposal_id)
            if not row:
                raise ProposalError(f"proposal {proposal_id!r} not found")
            _check_transition(row["state"], "approved")
            row["state"] = "approved"
            row["decided_by"] = who
            row["decided_at"] = now
            if body is not None:
                row["body"] = str(body)
            if diff is not None:
                row["diff"] = diff
            if metadata_patch:
                row["metadata"].update(copy.deepcopy(metadata_patch))
            return _norm(row)

    existing = get_proposal(store, org_id, proposal_id)
    if not existing:
        raise ProposalError(f"proposal {proposal_id!r} not found")
    _check_transition(existing["state"], "approved")
    meta = dict(existing["metadata"])
    if metadata_patch:
        meta.update(metadata_patch)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE knowledge_proposals
            SET state = 'approved',
                decided_by = %s,
                decided_at = %s,
                body = COALESCE(%s, body),
                diff = COALESCE(%s, diff),
                metadata = %s
            WHERE org_id = %s AND id = %s AND state = 'proposed'
            RETURNING {_COLUMNS}
            """,
            (who, now, body, diff, Jsonb(meta), org_id, existing["id"]),
        ).fetchone()
    if row is None:
        raise InvalidProposalTransitionError(f"proposal {proposal_id!r} is no longer in 'proposed' state")
    return _norm(row)


def reject_proposal(
    store,
    org_id: str,
    proposal_id: str,
    *,
    decided_by: str,
    metadata_patch: dict | None = None,
) -> dict:
    """Move a `proposed` proposal to `rejected`."""
    who = _require_decider(decided_by)
    now = now_utc()

    if store.is_memory:
        with store.db.lock:
            row = _find_memory_row(store, org_id, proposal_id)
            if not row:
                raise ProposalError(f"proposal {proposal_id!r} not found")
            _check_transition(row["state"], "rejected")
            row["state"] = "rejected"
            row["decided_by"] = who
            row["decided_at"] = now
            if metadata_patch:
                row["metadata"].update(copy.deepcopy(metadata_patch))
            return _norm(row)

    existing = get_proposal(store, org_id, proposal_id)
    if not existing:
        raise ProposalError(f"proposal {proposal_id!r} not found")
    _check_transition(existing["state"], "rejected")
    meta = dict(existing["metadata"])
    if metadata_patch:
        meta.update(metadata_patch)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE knowledge_proposals
            SET state = 'rejected',
                decided_by = %s,
                decided_at = %s,
                metadata = %s
            WHERE org_id = %s AND id = %s AND state = 'proposed'
            RETURNING {_COLUMNS}
            """,
            (who, now, Jsonb(meta), org_id, existing["id"]),
        ).fetchone()
    if row is None:
        raise InvalidProposalTransitionError(f"proposal {proposal_id!r} is no longer in 'proposed' state")
    return _norm(row)


def mark_stale(
    store,
    org_id: str,
    proposal_id: str,
    *,
    decided_by: str | None = None,
    metadata_patch: dict | None = None,
) -> dict:
    """Move a `proposed`, `approved`, or `publishing` proposal to `stale`."""
    now = now_utc()

    if store.is_memory:
        with store.db.lock:
            row = _find_memory_row(store, org_id, proposal_id)
            if not row:
                raise ProposalError(f"proposal {proposal_id!r} not found")
            _check_transition(row["state"], "stale")
            row["state"] = "stale"
            if decided_by and not row.get("decided_by"):
                row["decided_by"] = str(decided_by).strip()
            if row.get("decided_at") is None:
                row["decided_at"] = now
            if metadata_patch:
                row["metadata"].update(copy.deepcopy(metadata_patch))
            return _norm(row)

    existing = get_proposal(store, org_id, proposal_id)
    if not existing:
        raise ProposalError(f"proposal {proposal_id!r} not found")
    _check_transition(existing["state"], "stale")
    meta = dict(existing["metadata"])
    if metadata_patch:
        meta.update(metadata_patch)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE knowledge_proposals
            SET state = 'stale',
                decided_by = COALESCE(decided_by, %s),
                decided_at = COALESCE(decided_at, %s),
                metadata = %s
            WHERE org_id = %s AND id = %s AND state IN ('proposed', 'approved', 'publishing')
            RETURNING {_COLUMNS}
            """,
            (decided_by, now, Jsonb(meta), org_id, existing["id"]),
        ).fetchone()
    if row is None:
        raise InvalidProposalTransitionError(f"proposal {proposal_id!r} cannot transition to 'stale'")
    return _norm(row)


def begin_publish(store, org_id: str, proposal_id: str) -> dict:
    """Move an `approved` proposal to `publishing`. Refuses unapproved proposals."""
    if store.is_memory:
        with store.db.lock:
            row = _find_memory_row(store, org_id, proposal_id)
            if not row:
                raise ProposalError(f"proposal {proposal_id!r} not found")
            if row["state"] != "approved":
                if row["state"] == "proposed":
                    raise ProposalApprovalRequiredError("proposal must be approved before publishing")
                raise InvalidProposalTransitionError(
                    f"invalid proposal transition: {row['state']!r} -> 'publishing'"
                )
            _require_decider(row.get("decided_by"))
            row["state"] = "publishing"
            return _norm(row)

    existing = get_proposal(store, org_id, proposal_id)
    if not existing:
        raise ProposalError(f"proposal {proposal_id!r} not found")
    if existing["state"] != "approved":
        if existing["state"] == "proposed":
            raise ProposalApprovalRequiredError("proposal must be approved before publishing")
        raise InvalidProposalTransitionError(
            f"invalid proposal transition: {existing['state']!r} -> 'publishing'"
        )
    _require_decider(existing.get("decided_by"))
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE knowledge_proposals
            SET state = 'publishing'
            WHERE org_id = %s AND id = %s AND state = 'approved'
              AND decided_by IS NOT NULL AND length(btrim(decided_by)) > 0 AND decided_at IS NOT NULL
            RETURNING {_COLUMNS}
            """,
            (org_id, existing["id"]),
        ).fetchone()
    if row is None:
        raise ProposalApprovalRequiredError("proposal must be approved before publishing")
    return _norm(row)


def complete_publish(
    store,
    org_id: str,
    proposal_id: str,
    *,
    document_id: str | None = None,
    metadata_patch: dict | None = None,
) -> dict:
    """Move a `publishing` proposal to `published` and stamp `published_at`."""
    now = now_utc()
    doc_id = str(document_id) if _is_uuid(document_id) else None

    if store.is_memory:
        with store.db.lock:
            row = _find_memory_row(store, org_id, proposal_id)
            if not row:
                raise ProposalError(f"proposal {proposal_id!r} not found")
            if row["state"] != "publishing":
                if row["state"] == "proposed":
                    raise ProposalApprovalRequiredError("proposal must be approved before publishing")
                raise InvalidProposalTransitionError(
                    f"invalid proposal transition: {row['state']!r} -> 'published'"
                )
            _require_decider(row.get("decided_by"))
            row["state"] = "published"
            row["published_at"] = now
            if doc_id is not None:
                row["document_id"] = doc_id
            if metadata_patch:
                row["metadata"].update(copy.deepcopy(metadata_patch))
            return _norm(row)

    existing = get_proposal(store, org_id, proposal_id)
    if not existing:
        raise ProposalError(f"proposal {proposal_id!r} not found")
    if existing["state"] != "publishing":
        if existing["state"] == "proposed":
            raise ProposalApprovalRequiredError("proposal must be approved before publishing")
        raise InvalidProposalTransitionError(
            f"invalid proposal transition: {existing['state']!r} -> 'published'"
        )
    _require_decider(existing.get("decided_by"))
    meta = dict(existing["metadata"])
    if metadata_patch:
        meta.update(metadata_patch)
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE knowledge_proposals
            SET state = 'published',
                published_at = %s,
                document_id = COALESCE(%s, document_id),
                metadata = %s
            WHERE org_id = %s AND id = %s AND state = 'publishing'
              AND decided_by IS NOT NULL AND length(btrim(decided_by)) > 0 AND decided_at IS NOT NULL
            RETURNING {_COLUMNS}
            """,
            (now, doc_id, Jsonb(meta), org_id, existing["id"]),
        ).fetchone()
    if row is None:
        raise InvalidProposalTransitionError(f"proposal {proposal_id!r} is not in 'publishing' state")
    return _norm(row)


def rollback_publish(store, org_id: str, proposal_id: str) -> dict:
    """Return a `publishing` proposal back to `approved` after a transient write failure."""
    if store.is_memory:
        with store.db.lock:
            row = _find_memory_row(store, org_id, proposal_id)
            if not row:
                raise ProposalError(f"proposal {proposal_id!r} not found")
            _check_transition(row["state"], "approved")
            row["state"] = "approved"
            return _norm(row)

    existing = get_proposal(store, org_id, proposal_id)
    if not existing:
        raise ProposalError(f"proposal {proposal_id!r} not found")
    _check_transition(existing["state"], "approved")
    with store.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE knowledge_proposals
            SET state = 'approved'
            WHERE org_id = %s AND id = %s AND state = 'publishing'
            RETURNING {_COLUMNS}
            """,
            (org_id, existing["id"]),
        ).fetchone()
    if row is None:
        raise InvalidProposalTransitionError(f"proposal {proposal_id!r} is not in 'publishing' state")
    return _norm(row)


def check_base_sha(store, org_id: str, proposal: dict) -> bool:
    """Return True when the target document still matches `proposal['base_sha256']`."""
    base_sha = proposal.get("base_sha256")
    doc = knowledge.get_published_document(store, org_id, proposal["target_path"])
    if base_sha is not None:
        return doc is not None and doc.get("sha256") == base_sha
    if (proposal.get("metadata") or {}).get("expect_new"):
        return doc is None
    return True


def _atomic_project(kb_dir: str, rel_path: str, text: str) -> None:
    full = os.path.join(kb_dir, rel_path)
    parent = os.path.dirname(full)
    os.makedirs(parent, exist_ok=True)
    tmp = os.path.join(parent, f".tmp-{os.getpid()}-{uuid.uuid4().hex[:12]}-{os.path.basename(full)}")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, full)
    finally:
        if os.path.lexists(tmp):
            os.remove(tmp)


def publish_proposal(
    store,
    org_id: str,
    proposal_id: str,
    *,
    kb_dir: str | None = None,
    write_fn=None,
    on_publishing=None,
) -> dict:
    """Publish an `approved` proposal through `publishing` -> `published`.

    - Refuses any proposal that is not `approved` with `decided_by` set.
    - Moves to `stale` and writes nothing if `base_sha256` no longer matches.
    - While in `publishing`, retrieval (`get_published_document`, `list_published_documents`)
      does not see the new text.
    """
    prop = get_proposal(store, org_id, proposal_id)
    if prop is None:
        raise ProposalError(f"proposal {proposal_id!r} not found")
    if prop["state"] != "approved":
        if prop["state"] == "proposed":
            raise ProposalApprovalRequiredError("proposal must be approved before publishing")
        raise InvalidProposalTransitionError(
            f"cannot publish proposal in state {prop['state']!r}"
        )
    _require_decider(prop.get("decided_by"))

    layer = prop["metadata"].get("instruction_layer")
    if layer:
        subject = prop["metadata"].get("owner_id")
        old_body = instructions.get(store, org_id, layer, subject)
        old_sha = knowledge.sha256_text(old_body) if old_body is not None else None
        if prop["base_sha256"] != old_sha:
            mark_stale(store, org_id, prop["id"], decided_by=prop["decided_by"])
            raise ProposalStaleError(prop["target_path"])
        begin_publish(store, org_id, prop["id"])
        try:
            saved = instructions.save(
                store, org_id, layer, prop["body"], subject=subject,
                created_by=prop["decided_by"], expected_body=old_body,
            )
        except Exception:
            rollback_publish(store, org_id, prop["id"])
            raise
        if not saved:
            mark_stale(store, org_id, prop["id"], decided_by=prop["decided_by"])
            raise ProposalStaleError(prop["target_path"])
        return complete_publish(store, org_id, prop["id"])

    if not check_base_sha(store, org_id, prop):
        mark_stale(store, org_id, prop["id"], decided_by=prop["decided_by"])
        raise ProposalStaleError(prop["target_path"])

    publishing = begin_publish(store, org_id, prop["id"])
    doc_kind = document_kind_for_proposal(publishing["kind"], publishing["target_path"])
    created_placeholder = projected_memory = False
    try:
        _, created_placeholder = knowledge.reserve_publishing_document(
            store,
            org_id,
            path=publishing["target_path"],
            kind=doc_kind,
            title=publishing.get("title") or publishing["target_path"].rsplit("/", 1)[-1],
            source=publishing["source"],
        )
        if on_publishing is not None:
            on_publishing(publishing)

        if write_fn is not None:
            write_result = write_fn(publishing) or {}
            doc_id = write_result.get("document_id")
            if doc_id is None:
                doc = knowledge.get_published_document(store, org_id, publishing["target_path"])
                doc_id = doc["id"] if doc else None
            meta_patch = write_result.get("metadata_patch")
        elif doc_kind == "skill":
            from ..skills import authoring_warnings, parse_document
            from .skills import publish_edit

            skill = parse_document(publishing["target_path"], publishing["body"])
            res = publish_edit(store, org_id, name=skill.name, description=skill.description,
                               body=skill.body, proposal=publishing)
            doc_id = res["document"]["id"]
            meta_patch = {"published_version": res["document"]["version"], "warnings": authoring_warnings(skill.body)}
        else:
            is_memory = publishing["kind"] == "memory"
            if is_memory and kb_dir:
                _atomic_project(kb_dir, publishing["target_path"], publishing["body"])
                projected_memory = True
            alert_rule = publishing["metadata"].get("alert_rule") if is_memory else None
            summary = knowledge.extract_summary(publishing["body"])
            if alert_rule:
                summary = f"{alert_rule}: {summary}"[:knowledge.SUMMARY_MAX_CHARS]
            res = knowledge.put_document_version(
                store,
                org_id,
                path=publishing["target_path"],
                body=publishing["body"],
                kind=doc_kind,
                title=publishing.get("title") or publishing["target_path"].rsplit("/", 1)[-1],
                source=publishing["source"],
                status="published",
                created_by=publishing["decided_by"],
                memory_proposal_id=publishing["id"] if is_memory else None,
                summary=summary,
            )
            doc_id = res["document"]["id"]
            if not is_memory and kb_dir and os.path.isdir(kb_dir):
                _atomic_project(kb_dir, publishing["target_path"], res["version"]["body"])
            meta_patch = {"published_version": res["document"]["version"]}
    except ProposalStaleError:
        if created_placeholder:
            knowledge.delete_publishing_placeholder(store, org_id, publishing["target_path"])
        mark_stale(store, org_id, publishing["id"], decided_by=publishing["decided_by"])
        raise
    except Exception:
        if created_placeholder:
            knowledge.delete_publishing_placeholder(store, org_id, publishing["target_path"])
            if projected_memory:
                try:
                    os.unlink(os.path.join(kb_dir, publishing["target_path"]))
                except FileNotFoundError:
                    pass
        rollback_publish(store, org_id, publishing["id"])
        raise

    return complete_publish(
        store,
        org_id,
        publishing["id"],
        document_id=doc_id,
        metadata_patch=meta_patch,
    )
