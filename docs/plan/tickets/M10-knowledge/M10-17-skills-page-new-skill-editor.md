---
id: M10-17
title: Skills page with new-skill editor
epic: M10
priority: P1
status: review
size: S
depends_on: [M04-01, M10-06, M10-09]
reqs: [REQ-KNW-197, REQ-WEB-045]
---

## Goal

Add the Skills page in the web app with a + Add menu (Import from template, Import from GitHub, New Skill), a Markdown editor for `SKILL.md` that shows the 1024 character limit on the description, and the basic invocation count per skill (the full heatmap is later work).

## Current state

- No Skills page or editor exists (M04 is the web shell; nothing is built).
- Skills storage and validation are in M10-06; the templates and Git import are in M10-09.
- Runbook drafts are edited only in the Slack modal (`connector/app/runbook.py` `edit_view()`).

## Scope

- Skills page at `/knowledge/skills` with a list (name, description, source, last used, invocations) and a + Add menu with the three options (REQ-WEB-045).
- Import from template: calls M10-09's template import. Import from GitHub: calls M10-09's Git import through the M09 GitHub connector.
- New Skill: a Markdown editor (headings, lists, tables, links and inline formatting, a library of your choice in M04) for `SKILL.md`, with fields name and description. The description field shows the character count and the rule "Describe when to use it, not what it contains" (REQ-KNW-062 text) and limits input to 1024 characters with the message "Descriptions are limited to 1024 characters" (REQ-KNW-197).
- Save calls the M10-06 validator and shows its 400 and 409 messages inline.
- Invocation count per skill from the `skill_invoked` events (M10-07). The heatmap by alert is not in this ticket.

## Acceptance criteria

- [ ] The + Add menu offers Import from template, Import from GitHub and New Skill (REQ-WEB-045).
- [ ] The description editor stops at 1024 characters and says so on screen (REQ-KNW-197).
- [ ] A saved skill appears in the next investigation's discovery list without a restart (REQ-WEB-045 with M10-06 and M10-07).
- [ ] A duplicate name shows the 409 message from the validator (M10-06).
- [ ] The invocation count matches the `skill_invoked` rows for that skill.
- [ ] A save from a signed-out session is refused (M04 sign-in).

## Tests

- Unit (`tests/test_skills_page.py` or M04 folder, new): description limit rule, menu items, count query.
- Browser check (new file `scripts/skills_page_check.py`, not locked): create a skill in the editor and read it back.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-197 | Limit skill descriptions to 1024 characters and say so in the skill editor. | R |
| REQ-WEB-045 | Resolve Skills (team page) shall offer + Add with Import from template, Import from GitHub and New Skill, and shall show a skill invocation heatmap. | R |

## Notes

- REQ-WEB-045 names a heatmap. The basic invocation count is delivered here; the heatmap by alert and time is a later detail (the input says "Heatmap is a detail for later"). Its priority is P1 as listed, but the heatmap view itself is not in this ticket.
- The editor library choice is M04's. Markdown must round-trip (no HTML injection).
- "Resolve" in the requirement text is the benchmark name.
- Depends on M09 for the GitHub import button to work; the button is hidden until the GitHub connection exists.
- Soft link: M09-04 (GitHub connection behind the Import from GitHub button); until then the button stays hidden.
