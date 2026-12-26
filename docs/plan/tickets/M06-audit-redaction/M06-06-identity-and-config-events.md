---
id: M06-06
title: Sign-in, role and API events
epic: M06
priority: P1
status: done
size: S
depends_on: [M06-01, M06-02, M04-04]
reqs: [REQ-GOV-089]
---

## Goal

Record user authentication (sign-in, logout), authorization and role changes, and API requests as audit events, using the sign-in and roles of the web app shell.

## Current state

- No sign-in, roles or API surface exist today; only Slack-driven events are recorded (`connector/app/eventlog.py`, `connector/app/flow.py`).
- Sign-in, roles and the admin area are M04.

## Scope

- Event types in the M06-01 mapping: `auth.login`, `auth.logout`, `auth.failed`, `role.changed`, `api.request` (method, path template, status, principal, time; headers pass through M06-02).
- Emit from the M04 sign-in and session middleware and from the M04 role-change handler. Emit `api.request` from one FastAPI middleware covering the `/api/v1` routes.
- `actor_surface` is `web` or `api`; `actor_id` is the user or API key ID, never the key value.

## Acceptance criteria

- [ ] A successful and a failed sign-in each write one event with `actor_id` (or none for failed), surface and time.
- [ ] A role change writes `role.changed` with the old and new role and the acting admin.
- [ ] An API request writes `api.request` with path template, status and principal; the `authorization` header value is `REDACTED` in any stored header (test).
- [ ] No event contains a session cookie, a password or an API key value (test).

## Tests

- Unit tests in `tests/test_audit_identity.py` (new, unlocked): event shapes and header redaction using a test client. No network.
- `make test`, `make lint`.
- Live check after M04 lands: a scripted sign-in and logout in `scripts/audit_check.py`, run with the scripts mount pattern from CLAUDE.md. Synthetic test user only.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-089 | The audit log shall record user authentication, logout, authorization, role and group changes, API requests and team configuration changes. | R |

## Notes

- Dependency: M04 (sign-in, roles) must exist before most events can fire. Until then only the event type catalogue and the middleware shell can ship.
- Team level and group changes excluded (no enterprise features).
