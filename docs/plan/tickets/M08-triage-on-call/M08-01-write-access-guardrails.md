---
id: M08-01
title: Read-only default, write access and action guardrails
epic: M08
priority: P1
status: todo
size: M
depends_on: [M03-03, M03-04, M01-01]
reqs: [REQ-GOV-260, REQ-GOV-280, REQ-GOV-281, REQ-WF-041, REQ-WF-042]
---

## Goal

Start every org and every alert connection read-only. Nothing pages a person, changes routing or runs a fix unless write access is granted and an action policy allows it. Admins can block any action from auto-execution, and an admin chooses which fixes are in scope.

## Current state

- `connector/app/messages.py:19` `FIX_ACTIONS` is the only allowlist of fix actions. Removing an entry blocks that action, but only through a code change. No admin setting exists (gap 14).
- `connector/app/messages.py:248` `fix_proposal_message` renders Approve and Deny for any action in the table. There is no per-connection or per-org write flag.
- `connector/app/flow.py:304` `on_click` runs an approved fix. Only an Approve click triggers writes.
- `agent/bin/cinipal-agent` runs the agent read-only (`dontAsk` and deny rules). The agent cannot write.
- No roles or admins exist anywhere in `connector/` (see M04 for roles).
- Out-of-table actions get no buttons and go to a person (`messages.py` `fix_plan`). There is no admin-chosen scope (E9).

## Scope

- Add `write_access` (org level, default `off`) and `write_enabled` (per connection, default `off`) to the control plane tables from M01. Every row carries `org_id`.
- Add `action_allowlist` (`org_id`, `action`, `allowed`), set by an admin for the org. Default is empty, so nothing is allowed.
- Add a guardrail block list (`action_guardrails`: `org_id`, `action`, `blocked`). Blocked actions never auto-execute, even if they are in `FIX_ACTIONS`.
- Evaluate these in the policy check from M03 before any approval button is rendered, and again at click time (`flow.py` `on_click`, before `execute`).
- When an action is out of the allowlist or blocked, post a "routed to normal review" message with the reason and no buttons. Do not render a button.
- When write access is off, a Worker or verdict message carries the verdict and recommendation with no Approve or Deny buttons (WF-042).
- Writes to these settings go through the audit call from M06.

## Acceptance criteria

- [ ] A new org has `write_access = off`. No paging write or fix write runs until an admin turns it on (GOV-281, WF-041).
- [ ] A new connection has `write_enabled = off`. A connection with write off never renders Approve or Deny buttons (WF-041, WF-042).
- [ ] An action on the guardrail block list is denied, even when it is in `FIX_ACTIONS` (GOV-260).
- [ ] An action not in the action allowlist produces a "routed to normal review" message with the reason and no buttons (GOV-280).
- [ ] The policy check runs again at click time, so an action blocked after the proposal is not executed (GOV-260).
- [ ] With write access off, the verdict and recommendation still post (WF-042).
- [ ] Changing `write_access`, `write_enabled`, the allowlist or the block list writes an audit event.

## Tests

- Unit tests in `tests/` (fast, no network):
  - Policy evaluation: defaults off, block list wins over allowlist.
  - `messages.py`: a proposal with write off or action not allowed renders no buttons.
  - Click-time re-check: a proposal whose action was blocked after posting does not execute.
- `tests/test_consistency.py` still passes: `FIX_ACTIONS`, schema enum and oracle lists must still agree.
- No locked test changes. `e2e/`, `agent/fixtures/` and `deploy/sim/` are not touched.
- Optional live check: a new unlocked script `scripts/write_access_check.py`, run per CLAUDE.md with `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/write_access_check.py`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-260 | Resolve shall support deterministic guardrails that an admin can use to block auto-execution of any action. | R |
| REQ-GOV-280 | Traversal shall offer self-healing only within the scope of fixes the team chose to allow, and shall route out-of-scope changes to normal review. | T |
| REQ-GOV-281 | Traversal shall start an organization in read-only mode and let teams add remediation later behind approval policies. | T |
| REQ-WF-041 | Traversal does not page people or change routing unless write access is granted and the action policy allows it. | T |
| REQ-WF-042 | A Traversal Worker that lacks write access gives a verdict and recommendation only. | T |

## Notes

- Cross-epic: GOV-260, GOV-280 and GOV-281 are general policy requirements. M03 (policy engine) owns the evaluation engine. This ticket adds the on-call and alert-channel scope. If M03 lands first, reuse its rules and do not duplicate them.
- Team level excluded (no enterprise features).
- Waits on decision D10 ([DECISIONS.md](../../DECISIONS.md)): Who counts as an admin before M04 roles exist? The plan assumes a single workspace admin list in config until M04 lands.
- Risk: the Approve button is clickable by any non-bot workspace user (CLAUDE.md gotcha). The click-time check must include the approver's role once M04 exists.
- Soft link: M04-02 (roles for admin and approver checks); until then a config list of admin ids is used, as the Notes above allow.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-282 | Resolve shall describe access as starting read-only and shall do only what the team allows. | R |
