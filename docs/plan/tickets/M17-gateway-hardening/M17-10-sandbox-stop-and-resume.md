---
id: M17-10
title: Sandbox stop and resume
epic: M17
priority: P1
status: todo
size: M
depends_on: [M01-02]
reqs: [REQ-DEP-206, REQ-DEP-180]
---

## Goal

Let a person stop an in-flight investigation turn: cancel the container, propagate to any sub-agents, release the sandbox, close the transcript and report the end reason. Make the per-investigation sandbox filesystem persist and resume after a restart or standby.

## Current state

- `connector/app/agent.py`: `container_name` (line 25), `docker_command` (line 30), `run_turn` (line 44) with an inner `kill()` (line 66). Kill is used on timeout; no user stop exists.
- Incidents end and post an ended message (`connector/app/judge.py`, `connector/app/flow.py` `on_judge_end`, `_ended_text`). Nothing stops an in-flight agent turn.
- Each channel has a session volume `cinipal-agent-state-<channel id>` (`agent/bin/cinipal-agent`, `CLAUDE.md` State). It persists across restarts but there is no standby or resume policy.
- Sub-agents do not exist yet (M07).

## Scope

- Stop control: `POST /investigations/{id}/stop` on the connector (and a Slack "Stop" button on the status message). It writes a `stop_requested` row (M01), then calls `kill()` on the turn's container by name.
- Propagation: the stop is passed to every sub-agent container of the investigation (M07 naming scheme, `<container>-sub-<n>`), killed in the same call.
- Release: the sandbox volume is kept; the container and its network are removed; the transcript (events) is closed with `ended` and an end reason (`stopped_by_user`, `timeout`, `error`, `completed`).
- Resume: a stopped or idle investigation resumes from its session volume on the next follow-up. The resume reads `session_id` from the event log or table, as `restore()` does today.
- Standby: after a fixed idle period (owner sets it, default 30 minutes) the session volume is detached and reattached on the next turn, with no state loss.
- Audit: the stop request and the end reason are written with the actor id.

## Acceptance criteria

- [ ] REQ-DEP-206: a stop during a fake long turn kills the container and the end reason `stopped_by_user` is recorded (test with fake Docker client).
- [ ] REQ-DEP-206: stop propagates to every sub-agent container of the investigation (test with three fake sub-agents).
- [ ] REQ-DEP-206: the sandbox and network are released and the transcript is closed (test checks the removal calls).
- [ ] REQ-DEP-180: the session volume contents are unchanged after a connector restart (test on the volume name rule and the resume path).
- [ ] REQ-DEP-180: after an idle period the next follow-up resumes the same session id (test with fake clock).
- [ ] A stop by a user who is not allowed to follow up on the session is refused (uses the M15-02 check).

## Tests

- New unit tests `tests/test_stop_resume.py`: fake Docker client, fake clock, fake session store. No network.
- `make test` and `make lint` green.
- Live check `scripts/stop_check.py` (unlocked) starts a real turn and stops it. Run by the owner. `make e2e-agent` is locked and is not changed.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-206 | Traversal stop shall cancel in-flight work, propagate cancellation to sub-agents, release the sandbox, close the transcript and report the end reason. | T |
| REQ-DEP-180 | Resolve agents shall run in a sandboxed filesystem that persists across restarts and resumes after standby. | R |

## Notes

- Shares the stop path with M17-05 (drain on SIGTERM). Build the cancel here; M17-05 calls it.
- Depends on M07 for sub-agents. Before M07, the propagation test covers the single container only.
- Question: is the standby period a product setting or an operator setting? Default here: operator setting. **Default (applies unless the owner objects):** operator setting.
- Soft link: M07-02 (sub-agent containers for propagation); until then the propagation test covers the single container, as above.
