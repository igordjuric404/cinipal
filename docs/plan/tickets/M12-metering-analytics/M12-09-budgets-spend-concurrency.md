---
id: M12-09
title: Triage and deep budgets, per-run spend caps and org concurrency
epic: M12
priority: P1
status: review
size: M
depends_on: [M01-01, M08-05, M12-03, M12-05]
reqs: [REQ-ENG-038, REQ-ENG-039, REQ-ENG-049, REQ-VIS-135]
---

## Goal

Add the triage and deep investigation budgets, the per-run and per-org spend caps that pause a run at its limit, and an org-wide limit of 15 running sessions.

## Current state

- No budgets, no depth modes (triage, deep, Adaptive) exist yet. M07 and M13 build depth; M08 builds triage.
- `flow.py` `channel_queue` (lines 108-112) gives one worker per channel. There is no org-wide limit on running sessions.
- No spend tracking: the cost from M12-03 is the input.

## Scope

- Budgets as counters: `triage` 250 per rolling hour and 750 per day; `deep` 30 per rolling hour and 100 per day. Charged per triage run (M08) and per deep run (M07).
- Adaptive: a run charges the deep budget only if its `escalated` flag is set by the depth selector (M13). Without Adaptive, the normal rule applies.
- Spend caps: `spend_cap_run`, `spend_cap_org` in USD. A run that reaches its per-run cap is paused at the next turn boundary (never mid-turn) with status `paused_spend` and an approval request. Approval resumes it; a rejection ends it as stopped by a person.
- The org cap refuses new runs above the cap; it does not pause running ones.
- Concurrency: count running sessions in Postgres (follow-ups included) per org. Over 15, the API and MCP path returns 429 with `retry_after`; the Slack path posts a busy line. The count drops when a session ends.

## Acceptance criteria

- [ ] Triage refuses above 250 runs in a rolling hour or 750 in a day; deep refuses above 30 per hour or 100 per day (REQ-ENG-038).
- [ ] Under Adaptive, a run is charged to the deep budget only when escalated (REQ-ENG-039).
- [ ] A run that reaches its per-run spend cap pauses at the next turn boundary and asks for approval; the org cap refuses new runs above the cap (REQ-ENG-049).
- [ ] The 16th concurrent running session for an org gets 429 with `retry_after` on the API path; the count drops when a session ends (REQ-VIS-135).
- [ ] No budget or spend action interrupts a turn in progress (test).

## Tests

- Unit: budget counters with a fake clock for the rolling hour and the day.
- Unit: spend pause at a turn boundary with a fake turn sequence; approval resumes; rejection stops.
- Unit: concurrency count with 15 and 16 threads against the in-memory store.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-038 | The system shall enforce separate triage and deep-investigation budgets of 250 per hour and 750 per day for triage, and 30 per hour and 100 per day for deep. | R |
| REQ-ENG-039 | The system shall charge the deep budget under Adaptive only when Adaptive escalates an alert. | R |
| REQ-ENG-049 | The system shall let an organization cap spend per run, per team and per organization, and pause a run that hits its per-run limit until a person approves more. | R |
| REQ-VIS-135 | Each organization shall be limited to 15 concurrent running sessions, counting follow-ups, and an excess request shall return 429 with a retry_after value. | T |

## Notes

- Question: Are the hour budgets rolling or fixed clock hours? This ticket proposes rolling. **Default (applies unless the owner objects):** rolling.
- Question: Does a Slack follow-up count toward the 15 concurrent sessions, given the spec says follow-ups count? This ticket counts them. **Default (applies unless the owner objects):** yes, as the spec says follow-ups count.
- REQ-ENG-049 says the run pauses until a person approves more, while REQ-GOV-217 says a running investigation is never stopped at a limit. The two are reconciled by pausing only between turns, so no turn is cut off; confirm with the owner.
- Triage and deep budgets are rate budgets, not usage limits. They depend on M08 and M07 for the run types.
- Soft link: M07-03 (verified deep run type that charges the deep budget); until then the existing investigate turn is charged to deep.
- Soft link: M03-05 (approval request for paused_spend); until then a paused run posts a plain Slack line and waits for a person.
- Soft link: M01-02 (durable turn-boundary state for the pause); until then the pause state is written to events.jsonl only.
- Team level excluded (no enterprise features).
