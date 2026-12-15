---
id: M10-05
title: Instruction layers and always-included guidance document
epic: M10
priority: P1
status: todo
size: M
depends_on: [M10-01, M10-03, M04-02]
reqs: [REQ-KNW-003, REQ-KNW-101, REQ-KNW-104, REQ-KNW-107, REQ-KNW-111, REQ-WEB-037]
---

## Goal

Add the org guidance document (`CINIPAL.md`, always included in every chat and investigation, about 10,000 characters) and the personal, channel and per-Worker instruction layers, with a fixed precedence and a rule that no layer can override guardrails or the evidence and citation rules, and let a user change an instruction by saying so in chat.

## Current state

- No guidance document and no instruction layers exist. Prompts are fixed files: `agent/prompt-investigate.md`, `prompt-ask.md`, `prompt-runbook.md`, `prompt-verify.md`.
- `kb/services/*.md` is read first in each investigation (`prompt-investigate.md` step 1). It is service cards, not guidance; there is no size cap.
- The guardrails are fixed in the prompts and in the deny rules of `agent/bin/cinipal-agent` (`--permission-mode dontAsk`).
- `agent/prompt-ask.md` is read-only and cannot save a change (REQ-KNW-107 needs the proposal path from M10-03).
- Web Personalization does not exist (M04 is the web shell).

## Scope

- Table `instructions(id uuid pk, org_id uuid not null, layer text check in (org_guidance, personal, channel, worker), owner_id uuid null, channel_id text null, worker_id uuid null, body text, size_chars integer, created_by, updated_at)`, with a check of `size_chars <= 10000` for the guidance layer and `<= 5000` for worker layers (REQ-KNW-111, REQ-KNW-105 is outside this ticket; the 5,000 cap is set here because the layer shares the table).
- The guidance document is one row for the org and is always included: its text is put in the input of every chat, investigation and runbook turn (`connector/app/flow.py` input builders), and the prompts state its precedence.
- Precedence in code: Slack channel context gets personal and channel instructions with channel winning on conflict; DM and web get personal only (REQ-KNW-102 and REQ-KNW-103 are not in this ticket, but the layer resolver built here is their base).
- Layer resolver `instructions.resolve(context)` returns the ordered text blocks. A guard strips or rejects any layer text that asks to ignore guardrails or citation rules (a fixed list of phrases checked in code and a rule in the prompt). The prompts keep their own guardrail text, placed after the layers.
- Chat change: the `ask` turn can propose an instruction change as a `guidance_edit` or personal-layer proposal (M10-03). On approval the change is saved and the user gets a confirmation message (REQ-KNW-108 is a small add-on here).
- Web Personalization page and its "Instructions for Cinipal" field (WEB-037) is delivered as a form in the M04 shell; the storage is the table above.

## Acceptance criteria

- [ ] The guidance document is included verbatim in the input of every investigate, ask and runbook turn (asserted in unit tests of the input builders) (REQ-KNW-003, REQ-KNW-111).
- [ ] A guidance body over 10,000 characters is rejected at save with a clear error.
- [ ] In a Slack channel, channel instructions win over personal instructions on the same point; in a DM or web context only personal instructions are returned (REQ-KNW-101).
- [ ] A layer that tries to switch off the citation or evidence rules is rejected or stripped; the test set includes at least five such phrases (REQ-KNW-104).
- [ ] A chat message "from now on ..." creates a proposal, is saved only after approval, and the saved change is used in the next session (REQ-KNW-107).
- [ ] Saving an instruction from chat sends a confirmation message (REQ-KNW-108 add-on).
- [ ] Personal instructions entered in the web app apply to Slack and web investigations of that user (REQ-WEB-037).

## Tests

- Unit (`tests/test_instructions.py`, new): resolver precedence matrix (Slack channel, DM, web), size caps, guard phrases, guidance included in each turn's input builder.
- Unit for the prompt build: the guardrail text is last in the assembled prompt.
- Live check (new file `scripts/instructions_check.py`, not locked): set guidance, run an alert, confirm the agent input contains it (read the logged input; do not print secrets).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-003 | Provide a team-level and org-level Resolve.md that is included in every chat and every investigation. | R |
| REQ-KNW-101 | Provide three instruction layers: personal, channel and per-Worker. | T |
| REQ-KNW-104 | Prevent any instruction layer from overriding security guardrails or evidence and citation rules. | T |
| REQ-KNW-107 | Let a user change instructions by stating the change in chat, and keep that change for later sessions. | T |
| REQ-KNW-111 | Provide Resolve.md as an always-included guidance document with a stated size of about 10,000 characters. | R |
| REQ-WEB-037 | Traversal Personalization shall accept instructions that apply to every investigation the user runs in Slack and the web app. | T |

## Notes

- The file is named `CINIPAL.md` in the blueprint and `Resolve.md` in the spec. The table layer is the source; the file name is a display label until the owner decides (see EPIC QUESTION).
- "Per-Worker" layers are only used when Workers exist (M15). This ticket creates the layer and leaves it empty for Alert and Incident flows; the Worker-specific rules (REQ-KNW-105, 106, 109) are M15.
- The Slack channel management page (REQ-KNW-110) is not in this ticket.
- Team level excluded (no enterprise features).
- Question: Is the 10,000 character guidance limit a hard cap (plan) or advisory? The spec calls it advisory. **Default (applies unless the owner objects):** hard cap at save, with a message; this keeps prompts bounded. The same question is `EPIC/M10:73`.
- Question: The phrase list for the guard is a heuristic. Should it be paired with a model check on the chat change, or is the proposal review (M10-03) enough? **Default (applies unless the owner objects):** proposal review (M10-03) is enough; no model check.
- Soft link: M04-01 (web shell that hosts the Personalization form and its "Instructions for Cinipal" field); until then personal instructions are set only through a chat proposal (M10-03).
