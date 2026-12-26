"""GitHub code & change history ingestion and read-only MCP tools (M14-02, REQ-ENG-157).

Ingests merged pull requests, commits, and a symbol-level code index from
configured GitHub repositories per org. All stored summaries and snippets pass
through secret redaction, summaries are capped at 500 characters, and code
index snippets are capped at 20 lines (never full file contents). Cursors
advance only after a full page commits so mid-page failures retry cleanly.
"""

from __future__ import annotations

import fnmatch
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Protocol

MAX_SUMMARY_CHARS = 500
MAX_SNIPPET_LINES = 20
DEFAULT_POLL_INTERVAL_MINUTES = 15

_TOKEN_RE = re.compile(
    r"(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|ghs_[A-Za-z0-9]{20,}"
    r"|gho_[A-Za-z0-9]{20,}|Bearer\s+\S+|xox[baprs]-[A-Za-z0-9-]+)",
    re.IGNORECASE,
)

_SYMBOL_RE = re.compile(
    r"^\s*(?:async\s+def|def|class|function|export\s+(?:async\s+)?function|const|type|interface)\s+([A-Za-z_][A-Za-z0-9_]*)"
)


def redact_text(text: str, *extra_secrets: str) -> str:
    cleaned = _TOKEN_RE.sub("[REDACTED]", text or "")
    for secret in extra_secrets:
        if secret:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def _parse_iso(ts: str | datetime) -> datetime:
    if isinstance(ts, datetime):
        return ts if ts.tzinfo is not None else ts.replace(tzinfo=timezone.utc)
    dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _cap_snippet(snippet: str, max_lines: int = MAX_SNIPPET_LINES) -> str:
    lines = (snippet or "").splitlines()
    return "\n".join(lines[:max_lines])


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    read_only: bool = True


READ_ONLY_TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="github.recent_changes",
        description="List recent merged PRs and commits matching a service or file path since a timestamp.",
        read_only=True,
    ),
    ToolSpec(
        name="github.search_code",
        description="Search indexed repository symbols and capped snippets, returning path and line numbers.",
        read_only=True,
    ),
)


@dataclass
class RepoSource:
    id: str
    org_id: str
    connection_id: str
    owner: str
    repo: str
    default_branch: str = "main"
    paths: tuple[str, ...] = ()
    cursor_merged_at: datetime | None = None
    cursor_sha: str | None = None
    enabled: bool = True


@dataclass
class ChangeEvent:
    id: str
    org_id: str
    repo_source_id: str
    kind: str  # 'pr_merged' | 'commit'
    ref: str
    merged_at: datetime
    author: str
    title: str
    files: tuple[dict[str, Any], ...] = ()
    summary: str = ""


@dataclass
class CodeIndexEntry:
    id: str
    org_id: str
    repo_source_id: str
    path: str
    blob_sha: str
    symbols: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    snippet: str = ""


class GitHubIngestClient(Protocol):
    def list_merged_prs_page(
        self, owner: str, repo: str, *, since: datetime | None, page: int
    ) -> tuple[list[dict[str, Any]], bool]: ...

    def list_commits_page(
        self, owner: str, repo: str, *, branch: str, since_sha: str | None, page: int
    ) -> tuple[list[dict[str, Any]], bool]: ...


class GitHubChangeStore:
    """Org-scoped store for repo_sources, change_events, and code_index."""

    def __init__(self) -> None:
        self._sources: dict[str, RepoSource] = {}
        # Keyed by (repo_source_id, kind, ref) for idempotent upserts
        self._events: dict[tuple[str, str, str], ChangeEvent] = {}
        # Keyed by (repo_source_id, path, blob_sha)
        self._code_index: dict[tuple[str, str, str], CodeIndexEntry] = {}

    def register_source(
        self,
        *,
        org_id: str,
        connection_id: str,
        owner: str,
        repo: str,
        default_branch: str = "main",
        paths: Iterable[str] = (),
        enabled: bool = True,
        source_id: str | None = None,
    ) -> RepoSource:
        if not org_id or not org_id.strip():
            raise ValueError("org_id is required")
        src = RepoSource(
            id=source_id or f"rsrc-{uuid.uuid4().hex[:12]}",
            org_id=org_id.strip(),
            connection_id=connection_id.strip(),
            owner=owner.strip(),
            repo=repo.strip(),
            default_branch=default_branch.strip() or "main",
            paths=tuple(str(p).strip() for p in paths if str(p).strip()),
            enabled=bool(enabled),
        )
        self._sources[src.id] = src
        return src

    def get_source(self, source_id: str) -> RepoSource | None:
        return self._sources.get(source_id)

    def _matches_paths(self, path: str, globs: tuple[str, ...]) -> bool:
        if not globs:
            return True
        return any(fnmatch.fnmatch(path, g) for g in globs)

    def _normalize_files(
        self, files: Iterable[Mapping[str, Any]], globs: tuple[str, ...]
    ) -> tuple[dict[str, Any], ...]:
        out: list[dict[str, Any]] = []
        for f in files:
            p = str(f.get("path") or f.get("filename") or "").strip()
            if not p or not self._matches_paths(p, globs):
                continue
            out.append(
                {
                    "path": p,
                    "additions": int(f.get("additions", 0)),
                    "deletions": int(f.get("deletions", 0)),
                }
            )
        return tuple(out)

    def ingest_source(
        self,
        source_id: str,
        client: GitHubIngestClient,
        *,
        extra_secrets: Iterable[str] = (),
    ) -> int:
        """Page merged PRs and commits from the source's cursor.

        Commits each page atomically and advances `cursor_merged_at` / `cursor_sha`
        ONLY after the full page succeeds; any error mid-page leaves the old cursor
        untouched so the next run retries from that cursor.
        """
        src = self._sources.get(source_id)
        if src is None or not src.enabled:
            return 0
        secrets = tuple(extra_secrets)
        ingested = 0

        # 1. Merged PRs
        page = 1
        while True:
            items, has_more = client.list_merged_prs_page(
                src.owner, src.repo, since=src.cursor_merged_at, page=page
            )
            staged: list[tuple[tuple[str, str, str], ChangeEvent]] = []
            max_merged = src.cursor_merged_at
            for item in items:
                merged_at = _parse_iso(item["merged_at"])
                ref = str(item["number"])
                summary = redact_text(str(item.get("summary") or item.get("body") or ""), *secrets)[
                    :MAX_SUMMARY_CHARS
                ]
                title = redact_text(str(item.get("title") or ""), *secrets)
                ev = ChangeEvent(
                    id=f"chg-{uuid.uuid4().hex[:12]}",
                    org_id=src.org_id,
                    repo_source_id=src.id,
                    kind="pr_merged",
                    ref=ref,
                    merged_at=merged_at,
                    author=str(item.get("author") or ""),
                    title=title,
                    files=self._normalize_files(item.get("files") or (), src.paths),
                    summary=summary,
                )
                staged.append(((src.id, "pr_merged", ref), ev))
                if max_merged is None or merged_at > max_merged:
                    max_merged = merged_at

            # Commit full page, then advance cursor
            for key, ev in staged:
                if key not in self._events:
                    ingested += 1
                self._events[key] = ev
            src.cursor_merged_at = max_merged
            if not has_more:
                break
            page += 1

        # 2. Commits
        page = 1
        while True:
            items, has_more = client.list_commits_page(
                src.owner, src.repo, branch=src.default_branch, since_sha=src.cursor_sha, page=page
            )
            staged_commits: list[tuple[tuple[str, str, str], ChangeEvent]] = []
            newest_sha = src.cursor_sha
            for item in items:
                sha = str(item["sha"])
                committed_at = _parse_iso(item["merged_at"])
                summary = redact_text(str(item.get("summary") or item.get("message") or ""), *secrets)[
                    :MAX_SUMMARY_CHARS
                ]
                title = redact_text(str(item.get("title") or summary.splitlines()[0] if summary else ""), *secrets)
                ev = ChangeEvent(
                    id=f"chg-{uuid.uuid4().hex[:12]}",
                    org_id=src.org_id,
                    repo_source_id=src.id,
                    kind="commit",
                    ref=sha,
                    merged_at=committed_at,
                    author=str(item.get("author") or ""),
                    title=title,
                    files=self._normalize_files(item.get("files") or (), src.paths),
                    summary=summary,
                )
                staged_commits.append(((src.id, "commit", sha), ev))
                newest_sha = sha

            for key, ev in staged_commits:
                if key not in self._events:
                    ingested += 1
                self._events[key] = ev
            src.cursor_sha = newest_sha
            if not has_more:
                break
            page += 1

        return ingested

    def index_file(
        self,
        *,
        org_id: str,
        repo_source_id: str,
        path: str,
        blob_sha: str,
        content: str,
        extra_secrets: Iterable[str] = (),
    ) -> CodeIndexEntry | None:
        """Extract symbols and a <=20-line snippet around the first symbol match.

        Never stores full file contents; files with no symbol matches are skipped.
        """
        src = self._sources.get(repo_source_id)
        if src is None or src.org_id != org_id:
            raise PermissionError("repo_source_id not found in org")

        lines = content.splitlines()
        symbols: list[dict[str, Any]] = []
        for idx, line in enumerate(lines, start=1):
            m = _SYMBOL_RE.match(line)
            if m:
                symbols.append({"name": m.group(1), "line": idx})

        if not symbols:
            return None

        first_line = symbols[0]["line"]
        start = max(0, first_line - 1)
        raw_snippet = "\n".join(lines[start : start + MAX_SNIPPET_LINES])
        redacted_snippet = _cap_snippet(redact_text(raw_snippet, *extra_secrets), MAX_SNIPPET_LINES)

        entry = CodeIndexEntry(
            id=f"cidx-{uuid.uuid4().hex[:12]}",
            org_id=org_id,
            repo_source_id=repo_source_id,
            path=path,
            blob_sha=blob_sha,
            symbols=tuple(symbols),
            snippet=redacted_snippet,
        )
        self._code_index[(repo_source_id, path, blob_sha)] = entry
        return entry

    def recent_changes(
        self,
        *,
        org_id: str,
        service_or_path: str = "",
        since: datetime | str | None = None,
    ) -> list[dict[str, Any]]:
        """Read-only MCP tool `github.recent_changes` (strictly org-scoped)."""
        since_dt = _parse_iso(since) if since is not None else None
        needle = (service_or_path or "").strip().lower()
        matches: list[ChangeEvent] = []

        for ev in self._events.values():
            if ev.org_id != org_id:
                continue
            if since_dt is not None and ev.merged_at < since_dt:
                continue
            if needle:
                in_files = any(needle in str(f.get("path", "")).lower() for f in ev.files)
                in_title = needle in ev.title.lower() or needle in ev.summary.lower()
                if not (in_files or in_title):
                    continue
            matches.append(ev)

        matches.sort(key=lambda e: e.merged_at, reverse=True)
        return [
            {
                "id": ev.id,
                "org_id": ev.org_id,
                "repo_source_id": ev.repo_source_id,
                "kind": ev.kind,
                "ref": ev.ref,
                "merged_at": ev.merged_at.isoformat(),
                "author": ev.author,
                "title": ev.title,
                "files": list(ev.files),
                "summary": ev.summary,
            }
            for ev in matches
        ]

    def search_code(
        self,
        *,
        org_id: str,
        query: str,
        repo_source_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Read-only MCP tool `github.search_code` returning path, line, and capped snippet."""
        q = (query or "").strip().lower()
        if not q:
            return []
        hits: list[dict[str, Any]] = []
        for entry in self._code_index.values():
            if entry.org_id != org_id:
                continue
            if repo_source_id is not None and entry.repo_source_id != repo_source_id:
                continue
            for sym in entry.symbols:
                if q in str(sym["name"]).lower() or q in entry.path.lower():
                    hits.append(
                        {
                            "repo_source_id": entry.repo_source_id,
                            "path": entry.path,
                            "line": sym["line"],
                            "symbol": sym["name"],
                            "snippet": entry.snippet,
                        }
                    )
        hits.sort(key=lambda h: (h["path"], h["line"]))
        return hits

    def list_tools(self) -> list[ToolSpec]:
        """Return only read-only GitHub tools (no write tools registered)."""
        return list(READ_ONLY_TOOLS)
