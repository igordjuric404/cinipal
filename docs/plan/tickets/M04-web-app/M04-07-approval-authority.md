---
id: M04-07
title: Approval authority (who may approve, and with which rights)
epic: M04
priority: P1
status: done
size: S
depends_on: [M03-03, M04-02, M04-06]
reqs: [REQ-GOV-052, REQ-GOV-054]
---

## Goal

Decide who may approve a proposed action. The approver must be able to run investigations and must hold the rights the action itself requires. The check runs both at
approve time and again before the action runs (re-check is M3).

## Current state

- Any non-bot Slack user can click Approve (`connector/app/flow.py` `on_click`, line 304 onward).
- Runbook approval has the same rule (`connector/app/runbook.py` `human()`).
- No roles (M04-02) exist yet.

## Scope

- `can_approve(principal, proposal)` in `control/policy/approval.py` (the approval module owned by M3, this ticket
  adds the identity rules): true only when all hold:
  1. the principal is a user, not a bot (M04-06);
  2. the user holds `investigations.run` (Member or higher);
  3. the user holds the rights the action itself requires. Each action declares `required_permissions` in the
     action catalog (M3 policy engine); the check compares them to the user's permission set.
- The check is called from the approve handler in the connector (through the control API), not only in Slack.
- The denial reason is stored on the proposal (`approval_denied_reason`, one of `not_linked`, `bot`,
  `no_run_right`, `missing_action_rights`) and shown ephemerally to the clicker.
- Proposal identity: `approved_by_user_id` is written at approval, and the audit event (M06) records it.
- Admin override is not added here.

## Acceptance criteria

- [ ] A Member with the action's required permission can approve.
- [ ] A Member lacking an action's required permission cannot approve, with reason `missing_action_rights`.
- [ ] A bot click is refused with reason `bot`.
- [ ] A denied approval leaves the proposal pending and records the reason; it does not run the action.
- [ ] `approved_by_user_id` is the mapped user, never the Slack bot id.

## Tests

- Unit tests in `tests/`: `can_approve` truth table over the three rules, denial reason mapping, action catalog
  `required_permissions` lookup. Fake principals; no network.
- Connector test for the Slack click path with a mocked control API response.
- No locked test change. The demo happy path (`e2e/`) approves through the same flow; if it uses a human who is not
  mapped, the e2e setup must map it: raise as QUESTION, do not edit `e2e/`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-052 | Only a person who can run investigations and can use the connection the action needs may approve a Traversal action. | T |
| REQ-GOV-054 | The approver shall need the rights that the action itself requires. | R |

## Notes

- Priority P1 for both.
- Cross-epic: approver rules, frozen args, expiry and the re-check at run time are M3 (Policy engine). This ticket
  supplies the identity and role rules the M3 check calls.
- Question: For REQ-GOV-054, the spec says "rights that the action itself requires". Per-action required rights are not **Default (applies unless the owner objects):** rights come from the M03-01 registry; writes need Admin, reads need Member.
  yet in the action catalog. Should M3 define them, or should this ticket set a default (`actions.policy` for write
  actions, `investigations.run` for read-only)?
- Question: Resolve's "App for GitHub" run-as-approver path (`docs/product/spec/07-governance-identity.md` A1.7) is **Default (applies unless the owner objects):** not built in M04; defer until the M09 write identity exists.
  not built here (M16). Confirm.
