---
id: M02-10
title: Health check and test query
epic: M02
priority: P1
status: todo
size: S
depends_on: [M02-03, M02-05]
reqs: [REQ-INT-005, REQ-WEB-040]
---

## Goal

Let an admin run a read-only test query against a connected integration from settings, and expose a connection-health result per integration (back end for the health badge). Extend the preflight check beyond Slack.

## Current state

- `connector/app/main.py` `/healthz` checks only the connector process.
- `make preflight` (Makefile, runs `e2e/mk` preflight) checks Slack tokens and scopes only.
- No per-integration badge or test query. The page is M04.

## Scope

- Plugin method `test_query()` on the plugin interface (M02-03): returns the name and arguments of one read tool that is safe to run as a check (for `orders-sync`: its health read; for telemetry: an instant query for `up`).
- API `POST /connections/{id}/test-query`: runs `test_query()` through the tool server (M02-05, so policy, limits and redaction apply), returns status, latency, row count and a redacted preview. Refused for connections that are not `healthy`, and the call is always a read (write tools cannot be used here; check against the tool's `kind`). Record the setup check against the connection, not against an unrelated investigation.
- API `GET /connections/{id}/health`: last result from `connection_health` (M02-03) with `ok`, `checked_at`, `detail_redacted`, and a derived `badge` (`green` | `amber` | `red` | `grey`) for the M04-15 setup UI. This ticket owns the health and test-query APIs, not the screen.
- Periodic health: the connector schedules `health()` for each connection every `CONNECTION_HEALTH_S` (default 300 s). A failure sets `status = unhealthy`.
- `make preflight` extended to call `GET /connections/{id}/health` for each connection when the stack is up. Keep the Slack check.

## Acceptance criteria

- [ ] `POST /connections/{id}/test-query` on a healthy connection returns a status, latency and row count, and records the connection-scoped check without attaching evidence to an investigation (test).
- [ ] The same call on an `unhealthy` connection is refused without a connector call (test).
- [ ] The test query never uses a write tool (test: a plugin whose `test_query` names a write tool is rejected at registration).
- [ ] `GET /connections/{id}/health` returns the badge mapping: ok → green, failed → red, no check yet → grey, check older than 2 periods → amber (table test).
- [ ] A failed periodic check changes `status` to `unhealthy` and writes a `connection_health` row (test with a fake plugin).
- [ ] The preview in the response is redacted (marker value test).

## Tests

- Unit, `tests/test_health.py` (new, fake plugin): badge mapping, periodic change of status, refusal of write test query.
- Unit: preflight script output format (shell test with a stub API) if the Makefile target changes.
- Live (new, unlocked): `scripts/health_check.py` run through `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/health_check.py`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-005 | A test query shall be runnable against a connected Traversal integration from settings. | T |
| REQ-WEB-040 | Every Traversal integration shall show a connection-health badge and allow a test query from settings. | T |

## Notes

- M04-15 owns settings and badge rendering. This ticket provides the data and the endpoints.
- Cross-epic: M05 health of alert intake endpoints is separate; M09 defines real `test_query()` per plugin.
