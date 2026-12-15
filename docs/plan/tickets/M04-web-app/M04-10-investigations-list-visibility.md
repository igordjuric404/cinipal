---
id: M04-10
title: Investigations list, tabs and visibility
epic: M04
priority: P1
status: todo
size: M
depends_on: [M01-01, M04-02]
reqs: [REQ-VIS-037, REQ-VIS-038, REQ-WEB-001]
---

## Goal

Build the Investigations page with its Investigations and Alerts tabs. Users see the investigations they started or
opened and the Worker ones; an org admin signed in through OAuth sees every investigation in the org; a user can
start an investigation manually from the Alerts tab.

## Current state

- No web app. Investigations exist only as Slack incident channels (`standin/app.py` opens them on `POST /alert`;
  `connector/app/flow.py` runs them). No investigations table and no user on an investigation.
- The Alerts list needs the alert model from M05 (Alert ingestion). Until then the Alerts tab shows only Grafana
  alerts already stored by the stand-in (`standin/app.py` `incidents.json`).

## Scope

- Table `investigations` (in M1, extended here): `started_by_user_id` (nullable), `source` (`alert` | `manual` |
  `worker` | `api` | `slack`), `opened_by` list table `investigation_views` (`investigation_id`, `user_id`, `org_id`,
  `first_viewed_at`).
- Visibility rule in `control/visibility.py`: `visible_investigations(principal)`:
  - Member: investigations where `started_by_user_id` = caller, or a row in `investigation_views` for the caller, or `source = 'worker'` (Worker investigations visible to all members of the org);
  - Admin via session: all in org;
  - key callers: the key owner's rules.
- `GET /api/v1/investigations` (paged, cursor) and the web Investigations tab use this one function.
- Web Investigations tab: list with status, started by, source, age; filter by mine / all (all only for admin).
- Web Alerts tab: list of alerts (from M05 when available); a `Start investigation` button creates a `manual` investigation
  for the signed-in user (role check `investigations.run`).
- Opening an investigation (from the list) records a `investigation_views` row once per user.

## Acceptance criteria

- [ ] A Member sees their own investigations and Worker investigations, and not another member's investigation they never opened.
- [ ] Opening another member's investigation adds a view row for the opener; that investigation then appears in their list.
- [ ] An Admin signed in through the web session sees all investigations of the org.
- [ ] Manual start from the Alerts tab creates one investigation with `source = 'manual'` and `started_by_user_id` set.
- [ ] Every query is scoped on `org_id`; cross-org probe returns none.
- [ ] Paging returns a stable cursor across two pages with no duplicate ids.

## Tests

- Unit tests in `tests/`: `visible_investigations` table (role x ownership x view x source), paging cursor, manual-start
  role check. No network.
- Web component tests for the two tabs with a mocked API (Vitest, in `control/web/`).
- Integration test `control/tests/test_investigation_list.py` (new folder).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-037 | A user shall see every investigation they started or opened, and a Worker's investigations, through the investigations list. | T |
| REQ-VIS-038 | An org admin signed in through OAuth shall be able to list every investigation in the organization. | T |
| REQ-WEB-001 | The Resolve sidebar Investigations page shall show an Investigations tab and an Alerts tab, and shall let a user start an investigation manually from the Alerts tab. | R |

## Notes

- REQ-VIS-038 says "signed in through OAuth". The web session of M04-01 is the OIDC path; key-authenticated admins
  are covered by M04-04 for MCP. This ticket accepts the OIDC or local Admin session for the web list.
- Cross-epic: the Alerts tab depends on alert ingestion (M05). Manual start uses the same investigation start as M07.
- Cross-epic: the investigation list and run view feed the analytics in M12; no metrics are built here.
- Question: "Worker" investigations are M15 (Workers). Before M15 there are none; confirm the list shows an empty **Default (applies unless the owner objects):** the list shows an empty set until then.
  Worker section until then, not an error.
- Waits on decision D10 ([DECISIONS.md](../../DECISIONS.md)): The local Admin (bootstrap user from M04-02) and the OIDC admin role: should the web list treat both
  the same? This ticket assumes yes.
- Soft link: M05-01 (alerts for the Alerts tab); until then the Alerts tab shows an empty state and manual start still works.
