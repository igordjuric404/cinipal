# Knowledge, memory and learning

Scope: how Resolve AI ("Resolve") and Traversal store, author, import, retrieve, approve and learn from operational knowledge. Covers team and org knowledge (Resolve.md, alert runbooks, dashboard guidance, docs, skills), Traversal's Knowledge Bank (Wiki, Memories, Uploaded docs, Skills), the Traversal Knowledge Files API, custom instructions, feedback loops, memory and proposal approval, learning from incidents, autoresearch and self-play claims, the production world model and dependency and baseline data as knowledge stores, infer applications, and the Satellite reference schema.
Primary sources: resolve-01-core-workflows.md (§2.5, §9 to §15, §11, §12), traversal-01-using-traversal.md (§0.1, §3.6.5, §5, §6, §10.5), traversal-02-api-and-changelog.md (Knowledge Files API and changelog). Supporting matches from the other 17 research files, cited inline.
Conventions: "Vendor claim" marks marketing or self-reported figures. "Not stated" means the research files are silent. Citations use `(R: file §section / source page)` for Resolve and `(T: file §section / source page)` for Traversal. Where two inputs disagree, both are kept and the conflict is listed in Part C.

---

## Part A — Capability tree

### A1. Knowledge stores

#### A1.1 Resolve team and org knowledge (Team Knowledge)

- Team Knowledge lives at `agent.resolve.ai/teams`. A team's page has a **Knowledge** section (Resolve.md, runbooks, dashboard guidance, docs, skills) and a **Configuration** section (Alerts, Workplace Collaboration Tools, Resources, Dashboards, Members). (R: resolve-01 §10.2 / team-knowledge.md)
- Two-tier model: every knowledge type exists at org level and at team level. The team tier takes priority when both exist. (R: resolve-01 §10.1)
- Org and team knowledge are searched together; team guidance is prioritised when it is the closer match. (R: resolve-01 §10.1)
- Alert investigations examine all knowledge tied to the alert and its owning team(s), including mapped runbooks plus team and org knowledge. An alert owned by several teams fetches knowledge from every owning team. Chats pull skills and relevant knowledge sections. (R: resolve-01 §10.1)
- Individual tier: a person can package their own procedures as skills. Skills can be defined at org, team or personal level. (R: resolve-01 §9.6, §10.1 / D5xH-team-knowledge.md)
- Roles: **Team Admin** has full access to edit team content and configuration and to manage members. **Team Member** can view content, configuration and members but cannot change them. (R: resolve-01 §10.3 / knowledge-setup-guide.md)
- Org admins can edit criteria for any team; team admins for their own teams. (R: resolve-01 §3.7 / escalation-decisions-and-criteria.md)
- Chats can add or update Resolve.md, a runbook or a doc from the conversation. (R: resolve-01 §5.2 / chats.md)

Knowledge types by level (R: resolve-01 §10.1 / team-knowledge.md):

| Knowledge type | Org level | Team level |
|---|---|---|
| Resolve.md | Company-wide defaults | Team overrides and context |
| Alert runbooks | Org-wide runbook guidance | Runbooks for this team's alerts |
| Dashboard guidance | Default guidance for shared dashboards | Guidance for dashboards the team owns |
| Docs | Company-wide reference docs | Team service and system docs |
| Skills | Org-wide procedures | Team procedures |

#### A1.2 Traversal Knowledge Bank

- Opens on the **Traversal Wiki** tab. **Memories**, **Uploaded docs** and **Skills** are one tab away. (T: traversal-01 §6.1–6.2 / using-traversal__knowledge-bank.md)
- Purpose: show what Traversal knows about the environment, and let the team add what only it knows (business-critical services, noisy alerts, past breakages and causes). (T: traversal-01 §6.1)
- The Wiki and Memories carry an **Auto-created** chip. It marks Traversal-produced content against team content. (T: traversal-01 §6.2)
- Investigations and Workers use the Knowledge Bank. The MCP server can browse it with `list_knowledge` and `read_knowledge`. (T: traversal-01 §6.2, §10.5)

| Section | What is in it | What you can do | Source |
|---|---|---|---|
| Traversal Wiki | View of the Production World Model: Traversal's own documentation of the environment, regenerated as it changes | Browse pages; comment to correct | T: traversal-01 §6.2 |
| Memories | What Traversal learned working with the team | Approve or reject proposals | T: traversal-01 §6.2 |
| Uploaded docs | Docs, runbooks, context files the team adds | Add, edit, organise, delete | T: traversal-01 §6.2 |
| Skills | Reusable procedures that shape the steps Traversal takes | Write or upload a skill, then edit in place | T: traversal-01 §6.2 |

- Shown sizes on the site mockup: Traversal wiki 103.5 KB (Auto-created); Memories 99.8 KB (Auto-created); Uploaded docs 10.2 KB (Team); Skills 7. The unit of the "K" suffix is not stated. (T: traversal-05 §2.5.2 / platform__knowledge-bank.html.txt)
- Location: the original Knowledge Bank post says it is in "the Settings section of your Traversal workspace". The 2.0 post does not state a location. (T: traversal-08 §Knowledge Bank 2.0 / blog__knowledge-bank-closing-gap…)
- Naming history: on 24 Aug 2026 the tabs were **Skills**, **Uploaded documentation**, **Memories**, **Auto-created**. On 15 Sep 2026 the same sections were named **Traversal Wiki**, **Memories**, **Uploaded docs**, **Skills**. The changelog does not state that Auto-created was renamed Traversal Wiki. (T: traversal-02 §Part 2, entries [49], [39] and naming note)
- Knowledge Bank 2.0 is "the window into the Production World Model" and is described as "part of the Production World Model". Every investigation adds to what Traversal knows. (T: traversal-05 §2.5.1, §2.5.7 / traversal-08 §Knowledge Bank 2.0)
- Knowledge Bank is optional: "If you never open it, Traversal still works." No runbooks or Markdown are required. (T: traversal-08 §Knowledge Bank 2.0, blog__introducing-knowledge-bank-tm-2-0)
- Traversal says it "learns continuously on its own" and that "Traversal works fully without you touching Knowledge Bank." (T: traversal-05 §2.5.1)

Knowledge Bank 2.0 four-part workspace (T: traversal-08 §Knowledge Bank 2.0):

| Part | What it is | Who can edit |
|---|---|---|
| Traversal Wiki | Auto-generated wiki, continuously refreshed from systems and code | View only; users inspect and annotate, not edit |
| Skills | Shape the steps Traversal takes in an investigation | Users create or upload; live immediately |
| Uploaded Documentation | Facts and context Traversal can use | Users upload; live immediately |
| Memories | Context picked up during investigations | Users review |

- Navigation: "a familiar file-system model", with the four parts "in one organized workspace". (T: traversal-08 §Knowledge Bank 2.0)

#### A1.3 Resolve knowledge-graph and shared-context stores

Covered in A8.2. Listed here so the store inventory is complete: Resolve's shared context is the **Live Production Graph** plus **Hivemind** (R: resolve-05 §4.2), a **knowledge graph** that is auto-built (R: resolve-08 §B7 / §10), and team knowledge (A1.1). Resolve also stores "team guidance files and skills; eval cases; incident knowledge that feeds Hivemind" (R: resolve-05 §12 / Stored by Resolve).

### A2. Authoring and ingestion

#### A2.1 Resolve.md (Resolve)

- Definition: "freeform team/org system description used in all chats and investigations." Always referenced. Markdown. (R: resolve-01 §1.3, §10.4 / knowledge-setup-guide.md)
- Size: about 10,000 characters is the guidance. No hard cap is stated. (R: resolve-01 §10.4, §17.2)
- Authoring tips: Markdown with clear headers; short system overview and glossary; separate sections per observability type (for example Metrics vs Logs); say when the guidance applies. (R: resolve-01 §10.5)
- Example content in source: a cluster list; a rule to always apply a cluster filter on logs; an example logs query with indexed labels. (R: resolve-01 §10.5)
- Starter baseline sections: system architecture; team dictionary; logs and traces guidance; deployment guidance (where to find deploys, feature flags and config changes, especially without direct CI/CD access). (R: resolve-01 §10.5 / D5xH-team-knowledge.md)
- Drafting: Resolve can draft proposed Resolve.md updates when a new integration is connected (label conventions, query patterns). These land as **pending suggestions** to accept or reject. Described as "most useful today for logs integrations." (R: resolve-01 §10.5 / knowledge-setup-guide.md)
- Integration pages ask the team to add pointers to Resolve.md. Atlassian: a section naming where runbooks live (source supplies copyable templates). Notion: a line saying where runbooks live. (R: resolve-04 §6.3, §6.4 / atlassian.md, notion.md)
- Team Resolve.md is one of the five knowledge types, always referenced in chats and investigations. (R: resolve-01 §10.4)

#### A2.2 Alert runbooks (Resolve)

- Runbook vs Doc is decided by **linkage, not file type**. Linked to an alert rule: full content is used whenever that alert fires. Unlinked: retrieved by relevance, like Docs. (R: resolve-01 §10.6 / knowledge-setup-guide.md)
- Alert-specific guidance is always examined during mapped alert investigations, and full content is used rather than relevance excerpts. (R: resolve-01 §10.6)
- Authoring tips: sequential, actionable steps; templated queries with clear placeholders; add dashboard guidance for referenced dashboards; include unique query syntax notes; title the runbook to match the alert name, or link it to the alert rule on the Alerts page. (R: resolve-01 §10.6)
- Example in source: a numbered RDS triage sequence (traces to find instances, dashboard checks, `pgstats` via awscli). (R: resolve-01 §10.6)
- Triage uses the runbook to follow the team's procedure. With no runbook it builds one on the fly. Triage works best with a runbook that names SLOs, critical user journeys or dashboards. (R: resolve-01 §2.4, §2.6)
- Adaptive mode reads decision criteria in the runbook. The keywords "deep investigation", "RCA" or "/rca" are named as directing action. (R: resolve-01 §2.5)
- Resolve API primitive: a call may pass a `Runbook` field, for example `customer-symptom-investigation`. (R: resolve-05 §3.6 / product__custom-agents.html.txt)
- Traversal has no per-alert runbook link described. Runbook content goes into Uploaded docs or a custom instruction (for example "For database incidents, follow our failover runbook: `<link>`"). Whether a runbook link attaches to an alert is not stated. (T: traversal-01 §5.2, §6.5; gap)

#### A2.3 Dashboard guidance (Resolve)

- Resolve auto-generates guidance for dashboards you add. It summarises each dashboard and generates pointers. You can edit it. (R: resolve-01 §10.7 / team-knowledge.md, D5xH-team-knowledge.md)
- Dashboards come from Datadog, Grafana and New Relic. (R: resolve-01 §10.7 / D5xH-team-knowledge.md)
- Dashboard guidance is read by the dashboard agent. Runbooks anchor the investigation lead's first move; Resolve.md and docs inform the whole team. (R: resolve-01 §10.4)
- Tips: be specific about filters and variables; call out the charts most useful for each issue type. Example text: "this is a load-testing dashboard; a load test is running when this metric spikes." (R: resolve-01 §10.7)
- Traversal has no separate dashboard-guidance type in the sources. Dashboards are read through connected integrations during investigations. (T: traversal-01 §2.3 prompt library; gap)

#### A2.4 Docs (Resolve)

- General reference and scenario guidance retrieved by relevance: post-mortems, architecture notes, general guidance. (R: resolve-01 §10.8 / D5xH-team-knowledge.md)
- Tips: state when the guidance applies; describe services and their criticality; name attributes for filtering; describe when to use custom tools. (R: resolve-01 §10.8)
- Starter scenario content: "You don't need an exhaustive document on day one." (R: resolve-01 §10.12)

#### A2.5 Uploaded docs (Traversal)

- Purpose: information the systems do not carry, such as a business constraint or an undocumented exception. (T: traversal-01 §6.5)
- Create: **Add → Add documentation**. Upload files, or write a document in Traversal. Choose a folder (existing or new). (T: traversal-01 §6.5)
- Accepted formats: **Markdown, text, CSV, TSV, JSON, YAML, PDF.** (T: traversal-01 §6.5, §11.5; traversal-02 Knowledge Files formats table)
- PDFs: stored and, from 9 Oct 2026, read during investigations, including diagrams and screenshots inside. Before that, Traversal could store a PDF but not read it. (T: traversal-02 §Part 2 entry [29]; traversal-01 §6.5)
- Shared org-wide. A **Source** column names who added each file. Anyone can find and edit. (T: traversal-01 §6.5)
- Drag files onto the Skills or documentation list to add them. (T: traversal-01 §6.5)
- A saved doc shows **Publishing** until new investigations can use it. (T: traversal-01 §6.5, §6.9)
- Site UI: a **+ Add** menu with **Upload files** and **Add a URL** (the URL form needs a parent folder and a URL field). Table columns: Name, Source, Last modified. Drop zone text: "Drag and drop files here to upload"; "Uploading 2 files" state. (T: traversal-05 §2.5.5)
- Sample rows on the site mockup include `q3-incident-postmortems.docx`, a Notion-sourced "Payments DB Failover Runbook", `escalation-policy.md`, `README.md`, `slack_wiki`, `dbaas-alerts_wiki.md` (2 comments) and `storage-retention-runbook.md`. The `.docx` sample is not in the accepted-format list. (T: traversal-05 §2.5.5; see Part C, C10)
- Tip from source: make each document specific enough to act on. (T: traversal-01 §6.5)

#### A2.6 Traversal Wiki (auto-created)

- No writing is required. Once integrations are connected, Traversal reads them and writes the Wiki. (T: traversal-01 §6.3)
- Setup: connecting integrations "is the whole setup." (T: traversal-01 §6.3 / knowledge-bank.md)
- Sources (T: traversal-01 §6.3):

| Source | Examples |
|---|---|
| Code | GitHub or GitLab repositories, including how services are wired and what they log |
| Metrics | Prometheus, Mimir, Datadog, Dynatrace, AppDynamics, VictoriaMetrics |
| Logs and traces | OpenSearch, Elasticsearch, Splunk, Loki, Honeycomb (see Part C, C8) |
| Alerts and incidents | Alertmanager, Datadog monitors, incident.io |
| Documentation and tickets | Confluence, Notion, Jira, ServiceNow |

- The Wiki links each service to its code, logs and metrics, traces, alerts and related incidents. It updates "as new data becomes available through those APIs or is pushed to Traversal." Data access: APIs, pushed data, and code repositories "as they change." (T: traversal-01 §6.3)
- Versioning: each regeneration is committed against the previous one. The section header reports when the latest pass ran and how many pages were **added, updated and removed**. A pass that adds many pages usually means new services were found. (T: traversal-01 §6.3)
- Limit: you see only the summary of the most recent regeneration. You **cannot open an earlier version** of a page or compare two versions. (T: traversal-01 §6.3)
- The Wiki is **view-only**. You cannot edit pages by hand, because regeneration would overwrite the edit. (T: traversal-01 §6.3)
- Header label on the mockup: "Auto-created - Read-only". Header states "Refreshed 2h ago", then "Refreshing from production..." and "Refreshed just now". (T: traversal-05 §2.5.3)
- Page list on the mockup: `services`, `checkout-svc`, `payments-svc`, `auth-svc`, `session-cache`, `infrastructure`, `data-pipelines`, each with a last-refreshed time. (T: traversal-05 §2.5.3)
- Example page content (mockup): `checkout-svc` handles cart validation, payment authorisation and order confirmation; its Dependencies section lists `notifications-worker` (async consumer, detected 3m ago), `payments-svc` (sync call, p99 180 ms), `session-cache` (redis-cluster-04) and `ledger-worker` (async consumer). (T: traversal-05 §2.5.3)
- Source of Wiki pages: generated "from production telemetry, code, and deploys." (T: traversal-05 §2.5.3)

#### A2.7 Traversal Wiki comments (corrections into the Wiki)

- Open a file and use the **Comments** tab for the whole page. Or select a passage and choose **Quote in comment** to attach a note to that exact line. (T: traversal-01 §6.3)
- The team sees the note immediately. Traversal folds it in when it refreshes the page. (T: traversal-01 §6.3)
- Comments are "visible immediately; folded into understanding on the next refresh." (T: traversal-01 §6.9)
- Example on the mockup: a user comment flags a stale statement; Traversal replies "Confirmed in live traffic... Page updated." with a **Remediated** marker. (T: traversal-05 §2.5.3)
- The "File details" and "Comments 0" tabs. (T: traversal-05 §2.5.3)
- Source: Knowledge Bank 2.0 says a note is "folded into Traversal's understanding and weighed against everything else it knows." Team-authored content is "available to Traversal for retrieval right away"; the automated refresh "later incorporates uploaded files and corrections into its generated knowledge." (T: traversal-08 §Knowledge Bank 2.0 / Notes, corrections and gating)
- Not stated: how a wiki comment becomes an edit, beyond the one example. (T: traversal-05 §13.3 gaps)

#### A2.8 External source imports (Resolve)

- Import runbooks, docs and skills from **GitHub** or **Confluence**. Resolve fetches the latest version at investigation time. (R: resolve-01 §10.10 / knowledge-setup-guide.md)
- Set up under **External Docs** on the team's Team Knowledge page. Sources are configured **per team**. (R: resolve-01 §10.10)
- Prerequisite: the source system must already be connected as an integration. (R: resolve-01 §10.10)
- Initial sync runs on add. Then a recurring schedule (interval not stated). Manual sync is on the External Docs page. (R: resolve-01 §10.10, §13.5)
- Sync status and last successful refresh are shown per source. Failed syncs show there too. If "last synced" stops advancing, check there first. (R: resolve-01 §10.10)
- Syncs reconcile. A file moved or deleted at the source is removed from Resolve. (R: resolve-01 §10.10)
- **Edits flow one way.** Imported documents are owned by the source. Edits in Resolve are overwritten at the next sync. Edit in GitHub or Confluence instead. (R: resolve-01 §10.10)
- Scope: filter to a specific directory or page tree, not a whole repo or space. Broad filters dilute retrieval. (R: resolve-01 §10.10)
- Confluence is reached through the Atlassian integration; GitHub through the App for GitHub. Glean is queried live as evidence, not imported as team knowledge. (R: resolve-01 §10.10 / D5xH)

GitHub source rules (R: resolve-01 §10.10 / knowledge-setup-guide.md):

| Rule | Behaviour |
|---|---|
| Directory depth | Any depth. `docs/ops/runbooks/checkout` works like `runbooks`. `..` is rejected. |
| Recursion | All `.md` files under the watched directory, at any depth |
| File pattern | Only `.md` by default. `.mdx`, JSON, images, YAML and scripts are skipped without failing. A source can set its own pattern. |
| `SKILL.md` | Imports as a Skill. Other files in that folder are part of the bundle and are skipped by the markdown import. |
| Other `.md` | Imported as Runbook artifacts. No separate Doc type on import. |

- Workflow for generated runbook folders: sync first, then link each file to its alert rule on the Alerts page. (R: resolve-01 §10.10)
- Skills from a Git repository: connect a Git source; Resolve auto-detects folders in Agent Skills format and lets you filter which to import; the latest version is fetched at activation time. (R: resolve-01 §9.4)
- Mockup: skills synced from `acme-platform/sre-skills` (`postgres/pg-replication-lag/SKILL.md`, last synced about 18 hours ago; `kafka/kafka-consumer-lag`, `deploy/deploy-health-check`, `infra/rds-cpu-investigation`). (R: resolve-05 §3.6)
- Traversal: no external-source sync is described in the sources. GitHub and GitLab repositories feed the Wiki automatically. The Uploaded docs form has an "Add a URL" option, but whether a URL is re-fetched is not stated. (T: traversal-05 §2.5.5; gap)

#### A2.9 Recommended knowledge updates (both products)

- Resolve Tasks can "recommend knowledge updates: propose new runbooks and doc edits from a conversation, or by reviewing completed investigations." (R: resolve-01 §6.5)
- Resolve knowledge and runbook updates "are proposed as reviewable diffs. Every change passes a human review gate (propose, review, merge)." (R: resolve-07 §Knowledge updates / delegate-oncall-workload-to-agents.html.txt)
- Traversal can propose durable knowledge from a live investigation: "a note on an existing entity, or a new file." It takes effect only after human review and approval. (T: traversal-08 §Knowledge Bank 2.0)
- Traversal's Alert Worker proposes alert-definition changes: a **Tune Alert Definition** button drafts an updated alert definition that stops the alert firing on non-issues, "ready for review and apply." (T: traversal-02 §Part 2 entry [76])

### A3. Skills

#### A3.1 Concept

- Resolve: a skill teaches a specific procedure (triage flow, rollback, postmortem template, standard report). Skills follow the open Agent Skills standard (agentskills.io); skills from other agents work and skills written in Resolve are portable. (R: resolve-01 §9.1 / skills.md)
- Why skills, per Resolve: prose knowledge is interpreted and drifts; skills run the procedure directly. Useful when a task is frequent, steps are well defined, output should be consistent, or the action depends on team tooling. (R: resolve-01 §9.1)
- Traversal: a skill captures the team's way of working, meaning the steps and their order. Example: how to work a stuck worker pool, or what to pull first when the payments service alerts. Traversal uses the right skill when the situation calls for it. (T: traversal-01 §6.4)
- Traversal Skills "shape the steps Traversal takes." (T: traversal-01 §6.2)

#### A3.2 Format and validation

Resolve (R: resolve-01 §9.3 / skills.md):

| Field | Required | Constraints |
|---|---|---|
| `name` | Yes | 1 to 64 characters. Lowercase letters, numbers, hyphens. No leading, trailing or consecutive hyphens. |
| `description` | Yes | Up to 1024 characters. Should say what it does and when to use it. |
| `license`, `compatibility`, `metadata` | Optional | Per the Agent Skills spec |

- Format: Markdown file with YAML frontmatter. Minimum fields are `name` and `description`. (R: resolve-01 §9.3)
- **Bundled files not supported yet.** Resolve loads only the `SKILL.md` body. Scripts, reference files and assets in adjacent directories are not executed or fetched. Keep content inline. Support is on the roadmap with no date. (R: resolve-01 §9.3)
- Description guidance: the description is the only thing seen at discovery. Keep each skill focused. Be prescriptive for fragile operations. The skill name is the slash command. (R: resolve-01 §10.9 / knowledge-setup-guide.md)
- Example skill in source: `service-owner`. (R: resolve-01 §10.9)

Traversal (T: traversal-01 §6.4; T: traversal-02 Knowledge Files API):

- Skill files must be **Markdown, up to 10 MB each**. (T: traversal-01 §6.4)
- Uploads are saved as `skill-name/SKILL.md` whatever the file is called. (T: traversal-01 §6.4)
- Required on creation: a name, a one-line description, and the instructions. Optional: a parent folder. (T: traversal-01 §6.4)
- Write the **description for the trigger, not the content.** Example from source: "When the payments service alerts" is better than "payments runbook." (T: traversal-01 §6.4)
- Via the API, `SKILL.md` starts with YAML frontmatter that has a unique `name` and a `description`, then the instructions. Traversal validates `SKILL.md` on upload. Invalid frontmatter or a duplicate skill name gives `400`. A name already taken gives `409`. (T: traversal-02 §Knowledge Files, "Agent skills")
- Example skill in the API docs: `name: checkout-triage`, `description: Investigate failures and latency in the checkout service.` The body references `references/services.md`. (T: traversal-02 §Knowledge Files)
- Mockup skill rows: "Drain stale Kafka consumers" (New), "Production log optimization" (You), "Restart stuck worker pool" (Jamie Chen), "Flag junk logs wasting storage" (Jamie Chen), "Roll back failed deploy" (Alex Rivera), "Find retention candidates" (Alex Rivera). Columns: Skill, Description, Source, Last used. (T: traversal-05 §2.5.4)

#### A3.3 Creation and editing paths

Resolve (R: resolve-01 §9.4 / skills.md, Teams page Skills section):

1. **+ Add > Import from template**: templates such as deployment monitoring, common triage flows, postmortem generation.
2. **+ Add > Import from GitHub**: see A2.8.
3. **+ Add > New Skill**: write `SKILL.md` in the in-app editor.

- Once added, a skill is immediately available to alert investigations, team chats and as a slash command. No further configuration. (R: resolve-01 §9.4)
- A skill can also be authored by the agent from a chat: the plugin ships a `create-skill` skill ("Write or tune a skill for the plugin"). (R: resolve-02 §plugin skills list / plugin skills table)

Traversal (T: traversal-01 §6.4; T: traversal-02 Knowledge Files API):

1. **Add → Add skill**.
2. **Upload** a skill file, or **Create new** to write one.
3. Give a name, a one-line description and the instructions. Optionally choose a parent folder.
4. Create. Saved as `SKILL.md`. Usable in the next investigation.

- Edit in place: open the file, choose **Edit**. The editor handles headings, lists, tables, links and inline formatting. (T: traversal-01 §6.4)
- If a teammate changed the file while you had it open, Traversal tells you instead of overwriting. (T: traversal-01 §6.4)
- Saving a skill takes effect right away. (T: traversal-01 §6.4)
- API upload sequence: upload `SKILL.md` first with `If-None-Match: *`, then upload supporting files to the same directory with separate requests. (T: traversal-02 §Knowledge Files, "Agent skills")
- Proposed by the agent: Traversal proposed a skill "From live investigation INC-2187 - checkout latency spike", offering "Drain stale Kafka consumers" with **Dismiss** and **Add skill** buttons. (T: traversal-05 §2.5.4)

#### A3.4 Invocation

Resolve (R: resolve-01 §9.2, §9.5, §6.5):

- Progressive disclosure: (1) **Discovery**: at task start only each skill's `name` and `description` load. (2) **Activation**: when a task matches a description, the full instructions load. (3) **Execution**: the agent follows the body.
- Used in: alert investigations (auto-picked by description match), the Assistant in chats and tasks (description match), and slash commands (direct invocation by name).
- Slash commands: in any Assistant input (chat or task), type `/` to see an autocomplete list of skills. The command name is the skill `name`. Text after the command is passed through as input. Used for deterministic invocation: standard reports, opinionated triage flows, templates, focused lookups.
- Every chat has skills loaded; type `/` to see them. (R: resolve-01 §5.2)
- Tasks: "the agent matches tasks against its skill listing and loads the matching skill first." (R: resolve-01 §6.5)
- Plugin slash form: `/resolve-ai:<skill>` (for example `/resolve-ai:investigate`, `/resolve-ai:overview`). Claude Code can also choose a skill from intent. (R: resolve-05 / integrations__claude.html.txt; R: resolve-02 §plugin skills)

Traversal (T: traversal-01 §6.4; T: traversal-02 §Part 2 entry [25]):

- Attach a skill to an investigation or a follow-up: **+ → Add skills** in the input, or type the skill's name and press **Tab**.
- The skill stays on the message, so readers can see which procedure guided the investigation.
- Skills apply to that turn. Skills take effect in the next investigation.
- Traversal selects skills when the situation calls for one. The docs do not state how selection works beyond the description.

#### A3.5 Scope, visibility and usage

- Resolve: skills at org, team or personal level. (R: resolve-01 §9.6 / tasks.md, team-knowledge.md)
- Resolve **skill heatmap** on the Skills page shows how often each skill was invoked and for which alerts, to tune descriptions. Described; specification not given. (R: resolve-01 §9.6 / skills.md; resolve-01 §17.2)
- Resolve mockup skill editor: Title `deploy-health`; Type Skill; Status Active; Scope "Reads #engineering, #engineering-log-prod, GitHub Actions"; "Posts to deploy thread"; "Last updated by Maya Lin · 5 days ago." (R: resolve-05 §3.1.5)
- Traversal: skills are shared org-wide. Anyone with Org member role or higher can browse, add and edit team-written content. (T: traversal-01 §6.7 / changelog [39])
- Traversal Skills and uploaded docs are "editable in place and shared organization-wide. Every member, not only admins, can browse, contribute and review." (T: traversal-02 §Part 2 entry [39])

#### A3.6 Skill and file limits

| Item | Resolve | Traversal |
|---|---|---|
| Skill name | 1 to 64 chars; lowercase, digits, hyphens | Not stated |
| Description | 1024 chars max | "one-line description" (length not stated) |
| Body or file size | Not stated | 10 MB per Markdown file (UI); API body cap 10 MiB (10,485,760 bytes) |
| Skill count | Not stated | Not stated |
| Path length (API) | n/a | 900 UTF-8 bytes total; 255 bytes per segment |

(R: resolve-01 §13.5 / §17.2; T: traversal-01 §11.5; T: traversal-02 §Knowledge Files, "Path rules")

#### A3.7 Skill-bearing products (background agents and plugins)

- Resolve background agents: each agent has tasks, skills and integrations. Skills "encode how to use a capability (query a datastore, read a trace, correlate a deploy with a latency spike)". Users can bring their own skills from a Git repository. Integrations are scoped per agent. (R: resolve-07 §Run your daily engineering tasks / background-agents-to-run-daily-engineering-tasks-in-prod.html.txt)
- Resolve Custom agents: "Resolve is exposed as MCP, API, and Skills." Three composable primitives. "Most teams begin with MCP." (R: resolve-05 §3.6 / product__custom-agents.html.txt)
- Resolve plugin skill set (13): `alerts`, `ask`, `apply-fix`, `chats`, `create-skill`, `demo`, `feedback`, `help-resolve`, `investigate`, `investigations`, `overview`, `prod-context`, `steer`. (R: resolve-02 §plugin skills (13))
- Resolve plugin for Cursor, Codex and Claude Code ships "prebuilt skills." MCP-only setup does not get bundled skills. (R: resolve-02 §plugin; R: resolve-08 §B7)

### A4. Memory

#### A4.1 Resolve memory (agent memory, seeding and Hivemind)

- Definition: memory is "the additional context an agent draws on during an investigation, beyond what it can query live from your tools." It records what normally happens, which services depend on which, who owns what, which alerts are noisy, and how to write useful log queries. (R: resolve-09 §3.2 / resources__video__agent-memory.html.txt; R: resolve-09 §12.6)
- Two sources of knowledge: (1) proactive exploration of connected integrations to work out dependencies between services, logs and alerts; (2) feedback. (R: resolve-09 §3.2)
- **Seeding**: "Generating a baseline of environment knowledge before the customer has done anything, by exploring their connected integrations." Customers review proposals instead of filling blanks. Onboarding "compresses from weeks of iteration to hours." (R: resolve-09 §3.2)
- Verification: knowledge changes "validate ... through the same eval pipeline used for the agent itself." (R: resolve-09 §3.2)
- **Hivemind**: "a shared brain across thousands of SRE agents, so no investigation starts from zero." (R: resolve-05 §4.2 / marketplaces__amazon-cloudwatch-omni.html.txt)
- On the Incidents page: "Hivemind and the Production graph carry the context." (R: resolve-05 §3.1.1 / product__incidents.html.txt)
- Hivemind is described as "shared memory across SRE agents." The Resolve product overview says Hivemind stores learnings; the security page says "We don't store or persist your raw data." Scope of what is persisted is not described. (R: resolve-06 §1.2.2 / product__overview.html.txt, security.html.txt; see Part C, C1)
- Shared context contents: Topology; Live state; Changes; Incident history; Team knowledge. Consumers: on-call engineers, SREs, developers, support, Resolve agents. (R: resolve-05 §4.2 / enterprise.html.txt)
- Memory in tasks: Tasks can read "Knowledge base and the agent's memory: team runbooks and docs, plus learnings the agent has accumulated." (R: resolve-01 §6.4)
- Earlier product statements: "remembers acquired knowledge about an environment so it does not repeat a question" (2024); learnings "decomposed" to apply to other situations (2024). (R: resolve-08 §B7 / how-we-built-resolve-ai.html.txt)
- Background agent state (tasks, memory, intermediate files) persists when idle and survives restarts. (R: resolve-07 §Run your daily engineering tasks; R: resolve-08 §B7)
- The 2026 architecture post names "organizational learning gaps (no persistent learnings across sessions or handoffs)" as a failure of the single-agent design, and says the shared evidence layer "outlives a session and accumulates knowledge across investigations." (R: resolve-07 §The Failures That Led to 2x Agent Accuracy / Architecture 2 and 3)
- Customer data: learning signals "are generalized and stripped of sensitive information before reuse." (R: resolve-02 §3.3 / Data handling FAQ)
- Hivemind scope across customers is unclear. See Part C, C3 and C4.

#### A4.2 Traversal memories

- Definition of a memory: a fact about the systems, or context picked up during investigations. "A memory is a fact about the systems, held until a person approves it and then available across the organization." (T: traversal-02 §Part 2 entry [43]; T: traversal-01 §6.6)
- Traversal drafts a memory when something durable comes up mid-investigation (a correction, or an instruction to remember) and **asks before keeping it.** (T: traversal-01 §6.6)
- The proposal appears in the session. If the investigation started in Slack, a **review card** is also posted in the same thread. (T: traversal-01 §6.6)
- Actions: **Approve** (files it into Memories for future investigations), **Reject** (discards it), **Download** (saves the file to read in full). (T: traversal-01 §6.6)
- "A person approves or rejects every proposal; Traversal doesn't apply one itself." (T: traversal-01 §6.6)
- **Related investigation** column names the investigation that produced each approved memory, linking to the session. (T: traversal-01 §6.6)
- Memories cannot be added by hand. To capture something, tell Traversal to remember it in a session. (T: traversal-01 §6.6)
- Approved memories show **Publishing** until new investigations can use them. (T: traversal-01 §6.6, §6.9)
- Slack approval: the card shows the memory name and the text being saved. It can be approved or rejected in the same thread, and "the memory stays pending until a person decides, the same as in the web app." (T: traversal-02 §Part 2 entry [46])
- Teams: whether Teams output includes the memory proposal card is unclear (T: traversal-01 §9.5, C9). See Part C.
- Mockup: investigation "INC004821" with a memory count of 99,812, a note that checkout-svc latency was caused by redis-cluster-04 rejecting connections after a deploy 14 minutes before the alert (rejection rate 0% to 38%). States: "Saving to Memories..." then "Memory saved", "Captured automatically from this investigation" and a linked "Payments service dependency map" item. (T: traversal-05 §2.5.6)
- Approval reviewers: anyone with the Org member role or higher can review memories. Admin is not required. (T: traversal-01 §6.7)
- Knowledge Bank 2.0 gating: "Human review and approval come before it takes effect." (T: traversal-08 §Knowledge Bank 2.0)
- Memories are "Context Traversal captures automatically from past investigations." (T: traversal-05 §2.5.6)

#### A4.3 Memory versus schedule versus standing instruction (Traversal)

The changelog separates three things (T: traversal-02 §Part 2 entry [43]):

| Thing | Meaning | Lifetime and scope |
|---|---|---|
| Memory | A fact about the systems | Held until a person approves; then available across the organisation |
| Schedule | Sets when a Worker checks in | Per Worker |
| Standing instruction | Governs how one Worker handles one channel | Applies only to that channel |

### A5. Feedback loops

#### A5.1 Resolve investigation feedback

- Thumbs up or thumbs down on any investigation. (R: resolve-01 §2.8 / team-knowledge.md, tuning-accuracy.md)
- **Analytics > Feedback** shows all thumbs up and down across investigations. (R: resolve-01 §2.8 / tuning-accuracy.md)
- Thumbs down asks for a description of what was wrong. Feedback "records the outcome and lets the user **track this investigation** through iterations." (R: resolve-01 §15, step 2)
- Thumbs up/down on Resolve responses and investigation output is "recorded for ResolveAI quality review." It is "**not automatically converted into long-term memory.** Org-specific memory comes from connected and curated Team Knowledge." (R: resolve-02 §11.1 Resolve app for Slack / Feedback)
- Plugin tool `submit_feedback`: feedback on an investigation, chat answer or the product. Plugin skill `feedback`: "Capture a verdict on an investigation, chat answer or the product." (R: resolve-02 §plugin tools and skills)
- Thumbs guidance for team docs: "Thumbs up: note what helped. Thumbs down: note what needs improvement. Feedback feeds future investigations." (R: resolve-01 §10.12 / D5xH-team-knowledge.md). This conflicts with the quality-review-only statement. See Part C, C2.
- Resolve FAQ: "Engineers review every finding. When they correct the agent's reasoning, those corrections become reusable knowledge. The system gets more accurate over time." (R: resolve-05 §3.1.1 FAQ / product__ai-sre.html.txt; R: resolve-06 / product__on-call.html.txt)
- Reinvestigate: the **⋯** menu on a report has **Reinvestigate alert** (the default option). It re-runs the same alert "with updated knowledge." (R: resolve-01 §2.8 / tuning-accuracy.md)
- Whether Reinvestigate creates a new billable investigation is not stated. (R: resolve-01 §17.2)

#### A5.2 Resolve escalation-decision feedback (Primary On-Call)

Recorded against the exact decision and the criteria revision it used. (R: resolve-01 §3.8 / escalation-decisions-and-criteria.md)

| Surface | Mechanism |
|---|---|
| Resolve UI | Thumbs up or down on the decision. Then: **Was Resolve's response correct?** (**Looks right** / **Needs work**); **Should Resolve have paged a human?** (**Yes** / **No**); optional comment. |
| Slack | **Right call** / **Wrong call** buttons in the alert thread. Same questions as the UI form. |
| Slack criteria proposal | Select **Propose a decision-criteria change** in the form. Resolve replies in a separate thread with the change. **Approve** saves a new revision; **Adjust** asks for a different change; **Reject** leaves criteria unchanged. Approval needs the same role as editing criteria. |
| MS Teams | Feedback form on the alert thread: the two questions above. No criteria-proposal flow is described for Teams. |

- Feedback alone does not change criteria. Criteria change only when someone edits them or approves a proposal. (R: resolve-01 §3.8)
- Tuning procedure for escalation criteria (R: resolve-01 §3.8):
  1. Review decisions during trust building, starting with every **Would close**. A wrong close is the most important error to catch.
  2. Review the **Would escalate** decisions the team disagrees with.
  3. Leave feedback on each reviewed decision. For a wrong Would close, say why a person was needed. For an unneeded Would escalate, say what made the page safe to close.
  4. Add repeated patterns to the criteria.
  5. Check the next few days and repeat.
- Criteria are free text up to **40,000 characters**. Each team starts with generic default criteria. First save is **Save rotation criteria**; later saves are **Save new version**. Every save creates a revision. **History** lists revisions with who saved each. **Restore** any of them. Resolve uses new criteria on the next page. (R: resolve-01 §3.7)
- Criteria writing guidance: keep it high-level; put alert-specific guidance in runbooks; name the impact that matters; name what can wait; say what to do when evidence is missing; keep it short. (R: resolve-01 §3.7)
- Trust-building: "Would close" and "Would escalate" are the non-acting equivalents. Nothing changes in the paging tool. Length of trust building is not stated. (R: resolve-01 §3.6, §17.2)
- Decisions are shown in alert threads, a daily digest (sent to on-call engineers at 09:00 Pacific by default), and the On-call & Investigations page; a reply in the digest thread can ask Resolve questions. (R: resolve-01 §3.10)

#### A5.3 Resolve tuning-accuracy loop (guided tour part 5)

Procedure (R: resolve-01 §15 / tuning-accuracy.md):

1. **Start with a known root cause.** Choose an investigation where the true root cause is certain, ideally an older auto-investigated alert already diagnosed (example: a CPU Utilization High alert). Without a known answer, tuning cannot be measured.
2. **Give feedback.** Thumbs up if the root cause matches; thumbs down with a description otherwise. Feedback records the outcome and lets the user track the investigation through iterations.
3. **Find the gap.** Usually one of: a missing integration; a bad or mis-scoped query (for example the wrong log index); missing guidance.
4. **Update knowledge or integrations.** Add a sample log query or the correct index; add or refine dashboard guidance, docs or a skill; connect a missing data source through Setup & Integrations.
5. **Re-investigate and compare.** **⋯** menu > **Reinvestigate alert** (default option). Thumbs up to lock a win; otherwise refine and repeat.

- The loop is feedback, find the gap, update, re-investigate. Vendor claim: accuracy "climbs steadily over time." (R: resolve-01 §15)
- Resolve's own guided tour lists Tuning Accuracy as part of the onboarding path after Team Knowledge and Auto Investigations. (R: resolve-03 §Guided tour / connect-an-integration.md)

#### A5.4 Traversal feedback and correction

- Slack investigation output includes a **feedback** option "so Traversal can learn over time." (T: traversal-01 §8.6)
- Slack reactions: `reactions:read` is used to "interpret emoji reactions on bot messages as feedback." (T: traversal-01 §8.10)
- The web report action bar on the mockup includes **Feedback**, **Copy link**, **Share**, **Create postmortem**, **Apply fix** and **View pull request**. (T: traversal-05 §3.2 / platform report mockup)
- Teams output list does **not** include the feedback option or the memory proposal card. Whether they exist in Teams is unclear. (T: traversal-01 §9.5, C9)
- BYOC usage telemetry is always collected, regardless of the system-telemetry setting, and includes "feedback signals such as thumbs up/down" (server-side user analytics). "Usage telemetry never contains customer data." (T: traversal-03 §1.3.4 Telemetry (BYOC) / architecture__byoc.md)
- Corrections in chat: a user can state a change in chat (Slack, Teams or a web Worker) and the Worker updates its own instructions. "The direction persists days later." (T: traversal-02 §Part 2 entry [43])
- Corrections on Alert Worker verdicts: reply `@Traversal` in the thread to push back. The Worker re-investigates when the new context changes the picture. (T: traversal-01 §3.5.2, §3.5.5)
- Give feedback when an investigation misses nuance, and record tribal knowledge in Knowledge Bank. (T: traversal-01 §2.4)
- A user can also ask a Worker "what has it found so far," and the Worker "uses those findings in the rest of the channel conversation." (T: traversal-02 §Part 2 entry [31])
- `product_feedback` MCP tool sends feedback about the MCP experience to the Traversal team. It is product feedback, not investigation feedback. (T: traversal-01 §10.5)
- No thumbs-down reason form, no accuracy dashboard and no tuning loop equivalent to Resolve's are described for Traversal in the sources. (gap; T: traversal-01 §2.2.5)

#### A5.5 Feedback-to-learning paths, summarised

| Path | Resolve | Traversal |
|---|---|---|
| Thumbs or verdict on an investigation | Recorded for quality review; not auto-converted to memory (R: resolve-02) | Slack feedback option and emoji reactions (T: traversal-01 §8.6, §8.10) |
| Correction in conversation | Corrections "become reusable knowledge" (R: resolve-05 §3.1 FAQ) | Memory proposal, approved by a person (T: traversal-01 §6.6) |
| Authored knowledge | Team Knowledge; pending suggestions from integrations (R: resolve-01 §10.5) | Uploaded docs and skills; wiki comments (T: traversal-01 §6.3–6.5) |
| Criteria or policy change | Criteria proposal in Slack, approved by an admin role (R: resolve-01 §3.8) | Standing or channel instructions; Worker instructions; Actions policy (T: traversal-01 §4, §5) |
| Eval feedback | Customer feedback converted to eval cases with a quality check (R: resolve-09 §12.10) | Autoresearch feeds improvements back (vendor) (T: traversal-09 §13.2) |

### A6. Learning from incidents

#### A6.1 Resolve

- Each investigation, feedback or change is "a signal that improves the system's understanding." (R: resolve-07 §How can we use Agentic AI / blog__agentic-ai-to-solve-software-engineering-problems.html.txt)
- "Resolve AI sharpens its reasoning with each incident and interaction." (vendor, R: resolve-05 §6.3 / customers__global-nosql.html.txt)
- Root causes are tracked as **Issues**. Resolve checks open Issues daily and updates status and next steps. It can merge duplicates and reopen a resolved Issue when a new investigation shows the problem returned. (R: resolve-01 §7.2)
- Postmortems: Resolve generates them in the team's format. "If the team uses the same template every time, save it as a skill." (R: resolve-01 §4.4)
- Incident channels: the root cause is tracked as an Issue until fixed. Follow-up is a postmortem in the team's format. (R: resolve-01 §4.1)
- Adaptive mode learns from the team's past engagement with similar alerts. A silenced disk-space warning that fires nightly during backups "may be learned as not needing deeper investigation." (R: resolve-01 §2.5)
- Architecture change rule: each architecture change "shipped only when eval data showed the new approach better" on incident types that matter. (R: resolve-07 §The Failures That Led to 2x Agent Accuracy / Evals)
- Background-agent tuning: "corrections, false-positive pushback and threshold changes apply on the next run. Users can see the full prompt the agent runs with and all its work per task." (R: resolve-07 §Creation and tuning)
- Continual learning: "an engineer's correction becomes a skill any agent can retrieve; the risk is learning a wrong lesson from a one-off." (R: resolve-07 §6 Pillars, Continual learning)
- Vendor on-call page: corrections "persist as shared knowledge" and "become reusable knowledge." (R: resolve-06 / product__on-call.html.txt)
- Knowledge graph: "Users never maintain or interact with the graph; it is automatically created, curated, and maintained." (R: resolve-08 §10)

#### A6.2 Traversal

- Knowledge Bank "automatically learns from each incident" and makes runbooks, docs and past incidents available during investigations. (T: traversal-07 §Knowledge Bank / best-ai-tools-for-incident-management.html.txt)
- After each incident the Worker posts a **self-assessment** to the team: "whether it got the root cause right, what data it may have been missing, and where it could have moved faster." Traversal's internal version of this assessment "feeds its research and tuning pipeline." (T: traversal-06 §Knowledge Bank and learning loop / ai-sre-proactive-incident-response-traversal-workers.html.txt)
- Learning loop: "each incident updates the production model; the Workers self-assessment feeds the team's tuning pipeline." (T: traversal-06 §Knowledge Bank and learning loop)
- Context that compounds: the agent is managed so that it "gets sharper as context accumulates" over incidents that run hours or days. (T: traversal-06 §10. Introducing Traversal Workers)
- Alert Intelligence reuses earlier findings: "if a new alert shares a root cause with one already investigated, Traversal reuses that finding rather than re-deriving it." (T: traversal-02 §Part 2 entry [83])
- Alert Worker "replies in that alert's thread ... If an alert repeats something already worked out, the Worker says so and links to the earlier work instead of investigating again." (T: traversal-01 §3.5.2)
- When an incident is declared, "everything an Alert Worker has learned passes straight to the Incident Worker." (T: traversal-09 §13.2 / Alert and Incident Workers)
- Incident Workers "recommend alerting improvements so a similar incident is caught earlier." Post-mortems include **Suggested alerts and tests**. (T: traversal-01 §3.4.4, §2.5.3)
- Cross-channel learning mockup: a retry-amplification pattern "learned from last week's checkout-svc review" is reported on a different change. (T: traversal-05 §3.4.3, mockup)
- A Worker "reads the situation" and "learns" from investigations; no per-incident retraining is described. (T: traversal-06 §10)

### A7. Autoresearch, self-play and offline learning

#### A7.1 Traversal

- **Self-play claim**: Traversal "learns autonomously through self-play and passive observation, improving accuracy over time without hard-coded prompts or brittle heuristics." Vendor claim. The mechanism is not described. (T: traversal-01 §0.1, §11.4 / introduction.md)
- **Autoresearch** (launched 25 Nov 2026 with the outer-loop release): "continuously experiments across live production workloads to discover what makes Workers faster and more accurate, then feeds every improvement back into the agent." (T: traversal-09 §13.2 / traversal-closes-the-outer-loop-of-the-sdlc…)
- Vendor claim: "after seven hours of Autoresearch, with no engineers involved, Traversal's accuracy climbed to 72% while its cost dropped by 20%." (T: traversal-09 §13.2)
- The same page: "customer data is never shared with or used to train models for anyone else." (T: traversal-09 §13.2)
- **Post-trained models**: Traversal "can post-train open-weight models on their own production environment, where they permit it." Vendor claim: "post-trained open-weight models reach frontier-grade accuracy at roughly 1/20th the inference cost of closed frontier models, and run faster." "Any model post-trained on a customer's data serves only that customer." (T: traversal-09 §13.3)
- Research areas (vendor): Data processing and production modelling ("compression, indexing, RL environments. Goal: 'agent-native data indices and RL training environments'"); Autonomous agent architecture and optimisation; Evaluation and benchmarking (benchmark design, task scoring, backtesting, task replay); **Continual learning** ("Auto-research; reinforcement learning; continual learning; distillation"). (T: traversal-05 §9.1–9.2 / research.html.txt)
- Research framing: production systems need advances in "harness optimization, continual learning, and reinforcement learning." (T: traversal-05 §9.1)
- Availability, pricing and tiers of Autoresearch are not stated. (T: traversal-09 §13.4)
- Benchmark note: the 72% Autoresearch accuracy matches the 72% the same page gives for default mode on a different (32-incident) benchmark. See Part C, C15.

#### A7.2 Resolve

- **SRE-1** is "a 27B model trained with reinforcement learning to find the root cause of production incidents." (R: resolve-05 §6.2 / labs__sre-1.html.txt)
- Training environments: "simulated, synthetic and replayable production environments, 'including failures that are too rare, sensitive, or ephemeral to reproduce from real-world data.'" (R: resolve-05 §6.1 / labs.html.txt)
- Reflective learning: "Every simulated case is scored and is used by Resolve to learn and improve." (R: resolve-05 §6.3 / home.html.txt)
- Labs research focus: domain-specific models (causality, time, investigation, tool use, verification); learning environments; taking actions safely; evaluation and verification (verifier models, reward systems, loss analysis; "establishing performance benchmarks without clean ground truth"). (R: resolve-05 §6.1)
- Eval gate for every agent change: no quality regression, no material cost increase, no slowdown, and use a better available model when one exists. (R: resolve-09 §12.10 / agent-evals.html.txt)
- Ground truth is reconstructed from production incidents with domain experts, because "postmortems often lack a root cause." Scorer calibrated to expert judgement, methodology reviewed every three or four months. (R: resolve-09 §12.10)
- Customer feedback is converted to eval cases, with a quality check. (R: resolve-09 §12.10)
- Automated case generation; time per case reduced "to hours." (R: resolve-09 §12.10 / why-diy-agents-plateau.html.txt)
- Latency is a measured eval dimension. A cost reduction that kept accuracy but made investigations "two to two and a half times longer" was caught by the eval set. (R: resolve-09 §12.10)
- Benchmarks: 49 live production cases (paper, five runs each); 178 production alert investigations graded against verified root causes (launch). (R: resolve-09 §12.10 / resources__ebook__sre-1-paper.html.txt; R: resolve-08 §B12)
- SRE-1 pass rate: "the share of runs in which LLM judges score the causal chain at least 0.8 against a reference chain, a threshold we calibrated with on-call engineers." (R: resolve-05 §6.2)
- Platform benchmark: same alerts, sandbox and data as coding-agent harnesses; about 2x incidents solved; 15–25% higher root-cause score on the hardest third of alerts; three runs per system; 95% intervals. (R: resolve-08 §B12 / introducing-sre-1.html.txt)
- Five eval properties (vendor view): right answer; abstention; right steps; calibration; SOTA over time. Positive, negative and calibration evals; eval regeneration over time. (R: resolve-08 §B12)
- Resolve's pillars (Global NoSQL story): Unified Knowledge; Autonomous Investigation; Continuous Learning. (R: resolve-05 §8.9)
- Data use: "No external training: your data is not used to train models for others." Whether customer data trained SRE-1 is not stated. (R: resolve-05 §12 / home.html.txt; R: resolve-05 §14)
- Resolve says it is building models in its own Labs and lists "post-trained, a knowledge graph that stays current, causal reasoning with the evidence attached, governed actions behind approval gates, a learning loop, and the eval platform underneath." (R: resolve-08 §What Resolve says it builds)

### A8. Production world model and dependency, baseline and entity data as knowledge stores

#### A8.1 Traversal Production World Model (PWM)

- Definition: "a live map of your entire production environment: 100M+ entities connected by 10B+ causal links" (vendor claim). "Traversal's continuously updated, AI-readable, causal representation of your entire production system." (T: traversal-05 §2.1.1 / platform__production-world-model.html.txt)
- Entity scope: "Apps, services, infrastructure, and APIs, mapped as one topology" (App, Service, Infrastructure, API). "No silos." "Unlike a CMDB, nobody has to keep it up to date." (T: traversal-05 §2.1.1)
- Freshness: "most accurate when it matters" — sharpest during incidents, after recent changes and when a new failure mode first appears. (T: traversal-05 §2.1.1)
- Content categories (T: traversal-05 §2.1.2):

| # | Category | Stated meaning | Example shown |
|---|---|---|---|
| 01 | Every entity | Apps, services, infrastructure and APIs as one topology | ENTITY checkout-svc, tags App / Service / Infrastructure / API |
| 02 | Live dependencies | What production depends on "right now, not what's documented"; traced from real traffic | LIVE DEPENDENCIES checkout-svc |
| 03 | Behavioral baselines | Normal behaviour per entity, recalculated continuously | checkout-svc p99 "Normal right now: 120-180 ms", "recalculated 2 min ago"; states "Expected range / Observed / Within normal" |
| 04 | Code | Source linked to how it runs in production | services/checkout/handler.ts; "Line 43 - 38% of p99 time"; "2.1k calls/min in prod" |
| 05 | Change context | Every deploy and config change, connected to its impact | "payments path" |
| 06 | Tribal knowledge | Knowledge learned from investigations, never written down | Card-auth rule: "Retries on card-auth are only safe up to 3 attempts"; "Applied in 4 investigations since"; "Confirmed by Priya Nair"; learned from INC-4821 |

- Four layers (blog, per the PWM explainer): (1) **Behavioural baselines**, "what normal looks like for every entity," recalculated continuously, described as "living statistical models," not static thresholds (a 200 ms response may be normal at 2 PM and anomalous at 2 AM). (2) **Dependency relationships**, "the ones that actually exist in production right now, mined automatically from your telemetry and code"; new services or changed integrations reflected "in the next update cycle." (3) **Change context**: deployments, configuration changes, infrastructure modifications. (4) **Tribal knowledge**: "debugging heuristics, service criticality, or runbooks," captured automatically from investigations and through Knowledge Bank. (T: traversal-08 §Introducing Production World Model)
- Build: "Agentless by design" (no agents, sidecars or pipelines); raw telemetry "recompressed into a structured, indexed form optimized for machine consumption"; "self-maintaining" — "continuously rebuilds itself from the ground truth of your telemetry and code." (T: traversal-08 §Introducing Production World Model)
- Getting started: "Traversal maps entities, dependencies, and baselines the moment it connects. No manual configuration or runbooks required." Keeps current: "Every deploy, dependency change, and investigation: the model updates itself autonomously." (T: traversal-05 §2.1.3)
- Outcome claims (vendor): under 5 minutes to pinpoint multi-hop root cause; 7 days from deployment to actionable RCA. (T: traversal-05 §2.1.4)
- Scale claims (vendor): "Millions of entities," "validated at petabyte scale across the Fortune 100." Causal Search Engine: "roughly 10,000 parallel analytical tests in the window where a traditional approach manages 100." (T: traversal-08 §Introducing Production World Model)
- Causal Indexer: distils raw telemetry about 1,000:1 "without losing any causal signal," and "without sampling." Routine log lines become a pattern, a count and a baseline rate; deviating lines are kept at full fidelity with what changed, by how much, and which upstream service moved first. The Causal Indexer is the extraction process; PWM is the resulting live model. (T: traversal-06 §Architecture and components / traversal-07 §Data capture)
- Pipeline order as stated: Agentless Data Capture → Causal Indexer → Production World Model → Knowledge Bank → Causal Search Engine. (T: traversal-07 §Data capture)
- Dependency model is built ahead of time, before an incident starts. (T: traversal-07 §Data capture)
- Knowledge Bank is "the qualitative-knowledge layer of the Production World Model." (T: traversal-05 §2.5.1)
- Investigation flow reads the model: "Using Production World Model™" is a step label on the investigation mockup. (T: traversal-05 §3.2)
- Deployment: built and maintained inside the customer's cloud in BYOC. (T: traversal-09 §Product facts / what-is-byoc.html.txt)
- The Causal Search Engine is the reasoning engine "that searches over the Production World Model." (T: traversal-05 §2.1.4)
- Sample data in mockups is illustrative and should not be treated as customer fact. (T: traversal-05 §13.3)

#### A8.2 Resolve Live Production Graph and knowledge graph

- The **Live Production Graph** is "built live from traces, logs, metrics, deploys, and code." (R: resolve-05 §4.2 / marketplaces__amazon-cloudwatch-omni.html.txt)
- Resolve "joins observability, code, and infrastructure into one live picture of production." (R: resolve-05 §4.2 / enterprise.html.txt)
- Context layer: "One shared context, with Live Production Graph and Hivemind" — contents Topology; Live state; Changes; Incident history; Team knowledge. (R: resolve-05 §4.2)
- The folder does not describe how the Live Production Graph or Hivemind store or query data. They are named as platform components only. (R: resolve-05 §4.2, last bullet)
- **Knowledge graph** (2025 post): "how different services, pods, and components interact." Captures which services depend on each other, where logs and metrics are stored, and how components relate. Scale: "upwards of 50,000 nodes and 500,000 edges" in enterprise environments. (R: resolve-08 §10 / knowledge-graph-agentic-ai-incident-response.html.txt)
- Auto-built from integrations, no user setup, updated in real time on deploys, events, config and code changes. Entities: infrastructure, applications, source code, services, pods, nodes, ingress, API endpoints, changes, owners. (R: resolve-08 §B7)
- Queried through **Gragg**, "a custom domain-specific language that allows their AI to safely and efficiently query the knowledge graph." (R: resolve-08 §10)
- "Continuously maps services, infrastructure, change history, and even tribal knowledge into a real-time temporal knowledge graph." (R: resolve-05 §6.3 / customers__global-nosql.html.txt)
- Stated direction: "more sophisticated traversal capabilities" and an expanding model of system relationships. (R: resolve-08 §10)
- Knowledge graph scale is "typical" in the post; no product limit or supported maximum is given. (R: resolve-08 §B20 item 9)
- Knowledge-graph role: "Agentic AI 'builds a deep understanding' of systems, 'when paired with approaches like a knowledge graph.'" (R: resolve-07 §How can we use Agentic AI…)
- Architecture 2 used the knowledge graph for "services, dependencies, deployments, runbooks" when choosing data sources. (R: resolve-07 §The Failures That Led to 2x Agent Accuracy / Architecture 2)
- Resolve describes itself as building "a contextual knowledge graph of the environment." (R: resolve-02 §14 / setup-and-integrations.md)
- Honeycomb's service map can be imported into the Knowledge Graph. In the Resolve UI it is viewed at **Knowledge Graph > Application Map** after the next scrape. (R: resolve-04 §1.1.6 / honeycomb.md)
- Backstage catalog: teams, service ownership, and each entity's repositories, dashboards, on-call annotations and dependencies. Catalog API only; read only. (R: resolve-04 §6.3 / backstage.md)
- Resolve Application entities are created from Kubernetes inference (A9.1). (R: resolve-01 §11)
- Splunk's "knowledge objects" (macros, data models, lookups) are a Splunk term and are not Resolve's knowledge graph. (R: resolve-04 §Splunk / splunk.md)

#### A8.3 Dependencies

Traversal:

- Live dependencies are "what production depends on right now, not what's documented," traced from real traffic. (T: traversal-05 §2.1.2)
- Dependencies mined "from your telemetry and code." (T: traversal-08 §Introducing Production World Model)
- Wiki service pages list dependencies and when each was detected ("async consumer, detected 3m ago"). (T: traversal-05 §2.5.3)
- Dependency analysis mockup: "Distributed Auth Engine" with five upstream callers and five downstream dependencies, "+ 11 more" and "+ 8 more." (T: traversal-05 §2.1.5)
- Payments dependency answer mockup: "What does payments-api depend on, who owns it, and what broke last time?" answered with Dependency / Owner / Last incident columns. (T: traversal-05 §3.4.3 mockup)
- Blast radius: "Which other services are affected?" is a prompt-library example. (T: traversal-01 §2.3)

Resolve:

- **DNS Tap**: an open-source protocol that streams DNS query and response logs to a TCP endpoint. The Satellite uses it to build a runtime dependency map: each pod-to-pod DNS resolution is logged. Used to build a live dependency graph, surface upstream and downstream relationships in investigations, and detect when a service goes down and others are affected. (R: resolve-03 §4.1 / dns-tap.md)
- Dependency map: built from real traffic. Calling and target services are identified from DNS requests and overlaid with Kubernetes data and tracing. Example: `serviceA` queries `checkout.service.cluster.local`, which resolves to a checkout pod, so a dependency is registered. (R: resolve-03 §4.1 / dns-tap.md)
- "Dependency mapping needs no app instrumentation." DNS-level visibility "without requiring instrumentation or manual configuration." (R: resolve-03 §4.1; R: resolve-05 §7.3 / Kubernetes integrations)
- "This visibility is critical if you don't have full APM or tracing coverage." (vendor, R: resolve-03 §4.1)
- Push model; "does not introduce any observable latency or load" (vendor). (R: resolve-03 §4.1)
- Setup starts by reading the Satellite cluster IP (`kubectl get service <your satellite name>`). (R: resolve-03 §4.2)
- Reference schema: `dnstap` has no `type`. `ignoreExternalIPs` (default `false`) skips external service entities. (R: resolve-01 §12.1)
- Honeycomb service-map import: Service Map toggle (default off); **Max Dependencies** default 10,000, range 1 to 64,000. (R: resolve-04 §1.1.6)
- Resolve's "prod-context" skill checks traffic, telemetry coverage, baseline error rates, recent deploys and open alerts before a risky change. (R: resolve-05 / integrations__codex.html.txt; R: resolve-02 §plugin skills)

#### A8.4 Baselines

Traversal:

- Behavioural baselines are per entity and recalculated continuously. (T: traversal-05 §2.1.2)
- "Living statistical models, not static thresholds." (T: traversal-08 §Introducing Production World Model)
- "Historical behavior and cross-system relationships separate real signals from noise automatically." (T: traversal-05 §3.1, "Learns baselines")
- Remediation checks against a baseline: "Confirm cart error rate returns to baseline in staging"; "Compare checkout conversion against its 7-day baseline." (T: traversal-05 §3.3.1, mockup)
- Investigation status text: "Compared cart-db connections to baseline." (T: traversal-05 §2.6 / surfaces__slack.html.txt)
- Baseline window, algorithm and thresholds are not stated. (T: traversal-05 §13.3 gaps)

Resolve:

- The Omni integration: "Omni continuously compares telemetry against a rolling baseline." Observations "group related anomalies across logs, metrics, and traces." (R: resolve-05 / marketplaces__amazon-cloudwatch-omni.html.txt)
- Honeycomb: **BubbleUp** compares a selection of events with the baseline. (R: resolve-04 §1.1.6)
- Known-acceptable behaviour is expressed by people in guidance files: "which services have known degraded-but-acceptable behavior." (R: resolve-05 §8.8 / customers__gametime.html.txt)
- Baseline and error-rate context is pulled into changes by the `prod-context` skill. (R: resolve-02 §plugin skills)
- Baseline algorithm and window are not stated. (R: resolve-05 §14 gaps)

#### A8.5 Tribal knowledge as a knowledge store

- Traversal PWM category 06: tribal knowledge is "learned from investigations, never written down," with a provenance trail ("Applied in 4 investigations since"; "Confirmed by"; "learned from INC-4821"). (T: traversal-05 §2.1.2)
- Resolve: "Resolve consumes the runbooks, internal tools, and tribal knowledge your team has already built." (R: resolve-05 §3.6 / product__custom-agents.html.txt)
- Resolve's graph "even tribal knowledge." (R: resolve-05 §6.3 / customers__global-nosql.html.txt)
- Resolve starter guidance: "team dictionary" (R: resolve-01 §10.5).

### A9. Infer applications and Satellite reference schema (Resolve)

#### A9.1 inferApplications (Kubernetes)

- `inferApplications` extracts application names from Kubernetes resources (Deployments, Pods, Services and others) so Resolve can create **Application** entities in its entity graph without manual configuration. (R: resolve-01 §11 / infer-applications.md)
- Configured on the Kubernetes integration in the Satellite YAML. (R: resolve-01 §11)

| Field | Meaning |
|---|---|
| `enabled` | `true` enables inference |
| `applicationNameJsonPaths` | Ordered JSON paths tried until one matches |

- JSON path syntax: standard paths (`$.metadata.labels.app`); bracket notation for special characters (`$.metadata.labels['app.kubernetes.io/name']`); `+` concatenation (`$.metadata.name + "/" + $.metadata.namespace`). (R: resolve-01 §11)
- Example order: try `app.kubernetes.io/name`, then `app`, then `metadata.name`. (R: resolve-01 §11)
- Open point: the example uses a different top-level shape (a named integration with `contextName` and `environment`). The page does not say whether the two shapes are interchangeable. (R: resolve-01 §11)

#### A9.2 Satellite reference schema (Resolve)

- Source: `reference-schema.md`, "the Resolve Satellite" integration configuration. Helm/YAML under `integrations:`. Each integration has `type`, `create`, `secretName` (a Kubernetes secret) and `connection`. (R: resolve-01 §12)
- Security recommendation: store tokens and credentials in a Kubernetes secret manager or a vault (AWS Secrets Manager, HashiCorp Vault) so they can be rotated without changing Helm charts. (R: resolve-01 §12)
- Integration keys, types and connection fields (R: resolve-01 §12.1 / reference-schema.md):

| Key | `type` | Connection fields |
|---|---|---|
| `alertManagerOnPrem` | `alertManager` | `labelFilters` (name, operation, values), `datasourceUid`, `multiTenantScopes`, `alertRulesApiHost`, `requestHeadersOverrides`, `url` |
| `awsOnPrem` | `aws` | `region` (enum), `accessKeyId`, `secretAccessKey`, `logGroupName` |
| `chronosphereOnPrem` | `chronosphere` | `url`, `alertScrapingFilters`, `dashboardAllowList` (slugs; all allowed if unset) |
| `datadogOnPrem` | `datadog` | `apiKey`, `appKey`, `site`, `serviceMapEnabled`, `attachServiceMapNodesToEnvironment`, `alertScrapingEnabled`, `alertFilters` (operation, tags, notificationPolicies), `redactionConfig` |
| `dnstap` | (no type) | `ignoreExternalIPs` (default false: skip external service entities) |
| `elasticsearchOnPrem` | `elasticsearch` | `url`, `indexAllowList` (all allowed if unset) |
| `gcp` | `gcp` | `resourceNames`, `projectId`, `workloadIdentityConfigJson` (Workload Identity Federation JSON as a string; not a raw secret file) |
| `grafanaOnPrem` | `grafana` | `alertScrapingEnabled`, `alertScrapingFilters`, `alertScrapingApi` (default `provisioning-api`), `includeDatasources` / `excludeDatasources` (not both), `datasourceOverrides`, `linksDomainOverride`, `requestHeadersOverrides`, `url`, `useGrafanaProxy` |
| `gitOnSatellite` | `git` | `remoteURLs` |
| `kubernetesOnPrem` | `kubernetes` | `namespaceIncludeList` (comma-separated; all if empty) |
| `lokiOnPrem` | `loki` | `datasourceUid`, `multiTenantScopes`, `alertRulesApiHost`, `requestHeadersOverrides`, `url` |
| `prometheusOnPrem` | `prometheus` | `alertRulesApiHost`, `serviceMapEnabled`, `serviceMapFilters`, `datasourceUid`, `multiTenantScopes`, `requestHeadersOverrides`, `url` |
| `scalyrOnPrem` | `scalyr` | `url`, `redactionConfig` |
| `splunkOnPrem` | `splunk` | `url`, `redactionConfig` |
| `sumologicOnPrem` | `sumologic` | `accessId`, `accessKey`, `url` (enum) |
| `tempoOnPrem` | `tempo` | `datasourceUid`, `multiTenantScopes`, `alertRulesApiHost`, `requestHeadersOverrides`, `url` |
| `toolCallOnPrem` | `toolCall` | `toolCallType` (enum), `requestConfig` (method enum, url, responseFormat enum, filters), `transformSchema` |

- Notable settings (R: resolve-01 §12.2):
  - Datadog `appKey` scopes required: `apm_service_catalog_read`, `apm_api_catalog_read`, `apm_pipelines_read`, `apm_read`, `dashboards_read`, `metrics_read`, `monitors_read`, `timeseries_query`, `logs_read_data`, `events_read`.
  - Datadog `site` is the domain only (for example `datadoghq.com`), not a URL.
  - Datadog `alertFilters.tags` and `notificationPolicies`: empty matches all; regex allowed.
  - Redaction (Datadog, Scalyr, Splunk): `redactionConfig.enabled` plus `targetJsonPaths`.
  - Grafana `alertScrapingApi` default `provisioning-api`.
  - `requestAdditionalHeaders` is deprecated across types; use `requestHeadersOverrides`.
  - `multiTenantScopes`: `requestHeaderKey` and `requestHeaderValues`.
  - GCP `projectId` is required with `workloadIdentityConfigJson`, or when `resourceNames` has no `projects/PROJECT_ID` entry. A folder or org entry covers all child projects with one IAM grant at that level.
  - Prometheus `serviceMapFilters` example: `client_service_namespace` = `default,demo`.
  - Kubernetes `namespaceIncludeList` example: `application,monitoring`.
- Field-level gaps: most enum values are shown as `<enum>`. `toolCallType`, `requestConfig.method`, `responseFormat` and `sumologic.url` are unspecified. (R: resolve-01 §12.2)
- Satellite memory requirement 8 GB; ECS default `Memory` 8192 MB. (R: resolve-03 §ECS / satellite-on-ecs.md)
- The schema's "OnPrem" suffix implies in-network operation; this is not stated. (R: resolve-01 §17.2)
- Full per-type schema is not in the resolve-03 folder. Alert webhook payloads and the Secret Management guide are not covered by any research file. (R: resolve-03 §Gaps)


### A10. Customisation and custom instructions

#### A10.1 Traversal instruction layers

Three layers (T: traversal-01 §5.1 / customization.md):

| Layer | Applies to | Set it in |
|---|---|---|
| **Personalization** | Every investigation you run, in Slack (channels and DMs) and the web app | Settings → Personalization, under **Instructions for Traversal** |
| **Channel custom instructions** | Every investigation in a Slack channel, from anyone, including auto-triggered ones | Settings → Channel management, under **Custom instructions** |
| **Worker custom instructions** | One Worker, or future Workers matching an auto-deploy rule | Workers → Edit Worker, or Auto-deploy settings |

- Precedence: in a Slack channel, personalisation and channel instructions both apply, and **channel instructions win on conflict**. In a DM or the web app, only personal instructions apply. (T: traversal-01 §5.1)
- **No layer can override Traversal's security guardrails or its evidence and citation rules.** (T: traversal-01 §5.1)
- Types of content (T: traversal-01 §5.2):

| Type | Example from source |
|---|---|
| Investigation steps | "Check the deploys dashboard and recent releases before anything else." |
| Known failure modes | "Latency spikes on checkout are usually the payments provider rate-limiting at peak. Check that first." |
| Runbooks and references | "For database incidents, follow our failover runbook: `<link>`." |
| Response format | "Lead with customer impact, then the root cause with evidence. Keep it to a few bullets." |
| Priorities | "Prioritize customer-facing services, and call out anything touching checkout." |

- Keep instructions specific and durable: standing preferences, not one-off requests. (T: traversal-01 §5.2)
- Worker instructions are the only layer that can shape **when** a Worker acts. They can say which alerts to ignore, which to investigate fresh each time, when to escalate and who to notify. They also cover where to look first, priorities and output format. (T: traversal-01 §5.3)
- Combination: personalisation and channel instructions shape investigations; Worker instructions shape the Worker's judgement about when to engage and what to say. (T: traversal-01 §5.4)
- Caveat: whether channel instructions can affect a Worker's timing is not stated. (T: traversal-01 §5.5, §11.1 C11)
- Worker instructions: set at deploy, from **Edit Worker**, or on an auto-deploy rule. **Maximum 5,000 characters.** (T: traversal-01 §3.6.5, §3.7.3)
- Worker example: "Check the deployment dashboard before investigating application code. Post major status changes in the main channel instead of a thread." (T: traversal-01 §3.6.5)
- Policy in plain English for Alert Workers, no regex or rules file. Example: "Only escalate Sev1 and Sev2 alerts. Ignore staging unless it affects a customer test. Always run a fresh investigation for payments-api, and tag the payments on-call when an alert affects checkout." (T: traversal-01 §3.5.4)
- Edit in chat: a user can state the change in chat (Slack, Teams or a web Worker) and the Worker updates its own instructions. Examples: prioritise or ignore alerts; have an Incident Worker tag the responsible team; point a Worker at the deployment dashboard first. (T: traversal-02 §Part 2 entry [43])
- Chat example on the site mockup: "@Traversal from now on, respond to every PR review posted here with a production risk check." Confirmation "Custom instruction saved." (T: traversal-05 §5.6.2)
- Standing vs later vs now: "standing behaviour uses custom instructions; later work uses a schedule; something wanted now uses a plain message." (T: traversal-01 §3.6.5)
- Channel instructions UI: the Channel management page lists every Slack channel Traversal is active in. Admins can toggle **Alert Intelligence** per channel and set custom instructions there. (T: traversal-02 §Part 2 entries [65], [70])
- Teams and channel-level instructions: not stated in the Teams page. (T: traversal-01 §9; Part C, C9)

#### A10.2 Resolve instruction surfaces

- **Resolve.md** (A2.1): always referenced in chats and investigations. (R: resolve-01 §10.5)
- **Escalation decision criteria** (A5.2): up to 40,000 characters; org admins for any team, team admins for their teams. (R: resolve-01 §3.7)
- **Runbook decision criteria** for Adaptive mode (A2.2). (R: resolve-01 §2.5)
- **Guidance files** ("structured operational knowledge that you load into Resolve AI about your specific environment"). Must cover which alerts are noise, which services have known degraded-but-acceptable behaviour, and which users and transactions matter to revenue. Vendor claim: "where a new human engineer might take months... Resolve AI gets there in days." (R: resolve-05 §8.8 / customers__gametime.html.txt; R: resolve-08 §B7 / gametime-customer-blog)
- **Incident channel controls** are per incident only. "Stop chiming in" or "only reply when mentioned" stops proactive replies; "stop posting updates" or "go quiet" leaves replies on mention only; "You can chime in again" undoes either. The change lasts for that incident. (R: resolve-01 §4.5)
- **Mute updates for everyone** on any proactive post stops all proactive posts in the channel; Resolve still replies when mentioned. (R: resolve-01 §4.5)
- **Steer** control redirects an investigation during a run. (R: resolve-01 §2.8)
- Resolve custom agents can carry a `Runbook` reference and a `Context` map. (R: resolve-05 §3.6)
- Traversal chat instruction changes apply to the Worker; Resolve in-channel steering applies to the one investigation. Persistence across investigations is stated for Traversal instructions and for Resolve.md and criteria, not for steer. (R: resolve-01 §2.8, §4.5; T: traversal-02 §Part 2 entry [43])

### A11. Knowledge Files API (Traversal)

Source: traversal-02-api-and-changelog.md, Part 1 "Area: Knowledge Files API", using `api__knowledge-files.md`, `api-reference__knowledge-files__*.md` and the OpenAPI document. Dated Aug 24, 2026 in the changelog (entry [48]).

#### A11.1 Scope and roots

- Base URL `https://api.traversal.com`; Single-tenant SaaS and BYOC use their dedicated deployment's API endpoint. Served under `/v1`. (T: traversal-02 §API overview)
- Manages customer-authored agent knowledge: runbooks, reference documents and agent skills. (T: traversal-02 §Knowledge Files)
- Roots:

| Root | Use |
|---|---|
| `user_generated/` | Runbooks, architecture notes, service catalogs, reference material |
| `skills/` | Agent skills. Each skill is a directory with a `SKILL.md` and optional supporting files |

- **The API does not expose Traversal-generated knowledge or agent memories.** (T: traversal-02 §Knowledge Files; changelog [48])
- Paths outside the two roots are invalid (`400`). (T: traversal-02 §Knowledge Files)
- Mapping from UI sections to API roots is not stated. (Part C, C20)

#### A11.2 Auth and roles

- Key types for the REST API: **Personal** (Settings → API keys), **Service account** (Settings → Account management → Service accounts, Admin only). MCP keys (Settings → MCP) work only with the MCP server. (T: traversal-02 §Authentication)
- Sessions and Knowledge Files accept personal and service-account keys (OpenAPI `bearerAuth`). (T: traversal-02 §Authentication)
- Header: `Authorization: Bearer $TRAVERSAL_API_KEY`. (T: traversal-02 §Authentication)
- **All Knowledge Files endpoints require `member` role or higher.** (T: traversal-02 §Knowledge Files, §Required roles)
- Keys are restricted to their authenticated organisation. (T: traversal-02 §Authentication)
- Auth errors: missing, invalid or revoked token → `401`; service-account key for a disabled or deleted account → `401`; insufficient role or permission → `403`. (T: traversal-02 §Authentication)

#### A11.3 Path rules

- Case-sensitive. `/` separators only. Relative, not absolute. No `.` or `..` segments. No control characters. (T: traversal-02 §Knowledge Files, Path rules)
- Maximum **900 UTF-8 bytes** total; **255 bytes** per segment. (T: traversal-02 §Knowledge Files; OpenAPI `KnowledgeFilePath`)
- In the URL the path is the `{file_path}` segment, for example `user_generated/runbooks/checkout.md`. (T: traversal-02 §Knowledge Files)

#### A11.4 Accepted formats and size

| Extensions | Accepted `Content-Type` |
|---|---|
| `.md`, `.markdown` | `text/markdown` |
| `.txt` | `text/plain` |
| `.csv` | `text/csv` |
| `.tsv` | `text/tab-separated-values`, `text/tsv` |
| `.json` | `application/json` |
| `.yaml`, `.yml` | `application/yaml`, `application/x-yaml`, `text/yaml` |
| `.pdf` | `application/pdf` |

- `application/octet-stream` is accepted; the stored type is inferred from the extension. (T: traversal-02 §Knowledge Files)
- The extension and `Content-Type` must describe the same format. A mismatch gives `415`. (T: traversal-02 §Knowledge Files)
- Maximum request body **10 MiB (10,485,760 bytes)**. Over the limit gives `413`. (T: traversal-02 §Knowledge Files)
- A non-identity `Content-Encoding` (for example `gzip`) gives `415`. (T: traversal-02 §Knowledge Files)
- `.docx` is not in this list. (Part C, C10)

#### A11.5 Endpoints

| # | Method and path | operationId | Purpose | Success | Other responses |
|---|---|---|---|---|---|
| 1 | `GET /v1/knowledge/files` | `listKnowledgeFiles` | List files under `user_generated/` and `skills/`, ordered by path | `200` `KnowledgeFileList` | `400`, `401`, `403`, `405`, `500`, `503` |
| 2 | `GET /v1/knowledge/files/{file_path}` | `getKnowledgeFile` | Metadata for one file | `200` `KnowledgeFile` | `400`, `401`, `403`, `404`, `405`, `500`, `503` |
| 3 | `PUT /v1/knowledge/files/{file_path}` | `upsertKnowledgeFile` | Create or replace; body is raw bytes, not JSON or multipart | `201` created or `200` replaced | `400`, `401`, `403`, `404`, `405`, `409`, `412`, `413`, `415`, `500`, `503` |
| 4 | `DELETE /v1/knowledge/files/{file_path}` | `deleteKnowledgeFile` | Delete a file | `204` | `400`, `401`, `403`, `404`, `405`, `409`, `412`, `500`, `503` |
| 5 | `GET /v1/knowledge/files/{file_path}/content` | `downloadKnowledgeFile` | Stream original bytes | `200` bytes or `304` | `400`, `401`, `403`, `404`, `405`, `409`, `500`, `503` |

**Endpoint 1 — list.** Query parameters: `prefix` (string; must be `user_generated`, `skills`, or a path under one of them, for example `skills/checkout-triage`); `page` (integer, default 1, minimum 1); `limit` (integer, default 50, minimum 1, maximum 100). (T: traversal-02 §Knowledge Files, Endpoint 1)

**Endpoint 2 — metadata.** Returns `KnowledgeFile`. (T: traversal-02 §Knowledge Files, Endpoint 2)

**Endpoint 3 — create or replace.** Without a conditional header, `PUT` creates a missing file or fully replaces an existing one. (T: traversal-02 §Knowledge Files, Endpoint 3)

| Header | Required | Value | Effect |
|---|---|---|---|
| `If-None-Match` | no | `*` | Create only if the path does not exist. If it exists or is created concurrently, `412`. |
| `If-Match` | no | Strong ETag from current metadata, or `*` | Replace only if the ETag still matches. `412` if stale. `*` requires the path to exist. |
| `Content-Type` | yes | One of the formats above, or `application/octet-stream` | Must match the extension. |

- `201` returns `KnowledgeFileUpsert` with `ETag` and `Location` headers (`Location` is the URL of the metadata resource). `200` returns the body with `ETag`. (T: traversal-02 §Knowledge Files, Endpoint 3)
- `409`: concurrent change still conflicting after one retry. `412`: stale `If-Match` or failed `If-None-Match`. (T: traversal-02 §Knowledge Files)
- The spec lists `404` for `PUT` with no explanation. (T: traversal-02 §Contradictions 8)
- Example success response: `path`, `content_type` `text/markdown`, `size_bytes` 2841, `sha256`, `etag`, `created_at`, `updated_at`, `created: true`. (T: traversal-02 §Knowledge Files)

**Endpoint 4 — delete.** Success `204 No Content`. Missing or hidden path `404`. Optional `If-Match` with the current ETag deletes only that version; stale gives `412`. An unconditional delete retries one concurrent race, then returns `409` if another request still wins. (T: traversal-02 §Knowledge Files, Endpoint 4)

**Endpoint 5 — download.** Streams the original bytes. Optional `If-None-Match` with a previous ETag; a current match returns `304 Not Modified` with no body. `200` headers: `Content-Disposition` (RFC 6266 attachment filename), `Content-Length`, `ETag`, `Cache-Control: private, no-cache, must-revalidate`, `X-Content-Type-Options: nosniff`. `304` headers: `ETag`, `Cache-Control`. The spec lists `409` for download with no explanation. (T: traversal-02 §Knowledge Files, Endpoint 5)

#### A11.6 Schemas

- **`KnowledgeFile`** (required: `path`, `content_type`, `size_bytes`, `sha256`, `etag`, `created_at`, `updated_at`):

| Field | Type | Notes |
|---|---|---|
| `path` | string | POSIX path under `user_generated/` or `skills/`. Example `user_generated/runbooks/checkout.md`. |
| `content_type` | string | Stored media type. Example `text/markdown`. |
| `size_bytes` | integer, minimum 0 | Bytes. |
| `sha256` | string | Hex SHA-256. Pattern `^[0-9a-f]{64}$`. |
| `etag` | string | Opaque version token for conditional requests. |
| `created_at`, `updated_at` | string, `date-time` | |

- **`KnowledgeFileUpsert`** = `KnowledgeFile` plus required `created` (boolean; `true` when the request created a new path).
- **`KnowledgeFileList`** (required: `files`, `count`, `total`): `files` (array), `count` (this page), `total` (all matching), `prev` and `next` (integer or null). (T: traversal-02 §Knowledge Files, Schemas)

#### A11.7 ETag and conditional-write rules

- Create only if unused: `If-None-Match: *`.
- Replace only the version you read: GET metadata, keep `etag`, send it in `If-Match`.
- `If-Match: *` replaces only if the path already exists.
- Delete only the version you read: send `If-Match` with the ETag.
- Download caching: send the previous ETag in `If-None-Match`; replace the local copy only on `200`.
- The two example ETags in the sources differ in length (spec example 32 hex characters; docs example 64). Both are examples only. (T: traversal-02 §Knowledge Files, ETag rules)

#### A11.8 Agent skills over the API

- A skill is a directory under `skills/` containing `SKILL.md` and optional supporting files. (T: traversal-02 §Knowledge Files, Agent skills)
- `SKILL.md` starts with YAML frontmatter with a unique `name` and a `description`, then instructions. (T: traversal-02 §Knowledge Files)
- Upload `SKILL.md` first (`If-None-Match: *`). Upload supporting files to the same directory with separate requests. (T: traversal-02 §Knowledge Files)
- Validation on upload: invalid frontmatter or a duplicate skill `name` gives `400` (`invalid_argument`). A name already taken gives `409` (`conflict`). (T: traversal-02 §Knowledge Files)
- Worked example: `name: checkout-triage`, `description: Investigate failures and latency in the checkout service.`; the body references `references/services.md`. (T: traversal-02 §Knowledge Files)

#### A11.9 Error mapping (knowledge-specific)

| HTTP | Error code | Condition |
|---|---|---|
| 400 | `invalid_argument` | Invalid path; outside the two roots; invalid `SKILL.md` frontmatter; duplicate skill name |
| 404 | `not_found` | Path does not exist or is hidden |
| 409 | `conflict` | Concurrent write or delete still conflicts after one retry; skill name already taken; stored metadata inconsistent |
| 412 | `precondition_failed` | Stale `If-Match`; file moved; `If-Match` sent for a missing path; `If-None-Match` create-only check failed |
| 413 | `payload_too_large` | Body over 10 MiB |
| 415 | `unsupported_media_type` | Unsupported or mismatched extension or `Content-Type`; unsupported `Content-Encoding` such as `gzip` |

- Global error envelope: `{"error": {"code", "message", "retry_after"}}`. The `error.code` enum is `conflict`, `internal`, `invalid_argument`, `not_found`, `payload_too_large`, `permission_denied`, `precondition_failed`, `resource_exhausted`, `unauthenticated`, `unavailable`, `unsupported_media_type`. `405` uses `invalid_argument` per the spec. (T: traversal-02 §API overview)
- Response headers on `401`: `WWW-Authenticate: Bearer`; on `405`: `Allow`. (T: traversal-02 §API overview)

#### A11.10 Related API facts used by the knowledge flow

- Sessions API (investigations that read these files): a session is created with `input`, `idempotency_key` (max 128), optional `title` (max 256), `time` and `thinking_mode`. (T: traversal-02 §Sessions API)
- The Knowledge Files API is a write path for team-authored knowledge only; Wiki and memories are read through the product and MCP tools (`list_knowledge`, `read_knowledge`). (T: traversal-01 §10.5; T: traversal-02 §Knowledge Files)
- Resolve equivalent: the Resolve REST API and MCP server expose "skills" and the public API for custom agents (April 2026 public API; May 2026 MCP beta). A Resolve knowledge-file CRUD endpoint is not described in the research files. (R: resolve-05 §3.6 / custom-agents; Gap)

### A12. Roles, access and governance of knowledge

| Action | Resolve | Traversal |
|---|---|---|
| View team knowledge | Team Admin and Team Member (R: resolve-01 §10.3) | Org member or higher (T: traversal-01 §6.7) |
| Edit team content and config | Team Admin only (R: resolve-01 §10.3) | Org member or higher for team-written content (T: traversal-01 §6.7) |
| Manage members | Team Admin (R: resolve-01 §10.3) | Not stated in Knowledge Bank section |
| Approve memory | n/a (no memory approval flow); criteria proposals need the criteria-edit role (R: resolve-01 §3.8) | Org member or higher; admin not required (T: traversal-01 §6.7) |
| Read-only and setup-only users | n/a | Cannot use Knowledge Bank (T: traversal-01 §6.7, roles page not in folder) |
| Admin-only knowledge operations | Org admins edit any team's criteria (R: resolve-01 §3.7) | Event logs `/v0/event-logs` admin-only (T: traversal-02 §Event logs) |
| Data isolation | Customer data siloed; learning signals generalised and stripped before reuse (R: resolve-02 §3.3) | Knowledge stays in the organisation; Knowledge Files API is scoped to the authenticated organisation (T: traversal-02 §Authentication) |

- Resolve: external-doc sources are configured per team; an edit in Resolve is overwritten by the next sync. (R: resolve-01 §10.10)
- Resolve: an approver can also run a write as their own account on GitHub, and the approver's permissions limit what runs. This governs writes, not knowledge. (R: resolve-02 §Runs as / approver; R: resolve-03 §GitHub)
- Traversal: Read-only members cannot run investigations, including from Slack or Teams (changelog [4]). Whether Read-only satisfies the API's `member` requirement is an inference the sources do not settle. (T: traversal-02 §Part 2 entry [4], Contradictions 5)
- Traversal Knowledge Files API: `member` role or higher; service-account keys permitted; personal keys permitted. (T: traversal-02 §Knowledge Files)

### A13. Retrieval, search and use in investigations

- Resolve retrieval: **Docs** are retrieved by relevance. **Alert runbooks** linked to an alert rule are used in full whenever that alert fires; unlinked runbooks are retrieved by relevance. Org and team knowledge are searched together, with team guidance ranked higher on a closer match. (R: resolve-01 §10.1, §10.4, §10.6, §10.8)
- Resolve external docs: an import scope should be a specific directory or page tree; broad filters dilute retrieval. (R: resolve-01 §10.10)
- Resolve evidence: the evidence trail records "every query and data point used"; hovering a claim shows its citation, and opening it shows the underlying metrics or logs. Whether knowledge items appear in that trail is not stated. (R: resolve-01 §2.8 / resolve-overview.md)
- Traversal Knowledge Bank search: matches **file names, folder paths and Traversal's one-line summary** of each file. **Does not match the full text of documents.** Results are grouped by section; the query is in the URL, so searches can be linked. (T: traversal-01 §6.8)
- Traversal evidence panel mockup: evidence types Metric, Logs, Trace, Deploys, Doc, Event, Runbook. (T: traversal-05 §3.2 / investigation mockup)
- Traversal uses the Knowledge Bank in investigations and Workers. Running investigations keep the version they started with. (T: traversal-01 §6.2, §6.9)
- Traversal: "Traversal investigates without Knowledge Bank setup. What is added refines it." Runbooks are not required. (T: traversal-01 §6.10)
- Traversal: most useful things to add first: "something that changes response often, for example a runbook followed often, an alert everyone knows to ignore, or a service whose downtime is a business emergency." (T: traversal-01 §6.10)
- Traversal: a skill is used "when the situation calls for it." (T: traversal-01 §6.4)

### A14. Timing of effect

| Item | Resolve | Traversal |
|---|---|---|
| Team knowledge edits | Escalation criteria apply on the next page; timing for other team knowledge is not stated (R: resolve-01 §3.7) | n/a |
| Skills | Immediately available to investigations, chats and slash commands after add (R: resolve-01 §9.4) | Next investigation, right away on save (T: traversal-01 §6.9) |
| Uploaded docs | n/a | New investigations once they finish publishing (T: traversal-01 §6.9) |
| Approved memories | n/a | New investigations once they finish publishing (T: traversal-01 §6.9) |
| External-source sync | Recurring schedule plus manual sync; latest version fetched at investigation time for import (R: resolve-01 §10.10) | n/a |
| Wiki comments | n/a | Visible immediately; folded into understanding on next refresh (T: traversal-01 §6.9) |
| Wiki regeneration | n/a | Regenerated as systems change; frequency not stated (T: traversal-01 §6.3) |
| Investigations already running | Continue on prior content | Keep the version they started with (T: traversal-01 §6.9) |
| Custom instructions | Resolve.md and criteria: next investigation or page (R: resolve-01 §3.7) | Standing instructions apply to every investigation in scope (T: traversal-01 §5.1) |

### A15. Limits and sizes

| Limit | Resolve | Traversal |
|---|---|---|
| Resolve.md | About 10,000 characters (advisory; no hard cap) (R: resolve-01 §10.4) | n/a |
| Escalation criteria | 40,000 characters (R: resolve-01 §3.7) | n/a |
| Worker or Worker-instruction text | n/a | 5,000 characters (T: traversal-01 §3.6.5) |
| Skill description | 1024 characters (R: resolve-01 §9.3) | "One-line" (length not stated) |
| Skill file | Body size not stated (R: resolve-01 §17.2) | 10 MB per Markdown file (T: traversal-01 §6.4) |
| Uploaded doc formats | Not stated | Markdown, text, CSV, TSV, JSON, YAML, PDF (T: traversal-01 §6.5) |
| Knowledge file body (API) | n/a | 10 MiB (T: traversal-02 §Knowledge Files) |
| Knowledge path (API) | n/a | 900 bytes total; 255 bytes per segment (T: traversal-02 §Knowledge Files) |
| List page size (API) | n/a | Default 50; maximum 100 (T: traversal-02 §Knowledge Files) |
| External sync interval | "Recurring", not specified (R: resolve-01 §13.5) | n/a |
| Knowledge document size | Not stated (R: resolve-01 §13.5) | Not stated (T: traversal-01 §11.2) |
| Number of skills, docs, memories | Not stated | Not stated |
| Wiki version history | n/a | Summary of latest regeneration only (T: traversal-01 §6.3) |
| Retention of learned knowledge | Not stated; raw telemetry not retained, summaries "may be cached" (R: resolve-02 §3.3) | Not stated for memories or Wiki; Slack retention defers to the privacy policy (T: traversal-01 §8.11) |


---

## Part B — Side-by-side comparison table

| # | Feature | Resolve | Traversal | Gap or note |
|---|---|---|---|---|
| B1 | Team and org knowledge tiers | Two tiers for every type; team wins on conflict (R: §10.1) | Org-wide sections; team-written content shared org-wide, no team tier described (T: §6.5, §6.7) | Traversal has no team tier in the sources |
| B2 | Resolve.md / operating context | Markdown, about 10,000 characters advisory, always referenced (R: §10.4–10.5) | Personalisation and channel instructions, 5,000 characters for Worker instructions (T: §5.1, §3.6.5) | Different shapes: a single system description versus layered instructions |
| B3 | Runbooks | Linked to an alert rule: full content used on fire; unlinked: by relevance (R: §10.6) | Uploaded docs or a custom instruction; no alert link described (T: §6.5, §5.2) | Alert-to-runbook binding is Resolve-only |
| B4 | Dashboard guidance | Auto-generated per dashboard, editable; Datadog, Grafana, New Relic (R: §10.7) | Not a documented type (T: gap) | Resolve-only |
| B5 | Docs | Retrieved by relevance (R: §10.8) | Uploaded docs, shared org-wide, Publishing state (T: §6.5) | Both relevance-based; Traversal has no relevance-tier split |
| B6 | Auto-generated knowledge | Dashboard guidance and Resolve.md drafts; knowledge graph auto-built (R: §10.7, §10.5; R: resolve-08 §B7) | Wiki regenerated from integrations, view-only, summary-only history (T: §6.3) | Traversal reports per-pass added, updated and removed counts (T: §6.3) |
| B7 | Auto-generated knowledge editing | Dashboard guidance and runbooks are editable (R: §10.7) | Wiki is view-only; comment then folded in on refresh (T: §6.3) | Traversal edits go through comments only |
| B8 | External source import | GitHub and Confluence sync, per team, reconcile, one-way (R: §10.10) | No external sync described; GitHub and GitLab read into the Wiki (T: §6.3) | Resolve-only |
| B9 | Skill format | SKILL.md, `name` 1–64 chars, `description` 1024 chars (R: §9.3) | SKILL.md, Markdown up to 10 MB (T: §6.4; T: traversal-02) | Traversal also accepts uploads of any name, saved as SKILL.md |
| B10 | Skill bundles | SKILL.md body only; supporting files not loaded (R: §9.3) | Supporting files uploaded via API into the skill directory (T: traversal-02) | Traversal UI bundling not stated |
| B11 | Skill invocation | Description match; slash command; progressive disclosure (R: §9.2, §9.5) | Description match; + Add skills; Tab (T: §6.4) | Both show the skill on the output |
| B12 | Skill creation | Template, GitHub import, in-app editor, create-skill plugin (R: §9.4) | Add skill: upload or create new; API upload (T: §6.4) | Resolve has templates and Git import |
| B13 | Skill usage stats | Heatmap (described) (R: §9.6) | "Last used" column (T: traversal-05 §2.5.4) | Neither has a spec for the metric |
| B14 | Memory | Hivemind and agent memory; no per-item approval described (see A4.1; R: resolve-09 §3.2) | Memories proposed, approved or rejected; review card in Slack (T: §6.6) | Traversal has explicit per-item approval; Resolve does not |
| B15 | Memory approval | Criteria proposals approved by criteria-edit role (R: §3.8); knowledge diffs reviewed (R: resolve-07) | Approve, Reject, Download; a person decides every proposal (T: §6.6) | Traversal is the only one with a per-memory queue |
| B16 | Feedback on investigations | Thumbs up or down, with Analytics > Feedback (R: §2.8) | Slack feedback option; emoji reactions (T: §8.6, §8.10) | Resolve has an analytics view; Traversal's is not described |
| B17 | Feedback on escalation decisions | Right call / Wrong call; Looks right / Needs work; Should Resolve have paged a human? (R: §3.8) | Not applicable | Resolve-only |
| B18 | Criteria or policy change | Free text, 40,000 characters, revisions, restore (R: §3.7) | Standing and channel instructions; Actions policy per action (T: §5, §4.3) | Different objects |
| B19 | Criteria change proposal | Slack proposal with Approve, Adjust, Reject (R: §3.8) | Edit custom instructions from chat (T: changelog [43]) | Resolve requires a role; Traversal's chat edit is not described as approved |
| B20 | Tuning loop | Five-step tuning accuracy loop with Reinvestigate (R: §15) | Corrections and memories; no tuning loop described (T: gap) | Resolve-only as a documented procedure |
| B21 | Learning from incidents | Issues; postmortem skills; reviewable knowledge diffs (R: §7.2, §4.4; R: resolve-07) | Self-assessment; Alert Intelligence reuse; memories (see A6.2) | Both documented; mechanisms differ |
| B22 | Self-play or autoresearch | SRE-1 trained with RL in simulated environments; reflective learning (R: resolve-05 §6.2–6.3) | Self-play claim (vendor); Autoresearch 72% after seven hours (T: traversal-09 §13.2) | Both vendor claims; neither gives method |
| B23 | Eval gate on learned changes | Every agent change gated; calibrated scorer; customer feedback to eval cases (R: resolve-09 §12.10) | Eval-driven research; benchmark numbers (T: traversal-09 §13.3) | Resolve publishes the gate rule |
| B24 | Dependency model | DNS Tap; Honeycomb service map; Backstage; Live Production Graph (R: §8.3, §8.2) | Live dependencies mined from telemetry and code (T: §8.1) | Different sources and data exposure |
| B25 | Entity model | Application entities via inferApplications; knowledge graph with applications, pods, ingress and owners (R: §9.1, §8.2) | Topology of apps, services, infra, APIs; six content categories (T: §8.1) | Similar scope |
| B26 | Baselines | Rolling baseline (Omni); BubbleUp vs baseline; guidance on acceptable degradation (R: §8.4) | Per-entity baselines recalculated continuously, with expected range (T: §8.4) | Traversal states its baseline model; Resolve does not |
| B27 | Tribal knowledge | Team knowledge; guidance files; tribal knowledge into the graph (R: §A8.5; R: resolve-05 §6.3) | PWM category 06 with applied-in-N-investigations provenance (T: §8.1) | Traversal exposes provenance |
| B28 | Customisation | Resolve.md, criteria, runbooks, steer (R: §A10.2) | Three instruction layers with precedence and guardrail rule (T: §A10.1) | Traversal has explicit precedence |
| B29 | API for knowledge files | Not described in research files (R: gap) | Knowledge Files API, `/v1/knowledge/files` (T: §A11) | Traversal-only |
| B30 | Access to edit | Team Admin; team member read-only (R: §10.3) | Org member or higher; read-only and setup-only excluded (T: §6.7) | Traversal allows broader contribution |
| B31 | Retrieval | Relevance; full runbook when linked; team priority (R: §10.1) | Name, path and one-line summary only; no full-text search (T: §6.8) | Traversal search is shallower |
| B32 | Timing of effect | Criteria on next page; skills immediately (R: §3.7, §9.4) | Skills on next investigation; docs and memories after publishing (T: §6.9) | Traversal has a publishing state |
| B33 | Infer applications | inferApplications from Kubernetes (R: §11) | Not described (gap) | Resolve-only |
| B34 | Reference schema | Satellite integration types with connection fields (R: §12) | No equivalent in the sources | Resolve-only |
| B35 | Knowledge history | Criteria revisions with History and Restore (R: §3.7); Git-synced knowledge | Wiki: latest pass only, no version view (T: §6.3) | Resolve has revision history for criteria only |
| B36 | Knowledge data retention | Not stated for learned knowledge (R: resolve-02 §3.3) | Not stated for memories or Wiki (T: gap) | Open for both |

---

## Part C — Contradictions and unknowns

### C.1 Contradictions

| ID | Topic | Side 1 | Side 2 | Sources |
|---|---|---|---|---|
| C1 | Hivemind persistence | Hivemind "stores learnings" that persist across agents | Security page: "We don't store or persist your raw data." Scope of what is persisted is not described | R: resolve-06 §1.2.2 / product__overview.html.txt; security.html.txt |
| C2 | Feedback becomes memory? | Thumbs feedback "is **not automatically converted into long-term memory**"; quality review only | Thumbs "feeds future investigations"; corrections "become reusable knowledge" | R: resolve-02 §11.1 Feedback; R: resolve-01 §10.12 (D5xH-team-knowledge.md); R: resolve-05 §3.1.1 FAQ |
| C3 | Hivemind across customers | "a shared brain across thousands of SRE agents, so no investigation starts from zero" | "Customer isolated: data stays scoped to your org"; "Data isolated to your organization." Whether Hivemind knowledge is pooled across customers is not stated | R: resolve-05 §13 item 19 |
| C4 | Training on customer data | 2024 post: "We never train any model on customer data." Feedback and learning: "learns from every interaction" | 2026 posts: SRE-1 trained with RL in environments and "our own production." Site: "No external training: your data is not used to train models for others." Whether SRE-1 or the planner used customer data is not stated. Traversal: customer data "never shared with or used to train models for anyone else," and post-trained models "serve only that customer" | R: resolve-08 §B20 item 1; R: resolve-05 §12; T: traversal-09 §13.2–13.3 |
| C5 | Setup effort | "Without any upfront training or user input" (auto-build) | Guidance files "must be loaded" and take "days" to tune (customer story) | R: resolve-08 §B20 item 2; R: resolve-05 §8.8 |
| C6 | "No runbooks needed" framing | Traversal: "Traversal maps entities, dependencies, and baselines the moment it connects. No manual configuration or runbooks required." Knowledge Bank 2.0 is optional | Resolve's recommended setup order starts with Resolve.md and attaches runbooks for the highest-volume alerts (R: §10.11), and Adaptive mode is shaped by runbook criteria (R: §2.5). The two sources do not reconcile how much setup each needs | T: traversal-05 §2.1.3, §2.5.1; R: resolve-01 §2.5, §10.11 |
| C7 | Resolve import rule for runbooks | "Other `.md` files import as Runbook artifacts. There is no separate Doc type on import." | Runbook versus Doc is decided by linkage; unlinked runbooks retrieved by relevance "like Docs" | R: resolve-01 §10.10 vs §10.6 |
| C8 | Honeycomb as a Traversal knowledge source | Knowledge Bank lists Honeycomb as a logs and traces source for the Wiki | Honeycomb is not in the Traversal integrations list | T: traversal-01 §1.2.3, §6.3 (traversal-01 §11.1 C2) |
| C9 | Teams parity for memories and feedback | Slack output includes a feedback option and a memory proposal card | Teams output list omits both. Teams trigger admin-only restriction is not stated (Slack says admin-only). Channel instructions for Teams not stated | T: traversal-01 §8.6, §9.5, §9.3 (traversal-01 §11.1 C7, C9) |
| C10 | Accepted uploaded-doc formats | Accepted: Markdown, text, CSV, TSV, JSON, YAML, PDF | UI mockup sample includes `q3-incident-postmortems.docx` in Uploaded docs. Confirmed in the raw page `platform__knowledge-bank.html.txt` | T: traversal-01 §6.5, traversal-02 Knowledge Files formats vs T: traversal-05 §2.5.5 |
| C11 | Channel instructions and Worker timing | Channel instructions apply to "every investigation in a Slack channel", including auto-triggered ones | Worker instructions are "the only layer that can shape **when** a Worker acts". Whether channel instructions affect Worker timing is not stated | T: traversal-01 §5.5, §11.1 C11 |
| C12 | Knowledge Bank location | Original post: "the Settings section of your Traversal workspace" | 2.0 post: location not stated | T: traversal-08 §Knowledge Bank 2.0 |
| C13 | Skill size unit | UI: "Markdown, up to 10 MB each" | API: 10 MiB (10,485,760 bytes) request body. Units differ (MB versus MiB); whether the same cap applies to the stored skill is not stated | T: traversal-01 §6.4; T: traversal-02 §Knowledge Files |
| C14 | Knowledge Bank tab names | 24 Aug 2026: Skills, Uploaded documentation, Memories, Auto-created | 15 Sep 2026: Traversal Wiki, Memories, Uploaded docs, Skills. The changelog does not say Auto-created became Traversal Wiki | T: traversal-02 §Part 2 entries [39], [49] |
| C15 | Autoresearch 72% | Autoresearch: "accuracy climbed to 72%" after seven hours | The same page gives 72% for Traversal's default mode on a 32-incident benchmark. The two metrics and baselines are not stated to match | T: traversal-09 §13.2–13.3 |
| C16 | Self-play versus Autoresearch | Introduction: learns "through self-play and passive observation" | Nov 2026 post: Autoresearch "continuously experiments across live production workloads." The relationship between the two, and whether self-play is a mechanism, is not stated | T: traversal-01 §0.1; T: traversal-09 §13.2 |
| C17 | Skill bundle import | Skills page: bundled scripts, references and assets "not executed or fetched yet" | Knowledge-setup guide: other files in a `SKILL.md` folder are "treated as part of that skill's bundle and skipped." Both agree content is not used; only the second describes import | R: resolve-01 §17.1 S1 |
| C18 | Resolve escalation criteria versus Resolve.md size | Resolve.md about 10,000 characters (advisory guidance; no hard cap stated) | Escalation criteria up to 40,000 characters (stated limit). Two different limits on two different objects; the sources do not say why they differ | R: resolve-01 §10.4, §13.5, §17.2 |
| C19 | Team-tier of skills | D5xH guide: skills at an "individual" tier | Team-knowledge page: skills at org and team levels | R: resolve-01 §17.1 T1 |
| C20 | Knowledge Files API and UI mapping | Knowledge Files API roots: `user_generated/` and `skills/` | UI sections: Traversal Wiki, Memories, Uploaded docs, Skills. The mapping (for example Uploaded docs to `user_generated/`) is not stated | T: traversal-02 §Knowledge Files; T: traversal-01 §6.2 |
| C21 | Human-in-the-loop model | Labs post (Apr 2026): "Human-on-the-Loop" as the aim | Nov 2026 post: "Resolve goes on the critical path" and "fixes and verifies where policy permits." Policy model not described | R: resolve-08 §B20 item 3, item 8 |

### C.2 Checked and consistent (do not re-check)

- Accepted formats for Traversal uploads match across the product page and the Knowledge Files API table, except the `.docx` sample in the UI mockup (C10).
- Traversal Wiki is view-only with comments in every source that describes it.
- Traversal memories require a person to approve every proposal; "Traversal doesn't apply one itself" is consistent across the product docs, changelog and Slack descriptions.
- Traversal Knowledge Files API: `member` role or higher for all endpoints, consistent across the API overview and the Knowledge Files page.
- Resolve skill description limit (1024 characters) is stated the same way in the skills page and the knowledge-setup guide (R: resolve-01 §9.3, §10.4).
- Resolve Live Production Graph and Hivemind are named the same way across the Enterprise, Omni and Incidents pages: as platform components, with no storage detail (R: resolve-05 §4.2).

### C.3 Unknowns (the sources are silent)

- **Resolve**: how Hivemind and the Live Production Graph store and query data (R: resolve-05 §4.2).
- **Resolve**: how the "team's past engagement" weights an Adaptive decision (R: resolve-01 §17.2).
- **Resolve**: whether a Reinvestigate creates a new billable investigation (R: resolve-01 §17.2).
- **Resolve**: the sync interval for external docs (R: resolve-01 §13.5).
- **Resolve**: the size limit for knowledge documents and skill bodies; count limits for skills, docs and tasks (R: resolve-01 §13.5).
- **Resolve**: the roles that can approve memory-like knowledge beyond criteria (no such flow described).
- **Resolve**: the skill heatmap specification and the skill invocation log format (R: resolve-01 §17.2).
- **Resolve**: how an infer-applications example with a different top-level shape (`contextName`, `environment`) maps to the documented shape (R: resolve-01 §11).
- **Resolve**: whether the Satellite's "OnPrem" suffix means in-network operation (R: resolve-01 §17.2).
- **Resolve**: what a Resolve knowledge-file API would look like, if any (R: resolve-05 §3.6; no research file covers it).
- **Resolve**: the baseline algorithm and window (R: resolve-05 §14).
- **Resolve**: retention of learned knowledge (R: resolve-02 §3.3).
- **Traversal**: how self-play and passive observation work (T: traversal-01 §0.1).
- **Traversal**: what the Autoresearch loop optimises, how it is evaluated and whether customers can opt out (T: traversal-09 §13.2).
- **Traversal**: default values for Worker and per-member limits and the ceiling (T: traversal-01 §11.2).
- **Traversal**: how the Wiki regeneration is scheduled and how long a pass takes (T: traversal-01 §6.3).
- **Traversal**: whether URL-added docs are re-fetched, and whether an uploaded doc can be re-synced (T: traversal-05 §2.5.5).
- **Traversal**: whether Knowledge Files API uploads show a Publishing state before they are used (T: traversal-02 §Knowledge Files).
- **Traversal**: whether a memory can be approved through the API. The API does not expose memories, so presumably not (T: traversal-02 §Knowledge Files).
- **Traversal**: the data retention for memories and the Wiki (T: traversal-01 §8.11).
- **Traversal**: whether Read-only members satisfy the API's `member` requirement (T: traversal-02 §Contradictions 5).
- **Traversal**: whether Teams has memory approval or feedback (T: traversal-01 §9.5, C9).
- **Traversal**: the number and scope of PWM entities per customer (vendor claims only) (T: traversal-05 §2.1.1).
- **Both**: whether customer feedback or corrections are used to train models, and how (R: resolve-08 §B20; T: traversal-09 §13.3).


---

## Part D — Functional requirements

Each requirement is atomic and testable. Tag: `[R]` Resolve has it, `[T]` Traversal has it, `[R,T]` both.

### D.1 Knowledge stores and tiers

REQ-KNW-001: Provide an org tier and a team tier for every knowledge type, and let team content take priority when both match a query. [R]
REQ-KNW-002: Let team admins create, edit and manage members of a team's knowledge; team members see the content but cannot change it. [R]
REQ-KNW-003: Provide a team-level and org-level Resolve.md that is included in every chat and every investigation. [R]
REQ-KNW-004: Link an alert runbook to an alert rule so that its full content is used whenever that alert fires. [R]
REQ-KNW-005: Retrieve unlinked runbooks and docs by relevance rather than as full content. [R]
REQ-KNW-006: Generate dashboard guidance automatically when a dashboard is added to a team, and let the team edit it. [R]
REQ-KNW-007: Read dashboards from Datadog, Grafana and New Relic for dashboard guidance. [R]
REQ-KNW-008: Provide a knowledge bank with four sections: Wiki, Memories, Uploaded docs and Skills. [T]
REQ-KNW-009: Generate the Wiki from connected integrations with no authoring step. [T]
REQ-KNW-010: Make the Wiki read-only for people, and accept comments that the next refresh folds into the page. [T]
REQ-KNW-011: Record each Wiki regeneration as a versioned commit and show added, updated and removed page counts for the pass. [T]
REQ-KNW-012: Show only the summary of the most recent Wiki regeneration, with no access to earlier versions. [T]
REQ-KNW-013: Accept uploaded docs in Markdown, text, CSV, TSV, JSON, YAML and PDF. [T]
REQ-KNW-014: Read PDF uploads during investigations, including diagrams and screenshots inside them. [T]
REQ-KNW-015: Show an uploaded doc or approved memory as "Publishing" until new investigations can use it. [T]
REQ-KNW-016: Show a Source column on uploaded docs that names who added each file. [T]
REQ-KNW-017: Let every member with the Org member role or higher browse and edit team-written knowledge. [T]
REQ-KNW-018: Exclude read-only members and setup-only users from the knowledge bank. [T]
REQ-KNW-019: Search knowledge by file name, folder path and one-line summary, and do not match full document text. [T]
REQ-KNW-020: Put the knowledge search query in the URL so that a search can be shared as a link. [T]
REQ-KNW-021: Keep the knowledge bank's auto-created content visibly separate from team content, with an Auto-created marker. [T]

### D.2 External sources and import

REQ-KNW-022: Import runbooks, docs and skills from a GitHub directory scoped to a team. [R]
REQ-KNW-023: Import runbooks, docs and skills from Confluence through an already connected Atlassian integration. [R]
REQ-KNW-024: Refuse to add an external source until its underlying integration is connected. [R]
REQ-KNW-025: Run an initial sync when an external source is added, then a recurring sync, with a manual sync action. [R]
REQ-KNW-026: Show sync status and last successful refresh for each external source, and show failed syncs. [R]
REQ-KNW-027: Remove an imported document from Resolve at the next sync when its source file was moved or deleted. [R]
REQ-KNW-028: Overwrite any in-Resolve edit to an imported document at the next sync. [R]
REQ-KNW-029: Import only `.md` files by default and skip other file types without failing the sync. [R]
REQ-KNW-030: Import a `SKILL.md` as a skill and other `.md` files as runbook artifacts. [R]
REQ-KNW-031: Walk all `.md` files at any depth under the configured directory. [R]
REQ-KNW-032: Reject a source path that contains `..`. [R]
REQ-KNW-033: Fetch the latest version of an external document at investigation time. [R]
REQ-KNW-034: Configure external sources per team, not for the whole organisation. [R]
REQ-KNW-035: Provide a Git-backed skill sync that detects Agent Skills folders and lets the user filter which to import. [R]

### D.3 Authoring and drafting

REQ-KNW-036: Accept an uploaded or pasted document with a required folder choice (existing or new) when a doc is added. [T]
REQ-KNW-037: Accept a URL as an uploaded-doc source with a parent folder. [T]
REQ-KNW-038: Allow chats to add or update Resolve.md, a runbook or a doc. [R]
REQ-KNW-039: Propose Resolve.md updates when a new integration is connected, and hold them as pending suggestions that a person accepts or rejects. [R]
REQ-KNW-040: Propose new runbooks and doc edits from completed investigations as reviewable diffs. [R]
REQ-KNW-041: Require a human review step (propose, review, merge) before any proposed knowledge change takes effect. [R]
REQ-KNW-042: Let the agent propose a skill from a live investigation, shown with Dismiss and Add skill actions. [T]
REQ-KNW-043: Propose an alert-definition change that stops an alert firing on non-issues, to be reviewed and applied by a person. [T]

### D.4 Skills: format, validation and limits

REQ-KNW-044: Store each skill as a `SKILL.md` containing YAML frontmatter with `name` and `description`. [R,T]
REQ-KNW-045: Validate a skill name as 1 to 64 characters: lowercase letters, digits and hyphens, with no leading, trailing or consecutive hyphens. [R]
REQ-KNW-046: Limit a skill description to 1024 characters. [R]
REQ-KNW-047: Load only each skill's name and description at discovery, and the full body only when a task matches it. [R]
REQ-KNW-048: Select a skill automatically when its description matches the alert or chat task. [R]
REQ-KNW-049: Invoke a skill directly by slash command, where the command name equals the skill name. [R]
REQ-KNW-050: Pass the text typed after a slash command to the skill as its input. [R]
REQ-KNW-051: Make a newly added skill available to investigations, chats and slash commands without further configuration. [R]
REQ-KNW-052: Ignore bundled scripts, reference files and assets in a skill folder, and load only the `SKILL.md` body. [R]
REQ-KNW-053: Allow a skill to be created from a template, imported from Git, or written in an in-app editor. [R]
REQ-KNW-054: Record which skills were invoked and for which alerts, so that descriptions can be tuned. [R]
REQ-KNW-055: Accept Markdown skill uploads of up to 10 MB each. [T]
REQ-KNW-056: Save any uploaded skill file as `<skill-name>/SKILL.md`. [T]
REQ-KNW-057: Let a user attach one or more skills to an investigation or follow-up with a `+ Add skills` action or by typing the skill name and pressing Tab. [T]
REQ-KNW-058: Show on each message which skill guided the investigation. [T]
REQ-KNW-059: Apply a saved skill from the next investigation onward, with no restart. [T]
REQ-KNW-060: Warn a user, instead of overwriting, when a teammate changed a skill that the user has open. [T]
REQ-KNW-061: Edit skills in place in a Markdown editor that handles headings, lists, tables, links and inline formatting. [T]
REQ-KNW-062: Write skill descriptions for the trigger rather than the content, and say so in the authoring guidance. [R,T]
REQ-KNW-063: Keep each skill focused on one procedure, and be prescriptive for fragile operations. [R]

### D.5 Knowledge Files API

REQ-KNW-064: Provide list, get-metadata, create-or-replace, delete and download endpoints for knowledge files. [T]
REQ-KNW-065: Restrict the knowledge-file API to two roots, `user_generated/` and `skills/`. [T]
REQ-KNW-066: Return `400` (`invalid_argument`) for any path outside the two roots. [T]
REQ-KNW-067: Accept paths of up to 900 UTF-8 bytes, with each path segment up to 255 bytes. [T]
REQ-KNW-068: Reject paths that contain control characters, `.` or `..` segments, a leading slash, or a backslash. [T]
REQ-KNW-069: Accept only the listed extensions, and require the `Content-Type` to match the extension. [T]
REQ-KNW-070: Accept `application/octet-stream` and infer the stored type from the extension. [T]
REQ-KNW-071: Return `415` when the extension and `Content-Type` disagree or when `Content-Encoding` is not identity. [T]
REQ-KNW-072: Return `413` when a request body exceeds 10 MiB (10,485,760 bytes). [T]
REQ-KNW-073: Create a file only when `If-None-Match: *` is sent and the path is free; otherwise return `412`. [T]
REQ-KNW-074: Replace a file only when `If-Match` equals the current ETag; otherwise return `412`. [T]
REQ-KNW-075: Return `201` with `Location` and `ETag` on create, and `200` with `ETag` on replace. [T]
REQ-KNW-076: Return `204` on successful delete and `404` when the path is missing or hidden. [T]
REQ-KNW-077: Return `304` with no body on download when `If-None-Match` matches the current ETag. [T]
REQ-KNW-078: Send download headers `Content-Disposition`, `Content-Length`, `ETag`, `Cache-Control: private, no-cache, must-revalidate` and `X-Content-Type-Options: nosniff`. [T]
REQ-KNW-079: Return `409` when a concurrent write or delete still conflicts after one retry. [T]
REQ-KNW-080: Return `400` for invalid `SKILL.md` frontmatter or a duplicate skill name, and `409` when the skill name is already taken. [T]
REQ-KNW-081: Return file metadata with path, content type, size in bytes, SHA-256 (64 lowercase hex characters), ETag and created and updated timestamps. [T]
REQ-KNW-082: Require the member role or higher for every knowledge-file endpoint, scoped to the caller's organisation. [T]
REQ-KNW-083: Default the list endpoint to page 1 and 50 items per page, with a maximum of 100 items per page. [T]
REQ-KNW-084: Return errors as an envelope with `code`, `message` and optional `retry_after`, and mirror `retry_after` in the `Retry-After` header. [T]
REQ-KNW-085: Exclude Wiki content and agent memories from the knowledge-file API. [T]
REQ-KNW-086: Accept both personal and service-account API keys on knowledge-file endpoints. [T]
REQ-KNW-087: Upload `SKILL.md` before any supporting file in the same skill directory, and upload each supporting file with its own request. [T]

### D.6 Memories and approval

REQ-KNW-088: Draft a memory when a durable fact or correction appears during an investigation, and hold it until a person approves it. [T]
REQ-KNW-089: Show each memory proposal in the session and, for a Slack-started investigation, also as a review card in the same thread. [T]
REQ-KNW-090: Offer Approve, Reject and Download actions on each memory proposal. [T]
REQ-KNW-091: Show, for each approved memory, the investigation that produced it, with a link to that session. [T]
REQ-KNW-092: Make Traversal never apply a memory without a person's decision. [T]
REQ-KNW-093: Prevent a user from adding a memory by hand; memories are created only through a conversation. [T]
REQ-KNW-094: Let any Org member or higher review memory proposals. [T]
REQ-KNW-095: Make an approved memory available to new investigations only after publishing completes. [T]
REQ-KNW-096: Keep a Slack memory card pending until a person decides, with the same result as the web app. [T]
REQ-KNW-097: Seed environment memory at onboarding by exploring connected integrations, and present it as proposals for the customer to correct. [R]
REQ-KNW-098: Validate changes to environment knowledge through the same eval pipeline used for the agent. [R]
REQ-KNW-099: Record service dependencies, ownership, noisy alerts and log-query patterns as environment memory. [R]
REQ-KNW-100: Keep background-agent memory, tasks and intermediate files across restarts. [R]

### D.7 Custom instructions

REQ-KNW-101: Provide three instruction layers: personal, channel and per-Worker. [T]
REQ-KNW-102: In a Slack channel, let channel instructions win over personal instructions on conflict. [T]
REQ-KNW-103: In a DM or the web app, apply only personal instructions. [T]
REQ-KNW-104: Prevent any instruction layer from overriding security guardrails or evidence and citation rules. [T]
REQ-KNW-105: Limit Worker custom instructions to 5,000 characters. [T]
REQ-KNW-106: Make Worker instructions the only layer that can change when a Worker acts. [T]
REQ-KNW-107: Let a user change instructions by stating the change in chat, and keep that change for later sessions. [T]
REQ-KNW-108: Confirm to the user when an instruction has been saved from chat. [T]
REQ-KNW-109: Require custom instructions for a Custom Worker and make them optional for Incident and Alert Workers. [T]
REQ-KNW-110: Allow a channel's Alert Intelligence to be toggled, and its custom instructions set, from one channel management page. [T]
REQ-KNW-111: Provide Resolve.md as an always-included guidance document with a stated size of about 10,000 characters. [R]
REQ-KNW-112: Keep a steer message attached to one running investigation and out of team knowledge. [R]
REQ-KNW-113: Limit incident-channel behaviour changes, such as "stop chiming in", to the current incident. [R]
REQ-KNW-114: Let a person mute all proactive posts in an incident channel while still allowing replies when mentioned. [R]

### D.8 Feedback and tuning

REQ-KNW-115: Let a user give thumbs up or thumbs down on any investigation, and require a description for thumbs down. [R]
REQ-KNW-116: Record each thumbs signal against its investigation so the user can track it through re-investigations. [R]
REQ-KNW-117: Show all thumbs feedback in an analytics view that can be filtered by direction. [R]
REQ-KNW-118: Offer a Reinvestigate action that re-runs an alert with the current knowledge. [R]
REQ-KNW-119: Collect feedback on each escalation decision as Looks right or Needs work, and as Yes or No on whether a person should have been paged. [R]
REQ-KNW-120: Record each escalation feedback against the exact decision and the criteria revision it used. [R]
REQ-KNW-121: Provide Right call and Wrong call buttons in Slack alert threads. [R]
REQ-KNW-122: Provide the same two escalation-feedback questions as a form in Microsoft Teams alert threads. [R]
REQ-KNW-123: Let an approver propose a criteria change from a Slack thread and reply with Approve, Adjust or Reject. [R]
REQ-KNW-124: Restrict approval of a criteria change to the same role that can edit criteria. [R]
REQ-KNW-125: Change escalation criteria only through an edit or an approved proposal, never from feedback alone. [R]
REQ-KNW-126: Keep a revision for every criteria save, show who saved each revision, and allow restore of any earlier revision. [R]
REQ-KNW-127: Limit escalation criteria to 40,000 characters. [R]
REQ-KNW-128: Do not close a page on escalation criteria that changed during the investigation. [R]
REQ-KNW-129: Offer a Slack feedback option on each investigation report. [T]
REQ-KNW-130: Interpret emoji reactions on bot messages as feedback. [T]
REQ-KNW-131: Include thumbs signals in usage telemetry for BYOC deployments, without customer data. [T]
REQ-KNW-132: Let a user reply in the same thread to push back on an Alert Worker verdict, and re-investigate when the new context changes the picture. [T]
REQ-KNW-133: Walk a tuning loop of known root cause, feedback, gap, knowledge update and re-investigation, with a thumbs-up lock when the answer is right. [R]
REQ-KNW-134: Show the root cause and whether the cause was identified, with citations, on each investigation so that feedback has a concrete target. [R,T]

### D.9 Learning from incidents and evals

REQ-KNW-135: After each incident, have the agent post a self-assessment covering whether the root cause was right, what data was missing and where it could have been faster. [T]
REQ-KNW-136: Feed the self-assessments and approved corrections into the team's tuning pipeline. [T]
REQ-KNW-137: Reuse a finding for a new alert that shares a root cause with an alert already investigated. [T]
REQ-KNW-138: Tell the channel when an alert repeats earlier work and link to that work instead of investigating again. [T]
REQ-KNW-139: Pass what an alert worker has learned to the incident worker when an incident is declared. [T]
REQ-KNW-140: Turn an engineer's correction into a reusable skill that any agent can retrieve. [R]
REQ-KNW-141: Warn in the design that a one-off correction can teach a wrong lesson, and require review before it is generalised. [R]
REQ-KNW-142: Track root causes as Issues, merge duplicate Issues, and reopen a resolved Issue when the problem returns. [R]
REQ-KNW-143: Save a postmortem template that the team reuses as a skill. [R]
REQ-KNW-144: Include suggested alerts and tests in each postmortem, tied to the data seen in the incident. [T]
REQ-KNW-145: Adjust how much effort an alert gets from the team's past engagement with similar alerts, and let triage stop early for no-op alerts. [R]
REQ-KNW-146: Gate every change to agents, models or architecture on eval results showing no quality regression, no material cost increase and no slowdown. [R]
REQ-KNW-147: Build eval cases from production incidents with reconstructed root causes that domain experts review. [R]
REQ-KNW-148: Calibrate the root-cause scorer against expert judgement and review that calibration on a fixed cadence of three to four months. [R]
REQ-KNW-149: Convert customer feedback into eval cases only after a quality check. [R]
REQ-KNW-150: Score a root-cause answer as a pass when an LLM judge rates its causal chain at least 0.8 against a reference chain, with the threshold calibrated by engineers. [R]
REQ-KNW-151: Report accuracy with the number of runs per case (five in the SRE-1 evaluation) and the number of cases. [R]
REQ-KNW-152: Measure latency as an eval dimension, and reject a cost cut that makes investigations materially slower. [R]
REQ-KNW-153: Run continuous experiments on live production workloads and feed the improvements that pass into the agent. [T]
REQ-KNW-154: Never use one customer's data to train models for another customer. [R,T]
REQ-KNW-155: Serve a model post-trained on a customer's data only to that customer. [T]
REQ-KNW-156: Train environment-based models in simulated, synthetic or replayable environments, including rare failures. [R]

### D.10 Production world model, entities, dependencies and baselines

REQ-KNW-157: Build the entity graph automatically from connected integrations, with no manual setup, and keep it updated on deploys, config changes and code changes. [R,T]
REQ-KNW-158: Model apps, services, infrastructure and APIs as one topology. [T]
REQ-KNW-159: Map live dependencies from telemetry and code, and reflect new or changed dependencies in the next update cycle. [T]
REQ-KNW-160: Record for each dependency when it was last detected. [T]
REQ-KNW-161: Recompute behavioural baselines for each entity continuously, not as static thresholds. [T]
REQ-KNW-162: Show, for each entity's metric, the expected range, the observed value and whether it is within normal. [T]
REQ-KNW-163: Connect each deploy and config or infrastructure change to the impact it had on the entities it touched. [T]
REQ-KNW-164: Record tribal knowledge with provenance: the source incident and the number of investigations that applied it. [T]
REQ-KNW-165: Build a dependency map from DNS query logs streamed from inside the customer network, without application instrumentation. [R]
REQ-KNW-166: Import a Honeycomb service map into the knowledge graph only when the service-map option is turned on, with a default of 10,000 dependencies and a range of 1 to 64,000. [R]
REQ-KNW-167: Limit each Honeycomb connection to one environment. [R]
REQ-KNW-168: Create application entities from Kubernetes resources by trying an ordered list of JSON paths, and use the first one that matches. [R]
REQ-KNW-169: Support standard JSON paths, bracket notation for keys with special characters, and `+` concatenation in application-name paths. [R]
REQ-KNW-170: Read Backstage catalog data (teams, owned services, repositories, dashboards, on-call annotations and dependencies) without writing to it. [R]
REQ-KNW-171: Use Kubernetes RBAC as the authoritative boundary for what the Kubernetes integration may read. [T]
REQ-KNW-172: Expose the knowledge graph to agents through a constrained domain-specific query language. [R]
REQ-KNW-173: Keep raw telemetry out of storage beyond active investigations, and keep only summaries and metadata for continuity. [R]
REQ-KNW-174: Redact configured sensitive fields before data leaves the customer network, using regex and JSON-path rules. [R,T]

### D.11 Reference schema for Satellite integrations

REQ-KNW-175: Define each Satellite integration with a `type`, a `create` flag, a `secretName` for a Kubernetes secret, and a `connection` block. [R]
REQ-KNW-176: Support the 17 Satellite integration keys in the reference schema (Alertmanager, AWS, Chronosphere, Datadog, DNS Tap, Elasticsearch, GCP, Grafana, Git, Kubernetes, Loki, Prometheus, Scalyr, Splunk, Sumo Logic, Tempo and tool call). [R]
REQ-KNW-177: Use `requestHeadersOverrides` in place of the deprecated `requestAdditionalHeaders`. [R]
REQ-KNW-178: Require a Datadog application key with the ten listed scopes. [R]
REQ-KNW-179: Accept a Datadog `site` as a domain only, such as `datadoghq.com`, and reject a full URL. [R]
REQ-KNW-180: Require a GCP `projectId` when `workloadIdentityConfigJson` is set, or when `resourceNames` has no `projects/PROJECT_ID` entry. [R]
REQ-KNW-181: Apply redaction through an `enabled` flag and `targetJsonPaths`, for Datadog, Scalyr and Splunk. [R]
REQ-KNW-182: Default the Grafana `alertScrapingApi` to `provisioning-api`. [R]
REQ-KNW-183: Default the DNS Tap `ignoreExternalIPs` to false. [R]
REQ-KNW-184: Watch all namespaces for Kubernetes when `namespaceIncludeList` is empty. [R]
REQ-KNW-185: Provide the Satellite with at least 8 GB of memory, with 8192 MB as the ECS default. [R]
REQ-KNW-186: Store integration tokens in a secret manager so that they can be rotated without changing Helm charts. [R]

### D.12 Access, roles and governance

REQ-KNW-187: Restrict knowledge administration to team admins for their own teams and org admins for every team. [R]
REQ-KNW-188: Restrict the Traversal knowledge bank to users with the Org member role or higher. [T]
REQ-KNW-189: Restrict every Traversal knowledge-file endpoint to the member role or higher. [T]
REQ-KNW-190: Let a restricted integration connection be used only by users, groups and service accounts granted access, including Workers and chat-started investigations through the service accounts for Workers and chat. [T]
REQ-KNW-191: Keep knowledge from being shared between organisations. [R,T]

### D.13 Timing and limits

REQ-KNW-192: Make a Skill available to the next investigation as soon as it is saved. [T]
REQ-KNW-193: Make an uploaded doc or approved memory available to new investigations after it finishes publishing. [T]
REQ-KNW-194: Make a Wiki comment visible immediately and fold it into the Wiki at the next refresh. [T]
REQ-KNW-195: Keep an investigation that is already running on the knowledge version it started with. [T]
REQ-KNW-196: Apply a saved change to escalation criteria to the next page. [R]
REQ-KNW-197: Limit skill descriptions to 1024 characters and say so in the skill editor. [R]
REQ-KNW-198: Show each uploaded file's type, size and last-modified time in the knowledge list. [T]
REQ-KNW-199: Keep a Wiki history of at most the latest regeneration summary, and state that older versions are not kept in the product. [T]
REQ-KNW-200: Show a limit or retention statement for learned knowledge (memories, Wiki and tuning data) in the product or contract. [R,T]

