---
id: M04-02
title: Organizations, users, roles and local sign-in
epic: M04
priority: P1
status: done
size: M
depends_on: [M01-01, M04-01]
reqs: [REQ-GOV-146, REQ-GOV-211]
---

## Goal

Add the organization, user and role model that every later M04 check relies on: Admin and Member roles,
one role matrix enforced in one function, and a local email and password sign-in for installs without an identity
provider. Admin includes every Member permission.

## Current state

- No users, roles or organizations in the code. Slack identity is the only identity (`connector/app/flow.py`,
  `connector/app/runbook.py` `human()`).
- `/events` (`connector/app/main.py` line 125) and `/admin/audit` are unauthenticated.
- The gap map puts this in E4 (`docs/product/gaps/07-governance-identity-gaps.md`).

## Scope

- Postgres tables (each row carries `org_id`): `orgs` (`id`, `name`, `local_sign_in_enabled`, `oidc_enabled`,
  `created_at`); `users` gains `role` (`admin` | `member`, default `member`), `password_hash` (argon2id,
  nullable, for local sign-in), `status` (`active` | `disabled`), `last_sign_in_at`.
- Role matrix in `control/authz.py`: a single table `ROLE_PERMISSIONS` mapping each permission name to the minimum
  role. Admin inherits every Member permission (`ROLE_RANK = {member: 1, admin: 2}`). Permission names
  used later: `investigations.run`, `investigations.read_own`, `investigations.read_all`, `sessions.read`,
  `knowledge.read`, `knowledge.write`, `events.read`, `actions.policy`, `connections.manage`, `keys.manage_own`.
- Dependency helper `require(permission)` for FastAPI routes; returns 401 without a session or key, 403 when the
  role is too low (the 401/403 split itself is built in M04-03).
- `GET /api/v1/sessions` and `/events`-style endpoints: role rule attached here (Member or higher for Sessions API and
  Knowledge Files API; Admin for event logs). The endpoints themselves are built by M11 and M10; this ticket adds
  the guard and a route-table test.
- Local sign-in: `POST /auth/local/login` (email, password) only when `orgs.local_sign_in_enabled`; password
  hashing with argon2id; lockout after 10 failed attempts in 15 min; the same response for unknown email and wrong
  password.
- First-run bootstrap: the first user created by `make` target or CLI `cinipal admin create` becomes Admin of the
  default org. No public sign-up.
- `GET /auth/me` returns `role` and the permission names the caller holds.

## Acceptance criteria

- [ ] `ROLE_PERMISSIONS` is the only place a role is mapped to a permission; a test fails if a route uses a permission name not in the table.
- [ ] Admin holds every permission Member holds (rank test).
- [ ] A Member gets 403 on `actions.policy` and on `events.read`.
- [ ] `POST /auth/local/login` returns 403 when `local_sign_in_enabled` is false for the org.
- [ ] A wrong password and an unknown email return the same status and body, and the same timing band.
- [ ] After 10 failed logins in 15 minutes the account refuses login for 15 minutes; the attempt log has no password text.
- [ ] Every user, role and org row has `org_id`; a query with another org's id returns no rows.
- [ ] A disabled user gets 401 on the next request, even with a valid session.
- [ ] The bootstrap command creates exactly one Admin for the default org and refuses a second run without `--force`.

## Tests

- Unit tests in `tests/`: role rank and permission table, route-table permission check, argon2 hash round-trip,
  lockout counter, bootstrap command logic. No network, no real database (use the M01 test fixture or SQLite if M01 provides one).
- Integration test in `control/tests/` (new unlocked folder, not `e2e/`): sign in as each role and check the
  403/200 matrix against three sample routes.
- No locked test changes.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-146 | Resolve shall support two organization roles, Member and Admin, where Admin includes every Member permission. | R |
| REQ-GOV-211 | Traversal shall require the Member role or higher for every Sessions API and Knowledge Files API endpoint, and the Admin role for event logs. | T |

## Notes

- Item priority: P1 for both requirements.
