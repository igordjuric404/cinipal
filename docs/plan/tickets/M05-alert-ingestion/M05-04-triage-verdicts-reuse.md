---
id: M05-04
title: Triage thread, verdicts and reuse of earlier findings
epic: M05
priority: P1
status: todo
size: M
depends_on: [M05-03]
reqs: [REQ-WEB-004, REQ-SLK-034, REQ-SLK-035]
---

## Goal

Reply to every alert in a watched channel with a verdict (`Address Now`, `Address Soon` or `Alert Needs Update`), impact and fixes, post a triage thread that a person can escalate to a deep investigation with a Continue Investigation button, and reuse an earlier finding when the root cause matches.

## Current state

- `connector/app/flow.py` `on_channel_created()` starts `run_incident` for every prefix channel: there is no triage mode, the first turn is always the full investigate (`WEB-004` gap).
- `agent/schema-investigate.json` has no `verdict` field. `agent/prompt-investigate.md` describes root cause, fix proposal and seen-before.
- "Seen before" is counted by code from KB front matter (`connector/app/kb.py` `seen_before`) and shown as a count. The earlier finding itself is not reused (`flow.py` `run_incident`, about line 213, `seen_before` passed to `M.root_cause_message`).
- Fix buttons and their action table: `connector/app/messages.py` `FIX_ACTIONS`.

## Scope

- Triage run: a new `triage` turn (prompt `agent/prompt-triage.md`, schema `agent/schema-triage.json`) that returns `verdict` (enum `address_now | address_soon | alert_needs_update`), `impact`, `fixes` (may be empty) and `matched_finding` (id of an earlier investigation, or null). Triage is cheaper than a full investigate; the full investigate runs only on escalation.
- Triage thread: the root reply in the alert channel holds the verdict and a `Continue Investigation` button (`action_id: escalate_investigation`, value = investigation id). Clicking it creates an investigate job with `depth: deep` (M07 owns deep mode; here the button starts the existing investigate turn).
- Verdict output: every alert in a watched channel gets one verdict reply (REQ-SLK-034), posted by the bot in the thread.
- Reuse: when `matched_finding` points to an earlier investigation with the same root cause (same KB entry id or same `investigation.root_cause_key`), the reply says "Same root cause as <link> (<date>)" and reuses that finding's fix list, without a new agent turn.
- Store `root_cause_key` on `investigations` (M01-01) so matching is a query, not a model guess. The model proposes the key; code compares it with the stored keys.
- Schema change lands once, shared with M07: `verdict`, `matched_finding`, `root_cause_key` in `agent/schema-investigate.json` and `agent/schema-triage.json`.

## Acceptance criteria

- [ ] Every alert in a watched channel gets exactly one verdict message in its thread; the verdict is one of the three values (schema test).
- [ ] The triage thread has a `Continue Investigation` button; clicking it starts one investigate job and posts the full report in the same thread.
- [ ] When a new alert's `root_cause_key` equals an earlier investigation's, the reply names that investigation and reuses its fixes, and no investigate turn runs (asserted by the absence of an `agent_started` event).
- [ ] When no earlier key matches, the reply shows no reuse line.
- [ ] `seen_before` count (`kb.py`) is unchanged for existing KB incidents.
- [ ] The prompt file contains no fault kind id (`tests/test_consistency.py`).

## Tests

- Unit tests in `tests/`: verdict enum validation of the schema, reuse decision with stored keys (no model), button routing for `escalate_investigation`.
- Schema validation tests for `schema-triage.json` against sample outputs.
- New unlocked `scripts/triage_check.py` with the test Slack workspace: one alert triaged, escalated, one repeat alert reused.
- Locked e2e unchanged. `make build` after prompt and schema edits.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-WEB-004 | The Resolve Triage thread shall offer a Continue Investigation button that escalates to a deep investigation. | R |
| REQ-SLK-034 | Traversal shall reply to every alert in a watched channel with a verdict (Address Now, Address Soon or Alert Needs Update), impact and fixes. | T |
| REQ-SLK-035 | Traversal shall reuse an earlier finding and say so when a new alert shares a root cause with one already investigated. | T |

## Notes

- Overlap with M08 (triage and primary on-call: decisions, shadow mode, escalation criteria). This ticket delivers the verdict and thread; M08 adds decisions, shadow mode and criteria versions.
- Overlap with M07 (investigation core v2: deep mode, hypotheses). The schema change and the `escalate` path must be coordinated with M07; M07 owns depth modes.
- Cross-epic: M10 (earlier findings are KB entries), M11 (feedback buttons).
- Question: Should a triage verdict run for alerts of a filter with `auto_investigate = false` (for example `Alert Needs Update` only)? This ticket assumes triage runs only in watched channels. **Default (applies unless the owner objects):** triage runs only in watched channels, as the ticket assumes.
- Soft link: M07-04 (a causally consistent root cause makes the `root_cause_key` match reliable); until then the key is the model's root cause component plus fix action, unchecked.
