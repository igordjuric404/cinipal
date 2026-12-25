---
id: M03
title: Policy engine and approval lifecycle
phase: 1
priority: P0
status: todo
depends_on: [M01, M02]
---

## Goal

Every tool call that changes an external system is classified, checked against a policy (Blocked, Needs approval, Always allow), filed as a durable approval request that carries the exact change and reason, re-checked at approval and again just before it runs, and recorded in an action history with one outcome value. A tool that the system does not recognise is blocked.

## Why

Gap areas: GOV E1 (tool registry and permissions), GOV E2 (approval lifecycle), DEP E1 (action policy and history), UI E2 (approval surfaces), WF E2 (write mitigation and policy), ENG E6 (approval and action records), VIS E6 (actions view). See `docs/product/gaps/07-governance-identity-gaps.md`, `06-interfaces-apis-gaps.md`, `02-deployment-data-security-gaps.md`, `04-workflows-gaps.md`, `03-investigation-engine-gaps.md`, `08-visibility-commercial-gaps.md`.

Today the only write path is the six fixed `FIX_ACTIONS` in `connector/app/messages.py:19`. Each one needs an Approve click. There is no permission value, no policy table, no permission check, and no expiry. Proposals live in the in-memory dict `self.proposals` (`connector/app/flow.py:54`) and are lost on restart. The outcome recorded after a fix is only an HTTP status (`connector/app/flow.py:377`).

## Child tickets

| Id | Title | Priority | Size | Depends on | Reqs | Build order |
|---|---|---|---|---|---|---|
| M03-01 | Tool registry and read/write classification | P0 | M | [M02-01] | 5 | 1 |
| M03-02 | Policy table and effective permission | P0 | M | M03-01 | 11 | 2 |
| M03-03 | Enforce permissions in code before request, approval and run | P0 | M | M03-01, M03-02, M02-03, M04-02, M04-06 | 12 | 3 |
| M03-04 | Connection write access and write credential isolation | P0 | M | [M02-02, M02-03, M03-02] | 5 | 4 |
| M03-05 | Durable approval request record | P0 | M | [M01-01, M03-01] | 4 | 5 |
| M03-06 | Approval surfaces: Slack card, web app, Teams hook | P0 | M | [M03-05, M04-01] | 4 | 6 |
| M03-07 | Approval expiry and action states | P0 | M | M03-05 | 9 | 7 |
| M03-08 | Execution outcomes and retry rules | P0 | M | M01-02, M02-06, M03-03, M03-04, M03-06, M03-07, M04-07, M05-01 | 6 | 8 |
| M03-09 | Action history records | P0 | M | [M01-01, M03-08, M06-01] | 6 | 9 |
| M03-10 | Admin permission controls | P0 | M | [M03-01, M03-02, M03-03, M04-01] | 5 | 10 |
| M03-11 | Approver rules | P1 | M | [M03-03, M04-02, M04-06] | 9 | 11 |
| M03-12 | Requester identity | P1 | S | [M03-09, M04-02, M04-03, M04-06] | 2 | 12 |
| M03-13 | Audit retention, admin visibility, integration events | P1 | S | [M03-09, M04-02, M06-07, M02-03] | 3 | 13 |
| M03-14 | Action history query API and actions view | P1 | M | [M03-09, M04-01, M04-02] | 4 | 14 |
| M03-15 | GitHub write identity | P1 | M | [M03-04, M04-01, M04-02] | 4 | 15 |

Total: 89 requirements (39 P0, 50 P1), each in exactly one child ticket.

## Exit criteria

- [ ] Every write tool has a registry entry, an org-wide policy value and an effective permission (task, else org).
- [ ] An unregistered tool is blocked and never requested; a blocked tool produces no events and is not shown to the agent.
- [ ] Permission is checked in code at request, at approval and immediately before execution; the prompt is not a control.
- [ ] Each approval-needing action is a durable row with the exact change, reason, evidence and expiry; it survives a connector restart.
- [ ] Pending approvals expire after one hour and expired actions never run.
- [ ] Every executed write records one outcome (applied, no_op, not_applied, partially_applied, unknown) and failures are recorded too.
- [ ] Approvers must be people with rights; bots cannot approve; Slack approval needs a confirmed account or falls back to a web link.
- [ ] Action history shows request, decision, approver, requester, permission, identity and outcome, with ids shared with the audit log.
- [ ] `make test` and `make lint` pass; the locked e2e suite (`make e2e-strict`) stays green with no change to `e2e/`.

## Out of scope

- All 93 items are P0 or P1, so nothing in this epic is P2 or P3.
- PagerDuty and Opsgenie action adapters (M08 paging adapters). Only the approval rule for PagerDuty actions is here (M03-11).
- Microsoft Teams adapter (M18). This epic keeps the approval model channel-neutral and lists Teams as a follow-up.
- GitHub connector and its write tools (M09). Only the approver-identity rules are here (M03-15).
- Autonomy per category, run as approver for self-healing, and fix as draft PR (M16).
- SIEM / OCSF export and retention controls (M20).
- Enterprise features (owner decision 2026-12-15): team-level policy scope, service-account requesters and approvers, per-connection approver access, and the service-account rule for PagerDuty actions. Not built.

## Risks and open questions

- Question: Should the six existing fix actions keep Needs approval as their default on upgrade? Proposed yes, so today's behaviour does not change. **Default (applies unless the owner objects):** yes, so behaviour does not change.
- Waits on decision D14 ([DECISIONS.md](../../DECISIONS.md)): Task scope needs task ids from M04. Is org-level only acceptable for the first release of M03? Team scope is not built (no enterprise features).
- Risk: `connector/app/flow.py` is the only approval path. Every change there must keep the locked `e2e/` scripts green. Their tests cannot be edited, and any change to them needs a new lock and a reason (see `CLAUDE.md`).
- Risk: "proposals survive a restart" depends on M01 (Postgres). Until M01 lands, expiry and outcome work can only be tested in memory.
- Risk: the agent CLI allowlist (`agent/bin/cinipal-agent`) and the policy table are two sources of truth for reads. Pick one owner for read permissions (M03-01 proposes the registry).
