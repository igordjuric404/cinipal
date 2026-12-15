---
id: M04-09
title: Knowledge endpoint gating and retention statement
epic: M04
priority: P1
status: todo
size: M
depends_on: [M04-08, M06-01]
reqs: [REQ-KNW-082, REQ-KNW-188, REQ-KNW-189, REQ-KNW-173, REQ-KNW-200]
---

## Goal

Gate every knowledge endpoint and the knowledge bank at Member role or higher, scoped to the caller's org. Keep raw
telemetry out of storage beyond the active investigation (summaries and metadata stay), and publish a retention
statement for learned knowledge in the product and the contract.

## Current state

- No knowledge endpoints. The kb is a read-only seed copied to the connector volume at start (CLAUDE.md State: `cinipal-kb`).
- `events.jsonl` stores the full investigate result including evidence excerpts (`connector/app/flow.py`,
  `root_cause_posted`). Agent session volumes keep long tool outputs (`agent/bin/cinipal-agent`, session state under
  `/state/claude/projects/`). No retention job.
- No retention statement in `docs/knowledge-base.md` or `README.md`.

## Scope

- Route guard: every route under `/api/v1/knowledge/*` and the knowledge bank pages require `knowledge.read` (Member or
  higher, M04-02). Writes require `knowledge.write` and the rights of M04-08. Org scoping on every query.
- Route-table test: every route whose path starts with `/api/v1/knowledge` or `/knowledge` must declare a permission; the
  test fails if one does not.
- Retention settings in `org_settings`: `telemetry_retention_days` (default 0 = delete raw evidence when the
  investigation ends), `session_state_retention_days` (default 7), `learned_knowledge_retention` (`keep` | `expire_after_days`).
- Retention job `control/jobs/retention.py` (runs on the M01 job queue): deletes raw tool outputs and evidence
  excerpts past retention, keeps the summary, root cause, citations' metadata and the query text. Deletes
  `/state/claude` session tool outputs for ended investigations past retention. Writes one audit event per run (M06).
- Stored `events.jsonl` replaced in the web path by `investigation_events` with `payload_kind` (`summary` | `raw`);
  raw rows are the ones the retention job removes.
- Retention statement: `docs/product/retention-statement.md` plus a visible line in Settings (M04-14) and in the
  contract template: the text states what is kept, for how long, and what is learned (memories, wiki, tuning data).

## Acceptance criteria

- [ ] Every knowledge route returns 401 without a key or session and 403 for a caller without the permission (tests for each route).
- [ ] A knowledge query from org A never returns org B's files (cross-org probe test).
- [ ] The route-table test fails when a new `/api/v1/knowledge` route has no permission declared.
- [ ] With `telemetry_retention_days = 0`, raw evidence rows for an ended investigation are removed by the next retention run; the summary and citation metadata remain.
- [ ] Session tool outputs older than `session_state_retention_days` are removed; the session row stays.
- [ ] A retention run writes one audit event with counts and no content.
- [ ] A retention statement exists in `docs/product/retention-statement.md` and the Settings page shows it (text match test).
- [ ] The statement names the learned-knowledge setting and the default.

## Tests

- Unit tests in `tests/`: route-table permission test, retention decision logic (fake clock, days boundary), summary-
  versus-raw split, statement text contains the required terms. No network.
- Integration test `control/tests/test_retention.py` (new folder) against a test database.
- Locked tests: none. The `connector` events log stays as it is until the migration in M01; this ticket does not touch
  `e2e/` checks that read `events.jsonl`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-082 | Require the member role or higher for every knowledge-file endpoint, scoped to the caller's organisation. | T |
| REQ-KNW-188 | Restrict the Traversal knowledge bank to users with the Org member role or higher. | T |
| REQ-KNW-189 | Restrict every Traversal knowledge-file endpoint to the member role or higher. | T |
| REQ-KNW-173 | Keep raw telemetry out of storage beyond active investigations, and keep only summaries and metadata for continuity. | R |
| REQ-KNW-200 | Show a limit or retention statement for learned knowledge (memories, Wiki and tuning data) in the product or contract. | R,T |

## Notes

- Cross-epic: the knowledge endpoints are built in M10 (Knowledge v2). This ticket adds the gate and the route
  test, so M10 cannot ship an ungated route. Ask M10 to add the permission declaration when it adds each endpoint.
- Cross-epic: REQ-KNW-173 and REQ-KNW-200 are also M20 (retention controls) and M06 (redaction before storage). The
  job and the statement here are the M4 minimum; M20 adds configurable policies and export.
- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): Default `telemetry_retention_days = 0` deletes raw evidence as soon as an investigation ends. Does the
  product owner want a longer default so the run view can reopen evidence (M04-11 needs it)? The run view needs raw
  evidence to re-open a query; with 0 it would show summaries only.
- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): The retention statement's wording and the default for learned knowledge are a product decision; this
  ticket drafts them for review.
- Soft link: M10-01 (knowledge endpoints the gate covers; M10 must declare a permission on each route it adds); until then the route test covers no knowledge routes.
