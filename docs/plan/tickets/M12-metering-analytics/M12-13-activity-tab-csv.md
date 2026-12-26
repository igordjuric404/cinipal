---
id: M12-13
title: Activity tab with filters, 90-day range and CSV export
epic: M12
priority: P1
status: done
size: M
depends_on: [M04-01, M12-01, M12-02]
reqs: [REQ-WEB-020, REQ-WF-093, REQ-GEN-005]
---

## Goal

Give admins an Activity tab listing actions with time, integration, action, investigation, requester and one of seven statuses, filterable, over a 90-day range, and exportable as CSV, including the approver and outcome of each action.

## Current state

- Fix calls are at `GET /admin/audit` (`demo/app/main.py` line 169) and event reads at `GET :8070/events` (`connector/app/main.py` line 125). There is no Activity tab, no filter, no range and no export.
- Approver id and outcome are recorded on the events (`flow.py` `execute`), so the data exists.

## Scope

- Activity tab in the M4 shell, Admin only, with columns Time (UTC), Integration, Action, Investigation, Requested by, Status.
- Status filter with the seven values from the spec: Needs approval, Running, Executed, Failed, Blocked, Dismissed, Expired. Map the M03 statuses onto these seven.
- Requester filter and a 90-day date range picker. A request for more than 90 days gets 400.
- CSV export: `GET /api/v1/activity.csv` with the same filters and columns; UTF-8, header row, Admin only.
- Export of the audit log: the CSV also works for raw audit rows (approver id and outcome in each row), using the M12-01 fields.

## Acceptance criteria

- [ ] The tab shows the six columns, the status and requester filters work, and a range over 90 days is refused with 400 (REQ-WEB-020, REQ-WF-093).
- [ ] The status filter has exactly the seven spec statuses (REQ-WF-093).
- [ ] The CSV export has the same rows and columns as the filtered tab; a test compares row counts (REQ-WEB-020, REQ-WF-093).
- [ ] Each exported action row has the approver identity and the outcome (REQ-GEN-005).

## Tests

- Unit: CSV builder, header and escaping of commas and quotes.
- Unit: filter query for each status and requester; 90-day range validation.
- Unit: export and tab return the same rows for the same filter.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WEB-020 | The Traversal Activity tab shall show Time, Integration, Action, Investigation, Requested by and Status columns, filters for status and requester, a 90-day date range and CSV export. | T |
| REQ-WF-093 | The Traversal Activity tab shows Time, Integration, Action, Investigation, Requested by, and Status, with seven statuses, a 90-day range, and CSV export. | T |
| REQ-GEN-005 | Both products shall record each action with its approver identity and its outcome in an exportable audit log. | R/T |

## Notes

- The Integration column needs more than one connector. Only orders-sync exists today; M09 adds the rest.
- The status mapping from M03 states to the seven spec statuses is a product decision. Record it in the code and in the spec gap notes.
- Admin-only access depends on M12-02.
- Dependency: M04 is replaced by M04-01 (the M4 shell). The admin check comes through M12-02, which uses M04-02.
- Soft link: M09-02 (more connectors for the Integration column); until then the column shows orders-sync only.
