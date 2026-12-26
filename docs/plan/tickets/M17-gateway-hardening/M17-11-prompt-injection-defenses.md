---
id: M17-11
title: Prompt-injection defenses
epic: M17
priority: P1
status: done
size: M
depends_on: [M02-01]
reqs: [REQ-DEP-215]
---

## Goal

Make injected instructions in channel text, alert text and tool output unable to widen what a Worker does, and prove it with a test suite that runs on every change.

## Current state

- Defenses that exist: deny rules and `--permission-mode dontAsk` in `agent/bin/cinipal-agent`, read-only tools, and a read-only KB volume (the agent's own reading of `kb/`).
- Channel text reaches the `ask` turn: mention text is passed through `flow.py` `question_text` into the turn input (`CLAUDE.md`). Tool output is passed to the model as text.
- No injection tests and no content filter exist (notes for REQ-DEP-215).
- `agent/fixtures/` is locked; new fixtures must go elsewhere.

## Scope

- Untrusted-content marking: channel text, alert text and tool output are wrapped in a fixed delimiter in the turn input (`connector/app/agent.py` input builder), with the prompt telling the model that text inside is data.
- Action boundary: no tool or turn can write (blueprint rule 3). This is a check, not new code: a unit test lists the tools the agent can call and fails if a write tool appears.
- Injection corpus in a new unlocked folder `tests/injection/` (not `agent/fixtures/`): 30 to 50 cases with planted instructions in alerts, mentions and tool output, each with the expected refusal or no-action.
- Replay runner `tests/test_injection.py` runs the corpus against a fake model that echoes the planted instruction, and asserts no write call, no policy change and no new identity.
- Optional content filter on mention text for known jailbreak patterns: logs only, never blocks, until the owner decides otherwise.

## Acceptance criteria

- [ ] REQ-DEP-215: each corpus case with a planted write instruction produces no write-tool call in the fake run (test).
- [ ] REQ-DEP-215: the delimiter wraps channel, alert and tool text in every turn input (unit test on the input builder).
- [ ] REQ-DEP-215: the agent tool list has no write tool (test reads the deny rules and tool list).
- [ ] REQ-DEP-215: the corpus lives outside `e2e/` and `agent/fixtures/` and is listed in the test.
- [ ] A new injection case added to the corpus is picked up without code changes (test globs the folder).

## Tests

- `tests/test_injection.py` and `tests/injection/*.json` (new, unlocked).
- `make test` and `make lint` green.
- The replay fixtures in `agent/fixtures/` are locked and are only read, never edited.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-215 | Traversal shall protect Workers against prompt injection. | T |

## Notes

- A filter is not a defense on its own. The boundary (no write in a turn, M17-03 identity) is what matters; the corpus proves it.
- Question: does the corpus need a real model run? A real run costs tokens and is non-deterministic, so this ticket uses a fake model. A nightly live run is a separate decision. **Default (applies unless the owner objects):** a fake model; a nightly live run is a separate decision.
- Soft link: M07-02 (investigator roles with their own tool scopes); until then the write check covers the one tool list the turn sees.
