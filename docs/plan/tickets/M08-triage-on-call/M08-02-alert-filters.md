---
id: M08-02
title: Alert filters and Review and apply
epic: M08
priority: P1
status: todo
size: M
depends_on: [M08-01, M05-03]
reqs: [REQ-ENG-001, REQ-ENG-005, REQ-WF-001, REQ-WF-002, REQ-WF-003, REQ-WF-004]
---

## Goal

Give every alert a filter with three levels (Off, Investigate, Handle pages), built from a condition set with a live 24-hour match count. Moving a filter into or out of Handle pages waits for an admin's Review and apply, which shows the paging-tool changes first.

## Current state

- `alert_filters` is created in M05-03 with `auto_investigate` (Investigate or Off). `standin/app.py` `alert()` (lines 341-356) opens an incident for every firing alert, deduped only by fingerprint through `open_incident` (line 247).
- The only implicit rule is that every `inc-` channel is investigated (`connector/app/flow.py` `on_channel_created`, line 153).
- No paging tool code exists in the repo, so Review and apply has nothing to show yet.
- No admin UI exists. Admin roles come from M04.

## Scope

- Extends `alert_filters` created in M05-03; this ticket does not create the table. Adds the Handle pages mode (`level` is `off` | `investigate` | `handle_pages`, with M05-03's `auto_investigate` as the first two values), the columns `pending_level`, `created_by` and `updated_at`, and `name` and `conditions` (JSON: alert name, labels, severity) next to M05-03's `match`.
- Add an `alert_filter_matches` table or view with one row per match, so the 24-hour count is a query, not a stored counter.
- Route in `standin/app.py` `alert()`: check filters before `open_incident`. `off` drops the alert with a stored record. `investigate` opens an incident and passes the filter id to the investigate turn. `handle_pages` opens an incident and marks it for the deep path (M08-04).
- Filter change into or out of `handle_pages` writes `pending_level`. The effective level stays the same until a Review and apply click by an admin (REQ-WF-003).
- Review and apply shows a list of changes: the paging-tool changes, or the manual steps when no adapter is connected (REQ-WF-004). Apply is a write, so it goes through the M08-01 policy check and an audit event.
- Admin UI: list filters with the live 24-hour count, create and edit conditions, and show the Review and apply panel. The UI is in M04; this ticket adds the API it calls.

## Acceptance criteria

- [ ] A filter has one of three levels: Off, Investigate, Handle pages (REQ-WF-002, REQ-ENG-001).
- [ ] A filter is built from a condition set, and its 24-hour match count is computed live from stored alerts (REQ-WF-001).
- [ ] An alert matching an Off filter opens no incident and is recorded as dropped (REQ-ENG-001).
- [ ] A change into or out of Handle pages stays pending and does not change routing until an admin clicks Review and apply (REQ-ENG-005, REQ-WF-003).
- [ ] Review and apply lists each paging-tool change, or the manual steps if no adapter is connected (REQ-WF-004).
- [ ] Review and apply is blocked unless write access and the policy allow it (M08-01).
- [ ] A change between Off and Investigate does not need Review and apply (REQ-WF-003 scope).
- [ ] Every filter change and apply writes an audit event (M06).

## Tests

- Unit tests in `tests/`:
  - Condition matching for the filter model (name, labels, severity), including the 24-hour window.
  - Routing decision in `alert()` for each level, with a fake filter store.
  - Pending state: a Handle pages change is not effective until apply.
- No locked test changes. Use a new unlocked e2e script if a live check is needed (`e2e/` is locked).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-001 | The system shall let an admin set each alert filter to Off, Investigate or Handle pages. | R |
| REQ-ENG-005 | The system shall apply a change into or out of Handle pages only after an admin clicks Review and apply. | R |
| REQ-WF-001 | Alert filter creation from a condition set with a live match count for the last 24 hours. | R |
| REQ-WF-002 | Three alert-filter levels: Off, Investigate, Handle pages. | R |
| REQ-WF-003 | A filter change into or out of Handle pages stays pending until an admin clicks Review and apply. | R |
| REQ-WF-004 | Review and apply shows the paging-tool changes it will make, or the manual steps to make them. | R |

## Notes

- Depends on M05 for alert storage (fingerprint, labels) and history. The 24-hour count needs stored alert history.
- Dependency M08-01: Review and apply is a write, so it is gated by write access.
- Dependency M04: the admin UI and roles. Until M04 lands, Review and apply can be an API call with an admin id from config.
- Filter routing replaces the implicit "every `inc-` channel" rule in `flow.py`. Keep the implicit rule as the default filter (Investigate) during migration, so existing behaviour does not change.
- Question: Should a filter with no conditions match everything? The plan assumes it does not match anything, to avoid accidental Handle pages. **Default (applies unless the owner objects):** no, it matches nothing, to avoid accidental pages.
- Soft link: M04-01 (the web app shell for the filter admin UI); until then Review and apply is an API call with an admin id from config.
