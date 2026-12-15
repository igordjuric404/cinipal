---
id: M08-11
title: Escalation criteria with revisions
epic: M08
priority: P1
status: todo
size: S
depends_on: [M08-09, M01-01]
reqs: [REQ-WF-015, REQ-WF-016]
---

## Goal

Let the org write its escalation criteria as free text (up to 40,000 characters), save each change as a revision with its author, and restore an older revision. A criteria change applies to the next page only. Earlier pages keep the criteria revision they were decided under.

## Current state

- No criteria store exists. Nothing in the repo holds escalation criteria.
- `connector/app/kb.py` reads knowledge files from the read-only KB volume. Criteria are not a KB item today.
- Decisions (M08-09) do not store a criteria revision id yet.

## Scope

- Add a `criteria_revisions` table (`org_id`, `id`, `text` (max 40,000 characters, enforced in the API and the DB), `author_id`, `created_at`, `restored_from_id` (nullable)). Append-only.
- Add a `criteria_current` pointer per org, to the latest revision.
- API: create a revision, list revisions, and Restore (creates a new revision copied from an old one, with the author recorded). Restore is a new revision, not a rewind.
- Decision rows (M08-09): store `criteria_revision_id` at the time the decision is made. The decision uses the revision that is current at page firing time (`fired_at`), not the time of decision. This is what makes the rule "applies to the next page" hold (WF-016).
- The triage and investigate prompt reads the current criteria for the org at the start of the turn, and the turn's revision id is stored on the decision.
- Web app: the editor and revision list. The UI is M04. This ticket adds the API and the Restore action.

## Acceptance criteria

- [ ] Criteria text up to 40,000 characters is accepted, and 40,001 is rejected (WF-015).
- [ ] Each save creates a revision with its author and time (WF-015).
- [ ] Restore creates a new revision with the old text and records the source revision (WF-015).
- [ ] A change of criteria does not change any decision already recorded (WF-016).
- [ ] A page fired before a change is decided with the revision current at its firing time, even if the decision is made later (WF-016).
- [ ] A page fired after a change uses the new revision (WF-016).

## Tests

- Unit tests in `tests/`:
  - Length limit at 40,000 and 40,001 characters.
  - Revision history: save, list, restore; restore appends.
  - Revision choice by firing time: a change between firing and decision uses the firing-time revision.
- No locked test changes.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WF-015 | Escalation criteria are free text up to 40,000 characters, saved as revisions with author and a Restore action. | R |
| REQ-WF-016 | A criteria change applies to the next page and is not used to close a page investigated under earlier criteria. | R |

## Notes

- Depends on M08-09 (decision record) and M01 (Postgres with `org_id`).
- Cross-epic: the web app editor and the Restore button are M04 UI work.
- Question: "Applies to the next page" — is the next page the next page fired after the save, or the next page decided after the save? The plan uses firing time (see Scope). Confirm with the owner; it changes the behaviour for pages that are firing during a save. **Default (applies unless the owner objects):** firing time, as the plan states; flagged in the ticket.
- Waits on decision D14 ([DECISIONS.md](../../DECISIONS.md)): Is criteria per team or per org? Under the owner decision of 2026-12-15 (one org, no teams) criteria are per org.
- Team level excluded (no enterprise features).
