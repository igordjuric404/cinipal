---
id: M02-06
title: Execution gate - permission re-check at approval and before run
epic: M02
priority: P0
status: todo
size: M
depends_on: [M02-01, M02-03, M02-05, M03-03, M03-05]
reqs: [REQ-INT-048, REQ-INT-053, REQ-DEP-218, REQ-DEP-219]
---

## Goal

Run an approved write only after the permission is checked again, at the moment of approval and again just before execution, for exactly the action shown. The connection's write flags must allow the write. Connections are read-only until write is granted.

## Current state

- `connector/app/flow.py` `on_click()` (around line 304) handles Approve and Deny. It checks `fix` and `proposal_id` only. Permission is not checked.
- `connector/app/flow.py` `execute()` runs the stored plan once with the proposal id. No re-check.
- No write flag exists. Writes exist only as the fixed table in `connector/app/messages.py` `FIX_ACTIONS` and the endpoints in the demo.
- The demo connection has no record, so enforcing `write_enabled` as it is would block the existing fix path.

## Scope

- M02 owns connections, health and secrets. Expose current connection health, `write_enabled` and active write credential state to M03; no M02 policy decision or alternate write path. M04 owns identity and current roles.
- Wire the write path to M03-03's single policy gate at request, approval and immediately before dispatch. M03 uses the current M02 connection state and M04 identities and roles at each applicable stage; a missing identity, connection or credential does not grant access.
- Single-action binding (REQ-INT-048): pass the action and the frozen approval record from M03-05 to M03-03, which refuses an argument mismatch. No dispatch-state check is implemented in this ticket.
- Seed demo `orders-sync` write access only when the demo profile or `E2E_TEST_HOOKS` is set, per D22. A connection switch is a policy input, not permission to bypass M03.
- Reuse M03's gate decision event at all three stages rather than logging a second decision.

## Acceptance criteria

- [ ] A write tool whose permission was changed to `blocked` after the proposal is refused at approval and at execute; no HTTP call is made (test with a stub).
- [ ] A connection with `write_enabled = false` refuses the write at approval (test).
- [ ] M03 runs at request, approval and execute. A test that flips `write_enabled` between approval and execute sees the refusal at execute.
- [ ] A plan whose args hash does not match the approved hash is refused (test).
- [ ] A read tool with `write_enabled = false` still runs (reads are not gated by write flags; test).
- [ ] With the demo seed on, the existing `make e2e-demo` fix path succeeds unchanged (live check, locked suite).

## Tests

- Unit, `tests/test_gate.py` (new, fake stores, no network): delegation to M03 at all three stages; read-only, unhealthy and revoked connection states.
- Unit: `tests/test_consistency.py` extended: each `FIX_ACTIONS` action is a registered write tool with `needs_approval`.
- Live: `make e2e-demo` (locked, run it, do not edit); `scripts/gate_check.py` (new, unlocked) for the blocked and write-off cases on a synthetic connection.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-048 | Each approval shall cover only the single action shown, and permissions shall be checked again at approval and again before execution. | R |
| REQ-INT-053 | Resolve shall run an action only when the connection's credentials allow it (for example an active write role, a write-scoped token or `disableWrites` not true). | R |
| REQ-DEP-218 | Resolve integrations shall be read-only until write access is granted on the integration page. | R |
| REQ-DEP-219 | Traversal integrations shall be read-only by default; write actions require a write-scope token or change-capable MCP tool, except Slack and Teams posting. | T |

## Notes

- M01-02 and M03-08 own durable dispatch, repeat-write rejection and reconciliation. M03-08 owns the release gate for real writes; these are not prerequisites for completing M02-06.
- The integration page is M04-15; the connection's `write_enabled` flag defaults off. M09 adapters expose vendor credential constraints as inputs, not policy overrides.
- Team level excluded (no enterprise features).
