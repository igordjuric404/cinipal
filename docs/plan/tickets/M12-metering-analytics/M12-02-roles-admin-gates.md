---
id: M12-02
title: Role gates for admin views, approvals and triggers
epic: M12
priority: P1
status: todo
size: M
depends_on: [M04-02]
reqs: [REQ-WF-081, REQ-WF-117]
---

## Goal

Enforce the role rules that the spec puts on approvals, triggers and task edits: only admins manage triggers and only admins make a task or policy less strict. Today any non-bot Slack user can approve and mention the bot.

## Current state

- No roles or admin concept in `connector/` or `standin/`. Roles are created in M04-02 (`users`, `roles`, Admin / Member).
- `connector/app/flow.py` `on_click` rejects bot users and `USLACKBOT` only. Any other Slack user can approve (CLAUDE.md gotcha: any non-bot user can click Approve).
- `connector/app/flow.py` `on_mention` starts an `ask` turn for any Slack user who mentions the bot.
- No triggers exist (M05 builds them), and no scheduled tasks exist (M15). The rule for less strict tasks has nothing to attach to until then.

## Scope

- A `require_role(principal, roles)` check in the control plane, with the role matrix from M04-02. Principal kind: `person`.
- Slack: `on_click` requires a mapped person with Admin or Member. `on_mention` requires Admin or Member. Refusals are ephemeral messages with no investigation started.
- Trigger endpoints (register, view, delete) require Admin (WF-117). The trigger model itself is built in M05.
- Task and policy level edits: a helper `is_less_strict(old, new)` that only an Admin may pass. It is wired into the M03 policy write path and the M15 task write path when those exist.
- Close the gotcha in CLAUDE.md once the check is in place. Update the Gotchas section in the same change.

## Acceptance criteria

- [ ] A non-admin edit that makes a task or policy level less strict is refused with 403; an Admin edit passes (REQ-WF-081).
- [ ] Register, view and delete trigger calls return 403 for anyone who is not an Admin (REQ-WF-117).
- [ ] Approve requires a mapped person with Admin or Member; a Slack user with no identity row is refused.

## Tests

- Unit: the role matrix (Admin, Member, unknown user) against each action, as one table-driven test.
- Unit: `on_click` and `on_mention` with a fake Slack client and fake identity store; no `run_agent` call on refusal.
- Unit: `is_less_strict` on level pairs (stricter, same, less strict).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WF-081 | Only an organization admin can make a task less strict than the levels above it. | R,T |
| REQ-WF-117 | Only organization admins register, view, or delete Slack triggers. | T |

## Notes

- Depends on M04-02 for the identity and role tables. Until M04-02 lands, this ticket can be built against the same interface with a fixture store.
- The locked e2e suite drives approvals and mentions with real Slack user ids. Those users must be seeded as Member in the test setup. `e2e/` is locked and cannot change, so the seed goes in a non-locked config file. Waits on decision D22 ([DECISIONS.md](../../DECISIONS.md)): how is the e2e user seeded without editing `e2e/`?
- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): What role does a Slack user get when they are not in the users table: refused (this ticket's default) or Member?
- WF-081 has no effect until M15 tasks exist, and WF-117 has no effect until M05 triggers exist. Both checks are written now so they are not missed later.
- Soft link: M05-03 (trigger model the trigger routes manage); until then the trigger check is tested on a fixture route.
- Soft link: M15-05 (task edit path for is_less_strict); until then the helper is tested alone.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WF-087 | Service accounts cannot approve actions. | T |
| REQ-WF-144 | Read-only Traversal members cannot start investigations from Slack or Teams. | T |
