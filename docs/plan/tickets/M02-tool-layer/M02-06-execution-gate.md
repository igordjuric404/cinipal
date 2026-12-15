---
id: M02-06
title: Execution gate - permission re-check at approval and before run
epic: M02
priority: P0
status: todo
size: M
depends_on: [M02-01, M02-03, M02-05]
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

- Gate function `tools/gate.py`: `check_action(proposal_id, approver_id, now) -> Allowed | Refused(reason)`. It loads the proposal (action, connection, tool, args hash), then checks in order: (1) tool permission is `needs_approval` or `always_allow` at this moment (M02-01); (2) `connections.status` is `healthy` and `write_enabled = true` (M02-03); (3) credentials for the `write` purpose are active (M02-02); (4) the approver is allowed by the org approval rule (M02-09, stub until then: any non-bot Slack user as today, logged as a gap).
- Call the gate twice: in `on_click()` at approval (before the proposal is marked approved) and in `execute()` immediately before the HTTP call. A refusal at either point stops the action and posts the reason.
- Single-action binding (REQ-INT-048): the approval records `args_sha256` of the exact arguments shown; the executor refuses if the stored plan's args hash differs. A proposal runs once: `executed` status makes a second click a no-op (already true today through `p["state"]`; make it a DB state).
- Migration: `connections.write_enabled` already in M02-03. Seed the demo `orders-sync` connection with `write_enabled = true` at connector start (env `DEMO_WRITES_ENABLED`, default 1) so the existing fix path keeps working.
- Record each gate decision as an event: `permission_checked` with `stage` (`approval` | `execute`), `permission`, `write_enabled`, `outcome`.

## Acceptance criteria

- [ ] A write tool whose permission was changed to `blocked` after the proposal is refused at approval and at execute; no HTTP call is made (test with a stub).
- [ ] A connection with `write_enabled = false` refuses the write at approval (test).
- [ ] The gate runs at both stages: a test that flips `write_enabled` between approval and execute sees the refusal at execute.
- [ ] A plan whose args hash does not match the approved hash is refused (test).
- [ ] A second Approve click on an executed proposal does not run the fix again (test).
- [ ] A read tool with `write_enabled = false` still runs (reads are not gated by write flags; test).
- [ ] With the demo seed on, the existing `make e2e-demo` fix path succeeds unchanged (live check, locked suite).

## Tests

- Unit, `tests/test_gate.py` (new, fake stores, no network): each refusal path, two-stage check, args hash, single execution.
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

- The full approval lifecycle (expiry, frozen args as a state, statuses expired, failed, unknown, approver rules, action history) is M03. This ticket adds the two checks that M03 builds on.
- REQ-DEP-218 "write access granted on the integration page" needs the page (M04). The `write_enabled` flag is the back-end switch; default is off.
- REQ-INT-053 lists a write role, a write-scoped token and `disableWrites`. Only `write_enabled` (the flag) is built here. A write-scoped token check comes with M09 connectors.
- Waits on decision D22 ([DECISIONS.md](../../DECISIONS.md)): Should the demo seed (`DEMO_WRITES_ENABLED`) be off in production builds? Proposal: on only when `E2E_TEST_HOOKS` or the demo profile is set.
- Cross-epic: M03 owns approval expiry and frozen args. M16 (autonomy per category) may need a write-allowed rule per category.
- Team level excluded (no enterprise features).
