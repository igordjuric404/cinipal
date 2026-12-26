---
id: M03-14
title: Action history query API and actions view
epic: M03
priority: P1
status: done
size: M
depends_on: [M03-09, M04-01, M04-02]
reqs: [REQ-VIS-041, REQ-VIS-044, REQ-VIS-047, REQ-INT-302]
---

## Goal

Give the web app and the API one query over the action history: newest first, paged 1,000 per page with an end cursor, windows of at most 90 days on the actions view, filters by status and requester, search, and CSV export. Each action record shows what, why, who decided, the result and the source. Requesters and approvers see their own requests in their Activity view.

## Current state

- `GET :8070/events` (`connector/app/main.py:125-127`) returns the full list with no paging.
- The demo's `/admin/audit` (`demo/app/main.py:169`) returns its own list.
- No Activity view, no actions view, no CSV export (M04 web app not built).

## Scope

- Endpoint `GET /api/v1/actions` (routes in M11, handler here): filters `status`, `requester`, `q` (search over tool, target, reason), `from`, `to` (max 90 days), `limit` (max 1000), `cursor`. Returns newest first with `next_cursor` (end cursor). CSV export: `format=csv` returns the same rows.
- Record view `GET /api/v1/actions/{action_id}`: what (tool, args, target), why (reason, source), who (requester, approver or rejecter), result (outcome), source investigation or task (VIS-041).
- Client paging rule (VIS-047): the web client and the SDK loop until `next_cursor` is null, even when a page is smaller than `limit`. A test uses a fake server that returns short pages.
- Activity view (INT-302, web, M04): requesters see their requests; approvers see requests they could approve or decided. Both see the same `action_id`.
- Statuses in the view come from M03-07 (Needs approval, Running, Executed, Failed, Blocked, Dismissed, Expired).

## Acceptance criteria

- [x] `GET /api/v1/actions` filters by status and requester, searches, and refuses windows over 90 days (VIS-044).
- [x] CSV export returns the same rows as the JSON response for the same filter (VIS-044).
- [x] The action record shows what, why, who approved or rejected, result and source (VIS-041). A test checks all five fields.
- [x] A client following `next_cursor` through short pages reaches the end and does not stop at a short page (VIS-047).
- [x] A requester and an approver see the same `action_id` in their Activity view (INT-302).

## Tests

- Unit, `tests/test_action_api.py` (new): paging, cursor, 90-day limit, filters, CSV, record shape, short-page client loop with a fake server.
- Unit: CSV columns are stable (a golden test).
- No network.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-041 | Each action record shall show what the action was, why it was requested, who approved or rejected it, the result, and the source investigation or task. | R |
| REQ-VIS-044 | The actions activity view shall filter by status and requester, search, cover a date range of up to 90 days, and export as CSV. | T |
| REQ-VIS-047 | Clients shall keep requesting audit log pages until no end cursor is returned, even when a page is smaller than the limit. | R |
| REQ-INT-302 | Resolve and Traversal approval requests shall be visible to the requester and approver in their respective Activity or Action History views. | R,T |

## Notes

- Cross-epic: REST routes and API keys are M11. The audit writer and append-only log are M06, and the paging contract overlaps with M06 and M12 (analytics export). This ticket owns the actions view and its paging; M06 owns the audit log itself.
- Depends on M04 for the web app and the Activity view.
- Risk: `GET /events` on the connector is used by `e2e/` (locked). Do not remove it in this ticket; the new endpoint lives beside it.
- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): Should CSV export be limited to admins as well (DEP-200)? Proposed: yes.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-046 | The audit log query shall return entries newest first, up to 1,000 per page, with an end cursor, and shall reject time windows longer than 7 days with a 400 response. | R |
