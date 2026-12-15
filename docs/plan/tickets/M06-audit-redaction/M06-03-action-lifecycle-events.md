---
id: M06-03
title: Action lifecycle and permission-change events
epic: M06
priority: P0
status: todo
size: M
depends_on: [M06-01, M03-08, M03-10]
reqs: [REQ-GOV-077, REQ-GOV-085]
---

## Goal

Record each action's full lifecycle (request, approval, rejection, expiry, execution start, result, failure) and each save of tool permissions with from and to values, so the audit trail shows every state change.

## Current state

- `connector/app/flow.py` emits `fix_proposed` (line 230), `fix_denied` (339), `fix_approved` (341), `fix_executed` (377, after the HTTP call returns, so no start event), `fix_click_after_end` (350). There is no expiry event; proposals are memory-only.
- No permission store exists. `FIX_ACTIONS` changes are git commits only (`connector/app/messages.py`).
- Expiry and state checks belong to M03 (approval lifecycle, one-hour expiry in the gap file).

## Scope

- Map the existing events to the spec's lifecycle names in `audit.py` (M06-01 mapping table): `fix_proposed` = request, `fix_approved` = approval, `fix_denied` = rejection, `fix_executed` = result.
- New events, emitted by the M03 state machine:
  - `action_expired` (from the expiry sweep).
  - `action_started` (before the call to `orders-sync`, with `action_id`, `tool`, `permission`, `credential_used`).
  - `action_failed` (a non-2xx or transport error), separate from `action_result`.
- `fix_executed` gains `outcome` (`applied` on 2xx, `not_applied` on a failure before the change, `unknown` on a transport error after the call started).
- Permission saves (REQ-GOV-085): `tool_permissions_updated` event with `scope` (`organization`, `task`), `tool`, `from`, `to`, `actor_id`, `time`. The save path belongs to M03's tool policy store; this ticket defines the event and its emission in that save path.
- Old names stay on the legacy endpoint (`fix_proposed`, `fix_approved`, `fix_executed`) so locked tests still match.

## Acceptance criteria

- [ ] Approving a proposal writes `fix_approved` and then `action_started` before any HTTP call to `orders-sync`.
- [ ] A proposal that passes its expiry writes `action_expired` and never writes `action_started`.
- [ ] A failed `orders-sync` call writes `action_failed` with `outcome` set, and no `action_result` success.
- [ ] Every permission save writes one `tool_permissions_updated` event per changed tool with `from` and `to` values.
- [ ] The `action_id` is the same across the lifecycle events of one action.
- [ ] Legacy `fix_executed` is still written with its old fields so `happy_path.py` finds it.

## Tests

- Unit tests in `tests/test_audit_lifecycle.py` (new, unlocked): state order, expiry path, failure path, permission diff. Uses fake clock and fake HTTP. No network.
- `make test`, `make lint`.
- `make e2e-demo` (no Slack, no model) confirms the fix path still emits the old events.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-077 | The system shall record each action request, approval, rejection, expiry, execution start, execution result and failure as an event. | R |
| REQ-GOV-085 | The system shall record each save of tool permissions as an event listing the scope, tool, from-value and to-value, the actor and the time. | R |

## Notes

- Dependency: M03 owns the expiry sweep and the permission store. If M03 is not ready, this ticket can land the event writers and the Slack-path events first; expiry and permission saves wait for M03.
- Cross-epic: `action_started` needs the M03 state machine to exist as a state, not only as a log line.
