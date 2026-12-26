---
id: M15-05
title: Worker schedules - store, durable scheduler, Slack create/list/edit/delete
epic: M15
priority: P1
status: done
size: M
depends_on: [M01-01, M01-02, M15-04]
reqs: [REQ-WF-059]
---

## Goal

Let a user create, list, edit and delete the Worker's own schedules from Slack, store them in Postgres, fire them from a durable scheduler that survives restarts, and have the Worker ask a question when a time or timezone is ambiguous.

## Current state

- No schedule table and no scheduler exist. The only timers are in-process (the judge hang timeout in `connector/app/judge.py`), and they do not survive a restart.
- The per-channel turn queue in `connector/app/flow.py` (`channel_queue`, `_run_queued`) runs one turn at a time per channel and can run a scheduled turn once a scheduler exists.
- Turns run through `connector/app/agent.py` `run_turn` with a per-turn container. The turn set is fixed to investigate, verify, ask and runbook (`agent/prompt-*.md`, `agent/schema-*.json`).
- Gap note: needs a schedule table and a durable scheduler (the workflow gap map's top gap 3).

## Scope

- Table `schedules` (M01): `id`, `org_id`, `worker_id` (from M15-04), `channel_id`, `created_by`, `kind` (once or recurring), `run_at`, `every` (integer), `unit` (hour or day), `timezone` (IANA name), `instructions` (text), `status` (active, paused, deleted), `next_run_at`, `last_run_at`.
- Scheduler (D4 / D25): use **DBOS Python** scheduled workflows / durable timers on Postgres (`connector/app/scheduler.py`) instead of building a second hand-rolled `SELECT ... FOR UPDATE SKIP LOCKED` scheduler loop. DBOS triggers the tick/workflow durably across restarts; the workflow reads due `schedules` rows, advances `next_run_at` in the same transaction, and enqueues the `schedule` turn with an idempotency key so a fired schedule runs once and only once.
- New agent turn `schedule`: `agent/prompt-schedule.md` and `agent/schema-schedule.json`. Output is either `{action: create|list|edit|delete, ...}` or `{ask: "<question>"}` when the time or timezone is ambiguous. The connector writes rows only after the turn returns; the agent never writes.
- Slack entry: `@Cinipal` in the channel with the schedule request. A new `schedule` turn is run; list, edit and delete use the same turn plus Block Kit buttons for confirm.
- Ownership: the creator or an admin may edit or delete. Other members get a refusal.
- Every change writes an event with the user id.
- Image build: prompt and schema changes need `make build`; the turn name is added to the consistency lists in `tests/test_consistency.py` if that test enumerates turns.

## Acceptance criteria

- [ ] A user can create a one-time schedule and a recurring schedule in hours or days from Slack; each row has `org_id`, timezone and `next_run_at` (REQ-WF-059).
- [ ] A user can list, edit and delete schedules of their own Worker; a schedule of another Worker cannot be changed (REQ-WF-059).
- [ ] An ambiguous request ("every Monday" with no timezone) returns a question and creates no row (REQ-WF-059).
- [ ] A due schedule fires once, and only once, after a connector restart (test kills the scheduler between claim and enqueue and checks there is no duplicate).
- [ ] A fired schedule runs a turn with the channel context and posts its result in the channel.
- [ ] Deleting a schedule stops future runs; a run already queued and not started is cancelled.
- [ ] Recurring times are computed in the stored timezone across a daylight-saving change (test).

## Tests

- New unit tests `tests/test_schedules.py`: next-run computation (hour and day, DST), schema validation of `schedule` output, ambiguity handling with a fake turn result, ownership checks. No network.
- Scheduler durability tested against a real Postgres in a new integration script `scripts/schedule_check.py` (unlocked), run through the compose mount pattern in `CLAUDE.md`, verifying DBOS scheduled execution and single-fire idempotency across restarts.
- `make test` and `make lint` green. `e2e/` is locked and is not edited.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WF-059 | A user can create, list, edit, and delete the Worker's own schedules, and the Worker asks when a time or timezone is ambiguous. | T |

## Notes

- Split point if this runs over 5 days: (a) store and scheduler with the claim test, then (b) the Slack create, list, edit and delete flow.
- Question: may a non-creator member edit a schedule of the channel's Worker? Default here: no, except admins. **Default (applies unless the owner objects):** no; admins only.
- Question: is a schedule's turn allowed to open an investigation? The spec says schedules wake a Worker with full channel context. This ticket posts results only, and leaves investigation-opening schedules to M15 follow-up work. **Default (applies unless the owner objects):** no; schedules post results only.
- Expiry rules for recurring schedules (spec A2.5) are not in WF-059 and are out of scope.
- Soft link: M02-05 (tool server reads for the schedule turn); until then the turn has no tools and returns only its create, list, edit, delete or ask result.
