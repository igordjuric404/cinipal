---
id: M10-10
title: Postmortem draft generation
epic: M10
priority: P1
status: todo
size: M
depends_on: [M10-03, M10-06, M01-01]
reqs: [REQ-ENG-090, REQ-WF-072, REQ-WF-073, REQ-WF-076, REQ-WF-077]
---

## Goal

Add a postmortem turn that turns the investigation record and the channel record into a draft postmortem with fixed sections (summary, timeline with timestamps, five-whys root cause, comparison with the initial analysis, impact, what went well and not, action items, suggested alerts and tests), following the org's template when one is stored as a skill.

## Current state

- No postmortem turn exists. The runbook turn (`agent/prompt-runbook.md`, `agent/schema-runbook.json`) is the nearest; it produces a runbook draft, not a postmortem.
- `connector/app/runbook.py` `note_body()` (about line 134) writes an incident note with root cause, fix and recovery as plain code. No timeline, five whys, impact or action items.
- `connector/app/flow.py` `run_incident()` logs `root_cause_posted` with the full investigation result and `seen_before` (about line 214). The fix and recovery events are logged too (`events.jsonl`). This is the record that the postmortem reconciles against.
- Hypotheses, causal chain and timeline of the investigation come from M07 (investigation core v2); they do not exist yet.
- `agent/schema-investigate.json` has the root cause, component enums and fix; no timeline.

## Scope

- New agent turn `postmortem` with `agent/prompt-postmortem.md` and `agent/schema-postmortem.json` (new). The schema has fields `summary`, `severity`, `duration`, `impact`, `timeline[]` (time, event, source), `five_whys[]`, `initial_analysis` (`{root_cause, verdict: correct|off|lacking_visibility, note}`), `what_went_well[]`, `what_did_not[]`, `action_items[]` (text, owner_suggested), `suggested_alerts_tests[]`.
- Inputs: the channel record (the `events.jsonl` rows or the M01 events table for the channel) and the investigation result (`root_cause_posted`), and the org template when a skill is set (REQ-WF-076: `skills.body(template_skill)`).
- Reconciliation step (REQ-WF-072): the turn marks each claim in `initial_analysis` as correct, off or lacking visibility, and cites the event that shows it.
- Sections required by the template (REQ-WF-077): impact, timeline, root cause, went well and did not, and action items with suggested owners only when the template asks for them.
- Output is a draft row in `knowledge_proposals` with `kind = 'postmortem'` (M10-03 table, new kind) and the rendered Markdown. Not published by default; it is a document in the channel (M10-11 posts it).
- Storage: the final draft is saved as an incident note under `incidents/` only after approval (M10-03).
- Redaction: every postmortem text goes through the M06 redaction before storage (not in this epic; a stub function is called here).

## Acceptance criteria

- [ ] The draft contains Summary, Timeline, Five whys, Initial analysis comparison, Suggested alerts and tests (REQ-ENG-090, REQ-WF-073).
- [ ] Each initial-analysis point carries one of correct, off or lacking_visibility and cites an event id from the record (REQ-WF-072).
- [ ] With an org template skill set, the section order and headings follow the template body (REQ-WF-076).
- [ ] Without a template, the default sections are used (REQ-WF-077 with the impact, timeline, went-well and action-item sections present).
- [ ] Each timeline entry has a timestamp in UTC (REQ-WF-077).
- [ ] The postmortem turn writes no file and posts nothing itself; it returns the draft to the caller (blueprint rule 3).
- [ ] A draft without any recorded fix still renders all sections, with "none recorded" in the action items.

## Tests

- Unit (`tests/test_postmortem.py`, new): renderer with a fixture record; reconciliation marks; template ordering; empty-record case.
- Schema test in `tests/test_consistency.py`: the postmortem schema enums agree with the renderer.
- Live check (new file `scripts/postmortem_check.py`, not locked): run one postmortem on a finished demo incident, read the draft.
- Do not add a postmortem fixture to `agent/fixtures/` (locked). Use a test fixture in `tests/`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-090 | The system shall draft a post-mortem containing a summary, a timeline, a five-whys root-cause analysis, a comparison of its initial analysis with the final root cause, and suggested alerts and tests. | T |
| REQ-WF-072 | The postmortem reconciles the initial investigation with the channel record and marks where the initial analysis was correct, off, or lacking visibility. | T |
| REQ-WF-073 | The Traversal postmortem contains Summary, Timeline, 5 Whys root cause, Traversal's initial analysis, and Suggested alerts and tests. | T |
| REQ-WF-076 | Resolve postmortems follow the team's template, which can be stored as a skill. | R |
| REQ-WF-077 | Resolve postmortems include impact, a timeline with timestamps, root cause, what went well and did not, and action items with suggested owners when the template asks for them. | R |

## Notes

- Timeline and causal chain depend on M07. Until M07 ships, the timeline is built from `events.jsonl` timestamps only.
- The spec gives two section lists (Worker page and post-mortem page), which differ (spec 04 A3 notes). The plan uses the five-section list of REQ-WF-073 plus impact and action items from REQ-WF-077.
- Post-mortem placement (channel or thread) is decided in M10-11.
- Question: For a postmortem whose input lacks a channel record (for example requested only from the web app with a description), what is the minimum record? M10-11 covers the request path; this ticket assumes the record exists. **Default (applies unless the owner objects):** at least a channel record or a description.
- Resolve (benchmark) postmortems use a template; the Cinipal default template is part of this ticket.
- Soft link: M07-04 (causal chain used for the timeline); until then the timeline is built from events.jsonl timestamps only.
