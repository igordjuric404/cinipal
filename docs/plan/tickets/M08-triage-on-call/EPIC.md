---
id: M08
title: Triage and primary on-call
phase: 2
priority: P1
status: todo
depends_on: [M03, M05, M07]
---

# M08: Triage and primary on-call

## Goal

Make Cinipal the first responder for the primary on-call engineer. Every alert gets a filter (Off, Investigate or Handle pages). Investigate filters run Triage, Adaptive or Always deep. Every paged alert gets one close-or-escalate decision before the deep run ends, and the paging tool's timeout stays as the fallback. Shadow mode records what Cinipal would have done while the real rotation runs unchanged. Escalation criteria are versioned, duplicates and repeated root causes reuse one answer, and a daily digest goes to on-call.

## Why

Gap areas this epic closes (see `docs/product/gaps/`):
- WF E3, E4, E5 (`04-workflows-gaps.md`): alert filters, paging, decisions, digest, verdicts, escalation criteria.
- ENG E3 (`03-investigation-engine-gaps.md`): alert intake, filters, triage, paged decisions.
- VIS E3 (`08-visibility-commercial-gaps.md`): investigations list with decisions, verdicts, shadow mode, setup.
- GOV E9 (`07-governance-identity-gaps.md`): guardrails, explainability, read-only default.
- INT E7 (`01-integrations-gaps.md`): paging tool adapters.

Master epic definition: `docs/product/gap-blueprint.md` section 3, row M8. Spec requirement text: `docs/product/spec/03-investigation-engine.md`, `04-workflows.md`, `07-governance-identity.md`, `08-visibility-commercial-market.md`.

Today Cinipal investigates every `inc-` channel and posts into the incident channel. It has no filter, no paging, no decision record and no triage turn. See the "Current state" section of each child ticket.

## Child tickets

Build order. All 64 requirements are P1. None are P0, so no ticket is marked P0.

| Id | Title | Priority | Size | Depends on | Reqs | Build order |
|---|---|---|---|---|---|---|
| M08-01 | Read-only default, write access and action guardrails | P1 | M | M03, M04, M01 | 5 | 1 |
| M08-02 | Alert filters and Review and apply | P1 | M | M08-01, M05, M04 | 6 | 2 |
| M08-03 | Alert channel intake: auto-join webhook and wildcard rules | P1 | M | M08-02, M05, M02 | 7 | 3 |
| M08-04 | Depth modes per filter level | P1 | M | M08-02, M07 | 7 | 4 |
| M08-05 | Triage turn, outcomes and alert context | P1 | M | M08-04, M07, M10 | 5 | 5 |
| M08-06 | Alert-thread replies, verdicts and corrections | P1 | M | M08-05, M05, M07 | 8 | 6 |
| M08-07 | Duplicate fires and shared root-cause reuse | P1 | S | M08-06, M05 | 4 | 7 |
| M08-08 | Paging adapters, on-call roster and digest | P1 | M | M01-04, M02-03, M03-03, M08-01, M09-15 | 6 | 8 |
| M08-09 | Decision record and close-or-escalate gate | P1 | M | M08-05, M08-08 | 8 | 9 |
| M08-10 | Shadow mode: Would close and Would escalate | P1 | S | M03-08, M08-09 | 3 | 10 |
| M08-11 | Escalation criteria with revisions | P1 | S | M08-09, M01 | 2 | 11 |
| M08-12 | Explainability: confidence and evidence trail | P1 | S | M08-09, M06, M07 | 3 | 12 |

Total: 12 child tickets, 64 requirements (each in exactly one child).

## Exit criteria

- [ ] Each child ticket's acceptance criteria are met and its unit tests pass in `make test`.
- [ ] Filters Off, Investigate and Handle pages work end to end in a test workspace with synthetic alerts.
- [ ] Every paged alert records exactly one decision, and the paging-tool timeout still escalates any alert with no decision.
- [ ] Shadow mode runs for one week on the test workspace with the existing rotation unchanged, and shows accuracy and cost per alert (needs M12 for cost reporting).
- [ ] No write to a paging tool happens without write access and an enabled policy (WF-041).
- [ ] The locked tests in `e2e/` still pass with the locked fixtures unchanged. `e2e/LOCK.sha256` still verifies.

## Out of scope

- Microsoft Teams alert channels (M18). The Slack alert channel is in scope; Teams is not.
- Issues that group alerts by root cause (M15). M08 only reuses one finding for duplicates and shared causes.
- Ticket and team-discussion inputs for verdicts beyond what M10 and M18 provide (WF-026 is built with the telemetry, prior-investigation inputs that exist now, and the ticket inputs are added later).
- Chat-driven "go deeper" and `/rca` (ask flow, M11).
- All non-M08 requirements in the spec that are P2 or P3.
- Enterprise features (owner decision 2026-12-15): team-level write allowlists, team-scoped on-call, digest channels and escalation criteria (these are per org), and routing to another team (routes name a responder).

## Risks and open questions

- Question: Are the alert verdict (VIS-027: Address Now, Address Soon, Alert Needs Update) and the Triage outcome (ENG-036: silence, group, route to a responder, go deeper) one schema field or two? This plan assumes two: the verdict is for the channel, the outcome is for routing. **Default (applies unless the owner objects):** two fields; the verdict is for the channel, the outcome for routing.
- Question: Which paging tool is first? The P1 list names PagerDuty. Opsgenie and incident.io are named in the epic delivery line. This plan builds the adapter interface in M08-08 and PagerDuty first. **Default (applies unless the owner objects):** PagerDuty, behind the adapter interface built in M08-08.
- Waits on decision D14 ([DECISIONS.md](../../DECISIONS.md)): Is the digest time (09:00 Pacific) fixed or per-org? The spec says the default is 09:00 Pacific, so the plan makes it a setting with that default.
- Locked tests: `agent/fixtures/replay-investigate.jsonl` and `replay-verify.jsonl` are locked. Changes to `agent/schema-investigate.json` or `agent/prompt-investigate.md` can break replays. New turns (triage, shadow) use new prompt and schema files and new unlocked replay files.
- Schema changes need `make build`. Connector changes need a connector restart.
- Dependencies M03 (policy engine), M05 (alert ingestion) and M07 (investigation core v2) are not built. Until they land, M08 can only build on the current investigate turn and the `inc-` channel path.
- Several items are shared with other epics (M03, M06, M10, M11). Each child ticket notes which one.
