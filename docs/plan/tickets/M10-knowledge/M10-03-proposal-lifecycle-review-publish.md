---
id: M10-03
title: Proposal lifecycle with review and publish states
epic: M10
priority: P1
status: todo
size: M
depends_on: [M10-01, M03-05]
reqs: [REQ-ENG-144, REQ-KNW-038, REQ-KNW-040, REQ-KNW-088, REQ-KNW-092, REQ-KNW-095, REQ-KNW-193]
---

## Goal

Make every knowledge change a stored proposal (new runbook, doc edit, chat-started edit, or memory) that moves through propose, review, approve, publish, with a person's decision required before it takes effect, and with reviewable diffs for changes to existing documents.

## Current state

- `connector/app/runbook.py` is the only proposal path. `DraftStore` (about line 157) holds drafts; `draft_message()` (about line 73) posts Approve, Edit and Discard; `on_click()` (about line 358) and `save()` (about line 430) write only after a click. A stale draft is refused by SHA check (`kb.save_runbook`, base SHA).
- Drafts show the whole text, not a diff. Runbooks only (`agent/prompt-runbook.md`, `agent/schema-runbook.json`).
- Trigger is recovery only: the runbook turn runs after verify says `recovered` (`connector/app/flow.py`). No durable fact or correction is detected.
- `agent/prompt-ask.md` is read-only: a chat cannot propose a change.
- `kb.save_runbook()` writes with one atomic write, visible at once. There is no publishing state.
- Main handlers: `connector/app/main.py` lines 86 to 106 (`runbook_approve`, `runbook_edit`, `runbook_discard`, `runbook_edit_modal`).

## Scope

- Generic proposal row on `knowledge_documents` plus `knowledge_proposals(id uuid pk, org_id uuid not null, kind text check in (runbook_draft, doc_edit, memory, guidance_edit), source text check in (investigation, chat, integration), investigation_id, slack_channel_id, slack_ts, base_sha256 char(64) null, body text, diff text, state text check in (proposed, approved, rejected, publishing, published, stale), decided_by, decided_at, published_at, created_at)`. Migrated from `DraftStore`.
- Review rule: only a click or a web action by an Org member or higher moves `proposed` to `approved`. No code path publishes without it (REQ-KNW-092, REQ-ENG-144).
- Unified diff (`diff` column) for `doc_edit` and for runbook updates, shown in the web app and in Slack as a truncated diff with the full text on request (REQ-KNW-040).
- Chat-started proposals: the `ask` turn can emit a proposal of kind `doc_edit` or `guidance_edit` with the same review (REQ-KNW-038). Its schema and prompt are new; the answer stays read-only.
- Publishing state: `approved` moves to `publishing` and then `published`. Retrieval (M10-02, M10-04 and skills) uses only `published` rows (REQ-KNW-095, REQ-KNW-193).
- A `stale` state when `base_sha256` no longer matches the current document.
- Trigger for memory drafts (REQ-KNW-088): a durable fact or correction detected in the investigation turn creates a `memory` proposal in `proposed` state. The detection is part of the investigate schema (a `memory_candidates` list) and stays a proposal until decided.

## Acceptance criteria

- [ ] No row reaches `published` without a row in `approved` with `decided_by` set (DB check plus unit test) (REQ-KNW-092, REQ-ENG-144).
- [ ] An approved proposal is `publishing` until the write completes, and `published` after; a retrieval during `publishing` does not see the new text (REQ-KNW-095, REQ-KNW-193).
- [ ] A `doc_edit` proposal stores a diff, and the Slack message shows it truncated to the Slack section limit (REQ-KNW-040).
- [ ] A chat message that asks to change a runbook creates a `proposed` row and no file is written (REQ-KNW-038).
- [ ] A draft whose `base_sha256` no longer matches moves to `stale` and writes nothing (existing behaviour kept).
- [ ] Existing runbook draft Approve, Edit and Discard buttons keep working, and the locked e2e runbook path stays green.
- [ ] A durable fact in an investigation produces a `memory` proposal in `proposed` state that is not used by any investigation until approved (REQ-KNW-088).

## Tests

- Unit (`tests/test_runbook.py` extended, `tests/test_knowledge_proposals.py` new): state machine transitions, stale check, diff generation, "no publish without approval" invariant, Slack message truncation.
- Unit for the new `ask` and investigate schema fields (`tests/test_consistency.py` style check that schema enums match the connector).
- Live check (new file `scripts/proposal_lifecycle_check.py`, not locked): start an incident, approve a draft, confirm the state goes `publishing` then `published`.
- Locked e2e (`e2e/`, runbook and happy path) must stay green.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-144 | The system shall require a person to approve every memory or knowledge proposal before it takes effect. | R,T |
| REQ-KNW-038 | Allow chats to add or update Resolve.md, a runbook or a doc. | R |
| REQ-KNW-040 | Propose new runbooks and doc edits from completed investigations as reviewable diffs. | R |
| REQ-KNW-088 | Draft a memory when a durable fact or correction appears during an investigation, and hold it until a person approves it. | T |
| REQ-KNW-092 | Make Traversal never apply a memory without a person's decision. | T |
| REQ-KNW-095 | Make an approved memory available to new investigations only after publishing completes. | T |
| REQ-KNW-193 | Make an uploaded doc or approved memory available to new investigations after it finishes publishing. | T |

## Notes

- "Traversal" in REQ-KNW-092 and REQ-KNW-095 names the benchmark product. Cinipal applies the same rule to its own memories.
- The `ask` turn stays read-only for answers. The proposal is a separate structured output field, and no write runs in the turn (blueprint rule 3: writes never run inside a turn).
- M01 owns the state store and M03 owns approvals. This ticket reuses M03's approval rules for who may decide; a memory decision is an approval of kind `knowledge`.
- Question: Does a runbook draft from recovery still need to be a separate kind (`runbook_draft`) or a `doc_edit` with `base_sha256` set? The plan keeps `runbook_draft`. **Default (applies unless the owner objects):** keep `runbook_draft`.
- Waits on decision D9 ([DECISIONS.md](../../DECISIONS.md)): Should an approval by the investigation's own user count, or must it be a second person? The spec does not say.
- Soft link: M03-11 (approver rules for who may decide a knowledge proposal); until then any org member may decide, and the decider is stored in decided_by.
