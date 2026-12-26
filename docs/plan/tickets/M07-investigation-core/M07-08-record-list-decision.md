---
id: M07-08
title: Investigation list and escalation decision record
epic: M07
priority: P1
status: done
size: S
depends_on: [M07-07]
reqs: [REQ-VIS-036, REQ-VIS-039]
---

## Goal
List investigations with the filters the spec names (time window, alert labels) and cursor paging, and record each
escalation decision with its plain-language reason, cited evidence and firing-to-decision time.

## Current state
- Only `GET :8070/events?channel=<id>` (`connector/app/main.py` line 125) and standin `GET /incidents` (`standin/app.py` line 356) exist. No filters, no cursor.
- Firing-to-root-cause time is computed in the standin resolve text (`standin/app.py` line 169, `rc_secs`). No decision record.
- Root cause and evidence are posted (`root_cause_posted`), not stored as a decision.

## Scope
- List route `GET /api/v1/investigations` with query params `from`, `to`, `label` (repeatable, key=value), `cursor`, `limit` (max 200). Cursor is an opaque base64 of (`created_at`, `id`). Backed by Postgres (M01 `investigations` table with `org_id`, `labels` jsonb).
- Decision table `escalation_decisions` (`investigation_id`, `decided_at`, `reason` text, `evidence_refs[]`, `fired_at`, `seconds_to_decision`, `decided_by` = `cinipal` or user id). Written when the root-cause decision is posted; `seconds_to_decision` = `decided_at - fired_at` from the standin incident.
- Decision record is read by the M07-07 milestones route; no change to milestone logic here.
- Escalation criteria and triage decisions are M08. This ticket records the investigation's own conclusion as the decision in M07 scope.

## Acceptance criteria
- [ ] `GET /api/v1/investigations?from=...&to=...&label=k=v` returns only matching rows (test with seeded rows).
- [ ] Cursor paging returns every row exactly once across pages, with no duplicates when rows are inserted between pages (test).
- [ ] A decision record holds `reason`, `evidence_refs` and `seconds_to_decision` for each investigation with a root cause.
- [ ] `seconds_to_decision` is null (not zero) when `fired_at` is unknown; a test covers it.

## Tests
- Unit: filter composition and cursor encode/decode round trip.
- Unit: `seconds_to_decision` arithmetic and null case.
- Live check: none needed beyond the unit tests; new unlocked script optional.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-036 | The product shall list investigations filtered by team, time window and alert labels, with cursor-based pagination. | R |
| REQ-VIS-039 | Each escalation decision shall record its plain-language reason, the evidence with citations, and the time between alert firing and decision. | R |

## Notes
- REQ-VIS-039 is an escalation decision, which is M08 (triage and escalation). It is placed here because the record is the investigation's own conclusion; M08 will reuse the table for triage outcomes. Say so in the M08 ticket when it is written.
- The list UI belongs to M04 (web app); this ticket is the API only.
- Sits on the M01 `investigations` table; the label filter uses the alert labels stored there.
- Team level excluded (no enterprise features).
