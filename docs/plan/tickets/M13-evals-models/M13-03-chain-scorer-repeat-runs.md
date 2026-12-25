---
id: M13-03
title: Causal-chain scorer and repeated-run statistics
epic: M13
priority: P1
status: todo
size: M
depends_on: [M13-02]
reqs: [REQ-ENG-069, REQ-KNW-150, REQ-ENG-186, REQ-KNW-151]
---

## Goal
Score each investigation's causal chain against the case's reference chain with an LLM judge (pass at 0.8 or more, threshold calibrated by engineers), run each case several times, and report pass rate with a 95 percent confidence interval and the number of runs and cases.

## Current state
- No causal chain is produced today. The investigate result (`agent/schema-investigate.json`) has `root_cause` (`component`, `trigger_component`, `summary`) and `evidence`. M07 adds the causal chain (REQ-ENG-068) that this ticket scores.
- `e2e/lib/diagnosis.py` is a deterministic check of `component` and `trigger`; it has no judge and no threshold.
- `e2e/` tests run once per case. There is no repeated-run harness and no interval. Tests do not write a report file.
- Run evidence is written to `e2e/runs/<UTC>-<name>/` (git-ignored), by `e2e/lib/report.py`. The new harness must not write there.

## Scope
- `evals/score.py`:
  - Deterministic part: `component` and `trigger` must match the case (same rule as `e2e/lib/diagnosis.py`, re-implemented, not imported from `e2e/`), and the fix action must match when the case has a fix.
  - Chain part: `chain_score(answer_chain, reference_chain)` asks a judge model for a match in [0, 1] per reference link and returns the weighted mean. Pass rule: deterministic part true and chain score >= `pass_threshold` (default 0.8, read from `evals/thresholds.yaml`).
  - Judge prompt `evals/prompts/judge-chain.md` and output schema `evals/schema/judge-chain.schema.json`. The judge gets the reference and the answer only, with no tools and no alert data.
  - Judge model is set by `EVAL_JUDGE_MODEL` (default pinned in `evals/thresholds.yaml`).
- Repeat-run matrix runner (D25): use **Promptfoo** with a custom provider (`evals/promptfooconfig.yaml` + provider calling `cinipal-agent` or replaying recorded results) to execute the repeated-run / multi-case matrix instead of building a custom repeat-run CLI from scratch. `evals/run.py --cases <ids|all> --runs N` (or `--results` for recorded runs) is a thin wrapper invoking Promptfoo, scoring each run with `evals/score.py` (Cinipal's deterministic check + causal-chain scorer), and writing `evals/reports/<UTC>.json`. Preserve the Codex benchmark guard (D23/D24).
- `evals/stats.py`: pass rate and 95 percent Wilson score interval per case and overall; report includes `runs_per_case`, `case_count`, and accuracy with the interval.
- `evals/calibration.md`: records the engineer-labelled sample used to set the threshold. Until calibrated, the threshold stays 0.8 and the report says so.
- `evals/compose.yml` with an `evals` service (its own image, not the `e2e` image); `Makefile` target `make eval` (new target, outside `e2e/mk/`).

## Acceptance criteria
- [ ] `chain_score` returns 1.0 for identical chains and below 0.8 when the trigger link is missing (fake judge in tests).
- [ ] A run passes only when both the deterministic part and the chain score pass.
- [ ] `run.py --runs 5` on two cases writes 10 run records and a report with `runs_per_case: 5` and `case_count: 2`.
- [ ] The Wilson interval matches reference values for k/n = 0/5, 5/5, 4/5 and 50/100 (to 3 decimals).
- [ ] The judge request contains no alert data and no tool access (asserted on the request built by `score.py`).
- [ ] Report carries the judge model id, the threshold and the calibration status.
- [ ] `make test` and `make lint` pass with no model call.

## Tests
- Unit (`tests/test_eval_score.py`, `tests/test_eval_stats.py`): fake judge; scoring rules; Wilson reference values; report shape.
- New unlocked live check: `make eval CASES=<two ids> RUNS=5` (needs a model, manual only, not in CI). Record the run folder path in the ticket.
- No locked test is changed.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-069 | The system shall score an answer's causal chain against a reference chain and count a run as passing when the score is at least 0.8. | R |
| REQ-KNW-150 | Score a root-cause answer as a pass when an LLM judge rates its causal chain at least 0.8 against a reference chain, with the threshold calibrated by engineers. | R |
| REQ-ENG-186 | The system shall report pass rate over repeated runs with a 95 percent confidence interval. | R |
| REQ-KNW-151 | Report accuracy with the number of runs per case (five in the SRE-1 evaluation) and the number of cases. | R |

## Notes
- Depends on M07 for the causal chain output (REQ-ENG-068). Until M07 ships, the scorer can run only on a recorded result file, and the ticket must say so.
- Gap-map note: "Depends on 068" for REQ-ENG-069.
- Waits on decision D17 ([DECISIONS.md](../../DECISIONS.md)): Which model judges the chain? A judge from the same family as the investigator may favour its own wording. The spec asks for an LLM judge without naming one.
- Waits on decision D17 ([DECISIONS.md](../../DECISIONS.md)): Who calibrates the 0.8 threshold and on what sample size? REQ-KNW-148 (calibration cadence, not in this epic) would own the recurring part.
- Risk: each run costs a model call. Five runs over seven cases is 35 investigations plus judge calls. Cost per run comes from M13-04.
- Risk: Loki time windows (see `docs/history/loop/TEST_DISPUTES.md`, A3). Runs must use fixed windows from the case, not "now".
- Soft link: M07-04 (causal-chain output from live runs); until then the scorer runs only on recorded result files, and the report says so.
