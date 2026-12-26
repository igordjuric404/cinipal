"""Tests for M14-02 GitHub change history ingestion (REQ-ENG-157)."""

from __future__ import annotations

import json
import pathlib
from datetime import datetime, timezone

import pytest

from tools.github_ingest import GitHubChangeStore

FIXTURE_PATH = pathlib.Path(__file__).resolve().parent / "fixtures" / "github" / "merged_prs.json"
MIGRATION_PATH = (
    pathlib.Path(__file__).resolve().parent.parent / "db" / "migrations" / "1402_github_change_history.sql"
)


class FakeGitHubClient:
    def __init__(self, prs_pages: list[list[dict]], commit_pages: list[list[dict]] | None = None, *, fail_on_page: int | None = None):
        self.prs_pages = prs_pages
        self.commit_pages = commit_pages or [[]]
        self.fail_on_page = fail_on_page
        self.seen_since: list[datetime | None] = []

    def list_merged_prs_page(self, owner: str, repo: str, *, since: datetime | None, page: int):
        self.seen_since.append(since)
        if self.fail_on_page is not None and page == self.fail_on_page:
            raise RuntimeError("simulated GitHub 502 mid-page")
        idx = page - 1
        if idx >= len(self.prs_pages):
            return [], False
        return self.prs_pages[idx], idx + 1 < len(self.prs_pages)

    def list_commits_page(self, owner: str, repo: str, *, branch: str, since_sha: str | None, page: int):
        idx = page - 1
        if idx >= len(self.commit_pages):
            return [], False
        return self.commit_pages[idx], idx + 1 < len(self.commit_pages)


def test_migration_defines_org_id_not_null_and_merged_at_index():
    sql = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS repo_sources" in sql
    assert "CREATE TABLE IF NOT EXISTS change_events" in sql
    assert "CREATE TABLE IF NOT EXISTS code_index" in sql
    assert sql.count("org_id uuid NOT NULL,") == 3
    assert "ON change_events (org_id, merged_at DESC)" in sql


def test_merged_pr_fixture_ingests_idempotently_and_redacts_tokens():
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    store = GitHubChangeStore()
    src = store.register_source(
        org_id="00000000-0000-0000-0000-000000000001",
        connection_id="conn-gh-1",
        owner="acme",
        repo="orders",
    )
    client = FakeGitHubClient([fixture["prs"]], [fixture["commits"]])

    first = store.ingest_source(src.id, client)
    second = store.ingest_source(src.id, client)

    assert first == 3  # 2 merged PRs + 1 commit
    assert second == 0  # idempotent: no duplicates

    changes = store.recent_changes(org_id=src.org_id, service_or_path="orders-sync")
    assert len(changes) == 2
    pr412 = [c for c in changes if c["ref"] == "412"][0]
    assert [f["path"] for f in pr412["files"]] == [
        "services/orders-sync/cache.py",
        "services/orders-sync/test_cache.py",
    ]

    # Token redaction: planted ghp_ token in PR #413 summary never stored
    all_changes = store.recent_changes(org_id=src.org_id)
    dumped = json.dumps(all_changes)
    assert "ghp_1234567890ABCDEFGHIJKLMNOPQRSTUV" not in dumped
    assert "[REDACTED]" in dumped


def test_cursor_advances_only_after_full_page_commit():
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    page1 = [fixture["prs"][0]]
    page2 = [fixture["prs"][1]]

    store = GitHubChangeStore()
    src = store.register_source(
        org_id="00000000-0000-0000-0000-000000000001",
        connection_id="conn-gh-1",
        owner="acme",
        repo="orders",
    )

    failing_client = FakeGitHubClient([page1, page2], fail_on_page=2)
    with pytest.raises(RuntimeError, match="502"):
        store.ingest_source(src.id, failing_client)

    # Page 1 committed and advanced cursor to PR #412's merged_at, NOT PR #413's
    assert src.cursor_merged_at == datetime(2026, 12, 25, 14, 0, 0, tzinfo=timezone.utc)

    # Retry resumes from PR #412's cursor and commits page 2 cleanly
    retry_client = FakeGitHubClient([page2])
    added = store.ingest_source(src.id, retry_client)
    assert added == 1
    assert retry_client.seen_since == [datetime(2026, 12, 25, 14, 0, 0, tzinfo=timezone.utc)]
    assert src.cursor_merged_at == datetime(2026, 12, 25, 15, 30, 0, tzinfo=timezone.utc)


def test_org_isolation_and_read_only_tools_only():
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    store = GitHubChangeStore()
    org_a = "00000000-0000-0000-0000-00000000000a"
    org_b = "00000000-0000-0000-0000-00000000000b"

    src_a = store.register_source(org_id=org_a, connection_id="c-a", owner="org-a", repo="api")
    src_b = store.register_source(org_id=org_b, connection_id="c-b", owner="org-b", repo="billing")

    store.ingest_source(src_a.id, FakeGitHubClient([[fixture["prs"][0]]]))
    store.ingest_source(src_b.id, FakeGitHubClient([[fixture["prs"][1]]]))

    a_refs = {c["ref"] for c in store.recent_changes(org_id=org_a)}
    b_refs = {c["ref"] for c in store.recent_changes(org_id=org_b)}
    assert a_refs == {"412"}
    assert b_refs == {"413"}

    tools = store.list_tools()
    assert {t.name for t in tools} == {"github.recent_changes", "github.search_code"}
    assert all(t.read_only is True for t in tools)
