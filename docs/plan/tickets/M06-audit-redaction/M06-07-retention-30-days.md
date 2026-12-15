---
id: M06-07
title: 30-day retention of audit events
epic: M06
priority: P1
status: todo
size: S
depends_on: [M06-01]
reqs: [REQ-DEP-124]
---

## Goal

Keep audit events, including action and tool-permission events, for 30 days, then remove them with a job the application role cannot run.

## Current state

- `connector/app/eventlog.py` never prunes `events.jsonl`; events accumulate on the `connector-data` volume (CLAUDE.md, State).
- No tool-permission events exist yet (M06-03 adds them).

## Scope

- Postgres: `audit_events` partitioned by day on `time`. A retention job drops partitions older than 30 days. The job runs under a separate `audit_retention` role that alone may detach or drop partitions.
- Interim (before M01): the JSONL writer prunes lines older than 30 days under the writer lock, at most once an hour.
- Config key `audit.retention_days` (default 30, minimum 30).

## Acceptance criteria

- [ ] An event 31 days old is gone after the job runs; an event 29 days old remains (test with a fake clock).
- [ ] Tool-permission events (`category=tool_permissions`) follow the same 30-day rule.
- [ ] The app role cannot drop or delete audit rows (test).
- [ ] The job is idempotent: a second run removes nothing new and errors on nothing.

## Tests

- Unit tests in `tests/test_audit_retention.py` (new, unlocked): cutoff calculation, interim JSONL prune with fake clock. No network.
- `make test`, `make lint`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-124 | Resolve shall keep audit events, including action and tool-permission events, for 30 days on the audit API. | R |

## Notes

- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): Action History (the admin UI in M04) has no stated retention in the spec. Should it share the 30-day window of the audit API? Owner must decide.
- Requirement text says "Resolve"; the rule is applied to Cinipal as the product this epic builds.
