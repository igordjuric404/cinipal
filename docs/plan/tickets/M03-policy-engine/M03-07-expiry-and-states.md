---
id: M03-07
title: Approval expiry and action states
epic: M03
priority: P0
status: todo
size: M
depends_on: [M03-05]
reqs: [REQ-GOV-048, REQ-GOV-049, REQ-ADM-014, REQ-ADM-021, REQ-ENG-118, REQ-INT-063, REQ-WF-086, REQ-GOV-289, REQ-VIS-043]
---

## Goal

Give every action one durable state from a fixed vocabulary (Needs approval, Running, Executed, Failed, Blocked, Dismissed, Expired, plus the outcome-related states the spec requires), expire an unanswered approval one hour after it is requested, and make an expired action impossible to run until it is proposed again.

## Current state

- Proposal states in memory only: `pending`, `approved`, `denied`, `executed`, `ended` (`flow.py`, `on_click` line 304, `execute`). No expiry; they last until the incident ends or the connector restarts.
- `fix_denied` event with status "denied" (line 339), not "dismissed".
- No `action_expired` event exists.
- The actions view (VIS-043) does not exist; states must be derived from events.

## Scope

- Add `state` and `expires_at` on `approval_requests` (from M03-05). Vocabulary, one enum in `connector/app/actions.py` (new): `needs_approval`, `running`, `executed`, `failed`, `blocked`, `dismissed`, `expired`, `rejected` (the reject case the card shows), `not_applied`/`applied` come from M03-08.
- Transitions are a single function `transition(request, to, actor, reason)` that checks the allowed edges and writes the event in the same transaction.
- Expiry: `expires_at = requested_at + 1 hour` (GOV-048, ADM-021, ENG-118, INT-063, WF-086). A scheduled job from M01 (job queue) moves `needs_approval` to `expired` and records `action_expired` (ADM-014). A click after expiry is refused with a reply.
- Expired action: `execute` never runs it. To run it, a new request is filed, which re-runs the M03-03 checks and gets a new `expires_at` (ADM-021, WF-086, GOV-049).
- Dismissed: a person dismisses a request from the card or web app. Records `dismissed` with the person (GOV-289). Distinct from reject.
- `action_expired` is the event name that ADM-014 requires.
- Card text per state: the Slack card is updated to show the state, buttons are removed on any terminal state.

## Acceptance criteria

- [ ] A request not answered within one hour is `expired` with `action_expired` recorded, and it does not run (GOV-048, GOV-049, ADM-014).
- [ ] An Approve click after expiry is refused and nothing runs (GOV-049).
- [ ] An expired request is proposed again through a new request row before it can run (ADM-021, WF-086, ENG-118).
- [ ] Unapproved Ask-first requests are proposed for approval and expire after one hour (INT-063).
- [ ] A person can dismiss a request; its state becomes `dismissed`, not `rejected` or `denied` (GOV-289).
- [ ] The state enum contains exactly the values from VIS-043 for the actions view: Needs approval, Running, Executed, Failed, Blocked, Dismissed, Expired (a test lists the enum).
- [ ] Illegal transitions are refused (e.g. `expired` to `running`) and logged.
- [ ] Restart: a request whose hour passed while the connector was down is expired on start, not on the next click.

## Tests

- Unit, `tests/test_action_states.py` (new): the transition table, expiry with a fake clock (one hour boundary, one second before and after), dismiss versus reject, illegal transitions, restart expiry.
- Unit: the state enum equals the VIS-043 list.
- No network. Use a fake clock; do not sleep for an hour.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-048 | A pending Traversal approval shall expire one hour after it is requested. | T |
| REQ-GOV-049 | An expired action shall not run, and the system shall record it as expired. | R,T |
| REQ-ADM-014 | Resolve shall expire a pending action approval that gets no answer and record `action_expired` without running the action. | R |
| REQ-ADM-021 | Traversal approval requests shall expire after one hour, and an expired action shall be proposed again before it can run. | T |
| REQ-ENG-118 | The system shall expire an action-approval request after one hour and require the proposal to be made again. | T |
| REQ-INT-063 | Traversal shall propose an action for approval when the policy is Ask first, and shall expire an unapproved request after one hour. | T |
| REQ-WF-086 | An approval request expires after one hour, and an expired action must be proposed again. | T |
| REQ-GOV-289 | Traversal shall let an action be dismissed by a person, which records the status as Dismissed. | T |
| REQ-VIS-043 | The actions activity view shall show status values Needs approval, Running, Executed, Failed, Blocked, Dismissed and Expired. | T |

## Notes

- Several requirements repeat the same one-hour rule for Resolve and Traversal. One constant `APPROVAL_TTL = 3600` in `connector/app/actions.py` covers all of them; do not make it a setting in this epic.
- The actions view itself is M03-14. This ticket defines the state values it shows.
- Risk: with the expiry job, a judge incident that ends (`judge.py`) must also expire its pending requests. The existing `on_judge_end` (`flow.py` line 282) does that today for the in-memory dict; keep the behaviour.
- Question: Should a dismissed request still be re-proposable by the agent in the same incident? Proposed: yes, as a new request. **Default (applies unless the owner objects):** yes, as a new request.
