"""GitHub read-only connector and directory import (M09-04).

Covers:
- REQ-DEP-130: Streams source code via GitHub API at runtime; stores only snippets
  capped at `snippet_max_lines` (default 40) in investigation evidence.
- REQ-DEP-210: No checkout path ships in M09; any checkout request for an out-of-scope
  repository is refused.
- REQ-DEP-211, REQ-INT-072: Registers read tools only; write-tool list is empty.
- REQ-DEP-212: No `git clone`, `git fetch`, or `git remote` subprocesses.
- REQ-DEP-220: GitHub App must have read-only permissions on `contents` and `pull_requests`
  and no write/admin permissions anywhere.
- REQ-INT-054, REQ-INT-055: Enforces `disable_writes` (default True when omitted).
- REQ-INT-101: Enforces `scope.mode` (`repositories` or `organization`); out-of-scope
  repositories return not-found.
- REQ-INT-226: PAT connections require `repo` and `read:org` in `X-OAuth-Scopes`.
- REQ-KNW-022: Directory import imports only `*.md` files from one repository directory.
"""

from __future__ import annotations

import base64
import fnmatch
import os
import re
from typing import Any, Callable
from urllib.parse import quote

import httpx

from common.github_identity import GitHubPermissionError, WRITE_APP_PERMISSIONS, validate_write_app_permissions

try:  # Optional official PyGithub SDK (D25)
    from github import Auth as _PyGithubAuth  # noqa: F401
    from github import Github as _PyGithub  # noqa: F401
except ImportError:  # pragma: no cover - fallback uses injected httpx transport
    _PyGithub = None
    _PyGithubAuth = None

DEFAULT_SNIPPET_MAX_LINES = 40
REQUIRED_PAT_SCOPES: frozenset[str] = frozenset({"repo", "read:org"})


class GitHubConfigError(ValueError):
    """Raised when GitHub connection configuration is invalid."""


class GitHubAuthError(PermissionError):
    """Raised when GitHub App permissions or PAT scopes fail validation."""


class GitHubNotFoundError(LookupError):
    """Raised when a requested repository is outside connection scope (REQ-INT-101)."""


class GitHubWriteRefusedError(PermissionError):
    """Raised when a write tool call is refused (REQ-DEP-211, REQ-INT-054, 055, 072)."""


class GitHubCheckoutRefusedError(PermissionError):
    """Raised when a checkout is requested in M09 or outside scope (REQ-DEP-210)."""


def config_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["auth_mode", "secret_ref", "scope", "environment"],
        "properties": {
            "base_url": {"type": "string", "default": "https://api.github.com"},
            "auth_mode": {"type": "string", "enum": ["app", "pat"]},
            "secret_ref": {"type": "string", "minLength": 1},
            "scope": {
                "type": "object",
                "required": ["mode"],
                "properties": {
                    "mode": {"type": "string", "enum": ["repositories", "organization"]},
                    "repositories": {"type": "array", "items": {"type": "string"}},
                    "organization": {"type": "string"},
                },
            },
            "disable_writes": {"type": "boolean", "default": True},
            "snippet_max_lines": {"type": "integer", "minimum": 1, "default": DEFAULT_SNIPPET_MAX_LINES},
            "environment": {"type": "string", "minLength": 1},
            "permissions": {"type": "object"},
            "required_write_permissions": {
                "type": "object",
                "default": {"contents": "write", "pull_requests": "write", "actions": "write"},
            },
        },
    }


def validate_app_permissions(permissions: dict[str, Any]) -> None:
    """REQ-DEP-220: App must be read-only on contents and pull_requests, with zero write/admin permissions."""
    norm = {str(k).strip().lower(): str(v).strip().lower() for k, v in (permissions or {}).items()}
    for perm, level in norm.items():
        if level in ("write", "admin"):
            raise GitHubAuthError(
                f"GitHub App has forbidden {level!r} permission on {perm!r}; must be read-only (REQ-DEP-220)"
            )
    if norm.get("contents") != "read" or norm.get("pull_requests") != "read":
        raise GitHubAuthError(
            "GitHub App must grant read-only permissions on 'contents' and 'pull_requests' (REQ-DEP-220)"
        )


def validate_pat_scopes(header_value: str | None) -> set[str]:
    """REQ-INT-226: Classic PAT must include both `repo` and `read:org` in X-OAuth-Scopes."""
    scopes = {s.strip().lower() for s in (header_value or "").split(",") if s.strip()}
    missing = sorted(REQUIRED_PAT_SCOPES - scopes)
    if missing:
        raise GitHubAuthError(
            f"GitHub PAT is missing required OAuth scopes: {', '.join(missing)} (REQ-INT-226)"
        )
    return scopes


class GitHubReadOnlyConnector:
    """Read-only GitHub API connector with scope enforcement, snippet cap, and directory markdown import."""

    plugin_type = "github"
    has_checkout_path = False

    def __init__(
        self,
        config: dict[str, Any],
        *,
        secret_provider: Callable[[str], str],
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        auth_mode = str(config.get("auth_mode") or "").strip().lower()
        if auth_mode not in ("app", "pat"):
            raise GitHubConfigError(f"auth_mode must be 'app' or 'pat', got {auth_mode!r}")

        secret_ref = str(config.get("secret_ref") or "").strip()
        environment = str(config.get("environment") or "").strip()
        if not secret_ref or not environment:
            raise GitHubConfigError("secret_ref and environment are required")

        scope = dict(config.get("scope") or {})
        scope_mode = str(scope.get("mode") or "").strip().lower()
        if scope_mode == "repositories":
            repos = [str(r).strip().lower() for r in (scope.get("repositories") or []) if str(r).strip()]
            if not repos:
                raise GitHubConfigError("scope.repositories must be non-empty when scope.mode='repositories'")
            clean_scope: dict[str, Any] = {"mode": "repositories", "repositories": repos}
        elif scope_mode == "organization":
            org = str(scope.get("organization") or "").strip().lower()
            if not org:
                raise GitHubConfigError("scope.organization is required when scope.mode='organization'")
            clean_scope = {"mode": "organization", "organization": org}
        else:
            raise GitHubConfigError(f"scope.mode must be 'repositories' or 'organization', got {scope_mode!r}")

        # REQ-INT-054, REQ-INT-055: default to True when omitted (token-only connections are read-only)
        disable_writes = True if "disable_writes" not in config else bool(config["disable_writes"])
        snippet_max_lines = int(config.get("snippet_max_lines") or DEFAULT_SNIPPET_MAX_LINES)
        if snippet_max_lines < 1:
            raise GitHubConfigError("snippet_max_lines must be >= 1")

        self.config = {
            "base_url": str(config.get("base_url") or "https://api.github.com").rstrip("/"),
            "auth_mode": auth_mode,
            "secret_ref": secret_ref,
            "scope": clean_scope,
            "disable_writes": disable_writes,
            "snippet_max_lines": snippet_max_lines,
            "environment": environment,
            "required_write_permissions": dict(WRITE_APP_PERMISSIONS),
        }
        self._secret_provider = secret_provider
        self._transport = transport
        self.evidence: list[dict[str, Any]] = []

    @staticmethod
    def config_schema() -> dict[str, Any]:
        return config_schema()

    @staticmethod
    def tools() -> list[str]:
        """REQ-DEP-211, REQ-INT-072: Read tools only."""
        return ["github_read_file", "github_list_prs", "github_list_dir"]

    @staticmethod
    def write_tools() -> list[str]:
        """REQ-DEP-211, REQ-INT-072: Write-tool list is empty in M09."""
        return []

    @staticmethod
    def webhook_parsers() -> dict[str, Any]:
        return {}

    def _headers(self) -> dict[str, str]:
        token = (self._secret_provider(self.config["secret_ref"]) or "").strip()
        if not token:
            raise GitHubAuthError("GitHub token is empty")
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        }

    def _client(self) -> httpx.Client:
        return httpx.Client(transport=self._transport, timeout=10.0)

    def connect(self) -> dict[str, Any]:
        """Validate GitHub App permissions (REQ-DEP-220) or PAT scopes (REQ-INT-226) at connect time."""
        with self._client() as client:
            if self.config["auth_mode"] == "app":
                resp = client.get(f"{self.config['base_url']}/app/installation", headers=self._headers())
                if resp.status_code != 200:
                    raise GitHubAuthError(f"GitHub App installation check failed: HTTP {resp.status_code}")
                data = resp.json()
                perms = data.get("permissions") or {}
                if self.config["disable_writes"]:
                    validate_app_permissions(perms)
                else:
                    try:
                        validate_write_app_permissions(perms)
                    except GitHubPermissionError as exc:
                        raise GitHubAuthError(str(exc)) from None
                return {"ok": True, "auth_mode": "app", "permissions": perms}

            resp = client.get(f"{self.config['base_url']}/user", headers=self._headers())
            if resp.status_code != 200:
                raise GitHubAuthError(f"GitHub PAT check failed: HTTP {resp.status_code}")
            scopes = validate_pat_scopes(resp.headers.get("X-OAuth-Scopes"))
            return {"ok": True, "auth_mode": "pat", "scopes": sorted(scopes)}

    def health(self) -> dict[str, Any]:
        return self.connect()

    def assert_repo_in_scope(self, repo: str) -> str:
        """REQ-INT-101: Narrow every listing and read to the configured repositories or organization."""
        norm = (repo or "").strip().lower()
        if "/" not in norm:
            raise GitHubNotFoundError(f"repository {repo!r} not found")
        owner, _name = norm.split("/", 1)
        scope = self.config["scope"]
        if scope["mode"] == "repositories":
            if norm not in scope["repositories"]:
                raise GitHubNotFoundError(f"repository {repo!r} not found (outside connection repository scope)")
        else:
            if owner != scope["organization"]:
                raise GitHubNotFoundError(f"repository {repo!r} not found (outside connection organization scope)")
        return norm

    def read_file_snippet(self, repo: str, path: str, *, start_line: int = 1) -> dict[str, Any]:
        """REQ-DEP-130, REQ-DEP-212: Stream file over REST API; store only <= snippet_max_lines in evidence."""
        norm_repo = self.assert_repo_in_scope(repo)
        clean_path = path.lstrip("/")
        with self._client() as client:
            resp = client.get(
                f"{self.config['base_url']}/repos/{norm_repo}/contents/{clean_path}",
                headers=self._headers(),
            )
            if resp.status_code == 404:
                raise GitHubNotFoundError(f"{norm_repo}/{clean_path} not found")
            if resp.status_code != 200:
                raise RuntimeError(f"GitHub file read failed: HTTP {resp.status_code}")
            payload = resp.json()

        raw_content = payload.get("content") or ""
        if payload.get("encoding") == "base64":
            text = base64.b64decode(raw_content).decode("utf-8", errors="replace")
        else:
            text = str(raw_content)

        lines = text.splitlines()
        start_idx = max(0, start_line - 1)
        max_lines = self.config["snippet_max_lines"]
        snippet_lines = lines[start_idx : start_idx + max_lines]
        snippet_text = "\n".join(snippet_lines)

        record = {
            "repo": norm_repo,
            "path": clean_path,
            "start_line": start_idx + 1,
            "line_count": len(snippet_lines),
            "truncated": len(lines) > start_idx + max_lines,
            "snippet": snippet_text,
        }
        self.evidence.append(record)
        return record

    def list_pull_requests(self, repo: str) -> list[dict[str, Any]]:
        norm_repo = self.assert_repo_in_scope(repo)
        with self._client() as client:
            resp = client.get(f"{self.config['base_url']}/repos/{norm_repo}/pulls", headers=self._headers())
            if resp.status_code != 200:
                raise RuntimeError(f"GitHub PR listing failed: HTTP {resp.status_code}")
            return list(resp.json())

    def call_write_tool(self, tool_name: str, _args: dict[str, Any] | None = None) -> None:
        """REQ-DEP-211, REQ-INT-054, REQ-INT-055, REQ-INT-072: Refuse all write calls."""
        if self.config["disable_writes"]:
            raise GitHubWriteRefusedError(
                f"GitHub write tool {tool_name!r} refused: disable_writes is true (REQ-INT-054)"
            )
        raise GitHubWriteRefusedError(
            f"GitHub write tool {tool_name!r} refused: no write tools are registered (REQ-DEP-211, REQ-INT-072)"
        )

    def request_checkout(self, repo: str) -> None:
        """REQ-DEP-210: Refuse out-of-scope repos and refuse checkouts in M09."""
        self.assert_repo_in_scope(repo)
        raise GitHubCheckoutRefusedError("No repository checkout path is registered in M09 (REQ-DEP-210)")

    def _contents(self, repo: str, path: str) -> Any:
        norm_repo = self.assert_repo_in_scope(repo)
        if not re.fullmatch(r"[a-z0-9-]+/[a-z0-9_.-]+", norm_repo) or norm_repo.rsplit("/", 1)[-1] in (".", ".."):
            raise GitHubNotFoundError("invalid repository name")
        if path and (any(part in ("", ".", "..") for part in path.split("/")) or "\\" in path):
            raise ValueError("invalid GitHub contents path")
        with self._client() as client:
            response = client.get(
                f"{self.config['base_url']}/repos/{norm_repo}/contents/{quote(path)}",
                headers=self._headers(),
            )
            if response.status_code != 200:
                raise RuntimeError(f"GitHub contents request failed: HTTP {response.status_code}")
            return response.json()

    def list_directory(self, repo: str, path: str) -> list[dict]:
        entries = self._contents(repo, path)
        if not isinstance(entries, list):
            raise ValueError("GitHub path is not a directory")
        return entries

    def read_file(self, repo: str, path: str) -> bytes:
        payload = self._contents(repo, path)
        if not isinstance(payload, dict) or payload.get("encoding") != "base64":
            raise ValueError("GitHub did not return inline file contents")
        return base64.b64decode(payload["content"])

    def import_directory_markdown(
        self,
        repo: str,
        directory: str,
        *,
        target_dir: str,
        include: tuple[str, ...] = ("*.md",),
        connection_registry: Any | None = None,
        connection_id: str | None = None,
    ) -> dict[str, Any]:
        """REQ-KNW-022: Import only `*.md` files from one repository directory via the GitHub API."""
        if connection_registry is not None and connection_id is not None:
            connection_registry.require_connected(connection_id)

        norm_repo = self.assert_repo_in_scope(repo)
        clean_dir = directory.strip("/")
        imported: list[str] = []
        skipped: list[str] = []

        def _walk(dir_path: str) -> None:
            with self._client() as client:
                resp = client.get(
                    f"{self.config['base_url']}/repos/{norm_repo}/contents/{dir_path}",
                    headers=self._headers(),
                )
                if resp.status_code != 200:
                    raise RuntimeError(f"GitHub directory listing failed for {dir_path!r}: HTTP {resp.status_code}")
                entries = resp.json()

            for entry in entries:
                etype = entry.get("type")
                epath = str(entry.get("path") or "")
                ename = str(entry.get("name") or "")
                if etype == "dir":
                    _walk(epath)
                    continue
                if etype != "file":
                    continue
                if not any(fnmatch.fnmatch(ename, pat) for pat in include):
                    skipped.append(epath)
                    continue

                # Fetch file content over API
                with self._client() as client:
                    fresp = client.get(
                        f"{self.config['base_url']}/repos/{norm_repo}/contents/{epath}",
                        headers=self._headers(),
                    )
                    if fresp.status_code != 200:
                        raise RuntimeError(f"GitHub file fetch failed for {epath!r}: HTTP {fresp.status_code}")
                    fdata = fresp.json()
                raw = fdata.get("content") or ""
                if fdata.get("encoding") == "base64":
                    content = base64.b64decode(raw).decode("utf-8", errors="replace")
                else:
                    content = str(raw)

                rel = epath[len(clean_dir) :].lstrip("/") if clean_dir and epath.startswith(clean_dir) else epath
                dest = os.path.join(target_dir, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "w", encoding="utf-8") as f:
                    f.write(content)
                imported.append(rel)

        _walk(clean_dir)
        return {"imported": sorted(imported), "skipped": sorted(skipped)}
