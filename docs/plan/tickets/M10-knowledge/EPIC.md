---
id: M10
title: Knowledge v2
phase: 2
priority: P0
status: todo
depends_on: [M01, M03]
---

## Goal

Turn today's Markdown `kb/` folder into a versioned knowledge store with an org knowledge tier, alert-linked runbooks, skills (`SKILL.md`), memories and other proposals that a person approves before they take effect, instruction layers, a postmortem turn and per-investigation feedback. Every knowledge write goes through a proposal, a review and a publish step, and every row carries `org_id`.

## Why

Gap areas: KNW E1 (knowledge store, tiers, retrieval), KNW E3 (proposals, review, memories), KNW E4 (skills), KNW E8 (feedback), KNW E10 (instructions and channel controls), WF E6 (skills, memory), WF E9 (postmortems and issues), ENG E8 (memories, postmortems, feedback), GEN E9 and VIS E5 and VIS E11 (feedback, setup checklist), SLK and WEB E9 (Slack and web surfaces for knowledge). See `docs/product/gaps/05-knowledge-learning-gaps.md`, `docs/product/gaps/03-investigation-engine-gaps.md`, `docs/product/gaps/04-workflows-gaps.md`, `docs/product/gaps/06-interfaces-apis-gaps.md` and `docs/product/gaps/08-visibility-commercial-gaps.md`.

Today the knowledge set is the `kb/` folder, seeded into the `cinipal-kb` volume by `connector/app/kb.py` (`seed()`). The only write path is the runbook draft with Approve, Edit and Discard in `connector/app/runbook.py`. Drafts sit in `connector-data/runbook-drafts.json` and pending fix proposals sit in memory (`connector/app/flow.py`, `self.proposals`). There are no skills, memories, feedback, instruction layers or postmortems.

## Child tickets

| id | title | priority | size | depends_on | req count | build order |
|---|---|---|---|---|---|---|
| M10-01 | Knowledge store with document versions, tiers and durable agent state | P0 | M | [M01-01] | 2 | 1 |
| M10-02 | Alert-linked runbooks and relevance retrieval | P1 | M | [M10-01] | 3 | 2 |
| M10-03 | Proposal lifecycle with review and publish states | P1 | M | [M10-01, M03-05] | 7 | 3 |
| M10-04 | Memories proposed in chat and approved by a person | P1 | M | [M10-03] | 9 | 4 |
| M10-05 | Instruction layers and always-included guidance document | P1 | M | [M10-01, M10-03, M04-02] | 6 | 5 |
| M10-06 | Skill store, SKILL.md format and validation | P1 | M | [M10-01] | 9 | 6 |
| M10-07 | Skill discovery, progressive loading and next-investigation use | P1 | M | [M10-06] | 8 | 7 |
| M10-08 | Skill slash commands and skill attribution in Slack | P1 | S | [M10-07, M11-05] | 3 | 8 |
| M10-09 | Skill authoring from templates, Git import and corrections | P1 | M | [M10-06, M10-03] | 7 | 9 |
| M10-10 | Postmortem draft generation | P1 | M | [M10-03, M10-06, M01-01] | 5 | 10 |
| M10-11 | Postmortem triggers, requests and edit loop | P1 | M | [M10-10, M10-03] | 6 | 11 |
| M10-12 | Link investigations to Issues | P1 | S | [M01-01] | 1 | 12 |
| M10-13 | Thumbs feedback capture on investigations | P1 | M | [M01-01] | 7 | 13 |
| M10-14 | Feedback analytics and Reinvestigate action | P1 | S | [M10-13, M07-07] | 3 | 14 |
| M10-15 | Setup checklist gate and per-integration connection health | P1 | S | [M02-03] | 2 | 15 |
| M10-16 | Knowledge Bank web views for memories and feedback | P1 | M | [M04-02, M10-04, M10-14] | 3 | 16 |
| M10-17 | Skills page with new-skill editor | P1 | S | [M04-01, M10-06, M10-09] | 2 | 17 |

Total: 83 requirements (P0: 1, REQ-KNW-100; P1: 82). Every requirement in `M10.json` appears in exactly one child ticket.

## Exit criteria

- [ ] Knowledge documents, versions and proposals are rows in Postgres with `org_id NOT NULL` (M01 store), and no knowledge proposal is memory-only.
- [ ] Runbook drafts and fix proposals survive a connector restart with their buttons still working.
- [ ] Alert-linked runbooks are passed in full to the investigation; unlinked runbooks and docs are found by a relevance search, not by reading whole files.
- [ ] Every memory, runbook draft, doc edit and skill change needs a person's decision before it is available; approved items show `publishing` until they are live.
- [ ] A `SKILL.md` saved in the store is used by the next investigation with no restart; only its body is loaded after discovery.
- [ ] Skill slash commands and mention-based selection work from Slack; each Slack message names the skill that guided it.
- [ ] Postmortem draft is posted with the sections from REQ-ENG-090, REQ-WF-073 and REQ-WF-077, on request or after the agreed resolved signal.
- [ ] Thumbs up and down are recorded per investigation, and thumbs down requires a description.
- [ ] Investigations do not start while the setup checklist is open.
- [ ] Locked e2e suite stays green. `make test` and `make lint` pass.

## Out of scope

Requirements in spec Part D that are not in `M10.json` (for example the Wiki, external source sync, the Knowledge Files API, uploads of PDF, dashboard guidance, escalation criteria and channel controls) are not assigned to this epic. Their owner is not set by the input and needs a decision (see Risks). Priority P2 and P3 work of this epic:

- Skill heatmap detail on the Skills page beyond a basic invocation count (REQ-WEB-045 is in M10-17 at the basic level only).
- Team and org eval validation of knowledge changes (REQ-KNW-098) and the eval pipeline: M13.
- Worker custom instructions and when a Worker acts (REQ-KNW-105, 106, 109, 110): M15.
- Full Issue lifecycle, auto-close and tracking the fix (REQ-WF-122 is only the link): M15.
- Audit log of knowledge and memory changes and redaction before storage: M06 (blueprint section 3).
- Enterprise features (owner decision 2026-12-15): the team knowledge tier and team-level guidance (all of REQ-KNW-001, the team part of REQ-KNW-003), team-level skills and templates, and team-scoped proposals.

## Risks and open questions

- Waits on decision D13 ([DECISIONS.md](../../DECISIONS.md)): The spec names the product `Resolve` / `Traversal` and the guidance file `Resolve.md`. These are the benchmark products. The blueprint names the file `CINIPAL.md`. Which file name and product name should the tickets and the UI use? The tickets copy the requirement text verbatim and use `CINIPAL.md` for the file.
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): The Knowledge Files API (REQ-KNW-064 to 086) is not in `M10.json`, but skill upload (REQ-KNW-087, 080) and memory download depend on it. Which epic owns it? M10-06 assumes an endpoint is built in M11 (`/api/v1`).
- Waits on decision D15 ([DECISIONS.md](../../DECISIONS.md)): What counts as the "agreement" that an incident is resolved (REQ-ENG-091, REQ-WF-069)? Options: a Slack reaction from the Incident lead, the judge button resolve, or the channel archive. The judge button is in `connector/app/judge.py`.
- Waits on decision D15 ([DECISIONS.md](../../DECISIONS.md)): Feedback capture by Slack buttons or by the `reaction_added` event (REQ-SLK-013, REQ-VIS-066)? The manifest already has `reactions:read` but no event handler (`slack/cinipal.manifest.yaml`).
- Question: Is the 10,000 character limit on guidance (REQ-KNW-111) a hard cap or advisory? The spec calls it advisory. **Default (applies unless the owner objects):** hard cap.
- Cross-epic overlaps to resolve with owners: feedback analytics (M12), Slack slash commands and feedback buttons (M11), Issue model (M15), connection health (M02 connector `health()`), Git import (M09 GitHub read).
- Locked tests: `e2e/` and `agent/fixtures/` are locked. Changes to `kb.seed`, runbook drafts and prompts must keep the locked suites green. New live checks go in `scripts/` (not locked), run as in `CLAUDE.md`, not in `e2e/`.
- Prompts and schemas are built into images: run `make build` after edits. No kind id may appear in `connector/` or `agent/prompt-*.md`.
