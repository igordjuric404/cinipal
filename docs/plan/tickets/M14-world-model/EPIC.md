---
id: M14
title: World model
phase: 3
priority: P1
status: todo
depends_on: [M09]
---

## Goal
Give the agent a live model of the customer's services, dependencies, deploys and code changes, built from telemetry and source repositories without a hand-kept configuration database, and keep raw telemetry only while an investigation needs it.

## Why
Gap areas: 03 investigation engine (ENG E11, world model and telemetry reduction) and, for the parts not in this slice, KNW E11 and KNW E6 (see the gap map). This file covers the early slice only: two requirements from the input file, REQ-ENG-153 (runtime queries, no raw retention) and REQ-ENG-157 (code and change history).

Today the agent queries Loki and Prometheus live, but raw tool output stays in each incident's session volume with no retention rule. No repository is connected and no change history is indexed. See `docs/product/gaps/03-investigation-engine-gaps.md`.

## Child tickets
| id | title | priority | size | depends_on | reqs | order |
|---|---|---|---|---|---|---|
| M14-01 | Raw telemetry retention limited to active investigations | P1 | M | M02-05, M06-02 | 1 | 1 |
| M14-02 | Code and change history ingestion from GitHub | P1 | L | M01-01, M02-05, M06-02, M09-04 | 1 | 2 |

Total: 2 requirements, both P1, from this slice.

## Exit criteria
- [ ] After an incident closes and the retention window passes, no raw Claude Code session output remains for it, and its findings and evidence ledger remain.
- [ ] `ask` on a swept incident explains the deletion and starts no agent turn.
- [ ] A configured GitHub source produces change events and code search results with file paths and line numbers, per org.
- [ ] The agent reaches repository data only through read-only tools on the tool server.
- [ ] `make test` and `make lint` pass. No locked file was edited.

## Out of scope
The rest of the M14 deliverables are not in this input and are not ticketed here: the service catalog from Kubernetes and traces, the dependency graph from service-graph metrics, baselines, the change feed for deploys, flags and annotations, log pattern reduction (REQ-ENG-150 to 152), the live model rebuild (REQ-ENG-147, 148, 149, 154 to 156), and the service browser. Items from the area epics KNW E11 and KNW E6 are not in this slice either. Requirements in the same area that are not in this input are not counted here.

## Risks and open questions
- Question: The gap map places M14 in phase 3 (P2), but the two requirements in this slice are P1. Which priority applies? This file uses P1, the requirement priority. **Default (applies unless the owner objects):** P1, the requirement priority.
- Question: M14-02 is size L, and the check script requires each requirement in one ticket. Should the owner split REQ-ENG-157 in the spec (change history and code index) so that the ticket can be split? **Default (applies unless the owner objects):** keep one ticket and flag its size as L; do not edit the spec.
- Waits on decision D19 ([DECISIONS.md](../../DECISIONS.md)): GitHub auth model (GitHub App per customer, or a token per connection). This affects the M02 credential store.
- Dependencies: M09 must deliver the GitHub read connector before M14-02 can start. M01 and M02 must be in place for both tickets. M14-01 can start earlier than M14-02 once M01, M02 and M06 exist.
- Risk: the session file layout under `/state/claude/` must be confirmed by one real run before the retention sweep is written.
- Risk: the rest of the M14 scope (service catalog, live model) is large. Planning it before this slice ships is a separate step.
