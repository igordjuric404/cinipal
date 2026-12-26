---
id: M08-05
title: Triage turn, outcomes and alert context
epic: M08
priority: P1
status: review
size: M
depends_on: [M08-04]
reqs: [REQ-ENG-007, REQ-ENG-035, REQ-ENG-036, REQ-WF-035, REQ-WF-036]
---

## Goal

Add a triage turn that runs first, reads the alert's runbook and knowledge, and ends in one of four outcomes: silence, group with a similar alert, route to another responder, or continue to a deeper investigation. The triage result carries a Continue Investigation control when it escalates.

## Current state

- No triage turn exists. Every alert runs the deep investigate turn (`flow.py` `run_incident`).
- No triage schema exists. `agent/schema-investigate.json` has no outcome field.
- Runbooks are read by path and name in `agent/prompt-investigate.md` step 1 from the read-only KB volume (`connector/app/kb.py`). The link from alert to runbook is prose only: `kb/runbooks/stale-prices.md` says "Alert: StalePrices" (gap in WF-036).
- `connector/app/kb.py` `_read` caps reads at 20000 characters, so a long runbook is cut.
- No impact estimate exists. Triage builds one when no runbook is attached (ENG-035).

## Scope

- Add `agent/prompt-triage.md` and `agent/schema-triage.json`. Schema fields: `outcome` enum (`silence`, `group`, `route`, `deeper`), `group_with` (alert id or null), `route_to` (responder or null), `impact` (estimate with a reason; required when no runbook is attached), `runbook_used` (id or null), `evidence` (required, minItems 1), `reason`.
- Triage input: the alert, the attached runbook (in full, see below), and knowledge items tied to the alert.
- If a runbook is attached, triage runs it. If none is attached, triage builds an impact estimate (ENG-035).
- Add the `alert_rule` link: a runbook front matter key `alert_rule: <name>` and an alert rule id in the filter record. Use these to look up runbooks and knowledge for an alert instead of matching by name.
- Remove the 20000-character cap for runbooks linked to an alert. Keep the cap for other reads. Cap by token budget or raise the limit only for linked items.
- Add a Continue Investigation button to the triage message when `outcome = deeper`. Its click starts the deep turn (`always_deep`), regardless of the filter's configured mode (WF-039).
- Store the triage result in the investigation row (`triage_outcome`, `triage_reason`).

## Acceptance criteria

- [ ] Triage returns exactly one of silence, group, route, deeper (ENG-036).
- [ ] When a runbook is attached, triage uses it and records `runbook_used` (ENG-035).
- [ ] When no runbook is attached, triage returns an impact estimate with a reason (ENG-035).
- [ ] Every alert linked to a runbook reads that runbook in full (no 20000-character cut) (WF-036).
- [ ] Triage reads every knowledge item tied to the alert, including linked runbooks (WF-035).
- [ ] A `deeper` outcome shows a Continue Investigation control, and clicking it runs the deep turn (ENG-007, WF-039).
- [ ] A `group` outcome names the similar alert it groups with, and a `route` outcome names the responder (ENG-036).
- [ ] Triage always runs first for Adaptive alerts (M08-04).

## Tests

- Unit tests in `tests/`:
  - Schema validation for the triage result: each outcome, required fields per outcome.
  - Runbook lookup by `alert_rule`; full read for linked runbooks; cap kept for other reads.
  - Message rendering of the Continue Investigation control only for `deeper`.
- Replay: add a new unlocked replay (for example `agent/fixtures/replay-triage.jsonl`) for triage. Do not edit `replay-investigate.jsonl` or `replay-verify.jsonl`, which are locked.
- `tests/test_consistency.py`: the new schema and prompt file lists must agree with the code.
- Run `make build` after prompt or schema edits (CLAUDE.md gotcha).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-007 | The system shall show a Continue Investigation control on every Triage result that escalates it to a deep investigation. | R |
| REQ-ENG-035 | The system shall run Triage against an attached runbook when one is present and build an impact estimate when none is attached. | R |
| REQ-ENG-036 | The system shall produce a Triage outcome of silence, grouping with a similar alert, routing to another team, or continuing to a deeper investigation. | R |
| REQ-WF-035 | Alert investigations read every knowledge item tied to the alert and its owning teams, including linked runbooks. | R |
| REQ-WF-036 | A runbook linked to an alert rule is used in full whenever that alert fires. | R |

## Notes

- Depends on M10 for runbooks bound to alerts and knowledge items tied to alerts (KNW E1, E3). Until M10 lands, the link can be the `alert_rule` front matter key in `kb/runbooks/`, read from the existing KB volume.
- Cross-epic: REQ-WF-035 and REQ-WF-036 are knowledge requirements (M10). They are here because triage is the first consumer of an alert-linked runbook. Keep the data model in M10.
- Locked-test risk: the new `kb/` front matter key must not break `kb.py` seen-before counting. Check `connector/app/kb.py` before adding it.
- Question: When a triage result says `silence`, does the channel still get a posted message? The plan assumes yes, as one line in the alert thread (M08-06), so silenced alerts are visible. **Default (applies unless the owner objects):** yes, one line in the alert thread, so silenced alerts stay visible.
- Soft link: M07-03 (the verified deep path that `deeper` starts); until then `deeper` starts the current investigate turn.
- Soft link: M10-02 (alert-linked runbook retrieval); until then the `alert_rule` front-matter key is read directly from `kb/runbooks/`.
- Team level excluded (no enterprise features): `route` names a responder or channel in the org, not a team.
