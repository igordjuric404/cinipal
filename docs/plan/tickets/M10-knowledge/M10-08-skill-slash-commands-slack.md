---
id: M10-08
title: Skill slash commands and skill attribution in Slack
epic: M10
priority: P1
status: todo
size: S
depends_on: [M10-07, M11-05]
reqs: [REQ-KNW-049, REQ-KNW-050, REQ-KNW-058]
---

## Goal

Let a person run a skill from Slack with a slash command named after the skill, pass the text after it as the skill input, and see on each investigation message which skill guided it.

## Current state

- `connector/app/main.py` registers only events (`channel_created`, `message`, `member_joined_channel`, `app_mention`) and actions (`approve_fix`, `deny_fix`, `preflight_click`, `runbook_*`, the start action). There is no `app.command` handler.
- `connector/app/messages.py` `root_cause_message()` (about line 208) shows "Seen before: N (`runbooks/<id>.md`)" from `kb.seen_before()`. It names runbooks only.
- The `ask` turn (`answer_question()` in `connector/app/flow.py`, about line 497) answers mentions. It has no skill selection.

## Scope

- Slash command handler `app.command("/<skill-name>")` registered from the published skill list. Because Slack commands are configured in the app manifest, the handler is a single dispatcher for one command per skill name; the manifest is M11's Slack v2 surface. QUESTION below.
- The text after the command is passed as `input.skill_input` (max 2000 characters, the same cap as `MAX_QUESTION_CHARS`).
- The skill is loaded through M10-07's read path and run as a chat turn (`ask` schema with a `skill` field), replying in the same thread.
- Mention with a skill name followed by Tab-like syntax is not a Slack feature; the skill is named in the message text as `/name` only. The `+ Add skills` action of the web app is M10-17.
- Attribution: every investigation or chat message built by `messages.py` shows "Skill: `<name>`" for each skill invoked in that turn, next to the existing "Seen before" line (REQ-KNW-058).

## Acceptance criteria

- [ ] `/<skill-name>` runs the skill; the text after it reaches the skill input unchanged up to 2000 characters (REQ-KNW-049, REQ-KNW-050).
- [ ] An unknown command replies with the list of available skills and does not start a turn.
- [ ] A skill added after the app started is available as a command after the manifest refresh, with no other configuration (REQ-KNW-051); the refresh step is documented.
- [ ] A root cause or chat answer that used a skill shows "Skill: `<name>`" (REQ-KNW-058).
- [ ] Slack commands use the same channel queue as other turns (one worker per channel, `flow.py` `channel_queue`).

## Tests

- Unit (`tests/test_slash_commands.py`, new): dispatcher with a fake command payload, unknown name, input cap, message attribution line.
- Unit (`tests/test_messages.py`, extended): the skill line in the root cause message and its length within `MAX_SECTION`.
- Live check (new file `scripts/slash_check.py`, not locked): run a skill from the test workspace.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-049 | Invoke a skill directly by slash command, where the command name equals the skill name. | R |
| REQ-KNW-050 | Pass the text typed after a slash command to the skill as its input. | R |
| REQ-KNW-058 | Show on each message which skill guided the investigation. | T |

## Notes

- REQ-KNW-051 (no config for a new skill) is listed in M10-07; the slash part of it is delivered here.
- Waits on decision D8 ([DECISIONS.md](../../DECISIONS.md)): Slack slash commands need one manifest entry per command name. Should the plan use one generic `/skill <name> <text>` command instead, which needs no manifest change per skill? That breaks the spec's "command name equals the skill name" rule (REQ-KNW-049), so the plan keeps per-skill names; the owner must confirm the manifest approach.
- The Slack v2 surface (slash commands, DMs) is M11. This ticket depends on M11-05 for the manifest and app install.
- Teams parity is not in scope.
