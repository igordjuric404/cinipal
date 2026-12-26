---
id: M07-05
title: Typed citations and queryable evidence trail
epic: M07
priority: P1
status: done
size: M
depends_on: [M02-05, M07-01]
reqs: [REQ-ENG-071, REQ-ENG-074, REQ-ENG-155, REQ-VIS-059, REQ-ENG-213]
---

## Goal
Every finding carries a typed citation (metric, log, deploy, diff, pull request, topology) that opens its source, the
full query trail of an investigation is stored and can be queried, and the Slack report links each citation.

## Current state
- Evidence kinds are `log` and `metric` only (`agent/schema-investigate.json`, `evidence.items.anyOf`). No deploy, diff, PR or topology kind.
- Evidence is text: timestamp and excerpt, or query and value (`connector/app/messages.py` `root_cause_message`, lines 229 to 238).
- Queries are not stored. Only the cited evidence reaches `/data/events.jsonl` (`connector/app/flow.py` line 214, event `root_cause_posted`).
- The full tool calls survive only in the agent session files on the volume `cinipal-agent-state-<channel id>` (`agent/bin/cinipal-agent`, `CLAUDE_CONFIG_DIR=/state/claude`). Not queryable.
- The Grafana link is one dashboard link (`messages.py` line 225, `GRAFANA_PUBLIC_URL` + `DASHBOARD_PATH`).
- Slack report: no per-citation link and no web app link (`messages.py`).

## Scope
- Citation model (M02 evidence ledger reused): `citation` with `kind` in `log | metric | deploy | diff | pull_request | topology`, `source` (Loki, Prometheus, and later connectors), `query`, `range` (start, end), `result_hash`, `excerpt` or `value`, `source_url` (nullable).
- Schema (`agent/schema-investigate.json`): add `deploy`, `diff`, `pull_request`, `topology` kinds as enum values. The helpers still emit `log` and `metric` only; the others are accepted by the schema and marked `unavailable` until M09 connectors exist.
- Evidence trail table `tool_calls` (`investigation_id`, `turn`, `tool`, `args`, `started_at`, `ended_at`, `result_hash`, `row_count`, `org_id`). Filled by the tool server (M02) for every helper call; the connector reads the agent's helper log lines from the turn output as a fallback.
- Query endpoint `GET /api/v1/investigations/{id}/evidence` (M11 owns the public API; here an internal route on the control plane) returning the trail, filterable by turn and tool.
- Slack: each citation line links to `source_url` when set (`<url|Loki query>`), and the report links to the web app investigation page (`WEB_APP_URL/investigations/<id>`, config key; the page itself is M04).
- `read_citation`-style lookup by citation id is served by the same table (no UI here).

## Acceptance criteria
- [ ] Each evidence item in the result has a `kind` from the extended enum; a deploy or PR citation with no connector is stored as `unavailable`, not dropped.
- [ ] Every helper call of an investigation has one `tool_calls` row with `result_hash` and `row_count`, verified by a test that runs two calls and counts rows.
- [ ] The evidence endpoint returns the trail for one investigation, filtered by `turn` and `tool`, with cursor paging.
- [ ] The Slack report lists each citation with a link when `source_url` is set, and includes the web app link when `WEB_APP_URL` is configured; it omits the link when not set (no broken link).
- [ ] Redaction (M06) is applied to `query` and `excerpt` before storage.
- [ ] The old `root_cause_posted` event still carries the evidence array (backward compatible for `/events`).

## Tests
- Unit: citation kind enum and `unavailable` status; `root_cause_message` link rendering with and without `source_url`.
- Unit: `tool_calls` write path with a fake repository; hash stability.
- Unit: redaction of a token inside a query string before storage.
- Live check (new unlocked script `scripts/trail_check.py`): one investigation; trail row count equals helper calls in the agent output.
- Do not change `e2e/` (locked). The `cinipal_answer_evidence` block the locked checks read stays as it is.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-071 | The system shall attach a citation to every finding that opens the underlying metric, log line, deploy, code diff, pull request or topology relationship. | R,T |
| REQ-ENG-074 | The system shall keep an evidence trail of every query and data point used in an investigation. | R |
| REQ-ENG-155 | The system shall store, for each investigation, the hypotheses tested, the evidence considered and the reasoning chain as a reviewable record. | R,T |
| REQ-VIS-059 | Each root-cause answer shall cite the evidence behind each claim, with clickable citations that open the underlying data. | R,T |
| REQ-ENG-213 | The system shall post a Slack or Teams report with citations linked to observability sources and a link to the web app. | T |

## Notes
- REQ-ENG-155 is shared with M07-01 (hypotheses). This ticket stores the evidence and the reasoning text; M07-01 stores the hypotheses. The record view combines both.
- Teams report (in REQ-ENG-213) is M18. This ticket does the Slack part only.
- The web app link needs the M04 app shell. Until then `WEB_APP_URL` is empty and the link is omitted.
- Citation preview on hover and source-link inspection (ENG-072, ENG-073) are not in the M07 input; the `source_url` field is the hook for them.
- Question: Should `source_url` be built per source (Grafana Explore URL) by the connector, or by the citation viewer at read time? This ticket builds it in the connector. **Default (applies unless the owner objects):** the connector.
- The helper output format (time and service in front of each line) is part of the excerpt check in M07-03. Do not change the helper format in this ticket.
