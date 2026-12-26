---
id: M06-04
title: Reasoning and evidence trail per Worker action
epic: M06
priority: P0
status: done
size: M
depends_on: [M06-01, M06-02, M02-05]
reqs: [REQ-DEP-205, REQ-GOV-108]
---

## Goal

Keep, for each Worker turn, the evidence queries it ran (with time range and result hash) and its reasoning chain (hypotheses, evidence, ruled-out causes, final diagnosis), linked from the audit record by ID rather than copied into it.

## Current state

- `agent/bin/cinipal-logs` and `cinipal-metrics` run the queries; nothing records them. The tool server (M02) is not built yet, so evidence recording is a M02 requirement this ticket consumes.
- `connector/app/flow.py` line 214 stores the whole agent `result` (`root_cause`, `evidence`, `ruled_out`, `seen_before`) in `root_cause_posted`. There are no hypothesis objects.
- Agent sessions live on volumes `cinipal-agent-state-<channel id>` (see CLAUDE.md, State).

## Scope

- Evidence: each read through the M02 tool server writes an evidence row: `evidence_id`, `turn_id`, `action_id` (if any), `tool`, `query`, `range_start`, `range_end`, `result_sha256`, `result_bytes`, `time`. The query text is stored, redacted by M06-02. The result body is not stored in the audit path.
- Reasoning trail: a table `investigation_trail` (`trail_id`, `org_id`, `turn_id`, `incident_id`, `kind` in `hypothesis`, `evidence`, `ruled_out`, `diagnosis`, `status`, `reason`, `payload`). Written from the agent's `cinipal_result` (extend `agent/schema-investigate.json`, `agent/prompt-investigate.md` with a hypotheses array). Redacted by M06-02 before write.
- Audit linkage: the `root_cause_posted` audit row stores `trail_id` and evidence IDs, not the reasoning text.
- Admin read: `GET` of a trail through the M08 audit query API (M06-08 scope) returns the trail to admins only.

## Acceptance criteria

- [ ] Each `cinipal-logs` or `cinipal-metrics` call in an investigate turn produces one evidence row with query, range and result hash.
- [ ] The `root_cause_posted` audit row contains `trail_id` and evidence IDs and no reasoning text (test).
- [ ] `investigation_trail` rows hold the hypothesis list with status and reason, the evidence references and the final diagnosis.
- [ ] A trail for an incident can be fetched by an admin, and a non-admin gets 403 (depends on M06-09).
- [ ] No trail or evidence row stores a result body or a token (test with a planted token in a query).
- [ ] Turn IDs match the `agent_started` and `agent_finished` events.

## Tests

- Unit tests in `tests/test_audit_trail.py` (new, unlocked): hash of a known body, redaction on a planted token, trail shape from a sample `cinipal_result`. No network.
- Schema change is a prompt and schema edit: run `make build` after editing `agent/` (prompts and schemas are built into images).
- `make test`, `make lint`.
- Locked: `agent/fixtures/replay-investigate.jsonl` is locked. The schema change must keep the replay valid; if it cannot, stop and raise it rather than edit the fixture.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-205 | Traversal shall record every Worker action with its reasoning and evidence in the audit log. | T |
| REQ-GOV-108 | Traversal investigations shall retain a reasoning chain with hypotheses, evidence and the final diagnosis as part of the audit record. | T |

## Notes

- Waits on decision D11 ([DECISIONS.md](../../DECISIONS.md)): REQ-GOV-097 says audit records exclude the reason for an action, while REQ-DEP-205 and REQ-GOV-108 require reasoning in the audit record. This ticket keeps the reasoning in `investigation_trail` and the audit row only references it. Owner must confirm this reading.
- Dependency: M02 evidence ledger (query, range, result hash) is the source of evidence rows. M07 adds hypothesis objects; this ticket stores what the agent returns today in the same shape.
- The locked replay fixture constrains the prompt and schema change.
