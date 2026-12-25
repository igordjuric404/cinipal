---
id: M08-08
title: Paging adapters, on-call roster and daily digest
epic: M08
priority: P1
status: todo
size: M
depends_on: [M01-04, M02-03, M03-03, M08-01, M09-15]
reqs: [REQ-WF-007, REQ-WF-012, REQ-WF-020, REQ-WF-021, REQ-ENG-012, REQ-VIS-160]
---

## Goal

Connect the paging tool. Pages route to Cinipal first, and a person is paged only on escalation or on the paging tool's timeout. An adapter reads who is on call and the state of each page, and never changes a page a person has already handled. A daily digest goes to the primary on-call engineer, optionally to up to 10 extra channels. Setup starts with a connection test and an Investigate-only filter.

## Current state

- No paging tool code exists in the repo. No PagerDuty, Opsgenie or incident.io client (`connector/` has no `paging/` package).
- No on-call roster and no scheduler. A durable scheduler is M01 or M15 work (see the notes).
- The Slack post helper exists (`connector/app/flow.py` `post`, line 82), so the digest can reuse it.
- No setup flow exists. Connections are configured by hand (`connector/` config).

## Scope

- Add `connector/app/paging/` with one interface, `PagingAdapter`: `test_connection()`, `on_call()` (current primary), `page_state(page_id)`, `escalate(page_id, reason)`, `resolve(page_id, reason)`, and `capabilities` (read-only or read-write). Put the adapter behind the M03 policy check.
- First adapter: PagerDuty, tested against M09-15. Opsgenie and incident.io use the same interface and follow PagerDuty. Live routing and writes stay disabled until M08-10 passes.
- Add a `paging_connections` table (`org_id`, `provider`, `write_enabled` (from M08-01), `token_ref` (secret store from M02), `status`, `last_test_at`).
- Setup flow: `test_connection()` runs first. The new primary on-call setup then creates one Investigate-level filter (M08-02) and nothing at Handle pages.
- Routing rule: a page with a Cinipal decision is held until the decision or the timeout. The paging tool's escalation timeout stays as the fallback (ENG-012). Cinipal never changes a page state a person set. `page_state` is read before any write, and a page that is acknowledged, resolved or reassigned by a person is left unchanged (WF-012).
- Digest: a scheduled job (durable scheduler from M01 or M15) at 09:00 Pacific by default. Covers the previous 24 hours. Sent to the current primary from `on_call()`. Up to 10 extra channels are configured for the org and posted with the same content (`flow.py` `post`).

## Acceptance criteria

- [ ] Pages route to Cinipal first, and a person is paged only on an escalation or on the timeout (WF-007).
- [ ] A page with no Cinipal decision still reaches the person when the paging tool's timeout fires (ENG-012).
- [ ] A page acknowledged, resolved or reassigned by a person is not changed by Cinipal (WF-012).
- [ ] The adapter reads current on-call from the paging tool and the digest goes to that person (WF-020).
- [ ] The digest runs at 09:00 Pacific by default and covers the previous 24 hours (WF-020).
- [ ] The digest can also post to up to 10 extra channels, and rejects an 11th (WF-021).
- [ ] Setup runs `test_connection()` first and creates an Investigate-only filter; it creates no Handle pages filter (VIS-160).
- [ ] A write to the paging tool requires write access and an enabled policy (M08-01).

## Tests

- Unit tests in `tests/` with a fake PagerDuty HTTP client (no network); adapter contract tests against the M09-15 mock:
  - Adapter: `on_call` parsing, `page_state` mapping, write refused when read-only.
  - Human-handled page is left unchanged (state check before write).
  - Digest: 24-hour window, 09:00 Pacific scheduling (fixed clock), 10-channel cap.
  - Setup: connection test failure stops setup; success creates an Investigate filter only.
- Live check (optional, unlocked): a new `scripts/paging_check.py`, run per CLAUDE.md. Needs a real PagerDuty test account. Do not put tokens in the repo.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WF-007 | Pages route to Resolve first; the engineer is paged only on escalation or timeout. | R |
| REQ-WF-012 | A page acknowledged, resolved, or reassigned by a person is left unchanged. | R |
| REQ-WF-020 | The daily digest is sent by default at 09:00 Pacific to current primary on-call engineers and covers the previous 24 hours. | R |
| REQ-WF-021 | The digest can also post to up to 10 additional channels. | R |
| REQ-ENG-012 | The system shall leave the paging-tool escalation timeout in place as the fallback for any alert with no decision. | R |
| REQ-VIS-160 | Resolve primary on-call setup shall begin with a paging-tool connection test and a filter set to Investigate for trust building. | R |

## Notes

- Depends on M02 (connector plugin interface, secrets store) and M03 (policy check for writes). The adapter is a connector plugin, so it follows the M02 interface, not a one-off.
- Scheduler: the digest needs the durable scheduler. The blueprint puts scheduled tasks in M15, and M01 gives a job queue. If the scheduler is not ready, build the digest as a cron-style job in the connector and migrate it later.
- Cross-epic: the paging connection itself is INT E7 (integration). The on-call roster and digest are WF E4.
- Locked-test risk: none of the locked tests touch paging. Keep the connector's existing `inc-` path unchanged when no paging connection exists.
- Waits on decision D14 ([DECISIONS.md](../../DECISIONS.md)): Is the paging tool connection per team or per org? Under the owner decision of 2026-12-15 (one org, no teams) the connection is per org, and on-call comes from the paging tool's schedule.
- Risk: a person's escalation policy in PagerDuty can route pages elsewhere. The connection test must confirm the test page goes to the right service.
