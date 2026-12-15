---
id: M15-04
title: Incident scratchpad with citations
epic: M15
priority: P1
status: todo
size: M
depends_on: [M01-01, M02-05]
reqs: [REQ-WF-055]
---

## Goal

Keep one structured scratchpad per incident (impact, conclusions, mitigation status, remaining risk, evidence), written by the connector after each investigate and verify turn, in which every item cites evidence.

## Current state

- `agent/schema-investigate.json` requires `root_cause`, `evidence`, `ruled_out`, `seen_before`, `fix` and `confidence`. There is no scratchpad field.
- `connector/app/flow.py` `agent_turn` and `run_incident` keep results only in the event log (`connector/app/eventlog.py`, `events.jsonl`). `connector/app/kb.py` writes runbooks and notes to the KB volume, not per-incident state.
- No `incident_state` table, no `workers` table, no evidence ledger (M02).
- The locked replay fixture `agent/fixtures/replay-investigate.jsonl` has no scratchpad field, and `agent/fixtures/` is locked.

## Scope

- Table `workers` (minimal, M01): `id`, `org_id`, `role` (`incident`), `channel_id`, `created_at`. Only what this ticket and M15-05 need. The full Worker model is later work.
- Table `incident_state` (M01): `incident_id`, `org_id`, `worker_id`, `updated_at`, `impact` (text), `conclusions` (jsonb list of {text, citation_ids}), `mitigation_status` (enum: none, proposed, approved, applied, verified, failed), `remaining_risk` (jsonb list of {text, citation_ids}), `evidence` (jsonb list of citation ids).
- Citations point to evidence ledger rows (M02): citation id, query, time range, result hash.
- Schema: add an optional `scratchpad` object to `agent/schema-investigate.json` and `agent/schema-verify.json`. It must be optional (not in `required`), or the locked replay fixtures fail. Update `agent/prompt-investigate.md` and `agent/prompt-verify.md` to fill it.
- Validator in `connector/app/scratchpad.py`: every conclusion, mitigation and remaining-risk item needs at least one citation id, and each id must resolve to an evidence row. An invalid scratchpad is not stored; the turn is marked for retry once.
- Writes happen only in the connector. The agent container gets no database credentials (blueprint rule 1).
- Read route on the connector (`GET /incidents/{id}/scratchpad` on port 8070, `connector/app/main.py`) for now. The web view is M04.

## Acceptance criteria

- [ ] An investigate turn creates the `incident_state` row; a verify turn updates it. The `ask` turn does not write it.
- [ ] The row holds all five parts, with empty values allowed when unknown.
- [ ] A conclusion, mitigation or remaining-risk item without a citation is rejected by the validator (REQ-WF-055).
- [ ] Each citation id resolves to an evidence ledger row with query, range and result hash (REQ-WF-055).
- [ ] The row carries `org_id` and `worker_id`.
- [ ] The locked `replay-investigate.jsonl` and `replay-verify.jsonl` still validate against the changed schemas.
- [ ] The agent container has no database credentials (a unit test checks the launch env list).

## Tests

- New unit tests `tests/test_scratchpad.py`: validator (missing citation, unknown citation, valid), schema check of the changed schemas, and a parse of `agent/fixtures/replay-investigate.jsonl` (read only, not edited).
- `make test` and `make lint` green.
- Owner runs `make e2e-strict` (locked) to check no regression. Not run in CI for this ticket.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WF-055 | The Worker's scratchpad holds current impact, conclusions, mitigation status, remaining risk, and evidence, and every item carries citations. | T |

## Notes

- Depends on M07 for typed citations and hypotheses. If M07 is late, the citations can use the flat `evidence` array from the current investigate schema, but the citation id must then still resolve to an M02 ledger row.
- Question: block this ticket on M07, or ship the flat version first? Default in this ticket: ship flat, upgrade with M07. **Default (applies unless the owner objects):** ship flat; upgrade with M07.
- Adding the scratchpad to schemas changes what the model is asked to return. The locked `e2e/` scripts check the investigate result; confirm they still pass.
- Soft link: M07-05 (typed citations and hypotheses); until then citations use the flat evidence array, as above.
