---
id: postmortem
name: Postmortem template
version: 1
---

# Skill: Postmortem

## When to use
Use this skill after an incident recovers (or closes) to produce a single structured postmortem using the team's shared template (`template.md`). Every incident reuses this same skill (`postmortem`); do not create a separate skill per incident.

## Steps
1. Read `template.md` in this folder and fill every section in order:
   - Summary
   - Impact
   - Timeline
   - Root cause chain (every causal link must carry an `evidence_ref` pointing to an observation cited during the investigation)
   - Detection
   - What went well
   - Follow-up
   - Suggested alerts
   - Suggested tests
2. Ground every entry in **Suggested alerts** (`name`, `expression`, `why`, `evidence_ref`) in a metric or label name that actually appeared in the investigation's cited evidence. Keep suggested alerts as plain text for a human to copy; never edit alerting rule files automatically.
3. Ground every entry in **Suggested tests** (`description`, `evidence_ref`) in a cited `evidence_ref` from the investigation.
4. Return a draft for human review. Write `kb/postmortems/<id>.md` only after a person clicks **Approve**.
