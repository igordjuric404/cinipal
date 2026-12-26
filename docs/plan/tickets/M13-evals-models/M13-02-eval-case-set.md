---
id: M13-02
title: Eval case set from human incident records
epic: M13
priority: P1
status: done
size: M
depends_on: [M06-02]
reqs: [REQ-ENG-183, REQ-KNW-147]
---

## Goal
Create an eval case format and a reviewed case set whose reference root causes and causal chains come from human incident records, not from the demo's injected faults. Only approved cases count toward scores.

## Current state
- `e2e/lib/scenarios.py` (LOCKED, test oracle) holds 7 synthetic fault kinds, each with `component`, `trigger`, `fix_action` and `alert`. It is a pass or fail table, not a set of incident records. Do not edit it.
- `e2e/lib/diagnosis.py` checks `component` and `trigger` names only (`check_root_cause`, check 6) and Loki excerpts (`check_evidence`, check 7).
- `kb/incidents/*.md` (8 notes, `runbook:` front matter) are the closest thing to human incident records, but they describe the demo's synthetic incidents. No production incident has been recorded in this repo.
- No `evals/` folder exists. New eval code must go outside `e2e/`, `agent/fixtures/` and `deploy/sim/`.

## Scope
- New unlocked folder `evals/` with:
  - `evals/schema/case.schema.json`: a case has `id`, `source` (`synthetic-demo` or `production-incident`), `alert` (rule name, labels, `fired_at`), `window` (start, end), `reference.root_cause` (`component`, `trigger` or null, `summary`), `reference.chain` (ordered links, each with `claim` and `evidence_ref`), `fix` (`action` and `params`, or null when a person must act), `record_ref` (link to the human incident record), `reviewers` (at least two entries with `name` and `role`), `status` (`draft` or `approved`), and `redaction_checked` (bool).
  - `evals/lib/cases.py`: loads and validates case files; refuses to load a case with `status: approved` that lacks two reviewers, a `record_ref` or `redaction_checked: true`.
  - `evals/cases/`: one approved case per synthetic demo kind, written by hand from the scenario table (the case files may name kind ids; the rule against kind ids in `connector/` and `agent/prompt-*.md` still applies).
  - `evals/intake.py`: turns a human incident record (a markdown file path or a postmortem URL) into a `draft` case with the fields filled in. It never sets `approved`.
- Redaction: intake runs the M06 redaction on text before the case file is written.

## Acceptance criteria
- [ ] `evals/schema/case.schema.json` validates all files in `evals/cases/`.
- [ ] A case with `status: approved` and fewer than two reviewers fails to load.
- [ ] A case without `record_ref` fails to load, whatever its status.
- [ ] `evals/intake.py` writes `status: draft` and a `redaction_checked: true` only after redaction ran.
- [ ] Every synthetic demo kind in `e2e/lib/scenarios.py` has one case file, with the same `component`, `trigger` and fix action as the oracle (a test compares them by reading the locked file, read-only).
- [ ] No file under `connector/` or `agent/` is changed by this ticket.

## Tests
- Unit (`tests/test_eval_cases.py`, no network): schema validation on good and bad fixtures; approval rules; intake output for a sample record in `tests/fixtures/incident-record.md`; the oracle comparison.
- New unlocked check: none in CI. Optional `scripts/eval_cases_check.py` run with `docker compose run --rm -v "$PWD/scripts:/checks:ro" e2e /checks/eval_cases_check.py` to print the case table.
- Locked tests are not edited. Do not run `make lock`.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-183 | The system shall score investigations against a verified root cause taken from a human incident record. | R,T |
| REQ-KNW-147 | Build eval cases from production incidents with reconstructed root causes that domain experts review. | R |

## Notes
- Gap-map notes: the existing cases are synthetic; no production intake exists. Production intake needs a source of human incident records. The repo has none.
- Waits on decision D17 ([DECISIONS.md](../../DECISIONS.md)): Where do the production incident records come from (postmortem doc, incident tool export, a person writing a form)? This decides the intake format in `evals/intake.py`.
- Waits on decision D17 ([DECISIONS.md](../../DECISIONS.md)): Who are the domain experts who review cases, and what is the review SLA? The `reviewers` field assumes two named people per case.
- Cross-epic: M10 (knowledge v2) owns the postmortem turn; M13-06 consumes it. M06 supplies redaction. M07 supplies the causal chain shape that `reference.chain` must match.
- Risk: the demo's `kb/incidents` notes are synthetic. Do not use them as human records in scores.
- Dependency: M07 is replaced by soft links below. M06-02 stays hard because intake must redact text before it writes a case file.
- Soft link: M07-04 (causal-chain shape that reference.chain must match); until then the chain follows the case schema as written.
- Soft link: M10-10 (postmortem document as an intake source); until then intake reads a markdown file path only.
