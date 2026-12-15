---
id: M07-07
title: Report revisions and milestones
epic: M07
priority: P1
status: todo
size: M
depends_on: [M01-01, M07-06]
reqs: [REQ-VIS-035, REQ-VIS-060, REQ-VIS-061, REQ-VIS-062, REQ-VIS-063, REQ-VIS-064]
---

## Goal
Keep every version of an investigation's report as a revision, derive the three milestones (first hypothesis,
converged root cause, investigation end) from that history, exclude human waiting time from the elapsed seconds,
and set the `measured` flag only when the milestones come from revisions.

## Current state
- `connector/app/flow.py` stores `root_cause_posted` (line 214) and `recovery_posted` (line 411) as one event each, not as revisions.
- `agent_finished` is written at line 417 (end of the verify turn). `fix_approved` (line 341) marks the human wait.
- The spec's end time is `agent_finished`. No first-hypothesis event exists; no convergence; no measured flag.
- Event data lives in `/data/events.jsonl` (`connector/app/eventlog.py`).

## Scope
- Postgres tables (M01, with `org_id`): `report_revisions` (`id`, `investigation_id`, `version`, `created_at`, `section`, `content` jsonb, `reason` = `initial | hypothesis_update | verified | revised`), and `milestones` (`investigation_id`, `kind` in `first_hypothesis | converged_root_cause | investigation_end`, `at`, `elapsed_seconds`, `excluded_wait_seconds`, `measured` boolean).
- Revision write in `connector/app/flow.py`: every change to the report (first hypothesis, verifier result, final root cause, end) writes a new revision row; the old rows are never updated.
- Milestone derivation (`connector/app/milestones.py`): `first_hypothesis` = first revision that lists a hypothesis; `converged_root_cause` = first revision where the root cause is the one that stays unchanged in every later revision; `investigation_end` = the verify/finish revision.
- Human wait: intervals between `fix_proposed` and `fix_approved` (and any `root_cause_confirmed` wait from M07-06) are subtracted from elapsed seconds; the excluded total is stored.
- `measured` = true only when the milestones were derived from `report_revisions` rows. For investigations that predate revisions, `measured` = false, and `converged_root_cause` is not returned (VIS-064 applies only when true).
- When `measured` is false, `investigation_end` is still returned (from `agent_finished`) (VIS-063).
- API: `GET /api/v1/investigations/{id}/milestones` returns the three milestones with `at`, `elapsed_seconds`, `measured`. Public API placement is M11; this ticket adds the internal route on the control plane.
- Investigation lineage: `investigations.parent_id` (nullable, the investigation this one re-runs) and a `reinvestigation_of` link to the parent. Both are set on a re-run and shown in the run view; M10-13 and M10-14 read them.

## Acceptance criteria
- [ ] Each report change writes one `report_revisions` row with a version and creation time; no row is updated in place (test on the repository).
- [ ] `milestones` returns `first_hypothesis`, `converged_root_cause` (only when `measured` true) and `investigation_end` with `at` and `elapsed_seconds`.
- [ ] `elapsed_seconds` excludes the time between `fix_proposed` and `fix_approved` (unit test with a known gap of 60 s subtracted).
- [ ] `measured` is true only when derived from revisions; an investigation without revisions returns `measured: false` and still returns `investigation_end`.
- [ ] `converged_root_cause` is the first revision after which the root cause no longer changes.
- [ ] Milestone values are not recomputed from the event log when revisions exist (test that a revision overrides an event-based guess).
- [ ] A re-run sets `investigations.parent_id` and the `reinvestigation_of` link to the earlier investigation, and the run view shows both (test on the repository).

## Tests
- Unit: milestone derivation from a list of revisions (one change, several changes, no changes).
- Unit: wait exclusion arithmetic.
- Unit: `measured` flag cases.
- Live check (new unlocked script `scripts/milestones_check.py`): one incident; revisions count matches report updates.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-VIS-035 | Each investigation shall keep a revision history of its report, and milestone times shall be derived from that history. | R |
| REQ-VIS-060 | The investigation API shall return three milestones with timestamp and elapsed seconds: first hypothesis, converged root cause and investigation end. | R |
| REQ-VIS-061 | Elapsed-seconds values for milestones shall exclude time spent waiting for a human response. | R |
| REQ-VIS-062 | A milestone record shall carry a measured flag that is true only when milestones come from report revision history. | R |
| REQ-VIS-063 | When the measured flag is false, the API shall still return the investigation end time. | R |
| REQ-VIS-064 | When the measured flag is true, the API shall return a converged root cause milestone. | R |

## Notes
- The spec's ENG-087 and ENG-088 (same milestone model, spec 03) are not in the M07 input. This ticket builds the model they describe; the owner should confirm their priority.
- Depends on M01 for the tables. Until M01 exists the revisions cannot be written as rows.
- Question: The human-wait exclusion uses `fix_proposed` to `fix_approved`. Should the wait also exclude the M07-06 confirm wait? This ticket says yes; confirm. **Default (applies unless the owner objects):** yes.

