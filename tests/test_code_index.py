"""Tests for M14-02 GitHub code index, snippet cap, and org isolation (REQ-ENG-157)."""

from __future__ import annotations

from tools.github_ingest import MAX_SNIPPET_LINES, GitHubChangeStore


def test_search_code_returns_path_and_line_numbers_with_20_line_cap_and_redaction():
    store = GitHubChangeStore()
    org_a = "00000000-0000-0000-0000-00000000000a"
    org_b = "00000000-0000-0000-0000-00000000000b"

    src_a = store.register_source(org_id=org_a, connection_id="c-a", owner="acme", repo="orders")
    src_b = store.register_source(org_id=org_b, connection_id="c-b", owner="other", repo="orders")

    # Build a 60-line file with a planted GitHub token inside a function body
    body_lines = [f"    step_{i} = {i}" for i in range(1, 55)]
    content_a = (
        "# header comment\n"
        "def refresh_price_cache(ttl_s: int) -> None:\n"
        "    token = 'ghp_9999999999ZZZZZZZZZZZZZZZZZZZZZZ'\n"
        + "\n".join(body_lines)
        + "\n"
    )
    content_b = "def refresh_price_cache_other() -> None:\n    return None\n"

    entry_a = store.index_file(
        org_id=org_a,
        repo_source_id=src_a.id,
        path="services/orders-sync/cache.py",
        blob_sha="sha-a1",
        content=content_a,
    )
    store.index_file(
        org_id=org_b,
        repo_source_id=src_b.id,
        path="services/other/cache.py",
        blob_sha="sha-b1",
        content=content_b,
    )

    assert entry_a is not None
    # Snippet never exceeds 20 lines and never stores full 60-line file
    assert len(entry_a.snippet.splitlines()) <= MAX_SNIPPET_LINES
    assert "step_50" not in entry_a.snippet
    assert "ghp_9999999999ZZZZZZZZZZZZZZZZZZZZZZ" not in entry_a.snippet
    assert "[REDACTED]" in entry_a.snippet

    # Search returns path + exact line number, strictly scoped to org A
    hits_a = store.search_code(org_id=org_a, query="refresh_price_cache", repo_source_id=src_a.id)
    assert len(hits_a) == 1
    assert hits_a[0]["path"] == "services/orders-sync/cache.py"
    assert hits_a[0]["line"] == 2
    assert len(hits_a[0]["snippet"].splitlines()) <= MAX_SNIPPET_LINES

    # Org A query never sees Org B rows even without repo_source_id filter
    all_a = store.search_code(org_id=org_a, query="refresh_price_cache")
    assert all(h["repo_source_id"] == src_a.id for h in all_a)
