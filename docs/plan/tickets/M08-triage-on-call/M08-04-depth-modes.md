---
id: M08-04
title: Depth modes per filter level
epic: M08
priority: P1
status: done
size: M
depends_on: [M08-02]
reqs: [REQ-ENG-002, REQ-ENG-003, REQ-ENG-004, REQ-WF-005, REQ-WF-006, REQ-WF-039, REQ-VIS-099]
---

## Goal

Let each filter choose how deep Cinipal goes. Investigate filters offer Adaptive (the default), Triage and Always deep. Handle pages filters always run a deep investigation with no choice. Adaptive alerts start as a triage and are metered as an investigation only if they escalate.

## Current state

- Only one investigate path exists: `connector/app/flow.py` `run_incident` (line 188) starts the single investigate turn for every `inc-` channel.
- `agent/prompt-investigate.md` and `agent/schema-investigate.json` describe one depth. There is no mode field and no triage prompt.
- No mode or metering concept exists. Usage metering is in M12.
- `kb/` runbooks are read in the investigate step (`prompt-investigate.md` step 1).

## Scope

- Add `mode` to each filter (`triage` | `adaptive` | `always_deep`) for Investigate filters. Default `adaptive`. Handle pages filters store `always_deep` with no edit control in the UI or API.
- Pass the mode to the turn as an option in `flow.py` `run_incident`. The turn dispatch picks a prompt and schema pair:
  - `triage`: new `agent/prompt-triage.md` and `agent/schema-triage.json` (built in M08-05).
  - `always_deep`: the existing investigate prompt and schema.
  - `adaptive`: run triage first, then escalate to deep when the triage outcome says so (ENG-007, M08-05).
- A Handle pages alert always runs the deep path. The UI and API reject any mode change for it.
- Record the mode used and the metering type on the investigation row (`investigation_mode`, `metered_as` = `triage` | `investigation`) so M12 can count it. Adaptive counts as an investigation only if it escalates (VIS-099).
- Keep the existing investigate prompt unchanged for `always_deep`, so the locked replay in `agent/fixtures/replay-investigate.jsonl` still matches.

## Acceptance criteria

- [x] An Investigate filter defaults to `adaptive` (REQ-ENG-002).
- [x] An Investigate filter can be set to Triage, Adaptive or Always deep (REQ-ENG-003, REQ-WF-006).
- [x] Every Handle pages match runs a deep investigation and no mode can be chosen for it (REQ-ENG-004, REQ-WF-005).
- [x] Continue Investigation is available for a Triage result regardless of the filter's configured mode (REQ-WF-039).
- [x] An Adaptive alert that is triaged and not escalated is recorded as metered `triage`, not `investigation` (REQ-VIS-099).
- [x] An Adaptive alert that escalates is recorded as metered `investigation` (REQ-VIS-099).
- [x] An alert under `always_deep` runs the existing investigate prompt and schema unchanged.

## Tests

- Unit tests in `tests/`:
  - Mode validation: Handle pages rejects any mode other than `always_deep`; Investigate defaults to `adaptive`.
  - Turn dispatch picks the right prompt and schema for each mode (fake agent runner).
  - Metering field: triage-only is `triage`; escalated is `investigation`.
- `tests/test_consistency.py` must still agree on schema and prompt lists.
- Locked replays are not edited. Adaptive and triage tests use new unlocked replay files, for example `agent/fixtures/replay-triage.jsonl`, which needs a note in `docs/test-contract.md` if the team adds it. Do not touch `e2e/`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-002 | The system shall default an Investigate-level alert filter to Adaptive mode. | R |
| REQ-ENG-003 | The system shall offer Triage, Adaptive and Always deep investigate as selectable modes for an Investigate-level filter. | R |
| REQ-ENG-004 | The system shall run a deep investigation for every alert matched by a Handle pages filter, with no mode selection. | R |
| REQ-WF-005 | A Handle-pages filter always runs a deep investigation and offers no mode choice. | R |
| REQ-WF-006 | An Investigate filter offers Adaptive (default), Triage, and Always deep investigate. | R |
| REQ-WF-039 | Escalating a Triage to a deep investigation is available via Continue Investigation regardless of the alert's configured mode. | R |
| REQ-VIS-099 | In adaptive mode, each alert shall start as a triage and shall be metered as an investigation only if it escalates. | R |

## Notes

- Depends on M08-02 for the filter object and on M07 (investigation core v2) for the deep path. Until M07 lands, `always_deep` is the current investigate turn.
- Metering: the rule itself is in this ticket. The billing and limits pipeline is M12.
- Risk: the spec says Adaptive may skip triage for alerts that look consistently low value. This plan does not do that (triage always runs first). Record it as a question.
- Question: Should Adaptive learn from past engagement (spec A2.1 signals: viewing reports, replies, button clicks)? This ticket only sets the default. The learning weights are not in scope and are not stated in the spec. **Default (applies unless the owner objects):** no learning; only the default setting.
- Soft link: M07-03 (the verifier-gated deep path); until then `always_deep` is the current investigate turn.
