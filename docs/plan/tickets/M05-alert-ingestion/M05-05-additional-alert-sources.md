---
id: M05-05
title: Additional alert sources: Sentry, pulled alerts, CloudWatch
epic: M05
priority: P1
status: todo
size: M
depends_on: [M05-01, M01-02, M02-03, M09-02, M09-06, M09-12]
reqs: [REQ-INT-125, REQ-INT-129, REQ-INT-130]
---

## Goal

Feed alerts from three more sources into the same `Alert` model: a Sentry alert rule through an internal integration (push, on the generic ingest), a poller job type that reads alerts through a connected system's API (pull, no inbound webhook), and CloudWatch alarm state transitions when AWS is connected.

## Current state

- No Sentry source. Sentry would arrive as a generic webhook with no template.
- No poller. The only alert path is the inbound webhook in `standin/app.py` `POST /alert`. Cinipal alerts arrive only by webhook.
- No AWS connector (blueprint M09). CloudWatch alarm events are not read anywhere.
- The durable job queue from M01-02 is the place for a poller job.

## Scope

- Sentry: an internal integration (manifest in `control/integrations/sentry.json`) whose Alert Rule Action posts to `POST /hooks/alerts/{connection_id}` with `kind = sentry`; a Sentry template in `alert_connections.template` maps `id`, `time`, `action` (`created`/`resolved` to `fire`/`resolve`).
- Poller: job kind `alert_poll` on the M01-02 queue. It runs on a schedule per connection (`poll_every_s`), calls the connected system's read API through the M02 connector interface (`tools()` read tools), converts results into `Alert` rows with the same dedupe key, and stores the poll cursor in `alert_connections.poll_cursor`. The poller never opens an inbound endpoint.
- CloudWatch: when the AWS connector (M09) is connected, a `cloudwatch` connection reads alarm state transitions (`StateChangeTime`, `NewStateValue`: `ALARM` to `fire`, `OK` to `resolve`, `INSUFFICIENT_DATA` ignored) either from EventBridge via the AWS connector or from `DescribeAlarms` in the poller. Until M09 ships, the transition mapper is built and tested with recorded fixtures.
- Every source writes to `alerts` (M05-01) with a `source_id` and the normalised fields; the filter and triage tickets (M05-03, M05-04) need no change.

## Acceptance criteria

- [ ] A Sentry-shaped payload posted with the connection token creates an `alerts` row with `action = fire`; a resolved payload creates `action = resolve` for the same fingerprint.
- [ ] A poll job for a connection with no new alerts writes no rows and advances no cursor; with two new alerts it writes two rows and advances the cursor once.
- [ ] The poll job runs on the durable queue: a killed poller is retried and does not write duplicate rows (dedupe key).
- [ ] A CloudWatch `ALARM` transition yields `fire`, an `OK` transition yields `resolve`, and `INSUFFICIENT_DATA` writes no row (fixture test).
- [ ] No endpoint is added that accepts alerts from CloudWatch or the poller without the connection token (route list test).
- [ ] CloudWatch ingestion is disabled, with a clear message, when the AWS connector is not connected.

## Tests

- Unit tests in `tests/`: Sentry template mapping, CloudWatch transition mapping (recorded JSON fixtures in `tests/fixtures/`, not `agent/fixtures/`), poll cursor logic with a fake connector, route-list test.
- New unlocked `scripts/source_check.py`: posts a Sentry-shaped payload to a test connection; runs one poll against a stub API.
- Locked e2e unchanged.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-125 | A Resolve Sentry alert rule shall send its notification through an internal integration with the Alert Rule Action enabled. | R |
| REQ-INT-129 | A Traversal integration shall read alerts through the connected system's API and shall not expose an inbound alert webhook in the documented scope. | T |
| REQ-INT-130 | A Resolve CloudWatch alarm state transition shall be ingested as an alert when the AWS integration is connected. | R |

## Notes

- REQ-INT-129 is a competitor-behaviour requirement (Traversal). It is built here as the poller job type the gap map asks for; the "no inbound webhook" part is a rule for the pull connections, which the route-list test checks.
- Cross-epic: M09 (AWS connector, CloudWatch read), M02 (connector interface and `tools()`), M01 (queue and cursor state), M18 (Sentry and other sources beyond this ticket, LaunchDarkly, SQL sources).
- Question: CloudWatch via EventBridge (push, needs AWS-side setup) or `DescribeAlarms` polling (pull, simpler, delayed)? This ticket builds both mappers; the owner should choose one for the first release. **Default (applies unless the owner objects):** `DescribeAlarms` polling first (no AWS-side setup); EventBridge later.
- Question: Sentry internal integration requires a Sentry org admin; confirm that a test Sentry project is available before the e2e step. **Default (applies unless the owner objects):** build the mapper with unit tests; defer only the e2e step until a test project exists.
- Soft link: M09-11 (the AWS read connection needed for live CloudWatch reads); until then the CloudWatch mapper is built and tested with recorded fixtures only.
