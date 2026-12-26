---
id: M12-03
title: Usage ledger and per-turn token and cost capture
epic: M12
priority: P1
status: done
size: M
depends_on: [M01-01]
reqs: [REQ-ENG-168, REQ-VIS-129, REQ-VIS-098]
---

## Goal

Record tokens, turns and cost for every agent turn, and map each turn to one of the five billable actions, so that usage can be counted, shown on the run and used by the limits in later tickets.

## Current state

- `agent/bin/cinipal-agent` (about lines 61-66) reads `.structured_output` from the claude result line and prints `cinipal_result` with `result` only. `total_cost_usd`, `usage` and duration are dropped.
- Turns are `investigate`, `ask`, `verify` and `runbook` (`agent/prompt-<turn>.md`, `agent/bin/cinipal-agent`). There is no billable action mapping.
- `connector/app/agent.py` `run_turn` returns the parsed `cinipal_result`. Timeouts are `TIMEOUT` (300 s) and `ASK_TIMEOUT` in `flow.py`.
- Subscription auth gives tokens and turn counts, not dollars (gap notes). The only usage store is `judge-state.json`, which counts started incidents.

## Scope

- `agent/bin/cinipal-agent`: add `usage` (input, output, cache read, cache write tokens), `total_cost_usd` (when present), `duration_ms`, `num_turns` and `model` to `cinipal_result`. Additive only; `result` stays the same.
- Postgres table `usage_events` (M01): `org_id`, `usage_id`, `investigation_id`, `turn`, `billable_action` (`chat`, `task`, `investigation`, `incident`, `triage`), `status` (`ok`, `failed`, `timeout`), tokens, `cost_usd` (nullable), `cost_basis` (`reported`, `subscription`), `created_at`.
- `connector/app/metering.py`: one mapping table from turn to billable action, and the writer. The writer runs when a turn ends, including failed and timed-out turns, with whatever usage was seen.
- Live cost: the connector reads stream lines as they arrive (`on_line` in `flow.py`) and updates the running row's totals, so a run shows cost while it is running. Final totals replace the running totals at turn end.
- Run cost view: a `GET` on the run (connector or control plane) returns the run's tokens, turns, duration and cost, shown on the run page in M04.

## Acceptance criteria

- [ ] Each completed turn stores a usage row with tokens and `cost_usd` when reported, and the run shows that cost (REQ-ENG-168).
- [ ] A running turn's totals update before the turn ends; a subscription run shows tokens and turns, with cost marked unavailable and not zero (REQ-VIS-129).
- [ ] Each of the five billable actions (chats, tasks, investigations, incidents, triages) is recorded as a unit through the mapping table; every turn name in `agent/prompt-*.md` has a mapping (REQ-VIS-098).
- [ ] Failed and timed-out turns still write a row with status and the usage seen so far.
- [ ] The `result` object the connector and the e2e checks read is unchanged.

## Tests

- Unit: parse a saved claude result line (store the sample in `tests/fixtures/`, not `agent/fixtures/`, which is locked) into a usage row; missing `total_cost_usd` gives `cost_usd` NULL with `cost_basis=subscription`.
- Unit: the mapping covers every turn in `agent/prompt-*.md`; `tests/test_consistency.py` already compares lists, so extend it.
- Unit: a timed-out turn writes one row with `status=timeout`.
- Unit: the jq filter change in `cinipal-agent` is exercised by a test that runs jq on a canned line, if the test image has jq. If not, add jq to `tests/compose.yml`.
- Live (unlocked): `scripts/usage_live_check.py` runs one `make incident` in the test workspace and checks that a row exists with non-null tokens. Run via the `scripts/` mount described in CLAUDE.md.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-168 | The system shall bill a run by the tokens it uses and show its cost on the run. | R |
| REQ-VIS-129 | Every run shall display its live cost. | R |
| REQ-VIS-098 | Resolve shall meter five billable actions: chats, tasks, investigations, incidents and triages. | R |

## Notes

- Waits on decision D2 ([DECISIONS.md](../../DECISIONS.md)): Subscription auth may not return dollars at all. Should cost be an estimate from a price table, shown as estimated, or should the UI show only tokens and turns? The spec asks for cost on every run (REQ-VIS-129), so the owner has to choose the basis.
- Waits on decision D2 ([DECISIONS.md](../../DECISIONS.md)): Does the stream output give usage before the final result line? If not, live cost is only updated per turn (the 'live' part of REQ-VIS-129 would be weaker). Check with one real stream before committing to the design.
- Replay fixtures in `agent/fixtures/` are locked. New fields in `cinipal-agent` output must not break replay; check that the replay path ignores extra keys.
- Prompt or schema edits need `make build` (CLAUDE.md). Prompts are not changed in this ticket.
