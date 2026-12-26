---
id: M12-01
title: Action audit record and Action History fields
epic: M12
priority: P0
status: done
size: M
depends_on: [M01-05, M04-02, M06-01]
reqs: [REQ-WF-092, REQ-ADM-013, REQ-ADM-018, REQ-API-043, REQ-WF-094, REQ-WF-095]
---

## Goal

Every action (request, approval, rejection, execution, failure, unknown) is stored with its requester, approver, policy, outcome, origin and originating alert, so an admin can see the full chain of a fix. A timeout is shown as Unknown and never retried.

## Current state

- `connector/app/flow.py` `events.add` writes `fix_proposed`, `fix_approved` (with `user_id`), `fix_denied`, `fix_executed` (with `http_status`) and `proposal_id`. No requester, policy-applied or alert field.
- `connector/app/eventlog.py` appends JSON lines with `ts`, `incident_id`, `type`, `data`. No `actor`, `outcome` or `origin` field. Event ids come from M01-05.
- `connector/app/flow.py` `execute()` (about line 360) uses a 30 s timeout and does not retry, but every exception is reported as "did not reach orders-sync". There is no Unknown status.
- No tool permission settings exist, so there is no `tool_permissions_updated` event to write (M03 creates the settings).
- `demo/app/main.py` `GET /admin/audit` lists orders-sync fix calls only.

## Scope

- Add audit fields to the `audit_events` table created in M06-01 (this ticket adds fields, not the table): `requester_id`, `approver_id`, `policy_applied` (rule id or `none`), `origin` (`slack`, `web`, `api`, `mcp`), `alert_id`, `investigation_id`, `proposal_id`, `actor`, `action_id`, `tool`, `permission`, `credential_used`, `outcome`, all with `org_id NOT NULL`. Do not store tool payloads, results or secrets (M06 rule).
- Write one audit row per state change: `requested`, `approved`, `rejected`, `executed`, `failed`, `unknown`. The writers are in `flow.py` (`fix_proposed`, `on_click`, `execute`).
- In `execute()`, split the failure branches: a timeout or a dropped response after the request was sent sets outcome `unknown`, and the message asks a person to check orders-sync. A connection refused before sending sets outcome `failed`. Neither branch retries.
- Add a `tool_permissions_updated` event helper that takes actor and a list of `{field, from, to}` pairs, one per changed value. M03 calls it when permissions change.
- Action History read model: one row per `proposal_id` with its status and the audit rows linked by that id. Admin-only access is enforced by M12-02. The web view is built in M12-13.

## Acceptance criteria

- [ ] Each action writes audit rows that carry requester, approver, policy applied, outcome and originating alert or investigation (REQ-WF-092).
- [ ] Each action request, approval, rejection, result and origin is recorded, and origin is one of `slack`, `web`, `api`, `mcp` (REQ-ADM-013).
- [ ] Changing a tool permission writes one `tool_permissions_updated` event with the actor and one from/to pair per changed field; a test changing two fields gets two pairs (REQ-ADM-018).
- [ ] Every audit event carries `event_id`, `time`, `category`, `activity_type`, `actor`; action events also carry `action_id`, `tool`, `permission`, `credential_used`, `outcome` (REQ-API-043).
- [ ] Action History returns each `proposal_id` with its linked audit events, and only admins can read it (REQ-WF-094).
- [ ] A timeout after the request was sent records `unknown`, shows the check-with-a-person message, and makes exactly one HTTP call; a connection refused records `failed`. Neither is retried (REQ-WF-095).
- [ ] The locked e2e checks still pass: existing `fix_*` event types and fields are kept, new fields are additive (CLAUDE.md, `e2e/`).

## Tests

- Unit (`tests/`): audit-row builder for each state change; the outcome mapping for `socket.timeout`, `ConnectionRefusedError` and HTTP 2xx/5xx with `urllib` mocked; `urlopen` called once on timeout.
- Unit: the `tool_permissions_updated` helper emits one pair per changed field and none for unchanged fields.
- Unit: Action History grouping by `proposal_id` with an in-memory repository.
- Live (unlocked, in `scripts/`): after `make incident`, approve a fix in the test Slack workspace and check that the audit rows and Action History show the requester and approver. Run with `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/action_record_check.py`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WF-092 | Every action is recorded with requester, approver, policy applied, outcome, and originating alert or investigation. | R,T |
| REQ-ADM-013 | Resolve shall record each action request, approval or rejection, result and origin in Action History. | R |
| REQ-ADM-018 | Resolve tool-permission changes shall be recorded as `tool_permissions_updated` events, including the actor and each from and to value. | R |
| REQ-API-043 | Resolve audit events shall carry `event_id`, `time`, `category`, `activity_type`, `actor`, and for actions `action_id`, `tool`, `permission`, `credential_used` and `outcome`. | R |
| REQ-WF-094 | Resolve Action History is visible to admins only and links each proposal ID to its audit events. | R |
| REQ-WF-095 | An action whose outcome is unknown after a timeout is marked Unknown and a person is asked to check; it is not retried. | R |

## Notes

- Overlap with M01-05: that ticket owns the event id and the split between event store and history (VIS-045, 048, 050, 051). This ticket depends on it and adds the remaining fields. API-043 needs `event_id` from M01-05.
- Overlap with M06: M06 owns the append-only audit store, redaction and the audit query API. The requirement lines in this ticket were assigned to M12 by the master map, so they are built here and M06 reviews the schema.
- `policy_applied` can only be filled with a real rule id once M03 ships. Until then write `none` with a reason.
- Waits on decision D18 ([DECISIONS.md](../../DECISIONS.md)): For a timeout where orders-sync may have applied the change, is `unknown` enough, or should the action also block the same target until a person clears it? The spec says only Unknown and ask a person.
- Waits on decision D18 ([DECISIONS.md](../../DECISIONS.md)): Does a connection refused count as `failed` (not sent) under the spec? This ticket assumes yes.
- Dependency: M01-05 and M04-02 are P1 and this ticket is P0. Both stay because M01-05 owns the audit_events table this ticket extends, and M04-02 owns the user and role ids that requester and approver use.
- Soft link: M03-02 (rule id for policy_applied); until then write `none`, as above.
- Dependency: M06-01 creates the `audit_events` table this ticket extends; rows hold no payloads.
