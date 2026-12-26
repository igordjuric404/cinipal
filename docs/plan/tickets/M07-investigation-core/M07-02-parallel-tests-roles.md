---
id: M07-02
title: Parallel hypothesis tests and investigator roles
epic: M07
priority: P1
status: done
size: M
depends_on: [M07-01, M02-05]
reqs: [REQ-ENG-051, REQ-ENG-058]
---

## Goal
Test each open hypothesis in its own parallel run against the available data, and split the investigation into the
investigator, verifier and communicator roles so each one has a clear job and tool scope.

## Current state
- One sequential Claude session per turn: `agent/bin/cinipal-agent` runs `claude` with Bash, Read, Grep, Glob, and
  `--permission-mode dontAsk`. Turns are `investigate`, `verify`, `ask`, `runbook` (`agent/prompt-*.md`).
- `connector/app/agent.py` `run_turn` runs one container per turn; `connector/app/flow.py` `run_agent` runs one turn
  at a time per channel (single-worker queue).
- Data sources are only Loki (`agent/bin/cinipal-logs`) and Prometheus (`agent/bin/cinipal-metrics`). No traces,
  no deploy data, no code source (gap map 03, ENG E4).
- No separate verifier or communicator. The `verify` turn only runs after a fix (`prompt-verify.md`).

## Scope
- Connector side (`connector/app/flow.py`): a new turn `test` that takes one hypothesis id and its data scope and
  returns `{hypothesis_id, status, evidence[], reason}`. Launch one container per open hypothesis, all started at the
  same time, bounded by a concurrency limit from config (`INVESTIGATE_MAX_PARALLEL`, default 3).
- Each test run is a child run with its own id (`parent_investigation_id`, `child_run_id` in the DB, M01 durable runs).
- Agent side: `agent/prompt-test.md`, `agent/schema-test.json`; `agent/bin/cinipal-agent` accepts the new turn name.
- Roles as config and prompt split: investigator (current `investigate`), verifier (M07-03), communicator
  (posts stakeholder status lines while running, reads the same status message as `status_message` today).
- Data scope per test: metrics, logs now. The traces, deploy and code kinds are declared in the schema as
  `unavailable` and reported as such until M09 connectors exist.
- Child runs are collected at the parent's next decision point (the parent waits for all children of one round).

## Acceptance criteria
- [ ] For an investigation with N open hypotheses, N test runs start within the same second and run concurrently (a test asserts overlap of start/end times).
- [ ] Concurrency never exceeds `INVESTIGATE_MAX_PARALLEL`.
- [ ] Each test run returns a result that updates the matching `hypotheses` row (status and reason) through M07-01.
- [ ] A failed child run marks its hypothesis `open` with reason "test failed" and does not fail the investigation.
- [ ] Data sources without a connector (traces, deploys, code) are reported as `unavailable` in the test result, never as "no data".
- [ ] The investigator, verifier and communicator roles each have their own prompt file and tool list; a test checks that the communicator cannot call the query helpers.
- [ ] The existing single `investigate` path still works when `INVESTIGATE_MAX_PARALLEL=1` (happy path unchanged).

## Tests
- Unit: scheduler test with fake runner: concurrency cap, all children collected, failure isolation.
- Unit: tool-list test per role (the communicator has no query tool).
- Unit: `unavailable` status for sources with no connector.
- Live check (new unlocked script, `scripts/parallel_check.py`, run with the `scripts/` mount): one demo incident, two hypotheses, two child runs overlap in the event log. Not in `e2e/` (locked).

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-051 | The system shall test each hypothesis in parallel against metrics, logs, traces, deploys and code. | R,T |
| REQ-ENG-058 | The system shall organize its investigation team into investigator, verifier and communicator roles. | R |

## Notes
- Cost: each parallel run is a model call. The cost per investigation must be measured (M12) before parallel mode is the default.
- Cross-epic: REQ-ENG-051 needs traces, deploy and code connectors (M09) to be complete. This ticket ships the parallel mechanism with metrics and logs only.
- REQ-ENG-062 (communicator posts stakeholder updates) and REQ-ENG-063 (planner assigns hypotheses) are not in the M07 input; the communicator role here covers only the status line work.
- Waits on decision D4 ([DECISIONS.md](../../DECISIONS.md)): Should parallel tests run in the M01 job queue or in the existing per-channel queue? The per-channel queue serialises turns; a parallel test must not wait behind another turn of the same channel. Decide before the build.
- The locked `e2e/` suite and `agent/fixtures/` do not cover a `test` turn; the replay fixtures must not be changed.
