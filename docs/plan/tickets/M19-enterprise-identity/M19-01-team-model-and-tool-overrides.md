---
id: M19-01
title: Team model and per-team tool overrides
epic: M19
priority: P1
status: dropped
size: M
depends_on: [M01-01, M03-02, M04-02]
reqs: []
---

## Goal

Add teams to the control plane and let an admin store a permission override per team per integration tool. The override applies only to that team's alert investigations, chats and tasks.

## Current state

- No teams, users or roles exist in the repo (notes for REQ-GOV-012: "No teams"). M04 creates users and the Admin, Member and Read-only roles.
- Investigations have no team scoping (notes for REQ-GOV-013). `connector/app/flow.py` keys sessions by channel only.
- Tool permissions are not yet per tool: M03 creates Blocked, Needs approval and Always allow per tool.

## Scope

- Tables (M01, with `org_id` on every row): `teams` (`id`, `org_id`, `name`), `team_members` (`team_id`, `user_id`), `team_tool_overrides` (`team_id`, `connection_id`, `tool_name`, `permission` from the M03 enum, `set_by`, `set_at`).
- Admin-only API and Slack command to set or clear an override (uses the M04 role check).
- Resolution: at each tool call the tool server (M02) computes the effective permission from the investigation's team, if any. An override applies only if the investigation, chat or task is owned by a member of that team (REQ-GOV-013).
- Scope rule: the investigation row records `team_id` at start; chats and tasks record it too; an override never applies to rows without a team.
- Multi-team members: the most restrictive override wins (default in this ticket; see Notes).

## Acceptance criteria

- [ ] REQ-GOV-012: an admin can store one override per team per tool; a second write replaces the first (test).
- [ ] REQ-GOV-012: a non-admin cannot store an override (uses the M04 check).
- [ ] REQ-GOV-013: an override for team A changes the permission for an investigation owned by a member of A and does not change an investigation of team B (test).
- [ ] REQ-GOV-013: the override does not change a chat or task outside the team (test).
- [ ] REQ-GOV-013: a member of two teams gets the most restrictive permission (test).
- [ ] Every team, membership and override row has `org_id`.

## Tests

- New unit tests `tests/test_team_overrides.py`: resolution with fake investigations, chats and tasks; admin check; multi-team rule. No network.
- `make test` and `make lint` green.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|

## Notes

Dropped 2026-12-15: enterprise scope (owner decision). Not built.

- Waits on decision D14 ([DECISIONS.md](../../DECISIONS.md)): "Tasks" in REQ-GOV-013 is read as schedules and background tasks (M15-05 and later). Confirm.
- Waits on decision D14 ([DECISIONS.md](../../DECISIONS.md)): the multi-team conflict rule is not in the spec. Default here: most restrictive wins.
- Depends on M03-02 (per-tool permission enum and policy), M04-02 (roles and users) and M01-01 (investigation rows). M07 and M15 are soft links above.
- Soft link: M15-05 (schedules as the task type; see QUESTION above); until then only chats and investigations carry a team.
- Soft link: M07-08 (investigation list that filters by team); until then team_id is stored on the investigation row only.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-012 | The system shall store a per-team permission override for each integration tool. | R |
| REQ-GOV-013 | A team permission override shall apply only to that team's alert investigations, chats and Tasks. | R |
