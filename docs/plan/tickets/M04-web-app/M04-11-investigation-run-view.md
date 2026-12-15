---
id: M04-11
title: Investigation run view (theories, evidence trail, report with citations)
epic: M04
priority: P1
status: todo
size: M
depends_on: [M04-10, M02-05]
reqs: [REQ-WEB-002, REQ-WEB-003]
---

## Goal

Build the investigation run view: theories, the evidence trail, and a report panel whose citations open in a new
tab; plus the controls Steer, @-mention, the report menu with Reinvestigate alert as the default, and thumbs up and
thumbs down. The view is the page the epic's exit criterion ("the run view shows evidence that reopens its query")
needs.

## Current state

- Evidence and `ruled_out` come back in the investigate result and go to `events.jsonl` (`connector/app/flow.py`,
  `root_cause_posted`). No hypotheses (theories) model and no web view.
- Only @-mention exists, and only as `ask` in incident channels (`connector/app/flow.py` `on_mention`, line 443).
  No steer, reinvestigate or thumbs anywhere.
- Citations are not yet stored as typed objects (M07 adds typed citations and stored queries).

## Scope

- Web route `/investigations/{id}`: tabs or panels for Theories, Evidence, Report. Read from the M1 tables and the
  M07 hypothesis and citation objects. Until M07 ships, the view renders the flat investigate result (root cause,
  evidence, ruled_out) as one theory list.
- Report panel: markdown report; each citation is a link that opens in a new tab (`target="_blank"`,
  `rel="noopener noreferrer"`) to the citation route `/citations/{id}` (route created here, reads the stored query and
  result hash from the evidence ledger, M02).
- Controls (buttons on the view):
  - Steer: text box; `POST /api/v1/investigations/{id}/steer` sends a steer message to the running turn (depends on
    M07 steer; this ticket adds the route and the UI, returns 409 when no turn is running).
  - @-mention: same as `ask` from Slack (M11 owns the Slack side); the web box posts a follow-up question.
  - Report menu (⋯): Reinvestigate alert (default option, first in the list), other items come later.
  - Thumbs up / thumbs down: `POST /api/v1/investigations/{id}/feedback` with `value` in `up` | `down` and an optional
    comment; stored in `investigation_feedback` with `org_id` and `user_id`.
- Role checks: users without `investigations.run` see the view and the report, with no Steer, Reinvestigate or feedback buttons.
- Ownership: the view is available only when M04-10 visibility allows it.

## Acceptance criteria

- [ ] The run view renders theories, evidence and the report for a completed investigation from stored data alone (no Slack call).
- [ ] Each citation link has `target="_blank"` and `rel="noopener noreferrer"`.
- [ ] A citation route returns the stored query text and result hash, and 404 for a citation of another org.
- [ ] Steer returns 409 when no turn is running and 202 when a steer message is queued.
- [ ] Reinvestigate is the first and default item in the report menu and starts a new turn for the same alert.
- [ ] Thumbs up and down each write one `investigation_feedback` row; a second click updates the row, not adds one.
- [ ] A user without `investigations.run` sees the view with no Steer, Reinvestigate or thumbs controls, and the API returns 403 for those POSTs.
- [ ] A user not allowed to see the investigation (M04-10) gets 404.

## Tests

- Unit tests in `tests/`: feedback upsert logic, steer 409/202 state machine, role-to-control matrix, citation
  link attribute builder, visibility check. No network.
- Web component tests with a mocked API in `control/web/` (report renders citations with new-tab attributes).
- Integration test `control/tests/test_run_view.py` (new folder) using a seeded completed investigation.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WEB-002 | The Resolve investigation view shall show theories, the evidence trail and a report panel whose citations open in a new tab. | R |
| REQ-WEB-003 | The Resolve investigation view shall offer Steer, @-mention, the report ⋯ menu with Reinvestigate alert (default option), and thumb up and thumb down controls. | R |

## Notes

- Priority P1. Typed citations, hypotheses with status, and steer are M07 (Investigation core v2). The view can ship
  on the flat result first and gain theories later without a schema change if M07 keeps the `investigation_id` key.
- Cross-epic: the Slack @-mention path is M11 (Slack v2). Web @-mention here calls the same ask turn.
- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): Retention (M04-09) can delete raw evidence after an investigation ends, which would stop citations from
  reopening their query. Which default wins: keep the stored query text (this ticket assumes it is kept as metadata),
  or keep the result hash only?
- Waits on decision D15 ([DECISIONS.md](../../DECISIONS.md)): Should thumbs feed the tuning loop (M13) now, or only be stored for analytics (M12)?
- Soft link: M07-01 (theories from the hypothesis ledger); until then the flat investigate result renders as one theory list.
- Soft link: M07-05 (typed citations); until then citations link to the evidence ids of the flat result.
- Soft link: M07-09 (Steer on a running turn); until then the Steer button is hidden and the route returns 409.
