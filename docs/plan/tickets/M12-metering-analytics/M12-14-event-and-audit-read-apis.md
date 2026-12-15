---
id: M12-14
title: Admin event log and audit read API
epic: M12
priority: P1
status: todo
size: M
depends_on: [M04-03, M12-01, M12-02]
reqs: [REQ-API-028, REQ-API-040]
---

## Goal

Serve the event log through the control plane API, with Admin-only access, a 100 requests per minute limit, newest-first results, and type and time filters, and a 7-day maximum range on audit reads.

## Current state

- `GET :8070/events?channel=` (`connector/app/main.py` lines 125-127) is open to anyone who can reach the port. It has no type or time filter and no rate limit.
- No audit read route exists. M04-03 builds API keys and Bearer auth.
- Demo `GET /admin/audit` (`demo/app/main.py`) lists orders-sync fix calls only.

## Scope

- Control plane `GET /api/v1/events`: Admin only, newest first, filters `type`, `start_time`, `end_time`, rate limit 100 requests per minute per token (429 on excess). Keep `GET :8070/events?channel=` unchanged for the locked e2e checks.
- Range: default the last 24 hours; cap at 7 days; a larger or reversed range returns 400.
- Event fields come from M12-01 (`event_id`, `time`, `category`, `activity_type`, `actor`, and action fields).

## Acceptance criteria

- [ ] The event API returns 403 for a non-admin token; the 101st request in a minute gets 429; results are newest first; `type`, `start_time` and `end_time` filters work (REQ-API-028).
- [ ] No range defaults to the last 24 hours; a range over 7 days returns 400 (REQ-API-040).

## Tests

- Unit: range validation (default, over 7 days, reversed) and the 400 path.
- Unit: the rate limiter with a fake clock (100 pass, 101st refused, window reset).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-API-028 | Traversal event logs shall be Admin-only, rate-limited to 100 requests per minute, and return newest first with `type`, `start_time` and `end_time` filters. | T |
| REQ-API-040 | Resolve Audit Logs API shall default to the last 24 hours, cap a request at 7 days, and return 400 for a range violation. | R |

## Notes

- Depends on M04-03 for API tokens. Until then only admin sessions can call the route.
- The rate limit needs shared state when there is more than one control plane replica. Use Postgres for the counter.
- Soft link: M11-01 (versioned REST base path and error envelope); until then the routes are mounted as written here, without the shared envelope.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-API-039 | Resolve Audit Logs API shall serve `GET /audit_logs/:orgId` with a Bearer token from API Tokens. | R |
| REQ-API-041 | Resolve Audit Logs API shall page newest first with `end_before` and continue until a response has no `end_before`. | R |
| REQ-API-042 | Resolve Audit Logs API shall cap `limit` at 1000 and treat `end` as exclusive. | R |
