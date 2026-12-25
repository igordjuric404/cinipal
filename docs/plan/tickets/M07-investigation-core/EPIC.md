---
id: M07
title: Investigation core v2
phase: 2
priority: P1
status: todo
depends_on: [M01, M02]
---

## Goal
Turn the single-root-cause investigate turn into a traceable investigation: several candidate hypotheses, each
tested and marked, a verifier that discards unproven conclusions, a causal chain with typed citations, a versioned
report with milestones, and follow-up, stop and feedback controls on the chat surface.

## Why
Gap maps: `docs/product/gaps/03-investigation-engine-gaps.md` (area epics ENG E4, E5, E7) and
`docs/product/gaps/08-visibility-commercial-gaps.md` (VIS E4). Today the investigate result is one `root_cause`
object with `ruled_out` and `evidence` (`agent/schema-investigate.json`), posted once by
`connector/app/flow.py` (`root_cause_posted`, line 214). No hypothesis status, no verifier before posting, no
revision history, no milestones, no feedback. Blueprint: `docs/product/gap-blueprint.md` section 3, row M7.

## Child tickets
| id | title | priority | size | depends_on | req count | build order |
|---|---|---|---|---|---|---|
| M07-01 | Hypothesis ledger: candidates, status, ruled-out evidence | P1 | M | [M01-01] | 3 | 1 |
| M07-02 | Parallel hypothesis tests and investigator roles | P1 | M | [M07-01, M02-05] | 2 | 2 |
| M07-03 | Verifier gate: check, discard, reproduce | P1 | M | M04-09, M06-02, M07-01, M07-02 | 3 | 3 |
| M07-04 | Causal chain and originating failure | P1 | M | M07-01 | 3 | 4 |
| M07-05 | Typed citations and queryable evidence trail | P1 | M | [M02-05, M07-01] | 5 | 5 |
| M07-06 | Report sections, confidence and low-confidence flag | P1 | M | M07-03, M07-04, M07-05 | 5 | 6 |
| M07-07 | Report revisions and milestones | P1 | M | [M01-01, M07-06] | 6 | 7 |
| M07-08 | Investigation list and escalation decision record | P1 | S | M07-07 | 2 | 8 |
| M07-09 | Follow-up on a thread and stop with findings | P1 | M | [M07-02, M01-04] | 2 | 9 |
| M07-10 | Feedback on each investigation and report | P1 | S | [M01-01, M07-06] | 3 | 10 |

Total: 10 tickets, 34 requirements (all of the M07 input).

## Exit criteria
- [ ] Every investigation stores its hypotheses with status and reason, and the ruled-out ones with evidence (M07-01).
- [ ] Hypotheses are tested in parallel child runs with the investigator, verifier and communicator roles (M07-02).
- [ ] A verifier checks each hypothesis before the result is posted; failed conclusions are not reported (M07-03).
- [ ] The root cause comes with a causal chain from the root cause to the trigger, each link citing evidence (M07-04).
- [ ] Each finding carries a typed citation that opens its source, and the query trail is stored (M07-05).
- [ ] The report has the full section set, a flagged low-confidence result, and the confidence explanation (M07-06).
- [ ] Report revisions are kept and the milestones are derived from them, with `measured` set correctly (M07-07).
- [ ] The investigation API lists investigations with filters and cursor paging, and returns the decision record (M07-08).
- [ ] A follow-up in a thread continues the investigation, and a stop finalises it with the findings so far (M07-09).
- [ ] Thumbs-up and thumbs-down feedback is stored per investigation, with the description on thumbs-down (M07-10).
- [ ] `make test` and `make lint` pass; the locked e2e suite stays green (or the owner has accepted a lock change).

## Out of scope
- Requirements of spec 03 and 08 that are not in the M07 input. Examples: sub-agent budgets and cancellation scope
  (ENG-054 to ENG-057, ENG-064), causal-chain scoring (ENG-069), citation preview and source links (ENG-072, ENG-073),
  code and file-line citations (ENG-075 to ENG-078), post-mortem and visuals (ENG-080 to ENG-083, ENG-090 to ENG-095).
  The input does not give their priority; confirm with the owner before planning them.
- Steer and Reinvestigate (ENG-105 to ENG-112), Worker stop and restart (ENG-115 to ENG-117): M15 and M11 scope.
- Web app views of the report and the citation viewer: M04 and M11.
- Metering of follow-ups (ENG-104) and time metrics analytics: M12.
- Enterprise features (owner decision 2026-12-15): the team filter and team-scoped visibility of investigations (REQ-VIS-036, M07-08).

## Risks and open questions
- Waits on decision D5 ([DECISIONS.md](../../DECISIONS.md)): The locked tests (`e2e/`, `agent/fixtures/replay-investigate.jsonl`, `agent/fixtures/replay-verify.jsonl`)
  encode today's result shape. Any new required field in `agent/schema-investigate.json` breaks replay. Is a lock
  change allowed for this epic, or must new fields stay optional until the owner approves?
- Parallel sub-agents and the verifier multiply model cost per investigation. Budgets are out of scope here, but
  the cost per turn must be measured (see M12) before the parallel runs are enabled by default.
- Most of the stored record and the follow-up/stop work need the M01 state store (Postgres). Tickets 07, 09 and 10
  must not be built on the file event log.
- Connectors for traces, deploys and code (needed for ENG-051) belong to M09. Until then the parallel tests cover
  metrics and logs only; the ticket says so.
