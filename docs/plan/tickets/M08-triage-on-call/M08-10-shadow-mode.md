---
id: M08-10
title: Shadow mode: Would close and Would escalate
epic: M08
priority: P1
status: done
size: S
depends_on: [M03-08, M08-09]
reqs: [REQ-ENG-013, REQ-WF-013, REQ-VIS-163]
---

## Goal

Let the org run Cinipal in shadow mode. For every alert, the decision Cinipal would have made is recorded as "Would close" or "Would escalate", while the existing rotation and paging stay exactly as they are. Trust is built before any routing changes.

## Current state

- No shadow mode exists. Every standin alert is investigated and posted with no paging (`connector/app/flow.py` `run_incident`).
- No decision is recorded (see M08-09, which adds the `decisions` table with `would_close` and `would_escalate` values).
- No paging connection exists until M08-08.

## Scope

- Add a per-filter (or per-org) `mode` flag: `shadow` or `live`. Shadow is the default for a new paging connection. Store it on the connection and the filter.
- In shadow mode, the decision path (M08-09) writes `would_close` or `would_escalate` to `decisions` with the same reason, evidence and time-to-decision as live. It never calls the adapter's `resolve` or `escalate`, and never changes a page (WF-013, ENG-013).
- Add a hard guard in the adapter layer: when the connection is in shadow mode, the write methods of `PagingAdapter` (M08-08) are refused and logged. The guard is in code, not in the prompt.
- Show shadow decisions in the alert thread with the label "Would close" or "Would escalate" and in the investigations list (reuses M08-09 display).
- Accuracy report: a count of `would_close` and `would_escalate` against what the person did (the page's final state read from the adapter). This feeds M12 for cost and accuracy. Here, only the data is stored.

## Acceptance criteria

- [ ] In shadow mode, every alert gets a `would_close` or `would_escalate` decision (VIS-163).
- [ ] In shadow mode, the existing rotation runs unchanged: no page is resolved, escalated, acknowledged or reassigned by Cinipal (ENG-013, WF-013, VIS-163).
- [ ] The adapter write methods are refused in shadow mode even if called (guard test).
- [ ] Shadow decisions show the reason, evidence and time-to-decision the same way live decisions do.
- [ ] Switching from shadow to live is an admin action, needs write access and an enabled policy (M08-01), and is audited.
- [ ] Keep live disabled until one end-to-end test against the PagerDuty mock proves both paths: a human approves through M03 and one write is dispatched; a page without approval reaches the on-call person via the existing paging timeout, with no Cinipal write. Verify the same fallback if approval arrives after timeout.

## Tests

- Unit tests in `tests/`:
  - Shadow path writes `would_close` or `would_escalate`; never calls the adapter write methods (spy on the fake adapter).
  - Adapter write refused in shadow mode.
  - Mode switch requires admin and write access (fake policy).
- No locked test changes. Shadow is off for existing `e2e/` runs (the locked tests do not use paging).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-013 | The system shall record Would close and Would escalate decisions without changing routing in the paging tool. | R |
| REQ-WF-013 | Trust-building (Investigate) records Would close and Would escalate without changing the paging tool. | R |
| REQ-VIS-163 | Shadow mode shall record the decision it would have made on every alert while the existing rotation runs unchanged. | R |

## Notes

- Depends on M08-09 (the decision record) and M08-08 (the adapter with its write methods).
- Trust-building (WF-013) and shadow (VIS-163) describe the same mode. This ticket treats them as one flag. Confirm in review.
- Cross-epic: the accuracy and cost reporting is M12 (analytics). This ticket stores the data only.
- Locked-test note: the locked tests do not exercise paging, so shadow mode should not change their results.
