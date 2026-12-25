"""Unit tests for M09-04 GitHub read-only connector and directory import."""

from __future__ import annotations

import base64
import subprocess
from pathlib import Path

import httpx
import pytest

from control.connectors.github_readonly import (
    GitHubAuthError,
    GitHubCheckoutRefusedError,
    GitHubNotFoundError,
    GitHubReadOnlyConnector,
    GitHubWriteRefusedError,
)


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _make_transport(
    *,
    pat_scopes: str = "repo, read:org",
    app_permissions: dict[str, str] | None = None,
    files: dict[str, str] | None = None,
    dirs: dict[str, list[dict[str, str]]] | None = None,
) -> httpx.MockTransport:
    perms = app_permissions if app_permissions is not None else {"contents": "read", "pull_requests": "read"}
    file_map = files or {}
    dir_map = dirs or {}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/user":
            return httpx.Response(200, json={"login": "cinipal-bot"}, headers={"X-OAuth-Scopes": pat_scopes})
        if path == "/app/installation":
            return httpx.Response(200, json={"id": 1, "permissions": perms})
        if path in dir_map:
            return httpx.Response(200, json=dir_map[path])
        if path in file_map:
            return httpx.Response(200, json={"encoding": "base64", "content": _b64(file_map[path])})
        return httpx.Response(404, json={"message": "Not Found"})

    return httpx.MockTransport(handler)


@pytest.mark.parametrize("scopes", ["repo", "read:org", "public_repo", ""])
def test_pat_missing_required_scopes_refused(scopes: str):
    conn = GitHubReadOnlyConnector(
        {
            "auth_mode": "pat",
            "secret_ref": "gh-pat",
            "scope": {"mode": "organization", "organization": "acme"},
            "environment": "prod",
        },
        secret_provider=lambda _r: "ghp_synthetic_token",
        transport=_make_transport(pat_scopes=scopes),
    )
    with pytest.raises(GitHubAuthError):
        conn.connect()


def test_app_with_any_write_permission_refused_and_readonly_accepted():
    bad = GitHubReadOnlyConnector(
        {
            "auth_mode": "app",
            "secret_ref": "gh-app",
            "scope": {"mode": "organization", "organization": "acme"},
            "environment": "prod",
        },
        secret_provider=lambda _r: "ghs_synthetic",
        transport=_make_transport(app_permissions={"contents": "write", "pull_requests": "read"}),
    )
    with pytest.raises(GitHubAuthError):
        bad.connect()

    good = GitHubReadOnlyConnector(
        {
            "auth_mode": "app",
            "secret_ref": "gh-app",
            "scope": {"mode": "organization", "organization": "acme"},
            "environment": "prod",
        },
        secret_provider=lambda _r: "ghs_synthetic",
        transport=_make_transport(app_permissions={"contents": "read", "pull_requests": "read"}),
    )
    assert good.connect()["ok"] is True


def test_repository_and_organization_scope_return_not_found_outside_scope():
    repo_conn = GitHubReadOnlyConnector(
        {
            "auth_mode": "pat",
            "secret_ref": "gh-pat",
            "scope": {"mode": "repositories", "repositories": ["acme/orders-sync"]},
            "environment": "prod",
        },
        secret_provider=lambda _r: "ghp_tok",
        transport=_make_transport(),
    )
    with pytest.raises(GitHubNotFoundError):
        repo_conn.read_file_snippet("acme/payments", "README.md")

    org_conn = GitHubReadOnlyConnector(
        {
            "auth_mode": "pat",
            "secret_ref": "gh-pat",
            "scope": {"mode": "organization", "organization": "acme"},
            "environment": "prod",
        },
        secret_provider=lambda _r: "ghp_tok",
        transport=_make_transport(),
    )
    with pytest.raises(GitHubNotFoundError):
        org_conn.read_file_snippet("other-org/orders-sync", "README.md")


def test_no_subprocess_and_snippet_cap_to_40_lines(monkeypatch):
    def _forbid(*_a, **_kw):
        raise AssertionError("subprocess must never be invoked by GitHub read connector")

    monkeypatch.setattr(subprocess, "run", _forbid)
    monkeypatch.setattr(subprocess, "Popen", _forbid)

    big_file = "\n".join(f"line {i}" for i in range(1, 121))
    conn = GitHubReadOnlyConnector(
        {
            "auth_mode": "pat",
            "secret_ref": "gh-pat",
            "scope": {"mode": "repositories", "repositories": ["acme/orders-sync"]},
            "environment": "prod",
        },
        secret_provider=lambda _r: "ghp_tok",
        transport=_make_transport(files={"/repos/acme/orders-sync/contents/app/main.py": big_file}),
    )

    rec = conn.read_file_snippet("acme/orders-sync", "app/main.py")
    assert rec["line_count"] == 40
    assert rec["truncated"] is True
    assert "line 41" not in rec["snippet"]
    assert len(conn.evidence) == 1
    assert len(conn.evidence[0]["snippet"].splitlines()) == 40


def test_disable_writes_default_true_tools_readonly_and_no_checkout():
    conn = GitHubReadOnlyConnector(
        {
            "auth_mode": "pat",
            "secret_ref": "gh-pat",
            "scope": {"mode": "repositories", "repositories": ["acme/orders-sync"]},
            "environment": "prod",
        },
        secret_provider=lambda _r: "ghp_tok",
        transport=_make_transport(),
    )
    assert conn.config["disable_writes"] is True
    assert conn.write_tools() == []
    assert all("write" not in t and "create" not in t for t in conn.tools())
    assert conn.has_checkout_path is False

    with pytest.raises(GitHubWriteRefusedError):
        conn.call_write_tool("github_create_pr", {"title": "x"})

    with pytest.raises(GitHubNotFoundError):
        conn.request_checkout("acme/other-repo")
    with pytest.raises(GitHubCheckoutRefusedError):
        conn.request_checkout("acme/orders-sync")


def test_directory_import_imports_only_markdown_files(tmp_path: Path, monkeypatch):
    def _forbid(*_a, **_kw):
        raise AssertionError("subprocess must never be invoked")

    monkeypatch.setattr(subprocess, "run", _forbid)
    monkeypatch.setattr(subprocess, "Popen", _forbid)

    transport = _make_transport(
        dirs={
            "/repos/acme/runbooks/contents/ops": [
                {"type": "file", "name": "stale-prices.md", "path": "ops/stale-prices.md"},
                {"type": "file", "name": "diagram.png", "path": "ops/diagram.png"},
                {"type": "dir", "name": "db", "path": "ops/db"},
            ],
            "/repos/acme/runbooks/contents/ops/db": [
                {"type": "file", "name": "pool.md", "path": "ops/db/pool.md"},
                {"type": "file", "name": "notes.txt", "path": "ops/db/notes.txt"},
            ],
        },
        files={
            "/repos/acme/runbooks/contents/ops/stale-prices.md": "# Stale Prices\n",
            "/repos/acme/runbooks/contents/ops/db/pool.md": "# Pool\n",
        },
    )
    conn = GitHubReadOnlyConnector(
        {
            "auth_mode": "pat",
            "secret_ref": "gh-pat",
            "scope": {"mode": "repositories", "repositories": ["acme/runbooks"]},
            "environment": "prod",
        },
        secret_provider=lambda _r: "ghp_tok",
        transport=transport,
    )

    out = conn.import_directory_markdown("acme/runbooks", "ops", target_dir=str(tmp_path / "kb"))
    assert out["imported"] == ["db/pool.md", "stale-prices.md"]
    assert out["skipped"] == ["ops/db/notes.txt", "ops/diagram.png"]
    assert (tmp_path / "kb" / "stale-prices.md").read_text() == "# Stale Prices\n"
    assert (tmp_path / "kb" / "db" / "pool.md").read_text() == "# Pool\n"
    assert not (tmp_path / "kb" / "diagram.png").exists()
