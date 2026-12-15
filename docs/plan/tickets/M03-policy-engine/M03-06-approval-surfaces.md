---
id: M03-06
title: Approval surfaces: Slack card, web app, Teams hook
epic: M03
priority: P0
status: todo
size: M
depends_on: [M03-05, M04-01]
reqs: [REQ-GEN-004, REQ-INT-300, REQ-GOV-045, REQ-SLK-014]
---

## Goal

Show each pending approval in the Slack card and in the web app, with one Approve and one Reject that both run through the same approval code path. Keep the approval model channel-neutral so that the Teams adapter (M18) only adds a surface.

## Current state

- Approval is in Slack only: `connector/app/messages.py` `fix_proposal_message` (line 248) builds the card with Approve and Deny buttons; `flow.py` `on_click` handles `approve_fix` and `deny_fix` (`approve` flag).
- No web app (M04 not built). No Teams (M18).
- The Slack card shows action, parameter, target and reason. It has no GitHub sign-in (SLK-014).
- Clicking Deny records `fix_denied` with status "denied" (`flow.py` line 339).

## Scope

- Move the approve and reject logic out of `flow.py` into `connector/app/approvals.py` (new) as `approve(request_id, actor, source)` and `reject(request_id, actor, source)`. Slack, the web app and the REST API all call these functions.
- Slack card (`messages.py`): exact change (tool, args, target), reason, Approve and Reject buttons. One click runs the change when the checks pass (INT-300). The Reject button keeps the current "Deny" label and its `deny_fix` action id unless the spec wording is adopted; check `e2e/` for any label it reads before renaming anything.
- Web app approval view (M04): the same card content on the Investigations/Actions page; buttons call the same functions through `POST /api/v1/approvals/{id}/approve` and `/reject` (routes owned by M11; this ticket defines the handler).
- Slack approval identity: the approver is the Slack user id until M03-11 adds the account link check.
- Teams: documented extension point only. A `Surface` interface with `render_card(request)` and `handle_click(source, actor, action)`; Teams implements it in M18.
- GitHub sign-in on Slack approval (SLK-014): deferred to M03-15, where the card opens the browser sign-in for the approver. This ticket only adds the link slot.
- Approval requests shown in each surface before run: the request is visible before any run (GEN-004 wording).

## Acceptance criteria

- [ ] Each approval-needing action is shown in Slack with the exact change, reason, Approve and Reject (INT-300, SLK-014).
- [ ] One click on Approve runs the change once, when the M03-03 checks pass (INT-300).
- [ ] The web app shows the same request and calls the same `approve` and `reject` functions (GOV-045). A test proves Slack and web produce the same `approval_requests` state.
- [ ] Reject records `approval_rejected` and the state moves to `rejected`, not `denied` (the status vocabulary is in M03-07).
- [ ] Teams is not implemented in this ticket, but the surface interface exists and has a test double (GEN-004). The Teams item stays open in M18.
- [ ] A second click on a decided request is ignored with a reply, not a second run (existing behaviour kept).
- [ ] Bot clicks are still ignored.

## Tests

- Unit, `tests/test_approval_surfaces.py` (new): `approve`/`reject` with Slack and web sources, double click, bot click refused, same row updated by both surfaces.
- Unit: `tests/test_messages.py` extended for the card text and buttons.
- Live: `e2e/happy_path.py` (locked) uses the Approve button label. Confirm the label in `e2e/` before any text change.
- No Teams network calls in tests.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GEN-004 | Both products shall require approval for a write action unless its policy is Always allow, and shall show the approval request in the web app, Slack and Teams. | R,T |
| REQ-INT-300 | A Resolve Slack or Teams approval card shall show the exact change and the reason, and one click shall run the change. | R |
| REQ-GOV-045 | The system shall let a person approve or reject a pending action in the web app, in Slack and in Microsoft Teams. | R,T |
| REQ-SLK-014 | Resolve shall post an approval card showing the exact change, with Approve and Reject, and shall open the browser for GitHub sign-in when approval happens from Slack. | R |

## Notes

- Cross-epic: web app (M04) and REST routes (M11). Teams is M18 (UI E8). The GitHub sign-in part of SLK-014 is M03-15.
- This ticket is P0 because of GEN-004 and the "one approval path" rule (Design rule 3). The Teams part of GEN-004 and GOV-045 cannot be closed in M03 and stays open until M18. Question: Should Teams be marked "partial" on the requirement tracker when M03 closes? **Default (applies unless the owner objects):** yes, partial until M18.
- Risk: moving logic out of `flow.py` changes the code that the locked e2e tests exercise. Keep the same events and order.
