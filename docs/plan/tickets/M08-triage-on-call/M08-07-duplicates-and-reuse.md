---
id: M08-07
title: Duplicate fires and shared root-cause reuse
epic: M08
priority: P1
status: review
size: S
depends_on: [M08-06, M05-04]
reqs: [REQ-ENG-033, REQ-VIS-029, REQ-WF-027, REQ-WF-033]
---

## Goal

A repeated alert gets one full answer, and each duplicate links to it. An alert that shares a root cause with an already-investigated alert reuses that finding instead of re-deriving it.

## Current state

- `standin/app.py` `alert()` (lines 341-356) dedupes by fingerprint only while the incident is open. A firing alert whose fingerprint is still open is ignored silently (lines 346-347). No link is recorded for the duplicate.
- After an incident closes, a new firing with the same fingerprint opens a new incident and a new investigation. Nothing ties it to the earlier one.
- Duplicates from different fingerprints of one monitor are not deduped at all (no dedupe across fingerprints).
- `connector/app/kb.py` `seen_before` counts runbook notes. It does not key findings on a root cause, so no finding reuse exists.
- The investigate prompt reads `runbooks/` and `incidents/` by name (`agent/prompt-investigate.md`), not by root cause.

## Scope

- Add an `alert_links` table (`org_id`, `duplicate_alert_id`, `answer_id` (the investigation that answers it), `link_kind` (`duplicate` | `shared_root_cause`), `created_at`).
- In `standin/app.py` `alert()`, for a firing alert whose fingerprint is open or whose monitor and labels match a recent investigation, store a link and post a short reply in the alert's thread pointing to the full answer (ENG-033, VIS-029). Do not post a full answer twice.
- Dedupe across fingerprints for the same monitor within a window (configurable, default 30 minutes), using the monitor name and key labels. Mark it as `duplicate`.
- Root-cause finding reuse: store a `root_cause_key` (normalised root cause text plus affected service) on each investigation. When a new alert's triage or investigation produces the same key, reuse the stored finding and link (`shared_root_cause`) instead of re-running the deep path (WF-033). The reuse decision is recorded.
- The duplicate link is a message with a link to the answer's thread. It is posted in the alert's own thread (M08-06).

## Acceptance criteria

- [ ] A duplicate fire of an investigated alert gets one short link message in the alert thread, pointing to the one full response (ENG-033, WF-027).
- [ ] No second full investigation answer is posted for a duplicate (ENG-033, VIS-029).
- [ ] Duplicates from different fingerprints of the same monitor within the window are linked to the first answer (VIS-029).
- [ ] After an incident closes, a repeat fire links to the earlier answer, not a fresh one (WF-027).
- [ ] An alert whose `root_cause_key` matches a stored investigation reuses its finding and records `shared_root_cause` (WF-033).
- [ ] A reuse decision is visible in the investigation record (which finding was reused and why).
- [ ] A new root cause does not reuse a finding (negative case).

## Tests

- Unit tests in `tests/`:
  - Fingerprint dedupe while open, and after close (fake store).
  - Cross-fingerprint dedupe inside and outside the window.
  - `root_cause_key` normalisation: same cause with different wording gives the same key; different services do not.
  - Reuse path: reuse and no-reuse cases, with the deep path not called on reuse.
- Existing `standin` behaviour for the locked e2e scenarios must stay the same. Do not edit `e2e/`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-033 | The system shall answer a repeated alert once in full and link each duplicate post to that answer. | T |
| REQ-VIS-029 | Duplicate fires of one monitor shall receive one full response, and the duplicates shall link to it. | T |
| REQ-WF-027 | A duplicate fire of an already-investigated alert gets one full response, and duplicates link to it. | T |
| REQ-WF-033 | An alert that shares a root cause with an already-investigated alert reuses that finding instead of re-deriving it. | T |

## Notes

- Depends on M08-06 for thread replies, and M05 for fingerprint dedupe and alert storage. The fingerprint dedupe in M05 may replace the code in `standin/app.py`; coordinate so the logic is in one place.
- Cross-epic: the root-cause key and the reuse rule are investigation-core work (M07 finding reuse). This ticket owns the alert-side link and the reuse decision point.
- Waits on decision D20 ([DECISIONS.md](../../DECISIONS.md)): What is the default dedupe window across fingerprints? The plan uses 30 minutes. The spec does not state one.
- Risk: a wrong reuse hides a new cause. Show the reused finding with its investigation link, and allow a correction (M08-06) to force a fresh run.
