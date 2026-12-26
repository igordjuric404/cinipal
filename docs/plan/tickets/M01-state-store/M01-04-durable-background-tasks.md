---
id: M01-04
title: Durable background tasks across restarts
epic: M01
priority: P0
status: done
size: M
depends_on: [M01-01, M01-02, M01-06]
reqs: [REQ-ENG-136]
---

## Goal

Model a background task as a durable row with its sandbox volume and session reference, so that a task parked in standby (for example a verify turn waiting for approval) survives a connector restart and resumes on the same sandbox and memory.

## Current state

- The agent sandbox is the volume `cinipal-agent-state-<channel id>` mounted at `/state` (`connector/app/agent.py` `docker_command`). It holds the Claude Code session.
- `connector/app/flow.py` `restore()` finds the session id from the last `agent_started` event. After a restart, a verify turn uses `--resume` with that id (`agent_resumed` event, about line 396).
- There is no task object. A fix waiting for a click is held only in `self.proposals` (memory) and is lost on restart.
- Background work in the connector (judge timers in `connector/app/judge.py`, runbook drafts in `connector-data/runbook-drafts.json`) keeps its state in files or in memory.

## Scope

- Table `tasks(id, org_id, investigation_id, workflow_id, kind, state, sandbox_volume, agent_session_id, memory_ref, wake_at, created_at, updated_at)`. `state` is `queued | running | standby | done | failed`. `kind` is `verify`, `runbook`, `judge_timer` for now.
- `sandboxes` (from M01-01) is the record that maps a task to its volume. The task keeps the session id; memory is the investigation's `ledger_entries` rows, so no extra memory store.
- Durable execution, standby waits, timers, and crash recovery use **DBOS Python** (MIT, D4 / D25) on Postgres instead of a hand-rolled lease/reclaim loop: `standby` tasks park on DBOS durable events/timers (`DBOS.recv` / `DBOS.sleep` or scheduled wake) waiting for their trigger (approval click, timer); `running` tasks whose worker died are recovered by DBOS workflow recovery on startup. Cinipal's never-redispatch-an-unknown-write rule (D18) applies on top: read-only steps resume automatically, while any step that may have written is marked `failed` for reconciliation and never re-dispatched.
- Move the judge timers and runbook drafts from files to `tasks` and `proposals`. Apply the redaction and cut-over rules from M01-06 before importing them once at start; the JSON files stop being the source of truth.
- Resume path: a verify turn for a task in `standby` runs `claude --resume <agent_session_id>` on `sandbox_volume`, as today, and the task moves to `done` on success.

## Acceptance criteria

- [ ] A task in `standby` survives `docker compose restart connector` and appears in the restored list with the same `sandbox_volume` and `agent_session_id`.
- [ ] After a restart, an Approve click for the parked fix runs the verify turn on the same volume, and the turn reports the same session id (`agent_resumed.session_id` equals the one before the restart).
- [ ] A task whose worker died while `running` is recovered by DBOS on restart and is not run twice (integration/unit test with two workers); an uncertain write step is marked `failed` rather than redispatched.
- [ ] A judge timer that was due while the connector was down fires after the restart (`wake_at` in the past).
- [ ] The runbook draft survives a restart and its sha check still works (existing rule in `runbook.py`).
- [ ] The sandbox volume is not deleted when a task ends; deletion stays a separate, explicit action.

## Tests

- Unit tests in `tests/`: state machine of `tasks`, resume selection, lease expiry, `wake_at` handling with a fake clock.
- New unlocked `scripts/task_restart_check.py`: starts a standby task, restarts the connector container, checks the resumed session id and the single run.
- Locked `e2e/` happy path and runbook checks must stay green; they exercise the same resume path.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-136 | The system shall keep a background task durable across restarts, with its sandboxed filesystem and memory, and resume it from standby. | R |

## Notes

- **Precondition (D4 / D25):** `M01-02` must be on **DBOS Python** before `M01-04` starts. If `M01-02` was already built locally from the earlier hand-rolled spec, migrate `M01-02` onto DBOS first so `M01-04` builds directly on DBOS recovery and durable waits.
- Cross-epic: M10 (memories and knowledge are stored as Postgres rows; the task's memory reference points there), M15 (persistent workers and scheduled tasks build on DBOS and this table), M16 (multi-step plans).
- Question: Should a `running` task whose worker died be retried from its last step, or marked `failed` and shown to the owner? This ticket assumes retry from the last `done` step. **Default (applies unless the owner objects):** resume from the last `done` step only when the next step is read-only; a step that may have written is marked `failed` and shown to the owner.
