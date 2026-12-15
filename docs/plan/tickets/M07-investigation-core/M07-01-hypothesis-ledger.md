---
id: M07-01
title: Hypothesis ledger: candidates, status, ruled-out evidence
epic: M07
priority: P1
status: todo
size: M
depends_on: [M01-01]
reqs: [REQ-ENG-050, REQ-ENG-052, REQ-ENG-053]
---

## Goal
Store every candidate root-cause hypothesis of an investigation as its own record with a status and a reason, and
make the ruled-out ones point at the evidence that eliminated them. This is the data model the parallel tests (M07-02)
and the verifier (M07-03) write to.

## Current state
- `agent/schema-investigate.json`: one `root_cause` object (`summary`, `component`, `trigger_component`). `ruled_out`
  is an array of `{component, why}` with no evidence reference. `evidence` is one flat array (log or metric).
- `agent/prompt-investigate.md` steps 3 to 5: the agent follows the symptom back and lists other warnings, but
  keeps no list of candidates.
- `connector/app/flow.py` `run_incident` (around line 190 to 240): the result is posted as given
  (`root_cause_posted`, line 214). Nothing stores candidates.
- `connector/app/messages.py` `root_cause_message` (line 208): shows the root cause and `ruled_out` only.
- No hypothesis table exists. Events live in `/data/events.jsonl` (`connector/app/eventlog.py`).

## Scope
- Postgres table `hypotheses` (per M01 rules, with `org_id`): `id`, `org_id`, `investigation_id`, `candidate_component`
  (enum of the service card components), `statement`, `status` (`open`, `confirmed`, `ruled_out`, `traced_downstream`),
  `status_reason`, `created_at`, `updated_at`.
- Table `hypothesis_evidence` (`hypothesis_id`, `evidence_id`, `role` = `supports` or `eliminates`). `evidence_id`
  refers to the evidence ledger of M02 (query, range, result hash).
- Schema change in `agent/schema-investigate.json`: add `hypotheses` array (min 1) of
  `{component, statement, status, reason, evidence_refs[]}`. Keep `root_cause` as is so `e2e/lib/diagnosis.py` still reads it.
- `ruled_out` items gain `evidence_refs` (ids into the hypothesis evidence list). Keep `component` and `why`.
- `agent/prompt-investigate.md`: new step to write candidates before testing, and the status rule for each.
- `connector/app/flow.py`: after the result arrives, write hypothesis rows in one transaction with the root cause.
- Keep the component names of the service cards only (no kind ids in `connector/` or `agent/prompt-*.md`; `tests/test_consistency.py`).

## Acceptance criteria
- [ ] The investigate result has a `hypotheses` array with at least 2 candidates when more than one component is plausible, each with a status from `open`, `confirmed`, `ruled_out`, `traced_downstream`.
- [ ] Each `ruled_out` hypothesis has at least one `evidence_refs` entry; a validator rejects a ruled-out hypothesis with no evidence.
- [ ] Rows are written to `hypotheses` and `hypothesis_evidence` with `org_id` set, one per candidate, in the same transaction as the investigation record.
- [ ] Exactly one hypothesis is `confirmed` or `traced_downstream` when `root_cause` is set (the root cause matches it).
- [ ] The `ruled_out` list in the Slack message still renders from the new data (no regression of `root_cause_message`).
- [ ] `schema-investigate.json` still validates the existing test fixture shape, or the change is reported to the owner (see Notes).
- [ ] Hypothesis status changes are recorded with a timestamp (no silent overwrite).

## Tests
- Unit (`tests/`, no network): validator for the status rules (ruled-out needs evidence, one confirmed root); DB repository tests against a test Postgres if M01 provides one, else a fake repository.
- Unit: `root_cause_message` renders `ruled_out` from the new shape and the old shape.
- Unit: schema test in `tests/test_consistency.py` extended to the new enum list (components match the service cards).
- No new e2e script. Locked `e2e/` and `agent/fixtures/` are not touched.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-050 | The system shall generate multiple candidate root-cause hypotheses per investigation. | R,T |
| REQ-ENG-052 | The system shall mark each hypothesis as confirmed, ruled out or traced downstream. | R |
| REQ-ENG-053 | The system shall list each ruled-out hypothesis with the evidence that eliminated it. | R,T |

## Notes
- REQ-ENG-052 uses the status set from the spec (confirmed, ruled out, traced downstream) plus `open` for hypotheses not yet tested. Confirm that `open` is acceptable as an intermediate state.
- Overlap: M07-02 writes the statuses from parallel tests; M07-03 sets the final status after verification.
- Question: Should a hypothesis carry a `confidence` of its own, or only the investigation? The spec is silent; this ticket does not add one. **Default (applies unless the owner objects):** no; confidence stays at investigation level.
- Cross-epic: the evidence ledger used for `evidence_refs` is M02 (ENG E1). M01 provides the tables.
