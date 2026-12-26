---
id: M10-14
title: Feedback analytics and Reinvestigate action
epic: M10
priority: P1
status: done
size: S
depends_on: [M10-13, M07-07]
reqs: [REQ-KNW-117, REQ-KNW-118, REQ-VIS-013]
---

## Goal

Show every thumbs signal on one feedback view that can be filtered by direction, and add a Reinvestigate action on an alert that re-runs the investigation with the current knowledge, so a person can see whether a fix to knowledge changed the answer.

## Current state

- No analytics view exists. `GET :8070/events?channel=<id>` (`connector/app/main.py`) returns raw JSON per channel only.
- No Reinvestigate action. A new investigation starts only when a new alert arrives through the stand-in (`standin/app.py` `POST /alert`), or the start action in `main.py`.
- `connector/app/flow.py` `run_incident()` (about line 188) is the investigation entry; a re-run would call it again for the same alert.

## Scope

- Analytics query over the M10-13 `feedback` table: list of signals with investigation id, direction, description, user, created_at, and the investigation's alert name and status. Filter `direction=up|down` and date range. Served by the M04 web view (M10-16 uses it) and by a JSON route on the connector (`GET /feedback?direction=down`) until M11.
- CSV export is M12, not here.
- Reinvestigate button on each root cause message (`reinvestigate` action id): re-queues `run_incident` for the same alert name in the same channel as a new investigation, with the current knowledge (guidance, published skills and memories are re-read). Sets the lineage from M07-07 (`investigations.parent_id` and `reinvestigation_of`); this ticket does not define it.
- Re-run is refused while the incident is ended (judge end or reset) and when the same alert is already running (one per channel queue).
- Reinvestigate does not change the old investigation's feedback; feedback follows through lineage (M10-13).

## Acceptance criteria

- [ ] The feedback view lists all signals across investigations, newest first, and filters by `direction` (REQ-KNW-117, REQ-VIS-013).
- [ ] A thumbs-down row shows its description (REQ-VIS-067 in M10-13 surfaces here).
- [ ] The Reinvestigate button starts one new investigation for the same alert and posts a new root cause message (REQ-KNW-118).
- [ ] The new investigation reads the current guidance and published skills (verified by the discovery list in its input).
- [ ] Reinvestigate on an ended incident shows "This incident has ended" and starts nothing.
- [ ] Double-click starts one re-run (idempotent on the button click id).

## Tests

- Unit (`tests/test_feedback_view.py`, new): filter by direction, ordering, lineage join; Reinvestigate guard rules with a fake flow.
- Unit (`tests/test_messages.py`, extended): button present and the ended text.
- Live check (new file `scripts/reinvestigate_check.py`, not locked): one reinvestigate on a demo incident.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-117 | Show all thumbs feedback in an analytics view that can be filtered by direction. | R |
| REQ-KNW-118 | Offer a Reinvestigate action that re-runs an alert with the current knowledge. | R |
| REQ-VIS-013 | The product shall show all thumbs-up and thumbs-down ratings across investigations on one feedback analytics view. | R |

## Notes

- Analytics beyond the view (metrics, time to first hypothesis, cost, decision analytics, CSV) belongs to M12 (VIS E7, E8, E10). Keep this view to the filter on direction.
- Whether a re-run is billable (spec A5.1) is not stated; the plan counts it as one investigation in the usage metrics (M12).
- The spec's Reinvestigate re-runs "with updated knowledge"; the plan does not change the alert's rule or its data.
- Question: Should Reinvestigate also be offered on a chat answer? The spec says alert, so the plan limits it to alerts. **Default (applies unless the owner objects):** alerts only, as the ticket says.
- Investigation lineage (`investigations.parent_id` and the `reinvestigation_of` link) comes from M07-07; this ticket only starts the re-run.
