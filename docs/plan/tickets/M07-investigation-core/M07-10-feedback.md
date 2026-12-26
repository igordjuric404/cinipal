---
id: M07-10
title: Feedback on each investigation and report
epic: M07
priority: P1
status: done
size: S
depends_on: [M01-01, M07-06]
reqs: [REQ-ENG-099, REQ-ENG-113, REQ-ENG-114]
---

## Goal
Every chat-platform report has thumbs-up and thumbs-down controls. The vote is stored per investigation, and a
thumbs-down asks the user to describe what was wrong.

## Current state
- No feedback buttons. `connector/app/messages.py` has Approve, Deny and runbook buttons only (`fix_proposal_message`, `runbook` blocks).
- Nothing is stored about how a report was judged.

## Scope
- Slack: add an action block with `Thumbs up` and `Thumbs down` buttons to `root_cause_message` and `ask_answer_message` (block id `cinipal_feedback`). Button values carry the investigation id.
- Table `feedback` (`id`, `org_id`, `investigation_id`, `user_id`, `vote` in `up | down`, `comment` text nullable, `created_at`). One row per vote per user; a second vote updates `vote` and keeps the history in `feedback_events`.
- Thumbs-down opens a Slack modal with a text input ("What was wrong?"); the submission stores `comment` (redacted via `redact_all`, length capped).
- API: `POST /api/v1/investigations/{id}/feedback` (`vote`, `comment`) for the web and MCP surfaces (M11 uses it later).
- Feedback is not a fix approval: no action runs on a vote.

## Acceptance criteria
- [ ] Every root-cause message and every ask answer carries the feedback block (test on the block list).
- [ ] A thumbs-up stores one `feedback` row with `vote: up`; a thumbs-down opens the modal and stores `vote: down`.
- [ ] The comment from the modal is stored and redacted (a token in the text is removed before storage).
- [ ] A later vote by the same user updates the row and records the previous vote in `feedback_events`.
- [ ] Voting runs no fix and does not change investigation status (test).
- [ ] The API rejects a vote on an unknown investigation with 404 and an invalid `vote` with 422.

## Tests
- Unit: block construction for the feedback block; modal submission handler with a fake client.
- Unit: redaction of the comment; vote update history.
- Unit: API validation (404, 422).

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-099 | The system shall include a feedback control on every chat-platform report. | T |
| REQ-ENG-113 | The system shall record thumbs-up and thumbs-down feedback against each investigation. | R,T |
| REQ-ENG-114 | The system shall record, when feedback is thumbs-down, the user's description of what was wrong. | R |

## Notes
- REQ-ENG-114 depends on REQ-ENG-113 (the modal opens only on thumbs-down).
- Feedback analytics (decision and feedback counts) are M12; this ticket stores the data only.
- Any non-bot user in the workspace can click buttons (CLAUDE.md gotcha). Feedback is low-risk, but record the user id; no role check here.
- Waits on decision D15 ([DECISIONS.md](../../DECISIONS.md)): Should feedback be per report message or per investigation? The spec says per investigation (ENG-113); this ticket stores per investigation and lets each message carry the same investigation id.
