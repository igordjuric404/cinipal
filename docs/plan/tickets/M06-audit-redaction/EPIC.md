---
id: M06
title: Audit log and redaction before storage
phase: 1
priority: P0
status: todo
depends_on: [M01]
---

## Goal

Replace the unpruned, unredacted `events.jsonl` with an append-only audit store that records who did what (actions, approvals, outcomes, permission and identity changes, Worker reasoning and evidence), strips tokens and PII before anything is written, keeps 30 days, and serves a paged, admin-only audit API.

## Why

Gap areas: `docs/product/gaps/07-governance-identity-gaps.md` (Action History, audit API, Top gap 7 and Top gap 9) and `docs/product/gaps/02-deployment-data-security-gaps.md` (E4 "Audit log, retention and telemetry"; Top gap 7 "Audit log with retention and paged API"; Top gap 1 "Postgres state layer", which owns the `audit_events` table).

Today: `connector/app/eventlog.py` appends every event to `/data/events.jsonl` with no id, no pruning and no redaction of the stored payloads. `connector/app/main.py` serves `GET :8070/events?channel=` with no auth, no range, no paging, oldest first.

## Child tickets

| id | title | priority | size | depends_on | req count | build order |
|---|---|---|---|---|---|---|
| M06-01 | Audit event model and append-only store | P0 | M | [] | 2 | 1 |
| M06-02 | Redaction and storage allow-list before write | P0 | M | M06-01 | 5 | 2 |
| M06-03 | Action lifecycle and permission-change events | P0 | M | [M06-01, M03-08, M03-10] | 2 | 3 |
| M06-04 | Reasoning and evidence trail per Worker action | P0 | M | [M06-01, M06-02, M02-05] | 2 | 4 |
| M06-05 | Outbound integration call audit | P1 | S | [M06-01, M06-02] | 1 | 5 |
| M06-06 | Sign-in, role and API events | P1 | S | [M06-01, M06-02, M04-04] | 1 | 6 |
| M06-07 | 30-day retention | P1 | S | M06-01 | 1 | 7 |
| M06-08 | Audit query API (filters, window, paging) | P1 | M | M06-01, M06-03 | 6 | 8 |
| M06-09 | Admin-only access for audit reads | P1 | S | [M06-08, M04-04] | 1 | 9 |

Total: 21 requirements (P0: 4, P1: 17), each in exactly one child ticket.

## Exit criteria

- [ ] Every event in the audit store has an `event_id` (UUID), `org_id`, `action_id` where it is about an action, and the actor and outcome fields the spec lists.
- [ ] No stored audit record contains a token, a header auth value, a PII match, a tool request payload, a tool response, or an action reason as free text (test: a seeded fixture with each kind of secret produces none in the store).
- [ ] Action lifecycle is recorded: request, approve, reject, expiry, execution start, result, failure, and permission saves with from/to values.
- [ ] Worker reasoning and each evidence query (cinipal-logs, cinipal-metrics) are recorded per turn, referenced from the audit record.
- [ ] Outbound integration calls are recorded with method, URL without query, body size and hash, status and outcome.
- [ ] Audit API: admin-only, default 24 h window, 7-day maximum (HTTP 400 beyond), newest first, `limit` 1 to 1000, `end_before` cursor, filters by `action_id`, `category`, `activity_type`.
- [ ] Records older than 30 days are removed by a retention job; the app role cannot update or delete audit rows.
- [ ] `make test` and `make lint` pass; the locked e2e scripts (`happy_path`, `strict_check`, `scenarios_check`) still find the event types and fields they read (`fix_proposed`, `fix_approved`, `fix_executed`, `root_cause_posted`, `agent_started`, `session_id`, `api_key_source`).

## Out of scope

- Integration access logs exported through the Satellite or gateway, OTLP and `audit: true` routing (REQ-DEP-127, REQ-DEP-128, P2): M17 and M20.
- SIEM and OCSF export and a longer retention option (P3): M20.
- Usage metering itself (counts, limits, cost): M12. M06 only sets the rule that telemetry holds counts and IDs (REQ-DEP-138 in M06-02).
- Action History page UI and role-gated navigation: M04. M06 provides the data and the API gate.
- Enterprise features (owner decision 2026-12-15): team and group audit events, the team_id filter, the 100-per-minute audit rate limit and the external audit API consumer contract (REQ-GOV-090, 093, 102, DEP-126).
- Hypothesis objects and parallel sub-agent trails (the full reasoning model): M07. M06-04 stores what the agent returns today, in structured form.

## Risks and open questions

- Conflict: REQ-GOV-097 says audit records exclude tool requests, tool results and the reason; REQ-DEP-205 and REQ-GOV-108 require reasoning and evidence. M06-04 resolves this by keeping reasoning in a separate trail that the audit record only references. Owner decision needed (see M06-04 notes).
- Conflict: REQ-DEP-065 asks for the request body of outbound calls; REQ-GOV-097 excludes payloads. M06-05 stores body size and hash only. Owner decision needed.
- Existing locked e2e tests read `GET :8070/events?channel=` and the current event types. The legacy endpoint and types must keep working; new types and fields are additive (M06-08 and M06-09 notes).
- Soft dependencies beyond M01: M02 (tool server evidence ledger, outbound client), M03 (permission store and expiry), M04 (sign-in, roles). The epic lists only M01, as in the master table; the child tickets name the rest.
- Historic `events.jsonl` holds unredacted agent results and parameters. Whether to scrub or drop the old file on migration is open (M06-02 notes).
