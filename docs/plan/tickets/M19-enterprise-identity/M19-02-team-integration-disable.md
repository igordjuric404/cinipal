---
id: M19-02
title: Per-team integration disable
epic: M19
priority: P1
status: dropped
size: S
depends_on: [M02-03, M02-05, M19-01]
reqs: []
---

## Goal

Let an admin disable an integration for one team, which removes every tool of that integration from that team's investigations, chats and tasks, and from nobody else.

## Current state

- No integration enable flags exist (notes for REQ-GOV-018). The M02 connector plugin interface and credential store do not exist yet.
- Team model comes from M19-01 (not yet built).

## Scope

- Table `team_integrations` (M01): `team_id`, `org_id`, `connection_id`, `enabled` (bool, default true), `set_by`, `set_at`.
- Admin-only API and Slack command to set `enabled` for a team and connection (M04 role check).
- Tool server (M02) filters the tool list by team: when `enabled` is false for the investigation's team, every tool whose connection matches is removed from the list the turn sees and refused if called.
- The disable also applies to chats and tasks owned by that team (same rule as M19-01).
- Disabling writes an event and an audit record (M06) with the actor id.

## Acceptance criteria

- [ ] REQ-GOV-018: with a team's integration disabled, its tools are absent from the tool list for that team's turn (test on the tool list).
- [ ] REQ-GOV-018: a direct call to one of those tools is refused with a clear reason (test).
- [ ] REQ-GOV-018: other teams and investigations outside the team keep the tools (test).
- [ ] Re-enabling restores the tools on the next turn, with no restart (test).
- [ ] The change writes an event with the actor and team (test).

## Tests

- New unit tests `tests/test_team_integrations.py`: tool-list filter, refused call, scope to team, re-enable. No network.
- `make test` and `make lint` green.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|

## Notes

Dropped 2026-12-15: enterprise scope (owner decision). Not built.

- Depends on M19-01 for the team model and on M02 for the connection model.
- Cross-epic: the connection-level enable flag for everyone (not per team) belongs to M02/M09 and is not in this ticket.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-018 | Disabling an integration for a team shall remove every tool of that integration from that team. | R |
