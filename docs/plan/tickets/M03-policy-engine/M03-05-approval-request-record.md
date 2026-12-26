---
id: M03-05
title: Durable approval request record
epic: M03
priority: P0
status: done
size: M
depends_on: [M01-01, M03-01]
reqs: [REQ-GOV-039, REQ-WF-084, REQ-GOV-076, REQ-ENG-123]
---

## Goal

Replace the in-memory proposal dict with one durable approval request row per action that needs approval. The row holds the exact tool and arguments fixed at filing, the reason, the evidence, the source, the expected outcome, and the risk fields the card shows.

## Current state

- Pending proposals: `self.proposals` dict in `connector/app/flow.py:54`, keyed by `proposal_id` (`prop-<12 hex>`), value `{state, channel, ts, fix, plan}`. Lost on restart; see CLAUDE.md "Memory only: pending fix proposals".
- The plan is stored at filing (`plan = M.fix_plan(fix)`, line ~218). The card shows action, parameter, target and reason (`messages.fix_proposal_message`, line 248). Evidence is in the earlier root-cause post, not on the card.
- The agent's schema (`agent/schema-investigate.json`) has `fix.action`, `fix.target`, `fix.reason`, `fix.param`. No risk, duration, revert or expected-outcome field.
- Event `fix_proposed` (line 230) records `proposal_id`, `action`, `target`, `params`, `allowed`, `message_ts`.

## Scope

- Postgres table `approval_requests` (M01): `org_id`, `id` (the proposal id, also the `action_id` used in M03-09), `incident_id`, `channel_id`, `tool_id`, `connection_id`, `args` (JSONB, frozen at filing), `args_hash`, `reason`, `evidence` (JSONB: citations, query refs), `source` (alert, channel, issue id), `expected_outcome` (text), `risk_level` (`low`|`medium`|`high`), `duration_estimate` (text), `revertible` (bool), `revert_plan` (text or null), `requested_by` (agent turn id, session id), `permission_at_request`, `state` (see M03-07), `expires_at`, `created_at`, `card_ts`.
- `args_hash` makes the frozen-argument check in M03-03 cheap: `run` compares the hash of the stored args with the hash of what `execute` sends.
- `connector/app/flow.py` writes the row before `fix_proposed` is recorded, and reads it in `on_click` and `execute` instead of `self.proposals`.
- Agent schema additions (optional at first, required for P1 cards): `fix.risk_level`, `fix.duration`, `fix.revertible`, `fix.revert_plan`, `fix.expected_outcome`. Changes go to `agent/schema-investigate.json` and the prompt list; no kind id in `connector/` or `agent/prompt-*.md`.
- `messages.fix_proposal_message` shows the reason, the exact params, the target, and the risk/duration/revert fields when set.
- Evidence reference: the card links to the evidence rows (query, range, result hash) from M02's evidence ledger.

## Acceptance criteria

- [ ] Each action that needs approval creates one `approval_requests` row before the card is posted (GOV-039).
- [ ] The row holds the exact tool, args, target, reason and evidence reference; a test compares the card text with the row (GOV-039, WF-084).
- [ ] `args_hash` equals the hash of the args sent by `execute`; a mismatch refuses the run (WF-084, WF-085).
- [ ] Each row records `source` (the alert or channel that started it) and `expected_outcome` (GOV-076).
- [ ] The card shows action, reason, risk level, duration and whether it can be reverted; a missing value shows "not given", not a blank (ENG-123).
- [ ] Rows survive a connector restart: a test restarts the process between filing and click and the Approve still works.
- [ ] Every row has `org_id`.
- [ ] `fix_proposed` event still written, with the same `proposal_id`.

## Tests

- Unit, `tests/test_approval_request.py` (new): row creation, args hash, card rendering with and without the P1 fields, restart survival with a fake store.
- Unit: `tests/test_messages.py` (existing) extended for the new card fields.
- Unit: `tests/test_consistency.py` still passes after schema change.
- Locked e2e (`e2e/happy_path.py`, `e2e/strict_check.py`) must still pass; they check the event names, which must not change.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-039 | Every action that needs approval shall create a pending request that carries the exact change and the reason before anything runs. | R,T |
| REQ-WF-084 | An approval request shows the exact tool and arguments fixed at filing, the reason, and the evidence. | R,T |
| REQ-GOV-076 | Each action shall record the reason, the source chat, alert or issue that started it, and the expected outcome that Resolve gave for it. | R |
| REQ-ENG-123 | The system shall show a proposed fix with its action, reason, risk level, duration and whether it can be reverted. | R |

## Notes

- Depends on M01 (Postgres and the job queue). Until M01 lands, do not ship a file-based store for this table.
- The `expires_at` column is set here but used in M03-07.
- Cross-epic: evidence rows (query, range, result hash) come from M02. If M02 is not ready, store the evidence reference as the existing event id.
- Cross-epic: the expected outcome is a model output. It must be stored as text and never parsed as a status (the status comes from M03-08).
- Question: Should `risk_level` be set by the agent or by a fixed table per action? Proposed: fixed table per tool in the registry (M03-01), with the agent allowed to raise it, never lower it. **Default (applies unless the owner objects):** a fixed table per tool in the M03-01 registry; the agent may raise it, never lower it.
