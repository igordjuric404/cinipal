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

Run each investigation loop as a sequence of recorded steps on a Postgres-backed job queue, so that another worker can claim the job, replay its completed steps from the ledger, and rebuild a partially finished step after clearing its earlier rows.

## Current state

- `connector/app/flow.py` `channel_queue()` (about line 108): one `ThreadPoolExecutor(max_workers=1)` per channel, in memory. Work queued there is lost on restart.
- `flow.py` `run_agent()` / `submit_agent()` / `_run_queued()` (about lines 115 to 150): each turn is one `docker run` (`connector/app/agent.py` `run_turn`), retried in `_run_queued` with `RETRY_DELAYS = (10, 30)` on rate-limit errors.
- `container_name()` in `agent.py` uses an in-memory counter `self.turn_numbers` (`flow.py` `next_container`). After a restart the counter starts again.
- No step rows exist. A retry starts a new container and a new session, and the rows the failed attempt wrote (events such as `root_cause_posted`, `fix_proposed`) stay in the log.

## Scope

- New `connector/app/workflow.py`: a `Workflow` with named steps for the investigate loop (`investigate`, `propose`, `verify`, `runbook`) and the ask loop. Each step has a `step_run_id` and status `started | done | failed`.
- Table `jobs(id, org_id, investigation_id, kind, state, attempt, leased_by, lease_until, payload jsonb, created_at)`. Claim with `SELECT ... FOR UPDATE SKIP LOCKED`. One active job per investigation: advisory lock on the investigation ID. Use the current lease and attempt as a fencing token; reject dispatch or state changes from a stale worker.
- Table `step_runs(id, org_id, job_id, step name, attempt, state, started_at, finished_at)`. Event rows and ledger rows written by a step carry its `step_run_id` (column added in M01-01).
- Replay: skip completed steps and rebuild only safe-to-retry work. Before calling an external write, durably claim dispatch for its action ID and record dispatch state under the current lease. A subsequent worker treats a dispatch with no recorded outcome as uncertain and hands it to M03-08 for reconciliation; it never resends it.
- Clear-before-retry: before replaying a safe step, delete its failed attempt's rows from `events`, `ledger_entries` and `proposals` in the same transaction as the new `step_runs` row (REQ-ENG-130). Never delete an action or dispatch record needed for deduplication or reconciliation.
- Replace `channel_queue()` / `_run_queued()` with job submission and a worker loop (`connector/app/worker.py`). Keep `make_input()` semantics: the input is built when the step's turn comes, after the earlier step's session is known.
- Container names derive from `(job id, step name, attempt)`, not from an in-memory counter.
- Blueprint decision 4 (Postgres queue or Temporal) is still open: this ticket implements the Postgres option. See Notes.

## Acceptance criteria

- [ ] A job submitted to the queue is claimed by exactly one worker when two worker processes poll (integration check in `scripts/state_check.py`).
- [ ] After a worker is killed mid-job, another worker claims it after `lease_until` and skips every `done` step (no second `root_cause_posted` event for the same step).
- [ ] A step that failed half-way has its written rows deleted before its retry; a unit test shows the row count of that `step_run_id` is zero before the retry starts.
- [ ] Two jobs of the same investigation never run at the same time (advisory lock test).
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

- Waits on decision D4 ([DECISIONS.md](../../DECISIONS.md)): Confirm the Postgres queue (blueprint decision 4, option 1). If Temporal is chosen, this ticket is replaced by a Temporal worker and M01-03 and M01-04 need new designs.
- Update `judge.py` and `runbook.py` to use investigation-scoped state and keep one turn at a time per investigation without serializing unrelated threads in a channel.
- Cross-epic: M01-03 (per-call retry), M01-04 (background tasks reuse the job table), M03 (approval waits are steps), M07 (parallel sub-agents later run as sibling steps).
