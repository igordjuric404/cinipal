---
id: M12-06
title: Pre-start limit check with fail-open
epic: M12
priority: P1
status: todo
size: M
depends_on: [M12-05, M12-04]
reqs: [REQ-ENG-206, REQ-GOV-216, REQ-VIS-119, REQ-WF-179, REQ-WF-180, REQ-VIS-127, REQ-ADM-026]
---

## Goal

Refuse a new investigation when the org limit or the owner's limit for its trigger class has no headroom, before any agent container starts. If the limit cannot be read, run the investigation and never report a limit.

## Current state

- `connector/app/judge.py` `decide()` (line 168) checks busy, cooldown and daily cap for judge starts only.
- `flow.py` `on_channel_created` and `run_incident` (lines 153 and 188) start investigations with no check. `on_mention` (line 443) starts asks with no check.
- There is no limit read path (M12-05 adds it).

## Scope

- `connector/app/limits.py`: `check_before_start(org_id, trigger_class, principal)` returns `allow`, `refuse(reason, scope, window, resets_at)` or `unavailable`.
- Calls: `run_incident`, the mention path when it starts a new investigation, and the start path for API and MCP calls (M11). Follow-ups skip the check (M12-07 enforces this).
- Reservation: the check and the unit insert happen in one transaction with a row lock on the usage counter, so two starts cannot both take the last unit.
- Owner check: a person's limit for the human class, a Worker's limits for the worker class. Auto investigations have no owner, so only the org limit for the auto class applies. Both the org limit and the owner limit must have headroom.
- Refusal: the requester gets an ephemeral Slack message; an auto-triggered refusal posts a short line in the alert channel. Each refusal writes an event `investigation_refused` with the reason.
- Fail-open: a read error or a read longer than 500 ms returns `unavailable`. The investigation runs, an event `limit_check_unavailable` is written, and no limit message is shown.

## Acceptance criteria

- [ ] A new investigation is refused when the org limit or the owner limit has no headroom; the refusal records reason and scope, and no agent turn starts (REQ-ADM-026, REQ-VIS-119, REQ-WF-179).
- [ ] Both the org limit and the member or Worker limit must have headroom; if one fails the start is refused (REQ-GOV-216).
- [ ] A test with a fake runner shows the agent runner is not called on refusal, so the check runs before any container starts (REQ-ENG-206).
- [ ] When a human investigation is requested and the auto class is exhausted, the human start is allowed if the member's human limit has usage (REQ-WF-180).
- [ ] When the limit store raises or times out, the investigation runs, `limit_check_unavailable` is written, and no limit message appears (REQ-VIS-127).
- [ ] The judge's own `decide()` path is unchanged.

## Tests

- Unit: decision matrix over org and owner headroom, both classes, with a fake store.
- Unit: a store that raises and a store that sleeps past 500 ms both return `unavailable` and let the start proceed.
- Unit: a refusal does not call `run_turn`; an allow does.
- Unit: `on_channel_created` and `on_mention` call the check, with fakes for Slack and the runner.
- Live (unlocked, test workspace only): set a 0 limit for a test owner, start an investigation, check that the refusal shows and no agent container starts (`docker ps` count).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-206 | The system shall check the organization-wide limit and the member's limit before starting an investigation, and start it only if both have usage available. | T |
| REQ-GOV-216 | Traversal shall check the organization-wide limit for the investigation type and the limit for the member, service account or Worker, and both must have headroom before a new investigation starts. | T |
| REQ-VIS-119 | Before a new investigation starts, the system shall check the organization limit and the owner's limit, and shall refuse it if either is exhausted. | T |
| REQ-WF-179 | Investigation limits are checked before a new investigation against the organization limit for that type and the limit for the member, service account, or Worker. | T |
| REQ-WF-180 | Reaching the auto-triggered limit does not stop a person whose human-triggered limit still has usage. | T |
| REQ-VIS-127 | If usage limits cannot be read, the investigation shall run and shall not be reported as a limit reached. | T |
| REQ-ADM-026 | Traversal Usage limits shall be checked before a new investigation starts, and a running investigation shall not be stopped when a limit is reached. | T |

## Notes

- Question: Is 500 ms the right read timeout before fail-open? This ticket proposes it; the owner decides. **Default (applies unless the owner objects):** 500 ms, as proposed.
- Waits on decision D16 ([DECISIONS.md](../../DECISIONS.md)): A refused auto-triggered investigation posts a line in the alert channel. Should the on-call still get the alert? M12-07 covers paging; this ticket only posts the refusal.
- Atomic reservation adds a lock on the counter row. This is intentional: the spec requires the limit to hold under concurrent starts.
