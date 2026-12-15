---
id: M01-05
title: Audit events with event and proposal ids, split from history
epic: M01
priority: P1
status: todo
size: M
depends_on: [M01-01, M06-01]
reqs: [REQ-VIS-045, REQ-VIS-048, REQ-VIS-050, REQ-VIS-051]
---

## Goal

Give every audit event a unique event id and the same proposal id that action history shows, and store audit rows separately from history, so that audit rows never hold tool content, tool results, reasons or request-header secrets.

## Current state

- `connector/app/eventlog.py` `add()` writes `ts`, `incident_id`, `type`, `data`. No event id.
- The proposal id `prop-<hex>` (`flow.py` about line 216) keys the events `fix_proposed`, `fix_approved`, `fix_executed` and is sent as the `X-Proposal-Id` header (`flow.py` about line 366). There is no separate audit stream.
- `connector/app/messages.py` `redact()` (about line 37) is applied to error and preflight events (`flow.py` about lines 91 and 551). No audit-specific rule and no test for header tokens.
- The one `events.jsonl` mixes content: `root_cause_posted` holds the whole agent `result` (`flow.py` about line 214), and `fix_proposed` holds the reason and parameters (`flow.py` about line 230).

## Scope

- `events` (M01-01) gets `id uuid default gen_random_uuid()`; `EventLog.add()` returns it and `GET :8070/events` includes it.
- Audit rows are written into `audit_events` created in M06-01; this ticket does not define the table. It sets `id`, `proposal_id` (same string as `proposals.id`), `investigation_id`, `actor`, `action`, `outcome`, `target` and `dedupe_key` on each row, and never writes `params`, `result`, `reason` or header values.
- Table `action_history(id, org_id, proposal_id, investigation_id, content jsonb, reason text, result jsonb, created_at)` holds the content that audit must not contain (per REQ-VIS-051). Written by the executor, read only by admins (REQ-VIS-042, delivered in M04).
- `proposal_id` in `audit_events` is the same string as `proposals.id` (REQ-VIS-045).
- `dedupe_key = event id` so a client can remove duplicates across pages (REQ-VIS-048).
- Redaction before storage for audit rows, in the M06-01 writer (`connector/app/audit.py`; no separate `store/audit.py`), drops `Authorization`, `X-*-Token`, `token` query parameters, and any key listed in `_SECRET_KEYS` (reuse `messages.py`). Unit test feeds headers and URLs with tokens and checks they are absent from the row.
- Write audit events from `flow.py` `execute()`, `on_click()` and `run_incident()` through `audit.record()`. The locked event types stay in `events` for `/events`.

## Acceptance criteria

- [ ] Every row in `audit_events` has a unique `id` and a `dedupe_key`; two events in the same second have different ids.
- [ ] For an approved fix, the `audit_events` rows and the `action_history` row share the `proposal_id` shown on the Slack button.
- [ ] A test inserts an action whose params, result and reason contain a known token; the `audit_events` row contains none of them, and `action_history` holds them.
- [ ] A test calls the audit writer with `Authorization: Bearer <token>` and a URL with `?token=`; the stored row has `[redacted]` or no such field.
- [ ] `GET :8070/events` returns the same fields as before plus `id`.
- [ ] Existing `root_cause_posted` events in `events` keep their content (only the audit copy is stripped).

## Tests

- Unit tests in `tests/`: audit row shape (no forbidden columns, parsed from the migration file), redaction of header and URL tokens, `dedupe_key` uniqueness with a fixed clock.
- New unlocked `scripts/audit_check.py` with real Postgres: approve a fix on a test channel, then query `audit_events` and `action_history` by `proposal_id`.
- Locked e2e stays unchanged. Checks that read `/events` must still pass.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-045 | Audit events for an action shall carry the same identifier as the Proposal ID shown in action history. | R |
| REQ-VIS-048 | Audit log events shall carry an event identifier so that duplicates across pages can be removed. | R |
| REQ-VIS-050 | Audit logs shall never contain authentication secrets or tokens from request headers. | R |
| REQ-VIS-051 | Audit logs shall not contain the content sent to a tool, the tool's result or the reason for the action; those shall stay in action history. | R |

## Notes

- Cross-epic: M06 (audit log API, pagination, retention, admin audit view, redaction of all stored text). M06-01 creates the `audit_events` table and writer; this ticket builds the event ids, the split from history and the first redaction rule that M06 widens.
- Cross-epic: M03 (action history and the policy decision are recorded here as well).
- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): Is `action_history` visible only to admins (REQ-VIS-042) from day one, or does the Slack reply need its content? This ticket assumes no Slack output reads it.
