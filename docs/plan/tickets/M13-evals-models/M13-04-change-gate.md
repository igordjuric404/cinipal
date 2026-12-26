---
id: M13-04
title: Change gate on quality, cost and latency
epic: M13
priority: P1
status: done
size: M
depends_on: [M13-03, M12-03]
reqs: [REQ-ENG-180, REQ-ENG-181, REQ-KNW-146, REQ-KNW-152, REQ-KNW-098]
---

## Goal
Make every change to an agent prompt, schema, model setting, critical-path code or knowledge file run the eval set first, and reject the change when quality regresses, cost rises materially, latency rises materially, or a better available model was ignored.

## Current state
- `Makefile` `gate` target (line 95) runs `lint`, `test`, the e2e tests and `demo-ready`. None of them scores quality, cost or latency.
- `.github/workflows/ci.yml` job `checks` runs `make lint`, `make test` and `shasum -a 256 -c e2e/LOCK.sha256`. No model credentials exist in CI, so no model-backed check runs there.
- `events.jsonl` (connector-data) records `agent_started` and `agent_finished` (`connector/app/flow.py`, lines near 254 and 417). Time to root cause is not recorded. Token use and cost are dropped: `agent/bin/cinipal-agent` `finish()` keeps only `session_id` and `structured_output` from the `result` line. (Check the field names of the Claude Code result line in a real run before relying on them.)
- The model is one value for every turn: `--model "${AGENT_MODEL:-sonnet}"`. No per-turn or comparison setting exists.
- `kb/` changes reach the volume at connector restart (`connector/app/kb.py` `seed()`), with no test run.

## Scope
- Usage capture: `agent/bin/cinipal-agent` adds a `usage` object (input, output, cache tokens and `total_cost_usd` if present in the result line) to the `cinipal_result` line. Connector stores it on `agent_finished`. Rebuild the agent image after the change (`make build`).
- Latency: `evals/latency.py` computes alert-to-root-cause time from the stand-in incident time and the `agent_finished` event, for each run.
- `evals/thresholds.yaml`: quality (pass-rate floor; maximum drop versus baseline), cost (maximum increase, percent), latency (maximum increase at p50 and p90, percent). A cost cut that slows p90 by more than the latency limit fails (REQ-KNW-152).
- `evals/baseline.json`: the last accepted run per case. Written only by `make eval-baseline`, and meant to be committed in a reviewed change, never by a run.
- `evals/critical.yaml`: lists the critical-path files (`agent/prompt-*.md`, `agent/schema-*.json`, `agent/bin/cinipal-agent`, `connector/app/flow.py`, model settings) and the turns they affect.
- `evals/gate.py`: diffs the change against the baseline commit, selects the eval cases that cover the changed files (a `kb/runbooks/<id>.md` change selects cases whose `runbook` front matter names it), compares run results with thresholds, and exits 1 on any regression.
- Model comparison (REQ-ENG-181, D25): run the candidate-model matrix from `evals/models.yaml` through **Promptfoo** with Cinipal's custom provider (from M13-03). The gate fails when a listed model has a better score or lower cost at equal quality and was not evaluated in the same run. Enforce the Codex benchmark guard (D23/D24: never run evals/benchmarks on Codex).
- Wiring: `make eval-gate` added to `gate`; a CI job `offline-gate` runs Cinipal's offline code-hash gate (`evals/gate.py --offline`) against the recorded results committed under `evals/results/` (no model call).

## Acceptance criteria
- [ ] `usage` appears on the `cinipal_result` line in replay mode (fixture-free test with a fake `claude` output).
- [ ] A prompt change that lowers pass rate below the floor makes `gate.py` exit 1 (test with recorded results).
- [ ] A cost increase above the limit fails; an increase within the limit passes.
- [ ] A latency increase at p90 above the limit fails, even when cost falls.
- [ ] A change to only `kb/runbooks/db-pool.md` selects only the cases with `runbook: db-pool`.
- [ ] `make eval-baseline` is the only writer of `evals/baseline.json`; a gate run never changes it (test).
- [ ] `make gate` runs `eval-gate`; CI `offline-gate` job passes on the committed recorded results.
- [ ] No change to `agent/fixtures/` or `e2e/` (the agent's replay fixtures are not edited).

## Tests
- Unit (`tests/test_eval_gate.py`, `tests/test_usage.py`): gate decisions on fixture result files kept under `tests/fixtures/eval/`; usage parsing on a recorded result line; changed-file selection on a temp git repo.
- CI: the `offline-gate` job (no secrets).
- New unlocked live check: `make eval-gate BASE=<commit>` before a real change ships (manual, needs a model).

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-180 | The system shall run an eval set against every change to an agent before the change ships. | R,T |
| REQ-ENG-181 | The system shall reject a change to a critical-path agent that regresses quality, costs materially more, becomes slower, or ignores a better available model. | R |
| REQ-KNW-146 | Gate every change to agents, models or architecture on eval results showing no quality regression, no material cost increase and no slowdown. | R |
| REQ-KNW-152 | Measure latency as an eval dimension, and reject a cost cut that makes investigations materially slower. | R |
| REQ-KNW-098 | Validate changes to environment knowledge through the same eval pipeline used for the agent. | R |

## Notes
- REQ-ENG-181 depends on REQ-ENG-186 (M13-03) and on REQ-ENG-168 (cost per run, M12). Cost numbers here come from `usage`; M12 owns the billing view.
- Gap-map note: "No quality metrics or thresholds."
- Waits on decision D17 ([DECISIONS.md](../../DECISIONS.md)): CI has no model credentials and the e2e gate needs Slack. Should the full eval run before merge on a developer machine, with results committed under `evals/results/`, or on a self-hosted runner with a key? This decides whether "before it ships" is enforced or only recorded.
- Waits on decision D17 ([DECISIONS.md](../../DECISIONS.md)): What are the numeric limits (quality drop, cost %, latency %)? The spec gives none. Proposed starting values go in `thresholds.yaml` and need owner sign-off.
- Waits on decision D17 ([DECISIONS.md](../../DECISIONS.md)): "Ignores a better available model" needs a rule for what counts as better. Is it score first, then cost?
- Risk: a repeated-run gate with N=5 and seven cases is noisy. Thresholds must be wider than the interval from M13-03, or the gate will flap.
- Risk: the change selection depends on git history. The gate must refuse to run on a dirty tree.
- Dependency: M12 is replaced by M12-03 (usage ledger and per-turn cost). The usage capture in Scope is M12-03's work; build it once.
