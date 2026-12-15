---
id: M15-01
title: Model provider data terms (ZDR and no training)
epic: M15
priority: P1
status: dropped
size: S
depends_on: []
reqs: []
---

## Goal

Record, with named sign-off, the data-retention and training terms of every model path the Worker uses, and make the repo refuse a model path that has no recorded terms. This is contract and documentation work with one small config check.

## Current state

- Model access today is the Claude Code CLI with a subscription token, run from `agent/bin/cinipal-agent` and launched by `connector/app/agent.py` (`run_turn`, `docker_command`). The blueprint (`docs/product/gap-blueprint.md`, section 5, decision 2) says the entry script rejects API keys on purpose.
- The repo records no provider terms. Nothing in the repo trains a model (gap note for REQ-ENG-162).
- The gap note for REQ-ENG-161 says the path is a subscription token, not a zero-data-retention API agreement.

## Scope

- Legal and procurement review of each model path: subscription token, API key, and Bedrock (decision 2 in the blueprint). Output is a record in a new file under `docs/compliance/` (name chosen by the owner).
- The record lists per path: provider, document and version, date, ZDR status (in force, not in force, unknown), no-training clause (yes or no), and the named approver.
- Map which model calls receive customer data: channel text, the ask turn, tool results, and the verify turn.
- Config gate: a `model_path` config key in the agent launch config whose value must match a path in the record with ZDR in force and no-training yes. Otherwise the connector refuses to start a turn and posts an error. Until the record is signed, the gate is set to the current path with an explicit "unsigned" flag, and the flag is shown in the status message.
- Confirm no agent or connector setting opts into provider data sharing or training.

## Acceptance criteria

- [ ] Every model path in use has a record entry with provider, document reference, date, ZDR status, no-training status and approver.
- [ ] REQ-ENG-161: the record states for each path whether ZDR is in force, and the current path is marked accordingly.
- [ ] REQ-ENG-162: the record states the no-training clause for each path, with a link to the written terms.
- [ ] The customer-data map lists every model call that receives customer data.
- [ ] A turn with a model path that is not in the record, or is marked unsigned, is refused with a message and writes an event; a test covers this.
- [ ] No agent or connector config sets a provider data-sharing or training flag (a unit test checks the compose and agent launch files).

## Tests

- New unit test `tests/test_model_terms.py`: parses the record file and asserts each path has all fields; asserts the launch config does not contain a listed opt-in flag; asserts the refusal path.
- No e2e change. `e2e/` is locked.
- Owner check, not automated: legal sign-off is a document, not a test.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|

## Notes

Dropped 2026-12-15: enterprise scope (owner decision). Not built.

- Contract item first: no runtime change is needed to start the review, so this ticket can run in parallel with M01.
- Waits on decision D2 ([DECISIONS.md](../../DECISIONS.md)): can a Claude subscription token ever satisfy ZDR for customer data? If not, the ticket's result is "not in force" and the production path must move to an API agreement, which decision 2 in the blueprint must settle first.
- Cross-epic: model choice and per-turn model routing are M13. The gate here applies to whichever path M13 adds.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-161 | The system shall run LLM calls under zero-data-retention agreements with providers. | T |
| REQ-ENG-162 | The system shall not use customer data to train models that serve other customers. | R,T |
