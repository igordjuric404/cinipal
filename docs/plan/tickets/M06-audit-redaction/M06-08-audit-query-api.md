---
id: M06-08
title: Audit query API (filters, window, paging)
epic: M06
priority: P1
status: todo
size: M
depends_on: [M06-01, M06-03]
reqs: [REQ-GOV-091, REQ-GOV-092, REQ-GOV-094, REQ-GOV-103, REQ-GOV-107, REQ-DEP-125]
---

## Goal

Serve audit events through one query API with a time window, filters, `limit`, `end_before` cursor paging and `event_id` de-duplication, while keeping the locked tests' `GET :8070/events?channel=` working.

## Current state

- `connector/app/main.py` line 126: `GET /events` takes `channel` only and returns the whole list oldest first (`eventlog.py` `get`). No time, limit, paging, or `action_id` filter.
- Locked e2e (`e2e/lib/scen_helpers.py`, `e2e/lib/services.py`, `e2e/happy_path.py`) calls `GET /events?channel=` and reads event `data`.

## Scope

- Route `GET /audit` on the control plane (mounted as `/api/v1/audit` by M11). Until M04 exists, it lives beside `/events` in `connector/app/main.py`.
- Parameters: `start`, `end` (ISO 8601 UTC; `end` exclusive), `limit` (integer 1 to 1000, default 1000), `category`, `activity_type`, `action_id`, `end_before` (opaque cursor). All filters combine with AND.
- Window rules: neither `start` nor `end` gives the last 24 h; only `start` gives `end = start + 1 day`; only `end` gives `start = end - 1 day`; the range over 7 days returns 400; `start` not before `end` returns 400.
- Order: newest first by `(time, event_id)`. Response `{ "events": [...], "end_before": "..." }`; `end_before` is present when more may exist, and the client keeps paging until it is absent.
- Cursor is a keyset token `(time, event_id)`, not a bare timestamp, so events sharing a timestamp are not lost at a page boundary.
- `action_id` filter returns every event of one action (REQ-GOV-107).
- Legacy: `GET /events?channel=` keeps its response shape (a list, oldest first) and types; it is not changed by this ticket.

## Acceptance criteria

- [ ] No time parameters: the response covers the last 24 hours (test).
- [ ] A range over 7 days returns HTTP 400; `start` after `end` returns 400.
- [ ] `limit=0` and `limit=1001` return 400; `limit` default is 1000.
- [ ] Paging with `end_before` returns every event in a window exactly once when events share a timestamp (test with 1,500 seeded rows, two at the same time).
- [ ] Filtering by `action_id` returns only that action's events, including `action_started` and `action_failed`.
- [ ] `GET /events?channel=` still returns the old list shape (locked tests pass).
- [ ] Each returned record carries `event_id`; clients de-duplicate on it (REQ-GOV-094).

## Tests

- Unit tests in `tests/test_audit_api.py` (new, unlocked): window rules, limits, keyset paging with duplicate timestamps, filters. Uses FastAPI test client and seeded rows. No network.
- `make test`, `make lint`.
- Locked: `shasum -a 256 -c e2e/LOCK.sha256` must still pass; the legacy endpoint is checked by `make e2e-demo`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-091 | With neither `start` nor `end`, the Resolve audit API shall return the last 24 hours. | R |
| REQ-GOV-092 | The Resolve audit API shall reject a time range longer than 7 days with HTTP 400. | R |
| REQ-GOV-094 | Audit consumers shall de-duplicate records by `event_id`. | R |
| REQ-GOV-103 | The Traversal event log shall return records newest first, with optional `type`, `start_time`, `end_time`, `page` and `limit` (maximum 100). | T |
| REQ-GOV-107 | Each action in Resolve and Traversal shall be followable through its events by filtering on `action_id`. | R |
| REQ-DEP-125 | Audit API queries shall cover a range of at most 7 days, default to the last 24 hours when no range is given, and page with 1 to 1000 entries. | R |

## Notes

- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): REQ-GOV-103 caps `limit` at 100 and names a `page` parameter, while REQ-DEP-125 allows 1 to 1000 with `end_before`. This ticket follows the 1 to 1000 cursor rule. Owner must confirm; `page` is not implemented.
- REQ-GOV-103 names `type`; this ticket maps it to `activity_type`.
- Cross-epic: REQ-GOV-094 is a consumer rule. The API supplies `event_id`; de-duplication is documented and tested in the client helper.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-090 | The Resolve audit API shall accept `start`, `end`, `limit` (1 to 1000), `category`, `activity_type`, `action_id` and `team_id`, combined with AND. | R |
| REQ-GOV-093 | The Resolve audit API shall paginate newest to oldest and continue while the response contains `end_before`, using that value as the next `end`. | R |
| REQ-DEP-126 | Audit API consumers shall paginate by `end_before` until it is absent and skip events already stored by `event_id`. | R |
