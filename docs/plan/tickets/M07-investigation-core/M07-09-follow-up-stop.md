---
id: M07-09
title: Follow-up on a thread and stop with findings
epic: M07
priority: P1
status: done
size: M
depends_on: [M07-02, M01-04]
reqs: [REQ-ENG-101, REQ-ENG-109]
---

## Goal
A follow-up question in an investigation's thread or web session continues the same investigation, and a stop command
cancels all in-flight work and finalises the investigation with the findings so far.

## Current state
- Mentions in incident channels run the `ask` turn on the same session (`connector/app/flow.py` `on_mention` and `answer_question`, around lines 440 to 540). Plain thread replies are ignored.
- No web session. No user stop.
- `connector/app/agent.py` `run_turn`: a timeout kills the container (`docker kill`, `proc.kill`). A killed turn keeps no findings (`result` is None, returns `ok: False`).
- Sessions are restored from the event log at start (`flow.py` `restore`).

## Scope
- Thread replies: `on_message` handles `thread_ts` replies in an incident channel as follow-ups (same path as `on_mention`, reusing the investigation's session). Ignore bot messages as today.
- Web session: the follow-up API `POST /api/v1/investigations/{id}/followups` (body: `question`, `asked_by`) uses the same `ask` turn; M04 supplies the UI.
- Stop: `POST /api/v1/investigations/{id}/stop` and a Slack "Stop" button on the running status message. Stop sets a `stop_requested` flag in the DB, kills the running container (`docker kill` on the name from `container_name`), cancels queued turns of the channel (the single-worker queue in `flow.py`), and asks the agent for a final result from the last state.
- Finalise: write a `final_findings` revision (M07-07) and a `stopped` status on the investigation. Child runs of M07-02 are cancelled through the same signal.
- Sandbox release: the container is removed (`--rm` already in `docker_command`); the volume `cinipal-agent-state-<id>` is kept so follow-ups can resume.

## Acceptance criteria
- [x] A thread reply to the investigation's root cause message runs the `ask` turn and posts the answer in that thread (test with a fake Slack client).
- [x] A follow-up on a failed or stopped investigation runs in the requester's own copy (REQ-ENG-102 is not in scope; this ticket just does not break).
- [x] A stop while a turn runs kills its container within 10 seconds and cancels the queued turns of that channel (integration test with a sleeping fake agent).
- [x] After a stop, the investigation has status `stopped` and a `final_findings` revision with whatever the report held.
- [x] A stop when nothing runs returns "nothing to stop" and changes nothing.
- [x] Follow-ups still work after a stop (the stopped investigation accepts questions).

## Tests
- Unit: thread-reply routing with a fake client; stop state machine.
- Unit: queue cancellation drops queued turns, keeps the running one until killed.
- Integration (unlocked new script `scripts/stop_check.py`): start an investigation, stop, check status and revision.
- Do not change the locked `e2e/` scripts or `agent/fixtures/`.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-101 | The system shall continue an investigation when a user asks a follow-up in its thread or web session. | R,T |
| REQ-ENG-109 | The system shall cancel all in-flight work, propagate cancellation to child tasks, release the sandbox, close the transcript, notify watchers, and finalize with the findings so far when a stop is issued. | T |

## Notes
- Steer (ENG-105, mid-run context) and Reinvestigate (ENG-112) are not in the M07 input; they build on this stop mechanism.
- "Close the transcript" and "notify watchers" depend on M06 (audit) and M11 (SSE), so they are only partly done here.
- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): Should a stop also be allowed from Slack for any user, or only the requester and admins? The spec is silent; the current approve rule (any non-bot user) is a risk here.
- Depends on M01 for durable stop state across restarts.
