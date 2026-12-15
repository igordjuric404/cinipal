---
id: M03-13
title: Audit retention, admin visibility and integration events
epic: M03
priority: P1
status: todo
size: S
depends_on: [M03-09, M04-02, M06-07, M02-03]
reqs: [REQ-INT-285, REQ-DEP-200, REQ-INT-287]
---

## Goal

Keep audit records for 30 days, show Action History only to administrators, and record id, name, type and creator for every integration create, update and delete.

## Current state

- `GET :8070/events` (`connector/app/main.py:125`) and `GET /admin/audit` (`demo/app/main.py:169`) are unauthenticated.
- `events.jsonl` (`connector/app/eventlog.py`, path `/data/events.jsonl`) has no retention rule.
- No roles or admins (M04). No integration CRUD (M09 adds connections).

## Scope

- Retention (INT-285): audit rows older than 30 days are deleted by a daily job from M01's scheduler. The rule is `retention_days = 30` in config. Deletion writes one `audit_purged` summary event with the count. Applies to the audit table from M06 and to `events.jsonl` (rotated monthly, kept only 30 days).
- Admin-only visibility (DEP-200): the action history routes and the event endpoint require role Admin (M04). Until M04 exists, the routes return 403 unless a deploy-time admin token is set. `GET :8070/events` is not exposed on the public network: it stays on the internal network (`127.0.0.1`).
- Integration events (INT-287): `integration.created`, `integration.updated`, `integration.deleted` with `integration_id`, `name`, `type`, `created_by` (actor). Written by the connection service (M09) and the M03-04 connection table.

## Acceptance criteria

- [ ] An audit row older than 30 days is removed by the retention job; newer rows remain; the purge writes a summary event (INT-285).
- [ ] A non-admin request to the action history or the event endpoint is refused with 403 (DEP-200).
- [ ] An admin request returns the history (DEP-200).
- [ ] Creating, updating and deleting a connection writes one event each with `integration_id`, `name`, `type` and `created_by` (INT-287).
- [ ] The events endpoint is not bound to a public address (a check in the compose file or a test on the bind address).

## Tests

- Unit, `tests/test_retention.py` (new): retention boundary with a fake clock (29, 30, 31 days), summary event, admin gate with fake roles.
- Unit: `tests/test_integration_events.py` (new): create, update, delete events and their fields.
- Locked e2e: the existing `strict_check` reads `/events` on the internal network. Confirm it still reads the endpoint after the admin gate (a test-only admin token from the test environment, not a change to `e2e/`).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-285 | Resolve shall retain Audit Logs API records for 30 days. | R |
| REQ-DEP-200 | Resolve Action History shall be visible only to administrators. | R |
| REQ-INT-287 | A Traversal integration create, update and delete event shall record the integration's id, name, type and creator. | T |

## Notes

- Cross-epic: INT-285 is an audit-log rule and belongs with the audit log (M06, GOV E3). It is here because the gap map puts it under the action history (INT E3). Owner question below.
- Cross-epic: DEP-200 needs roles (M04, and enterprise identity M19).
- Cross-epic: INT-287 needs connections (M09); the audit writer is M06.
- Risk: the 30-day purge deletes data the agent cites ("Old test runs stay in Loki" in CLAUDE.md is about Loki, not this table). Do not purge `events.jsonl` used by `restore()` (`flow.py` line 68) without first moving the session and mention state to the database (M01).
- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): Should the 30-day limit apply to the demo's `/admin/audit` list too? Proposed: no; the demo is not the product.
