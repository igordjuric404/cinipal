---
id: M06-09
title: Admin-only access for audit reads
epic: M06
priority: P1
status: done
size: S
depends_on: [M06-08, M04-04]
reqs: [REQ-GOV-079]
---

## Goal

Only admins can read Action History and the event log.

## Current state

- `connector/app/main.py` `GET /events` has no auth and no rate limit. The ports bind to `127.0.0.1` only (CLAUDE.md), but anything on the host can read it.
- `demo/app/main.py` line 169 `GET /admin/audit` is open today (`docs/product/gaps/02-deployment-data-security-gaps.md`, REQ-DEP-200).
- Roles (Admin, Member) arrive with M04.

## Scope

- `require_role("admin")` dependency on `GET /audit` (M06-08) and on the Action History page API.
- Legacy `GET /events` on `:8070` is restricted to the `E2E_TEST_HOOKS` / local-test mode or to admins; the locked tests call it without auth, so the switch is a config flag.

## Acceptance criteria

- [ ] A Member calling `GET /audit` gets 403; an admin gets 200 (test).
- [ ] An unauthenticated caller gets 401 on `/audit`.
- [ ] The Action History page is not shown to non-admins (checked with the M04 route test).
- [ ] `GET /events` behaviour under the test flag is unchanged for the locked tests.

## Tests

- Unit tests in `tests/test_audit_access.py` (new, unlocked): role gate and 401 path. No network.
- `make test`, `make lint`.
- Locked: the e2e scripts that call `/events` run with the test flag set (CLAUDE.md, Gotchas: `E2E_TEST_HOOKS=1`).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-079 | Action History shall be visible to admins only. | R |

## Notes

- Waits on decision D5 ([DECISIONS.md](../../DECISIONS.md)): after this ticket, should the unauthenticated `GET /events` on `:8070` be removed entirely, with the locked tests moved to a flag? That is a locked-test change and needs the owner's decision; this ticket does not edit locked files.
- Cross-epic: role definitions and sign-in are M04; this ticket depends on them.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-102 | The Traversal event log endpoint shall be available to Admins only and shall allow 100 requests per minute. | T |
