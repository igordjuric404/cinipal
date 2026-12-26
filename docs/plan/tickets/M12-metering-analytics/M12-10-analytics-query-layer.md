---
id: M12-10
title: Analytics query layer with origin, starter and sessions list
epic: M12
priority: P1
status: done
size: M
depends_on: [M01-01, M12-04]
reqs: [REQ-VIS-002, REQ-VIS-003, REQ-VIS-004, REQ-VIS-005]
---

## Goal

Add the origin and starter fields to every investigation, and a query layer that counts sessions by window, origin and person, ranks users, channels and investigators, compares with the previous period, and lists the sessions behind every number.

## Current state

- Every session is Slack today. `agent_started` (`connector/app/flow.py` line 254) has no origin field.
- User ids exist only on approval and ask events (`flow.py` lines 341 and 493). There is no starter on the investigation.
- Event reads are per-incident JSON lines (`connector/app/eventlog.py`), served at `GET :8070/events?channel=` (`connector/app/main.py` lines 125-127). Standin lists incidents at `GET /incidents` (`standin/app.py` line 357). There is no session list and no aggregation.

## Scope

- Investigations table: `origin` (`slack`, `web`, `api`, `mcp`; existing rows default to `slack`) and `starter_id` (from M12-04), with an index on `(org_id, started_at)`.
- `analytics/query.py` over Postgres with `org_id` in every query: counts per window, distinct active users, sessions per user, new users (first session in window), top users, top channels and top investigators (ties broken by name), and each metric's previous equal-length window.
- Sessions list: `GET /api/v1/analytics/sessions?metric=&window=&sort=-started_at`, returning investigation name, user, UTC timestamp and origin. Until M11 lands, the route sits under the control plane path `/admin/analytics/sessions`.
- End of a window is exclusive everywhere.

## Acceptance criteria

- [ ] Sessions split by origin (web, Slack, API, MCP), and the four counts sum to the total (REQ-VIS-002).
- [ ] Each analytics number has a drill-down that returns exactly the sessions behind it, sorted by UTC time descending (REQ-VIS-003).
- [ ] Top users, top channels and top investigators are ranked by session count, using the starter (REQ-VIS-004).
- [ ] Each metric returns the current value and the previous equal-length value; a 7-day window compares with the 7 days before it (REQ-VIS-005).

## Tests

- Unit: query functions over fixture rows (in-memory), including window boundaries with exclusive end.
- Unit: origin default for old rows; ranking ties.
- Unit: the drill-down count equals the aggregate count for every metric.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-002 | The analytics page shall break sessions down by origin: web, Slack, API and MCP. | T |
| REQ-VIS-003 | Each analytics number shall link to the list of sessions behind it, showing investigation name, user and UTC timestamp, sortable descending. | T |
| REQ-VIS-004 | The analytics page shall rank top users, top channels and top investigators by session count. | T |
| REQ-VIS-005 | The analytics page shall compare usage over time against the previous period of equal length. | T |

## Notes

- Question: 'Top investigators' means the starter (the person who asked) or the person who approved? This ticket uses the starter. **Default (applies unless the owner objects):** the starter.
- Question: Are alert-triggered investigations counted as sessions for 'active users'? They have no person, so this ticket counts them as sessions but not as users. **Default (applies unless the owner objects):** sessions, not users (they have no person).
- Origin for web and API depends on M04 and M11. Until then only `slack` rows exist.
- Soft link: M04-01 (web origin value and web sessions); until then only slack rows exist, as above.
- Soft link: M11-03 (API origin and the /api/v1 path); until then the route sits under /admin/analytics/sessions.
