---
id: M10-09
title: Skill authoring from templates, Git import and corrections
epic: M10
priority: P1
status: todo
size: M
depends_on: [M10-06, M10-03]
reqs: [REQ-ENG-145, REQ-KNW-030, REQ-KNW-053, REQ-KNW-062, REQ-KNW-063, REQ-KNW-140, REQ-KNW-141]
---

## Goal

Let a skill be created from a template, imported from a Git directory, or proposed from an engineer's correction in an investigation, with the authoring rules (trigger-style descriptions, one procedure per skill, prescriptive steps for fragile operations) written into the templates and checked on save, and with a warning and a review before a one-off correction is generalised.

## Current state

- The only authoring path is the runbook draft written by the agent after recovery (`connector/app/runbook.py`). An engineer can change the draft text in the Edit modal (`runbook.py` `edit_view()`, about line 112) before Approve.
- `agent/prompt-runbook.md` fixes five headings for drafts. There is no skill template and no rule about one procedure per file.
- No Git import exists. GitHub read is M09 (the connector is not built yet).
- Runbook drafts reach the KB only after Approve (`kb.save_runbook`).

## Scope

- Templates: `connector/app/skill_templates/` (new folder) with at least three Markdown templates (deployment monitoring, triage flow, postmortem generation, from the spec's template list), each with a description written as a trigger.
- Template import creates a `skills` row and `SKILL.md` through M10-06's validator.
- Git import (REQ-KNW-030, REQ-KNW-053): a directory in a GitHub repository through the M09 GitHub connector. Each `SKILL.md` becomes a skill; every other `.md` file becomes a `runbook` document of kind `runbook`. Only `.md` files are imported; the import walks the directory and skips other file types.
- One-procedure check (REQ-KNW-063): a check on save that warns when a body has more than one top-level procedure heading (for example two `## Procedure` sections) and when a fragile operation has no numbered steps. A warning, not a block.
- Trigger-style description guidance (REQ-KNW-062): the authoring guide text (`docs/knowledge-base.md` section added) and a hint under the description field. The hint text is in the template files and in the editor (M10-17).
- Correction path (REQ-KNW-140, REQ-ENG-145): a reply in the investigation thread with a correction (for example "the service is payments-api, not checkout") makes the `ask` turn propose a `skill` or `doc_edit` proposal (M10-03). The proposal text says it is one correction and that it may not generalise (REQ-KNW-141): "This is one correction. Review before it applies to other alerts." The approval step is M10-03.
- Generalisation (REQ-KNW-141): a separate "generalise" action is shown only after a person has approved the correction once; it creates a second proposal with the broader trigger text.

## Acceptance criteria

- [ ] A skill created from each of the three templates passes M10-06 validation with no edits (REQ-KNW-053).
- [ ] Importing a GitHub directory with `SKILL.md` and `notes.md` creates one skill and one runbook document; a `.png` is skipped without failing the import (REQ-KNW-030).
- [ ] A body with two top-level procedure headings produces a warning on save, not an error (REQ-KNW-063).
- [ ] A template's description field starts with a trigger phrase such as "When ..." (REQ-KNW-062), checked by a test over the template files.
- [ ] A correction in a thread produces a proposal that carries the one-correction warning and is not published until approved (REQ-KNW-140, REQ-KNW-141).
- [ ] The generalise action is not shown until the correction proposal is approved (REQ-KNW-141).

## Tests

- Unit (`tests/test_skill_templates.py`, new): every template validates; trigger-style check on descriptions; procedure-count warning.
- Unit (`tests/test_git_import.py`, new): directory walk with a fake GitHub listing; `.md` only; no `..` in the path (REQ-KNW-032 style check in the walker).
- Unit for the correction proposal text.
- Live check (new file `scripts/skill_authoring_check.py`, not locked): import the demo's sample directory from a test repository in the test workspace.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-145 | The system shall turn an engineer's correction into a reusable skill or knowledge item that any agent can retrieve. | R,T |
| REQ-KNW-030 | Import a `SKILL.md` as a skill and other `.md` files as runbook artifacts. | R |
| REQ-KNW-053 | Allow a skill to be created from a template, imported from Git, or written in an in-app editor. | R |
| REQ-KNW-062 | Write skill descriptions for the trigger rather than the content, and say so in the authoring guidance. | R,T |
| REQ-KNW-063 | Keep each skill focused on one procedure, and be prescriptive for fragile operations. | R |
| REQ-KNW-140 | Turn an engineer's correction into a reusable skill that any agent can retrieve. | R |
| REQ-KNW-141 | Warn in the design that a one-off correction can teach a wrong lesson, and require review before it is generalised. | R |

## Notes

- The in-app editor (REQ-KNW-053 third path) is M10-17. This ticket delivers the template and Git paths and the rules.
- Git import depends on M09's GitHub read connector. If M09 is late, the template and correction paths can ship first and the Git path waits.
- REQ-KNW-030 also imports `.md` as runbook artifacts, which means a runbook kind with no link (M10-02 handles links).
- "Traversal" and "Resolve" in the requirement text are benchmark names.
- Question: Should a generalised skill be a new skill or a new version of the existing one? The plan makes it a new proposal on the same skill, which keeps the history (M10-03 `doc_edit`). **Default (applies unless the owner objects):** a new proposal on the same skill, which keeps history.
- Soft link: M09-04 (GitHub read connector used by the Git import); until then the Git import path is skipped and the template and correction paths ship first.
