# Gap map: knowledge, memory and learning

Source: `docs/product/spec/05-knowledge-learning.md` Part D (REQ-KNW-001 to REQ-KNW-200). R = Resolve AI, T = Traversal, R,T = both. Status is checked against the repo as of this commit: `kb/`, `docs/knowledge-base.md`, `connector/app/kb.py`, `connector/app/runbook.py`, and the agent prompts and schemas in `agent/`.

Cinipal's knowledge today is a Markdown folder (`kb/`) seeded into a Docker volume, read by the agent on each turn, plus one Slack-approved runbook write path. Most of the spec (skills, memories, roles, APIs, sources, feedback, evals, world model) has no code yet.

## Summary

| Measure | Count |
|---|---|
| Requirements | 200 |
| have | 3 |
| partial | 55 |
| missing | 137 |
| n/a | 5 |

| Priority (partial and missing only) | Count |
|---|---|
| P0 platform base | 2 |
| P1 core parity | 104 |
| P2 differentiators | 79 |
| P3 enterprise/commercial | 7 |

Priority is `-` for `have` (3) and `n/a` (5), 8 rows in total.

Two design points come before the list. First, the existing runbook path is the right seed for the proposal and approval model: every knowledge write already goes through a human click, and writes check a base SHA-256 so a stale draft is refused (`connector/app/runbook.py`, `kb.save_runbook`). Second, `kb.seed` protects human edits (REQ-KNW-028 is the opposite), so the spec's "imported docs are overwritten at sync" needs an explicit per-source decision.

## Top gaps

Build order. Each item lists the repo place to build in and the requirements it covers.

1. **Postgres knowledge store (P0).** Tables `kb_documents` (tier `org` or `team`, `team_id`, kind, path, body, sha256, size, origin `auto` or `human`, `created_by`, status `publishing` or `ready`, timestamps), `kb_versions` (replaces `runbooks/history/`), and `kb_sync_runs`. Move the writes in `connector/app/kb.py` and the JSON draft store in `connector/app/runbook.py` here. Keep the volume as a read cache for agents. Covers 001, 015, 016, 021, 081, 100, 195.
2. **Roles and teams (P0 identity, P1 roles).** Tables `users`, `teams`, `memberships` with org admin, team admin, member and read-only, keyed by Slack user id. Replace the bare `human()` check in `connector/app/runbook.py` with a role check. Covers 002, 017, 018, 082, 094, 187, 188, 189.
3. **Credentials and integration registry (P0).** An `integrations` table (type, secret reference, connection status) and a secret store. A source cannot be added until its integration is connected. The agent container keeps read-only helper access only. Covers 024, 175, 186, and is needed by item 15.
4. **Proposal store with diffs (P0).** Generalise the draft store in `connector/app/runbook.py` and the base-SHA check in `kb.save_runbook` into a `proposals` table: kind (runbook, guidance, skill, memory, alert_change), base SHA, diff, status, `decided_by`. One Approve, Reject and stale path for all kinds. Covers 038 to 041, 088 to 096, 123.
5. **Generic alert ingestion and runbook linking (P0 base, P1 use).** A generic `POST /alerts/<source>` in `standin/app.py` (today it takes one Grafana payload and has no dedupe). An `alert_rules` table maps alert name to runbook id, and `connector/app/flow.py` `run_incident` passes the full runbook text into the investigate input. Covers 004, then 137 and 138.
6. **Retrieval index (P1).** Postgres full-text over name, folder path, summary and body. A `kb_search` helper next to `agent/bin/cinipal-logs` returns ranked hits, so the agent stops grepping whole files. Covers 005, 019, 020 (the URL part waits for the web shell).
7. **Skills (P1).** A `kb/skills/<name>/SKILL.md` parser: name rule 1 to 64, description at most 1024, body loaded only on match. Put name and description for each skill in the investigate and ask inputs. Add `skills_used` to `agent/schema-investigate.json` and invocation events in `connector/app/flow.py`. Covers 044 to 054, 058, 059, 062, 192, 197.
8. **Feedback capture (P1).** Thumbs buttons on the root-cause message in `connector/app/messages.py`. A `reaction_added` handler (the `reactions:read` scope already exists in `slack/cinipal.manifest.yaml`). A `feedback` table keyed by investigation id, with direction and description, and an analytics query. Covers 115 to 117, 129, 130, 134 (done).
9. **Reinvestigate action (P1).** A button that re-queues the investigate turn for the same alert with the current knowledge, in a new session, from `connector/app/flow.py`. Covers 118, and 132 (push-back) after it.
10. **Self-assessment turn (P1).** A `review` turn after `runbook`, with `agent/prompt-review.md` and `agent/schema-review.json`. Results go to events and the knowledge store, and feed the tuning backlog. Covers 135, 136, 144.
11. **Eval harness (P1).** A case table built from incidents with expert-reviewed causes. Runs per case, accuracy and latency per case, starting from the 7 kinds in `e2e/lib/scenarios.py`. Gate changes on thresholds in `make gate`. Keep the locked `e2e/` as it is and put the harness in a new `evals/` folder. Covers 098, 146, 147, 150, 151, 152.
12. **Memories from investigations (P1).** A `memory` kind in the proposal store: durable facts and corrections, provenance (investigation id and link), Approve, Reject, Download, and a publishing status. Covers 088 to 096, 193. Depends on item 4.
13. **Knowledge Files REST API (P1).** `/v1/knowledge/files` with the two roots, path rules, and SHA ETags from the existing `runbook_sha` logic. Also `If-Match` and `If-None-Match` mapped to the existing base check, the error envelope, and API keys. Covers 064 to 087.
14. **Instruction layers (P1).** An `instructions` table (personal, channel, worker), precedence rules (channel over personal in Slack), guardrails kept in code and prompts. A change requested in chat becomes a proposal and is confirmed back. Covers 101 to 108, 111.
15. **External source import (P1).** A `sources` table (type, team, include pattern, status, last run) and a scheduled sync job. GitHub directory first. Per-source removal and overwrite rules. It replaces the one-time `kb.seed` copy for non-seed sources. Covers 022 to 032.
16. **Retention and redaction policy (P1).** Retention settings for events, session volumes and learned knowledge, a statement in the docs, and redaction before the model call (`connector/app/messages.py` `redact` covers Slack output only). Covers 173, 174, 181, 200.
17. **Dashboard guidance (P1).** A Grafana dashboard reader in the connector and a generated guidance doc per dashboard, editable through the proposal store. Covers 006, 007.
18. **Escalation feedback and criteria (P2, after PagerDuty).** Decision records, Right call and Wrong call buttons, and criteria revisions copied from the `runbooks/history/` pattern, with approval limited to the criteria editor role. Covers 119 to 128, 196.
19. **Wiki and uploads (P2).** A Wiki generator with a commit per pass, an upload API with PDF page-to-image reads, and a Publishing state. Covers 008 to 014, 036, 037, 194, 199.
20. **Dependency graph and baselines (P2, XL).** Entity and dependency tables (last-seen per edge), per-entity baselines from Prometheus history, and deploy and config change events. Covers 157 to 170, 172, 183.

## Epics

Every requirement is in exactly one epic (checked: 200 ids, no gaps, no repeats). Sizes: S, M, L, XL.

| Epic | Goal | REQ ids | Depends on | Size |
|---|---|---|---|---|
| E1 Knowledge store, tiers and retrieval | One store for knowledge documents with tiers, versions, search and runbook-to-alert links | 001, 004, 005, 015, 016, 019, 020, 021, 081, 100, 195, 198 | P0 Postgres store (web shell for 020) | L |
| E2 Roles, access, governance and retention | Users, teams and roles; API and connection access; retention statement | 002, 017, 018, 034, 082, 094, 173, 187 to 191, 200 | E1, P0 identity | M |
| E3 Proposals, review and memories | One proposal and approval path for every knowledge kind; memories from investigations | 038 to 041, 043, 088 to 093, 095 to 097, 099, 141, 193 | E1, E2 | L |
| E4 Skills | SKILL.md format, validation, discovery, slash commands, skill proposals | 030, 035, 042, 044 to 063, 080, 087, 140, 192, 197 | E1, E3 | L |
| E5 Knowledge Files REST API | List, get, create-or-replace, delete and download with HTTP semantics | 064 to 079, 083 to 086 | E1, E2, E4 | M |
| E6 External sources and integrations | Integration registry, GitHub and Grafana sources, sync status, Kubernetes and Datadog basics | 006, 007, 022 to 029, 031 to 033, 171, 175 to 180, 182, 184 to 186 | P0 credentials layer, E1 | L |
| E7 Wiki, uploads and document bank | Generated Wiki with versions, file uploads with PDF reads | 008 to 014, 036, 037, 194, 199 | E1, E6 | L |
| E8 Feedback, tuning and escalation | Thumbs feedback, reinvestigate, escalation feedback and criteria revisions | 115 to 134, 196 | E3, E2; PagerDuty for 119 to 128 | L |
| E9 Learning, reuse and evals | Self-assessment, reuse of findings, postmortems, Issues, eval harness | 098, 135 to 139, 142 to 156 | E8, E4 (postmortem skill), eval harness | L |
| E10 Instructions and channel controls | Personal, channel and worker instructions; steer; channel mute | 003, 101 to 114 | E2, E3 | M |
| E11 World model, dependencies and baselines | Entity graph, dependency maps, baselines, change impact, redaction and query language | 157 to 170, 172, 174, 181, 183 | E6, metric and log integrations | XL |

## Full table

Status: `have`, `partial`, `missing`, `n/a`. Priority: P0 to P3 for partial and missing rows, `-` otherwise. File paths are relative to the repo root. E-numbers in the notes refer to the epics above.

| REQ id | requirement (shortened) | R/T | status | prio | notes / Cinipal file or what to build |
|---|---|---|---|---|---|
| REQ-KNW-001 | Org and team tiers per knowledge type; team content wins on match | [R] | missing | P1 | One knowledge set only: `kb/` seeded into volume `cinipal-kb` (`connector/app/kb.py`). Add a `tier` and `team_id` on documents (E1) and rank team first in search. |
| REQ-KNW-002 | Team admins manage team knowledge; team members read only | [R] | missing | P1 | No teams, members or roles in the code. Needs roles table and team model (E2). |
| REQ-KNW-003 | Team and org Resolve.md included in every chat and investigation | [R] | partial | P1 | `agent/prompt-investigate.md` step 1 makes the agent read all `kb/services/` cards first. No Resolve.md, no org or team layer, not injected into every turn. Add a guidance doc kind injected into the input of each turn (E10). |
| REQ-KNW-004 | Link an alert runbook to an alert rule; full content used when it fires | [R] | partial | P1 | Runbooks name their alert in text (`kb/runbooks/stale-prices.md`, "Alert: `StalePrices`"). The agent is asked to read matching runbooks; no link field, content not injected. Add `alert_rules` (alert name to runbook id) and pass full text in `connector/app/flow.py` `run_incident`. |
| REQ-KNW-005 | Retrieve unlinked runbooks and docs by relevance, not full content | [R] | partial | P1 | Agent uses Grep and Glob over `/kb` and reads whole files (`agent/prompt-investigate.md`, `kb.py` `_read` up to 20,000 chars). No index, no ranking. Add a full-text index and a search helper next to `cinipal-logs` (E1). |
| REQ-KNW-006 | Generate dashboard guidance when a dashboard is added; team can edit | [R] | missing | P2 | No dashboard reading. `demo/grafana/dashboards/acme-overview.json` is only linked (`connector/app/messages.py` `DASHBOARD_PATH`). Needs dashboard reader and guidance doc (E6). |
| REQ-KNW-007 | Read dashboards from Datadog, Grafana and New Relic for guidance | [R] | missing | P1 | No code reads dashboard JSON; the agent reads metrics only via `agent/bin/cinipal-metrics`. Start with Grafana dashboard API in the connector (E6). |
| REQ-KNW-008 | Knowledge bank with four sections: Wiki, Memories, Uploaded docs, Skills | [T] | missing | P2 | Only `kb/` with `services/`, `runbooks/`, `incidents/` (`docs/knowledge-base.md`). No section model and no UI. Needs web app shell (P0) and E3, E4, E7. |
| REQ-KNW-009 | Generate the Wiki from connected integrations with no authoring step | [T] | missing | P2 | Service cards in `kb/services/` are hand-written. Needs an integration-driven generator (E7). |
| REQ-KNW-010 | Wiki read-only for people; comments folded in at next refresh | [T] | missing | P2 | No Wiki and no comments. Needs Wiki store and Slack comment capture (E7). |
| REQ-KNW-011 | Each Wiki regeneration recorded as a versioned commit with counts | [T] | missing | P2 | No regeneration. Partial analogue: `kb.save_runbook` copies the old file to `runbooks/history/` on each save, not per pass. Needs commit-per-pass store (E7). |
| REQ-KNW-012 | Show only the summary of the most recent Wiki regeneration | [T] | missing | P2 | No Wiki. Follows from 011 (E7). |
| REQ-KNW-013 | Accept uploaded docs in MD, TXT, CSV, TSV, JSON, YAML and PDF | [T] | missing | P2 | No upload path. The only writes are runbook saves (`connector/app/runbook.py`). Needs upload API and file table (E7). |
| REQ-KNW-014 | Read PDF uploads during investigations, including diagrams and screenshots | [T] | missing | P2 | No PDF handling. Agent tools are Bash, Read, Grep, Glob (`agent/bin/cinipal-agent`, `--tools`). Needs PDF-to-image step (E7). |
| REQ-KNW-015 | Show uploaded doc or approved memory as Publishing until usable | [T] | missing | P2 | No publish state. A runbook save is one atomic write (`kb.save_runbook`, `_atomic_write`). Add a status field (E1). |
| REQ-KNW-016 | Source column on uploaded docs naming who added each file | [T] | partial | P2 | Runbook file header names the approver: `connector/app/runbook.py` `save` writes `approved_by`. No uploads and no source column. Add `created_by` on documents (E1). |
| REQ-KNW-017 | Org member or higher can browse and edit team-written knowledge | [T] | partial | P1 | Any non-bot Slack user can approve a runbook (`runbook.py` `human`, `on_click`). No member role and no browse view. Needs roles (E2). |
| REQ-KNW-018 | Exclude read-only members and setup-only users from knowledge bank | [T] | missing | P1 | No user roles. Only Slack identity (`runbook.py` `human`). Needs roles (E2). |
| REQ-KNW-019 | Search by file name, folder path and one-line summary, not full text | [T] | missing | P2 | No search. Agent Grep matches full text (`agent/prompt-investigate.md`). Needs name, path and summary fields in the index (E1). |
| REQ-KNW-020 | Put the knowledge search query in the URL to share it as a link | [T] | missing | P2 | No web app (P0 shell missing). Depends on 019 (E1). |
| REQ-KNW-021 | Keep auto-created content separate from team content, with an Auto-created marker | [T] | missing | P2 | Seed files are copied with no origin marker (`kb.py` `seed`, `.seed-hashes.json`). Add an origin field and UI marker (E1). |
| REQ-KNW-022 | Import runbooks, docs and skills from a GitHub directory scoped to a team | [R] | partial | P1 | Only a local seed: `connector/compose.yml` mounts repo `kb/` read-only and `kb.seed()` copies it at start. No GitHub fetch, no team scope. Add GitHub source with team scope (E6). |
| REQ-KNW-023 | Import from Confluence through a connected Atlassian integration | [R] | missing | P2 | No Atlassian integration. Add after GitHub source (E6). |
| REQ-KNW-024 | Refuse to add an external source until its integration is connected | [R] | missing | P1 | No integration registry. Secrets only in `.env` (`.env.example`). Needs connection model in the credentials layer (P0, E6). |
| REQ-KNW-025 | Initial sync on add, then recurring sync, with a manual sync action | [R] | partial | P1 | Sync runs only at each connector start (`connector/app/main.py` line 153, `kb.seed()`). No schedule per source, no manual sync. Add a job per source (E6). |
| REQ-KNW-026 | Show sync status, last successful refresh and failed syncs per source | [R] | partial | P1 | Seed result is one log line (`print(kb.seed())`). No sync record, no status view. Add a `kb_sync_runs` table (E6). |
| REQ-KNW-027 | Remove imported doc at next sync when its source file was moved or deleted | [R] | missing | P1 | `kb.seed` never deletes: a file removed from `kb/` stays in the volume. Needs manifest diff and tombstones (E6). |
| REQ-KNW-028 | Overwrite any in-Resolve edit to an imported document at next sync | [R] | missing | P1 | Opposite by design: `kb.seed` never touches a file a person changed (`kb.py`, `.seed-hashes.json`). Decide per source: imported docs read-only (E6). |
| REQ-KNW-029 | Import only `.md` files by default and skip other types without failing | [R] | partial | P1 | `kb.seed` copies every non-dot file of any type and does not fail. No extension filter. Add `include` patterns, default `*.md` (E6). |
| REQ-KNW-030 | Import `SKILL.md` as a skill and other `.md` files as runbook artifacts | [R] | missing | P1 | No skills. Needs skill store (E4) and source mapping (E6). |
| REQ-KNW-031 | Walk all `.md` files at any depth under the configured directory | [R] | partial | P1 | `kb.seed` walks all depths with `os.walk`. No per-source directory and no `.md` filter. Part of E6. |
| REQ-KNW-032 | Reject a source path that contains `..` | [R] | partial | P1 | Runbook ids are checked (`kb.clean_id`, `_ID_RE`, `save_runbook` raises on change), so writes stay under `runbooks/`. No source path yet to check (E6). |
| REQ-KNW-033 | Fetch the latest version of an external document at investigation time | [R] | partial | P2 | Agents read `/kb` live each turn (read-only mount in `agent/bin/cinipal-agent`), so the newest local copy is used. No external source. Needs fetch-on-read for E6 sources. |
| REQ-KNW-034 | Configure external sources per team, not for the whole organisation | [R] | missing | P1 | No teams. Config is global in `.env`. Needs team on source (E2, E6). |
| REQ-KNW-035 | Git-backed skill sync that detects Agent Skills folders and filters them | [R] | missing | P2 | No skills, no Git skill sync. Needs E4 and E6. |
| REQ-KNW-036 | Upload or paste a doc with a required folder choice | [T] | missing | P2 | No upload or paste (see 013). Needs folder model (E7). |
| REQ-KNW-037 | Accept a URL as an uploaded-doc source with a parent folder | [T] | missing | P2 | No URL ingestion (E7). |
| REQ-KNW-038 | Let chats add or update Resolve.md, a runbook or a doc | [R] | partial | P1 | Only the Approve and Edit path after an incident writes runbooks (`connector/app/runbook.py`). The `ask` turn is read-only (`agent/prompt-ask.md`). Add chat-started proposals (E3). |
| REQ-KNW-039 | Propose Resolve.md updates when an integration connects; pending until decided | [R] | missing | P2 | No guidance proposals and no integration-connected event. Needs E6 and proposal store (E3). |
| REQ-KNW-040 | Propose new runbooks and doc edits from investigations as reviewable diffs | [R] | partial | P1 | Runbook drafts after recovery with Approve, Edit, Discard (`connector/app/runbook.py`, `agent/prompt-runbook.md`). Whole text shown, no diff, runbooks only. Generalise in E3 with diffs. |
| REQ-KNW-041 | Human review step (propose, review, merge) before any change takes effect | [R] | have | - | Runbook drafts are saved only on Approve or Edit submit; Discard saves nothing (`runbook.py` `on_click`, `on_submit`; `kb.save_runbook`). Covers runbook drafts only. Extend to every proposal kind (E3). |
| REQ-KNW-042 | Agent proposes a skill from a live investigation, with Dismiss and Add skill | [T] | missing | P2 | No skill proposals. Needs E4 and proposal store (E3). |
| REQ-KNW-043 | Propose an alert-definition change to stop non-issue alerts, for a person to apply | [T] | missing | P2 | Alert rules are static YAML (`demo/grafana/alerting/*.yaml`). Proposal kind in E3; applying needs Grafana provisioning change. |
| REQ-KNW-044 | Store each skill as `SKILL.md` with YAML front matter name and description | [R,T] | missing | P1 | No skills. Front matter exists only for incident notes (`kb.front_matter`, key `runbook:`). Add skill store and parser (E4). |
| REQ-KNW-045 | Validate skill name: 1 to 64 chars, lowercase, digits, hyphens, no edge or double hyphens | [R] | partial | P1 | `kb.clean_id` and `_ID_RE` check runbook ids (lowercase, digits, hyphens, max 48) but allow `--`. Reuse with 64 and the stricter rule (E4). |
| REQ-KNW-046 | Limit a skill description to 1024 characters | [R] | missing | P1 | No descriptions (E4). |
| REQ-KNW-047 | Load only name and description at discovery; full body when a task matches | [R] | missing | P1 | Agents read whole service cards and runbooks (`agent/prompt-investigate.md` step 1). No progressive loading (E4). |
| REQ-KNW-048 | Select a skill automatically when its description matches the task | [R] | partial | P1 | The model picks runbooks by reading `/kb` and the alert (`prompt-investigate.md` steps 1 and 8). No description field, no matcher (E4). |
| REQ-KNW-049 | Invoke a skill by slash command named after the skill | [R] | missing | P1 | No slash commands. Slack handlers are mention and button only (`connector/app/main.py`). Add slash handler (E4). |
| REQ-KNW-050 | Pass the text typed after a slash command to the skill as input | [R] | missing | P1 | No slash commands (E4). |
| REQ-KNW-051 | New skill available to investigations, chats and slash commands with no config | [R] | partial | P1 | A saved runbook is live at once: `kb.save_runbook` writes the file the next turn reads from `/kb`. No skills yet (E4). |
| REQ-KNW-052 | Ignore bundled scripts, references and assets; load only the SKILL.md body | [R] | missing | P1 | No skill folders (E4). |
| REQ-KNW-053 | Create a skill from a template, Git import, or in-app editor | [R] | missing | P1 | Only authoring path is runbook drafts (`runbook.py`). Needs E4 and E6 Git import. |
| REQ-KNW-054 | Record which skills were invoked, and for which alerts | [R] | partial | P1 | `connector/app/flow.py` `run_incident` logs `seen_before` per investigation in `events.jsonl` (`root_cause_posted`). Runbooks only, not skills. Add invocation events (E4). |
| REQ-KNW-055 | Accept Markdown skill uploads up to 10 MB each | [T] | missing | P2 | No uploads (E4 with E7). |
| REQ-KNW-056 | Save any uploaded skill file as `<skill-name>/SKILL.md` | [T] | missing | P2 | No skill upload (E4). |
| REQ-KNW-057 | Attach skills with `+ Add skills` or Tab on a typed name | [T] | missing | P2 | No chat skill attachment (E4 with Slack UI). |
| REQ-KNW-058 | Show on each message which skill guided the investigation | [T] | partial | P1 | Root cause message shows "Seen before: N (`runbooks/<id>.md`)" (`connector/app/messages.py`, root cause block). Runbook only. Extend to skills (E4). |
| REQ-KNW-059 | Apply a saved skill from the next investigation onward, with no restart | [T] | partial | P1 | Saved runbooks apply to the next turn (see 051). Same behaviour needed for skills (E4). |
| REQ-KNW-060 | Warn, instead of overwriting, when a teammate changed a skill the user has open | [T] | partial | P2 | `runbook.py` `stale` refuses a save when the file changed since the draft (sha check in `kb.save_runbook`, `base`). Runbook only, no editor warning (E4). |
| REQ-KNW-061 | Edit skills in a Markdown editor handling headings, lists, tables and links | [T] | missing | P2 | Edit is a Slack plain-text modal, 3000 characters (`runbook.py` `edit_view`). No Markdown editor; needs web shell (P0) and E4. |
| REQ-KNW-062 | Write skill descriptions for the trigger, not the content, and say so | [R,T] | missing | P1 | No descriptions. Put the rule in the skill editor and authoring guide (E4). |
| REQ-KNW-063 | Keep each skill to one procedure; be prescriptive for fragile operations | [R] | partial | P1 | Runbooks are one per problem and drafts use five fixed headings (`agent/prompt-runbook.md`). No skill rule, no check for several procedures in one file (E4). |
| REQ-KNW-064 | Provide list, get-metadata, create-or-replace, delete and download endpoints | [T] | missing | P1 | No knowledge-file API. `connector/app/main.py` has only `/healthz`, `/events` and `/test/slack-action`. Add REST surface (E5). |
| REQ-KNW-065 | Restrict the knowledge-file API to two roots: `user_generated/` and `skills/` | [T] | missing | P1 | No API. KB layout is `services/`, `runbooks/`, `incidents/` (`docs/knowledge-base.md`) (E5). |
| REQ-KNW-066 | Return 400 `invalid_argument` for any path outside the two roots | [T] | missing | P1 | No API (E5). |
| REQ-KNW-067 | Accept paths up to 900 UTF-8 bytes, each segment up to 255 bytes | [T] | missing | P1 | No API. `kb.ID_MAX` is 48, runbook ids only (E5). |
| REQ-KNW-068 | Reject control characters, `.` or `..` segments, leading slash or backslash | [T] | partial | P1 | Runbook writes already reject these: `kb.clean_id` and `_ID_RE` in `save_runbook`. Same check needed on API paths (E5). |
| REQ-KNW-069 | Accept only listed extensions; Content-Type must match the extension | [T] | missing | P1 | No extension allowlist; runbooks are always `.md` (E5). |
| REQ-KNW-070 | Accept `application/octet-stream` and infer type from extension | [T] | missing | P1 | No API (E5). |
| REQ-KNW-071 | Return 415 on extension and Content-Type mismatch or non-identity Content-Encoding | [T] | missing | P1 | No API (E5). |
| REQ-KNW-072 | Return 413 when a request body exceeds 10 MiB | [T] | missing | P1 | No API (E5). Slack modal limit (3000 chars) is a different limit. |
| REQ-KNW-073 | Create only with `If-None-Match: *` and a free path; otherwise 412 | [T] | partial | P1 | `kb.save_runbook` with base NEW writes only when no file exists (raises `RunbookChanged`). `free_runbook_id` finds an unused id. No HTTP mapping (E5). |
| REQ-KNW-074 | Replace only when `If-Match` equals the current ETag; otherwise 412 | [T] | partial | P1 | `kb.save_runbook(base=sha)` compares the current SHA-256 with the base and refuses on change (`runbook_sha`). The SHA acts as an ETag. No HTTP mapping (E5). |
| REQ-KNW-075 | Return 201 with Location and ETag on create; 200 with ETag on replace | [T] | missing | P1 | No HTTP layer for files (E5). |
| REQ-KNW-076 | Return 204 on delete; 404 when the path is missing or hidden | [T] | missing | P1 | No delete in `kb.py`, which only writes (E5). |
| REQ-KNW-077 | Return 304 with no body on download when If-None-Match matches | [T] | missing | P1 | No download endpoint (E5). |
| REQ-KNW-078 | Send Content-Disposition, Content-Length, ETag, Cache-Control and nosniff on download | [T] | missing | P1 | No download endpoint (E5). |
| REQ-KNW-079 | Return 409 when a concurrent write or delete still conflicts after one retry | [T] | missing | P1 | `runbook.py` shows a stale message on conflict; no retry, no 409 (E5). |
| REQ-KNW-080 | Return 400 for invalid SKILL.md front matter or duplicate name; 409 when taken | [T] | missing | P1 | No skills. Needs E4 validator and E5 status codes. |
| REQ-KNW-081 | Return metadata: path, type, size, SHA-256, ETag, created and updated times | [T] | partial | P1 | `kb.runbook_sha` gives the SHA-256 of runbook bytes. No size, type, timestamps or ETag exposed. Documents table holds these (E1). |
| REQ-KNW-082 | Require member role or higher on every knowledge-file endpoint, per org | [T] | missing | P1 | No endpoints and no roles (E2, E5). |
| REQ-KNW-083 | List endpoint: page 1, 50 per page, maximum 100 | [T] | missing | P1 | No list endpoint (E5). |
| REQ-KNW-084 | Errors as envelope with code, message and optional retry_after; mirror header | [T] | missing | P1 | Connector returns Slack messages and no HTTP error envelope (E5). |
| REQ-KNW-085 | Exclude Wiki content and agent memories from the knowledge-file API | [T] | missing | P1 | No API yet. Cinipal has no Wiki or memories, so the rule is trivially met for now; keep it when E5, E7 and E3 exist. |
| REQ-KNW-086 | Accept personal and service-account API keys on knowledge-file endpoints | [T] | missing | P1 | No API keys or service accounts. `.env` holds only Slack and Claude tokens (E5, E2). |
| REQ-KNW-087 | Upload SKILL.md before any supporting file; one request per supporting file | [T] | missing | P1 | No skills or supporting files (E4 and E5). |
| REQ-KNW-088 | Draft a memory when a durable fact or correction appears; hold until approved | [T] | partial | P1 | Runbook drafts are held until Approve (`runbook.py`). Trigger is recovery, not durable facts; no memory type (E3). |
| REQ-KNW-089 | Show each memory proposal in the session and as a Slack review card | [T] | partial | P1 | Runbook draft posts as a top-level channel message with buttons (`runbook.py` `draft_message`), not in a thread. No session view (E3). |
| REQ-KNW-090 | Offer Approve, Reject and Download on each memory proposal | [T] | partial | P1 | Runbook draft has Approve, Edit and Discard (`runbook.py`). No Reject name, no Download (E3). |
| REQ-KNW-091 | Show, for each approved memory, the investigation that produced it, with a link | [T] | partial | P1 | Incident note names the channel and approver (`runbook.py` `note_body`, `kb.save_note`). No session link (E3). |
| REQ-KNW-092 | Never apply a memory without a person's decision | [T] | partial | P1 | Holds for runbook drafts: `kb.save_runbook` runs only after a click (`runbook.py` `on_click`). No memories yet (E3). |
| REQ-KNW-093 | Prevent a user adding a memory by hand; memories only through conversation | [T] | partial | P2 | A person can change the draft text in the Edit modal (`runbook.py` `edit_view`), and anyone with the volume can write files. No memory type to lock (E3). |
| REQ-KNW-094 | Let any Org member or higher review memory proposals | [T] | partial | P1 | Any non-bot Slack user can click Approve (`runbook.py` `human`); no member role (E2). |
| REQ-KNW-095 | Make approved memory available to new investigations only after publishing completes | [T] | partial | P1 | Runbook save is a single atomic write (`kb._atomic_write`), visible at once. No publishing state (E3). |
| REQ-KNW-096 | Keep a Slack memory card pending until decided, same result as web | [T] | partial | P1 | Runbook draft stays pending until a click; decision line replaces buttons (`runbook.py` `draft_message`). No web app (E3). |
| REQ-KNW-097 | Seed environment memory at onboarding from connected integrations, as proposals | [R] | missing | P2 | Service cards are hand-written (`kb/services/orders-sync.md`). No onboarding scan (E6 with E3). |
| REQ-KNW-098 | Validate changes to environment knowledge through the agent's eval pipeline | [R] | missing | P1 | `e2e/lib/scenarios.py` tests the agent on fault kinds. No check runs when a KB file changes (E9). |
| REQ-KNW-099 | Record service dependencies, ownership, noisy alerts and log-query patterns as memory | [R] | partial | P2 | `kb/services/orders-sync.md` holds owners, components, alerts, query examples and background warnings, by hand. Not recorded from the system (E3, E11). |
| REQ-KNW-100 | Keep background-agent memory, tasks and intermediate files across restarts | [R] | partial | P0 | Session volumes `cinipal-agent-state-<channel id>` and `connector-data` (`events.jsonl`, `runbook-drafts.json`) survive restarts (`CLAUDE.md`). Pending fix proposals are in memory only (`connector/app/flow.py`). Move to Postgres (E1). |
| REQ-KNW-101 | Three instruction layers: personal, channel and per-Worker | [T] | missing | P1 | No instruction layers. Only fixed prompts in `agent/prompt-*.md` (E10). |
| REQ-KNW-102 | In Slack, channel instructions win over personal instructions on conflict | [T] | missing | P2 | No personal layer (E10). |
| REQ-KNW-103 | In a DM or the web app, apply only personal instructions | [T] | missing | P2 | No DMs and no web app (E10). |
| REQ-KNW-104 | No instruction layer may override security guardrails or evidence and citation rules | [T] | partial | P1 | Guardrails are fixed in the prompts and the deny list in `agent/bin/cinipal-agent`. No layer exists yet to be constrained (E10). |
| REQ-KNW-105 | Limit Worker custom instructions to 5,000 characters | [T] | missing | P2 | No Workers (E10). |
| REQ-KNW-106 | Worker instructions are the only layer that changes when a Worker acts | [T] | missing | P2 | No Workers (E10). |
| REQ-KNW-107 | Let a user change instructions by stating it in chat; keep it for later sessions | [T] | missing | P1 | The `ask` turn is read-only and cannot save (`agent/prompt-ask.md`). Needs chat proposal path (E10 with E3). |
| REQ-KNW-108 | Confirm to the user when an instruction has been saved from chat | [T] | missing | P2 | No chat save (E10). |
| REQ-KNW-109 | Require custom instructions for a Custom Worker; optional for Incident and Alert Workers | [T] | missing | P2 | No Worker types (E10). |
| REQ-KNW-110 | Toggle a channel's Alert Intelligence and set its instructions from one page | [T] | missing | P2 | No channel management page. Needs web shell (P0) (E10). |
| REQ-KNW-111 | Resolve.md as always-included guidance, about 10,000 characters | [R] | partial | P1 | Same as 003: services cards are read first each investigation. No Resolve.md and no size cap (E10). |
| REQ-KNW-112 | Keep a steer message attached to one running investigation, out of team knowledge | [R] | missing | P2 | No steer. Turns queue per channel (`connector/app/flow.py`, single-worker queue) (E10). |
| REQ-KNW-113 | Limit incident-channel behaviour changes, such as "stop chiming in", to the current incident | [R] | missing | P2 | Behaviour is fixed; no per-incident settings (E10). |
| REQ-KNW-114 | Mute proactive posts in an incident channel while still answering mentions | [R] | missing | P2 | Mentions are answered (`flow.py` `on_mention`). No mute control (E10). |
| REQ-KNW-115 | Thumbs up or down on any investigation; description required for thumbs down | [R] | missing | P1 | No feedback capture. Slack buttons exist only for fixes and runbooks (`connector/app/messages.py`, `runbook.py`) (E8). |
| REQ-KNW-116 | Record each thumbs signal against its investigation, tracked through re-investigations | [R] | missing | P1 | No feedback store. Add `feedback` table keyed by investigation id (E8). |
| REQ-KNW-117 | Analytics view of all thumbs feedback, filterable by direction | [R] | missing | P1 | No view. `GET :8070/events` returns raw JSON per channel (`connector/app/main.py`) (E8). |
| REQ-KNW-118 | Reinvestigate action re-runs an alert with the current knowledge | [R] | missing | P1 | No action. A new alert arrives only through the stand-in (`standin/app.py` `/alert`). Add a button that re-queues investigate (E8). |
| REQ-KNW-119 | Escalation feedback: Looks right or Needs work; Yes or No on whether to page | [R] | missing | P2 | No escalation or paging. Needs PagerDuty integration (E8). |
| REQ-KNW-120 | Record escalation feedback against the exact decision and criteria revision | [R] | missing | P2 | No escalation decisions (E8). |
| REQ-KNW-121 | Right call and Wrong call buttons in Slack alert threads | [R] | missing | P2 | No escalation decisions (E8). |
| REQ-KNW-122 | Same escalation questions as a form in Microsoft Teams alert threads | [R] | missing | P3 | No Teams integration (E8). |
| REQ-KNW-123 | Approver proposes criteria change from a Slack thread; Approve, Adjust or Reject | [R] | missing | P2 | No criteria. Use E3 proposal kind (E8). |
| REQ-KNW-124 | Restrict approval of a criteria change to the role that can edit criteria | [R] | missing | P2 | No roles or criteria (E8, E2). |
| REQ-KNW-125 | Change criteria only through an edit or approved proposal, never from feedback alone | [R] | missing | P2 | No criteria. Enforced by proposal store (E8, E3). |
| REQ-KNW-126 | Keep a revision for each criteria save, who saved it, and allow restore | [R] | partial | P2 | Runbooks keep every previous version in `runbooks/history/` and name the approver in the header (`kb.save_runbook`). No restore action, no criteria (E8). |
| REQ-KNW-127 | Limit escalation criteria to 40,000 characters | [R] | missing | P2 | No criteria (E8). |
| REQ-KNW-128 | Do not close a page on criteria that changed during the investigation | [R] | missing | P2 | No pages. Needs criteria snapshot at start (E8). |
| REQ-KNW-129 | Offer a Slack feedback option on each investigation report | [T] | missing | P1 | Root cause message has buttons for fixes only (`connector/app/messages.py`, `approve_fix` and `deny_fix`). Add feedback buttons (E8). |
| REQ-KNW-130 | Interpret emoji reactions on bot messages as feedback | [T] | missing | P2 | `reactions:read` is granted in `slack/cinipal.manifest.yaml`, but no `reaction_added` handler exists (`connector/app/main.py`) (E8). |
| REQ-KNW-131 | Include thumbs signals in usage telemetry for BYOC, without customer data | [T] | missing | P2 | No telemetry export (E8). |
| REQ-KNW-132 | Reply in the same thread to push back on a verdict and re-investigate | [T] | missing | P2 | `ask` answers questions and cannot re-investigate (`agent/prompt-ask.md`) (E8). |
| REQ-KNW-133 | Tuning loop: known cause, feedback, gap, knowledge update, re-investigation; thumbs-up lock | [R] | missing | P2 | No loop. Combines E8, E3 and E9. |
| REQ-KNW-134 | Show root cause, whether identified, and citations on each investigation | [R,T] | have | - | Root cause message shows component, trigger, confidence and evidence with times and excerpts (`connector/app/messages.py`, root cause block; `agent/schema-investigate.json`). |
| REQ-KNW-135 | After each incident, post a self-assessment: root cause right, missing data, faster path | [T] | missing | P1 | No self-assessment turn. The runbook turn writes only a draft (`agent/prompt-runbook.md`). Add a `review` turn after `runbook` (E9). |
| REQ-KNW-136 | Feed self-assessments and approved corrections into the tuning pipeline | [T] | partial | P1 | Approved runbook edits feed later investigations through `/kb`. No self-assessments and no tuning pipeline (E9). |
| REQ-KNW-137 | Reuse a finding for a new alert sharing a root cause with an earlier one | [T] | partial | P2 | The agent reads earlier notes and runbooks for matching problems (`agent/prompt-investigate.md` step 1). No alert-to-cause index (E9, with 004). |
| REQ-KNW-138 | Tell the channel when an alert repeats earlier work, and link to it | [T] | partial | P1 | Root cause message shows "Seen before" with the source file (`connector/app/messages.py`). No link to the earlier channel and no skipped investigation (E9). |
| REQ-KNW-139 | Pass what an alert worker learned to the incident worker when declared | [T] | missing | P2 | No workers (E9). |
| REQ-KNW-140 | Turn an engineer's correction into a reusable skill any agent can retrieve | [R] | partial | P1 | An engineer can change a draft in the Edit modal before Approve (`runbook.py` `edit_view`); later turns read it from `/kb`. Not a skill (E4, E3). |
| REQ-KNW-141 | Warn that a one-off correction can teach a wrong lesson; review before generalising | [R] | partial | P1 | The review gate exists (Approve and Edit, see 041). No warning text and no generalise step (E3). |
| REQ-KNW-142 | Track root causes as Issues, merge duplicates, reopen a resolved Issue on recurrence | [R] | missing | P2 | No Issues. Incident notes in `kb/incidents/` are the only record (E9). |
| REQ-KNW-143 | Save a postmortem template that the team reuses as a skill | [R] | missing | P1 | No postmortem or template (E9, E4). |
| REQ-KNW-144 | Include suggested alerts and tests in each postmortem, tied to data seen | [T] | missing | P1 | No postmortem. Runbook "Follow-up" asks only for the lasting fix (`agent/prompt-runbook.md`) (E9). |
| REQ-KNW-145 | Scale effort from past engagement with similar alerts; stop early on no-op alerts | [R] | missing | P2 | No triage or effort levels. Each investigation runs the full turn (`connector/app/flow.py`) (E9). |
| REQ-KNW-146 | Gate every change to agents, models or architecture on eval results | [R] | partial | P1 | `make gate` and CI run lint, tests and locked e2e checks (`Makefile`, `.github/workflows/ci.yml`). No quality, cost or latency thresholds (E9). |
| REQ-KNW-147 | Build eval cases from production incidents with expert-reviewed root causes | [R] | missing | P1 | Cases are 7 synthetic demo kinds (`e2e/lib/scenarios.py`). No production intake (E9). |
| REQ-KNW-148 | Calibrate the root-cause scorer against experts; review every 3 to 4 months | [R] | missing | P2 | No scorer. `e2e/lib/diagnosis.py` checks fixed names only (E9). |
| REQ-KNW-149 | Convert customer feedback into eval cases only after a quality check | [R] | missing | P2 | No feedback capture (E9, E8). |
| REQ-KNW-150 | Pass a root-cause answer when an LLM judge rates its causal chain at least 0.8 | [R] | missing | P1 | Oracle is deterministic: `e2e/lib/diagnosis.py` checks component and trigger names. No judge (E9). |
| REQ-KNW-151 | Report accuracy with the number of runs per case and the number of cases | [R] | missing | P1 | e2e checks pass or fail per run; no accuracy metric (E9). |
| REQ-KNW-152 | Measure latency as an eval dimension; reject a cost cut that slows investigations | [R] | partial | P1 | `events.jsonl` has `agent_started` and `agent_finished` times, and the stand-in records incident times. No latency comparison, no cost tracking (E9). |
| REQ-KNW-153 | Run continuous experiments on live production and feed passing ones into the agent | [T] | missing | P3 | No experiments. Needs E9 harness and live traffic. |
| REQ-KNW-154 | Never use one customer's data to train models for another customer | [R,T] | n/a | - | Cinipal trains no models and is single tenant (`connector/app/main.py` workspace guard). Keep as policy if training is ever added. |
| REQ-KNW-155 | Serve a model post-trained on one customer's data only to that customer | [T] | n/a | - | No post-training anywhere in the repo. Revisit only if fine-tuning is added. |
| REQ-KNW-156 | Train environment-based models in simulated or replayable environments | [R] | n/a | - | No model training. The fault injector (`demo/app/faults.py`) and replay fixtures (`agent/fixtures/`) are reusable for E9 evals, not training. |
| REQ-KNW-157 | Build the entity graph from integrations automatically; update on deploys and changes | [R,T] | missing | P2 | Topology is hand-written in `kb/services/*.md`. No graph, no deploy events (E11). |
| REQ-KNW-158 | Model apps, services, infrastructure and APIs as one topology | [T] | partial | P2 | Service cards list components and owners (`kb/services/orders-sync.md`, `kb/services/payment-webhook.md`). No graph (E11). |
| REQ-KNW-159 | Map live dependencies from telemetry and code; reflect changes next cycle | [T] | missing | P2 | No dependency mapping; `payment-webhook` is named by hand (E11). |
| REQ-KNW-160 | Record for each dependency when it was last detected | [T] | missing | P2 | No dependencies stored (E11). |
| REQ-KNW-161 | Recompute behavioural baselines per entity continuously, not static thresholds | [T] | missing | P2 | Thresholds are static: `demo/grafana/alerting/stale-prices.yaml` (`> 0.2`) (E11). |
| REQ-KNW-162 | Show per entity metric: expected range, observed value, within normal | [T] | partial | P2 | Service card "Normal" column gives static ranges (`kb/services/orders-sync.md`, "Alerts and metrics"). No observed value, no per-entity baseline (E11). |
| REQ-KNW-163 | Connect each deploy and config change to the impact on the entities it touched | [T] | missing | P2 | No deploy or change events (E11). |
| REQ-KNW-164 | Record tribal knowledge with provenance: source incident and count of applying investigations | [T] | partial | P2 | Incident notes carry `runbook:` and code counts them (`kb.count_notes`, `kb.seen_before`). No per-finding provenance store (E11, E9). |
| REQ-KNW-165 | Build a dependency map from DNS query logs streamed from inside the network | [R] | missing | P2 | No DNS source (E11). |
| REQ-KNW-166 | Import a Honeycomb service map only when enabled; default 10,000; range 1 to 64,000 | [R] | missing | P3 | No Honeycomb integration (E11). |
| REQ-KNW-167 | Limit each Honeycomb connection to one environment | [R] | missing | P3 | No Honeycomb integration (E11). |
| REQ-KNW-168 | Create application entities from Kubernetes resources via an ordered list of JSON paths | [R] | missing | P2 | No Kubernetes integration (E11, E6). |
| REQ-KNW-169 | Support JSON paths, bracket notation for special keys, and `+` concatenation in names | [R] | missing | P2 | No entity mapping (E11). |
| REQ-KNW-170 | Read Backstage catalog data read-only: teams, services, repos, dashboards, on-call, dependencies | [R] | missing | P2 | No Backstage. Ownership is hand-written in `kb/services/orders-sync.md` (E11, E6). |
| REQ-KNW-171 | Use Kubernetes RBAC as the authoritative boundary for what the integration may read | [T] | missing | P1 | No Kubernetes integration. Add with the integration layer, least-privilege service account (E6). |
| REQ-KNW-172 | Expose the knowledge graph to agents through a constrained query language | [R] | missing | P2 | No graph (E11). |
| REQ-KNW-173 | Keep raw telemetry out of storage beyond investigations; keep summaries and metadata | [R] | partial | P1 | `events.jsonl` stores the full result, with evidence excerpts (`flow.py` `root_cause_posted`). Session volumes keep long tool outputs (`agent/bin/cinipal-agent`, comment on `/state/claude/projects/`). No retention job (E2). |
| REQ-KNW-174 | Redact configured sensitive fields before data leaves the network, by regex and JSON path | [R,T] | partial | P2 | `connector/app/messages.py` `redact` removes token shapes from Slack output (`tests/test_messages.py`). Agent gets raw logs; no configurable fields, no JSON-path rules, no redaction before the model call (E11). |
| REQ-KNW-175 | Define each integration with a type, a create flag, a secretName and a connection block | [R] | missing | P1 | Integrations are env vars (`.env.example`). Add an integration registry table (E6). |
| REQ-KNW-176 | Support the 17 Satellite integration keys in the reference schema | [R] | missing | P3 | Cinipal uses Loki and Prometheus through the lgtm container only. Long tail (E6). |
| REQ-KNW-177 | Use `requestHeadersOverrides` in place of deprecated `requestAdditionalHeaders` | [R] | n/a | - | Satellite schema field name. No generic HTTP integration config exists. Revisit when HTTP or MCP connectors are built (E6). |
| REQ-KNW-178 | Require a Datadog application key with the ten listed scopes | [R] | missing | P1 | No Datadog integration. Add with the Datadog connector; keys in the credentials layer (E6). |
| REQ-KNW-179 | Accept a Datadog site as a domain only; reject a full URL | [R] | missing | P1 | No Datadog integration (E6). |
| REQ-KNW-180 | Require a GCP projectId with workload identity or a missing projects entry | [R] | missing | P3 | No GCP integration (E6). |
| REQ-KNW-181 | Redaction with `enabled` flag and `targetJsonPaths` for Datadog, Scalyr and Splunk | [R] | missing | P2 | No redaction rules (see 174) (E11). |
| REQ-KNW-182 | Default the Grafana `alertScrapingApi` to `provisioning-api` | [R] | n/a | - | Satellite Grafana option. Cinipal receives Grafana alerts by webhook (`standin/app.py` `/alert`), not by polling the alerting API. Revisit if API polling is added. |
| REQ-KNW-183 | Default the DNS Tap `ignoreExternalIPs` to false | [R] | missing | P2 | No DNS Tap source; tied to 165 (E11). |
| REQ-KNW-184 | Watch all Kubernetes namespaces when the include list is empty | [R] | missing | P1 | No Kubernetes integration (E6). |
| REQ-KNW-185 | Give the Satellite at least 8 GB memory, with 8192 MB as the ECS default | [R] | partial | P1 | Cinipal's VM sizing is 4 CPUs and 6 GB in `docs/build-spec.md`, and `e2e/deploy_check.sh` requires 7 GiB. Different component, sizing rule exists (E6). |
| REQ-KNW-186 | Store integration tokens in a secret manager so they can rotate without chart changes | [R] | partial | P0 | Tokens live in `.env` (`.env.example`) and are copied to the VM by `deploy/deploy.sh`. Rotation means edit and restart. No secret manager (credentials layer, E6). |
| REQ-KNW-187 | Restrict knowledge admin to team admins for their teams and org admins for all | [R] | missing | P1 | No admin roles (E2). |
| REQ-KNW-188 | Restrict the knowledge bank to users with the Org member role or higher | [T] | missing | P1 | No roles and no bank (E2, E1). |
| REQ-KNW-189 | Restrict every knowledge-file endpoint to member role or higher | [T] | missing | P1 | No endpoints and no roles (E2, E5). |
| REQ-KNW-190 | Restrict a restricted integration connection to granted users, groups and service accounts | [T] | missing | P3 | One shared config. Any non-bot Slack user can approve fixes (`CLAUDE.md` gotcha). Fine-grained grants later (E2). |
| REQ-KNW-191 | Keep knowledge from being shared between organisations | [R,T] | have | - | One deployment has its own `cinipal-kb` volume and one workspace guard (`connector/app/main.py`, `SLACK_TEAM_DOMAIN` check). No multi-org mode, so no cross-org path. Revisit with multi-tenant SaaS (P3). |
| REQ-KNW-192 | Make a Skill available to the next investigation as soon as it is saved | [T] | partial | P1 | Saved runbooks take effect at once through `/kb` (`kb.save_runbook`). No skills yet (E4). |
| REQ-KNW-193 | Make an uploaded doc or approved memory available after it finishes publishing | [T] | missing | P1 | No uploads, memories or publish step (E3, E7). |
| REQ-KNW-194 | Make a Wiki comment visible immediately and fold it in at the next refresh | [T] | missing | P2 | No Wiki or comments (E7). |
| REQ-KNW-195 | Keep a running investigation on the knowledge version it started with | [T] | missing | P2 | Each turn reads `/kb` live (read-only mount in `agent/bin/cinipal-agent`), so a save during a run can change later reads. Snapshot at investigate start (E1). |
| REQ-KNW-196 | Apply a saved change to escalation criteria to the next page | [R] | missing | P2 | No criteria or pages (E8). |
| REQ-KNW-197 | Limit skill descriptions to 1024 characters and say so in the skill editor | [R] | missing | P1 | No skill editor (E4). |
| REQ-KNW-198 | Show each uploaded file's type, size and last-modified time in the list | [T] | missing | P2 | No knowledge list and no uploads (E1, E7). |
| REQ-KNW-199 | Keep Wiki history at the latest summary only; state that older versions are not kept | [T] | missing | P2 | No Wiki. Runbooks do the opposite: `runbooks/history/` keeps every version (`kb.save_runbook`). Decide per store (E7). |
| REQ-KNW-200 | Show a limit or retention statement for learned knowledge in the product or contract | [R,T] | missing | P1 | No retention statement or policy in code or docs (`docs/knowledge-base.md`, `README.md`). Add retention settings and a statement (E2). |
