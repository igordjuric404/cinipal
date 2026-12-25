---
id: M01-02
title: Durable investigation workflow and step records
epic: M01
priority: P0
status: todo
size: M
depends_on: [M01-01]
reqs: [REQ-ENG-128, REQ-ENG-130]
---

## Goal

Run each investigation loop as a sequence of recorded steps using **DBOS Python** (MIT) backed by the existing Postgres database (D4 / D25), so that another worker can recover the workflow, replay its completed steps from DBOS checkpoints, and rebuild a partially finished safe step after clearing its earlier rows — while keeping Cinipal's own evidence ledger and the never-redispatch-an-unknown-write rule on top.

## Current state

- `connector/app/flow.py` `channel_queue()` (about line 108): one `ThreadPoolExecutor(max_workers=1)` per channel, in memory. Work queued there is lost on restart.
- `flow.py` `run_agent()` / `submit_agent()` / `_run_queued()` (about lines 115 to 150): each turn is one `docker run` (`connector/app/agent.py` `run_turn`), retried in `_run_queued` with `RETRY_DELAYS = (10, 30)` on rate-limit errors.
- `container_name()` in `agent.py` uses an in-memory counter `self.turn_numbers` (`flow.py` `next_container`). After a restart the counter starts again.
- No step rows exist. A retry starts a new container and a new session, and the rows the failed attempt wrote (events such as `root_cause_posted`, `fix_proposed`) stay in the log.

## Scope

- New `connector/app/workflow.py`: implement the investigate loop (`investigate`, `propose`, `verify`, `runbook`) and the ask loop as **DBOS Python** (`dbos`, MIT) durable workflows (`@DBOS.workflow()`, `@DBOS.step()`, Postgres-backed DBOS system tables on the existing Postgres instance — no second datastore, D4 / D25). Use a DBOS `Queue` with per-investigation concurrency/deduplication (one active run per investigation; parallel sub-agent tests get their own lane).
- Keep Cinipal's own step/evidence ledger (`step_runs` / `evidence` rows carrying `step_run_id`, linked to the DBOS workflow ID) so Cinipal's audit and citation views do not depend on DBOS internal tables.
- Replay and unknown-write rule (D18): DBOS skips completed steps on recovery. Before calling any external write, Cinipal durably claims dispatch for its action ID and records dispatch state in Postgres; a recovered worker treats a dispatch with no recorded outcome as uncertain and hands it to M03-08 for reconciliation — it never redispatches an unknown write.
- Clear-before-retry: before replaying a safe step, delete its failed attempt's rows from `events`, `ledger_entries` and `proposals` in the same transaction as the new `step_runs` row (REQ-ENG-130). Never delete an action or dispatch record needed for deduplication or reconciliation.
- Replace `channel_queue()` / `_run_queued()` with DBOS workflow/queue submission. Keep `make_input()` semantics: the input is built when the step's turn comes, after the earlier step's session is known.
- Container names derive from `(workflow/job id, step name, attempt)`, not from an in-memory counter.

## Acceptance criteria

- [ ] A workflow submitted to the DBOS queue is executed by exactly one worker when two worker processes run against Postgres (integration check in `scripts/state_check.py`).
- [ ] After a worker is killed mid-workflow, another worker recovers it from DBOS Postgres state and skips every completed step (no second `root_cause_posted` event for the same step).
- [ ] A step that failed half-way has its written rows deleted before its retry; a unit test shows the row count of that `step_run_id` is zero before the retry starts.
- [ ] Two workflows of the same investigation never run at the same time (per-investigation concurrency/lock test).
- [ ] A stale worker cannot claim dispatch or persist a result. If the target accepts a fix and the worker dies before Postgres records success, the replacement records an unknown outcome for reconciliation and does not send a second write.
- [ ] Container names are unique across restarts (`cinipal-agent-<channel>-<step>-<attempt>`), and an old container with the same name is still removed before a run (existing behaviour in `agent.run_turn`).
- [ ] The investigate turn still posts the root cause and the fix proposal in the same order as before (locked e2e happy path).

## Tests

- Unit tests in `tests/` with an in-memory job store: replay skips `done` steps, clear-before-retry deletes exactly the failed attempt's rows, lease expiry reclaims a job.
- New unlocked `scripts/state_check.py` with real Postgres: two worker processes, kill and reclaim, advisory lock.
- Locked e2e (`make e2e AGENT=replay`) must pass without edits. `agent/fixtures/` stays as it is.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-128 | The system shall run each investigation loop as a durable workflow whose event history another worker can replay to resume. | T |
| REQ-ENG-130 | The system shall clear a partially completed step's written rows before a retry rebuilds that step. | T |

## Notes

- Decision D4 / D25 ([DECISIONS.md](../../DECISIONS.md)): uses **DBOS Python** (MIT) on Postgres rather than a hand-rolled `SKIP LOCKED` worker loop or Temporal.
- **Migration note:** `M01-02` is first in the local build queue and may already be built against the earlier hand-rolled spec. Moving `M01-02` onto DBOS Python must happen **before `M01-04` starts**, so `M01-04` and `M15-05` build directly on DBOS.
- Update `judge.py` and `runbook.py` to use investigation-scoped state and keep one turn at a time per investigation without serializing unrelated threads in a channel.
- Cross-epic: M01-03 (per-call retry), M01-04 (background tasks and crash recovery on DBOS), M03 (approval waits are steps), M07 (parallel sub-agents later run as sibling steps), M15-05 (DBOS scheduled workflows).
