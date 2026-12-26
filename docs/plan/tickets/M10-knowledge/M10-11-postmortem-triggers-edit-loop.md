---
id: M10-11
title: Postmortem triggers, requests and edit loop
epic: M10
priority: P1
status: done
size: M
depends_on: [M10-10, M10-03]
reqs: [REQ-ENG-091, REQ-ENG-092, REQ-WF-069, REQ-WF-070, REQ-WF-071, REQ-WF-075]
---

## Goal

Post a draft postmortem into the incident channel when the room agrees the incident is resolved (and say why), let a person request one by mention or from the web app with optional steering text, and let a person refine the draft through follow-ups in the thread or the web app, with each result kept as a draft until approved.

## Current state

- `connector/app/flow.py` `_handle_mention()` (about line 467) routes every mention to `answer_question()` (about line 497), which runs the `ask` turn. There is no postmortem request.
- The runbook draft is posted after verify says `recovered` (`flow.py` and `runbook.py` `draft()`, about line 238). No consensus or agreement signal is read.
- `connector/app/judge.py` ends an incident on resolve, archive, a failed investigate turn or the hang timeout. Resolve is a channel-side signal the judge already sees.
- No web app exists (M04).

## Scope

- Trigger 1, proactive (REQ-ENG-091, REQ-WF-069): a rule that, after the investigation's fix is verified or the judge ends the incident, checks an agreement signal. The signal is one of the options in the QUESTION below, implemented as a function `postmortem.agreed(channel_events)`. When true, the connector runs the postmortem turn (M10-10) and posts the draft with a line that says why it is posting (REQ-WF-069).
- Trigger 2, mention (REQ-ENG-092, REQ-WF-070): `_handle_mention()` detects a postmortem request (`postmortem` keyword or a skill name of kind postmortem) after resolution, takes the rest of the text as steering text (max 2000 characters), and runs the postmortem turn with it. Before resolution it answers "not resolved yet" and runs no turn.
- Trigger 3, web (REQ-WF-071, REQ-ENG-092): `POST /api/v1/postmortems` with `{description?, channel_url?}` (requires one of them), built on M04 and the public API (M11). Until M11, a route on the connector behind the M04 session.
- Edit loop (REQ-WF-075): a follow-up in the thread or the web app (for example "explain why you chose the database") runs a `postmortem_edit` turn that rewrites only the named section and stores a new draft version. The result is always a draft; approval is M10-03.
- Posting: the draft is posted to the incident thread (QUESTION below: channel or thread) with Approve and Edit buttons reusing the runbook draft pattern (`runbook.py` `draft_message()`).

## Acceptance criteria

- [x] When the agreement signal is true, one postmortem draft is posted with the reason line (REQ-WF-069).
- [x] A mention after resolution produces a draft that uses the steering text (REQ-WF-070, REQ-ENG-092).
- [x] A mention before resolution produces "not resolved yet" and no postmortem turn.
- [x] A web request with only a description, only a channel link, or both creates a draft; with neither, it returns 400 (REQ-WF-071).
- [x] A follow-up edit rewrites only the named section and creates a new version; the old version is still readable (REQ-WF-075).
- [x] Every postmortem result is a `proposed` draft and nothing is saved before Approve (blueprint rule 3, M10-03).
- [x] An agreement signal that is not true (for example still investigating) posts nothing.

## Tests

- Unit (`tests/test_postmortem_triggers.py`, new): agreement function on recorded event lists, mention routing before and after resolution, steering text cap, web request validation, section-only edit.
- Unit (`tests/test_judge_and_agent.py` untouched; judge is locked by its own check; do not change judge behaviour).
- Live check (new file `scripts/postmortem_trigger_check.py`, not locked): a mention after a finished demo incident.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-091 | The system shall post a post-mortem draft when the incident channel reaches agreement that the incident is resolved. | T |
| REQ-ENG-092 | The system shall let a user request a post-mortem by mentioning the agent in the channel or from the web app. | T |
| REQ-WF-069 | The Worker posts a draft postmortem once the room reaches consensus that the incident is resolved, and states why it is posting. | T |
| REQ-WF-070 | A user can request a postmortem by mention after resolution, with optional steering text. | T |
| REQ-WF-071 | A user can request a postmortem in the web app from a description, a channel link, or both. | T |
| REQ-WF-075 | A user edits a postmortem by follow-up requests in the same thread or web app, and the result is a draft. | T |

## Notes

- REQ-ENG-091 and REQ-WF-069 are the same proactive trigger from two spec files; one function serves both.
- The spec says the Traversal post-mortem is "in the channel" on one page and "in a thread" on another (spec 04 A3). The plan posts in the incident thread and keeps the channel post as a one-line pointer. QUESTION below.
- The web request (REQ-WF-071) needs M04 and the public API (M11). Until those exist, only the mention and proactive triggers ship.
- Steering text in a mention is user input: it goes into the prompt inside the same delimiters as other user text, and it is capped.
- Waits on decision D15 ([DECISIONS.md](../../DECISIONS.md)): What is the agreement signal? Options: (a) a "resolved" button in the postmortem trigger that any member can click, (b) the judge's resolve, (c) a human message in the channel (for example "resolved") read by the classifier. The plan uses (a) plus (b). The spec does not define "consensus".
- Question: Should the postmortem be posted in the channel or the thread? The spec disagrees with itself. **Default (applies unless the owner objects):** in the thread of the incident message; the channel if there is no thread.
- Soft link: M11-03 (public REST route for the web trigger, POST /api/v1/postmortems); until then only the mention and proactive triggers ship.
- Soft link: M04-01 (web app for the web trigger and the web edit loop); until then those paths wait.
