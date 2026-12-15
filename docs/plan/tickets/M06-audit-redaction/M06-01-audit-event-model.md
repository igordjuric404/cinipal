---
id: M06-01
title: Audit event model and append-only store
epic: M06
priority: P0
status: todo
size: M
depends_on: []
reqs: [REQ-GOV-078, REQ-GOV-080]
---

## Goal

Define one audit event schema and an append-only writer that replaces the unpruned `events.jsonl` as the record of actions, with the identity fields the spec requires and `proposal_id` equal to `action_id`.

## Current state

- `connector/app/eventlog.py`: `EventLog.add(incident_id, type_, data)` writes `{ts, incident_id, type, data}` per line to `/data/events.jsonl`. No `event_id`, no `org_id`, no action fields.
- Action events carry `proposal_id` (format `prop-<12 hex>`, created in `connector/app/flow.py` around line 216) plus `action`, `target`, `params`, `user_id`. No `permission`, `team_id`, `credential_used`, `outcome` or `integration_key`.
- `connector/app/flow.py`, `connector/app/runbook.py` and `connector/app/judge.py` call `events.add` with free-form `data` dicts.

## Scope

- Module `connector/app/audit.py` (moves to the control plane package when M01 lands): `AuditEvent` dataclass with `event_id` (UUID, generated on write), `org_id`, `time` (UTC), `category`, `activity_type`, `actor_type` (`user`, `agent`, `system`), `actor_id`, `actor_surface` (`slack`, `web`, `api`), `action_id`, `tool`, `integration_key`, `permission`, `source_kind`, `source_id` (`chat`, `issue`, `alert`), `team_id`, `task_id`, `credential_used`, `outcome` (`applied`, `no_op`, `not_applied`, `partially_applied`, `unknown`), `incident_id`, `payload` (JSON, filtered by M06-02).
- `action_id` is set to `proposal_id` for every action event. Keep the `prop-` format for now (see Notes).
- Postgres table `audit_events` (when M01 provides Postgres): columns as above plus `payload jsonb`; primary key `event_id`; index on `(org_id, time)`, `(org_id, action_id)`, `(org_id, category, activity_type)`. Row-level rule: the app role has INSERT and SELECT only.
- Writer keeps the `add(incident_id, type_, data)` signature so `flow.py`, `runbook.py` and `judge.py` do not change; a mapping table turns each old type into `category` and `activity_type`.
- Import of the existing `events.jsonl` on first start: each old line gets a UUID5 from `(ts, incident_id, type, line number)`, so a re-import creates no duplicates.

## Acceptance criteria

- [ ] Every new audit row has a UUID `event_id`, `org_id`, `time` in UTC, `category` and `activity_type`.
- [ ] `action_id` equals `proposal_id` on every action event (`fix_proposed`, `fix_approved`, `fix_denied`, `fix_executed`, `fix_click_after_end`, `proposal_after_end`).
- [ ] The writer refuses UPDATE and DELETE on audit rows (test: the app role gets a permission error).
- [ ] Importing the same `events.jsonl` twice yields the same row count.
- [ ] `EventLog.add` keeps its signature; the callers in `flow.py`, `runbook.py` and `judge.py` need no change.
- [ ] Old event type names remain readable for the locked tests (`fix_proposed`, `fix_approved`, `fix_executed`, `root_cause_posted`, `agent_started`).

## Tests

- Unit tests in `tests/test_audit_event.py` (new, unlocked): event shape, UUID generation, type mapping, import idempotence on a fixture file. No network.
- Existing `tests/test_consistency.py` must still pass.
- `make test` and `make lint`.
- Locked e2e: `make e2e-demo` (no Slack, no model) to confirm the event flow still runs. No locked file is edited.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-078 | Each action event shall carry `action_id`, tool, integration identity, permission at request time, source kind and id, team, Task, credential used and outcome. | R |
| REQ-GOV-080 | Action History shall be searchable by Proposal ID, and Proposal ID shall equal `action_id`. | R |

## Notes

- Waits on decision D5 ([DECISIONS.md](../../DECISIONS.md)): keep `prop-<hex>` as the `action_id`, or move proposals to a UUID? The gap file (02, Top gap 1) suggests a UUID `proposal_id`. Changing it touches the locked e2e reads of `fix_proposed`, so it needs an owner decision.
- Cross-epic: the Postgres table itself is M01. M06-01 is blocked on M01 for the real table; the JSONL writer can ship first behind the same interface.
- Soft link: M01-01 (the Postgres `audit_events` table); until then the JSONL writer ships behind the same interface, as the Notes above allow.
