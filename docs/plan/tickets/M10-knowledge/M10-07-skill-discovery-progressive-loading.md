---
id: M10-07
title: Skill discovery, progressive loading and next-investigation use
epic: M10
priority: P1
status: done
size: M
depends_on: [M10-06]
reqs: [REQ-KNW-047, REQ-KNW-048, REQ-KNW-051, REQ-KNW-052, REQ-KNW-054, REQ-KNW-059, REQ-KNW-192, REQ-WF-162]
---

## Goal

Let the investigation and chat turns see only each skill's name and description at discovery, load the full `SKILL.md` body only when a description matches the task, ignore bundled files, and record each skill invocation with the alert it served, so that a skill saved now guides the next investigation without a restart.

## Current state

- Agents read the knowledge base as files: `agent/prompt-investigate.md` step 1 and step 8 tell the model which folders to read, with Glob, Grep and Read over `/kb` (read-only volume).
- There is no discovery list and no matcher. The model chooses runbooks by reading files.
- `connector/app/kb.py` `_read()` (about line 171) caps reads at 20,000 characters.
- `connector/app/flow.py` `run_incident()` (about line 188) and `answer_question()` (about line 497) build each turn's input; they do not list skills.
- `connector/app/flow.py` logs `root_cause_posted` with `seen_before` in `events.jsonl` (runbooks only).
- The tool server (MCP, M02) does not exist yet.

## Scope

- Discovery list built per turn from `skills.discovery()` (M10-06): the input to each turn gets only `name` and `description` of each published skill, in a block titled "Available skills".
- Activation through a new read tool on the tool server (`skills.read(name)` through M02's MCP server, or `cinipal-knowledge skill <name>` until M02 lands). It returns only the body of `SKILL.md`, never files under the skill folder (REQ-KNW-052, REQ-WF-162).
- Matching: the model chooses from the discovery list (REQ-KNW-048). The matcher is the model; the code records which skill was activated.
- Invocation event `skill_invoked` in `events.jsonl` (`connector/app/eventlog.py`) and in Postgres (M01 store) with `skill_name`, `investigation_id`, `alert_name`, `turn`, `at` (REQ-KNW-054).
- Next-investigation use: a skill with status `published` is in the next discovery list; in-flight turns keep their list (REQ-KNW-059, REQ-KNW-192, REQ-KNW-051).
- Bundled files: the loader never reads or lists files outside `SKILL.md`, and the read tool rejects any other path.

## Acceptance criteria

- [ ] The discovery block of an investigate input contains `name` and `description` only, and no skill body (unit test on the input builder) (REQ-KNW-047).
- [ ] A skill whose description matches the alert is read by the model in a test run with the replay fixture; the `skill_invoked` event is written (REQ-KNW-048, REQ-KNW-054).
- [ ] The read tool returns the `SKILL.md` body and rejects `skill-name/scripts/x.sh` with an error (REQ-KNW-052, REQ-WF-162).
- [ ] A skill saved after an investigation started is not in that investigation's list; the next investigation has it with no restart (REQ-KNW-059, REQ-KNW-192).
- [ ] A body larger than the read cap is truncated with a marker and the rest is not loaded.
- [ ] Discovery list size is bounded: at most 200 skills; above that the list is the top 200 by last use (documented limit).

## Tests

- Unit (`tests/test_skill_loader.py`, new): discovery block content, read tool path rule, invocation event shape, next-turn visibility with a fake store.
- Replay test: a new `agent/fixtures` file is locked; do not add to `agent/fixtures/`. Use a test fixture in `tests/` instead.
- Live check (new file `scripts/skill_use_check.py`, not locked): save a skill, start an alert that matches it, confirm the invocation event.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-047 | Load only each skill's name and description at discovery, and the full body only when a task matches it. | R |
| REQ-KNW-048 | Select a skill automatically when its description matches the alert or chat task. | R |
| REQ-KNW-051 | Make a newly added skill available to investigations, chats and slash commands without further configuration. | R |
| REQ-KNW-052 | Ignore bundled scripts, reference files and assets in a skill folder, and load only the `SKILL.md` body. | R |
| REQ-KNW-054 | Record which skills were invoked and for which alerts, so that descriptions can be tuned. | R |
| REQ-KNW-059 | Apply a saved skill from the next investigation onward, with no restart. | T |
| REQ-KNW-192 | Make a Skill available to the next investigation as soon as it is saved. | T |
| REQ-WF-162 | A Resolve skill loads its SKILL.md body only; bundled scripts and assets are not executed. | R |

## Notes

- Progressive disclosure follows spec A3.4: discovery, activation, execution. The "execution" step is the model following the body; nothing in a skill runs as code.
- The agent image has no skill runner. Skills are text only.
- M02 owns the tool layer. Until it exists, the read is a helper command, as the plan for `cinipal-knowledge`. Replace with the MCP tool when M02 lands; the helper must not become a second path to write.
- The 200-skill cap is a plan choice, not from the spec.
- Question: Should chats (the `ask` turn) also get the discovery list? The plan says yes (REQ-KNW-051 names chats), but this changes the ask prompt, which is read-only and time-limited (150 s). **Default (applies unless the owner objects):** yes, names and descriptions only, within the prompt budget.
- Soft link: M02-05 (tool server that carries the skills.read tool); until then the read is the cinipal-knowledge helper command, which must not write.
