---
id: M02-11
title: Investigation budgets and usage limits
epic: M02
priority: P1
status: todo
size: M
depends_on: [M01-01]
reqs: [REQ-INT-291, REQ-INT-292]
---

## Goal

Count investigations in two classes, triage and deep, each with its own hourly and daily budget. Let org admins set the limits under Settings > Usage. Check the budget before an investigation starts.

## Current state

- No metering, counters or usage settings. Every alert channel starts an investigate turn (`connector/app/flow.py` `on_channel_created()`, which calls `agent_turn`), with no limit.
- The judge button has a daily cap (`JUDGE_DAILY_CAP`, default 30, `connector/compose.yml`). That is a separate feature D2 and is not a budget of this ticket.

## Scope

- Postgres table `usage_counters`: `org_id`, `class` (`triage` | `deep`), `window` (`hour` | `day`), `window_start`, `count`, unique on the four columns. Increment in one transaction with the check.
- Default limits (REQ-INT-291): triage 250 per hour and 750 per day; deep 30 per hour and 100 per day. Stored in `org_settings` (`usage_limits` jsonb, one row per org), editable by admins only.
- Class assignment: a turn that only triages (quick classification, no tool writes) is `triage`; investigate and verify turns after an approval are `deep`. Until M07 defines depth modes, use `deep` for `investigate`, `verify`, `ask` and `runbook`, and `triage` for a new turn type named `triage` (not in use yet).
- Check: `budget.check_and_take(org, class, now) -> allowed | refused(window, limit)`. A refused turn posts a message and writes an event; it does not start the agent.
- Settings API: `GET /settings/usage`, `PUT /settings/usage` (admin only). The Settings > Usage page is M04/M12.
- Judge-button cap (`JUDGE_DAILY_CAP`) is left as it is.

## Acceptance criteria

- [ ] Triage and deep counters are separate: 30 deep investigations do not consume triage budget (test).
- [ ] The 31st deep investigation in an hour is refused with the hour window named in the event (test with the default limits).
- [ ] The 751st triage investigation in one day is refused (test, time mocked).
- [ ] A non-admin `PUT /settings/usage` returns 403 (test).
- [ ] A refused investigation does not call `agent_turn` (test with a fake agent).
- [ ] An increment and check are one transaction: two concurrent requests at the limit allow exactly one (DB test).

## Tests

- Unit, `tests/test_budget.py` (new, in-memory store, mocked clock): windows, classes, limits, refusal.
- DB test (after M01): concurrency test for the transaction.
- Locked `e2e/` tests stay unaffected because the default limits are high enough for the test volumes; check this in the run (the judge tests use their own cap).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-291 | Resolve triage investigations shall have separate budgets of 250 per hour and 750 per day, independent of deep investigations at 30 per hour and 100 per day. | R |
| REQ-INT-292 | Traversal usage limits for investigations shall be managed by org admins under Settings > Usage. | T |

## Notes

- Waits on decision D16 ([DECISIONS.md](../../DECISIONS.md)): Does this belong to M02 or to M12 (metering, limits, analytics v1)? M12 also owns "usage limits (org, member) checked before start". Proposal: build the counter and the check here as the query-limit layer, and let M12 add the cost and member limits on top.
- The "triage" class has no turn yet (M08 adds triage mode). The class field is there so M08 does not need a migration.
- Cross-epic: M12 owns tokens and cost per turn; M08 uses the triage class.
