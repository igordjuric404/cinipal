---
id: M03-09
title: Action history records
epic: M03
priority: P0
status: todo
size: M
depends_on: [M01-01, M03-08, M06-01]
reqs: [REQ-DEP-150, REQ-DEP-187, REQ-INT-052, REQ-GOV-075, REQ-ENG-127, REQ-INT-286]
---

## Goal

Record each action in one Action History: the request, the decision, the approver, the requester, the permission and identity used, the proposing agent, the reasoning and evidence, and the outcome. The `action_id` in the history equals the `action_id` of the matching audit event.

## Current state

- Events in `connector/app/eventlog.py` (`events.jsonl`, `EventLog.add`): `fix_proposed` (flow.py line 230), `fix_approved` with `user_id`, `user_name`, `proposal_id`, `click_source` (line 341), `fix_denied` (line 339), `fix_executed` with `action`, `target`, `params`, `http_status`, `proposal_id` (line 377).
- The approver is a raw Slack id. The requester is the agent turn, not a person. The proposing agent and session are not on the action (GOV-075 gap).
- `GET :8070/events` (`connector/app/main.py:125`) returns the full list, unauthenticated.
- The demo keeps its own `/admin/audit` list (`demo/app/faults.py:583`, `demo/app/main.py:169`) and records the same proposal id.

## Scope

- Postgres table `action_history` (M01), or a view over `approval_requests` and an `audit_events` table (owned by M06). Columns: `org_id`, `action_id` (= proposal id), `requested_by_person` (nullable), `requested_by_agent` (turn id, session id, agent name), `approver` (Slack user id resolved to a `users` row when M04 exists), `decision`, `permission_applied`, `identity` (`shared` | `user`), `outcome`, `reasoning`, `evidence_refs`, `source` (incident, channel, alert), `created_at`, `decided_at`, `executed_at`.
- Write the history row and the audit event in one transaction (M06 provides the audit writer). Both carry the same `action_id` (INT-286).
- `fix_approved` and `fix_executed` keep their names and carry `approver` and `proposing_agent`, so the locked tests keep passing.
- Every requested action is recorded: requested, decided (approved, rejected, expired, dismissed) and ended (executed, failed, blocked). No action is recorded only in memory.
- Requester person for Slack-triggered mentions and approvals: recorded when known (INT-052 and DEP-187 need the requester for each approved write; for an auto-triggered investigation the requester is the agent turn, recorded in `requested_by_agent`).

## Acceptance criteria

- [ ] Each requested action has one history row with request, decision, approver, result (DEP-150). A test runs approve, reject, expire and dismiss, and each leaves exactly one row.
- [ ] Each approved write has a `requester` and an `approver` (DEP-187).
- [ ] Each row has `permission_applied` and `identity` (`shared` or `user`) and `outcome`, matching INT-052.
- [ ] An approved action records the approver and the proposing agent together (GOV-075): `approver` and `proposing_agent` appear on the same row and the same event.
- [ ] Each action records reasoning (the root-cause text) and evidence references (ENG-127).
- [ ] `action_id` in `action_history` equals `action_id` in the matching audit event for every row (INT-286). A test joins the two.
- [ ] The existing event names `fix_approved`, `fix_executed` and `fix_denied` still appear in `events.jsonl`, so `e2e/` still reads them.
- [ ] Every row has `org_id`.

## Tests

- Unit, `tests/test_action_history.py` (new): one row per action across the four decisions, requester and approver present, `action_id` join, identity field values.
- Unit: `tests/test_eventlog.py` or the existing eventlog tests, extended for the new fields.
- Live: `e2e/strict_check.py` (locked) reads the events; run it to confirm names and order.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-150 | Resolve shall record every requested action in Action History with the request, decision, approver and result. | R |
| REQ-DEP-187 | Resolve shall record the requester and the approver for each approved write. | R |
| REQ-INT-052 | Resolve shall record for each action the requester, the approver, the permission applied, the identity used (`shared` or `user`) and the outcome in Action History. | R |
| REQ-GOV-075 | An approved Resolve action shall record the approver and the proposing agent together. | R |
| REQ-ENG-127 | The system shall keep an audit trail of every action with its reasoning, evidence and requester. | R,T |
| REQ-INT-286 | A Resolve Action History proposal ID shall equal the `action_id` in the matching audit event. | R |

## Notes

- Depends on M06 (audit writer, append-only events, redaction before storage). If M06 is not ready, write the audit event to `events.jsonl` with the same fields and move it later; the id contract must not change.
- Cross-epic: "reasoning" text must be redacted before it is stored (M06). Do not store raw tool payloads.
- Cross-epic: the requester identity for chat and API starts is M03-12.
- Risk: the demo's `/admin/audit` list (in `demo/`) keeps its own id. Making it equal to `action_id` is part of INT-286; coordinate with the demo change in M03-13 or leave the demo as a separate source.
