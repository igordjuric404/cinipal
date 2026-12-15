---
id: M13
title: Evals and models
phase: 2
priority: P1
status: todo
depends_on: [M07]
---

## Goal
Measure the agent the same way every time: a scored eval set built from human-reviewed incident records, with pass rate, latency and cost reported over repeated runs, and a gate that rejects a change to an agent, model or knowledge file that makes investigations worse, slower or more expensive. Incident self-assessments and postmortems feed the same loop.

## Why
Gap areas: 03 investigation engine (ENG E10, models, depth, evals and latency) and 05 knowledge and learning (KNW E9, learning, reuse and evals). Data-use statements from 02 (DEP) are included because they are P1 items assigned here.

Today the checks are pass or fail: 7 synthetic kinds in `e2e/lib/scenarios.py` (locked), a deterministic component and trigger check in `e2e/lib/diagnosis.py`, and one run per test. There is no judge, no causal-chain score, no confidence interval, no latency or cost record, no self-assessment and no postmortem. See `docs/product/gaps/03-investigation-engine-gaps.md`, `docs/product/gaps/05-knowledge-learning-gaps.md` and `docs/product/gaps/02-deployment-data-security-gaps.md`.

## Child tickets
| id | title | priority | size | depends_on | reqs | order |
|---|---|---|---|---|---|---|
| M13-01 | Data-use statement and no-export check (`dropped`) | P1 | S | — | 0 | 1 |
| M13-02 | Eval case set from human incident records | P1 | M | M06-02 | 2 | 2 |
| M13-03 | Causal-chain scorer and repeated-run statistics | P1 | M | M13-02 | 4 | 3 |
| M13-04 | Change gate on quality, cost and latency | P1 | M | M13-03, M12-03 | 5 | 4 |
| M13-05 | Post-incident self-assessment and repeat-work link | P1 | M | M13-02 | 3 | 5 |
| M13-06 | Postmortem template skill with suggested alerts and tests | P1 | S | M10-06 | 2 | 6 |

Total: 16 live requirements, all P1 (M13-01 is dropped). No P0 items in this epic's input.

## Exit criteria
- [ ] Every synthetic demo kind has an approved case file, and at least two cases come from human incident records with two reviewers each.
- [ ] `make eval` runs the set N times and writes a report with pass rate, 95 percent interval, runs per case, case count, latency and cost.
- [ ] `make eval-gate` rejects a prompt change that lowers quality, raises cost or raises p90 latency beyond the limits in `evals/thresholds.yaml`, and passes a change within them.
- [ ] The chain judge's threshold (0.8) has a calibration record in `evals/calibration.md`.
- [ ] Every investigation posts a self-assessment; its records reach `evals/queue/` as drafts.
- [ ] A repeated alert posts a link to the earlier work and starts no investigation.
- [ ] The postmortem skill exists in `kb/skills/postmortem/` and its suggested alerts cite evidence.
- [ ] `make test`, `make lint` and the locked lock check pass. No locked file was edited.

## Out of scope
The epic's "delivers" line also lists more and multi-hop fault kinds, depth modes (triage, deep, auto), a per-turn model setting and an API key or Bedrock option. None of these has a requirement in this epic's input, so no child ticket covers them. Adding new kinds also needs the locked oracle to change (see Risks). Later P2 and P3 requirements in the same area are not ticketed here: model routing and own-model training (REQ-ENG-164 to 166, 170 to 179), the human grader, recalibration cadence and pairwise Elo (REQ-ENG-184, 185, 187 to 194, REQ-KNW-148), continuous experiments (REQ-KNW-153), and REQ-KNW-137, 139 and 140 (learning reuse across alerts, skills from corrections). Customer-data training items (REQ-ENG-162, 163, REQ-KNW-154, 155) belong to a later data-use epic and are not built here.

Enterprise features (owner decision 2026-12-15): the data-use statement and no-export check (M13-01, REQ-DEP-142 and REQ-DEP-151).

## Risks and open questions
- Waits on decision D5 ([DECISIONS.md](../../DECISIONS.md)): New fault kinds and multi-hop kinds need changes to `e2e/lib/scenarios.py` (locked, `e2e/LOCK.sha256`). The new harness lives in `evals/`, so it can score new cases without touching the lock. Does the owner want the demo kinds extended, or only the human-record cases?
- Waits on decision D2 ([DECISIONS.md](../../DECISIONS.md)): Subscription-only auth. `agent/bin/cinipal-agent` `finish()` rejects any run whose init line says `ANTHROPIC_API_KEY` or `apiKeyHelper`. The epic's "API key / Bedrock option" would need that guard to change. Owner decision needed before that work is planned.
- Waits on decision D17 ([DECISIONS.md](../../DECISIONS.md)): One model for every turn (`AGENT_MODEL`). Per-turn model selection and the model comparison in M13-04 both need a per-turn setting. Which model is the default for the judge and for each turn?
- Waits on decision D17 ([DECISIONS.md](../../DECISIONS.md)): CI has no model credentials. Are eval runs recorded on a developer machine and committed, or run on a self-hosted runner?
- Waits on decision D17 ([DECISIONS.md](../../DECISIONS.md)): Who owns the human incident records and the expert review (M13-02)? Without them, the production intake has no source.
- Cost: five runs over seven cases, plus judge calls and the review turn, is a real subscription and model cost. Budget it before the first full run.
- Flakiness: Loki windows (`docs/history/loop/TEST_DISPUTES.md`, A3). Eval runs must use fixed case windows.
- Dependencies on other epics: M07 (causal chain, citations), M05 (dedupe), M06 (redaction), M10 (postmortem turn, skills), M12 (cost per run).
- Depth modes (triage, deep, auto) are built in M08-04, budgets in M02-11 and M12-09. Per-turn model choice and the API key / Bedrock option wait on tracker decision D2 (`docs/plan/TRACKER.md`).
