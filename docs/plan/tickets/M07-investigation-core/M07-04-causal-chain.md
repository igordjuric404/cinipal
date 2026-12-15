---
id: M07-04
title: Causal chain and originating failure
epic: M07
priority: P1
status: todo
size: M
depends_on: [M07-01]
reqs: [REQ-ENG-065, REQ-ENG-067, REQ-ENG-068]
---

## Goal
Separate the originating failure from its downstream symptoms, and produce one causally consistent root cause whose
chain from the root cause to the trigger is stored as links, each citing evidence.

## Current state
- `agent/schema-investigate.json` `root_cause`: `component` (origin) and `trigger_component` (what set it off).
  No list of symptoms, no links, no consistency check.
- `agent/prompt-investigate.md` step 3: "Follow the symptom back" (prose only).
- `connector/app/messages.py` `root_cause_message` (line 208): prints `Component` and `Trigger` lines.
- Remediation is one `fix` object (`agent/schema-investigate.json`); no path from root cause to fix beyond the one action.

## Scope
- Schema (`agent/schema-investigate.json`): add `symptoms[]` (`component`, `observed`, `evidence_refs[]`) and
  `causal_chain[]` (ordered links: `from_component`, `to_component`, `mechanism`, `evidence_refs[]`), from the origin
  to the trigger. Both optional at schema level; the validator (below) requires them when `trigger_component` differs from `component`.
- Consistency check in code (`connector/app/causal.py`): the chain starts at `root_cause.component`, ends at
  `trigger_component`, each link's components are in the service-card component list, and each link has at least one evidence ref in the ledger.
  A failing check sets `confidence` to `low` and adds the reason to `missing_or_contradictory` (used by M07-06).
- The fix must target the origin (`fix.target` must equal `root_cause.component` or a component on the chain). A mismatch is reported, not silently posted.
- Prompt step 3 rewritten as an explicit procedure: list symptoms, find the earliest log/metric point per component, the origin is the earliest component whose cause is not another component's symptom.
- Slack: `root_cause_message` shows the chain as a short list (`A -> B -> C`) with links to evidence.

## Acceptance criteria
- [ ] The result has `symptoms` and `causal_chain`; when `trigger_component` differs from `component`, `causal_chain` is non-empty.
- [ ] A chain whose first link does not start at the origin, or whose last link does not end at the trigger, fails the consistency check (unit test).
- [ ] Each link has at least one evidence ref that resolves to a stored evidence item; an unresolved ref fails the check.
- [ ] `fix.target` that is not on the chain is flagged in the result and in the Slack message.
- [ ] The Slack root cause message shows the chain when present and says "no chain" when not.
- [ ] `ruled_out` components are not present in `symptoms` as origin (a test checks no component is both ruled out and the origin).

## Tests
- Unit: consistency check with valid, broken-start, broken-end, unresolved-ref and ruled-out-origin cases.
- Unit: `root_cause_message` with and without a chain.
- Unit: schema validation for the new arrays (required only when a trigger differs).
- Live check (new unlocked script `scripts/chain_check.py`): one cascading fault shows a chain of two or more links.

## Requirements covered
| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-065 | The system shall distinguish an originating failure from its downstream symptoms. | R,T |
| REQ-ENG-067 | The system shall produce one causally consistent root cause with an evidence chain and a remediation path. | T |
| REQ-ENG-068 | The system shall produce a causal chain from the root cause to the trigger in which each link cites evidence. | R |

## Notes
- REQ-ENG-067 asks for one root cause with a remediation path. The remediation path here is the one `fix` action of the investigation; multi-step plans belong to M16 and are not in this ticket.
- The kind ids of the fault scenarios must not appear in `connector/` or `agent/prompt-*.md` (`tests/test_consistency.py`). Use component names only.
- Question: The spec's causal-chain scoring (ENG-069, a 0.8 pass score) is not in the M07 input. Is it wanted for the eval harness (M13) only? This ticket does not add scoring. **Default (applies unless the owner objects):** no; it belongs to the M13 eval harness.
- Depends on M07-01 for the stored evidence refs; the link evidence uses the same ledger as M07-05.
