---
id: M12-12
title: Decision-count answers in chat
epic: M12
priority: P1
status: done
size: S
depends_on: [M02-05]
reqs: [REQ-VIS-018]
---

## Goal

Let a chat question such as 'how many pages did we close and escalate in the last 7 days' be answered from the decision store, with the window stated, and no counts written by the model.

## Current state

- The `@mention` ask turn exists (`connector/app/flow.py` `on_mention` line 443, `agent/prompt-ask.md`), but only inside incident channels and only over logs and metrics (`cinipal-logs`, `cinipal-metrics`).
- There is no decision store and no stats tool.

## Scope

- Decision store: M08 writes each triage decision (closed or escalated) with its time and alert id.
- A read tool `decision_stats(window)` in the M2 tool server returns counts by outcome, and nothing else.
- Ask routing: a decision-count question calls `decision_stats`. If the window is missing, the bot asks for it rather than guessing.
- Outside incident channels: once the M11 surfaces exist, the same answer is available in DMs and channel mentions.

## Acceptance criteria

- [ ] A question with a stated window returns the counts from the decision store for that window (REQ-VIS-018).
- [ ] Each number in the answer equals the tool output; a test compares the answer to the tool result (REQ-VIS-018).
- [ ] A question with no window gets a clarifying question, not a guessed answer (REQ-VIS-018).

## Tests

- Unit: `decision_stats` over fixture decisions, including the window boundary.
- Unit: the answer-check helper compares numbers in the answer with the tool output.
- Unit: the missing window path returns a clarifying question.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-018 | Chat shall answer decision-count questions over a stated time window and team, such as pages closed and escalated in the last 7 days. | R |

## Notes

- Blocked by M08 for the decision data. Until M08 writes decisions the tool returns zeros with a note.
- agent/fixtures/ is locked. New replay fixtures for this turn cannot go there; use a fake tool in tests.
- Prompt change in `agent/prompt-ask.md` needs `make build`. No kind id may appear in `connector/` or the prompts (CLAUDE.md).
- Soft link: M08-09 (decision store written by the close-or-escalate gate); until then the tool returns zeros with a note, as above.
- Soft link: M11-06 (DM and channel-mention answers); until then the answer is available in incident channels only.
