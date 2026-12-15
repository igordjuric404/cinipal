---
id: M07-06
title: Report sections, confidence and low-confidence flag
epic: M07
priority: P1
status: todo
size: M
depends_on: [M07-03, M07-04, M07-05]
reqs: [REQ-ENG-079, REQ-ENG-070, REQ-ENG-085, REQ-ENG-084, REQ-VIS-058]
---

## Goal
The investigation report states what was found and how sure the bot is: scope, impact, anomalies, timeline, the
hypotheses including the ruled-out ones, and missing or contradictory evidence. A Low-confidence result is flagged as
needing a human to confirm, with the confidence explanation shown.

## Current state
- Result fields: `root_cause` (summary, component, trigger), `evidence`, `ruled_out`, `seen_before`, `fix`, `confidence` (enum high/medium/low) in `agent/schema-investigate.json`. No scope, impact, anomaly, timeline or missing-evidence fields.
- `connector/app/messages.py` `root_cause_message` (line 208) prints summary, component, trigger, seen before, confidence (capitalised, line 224), evidence and ruled out. No hypotheses list, no explanation of confidence.
- Confidence is shown but not flagged (no `:warning:` or confirm action).

## Scope
- Schema additions (`agent/schema-investigate.json`): `scope` (affected components and time range), `impact` (customer-visible effect in plain words, with evidence refs), `anomalies[]` (`component`, `observed`, `ts`, `evidence_refs[]`), `timeline[]` (`ts`, `event`, `component`, `evidence_refs[]`), `missing_or_contradictory[]` (strings). All required in the result; the investigate prompt step 8 gets the wording.
- Hypotheses list in the report: from the M07-01 table; confirmed and ruled-out shown with reasons (ENG-085).
- Confidence: keep `high | medium | low`. Add `confidence_explanation` (fixed sentence: "Confidence reflects how complete the data is, not certainty.") in the message, shown as a hover-style context line (Slack has no hover; use a context block).
- Low flag: when `confidence` is `low` (or the causal check of M07-04 failed), the message header gets `:warning: Needs human confirmation` and a "Confirm root cause" button whose action records a confirmation (no fix run). Button value is the investigation id; a click is stored as `root_cause_confirmed`.
- `messages.py` new blocks: `cinipal_root_cause_scope`, `cinipal_root_cause_timeline`, `cinipal_root_cause_hypotheses`.

## Acceptance criteria
- [ ] The report has sections scope, impact, anomalies, timeline, hypotheses (confirmed and ruled out) and missing or contradictory evidence; an empty list is shown as "none found", not omitted.
- [ ] A result with `confidence: low` shows the flag and the "Confirm root cause" button; `high` and `medium` show no flag.
- [ ] A click on "Confirm root cause" stores `root_cause_confirmed` with the user id and does not run a fix (test).
- [ ] The confidence explanation sentence appears in every root-cause message.
- [ ] The M07-04 consistency failure forces `confidence` to `low` in the stored result.
- [ ] Every block passes `redact_all` (the agent text cannot carry a token to Slack).
- [ ] Slack message length stays within the block limits (test with a long result).

## Tests
- Unit: `root_cause_message` renders each section, the flag, and the explanation; the length cut-off.
- Unit: the Low rule and the consistency-forced Low.
- Unit: button action for confirm does not call the fix path.
- Live check (new unlocked script `scripts/report_check.py`): one incident, report posted with all sections.
- The locked `e2e/lib/diagnosis.py` reads `root_cause`; keep that field name and shape.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-079 | The system shall produce a report containing a root-cause summary, a confidence level, supporting evidence, anomalies, a timeline, impact estimation and recommended next steps. | T |
| REQ-ENG-070 | The system shall state the affected scope, operational impact, evidence chain, remediation path, and any missing or contradictory evidence in every explanation. | T |
| REQ-ENG-085 | The system shall present an investigation's hypotheses, including ruled-out ones, in the report. | T |
| REQ-ENG-084 | The system shall flag a Low-confidence result as requiring human confirmation. | T |
| REQ-VIS-058 | Each root-cause answer shall show a confidence level of High, Medium or Low with an explanation that confidence reflects data completeness. | T |

## Notes
- Recommended next steps (ENG-079) are the fix reason and the runbook link; the runbook path is M10.
- REQ-ENG-082 and REQ-ENG-083 (confidence label and hover) are in spec 03 and overlap VIS-058. They are not in the M07 input; this ticket implements VIS-058 and the same explanation.
- REQ-ENG-089 (recommendations are suggestions, no action without write access and policy) is M03's policy rule; the report label "Suggested" is added here as a text change only.
- Question: The confirm button has no owner decision attached. Should a confirmation unlock anything (for example a fix Approve) or only record the human check? This ticket only records it. **Default (applies unless the owner objects):** no; it records the human check only.
- Schema change: the new required fields break the locked replay fixture `agent/fixtures/replay-investigate.jsonl` unless the fixture is updated. The owner must approve a lock change (see EPIC risks).
