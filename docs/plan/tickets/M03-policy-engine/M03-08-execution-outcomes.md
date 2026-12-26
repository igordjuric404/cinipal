---
id: M03-08
title: Execution outcomes and retry rules
epic: M03
priority: P0
status: done
size: M
depends_on: [M01-02, M02-06, M03-03, M03-04, M03-06, M03-07, M04-07, M05-01]
reqs: [REQ-GOV-062, REQ-GOV-064, REQ-GOV-263, REQ-GOV-063, REQ-DEP-204, REQ-ENG-124]
---

## Goal

After an approved action runs, record exactly one outcome (applied, no_op, not_applied, partially_applied, unknown), record failed external changes too, ask a person to check the target instead of repeating a partial or unknown change, and allow a retry only after a not-applied outcome. Recovery is confirmed on live signals before an incident closes.

## Current state

- `execute` (`connector/app/flow.py:360`) posts to `/admin/fix/<path>`. On a network exception it posts "The fix call did not reach orders-sync" (`self.fail`), which may be wrong if the request was sent. On HTTP error it records only `http_status` (`fix_executed`, line 377).
- `messages.error_message` (line 193) says "No fix was run" in the error path even when the call may have reached orders-sync.
- Verify turn (`agent/prompt-verify.md`) checks the alert metric only. The alert-stopped signal comes from the Grafana resolved webhook in `standin/app.py`, not checked before the incident closes.
- Rollback actions and a staging target do not exist (`verify` is the only follow-up).

## Scope

- Outcome enum `applied`, `no_op`, `not_applied`, `partially_applied`, `unknown` on `approval_requests.outcome` and in `fix_executed` event data (`outcome`, `http_status`, `response_hash`).
- After the M03 policy allows execution using M02-06's current connection and credential inputs, the M03 executor uses M01-02's lease and dispatch record to atomically claim the action ID before sending. Reject stale workers and duplicate claims, including repeated approval clicks. If the worker dies with a dispatch recorded but no durable outcome, record `unknown` and require human reconciliation against the target; never replay the write, even if the worker could have died before sending.
- Mapping: 2xx from orders-sync with the expected change visible on verify = `applied`; 2xx and the change already in place = `no_op`; a 4xx/5xx that the target reports as not changed = `not_applied`; a partial response = `partially_applied`; timeout, connection reset after the request was sent, or unparsable response = `unknown`. The mapping function is pure and tested.
- Failure recording: a failed call writes `fix_executed` (or `action_failed`) with the outcome; "No fix was run" text is used only when outcome is `not_applied` and the call never left the connector.
- After `partially_applied` or `unknown`: post a card asking a person to check the target. No automatic retry, and the buttons for that request are replaced by "Check the target, then file a new request" (GOV-064).
- Retry (GOV-063): a new request to repeat the action is allowed only when the previous outcome is `not_applied`, enforced in `policy.check` for stage `request`. After `unknown` or `partially_applied`, reconcile against the target before considering a newly evaluated proposal; never resend the original dispatch.
- Remediation order (DEP-204): the agent's fix list gets a rollback-first rule for deploy-type actions; the schema field `fix.rollback_first` is documented here. Staging target is out of scope (see Notes).
- Recovery confirmation (ENG-124): the verify turn must also query the stopped-alert signal (the Grafana alert state) before the incident is closed. The `recovered` flag in `recovery_message` requires both checks.

## Acceptance criteria

- [ ] Every executed write ends with exactly one outcome from the five values (GOV-062). A test covers each mapping case.
- [ ] A failed external change is recorded with its outcome even when the HTTP call fails (GOV-263).
- [ ] A connection error after the request was sent is recorded as `unknown`, not `not_applied`, and the message does not say "No fix was run" (GOV-064).
- [ ] After `partially_applied` or `unknown`, the connector posts the "check the target" message and no retry button is offered (GOV-064).
- [ ] A retry is accepted only when the previous outcome is `not_applied` (GOV-063); a test refuses retry after `unknown`.
- [ ] Rollback-first: a deploy-type action is proposed with rollback before fix when a rollback exists in the registry; a test covers the ordering. Staging is not required in this ticket (DEP-204).
- [ ] An incident is not closed as recovered until both the verify turn's metric check and the alert-stopped check pass (ENG-124).
- [ ] Before any real write ships, demonstrate on the local demo: a pending approval survives restart, duplicate clicks dispatch at most once, a permission revoked after approval prevents dispatch, and a crash after the target accepts the fix but before Postgres records success yields `unknown` on restart, with one target write and no replay. Reconciliation is required before proposing another change for that action.
- [ ] The existing `fix_result_message` and `recovery_message` still render.

## Tests

- Unit, `tests/test_outcomes.py` (new): outcome mapping for every HTTP and exception case (fake `urllib`), retry gating, rollback-first ordering, the "check the target" message.
- Unit: `tests/test_messages.py` extended for the error text.
- Live: `e2e/strict_check.py` and `e2e/happy_path.py` (locked) must still see `fix_executed` and `recovery_posted`. Keep event names.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-062 | After an approved action finishes, the system shall record one outcome value of applied, no_op, not_applied, partially_applied or unknown. | R |
| REQ-GOV-064 | After a partial or unknown outcome, the system shall ask a person to check the target system and shall not repeat the change. | R |
| REQ-GOV-263 | A Resolve action that changes an external system shall be recorded with its outcome even when it fails. | R |
| REQ-GOV-063 | The system shall retry an action only when its previous outcome was not applied. | R |
| REQ-DEP-204 | Traversal shall order remediation as rollback before any fix, and test fixes in staging before production. | T |
| REQ-ENG-124 | The system shall confirm recovery against live signals, and verify that the alerts the incident raised have stopped, before closing an incident. | R,T |

## Notes

- Cross-epic: DEP-204 has a staging half that needs a staging target. That half belongs to M17 (deployment hardening) and is out of scope here; this ticket covers the rollback-first ordering only.
- Cross-epic: ENG-124 touches the verify turn, which is investigation (M07). This ticket adds the alert-stopped check in code; the prompt change is coordinated with M07.
- Risk: `execute` currently treats a non-2xx as failure and does not call `fail` after sending. Changing the error path changes the order of Slack messages. Check `e2e/` expectations before changing text.
- D18 blocks retry of the uncertain action, not further read-only investigation.
