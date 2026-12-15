---
id: M12
title: Metering, limits and analytics v1
phase: 2
priority: P0
status: todo
depends_on: [M01, M04]
---

## Goal

Count every investigation and every agent turn in a usage ledger, enforce org and member usage limits before a new investigation starts without stopping running work, keep an audit trail of every action with its requester, approver, policy and outcome, and show the first version of analytics and usage to admins.

## Why

Gap areas: VIS E7 (metering and usage), VIS E8 (caps, limits and rate limits), VIS E10 (analytics, dashboards, exports and API), ENG E9 (usage, metering, spend and billing), GOV E8 (usage metering and credit caps), UI E10 (audit log, metering, limits and analytics). Today the only usage control is the judge button's daily cap (`JUDGE_DAILY_CAP` in `connector/app/judge.py`). Turns drop `total_cost_usd` and `usage` in `agent/bin/cinipal-agent`. There is no usage store, no limit store, no roles, and no analytics. Action events carry a proposal id and user id but not requester, policy or origin (`connector/app/flow.py`). See `docs/product/gaps/03-investigation-engine-gaps.md` (E9), `docs/product/gaps/04-workflows-gaps.md`, `docs/product/gaps/06-interfaces-apis-gaps.md` (E10), `docs/product/gaps/07-governance-identity-gaps.md` (E8) and `docs/product/gaps/08-visibility-commercial-gaps.md` (E7, E8, E10).

## Child tickets

| id | title | priority | size | depends_on | req count | build order |
|---|---|---|---|---|---|---|
| M12-01 | Action audit record and Action History fields | P0 | M | [M01-05, M04-02, M06-01] | 6 | 1 |
| M12-02 | Role gates for admin views, approvals and triggers | P1 | M | [M04-02] | 2 | 2 |
| M12-03 | Usage ledger and per-turn token and cost capture | P1 | M | [M01-01] | 3 | 3 |
| M12-04 | Investigation trigger classes and unit counting | P1 | M | [M01-01, M12-02, M12-03] | 9 | 4 |
| M12-05 | Limit model with scopes, windows and values | P1 | M | [M01-01, M12-03, M12-04] | 11 | 5 |
| M12-06 | Pre-start limit check with fail-open | P1 | M | [M12-05, M12-04] | 7 | 6 |
| M12-07 | Behaviour at the cap for running work and paging | P1 | S | [M12-06] | 5 | 7 |
| M12-08 | Monthly auto cap, Block manual work and cap notifications | P1 | M | [M12-05] | 6 | 8 |
| M12-09 | Triage and deep budgets, per-run spend caps and org concurrency | P1 | M | [M01-01, M08-05, M12-03, M12-05] | 4 | 9 |
| M12-10 | Analytics query layer with origin, starter and sessions list | P1 | M | [M01-01, M12-04] | 4 | 10 |
| M12-11 | Admin analytics page and usage page | P1 | M | [M04-01, M04-02, M12-03, M12-05, M12-10] | 2 | 11 |
| M12-12 | Decision-count answers in chat | P1 | S | [M02-05] | 1 | 12 |
| M12-13 | Activity tab with filters, 90-day range and CSV export | P1 | M | [M04-01, M12-01, M12-02] | 3 | 13 |
| M12-14 | Event log API and Audit Logs API | P1 | M | [M04-03, M12-01, M12-02] | 2 | 14 |

Total: 65 requirements (P0: 1, P1: 64). Every item from `/tmp/cinipal-plan/M12.json` appears in exactly one child ticket.

## Exit criteria

- [ ] Every row in the usage ledger has `org_id`; each turn writes one usage row, including failed and timed-out turns (M12-03).
- [ ] Each new investigation writes exactly one usage unit with one trigger class; follow-ups write none (M12-04).
- [ ] Org and owner limits are checked before every new investigation; a refusal starts no agent turn; a limit read failure runs the investigation (M12-06).
- [ ] Changing a limit never changes usage counters; day and month windows follow the org timezone (M12-05).
- [ ] A running investigation, a follow-up and a read of past investigations are never refused by a limit (M12-07).
- [ ] Admins can cap automated work per month, choose whether manual work is also blocked, and get threshold notifications in one Slack channel (M12-08).
- [ ] Triage and deep budgets, per-run spend pauses and the 15-session org limit are enforced (M12-09).
- [ ] The Action record has requester, approver, policy, outcome, origin and Unknown status; actions are visible to admins and exportable as CSV (M12-01, M12-13).
- [ ] Event and Audit Logs APIs enforce admin-only access, rate limit, range and paging rules (M12-14).
- [ ] Admin analytics and usage pages show the metrics from the query layer, and each number links to its sessions (M12-10, M12-11).
- [ ] Chat answers decision-count questions only when window and team are stated, from the decision store (M12-12).
- [ ] `make test` and `make lint` pass, `shasum -a 256 -c e2e/LOCK.sha256` still passes, and the locked e2e suite stays green.

## Out of scope

- Vendor credit pricing and the credit model (REQ-VIS-144): not in this epic; M12-11 takes a rate from settings.
- Audit retention, SIEM and OCSF export, and the Audit API beyond M12-14 (M06 and M20).
- Enterprise identity: SCIM, SAML, groups, and real service accounts (M19). M12-02 adds the principal kind only.
- Teams and Microsoft Teams as a start surface (M18).
- Worker runs, scheduled tasks and their scheduler (M15). This epic adds the Worker and task checks that M15 calls.
- Triage and depth modes (M07, M08, M13). This epic adds budgets and counters that they charge.
- Per-team limits beyond a team name on the cap (team model is M19).
- Enterprise features (owner decision 2026-12-15): service-account classes, limits and checks (M12-04, M12-05, M12-06), the service-account and Read-only role gates (REQ-WF-087, REQ-WF-144), the team spend cap (the team part of REQ-ENG-049), team-scoped decision counts (M12-12), and the bearer-token Audit Logs API parts (REQ-API-039, 041, 042).

## Risks and open questions

- Waits on decision D2 ([DECISIONS.md](../../DECISIONS.md)): Subscription auth may not report dollars. The owner must choose: estimated cost from a price table, or tokens and turns only (M12-03).
- Waits on decision D16 ([DECISIONS.md](../../DECISIONS.md)): Overlap with M01-05 (event ids and history split), M06 (audit store, redaction and query API) and M04 (roles, API keys). Owners of M01, M04 and M06 should confirm who builds each shared table before M12-01 starts.
- Waits on decision D16 ([DECISIONS.md](../../DECISIONS.md)): REQ-ENG-049 pauses a run at its spend cap; REQ-GOV-217 says running work is never stopped at a limit. M12-09 pauses only between turns. Owner to confirm.
- Question: The fail-open read timeout (500 ms, M12-06) and the default org timezone (UTC, M12-05) are proposals. **Default (applies unless the owner objects):** as proposed.
- Locked tests: `e2e/` is locked. The locked e2e checks read `GET :8070/events` and approve with real Slack users. New behaviour must keep those responses the same, and any change to the locked suite needs a new lock and a reason (`docs/product/`, `CLAUDE.md`).
- Ticket order puts the P0 audit record first. It depends on M01-05 and M06, so M12 cannot start its first ticket before those land.
