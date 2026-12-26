---
id: M12-07
title: Behaviour at the cap for running work and paging
epic: M12
priority: P1
status: done
size: S
depends_on: [M12-06]
reqs: [REQ-GOV-217, REQ-VIS-120, REQ-VIS-108, REQ-VIS-107, REQ-WF-011]
---

## Goal

Make sure a limit never stops running work, follow-ups or reading. When the automated class is at its cap, alerts skip the analysis and go to escalation or paging, so the on-call still gets paged.

## Current state

- Only time caps stop turns: `TIMEOUT` (`connector/app/agent.py` line 14, `AGENT_TURN_TIMEOUT`, default 300 s) and `ASK_TIMEOUT` in `flow.py`.
- The judge cap gates new starts only. `judge.py` `abort_run` (line 740) ends the fake incident on hang or cooldown, not because of a cap.
- There is no paging path or escalation path yet. M08 builds the paging adapters.

## Scope

- Rule: only `check_before_start` (M12-06) can refuse, and it runs only at start. No limit code path calls `abort_run`, cancels a future or signals a container.
- Read paths (past investigations, event reads) never call the limit check.
- Cap routing: a function `analysis_route(trigger)` that returns `analyze` or `escalate(reason=limit_reached)` when the auto class has no headroom. Until M08 exists, `escalate` posts the escalation line in Slack and writes an event; M08 swaps in the paging adapter.
- Only the existing turn timeouts (`AGENT_TURN_TIMEOUT`, `ASK_TIMEOUT`) stop a running turn.

## Acceptance criteria

- [ ] Setting a limit to 0 while an investigation runs leaves its turn running to completion; a test with a fake runner sees no signal (REQ-GOV-217, REQ-VIS-108).
- [ ] A follow-up ask and a read of a past investigation succeed while the owner's limit is exhausted (REQ-VIS-120).
- [ ] When the auto class is at cap, an alert skips the investigate turn, the escalation runs with reason `limit_reached`, and no agent container starts (REQ-VIS-107, REQ-WF-011).
- [ ] A grep-based test confirms no module under the limits code imports or calls `abort_run`, `cancel` or `kill`.

## Tests

- Unit: the running-turn regression with a fake runner and a limit change in mid-run.
- Unit: `analysis_route` over headroom states for the auto class.
- Unit: the follow-up path skips `check_before_start`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-217 | Traversal shall never stop a running investigation because a limit was reached. | T |
| REQ-VIS-120 | Reaching a limit shall not stop running investigations, follow-ups or reading past investigations. | T |
| REQ-VIS-108 | Work already running when a cap is reached shall finish. | R,T |
| REQ-VIS-107 | On-call paging shall continue when any cap is reached, skipping only the analysis it would otherwise run first. | R |
| REQ-WF-011 | Resolve escalates immediately without investigating when the credit limit has been reached. | R |

## Notes

- Depends on M08 for the paging adapter and escalation criteria. This ticket ships the routing and a Slack stub so the rule is tested now.
- Waits on decision D16 ([DECISIONS.md](../../DECISIONS.md)): When the auto cap is reached, should the alert channel still get the raw alert text, so the on-call can act? This ticket assumes yes.
- The judge's `abort_run` on hang stays. It is a timeout, not a limit.
- Soft link: M08-08 (paging adapter for the escalate route); until then escalate posts the Slack line and writes an event, as above.
