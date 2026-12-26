---
id: M08-12
title: Explainability: confidence and evidence trail
epic: M08
priority: P1
status: review
size: S
depends_on: [M08-09, M06-04, M07-06]
reqs: [REQ-GOV-262, REQ-GOV-264, REQ-GOV-266]
---

## Goal

Make every root cause and every proposed action explainable after the fact. Each root cause shows High, Medium or Low confidence, and Low says it needs human confirmation. A proposed action shows the evidence behind it, including evidence that it would make things worse. An investigation or action can be replayed to show what the agent saw and why it decided.

## Current state

- Confidence is shown in the root-cause message (`connector/app/messages.py` line 224, `*Confidence*: ...`). The value comes from the investigate schema (`confidence` is required in `agent/schema-investigate.json`). Low has no "needs human confirmation" wording.
- Evidence is shown in the root-cause message (`root_cause_message`, line 208). `agent/schema-investigate.json` has no "would make things worse" field.
- Events are kept in `connector/data/events.jsonl` (`connector/app/eventlog.py`, read at `GET :8070/events?channel=<id>`). Agent sessions are kept in the `cinipal-agent-state-<channel id>` volumes. There is no query view over them (gap 16).

## Scope

- Confidence: keep the three values (High, Medium, Low). For Low, add fixed wording in `messages.py`: "Low confidence: needs human confirmation." High and Medium keep their wording. The wording is code, not the model's output (GOV-264).
- Worse-case field: add `would_worsen` (text, with evidence ids) to the proposed-action part of `agent/schema-investigate.json`. It is required for every proposed fix. Show it in `fix_proposal_message` (`messages.py` line 248) above the buttons (GOV-266).
- Interrogation: add a read endpoint `GET /api/investigations/{id}/trail` (in the M04 API, or the connector API until then) returning the ordered trail: evidence queries and results (by hash, from M02 evidence ledger), the decision and its reason, the confidence, and the fix proposal with `would_worsen`. Tool payloads are redacted (M06) before they are shown.
- Store the trail as events on the investigation row (not only in the volume), so it survives a restart (GOV-262).

## Acceptance criteria

- [ ] Each root cause shows High, Medium or Low confidence (GOV-264).
- [ ] A Low confidence root cause shows the wording "needs human confirmation" (GOV-264).
- [ ] Each proposed action shows its evidence and a `would_worsen` statement (GOV-266).
- [ ] A proposed action with no `would_worsen` value fails schema validation (GOV-266).
- [ ] The trail endpoint returns the queries, results (by hash), decision, confidence and proposal for one investigation (GOV-262).
- [ ] The trail survives a connector restart (stored in Postgres, or in `events.jsonl` as a fallback) (GOV-262).
- [ ] Redacted content only: no secret or tool payload that M06 would redact appears in the trail (GOV-262).

## Tests

- Unit tests in `tests/`:
  - `root_cause_message` renders Low with the confirmation wording; High and Medium unchanged.
  - Schema: `would_worsen` required for a proposed fix; missing value fails.
  - Trail builder: ordering, redaction, and the result hash (fixed fixture).
- Schema change: `agent/schema-investigate.json` changes need `make build`. The locked replay `agent/fixtures/replay-investigate.jsonl` may no longer validate if `would_worsen` is required for the replayed fix. Check before merging. If it breaks, add the field to the new prompt or use a new unlocked replay; do not edit the locked fixture.
- Not an `e2e/` change.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-262 | An investigation or action in Resolve shall be interrogable after the fact to show what the agent saw and why it decided. | R |
| REQ-GOV-264 | Traversal shall show a confidence level of High, Medium or Low on each root cause and alert assessment, and shall describe Low confidence as requiring human confirmation. | T |
| REQ-GOV-266 | A Traversal Worker shall show the evidence behind a proposed action, including when it would make things worse. | T |

## Notes

- Depends on M06 (redaction before storage), M07 (typed citations and the verifier), and M08-09 (decision record).
- Cross-epic: the trail endpoint and the evidence ledger are M02 and M04 work. This ticket defines the trail content.
- Risk: the schema change to `would_worsen` adds a required field. Old replays and fixtures may fail. See Tests.
- Question: Should "would make things worse" also apply to the decision to close (a close that hides a real problem)? The plan covers fix proposals only, which matches GOV-266. **Default (applies unless the owner objects):** no; fix proposals only (GOV-266).
