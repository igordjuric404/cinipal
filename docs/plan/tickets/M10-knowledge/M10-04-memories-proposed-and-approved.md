---
id: M10-04
title: Memories proposed in chat and approved by a person
epic: M10
priority: P1
status: done
size: M
depends_on: [M10-03]
reqs: [REQ-ENG-100, REQ-ENG-154, REQ-KNW-089, REQ-KNW-090, REQ-KNW-091, REQ-KNW-096, REQ-SLK-039, REQ-SLK-040, REQ-WF-169]
---

## Goal

Give the agent a memory type: a fact about the environment, proposed during an investigation and kept only after a person approves it, with Approve, Reject and Download actions in Slack and in the thread, a link from each approved memory to its investigation, and a memory store that later investigations read across the org.

## Current state

- No memory concept exists. Only runbook drafts (`connector/app/runbook.py`) are proposals.
- `connector/app/runbook.py` `draft_message()` posts a top-level channel message with buttons, not a thread reply.
- `kb.save_note()` writes an incident note (`incidents/*.md`) with the approver name and channel (`runbook.py` `note_body()`), but no link to a session.
- Shared knowledge across agents is the `kb/` volume and incident notes. Only approved runbook drafts write back to it.
- Slack handlers: `connector/app/main.py` (no memory action ids).

## Scope

- Memories are rows of `knowledge_documents` with `kind = 'memory'` and status `published` only after approval (M10-03 lifecycle).
- Memory card (Block Kit) in the investigation thread for Slack-started investigations, and in the session for web-started ones. The card shows the memory title and the text being saved, with Approve, Reject and Download. Action ids `memory_approve`, `memory_reject`, `memory_download` in `connector/app/main.py`.
- Card stays pending until a person decides; the decision line replaces the buttons, the same as the web app (REQ-KNW-096). The approve or reject reply is in the same thread (REQ-SLK-040).
- `Download` attaches the full memory as a `.md` file.
- Each approved memory stores `source_investigation_id` and a link to the session (the web URL is M04; the Slack permalink is used until then) (REQ-KNW-091, REQ-WEB-026).
- Memories cannot be created by hand: the only creation path is an investigation proposal (REQ-KNW-093 is not in this ticket; the API rejects manual creation).
- Shared memory read: investigations and the ask turn read `published` memories through the knowledge search (M10-02). Memories are written to `/kb/memories/` in the volume on publish.
- Memory proposal from the existing investigate schema (`memory_candidates`, M10-03).

## Acceptance criteria

- [ ] A memory proposal appears as a card in the investigation thread, with the memory text and the three buttons (REQ-ENG-100, REQ-SLK-039).
- [ ] Approve and Reject each change the card to a decision line, keep the proposal in the store, and are visible in the same thread (REQ-SLK-040, REQ-KNW-096).
- [ ] A rejected memory is never read by an investigation; an approved one is read after `published` (REQ-KNW-090, REQ-KNW-095).
- [ ] Download returns the full text as a Markdown file.
- [ ] Each approved memory shows the investigation that produced it with a link (REQ-KNW-091).
- [ ] A memory is visible in the session and in Slack with the same status (REQ-KNW-089).
- [ ] Two clicks on Approve publish once (idempotent on the proposal id).
- [ ] An approved memory is used by a new investigation with no restart; the cross-agent learning works for both the investigate and ask turns (REQ-ENG-154, REQ-WF-169).

## Tests

- Unit (`tests/test_memories.py`, new): card blocks for pending, approved and rejected states, idempotent approve, reject excludes from retrieval, download content, link fields present.
- Unit for the action handlers with a fake Slack client (pattern in `connector/app/runbook.py` `on_click`).
- Live check (new file `scripts/memory_check.py`, not locked): run an incident that produces a memory candidate, approve it in the test workspace, start a second incident, confirm the memory text is in the second investigation's input.
- No test in `e2e/` is changed.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-ENG-100 | The system shall include a memory proposal card in a chat thread when the agent proposes to remember something. | T |
| REQ-ENG-154 | The system shall maintain a shared memory across agents that persists learnings from past investigations. | R |
| REQ-KNW-089 | Show each memory proposal in the session and, for a Slack-started investigation, also as a review card in the same thread. | T |
| REQ-KNW-090 | Offer Approve, Reject and Download actions on each memory proposal. | T |
| REQ-KNW-091 | Show, for each approved memory, the investigation that produced it, with a link to that session. | T |
| REQ-KNW-096 | Keep a Slack memory card pending until a person decides, with the same result as the web app. | T |
| REQ-SLK-039 | Traversal shall offer a feedback option and a memory-proposal card in Slack investigation threads. | T |
| REQ-SLK-040 | Traversal shall let a person approve or reject a memory proposal in the same Slack thread. | T |
| REQ-WF-169 | A Traversal memory is proposed by the system and kept only after a person approves it. | T |

## Notes

- REQ-SLK-039 also names a feedback option in the same thread. The feedback part is delivered in M10-13 (REQ-SLK-013 and REQ-VIS-066 there). This ticket delivers only the memory card.
- Names "Traversal" in the requirement text are the benchmark product. Cinipal uses the same behaviour.
- The web view of memories (REQ-WEB-026) is in M10-16.
- Memory vs schedule vs standing instruction (spec A4.3) is out of this ticket; instructions are M10-05.
- Question: Should a rejected memory be kept (for audit, not for retrieval) or deleted? The plan keeps it, excluded from retrieval. **Default (applies unless the owner objects):** keep it for audit, excluded from retrieval.
- Depends on the thread support in M11 for the Slack v2 surface only if the card moves beyond the current `runbook.py` pattern.
