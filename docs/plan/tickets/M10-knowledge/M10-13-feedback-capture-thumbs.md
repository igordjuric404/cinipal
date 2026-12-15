---
id: M10-13
title: Thumbs feedback capture on investigations
epic: M10
priority: P1
status: todo
size: M
depends_on: [M01-01]
reqs: [REQ-GEN-006, REQ-KNW-115, REQ-KNW-116, REQ-KNW-129, REQ-SLK-013, REQ-VIS-066, REQ-VIS-067]
---

## Goal

Let a person give thumbs up or thumbs down on any investigation or chat answer from Slack (feedback buttons on the investigation report), require a written description for thumbs down, and store each signal against its investigation so it can be tracked through re-investigations.

## Current state

- No feedback capture exists anywhere in the repo.
- `connector/app/messages.py` `root_cause_message()` (about line 208) and `fix_proposal_message()` (about line 248) have buttons for fixes only (`approve_fix`, `deny_fix`).
- `connector/app/main.py` handles `approve_fix`, `deny_fix`, runbook actions, and a modal pattern (`runbook_edit_modal`, line 101) that M10-13 reuses for the thumbs-down text.
- The manifest `slack/cinipal.manifest.yaml` (lines 28 to 33) has `reactions:read` but no `reaction_added` event.
- Investigation identity is the `agent_started` / `root_cause_posted` events in `connector/app/eventlog.py` `EventLog`; M01 makes it a row.

## Scope

- Table `feedback(id uuid pk, org_id uuid not null, investigation_id, session_id null, direction text check in (up, down), description text null check (direction = 'up' or length(description) > 0), user_id text, source text check in (slack_button, slack_reaction, web, mcp), created_at, superseded_by null)`. Re-investigation creates a new investigation id; feedback follows via `investigation_lineage(parent_id, child_id)` (M07) so the history is shown across re-runs (REQ-KNW-116).
- Buttons on the root cause message: `feedback_up`, `feedback_down` (action ids in `main.py`). Thumbs down opens a modal (`feedback_modal`, pattern from `runbook_edit_modal`) with a required description (REQ-KNW-115, REQ-VIS-067).
- Each investigation report and chat answer carries the buttons (REQ-KNW-129, REQ-SLK-013).
- Reaction path (if the QUESTION is answered yes): subscribe to `reaction_added` and map `:+1:`/`:-1:` on bot messages to the same write (REQ-VIS-066 allows either).
- Idempotency: one current signal per user per investigation; a changed vote replaces the earlier one and keeps the history row.
- Usage telemetry of signals is not in this ticket (M12).

## Acceptance criteria

- [ ] Thumbs up and thumbs down buttons appear on each root cause message and each chat answer (REQ-VIS-066, REQ-KNW-129).
- [ ] Thumbs down cannot be saved with an empty description (REQ-KNW-115, REQ-VIS-067).
- [ ] Each signal is stored with `investigation_id`, `user_id`, `direction`, `source` and `org_id` (REQ-KNW-116, REQ-GEN-006).
- [ ] After a re-investigation, the earlier feedback is still visible against the first investigation and linked to the second (REQ-KNW-116).
- [ ] A changed vote replaces the current row and keeps the previous one in history.
- [ ] Feedback on a finished or reset investigation still records; the button on an ended proposal says it is closed (existing "ended" pattern in `messages.py`).
- [ ] No feedback write changes memory, knowledge or the agent (feedback is not converted to memory, see spec C2).

## Tests

- Unit (`tests/test_feedback.py`, new): direction and description rule, idempotent replace, lineage read, modal view builder, message buttons present.
- Unit for reaction mapping if built.
- Live check (new file `scripts/feedback_check.py`, not locked): click up and down in the test workspace and read the rows.
- Existing `tests/test_messages.py` must stay green (button changes in root cause message).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GEN-006 | Both products shall let a user give thumbs or a written feedback on an investigation. | R,T |
| REQ-KNW-115 | Let a user give thumbs up or thumbs down on any investigation, and require a description for thumbs down. | R |
| REQ-KNW-116 | Record each thumbs signal against its investigation so the user can track it through re-investigations. | R |
| REQ-KNW-129 | Offer a Slack feedback option on each investigation report. | T |
| REQ-SLK-013 | Resolve shall accept thumbs up and thumbs down feedback on responses and investigation output. | R |
| REQ-VIS-066 | Each investigation shall accept a thumbs-up or thumbs-down rating. | R,T |
| REQ-VIS-067 | A thumbs-down rating shall allow a free-text description of what was wrong. | R |

## Notes

- The spec names the product "Resolve" in REQ-GEN-006, REQ-SLK-013 and REQ-VIS-066/067. These are benchmark requirements; Cinipal implements them.
- REQ-SLK-039 (feedback option in threads) is in M10-04 with the memory card. The feedback option there is the same capability as this ticket; the card part is M10-04.
- M11 owns Slack v2 feedback buttons and the MCP `submit_feedback` tool. This ticket owns the store and the Slack buttons; M11 reuses the store.
- The thumbs signal is quality data, not training data (spec C2 conflict). It is not converted into memory.
- Waits on decision D15 ([DECISIONS.md](../../DECISIONS.md)): Buttons, or the `reaction_added` event, or both? Reactions need the manifest change. The plan builds buttons first.
- Waits on decision D15 ([DECISIONS.md](../../DECISIONS.md)): Who may vote: any channel member, or only the requester? The spec is silent.
- Soft link: M07-07 (revisions and investigation lineage for re-runs); until then feedback stays on the investigation it was given for.
- Soft link: M11-06 (Slack threads for mention answers); until then the buttons appear on investigation reports only.
