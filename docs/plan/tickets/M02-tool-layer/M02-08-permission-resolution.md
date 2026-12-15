---
id: M02-08
title: Permission resolution - task and org levels
epic: M02
priority: P1
status: todo
size: M
depends_on: [M02-01, M02-06]
reqs: [REQ-INT-043, REQ-INT-044]
---

## Goal

Resolve the effective permission of a tool from two levels: a task override, then the org default. A non-admin task override may only make a tool stricter.

## Current state

- Only the fixed permission of M02-01 exists (one value per tool, org level).
- No task overrides exist yet.
- Investigations have no task object yet (M07 introduces it). The incident channel id stands in for a task.

## Scope

- Postgres table `tool_overrides` (`id`, `org_id`, `tool_id`, `scope` = `task`, `scope_id`, `permission`, `set_by`, `set_by_role`, `created_at`, `unique (tool_id, scope, scope_id)`).
- Resolution function `tools/policy_resolve.py`: `effective_permission(tool, task_id) -> (permission, source)`. Order: (1) task override; (2) org default from M02-01.
- Restrictive ordering: `blocked` < `needs_approval` < `always_allow`. A task override by a non-admin is accepted only if its value is less than or equal to the inherited value; an admin may set any value.
- API enforcement (REQ-INT-044): `PUT /tools/{id}/overrides/task/{task_id}` checks the caller's role and the inherited value; refusal returns 403 with the reason.
- Each gate check (M02-06) records `source` in the `permission_checked` event.

## Acceptance criteria

- [ ] Task override beats the org default (table test with all combinations).
- [ ] With no task override, the org default applies (test).
- [ ] A non-admin task override that makes a tool more permissive (e.g. `needs_approval` to `always_allow`) is refused with 403 (test).
- [ ] A non-admin task override that makes a tool stricter (`always_allow` to `needs_approval`) is accepted (test).
- [ ] An admin task override can set any value (test).
- [ ] The resolved `source` is written to the gate event (test through M02-06).

## Tests

- Unit, `tests/test_policy_resolve.py` (new, pure function, no DB): the full precedence table and the ordering rule.
- Unit, `tests/test_overrides_api.py` (new, in-memory store): 403 for loosening by non-admin, 200 for tightening.
- DB test (after M01): constraints on `tool_overrides`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-043 | Resolve shall apply the most specific permission in the order Task override, then organization default. | R |
| REQ-INT-044 | A non-admin Task override shall be able to make a tool less permissive than its inherited permission and not more permissive. | R |

## Notes

- Roles (Admin, Member) are created in M04. Until then the role is a field on the user row, default `member`; admin checks use `set_by_role`.
- Policy engine ownership: M03 is the policy engine (blueprint section 3). This ticket writes the resolution logic that M03 calls; Question: move the file into M03 once M03 starts? **Default (applies unless the owner objects):** yes, at M03 start, keeping the interface stable.
- Cross-epic: M04 provides the roles UI.
- Team level excluded (no enterprise features).

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-284 | Resolve team overrides shall allow an admin to disable an integration for one team, after which no tool of that integration is usable by that team. | R |
