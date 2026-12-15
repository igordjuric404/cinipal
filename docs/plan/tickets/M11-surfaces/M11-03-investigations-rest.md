---
id: M11-03
title: Investigations REST: start, list, get, report content
epic: M11
priority: P1
status: todo
size: M
depends_on: [M11-01, M11-02, M05-01, M07-07, M01-02]
reqs: [REQ-API-034, REQ-API-035, REQ-API-036, REQ-API-037, REQ-ENG-030, REQ-GEN-009, REQ-WF-140]
---

## Goal
Give callers a REST API to start an investigation from a problem description or an alert, list investigations with label filters, and read a complete report with its versions.

## Current state
- No investigation API. Investigations start only from Slack `channel_created` for an `inc-` channel (`connector/app/flow.py` `on_channel_created`, `wait_for_alert`, `run_incident`).
- The result is held per channel in `events.jsonl` (`flow.py` `root_cause_posted`). There is no completion flag, no versions and no id route. `GET :8070/events?channel=` is the only read path.
- Root cause output has confidence High, Medium or Low, timestamped evidence and `ruled_out` (`connector/app/messages.py` `root_cause_message`; `agent/schema-investigate.json`). It has no anomalies, timeline or next steps fields.

## Scope
- Tables `investigations` (org_id, id, status `running|complete|failed|cancelled`, source_text, alert_id nullable FK to alerts from M05, label jsonb, created_by_key_id, created_at, report_finished_at, mttr jsonb, is_complete) and `investigation_reports` (investigation_id, file_path, version_id, created_at, content). Report versions are append-only.
- `POST /api/v1/investigations`: body takes exactly one of `source` (free text) or `alertId`. Both or neither gives 400 `invalid_argument`. Unknown `alertId` gives 404 `not_found`. A request with no valid key gives 401 `unauthenticated` (the organization-token rule in API-035). Success returns 202 with `canvasId` and `canvasUrl` (names as in the spec; see Notes).
- `GET /api/v1/investigations`: `startTime` defaults to now minus 1 hour, `endTime` defaults to now, `label.<key>=<value>` filters are ANDed, `cursor` pages with `nextCursor`. Each item has `canvasId`, `name`, `alert {id, name, labels}`, `createdAt`.
- `GET /api/v1/investigations/{canvasId}`: `isComplete`, `reportFinishedAt`, `mttrMetrics` (null while running; `firstHypothesis`, `convergedRca`, `investigationEnd` with `at` and `elapsedSeconds`, plus `measured`), and `reports[]` with `filePath` and `versions[]` (`versionId`, `createdAt`, `content`). Unknown id gives 404.
- Report contract (WF-140): the report JSON has a root-cause summary, `confidence` in {High, Medium, Low}, `citations`, `anomalies`, `timeline` and `nextSteps`. Add the new fields to `agent/schema-investigate.json` and to `root_cause_message` (Slack output keeps working).
- Starting an investigation enqueues a job on the M01 queue. The API does not run the agent inline.

## Acceptance criteria
- [ ] POST with both `source` and `alertId` returns 400 `invalid_argument`. POST with neither returns 400 `invalid_argument`.
- [ ] POST with a personal key and `source` returns 202 with `canvasId` and `canvasUrl`. POST with no key returns 401 `unauthenticated`.
- [ ] POST with an unknown `alertId` returns 404 `not_found`.
- [ ] GET list with no parameters returns only items whose `createdAt` is within the last hour. Two `label.*` filters return only items matching both.
- [ ] Paging with `cursor` returns the next page with no duplicates across pages (test with 3 pages of fixture data).
- [ ] GET by id while running: `isComplete` false and `mttrMetrics` null. After completion: `isComplete` true, `mttrMetrics` present, `reports[].versions[].content` present.
- [ ] The report schema accepts confidence only from High, Medium or Low. A report missing `timeline` or `nextSteps` fails schema validation.
- [ ] The investigation can be fetched by `canvasId` through REST (GEN-009). The MCP get tool is in M11-10.

## Tests
- Unit (`tests/test_investigations_api.py`, TestClient and an in-memory repository behind the M01 interface): the one-of-two rule, key kinds, alert lookup, default window, label AND, cursor paging, complete and running shapes.
- Unit (`tests/test_report_schema.py`): confidence enum, required fields, and a check that the enum in the API response matches `agent/schema-investigate.json` (extend `tests/test_consistency.py`).
- Live check (optional, unlocked): `scripts/investigations_api_check.py` starts an investigation against the running stack and polls to `isComplete`. Run with the `scripts/` mount, not `e2e/`.
- Do not add or change anything under `e2e/`. The replay fixtures in `agent/fixtures/` are locked and must match the new schema (see Notes).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-API-034 | Resolve `POST /api/v1/investigations` shall accept exactly one of `source` or `alertId` and shall return 202 with `canvasId` and `canvasUrl`. | R |
| REQ-API-035 | Resolve `POST /api/v1/investigations` shall reject organization tokens with 401 and shall return 404 for an unknown `alertId`. | R |
| REQ-API-036 | Resolve `GET /api/v1/investigations` shall default to the last hour and support `label.*` filters combined with AND and a `cursor`. | R |
| REQ-API-037 | Resolve `GET /api/v1/investigations/:canvasId` shall return `isComplete`, `mttrMetrics` (null while running) and report versions with content. | R |
| REQ-ENG-030 | The system shall let a caller start an investigation from a problem description with a single tool call that returns a canvas or session identifier. | R |
| REQ-GEN-009 | Both products shall expose the investigation in an API or MCP tool by its identifier. | R/T |
| REQ-WF-140 | A Traversal investigation returns a root-cause summary with a High, Medium, or Low confidence label, citations, anomalies, a timeline, and next steps. | T |

## Notes
- Waits on decision D13 ([DECISIONS.md](../../DECISIONS.md)): Names. The spec uses `canvasId`, `canvasUrl` and `canvas` in the URL (Resolve's product term). Cinipal has no canvas. Options: (a) keep the spec names so parity tests match, (b) rename to `investigationId` and `investigationUrl` and map in an adapter. This ticket assumes (a) until the owner decides.
- Waits on decision D5 ([DECISIONS.md](../../DECISIONS.md)): The locked replay fixture `agent/fixtures/replay-investigate.jsonl` is listed in `e2e/LOCK.sha256`. Adding `timeline`, `anomalies` and `nextSteps` to `schema-investigate.json` may break the replay. Decide the lock change before editing the schema. Do not run `make lock`.
- Cross-epic: `timeline`, `citations` and hypotheses overlap M07 (investigation core v2). This ticket adds the fields the REST contract needs. M07 owns the causal chain and hypothesis model.
- Cross-epic: `alertId` needs the alert table from M05.
