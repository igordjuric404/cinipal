---
id: M10-16
title: Knowledge Bank web views for memories and feedback
epic: M10
priority: P1
status: review
size: M
depends_on: [M04-02, M10-04, M10-14]
reqs: [REQ-WEB-021, REQ-WEB-026, REQ-WEB-051]
---

## Goal

Add the web views that people use to review what the knowledge store holds: a Knowledge Bank page that opens on the Wiki tab with Memories, Uploaded docs and Skills tabs, a Memories tab with Approve, Reject, Download and a link to each related investigation, and an Analytics view for feedback.

## Current state

- No web app exists yet (M04 is the shell, React served by FastAPI per blueprint decision 3).
- The Knowledge Bank content is the `kb/` Markdown folder (services, runbooks, incidents), seeded into the `cinipal-kb` volume (`connector/app/kb.py` `seed()`). It is viewable only as files.
- Memory decisions exist only in Slack (M10-04); feedback has no view (M10-13, M10-14).

## Scope

- Route `/knowledge` in the M04 web shell with tabs `Wiki`, `Memories`, `Uploaded docs`, `Skills`. It opens on `Wiki` (REQ-WEB-021). Wiki content is the existing `kb/` documents shown read-only; the Wiki generator is not built (outside this epic). Uploaded docs and Skills tabs list rows from `knowledge_documents` (M10-01) by `kind`; the Skills tab is detailed in M10-17.
- Memories tab: rows of `kind = 'memory'`, with status (pending, approved, rejected), Approve, Reject and Download buttons that call the same service functions as Slack (M10-04), and the Related investigation link for approved memories (REQ-WEB-026).
- Feedback view `/analytics/feedback` (REQ-WEB-051): the list from M10-14 with direction filter, one row per signal, linked to the investigation.
- Roles: the view respects the M04 roles; only Member and above can decide a memory (REQ-KNW-094 is outside this ticket, but the check is the same function).

## Acceptance criteria

- [ ] `/knowledge` opens on the Wiki tab and has Memories, Uploaded docs and Skills tabs (REQ-WEB-021).
- [ ] A pending memory can be approved, rejected or downloaded from the Memories tab, and the decision is the same as in Slack (same record and card state) (REQ-WEB-026).
- [ ] An approved memory shows its related investigation as a link (REQ-WEB-026).
- [ ] `/analytics/feedback` lists thumbs up and thumbs down across investigations and filters by direction (REQ-WEB-051).
- [ ] A user without the Member role gets 403 on decide actions.
- [ ] The views load with the data of the demo stack without JavaScript errors in the browser test.

## Tests

- Unit (`tests/test_web_knowledge.py` or the M04 test folder, new): service calls for decide, Download content, direction filter.
- Browser check (new file `scripts/knowledge_web_check.py`, not locked): with the web app running, open each tab and decide a memory.
- No change to `e2e/`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WEB-021 | The Traversal Knowledge Bank shall open on Traversal Wiki and offer Memories, Uploaded docs and Skills tabs. | T |
| REQ-WEB-026 | Traversal Memories shall offer Approve, Reject and Download, and shall show the Related investigation for approved memories. | T |
| REQ-WEB-051 | Resolve Analytics > Feedback shall list thumbs up and thumbs down across investigations. | R |

## Notes

- Depends on M04 (web shell and roles), which is a separate epic; no web code exists in the repo today.
- The Wiki tab shows the `kb/` content only. The auto-generated Wiki (REQ-KNW-009) is not in this epic's list.
- "Traversal" in the requirement text is the benchmark name.
- Question: Is the Knowledge Bank a top-level page or a Settings page? The spec says Settings for the original product and does not say for the 2.0 product (spec C12). **Default (applies unless the owner objects):** a Settings section, which is reversible.
