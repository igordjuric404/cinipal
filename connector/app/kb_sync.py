"""Per-source knowledge base sync engine (M09-03).

Covers:
- REQ-KNW-025: Initial sync on source creation, recurring sync at `interval_s`, and manual `start_sync`.
- REQ-KNW-026: Per-run status/counts/redacted error and preserved `last_success_at` on failures.
- REQ-KNW-027: Deleted or moved source files are removed from the KB volume and tombstoned (`deleted_at`).
- REQ-KNW-028: Imported documents are overwritten on next sync and refused for in-app edits.
- REQ-KNW-029: Default `*.md`-only filter; non-`.md` files are skipped and counted (`skipped_non_md`) without failing.
- REQ-KNW-031: Walks `.md` files at arbitrary depth under `root_path`.
- REQ-KNW-032: Refuses `root_path` containing `..` (at create and at sync) and never follows symlinks.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import posixpath
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from . import kb
from .messages import redact

DEFAULT_INTERVAL_S: dict[str, int] = {
    "github": 900,
    "local_seed": 3600,
}


class SourcePathError(ValueError):
    """Raised when a knowledge source root_path contains `..` or invalid traversal."""


@dataclass
class KBSource:
    id: str
    org_id: str
    kind: str
    root_path: str
    connection_id: str | None = None
    include: list[str] = field(default_factory=lambda: ["*.md"])
    exclude: list[str] = field(default_factory=list)
    team_id: str | None = None
    interval_s: int = 900
    last_success_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_run_at: datetime | None = None


@dataclass
class KBSyncRun:
    id: str
    org_id: str
    source_id: str
    started_at: datetime
    finished_at: datetime | None = None
    status: str = "ok"
    added: int = 0
    updated: int = 0
    removed: int = 0
    skipped_non_md: int = 0
    error: str | None = None


@dataclass
class KBDocument:
    id: str
    org_id: str
    source_id: str
    path: str
    sha256: str
    origin: str = "imported"
    deleted_at: datetime | None = None
    last_seen_run_id: str | None = None


def validate_root_path(root_path: str) -> str:
    """REQ-KNW-032: Refuse any `root_path` containing a `..` segment, before or after normalization."""
    raw = (root_path or "").strip()
    if not raw:
        raise SourcePathError("root_path is required (REQ-KNW-032)")
    raw_posix = raw.replace("\\", "/")
    if ".." in raw_posix.split("/"):
        raise SourcePathError(f"root_path {raw!r} contains forbidden '..' segment (REQ-KNW-032)")
    norm = posixpath.normpath(raw_posix)
    if ".." in PurePosixPath(norm).parts:
        raise SourcePathError(f"normalized root_path {norm!r} contains forbidden '..' segment (REQ-KNW-032)")
    return raw


def _matches_filters(rel_path: str, include: list[str], exclude: list[str]) -> bool:
    name = posixpath.basename(rel_path)
    inc = any(fnmatch.fnmatchcase(name, pat) or fnmatch.fnmatchcase(rel_path, pat) for pat in include)
    if not inc:
        return False
    exc = any(fnmatch.fnmatchcase(name, pat) or fnmatch.fnmatchcase(rel_path, pat) for pat in exclude)
    return not exc


def _walk_local_directory(root_dir: str) -> dict[str, bytes]:
    """Walk `root_dir` at any depth without following symlinks (REQ-KNW-031, REQ-KNW-032)."""
    root_p = Path(root_dir)
    if not root_p.exists() or not root_p.is_dir():
        raise FileNotFoundError(f"source directory not found: {root_dir}")
    resolved_root = root_p.resolve()
    files: dict[str, bytes] = {}
    for cur_dir, dirnames, filenames in os.walk(root_p, followlinks=False):
        # Never descend into symlinked directories
        dirnames[:] = [d for d in sorted(dirnames) if not os.path.islink(os.path.join(cur_dir, d))]
        for fname in sorted(filenames):
            full = os.path.join(cur_dir, fname)
            if os.path.islink(full):
                continue
            try:
                resolved = Path(full).resolve()
                resolved.relative_to(resolved_root)
            except ValueError:
                continue
            rel = Path(full).relative_to(root_p).as_posix()
            files[rel] = Path(full).read_bytes()
    return files


class SourceSyncEngine:
    """In-process per-source KB sync engine compatible with M09-01 connections and M09-04 GitHub."""

    def __init__(
        self,
        kb_dir: str | Path,
        *,
        file_lister: Callable[[KBSource], dict[str, bytes]] | None = None,
        connection_checker: Callable[[str, str], Any] | None = None,
    ) -> None:
        self.kb_dir = Path(kb_dir)
        self.kb_dir.mkdir(parents=True, exist_ok=True)
        self._file_lister = file_lister
        self._connection_checker = connection_checker
        self.sources: dict[str, KBSource] = {}
        self.runs: list[KBSyncRun] = []
        self.documents: dict[tuple[str, str], KBDocument] = {}

    def _update_imported_manifest(self) -> None:
        active_imported = sorted(
            doc.path
            for doc in self.documents.values()
            if doc.origin == "imported" and doc.deleted_at is None
        )
        manifest_path = self.kb_dir / kb.IMPORTED_MANIFEST
        manifest_path.write_text(json.dumps(active_imported, indent=2), encoding="utf-8")

    def create_source(
        self,
        *,
        org_id: str,
        kind: str,
        root_path: str,
        connection_id: str | None = None,
        include: list[str] | None = None,
        exclude: list[str] | None = None,
        team_id: str | None = None,
        interval_s: int | None = None,
        now: datetime | None = None,
    ) -> tuple[KBSource, KBSyncRun]:
        if kind not in ("local_seed", "github"):
            raise ValueError(f"unsupported source kind {kind!r}")
        validate_root_path(root_path)
        if connection_id and self._connection_checker is not None:
            self._connection_checker(org_id, connection_id)

        ts = now or datetime.now(timezone.utc)
        src = KBSource(
            id=f"src-{uuid.uuid4().hex[:12]}",
            org_id=org_id,
            kind=kind,
            connection_id=connection_id,
            root_path=root_path,
            include=list(include) if include is not None else ["*.md"],
            exclude=list(exclude) if exclude is not None else [],
            team_id=team_id,
            interval_s=interval_s if interval_s is not None else DEFAULT_INTERVAL_S[kind],
            created_at=ts,
        )
        self.sources[src.id] = src
        run = self.start_sync(src.id, now=ts)
        return src, run

    def start_sync(self, source_id: str, *, now: datetime | None = None) -> KBSyncRun:
        if source_id not in self.sources:
            raise KeyError(f"unknown source_id {source_id!r}")
        src = self.sources[source_id]
        started = now or datetime.now(timezone.utc)
        run = KBSyncRun(
            id=f"run-{uuid.uuid4().hex[:12]}",
            org_id=src.org_id,
            source_id=src.id,
            started_at=started,
        )
        src.last_run_at = started

        try:
            validate_root_path(src.root_path)
            raw_files = self._file_lister(src) if self._file_lister is not None else _walk_local_directory(src.root_path)

            seen_paths: set[str] = set()
            for rel_path, content in sorted(raw_files.items()):
                norm_rel = rel_path.replace("\\", "/").lstrip("/")
                if ".." in PurePosixPath(norm_rel).parts:
                    raise SourcePathError(f"source file path {rel_path!r} contains '..' (REQ-KNW-032)")
                if not _matches_filters(norm_rel, src.include, src.exclude):
                    run.skipped_non_md += 1
                    continue

                seen_paths.add(norm_rel)
                digest = hashlib.sha256(content).hexdigest()
                dest = self.kb_dir / norm_rel
                key = (src.id, norm_rel)
                existing = self.documents.get(key)

                disk_bytes = dest.read_bytes() if dest.is_file() else None
                disk_digest = hashlib.sha256(disk_bytes).hexdigest() if disk_bytes is not None else None

                if existing is None or existing.deleted_at is not None:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(content)
                    self.documents[key] = KBDocument(
                        id=existing.id if existing else f"doc-{uuid.uuid4().hex[:12]}",
                        org_id=src.org_id,
                        source_id=src.id,
                        path=norm_rel,
                        sha256=digest,
                        origin="imported",
                        deleted_at=None,
                        last_seen_run_id=run.id,
                    )
                    run.added += 1
                elif existing.sha256 != digest or disk_digest != digest:
                    # REQ-KNW-028: Overwrite any in-app or on-disk edit to imported docs
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(content)
                    existing.sha256 = digest
                    existing.deleted_at = None
                    existing.last_seen_run_id = run.id
                    run.updated += 1
                else:
                    existing.last_seen_run_id = run.id

            # REQ-KNW-027: Remove deleted/moved files from KB volume and tombstone row
            for (sid, doc_path), doc in list(self.documents.items()):
                if sid != src.id or doc.deleted_at is not None:
                    continue
                if doc_path not in seen_paths:
                    dest = self.kb_dir / doc_path
                    if dest.is_file():
                        dest.unlink()
                    doc.deleted_at = started
                    run.removed += 1

            self._update_imported_manifest()
            run.status = "ok"
            run.finished_at = now or datetime.now(timezone.utc)
            src.last_success_at = run.finished_at
        except Exception as exc:
            run.status = "failed"
            run.error = redact(str(exc))
            run.finished_at = now or datetime.now(timezone.utc)

        self.runs.append(run)
        return run

    def run_due_syncs(self, *, now: datetime | None = None) -> list[KBSyncRun]:
        """Trigger recurring syncs for every source whose `interval_s` has elapsed (REQ-KNW-025)."""
        ts = now or datetime.now(timezone.utc)
        triggered: list[KBSyncRun] = []
        for src in self.sources.values():
            if src.last_run_at is None or (ts - src.last_run_at) >= timedelta(seconds=src.interval_s):
                triggered.append(self.start_sync(src.id, now=ts))
        return triggered

    def source_status(self, source_id: str) -> dict[str, Any]:
        """REQ-KNW-026: Return last_success_at, latest run, and failed runs for a source."""
        src = self.sources[source_id]
        src_runs = [r for r in self.runs if r.source_id == source_id]
        return {
            "source_id": src.id,
            "kind": src.kind,
            "last_success_at": src.last_success_at,
            "latest_run": src_runs[-1] if src_runs else None,
            "failed_runs": [r for r in src_runs if r.status == "failed"],
        }
