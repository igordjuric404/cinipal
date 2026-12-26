---
id: M12-11
title: Admin analytics page and usage page
epic: M12
priority: P1
status: done
size: M
depends_on: [M04-01, M04-02, M12-03, M12-05, M12-10]
reqs: [REQ-VIS-001]
---

## Goal

Give org admins an analytics page for sessions and users over 7, 30 or 90 days, and a usage page that shows billed units and cost by billable action against the allowance.

## Current state

- No web app, users or sign-in exist. M04 builds the shell and auth.
- No analytics or usage page exists. The usage data comes from M12-03 and the limits from M12-05.

## Scope

- Analytics page at `/analytics` in the M4 shell, Admin only. Window selector 7, 30 or 90 days. Tiles: sessions, active users, sessions per user, new users, each linking to the sessions list (M12-10). Top users, channels and investigators tables with the period-comparison toggle.
- Usage page at `/usage`: units by billable action (chat, task, investigation, incident, triage), cost or tokens from the ledger, the org usage limit and how much of it is used, and the current limit states from M12-05.
- The pages call only the query layer and the usage API. No direct table reads in the UI.

## Acceptance criteria

- [ ] The analytics page is visible to Admins only; other roles get 403 or a redirect (REQ-VIS-001).
- [ ] The page shows sessions, active users, sessions per user and new users for 7, 30 and 90 days (REQ-VIS-001).

## Tests

- Unit: API response shapes for both pages with fixture data.
- Unit (M4 web test setup): tile links point to the sessions list route.
- Unit: the usage totals match the ledger sums for each billable action.
- Live (optional): a screenshot of both pages with synthetic data in the test workspace.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-001 | The analytics page shall be visible to organization admins only and show sessions, active users, sessions per user and new users for a selectable 7-, 30- or 90-day window. | T |

## Notes

- Blocked by M04: the shell, auth and the admin role must exist first.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features (billing). Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-100 | The usage page shall show credits billed against the contract allowance, broken down by billable action. | R |
