---
id: M17-05
title: Gateway runtime - health
epic: M17
priority: P1
status: done
size: M
depends_on: [M02-05]
reqs: [REQ-DEP-041]
---

## Goal

Make the gateway (and the connector) report liveness and readiness, so that a failed dependency shows up in `/readyz` without leaking a token.

## Current state

- `connector/app/main.py` exposes `/healthz` on port 8070 (the `healthz` route near line 115). There is no `/readyz`, and no check that Slack and Loki are reachable.
- `connector/app/flow.py` runs turns on a single-worker queue per channel (`channel_queue`, `_run_queued`). On stop, queued turns and pending proposals are lost (proposals are memory-only; see the M01 ticket).
- Logs are plain text lines written with `print` (for example `restored from the event log`) and `events.jsonl` (`connector/app/eventlog.py`). No `audit` field and no OTLP export.

## Scope

- Gateway health: `/healthz` (process alive) and `/readyz` (Slack socket connected, Loki and Prometheus reachable with a short timeout, Postgres reachable once M01 exists). Port from `HTTP_PORT`, default 8080, inside the network only.

## Acceptance criteria

- [ ] REQ-DEP-041: `/healthz` returns 200 when the process runs; `/readyz` returns 503 when Slack or Loki is unreachable (unit test with fakes).
- [ ] `/readyz` never returns a body that contains a token (test).

## Tests

- New unit tests `tests/test_runtime.py`: readiness with fake dependencies. No network.
- `make test` and `make lint` green.
- `tests/` only. `e2e/` is locked.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-041 | The Connector shall expose health at `/healthz` and `/readyz` on `HTTP_PORT` (default 8080). | T |

## Notes

- The `/healthz` endpoint already exists on 8070; `/readyz` is new. Keep `/healthz` behaviour unchanged for the existing `docker compose` health checks.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-033 | A stopping Connector shall stop accepting new pipes, wait only for in-flight requests, and finish within `terminationGracePeriodSeconds` minus 15 seconds. | T |
| REQ-INT-024 | The Satellite shall emit Integration Access Logs as structured JSON with `audit: true` on stdout or stderr, and additionally to OTLP when `OTLP_LOGGING` or `OTLP_AND_CONSOLE_LOGGING` is set to `"true"` and a receiver URL is set. | R |
