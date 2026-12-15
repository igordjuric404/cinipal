---
id: M13-06
title: Postmortem template skill with suggested alerts and tests
epic: M13
priority: P1
status: todo
size: S
depends_on: [M10-06]
reqs: [REQ-KNW-143, REQ-KNW-144]
---

## Goal
Give the team one postmortem template that the agent fills in and that is saved as a reusable skill, and make every postmortem propose alerts and tests that are tied to data the incident actually showed.

## Current state
- No postmortem exists in the product or the repo. `agent/prompt-runbook.md` asks only for the lasting fix under "Follow-up"; it does not ask for alerts or tests.
- `kb/` has `incidents/`, `runbooks/` and `services/` only (`kb/` tree). There is no `skills/` folder.
- `connector/app/kb.py` `seed()` copies `kb/` into `cinipal-kb` at start and refreshes files nobody edited (`.seed-hashes.json`). A new folder there is seeded automatically, and person edits are kept.
- Demo alert rules live in `demo/grafana/alerting/` (`stale-prices.yaml`, `more-alerts.yaml`). Suggested alerts must not change them.

## Scope
- `kb/skills/postmortem/SKILL.md`: the skill (name, when to use, steps) and `kb/skills/postmortem/template.md`: the sections Summary, Impact, Timeline, Root cause chain (each link with an evidence reference), Detection, What went well, Follow-up, Suggested alerts, Suggested tests.
- `agent/schema-postmortem.json` and `agent/prompt-postmortem.md` (if M10 has not built the postmortem turn yet; otherwise extend M10's files). Output adds `suggested_alerts` (each: `name`, `expression`, `why`, `evidence_ref`) and `suggested_tests` (each: `description`, `evidence_ref`).
- `connector/app/postmortem_check.py`: plain-code check (same style as `kb.seen_before`). It drops a suggested alert whose metric or label name does not appear in the evidence the investigation cited. It drops a suggested test with an unknown `evidence_ref`.
- Posting: the connector posts the draft postmortem to the channel. It is written to `kb/postmortems/<id>.md` only after a person clicks Approve (same save path as runbooks, `kb.save_runbook` style).
- No change to `demo/grafana/alerting/`. Suggested alerts stay as text for a person to copy.

## Acceptance criteria
- [ ] `kb/skills/postmortem/SKILL.md` and `template.md` exist with every section listed above.
- [ ] The seed copies the skill to `cinipal-kb`; an edit made in the volume survives a restart (existing seed test extended).
- [ ] The postmortem schema requires `suggested_alerts` and `suggested_tests`, and each item carries an `evidence_ref` (schema test).
- [ ] `postmortem_check` drops a suggested alert whose metric name is not in the cited evidence (test) and keeps one that is.
- [ ] Approval writes `kb/postmortems/<id>.md` and does nothing on Discard or on no click (test).
- [ ] Two postmortems for different incidents both name the same skill id `postmortem` (no duplicate skill).
- [ ] No file under `demo/grafana/alerting/` changes.

## Tests
- Unit (`tests/test_postmortem.py`, extend `tests/test_kb.py`): skill files present; seed behaviour; schema validation; `postmortem_check` on a fixture investigation.
- Replay: `evals/fixtures/replay-postmortem.jsonl` (new unlocked file, not `agent/fixtures/`), if the turn is new.
- No e2e. No locked test is touched.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-143 | Save a postmortem template that the team reuses as a skill. | R |
| REQ-KNW-144 | Include suggested alerts and tests in each postmortem, tied to the data seen in the incident. | T |

## Notes
- Depends on M10 for the postmortem turn and the skills format (`SKILL.md`). Until M10 has landed, this ticket may ship the template only.
- Question: Does M10 already build the postmortem turn? If so, this ticket adds the template and the two sections to M10's turn, and no separate turn. The owner should confirm before work starts to avoid two postmortem turns. **Default (applies unless the owner objects):** add the template and the two sections to M10's turn; no second turn.
- Question: Are suggested alerts only text, or should they be exportable to Grafana rule YAML? The spec asks for suggestions, so this ticket keeps them as text. **Default (applies unless the owner objects):** text.
- Cross-epic: the evidence refs point to the citations of M07 (typed citations). Until M07 lands, use the current `evidence` list.
- Soft link: M10-10 (postmortem turn to extend instead of a second turn); until then ship the template and the check only, with no turn.
