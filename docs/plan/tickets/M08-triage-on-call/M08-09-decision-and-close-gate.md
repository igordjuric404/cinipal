---
id: M08-09
title: Decision record and close-or-escalate gate
epic: M08
priority: P1
status: done
size: M
depends_on: [M08-05, M08-08]
reqs: [REQ-ENG-009, REQ-ENG-010, REQ-ENG-218, REQ-WF-008, REQ-WF-009, REQ-WF-010, REQ-WF-024, REQ-VIS-011]
---

## Goal

Every paged alert gets exactly one decision before its deep investigation ends: Closed, Escalated, Would close, Would escalate, or no decision. A close needs cited evidence, and without it the alert is escalated. Each decision is recorded with its reason, evidence and time-to-decision, shown in the alert thread, and listed in the investigations view.

## Current state

- No decision record exists. `events.jsonl` has no decision type (`connector/app/eventlog.py`).
- `agent/schema-investigate.json` has no close or escalate field. `evidence` has `minItems 1` in the schema only. No close path exists.
- Nothing closes a page. The verify turn (`agent/prompt-verify.md`, `schema-verify.json`) confirms only fix recovery. Grafana resolve closes the channel (`standin/app.py` `resolve_incident`, line 303).
- `connector/app/messages.py` `root_cause_message` (line 208) shows summary, evidence and ruled-out items. `standin/app.py` `incident_outcome` (line 152) gives `rc_secs` and resolve time, but no decision reason and no per-page time-to-decision.
- Investigations list is in the web app (M04). The current `/incidents` endpoint in `standin/app.py` (line 357) lists incidents only.

## Scope

- Add a `decisions` table (`org_id`, `id`, `investigation_id`, `alert_id`, `page_id`, `decision` enum: `closed` | `escalated` | `would_close` | `would_escalate` | `none`, `reason`, `evidence_ids` (JSON, citations), `criteria_revision_id` (M08-11), `fired_at`, `decided_at`, `time_to_decision_s`, `created_at`). Exactly one row per paged alert (unique on `alert_id`).
- Add `decision` (close or escalate, with reason and evidence ids) to `agent/schema-investigate.json`, and to triage where relevant. The decision must be made before the deep run completes.
- Close gate, enforced in code (not the prompt): a `closed` decision is accepted only if `evidence_ids` has at least one resolvable citation. If it has none, the decision becomes `escalated` with the reason "no cited evidence" (ENG-010, WF-010).
- Resolve action on the page: in a live deployment enabled by M08-10, an accepted close may call the paging adapter `resolve` only after human approval through M03. If the adapter cannot close the page, the decision becomes `escalated` (WF-024) and the paging timeout still applies. In shadow, never call `resolve`.
- Post the decision to the alert thread: outcome, who was paged (if any), reason, evidence and feedback buttons (ENG-218). Use the thread from M08-06.
- Show the decision column and a filter for each decision value in the investigations list (VIS-011, in the M04 web app; this ticket adds the API field).
- Time-to-decision: `decided_at - fired_at` from the alert's firing time, shown in the decision record (WF-009).

## Acceptance criteria

- [ ] Each paged alert records exactly one decision row from the five values (WF-008).
- [ ] A decision is made before the deep investigation completes. A run that ends with no decision records `none` and the timeout stays as the fallback (ENG-009, ENG-012).
- [ ] A `closed` decision with no cited evidence is stored as `escalated`, with the reason shown (ENG-010, WF-010).
- [ ] A close with evidence is accepted and calls the paging adapter `resolve` only with write access (WF-010, M08-01).
- [ ] If the paging adapter cannot close the page, the decision is `escalated` (WF-024).
- [ ] The decision record shows the reason, cited evidence and time-to-decision from firing (WF-009).
- [ ] The alert thread gets the decision message with outcome, page, reason, evidence and feedback buttons (ENG-218).
- [ ] The investigations list has a decision column and a filter per decision value (VIS-011).

## Tests

- Unit tests in `tests/`:
  - Schema: decision enum; `closed` requires evidence ids in code, not just schema.
  - Close gate: no evidence to escalated; evidence to closed; adapter failure to escalated.
  - Exactly-one-decision: unique constraint, and a second write is rejected (fake store).
  - Time-to-decision computed from firing time with a fixed clock.
  - Decision message renders outcome, page, reason, evidence and buttons.
- Replay: new unlocked replay for the decision turn. Do not edit the locked `replay-investigate.jsonl`.
- `tests/test_consistency.py`: decision enum agrees across schema, code and message.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-009 | The system shall make a close-or-escalate decision for each paged alert before its deep investigation completes. | R |
| REQ-ENG-010 | The system shall escalate a paged alert whenever it cannot support a close with cited evidence. | R |
| REQ-ENG-218 | The system shall send each Primary On-call decision to the alert thread with the outcome, who was paged, reason, evidence and feedback buttons. | R |
| REQ-WF-008 | Each paging alert records exactly one decision: Closed, Escalated, Would close, Would escalate, or no decision. | R |
| REQ-WF-009 | A decision record shows the plain-language reason, cited evidence, and time-to-decision from alert firing. | R |
| REQ-WF-010 | A close is allowed only with cited evidence; an unconfirmed close becomes an escalation. | R |
| REQ-WF-024 | If Resolve cannot close a page in the paging tool, it escalates instead. | R |
| REQ-VIS-011 | The on-call and investigations view shall list every investigation with an escalation decision column and a filter for each decision. | R |

## Notes

- Depends on M08-05 (triage and verdict) and M08-08 (paging adapter). It is the core of M08: shadow mode (M08-10) and criteria (M08-11) build on this record.
- Cross-epic: the decision record is an audit-relevant change (M06). Write the decision event through the M06 audit call.
- Cross-epic: the investigations list view is M04 (web app). The API field is here.
- Question: Should `none` be written at timeout, or left absent until the paging tool escalates? The plan writes `none` at timeout so every paged alert has exactly one row (WF-008). **Default (applies unless the owner objects):** write `none` at timeout, so every paged alert has one row (WF-008).
- Risk: the evidence check passes if any citation exists. A citation that does not support the close is still a weak close. The verifier (M07) should check that the citation supports the reason.
