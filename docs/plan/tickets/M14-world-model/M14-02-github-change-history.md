---
id: M14-02
title: Code and change history ingestion from GitHub
epic: M14
priority: P1
status: todo
size: L
depends_on: [M01-01, M02-05, M06-02, M09-04]
reqs: [REQ-ENG-157]
---

## Goal
Ingest merged pull requests, commits and a file index from the GitHub repositories a customer configures, store them per org, and let the agent query them through read-only tools that return file paths and line numbers, so that recent changes can inform an investigation.

## Current state
- No repository connector and no index exist. Repo search in the codebase finds GitHub only in `.github/workflows/ci.yml` (this repo's CI) and no product code.
- The demo has no source repository. Its service cards are `kb/services/orders-sync.md` and `kb/services/payment-webhook.md`.
- Credentials live in `.env` only (`.env.example`). The encrypted credential store is M02 and does not exist yet.
- The agent reads only Loki and Prometheus (`agent/bin/cinipal-logs`, `agent/bin/cinipal-metrics`) through the `Bash` tool with allow rules; there is no MCP tool server yet (M02).

## Scope
- GitHub read connector: the plugin is built by M09 (GitHub read). This ticket uses it and adds the ingestion job.
- Tables (Postgres, M01; every row has `org_id`):
  - `repo_sources`: `id`, `org_id`, `connection_id`, `owner`, `repo`, `default_branch`, `paths` (globs), `cursor_merged_at`, `cursor_sha`, `enabled`.
  - `change_events`: `id`, `org_id`, `repo_source_id`, `kind` (`pr_merged`, `commit`), `ref` (PR number or sha), `merged_at`, `author`, `title`, `files` (path and change counts only), `summary` (at most 500 characters), unique on (`repo_source_id`, `kind`, `ref`).
  - `code_index`: `repo_source_id`, `path`, `blob_sha`, `symbols` (names and line numbers), `snippet` (at most 20 lines, only for symbol matches). No full file contents.
- Ingestion job on the M01 queue: every 15 minutes per enabled source, pages from `cursor_merged_at`, upserts `change_events`, updates the cursor only after a full page commit. Re-running is idempotent.
- MCP tools (M02 tool server), read-only, typed:
  - `github.recent_changes(service_or_path, since)`: returns `change_events` with files.
  - `github.search_code(query, repo_source_id)`: returns `path`, `line` and the snippet for each hit.
- Credentials: a GitHub App or fine-grained token with `contents:read` and `pull_requests:read`, stored through M02's credential store. Never in `.env` for a customer org.
- Redaction (M06) applies to `summary` and `snippet` before storage.
- Streaming: snippets and file contents come from the GitHub API at query time where possible; only the capped snippet is stored (see REQ-DEP-130 in the spec).

## Acceptance criteria
- [ ] `repo_sources` and `change_events` are created by a migration with `org_id` NOT NULL and an index on (`org_id`, `merged_at`).
- [ ] A merged PR in a fixture GitHub response becomes one `change_events` row with its file list; a second run adds no duplicate (test with a fake client).
- [ ] The cursor advances only after a full page is committed; a failure mid-page is retried from the old cursor (test).
- [ ] `github.search_code` returns path and line numbers for each hit (test).
- [ ] No stored `snippet` exceeds 20 lines and no `code_index` row holds a full file (test).
- [ ] A query for org A never returns org B rows (test with two orgs).
- [ ] The access token never appears in logs or in stored rows (test with a token-looking string through redaction).
- [ ] The agent can call the two tools only through the tool server, and the tools are read-only (no write tool registered).

## Tests
- Unit (`tests/test_github_ingest.py`, `tests/test_code_index.py`, fixtures under `tests/fixtures/github/`): fake GitHub client, idempotency, cursor, org isolation, snippet cap, token redaction. No real GitHub call in unit tests.
- Live check, unlocked: `scripts/github_check.py` against a test repository the owner chooses (manual; uses the test workspace only).
- No locked test changes.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-157 | The system shall ingest code and change history from configured source repositories to inform the model. | R,T |

## Notes
- Size is L (over 5 days). The check script requires each requirement to appear in exactly one child ticket, so this ticket cannot be split by requirement. Either the owner accepts the L size, or the requirement text is split into two requirements in the spec first.
- Waits on decision D19 ([DECISIONS.md](../../DECISIONS.md)): Which GitHub auth model is required: GitHub App per customer, or a token per connection? The choice changes the M02 credential work.
- Question: Should the ingestion cover only merged PRs and commits, or also deployment records (GitHub deployments)? Deploy and change feed are the scope of this epic's later items, not in this slice. **Default (applies unless the owner objects):** merged PRs and commits only.
- Question: Which repository is the live test target? It must be a test repository, not a customer repository. **Default (applies unless the owner objects):** no live GitHub test until the owner names a test repository; use recorded fixtures for unit tests.
- Cross-epic: M09 (GitHub read connector) must land first; M02 (tool server and credential store); M01 (queue and Postgres); M06 (redaction).
- Gap-map note: "No repository connector and no index. Needs a GitHub integration."
