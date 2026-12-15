# Interfaces, APIs and surfaces

Scope: every user-facing and developer-facing surface of Resolve AI ("Resolve", "ResolveAI") and Traversal: web app pages, tabs, buttons and admin paths; Slack and Microsoft Teams apps (scopes, commands, triggers, message behaviour, limits); the MCP servers and their tools; REST, SSE, SCIM, Audit Logs and Teams APIs (endpoints, fields, auth, limits, errors); coding-agent plugins (Claude Code, Codex, Cursor, Devin, OpenCode, VS Code, ChatGPT); the Resolve admin plugin; and CLI surfaces.
Sources: the 19 research files in `docs/product/research/` (R = `resolve-*.md`, T = `traversal-*.md`). Primary inputs were `resolve-02-governance-security-surfaces.md` (Slack, Teams, MCP, REST, plugins), `traversal-01-using-traversal.md` (Slack, Teams, MCP, Workers console) and `traversal-02-api-and-changelog.md` (API part; changelog used for dated UI features). Citations use the research file name and section or source page. Facts the sources do not state are marked "not documented". Disagreements are kept and flagged in Part C.
Out of scope here: investigation logic, Satellite install internals, redaction and secret handling, SSO/SCIM policy beyond the admin pages and API endpoints, pricing. Host-agent CLIs (`claude`, `codex`, `devin`, `cursor`) appear only as install commands.

---

## Part A — Capability tree

### A1. Web app

#### A1.1 Shell, navigation and global search

- **Resolve:**
  - Hosts: web app `agent.resolve.ai`; sign-in `app0.resolve.ai`; after sign-in the app opens at `agent.resolve.ai` (R: resolve-02-governance-security-surfaces.md §6.1, §0 host list).
  - Sidebar entries named in the sources: **Investigations** (tabs **Investigations** and **Alerts**), **Chats**, **Issues**, **Published Apps**, **Home**, **Integrations**, **Team Knowledge** (`agent.resolve.ai/teams`), **Analytics** (sub-page **Feedback**), **Settings**, Admin pages (`/admin/...`) (R: resolve-01-core-workflows.md §1.2, §2.1, §5.4, §7.1, §8.1; resolve-02 §17).
  - Home page: an **Activity** list with chats pinned to teams (a separate list per team) and personal **Star** bookmarks (R: resolve-01 §5.4).
  - Chat and task rename: pencil icon in the sidebar or on Home under **Activity** (R: resolve-01 §5.4).
  - Top-level Home layout, sidebar order and collapsing: not documented.
- **Traversal:**
  - Host `app.traversal.com`. Pages: **Investigations** (home, composer), **Workers** at `app.traversal.com/workers`, **Analytics** at `app.traversal.com/analytics` (Org Admins), **Knowledge Bank**, **Integrations**, **Settings** (T: traversal-01-using-traversal.md §1.2.2, §3.7; traversal-02 changelog [54]).
  - Left navigation rail moves between sessions, integrations and settings (changelog [63], redesigned 2026-07-23). The profile button at the bottom of the left navigation opens **Settings** (T: traversal-01 §4.2, §7.2).
  - ⌘K opens quick search anywhere in the web app: start a new investigation, jump to a past one by name, open integrations; later extended to find Workers with live status and Knowledge Bank files (changelog [56], [20]).
  - Pinned Workers appear in the left sidebar with a live status beacon and a platform badge (changelog [37]).
  - Timezone preference and 24-hour time format are user settings (changelog [61], [57]).
  - Long sessions: "Navigate long sessions" (changelog [59]) and "Smoother long investigations" (changelog [21]); detail not documented.
  - Workspace switcher and user avatar appear in mockups only (T: traversal-05-site-product.md §5.1).

#### A1.2 Settings and admin pages (Resolve)

| Path (as written in sources) | Used for | Source |
|---|---|---|
| `Admin > Authentication` | SCIM credentials, imported directory, group list, sync health, sign-in enforcement | R: resolve-02 §7.5–§8, §17 |
| `Admin > API Tokens` (`agent.resolve.ai/admin/api-tokens`) | Organization API tokens (admin-created) | R: resolve-02 §10.2, §12.1, §17 |
| `User menu > API Tokens` (also written `Personal API Tokens`) | Personal tokens | R: resolve-02 §12.1, §12.3, §15 item 12 |
| `Admin > Actions` / Action History (`agent.resolve.ai/admin/actions`) | Action History: every requested action, approvals, results (admin only) | R: resolve-02 §1.12, §17 |
| `Admin > Incident Channels` (`agent.resolve.ai/admin/incidents`) | Incident channel recognition: auto-join webhook, name patterns, "Decide how Resolve acts", Teams incident model | R: resolve-01 §4.2–§4.3; resolve-02 §11.2 |
| `Integrations` (`agent.resolve.ai/integrations`) | Per-integration tool permissions and write access; Slack connect at `/integrations/slack/connect`; MCP integration edit page `/integrations/mcpIntegration/edit` | R: resolve-02 §1.9, §17; resolve-03 §15.5 |
| Integrations > Apps (Slack channel) | Remove Resolve from a channel | R: resolve-02 §11.1 |
| `Settings > On-call and Investigations > Alerts` (team) | Alert filters for auto-investigation | R: resolve-01 §2.2 |
| Teams > Members | Link groups to a team | R: resolve-02 §9.4 |
| Satellites list | Satellite replicas (admin token) | R: resolve-02 §12.3 |
| Customize > Plugins (Devin) | Install Devin plugins | R: resolve-02 §13.1 |
| Teams Admin Center > Teams Apps | Admin consent for the Teams app | R: resolve-02 §11.2 |

- Team Knowledge page tabs: **Knowledge** (Resolve.md, runbooks, dashboard guidance, docs, skills) and **Configuration** (**Alerts**, **Workplace Collaboration Tools**, **Resources**, **Dashboards**, **Members**) (R: resolve-01 §10.2). The Alerts tab of Team Knowledge is also cited as `agent.resolve.ai/teams` → **Alerts** → **Add filter** (R: resolve-02 §11.1).

#### A1.3 Investigations (Resolve)

- Entry points listed by the sources (R: resolve-01 §1.2):

| # | Entry point | Where | Notes |
|---|---|---|---|
| 1 | Alert investigations | Sidebar **Investigations**, tabs **Investigations** and **Alerts** | Manual or auto-investigate |
| 2 | Chat | Resolve UI, Slack, MS Teams, AI assistant plugin or MCP `ask` | `/rca` or **Deep Investigation** escalates |
| 3 | Incident channels | Slack or MS Teams incident channels | Investigates in background |
| 4 | Tasks | Chat, Slack/MS Teams thread, or Resolve UI | Scheduled, event-driven, on demand |
| 5 | MCP server and REST API | Programmatic | Triggers and queries from scripts |

- Investigation page layout and controls (R: resolve-01 §2.8, resolve-05 §3):
  - **Theories** (hypotheses explored, converged on, ruled out); **Evidence trail** (every query and data point).
  - **Report** on the right, typically sections *What happened*, *Root cause*, *Key evidence*, *Recommendations*; structure adapts.
  - Hover a claim for citations; open a citation in a new tab to see the metrics or logs.
  - Highlight text to ask a follow-up; **@-mention** a teammate to pull them in.
  - **Steer** control on the left redirects an investigation.
  - **⋯** menu on the report: **Reinvestigate alert** (default option) re-runs the same alert with updated knowledge.
  - Thumbs up and thumbs down on any investigation and chat answer. **Analytics > Feedback** lists all of them.
  - **Continue Investigation** button on a Triage thread escalates it to a deep investigation; a plain "go deeper" reply continues as a chat instead (R: resolve-01 §2.8, §5.5).
  - Actions proposed by Resolve appear as approval cards in the web app, Slack or Teams (R: resolve-02 §1.8).
- Investigation modes per alert filter: **Adaptive** (default), **Triage**, **Always deep investigate**; **Handle pages** always deep (R: resolve-01 §2.3, §2.5).
- Chat-level: **Deep Investigation** button in the chat window; `/rca` typed in chat (R: resolve-01 §5.5).
- Chat stop/steer and "Collaborate" controls: not documented for Resolve.
- **Traversal:**
  - Composer: "What should Traversal investigate?" with a depth dropdown next to send, labelled **Default** / **Lightning** (T: traversal-01 §2.1.2) or **Now Auto** / **Fast** (mockup, T: traversal-05 §5.1). Labels conflict (Part C).
  - Time control under the input sets the reference time; **Use current time**; **Set timezone** appears when no timezone can be read (T: traversal-01 §1.1.3, §2.1.1).
  - **+** → **Add skills** in the input; type a skill name and press **Tab** (T: traversal-01 §6.4; changelog [25]).
  - Attach any file to an investigation (changelog [26]).
  - **Stop** control in the composer, usable while a run is active; the stopped chain and run time are kept; a new follow-up can be sent in the same thread (changelog [12]).
  - **Send in new session** button: a follow-up on someone else's investigation, or on a failed one, runs in your own copy (T: traversal-01 §2.1.6).
  - **Collaborate with Worker** button in the top right hands the investigation to a Worker; if a Worker is already on it, the button opens that session (changelog [30]).
  - **Share** button on an investigation panel (mockup, T: traversal-05 §5.1).
  - Report structure: summary statement, confidence level, evidence citations, relevant anomalies, timeline context, impact estimation (T: traversal-01 §2.2.1). Confidence levels **High / Medium / Low** with a hover explanation (T: traversal-01 §2.1.5).
  - Evidence: hover to preview, click to expand, follow a source link (T: traversal-01 §2.2.2). Visuals are static: Health board, Trend card, Comparison board, Timeline report, Topology map, Alert noise board; expand with **Expand** on hover, zoom with buttons or trackpad pinch, Escape to close (T: traversal-01 §2.2.4).
  - Request analysis: inline diagram of a request across services, with failing hop and key logs (changelog [80]). Visual answers (changelog [11]), readable tables (changelog [16]).
  - Recommended next steps: suggestions only; see Actions (A1.8) (T: traversal-01 §2.1.7).
  - Analytics page (Org Admins): usage over time with period comparison; session detail broken down by origin **Web, Slack, API, MCP**; CSV export of sessions (changelog [54], [15]).
  - "Generate files to download" (changelog [67]); "Overhauled chain-of-thought" display (changelog [72]).

#### A1.4 Alerts and auto-investigation (Resolve)

- Alerts tab shows incoming alerts from monitors; segment by team; filter (R: resolve-01 §2.1).
- Filter levels: **Off**, **Investigate**, **Handle pages** (R: resolve-01 §2.3).
- Creating a filter: Team > **Settings** > **On-call and Investigations** > **Alerts** > **Add filter** > add condition (example "severity is critical", preview count) > **Save** (R: resolve-01 §2.2).
- **Review and apply** button: moving a filter into or out of **Handle pages** is a pending change until someone clicks it (R: resolve-01 §2.3).
- Filter and Slack alert channel decide different things: filters decide which alerts are investigated; Slack alert channels decide where Resolve responds (R: resolve-02 §11.1).
- Auto-investigate toggle per filter; new matching alerts are investigated automatically; non-matching alerts can be investigated with `@Resolve /rca` in the alert thread (R: resolve-02 §11.1).
- **Traversal alert surfaces:** Alert Workers reply in the alert's own thread and react to the alert with its verdict (T: traversal-01 §3.5.1). Alert Intelligence in a channel replies to every alert with a verdict, impact and fixes (changelog [83]). **Tune Alert Definition** button on alerts flagged as noise (changelog [76]). Slack `/traversal alert-summary` digest over a chosen period (changelog [82]).

#### A1.5 Chats (Resolve)

- Surfaces: Resolve UI sidebar or inside any investigation; Slack and MS Teams via @-mention; AI assistant via plugin or MCP `ask` (R: resolve-01 §5.3).
- Ownership: **Me** (editable by owner) or **Organization** (shareable; multiple members). Share by copying the URL or **Pin the chat to a team** (R: resolve-01 §5.4).
- **Star** a chat for a personal bookmark list (R: resolve-01 §5.4).
- Every chat has skills loaded; type `/` for the skill list (R: resolve-01 §5.2, §9.5).
- Chat rate limits: see A4 and section "Limits" in Part B.

#### A1.6 Permissions and Action History (Resolve)

- **Tool permission** control per tool, with three values, shown on the integration page: **Blocked**, **Needs approval**, **Always allow**. Greyed-out options show a hover reason (R: resolve-02 §1.2, §1.3).
- Organization default, team overrides, Task overrides; precedence: Task > team > org default (R: resolve-02 §1.4).
- **Disable the integration for a team** toggle; teams with overrides listed first under a count (R: resolve-02 §1.5).
- **Runs as** setting for App for GitHub only (shared credentials vs approver's own account) (R: resolve-02 §1.10).
- Action History: admin-only table: what and why, who approved or rejected, result, investigation or Task of origin, Proposal ID (= `action_id`) (R: resolve-02 §1.12).
- Action History filters and export: not documented beyond "lists every action".

#### A1.7 Issues, Apps, Skills and Team Knowledge (Resolve)

- **Issues** (sidebar, filter by team): create or open from an alert report in Slack or Teams, an investigation, or the Issues page. Actions: open the Issue; **Issue Workflow Tasks** schedule a task for open Issues (example: update a linked ticket). Example Issue page shows a fix awaiting validation, a linked pull request, and an investigation on the timeline (R: resolve-01 §7.1–§7.4).
- **Published Apps** page: lists apps; **New** starts from a template or from an existing Grafana or Datadog dashboard; **Publish** confirms title and owners; **Share** link; **highlight** to pin to the top of the page; each update creates a version; owners can roll back to any earlier version (R: resolve-01 §8.1).
- App-level permissions: see resolve-01 §8.2. App billing: resolve-01 §8.3.
- **Skills** page on a team (Teams > YourTeam > **Skills**): **+ Add** menu with **Import from template**, **Import from GitHub** (folder filter; latest version fetched at activation), **New Skill** (in-app SKILL.md editor); skill heatmap shows invocations and alerts (R: resolve-01 §9.4, §9.6).
- Team Knowledge sections and roles: R: resolve-01 §10.2–§10.3.

#### A1.8 Actions and approvals (Traversal)

- Settings → **Actions**, two tabs: **Policies** and **Activity**. Only Org admins see the page and change a policy (T: traversal-01 §4.2).
- Policy per action for the whole organization: **Blocked**, **Ask first**, **Always allow** (choosing Always allow shows a confirmation). If the needed integration is not connected, the row offers to connect it (T: traversal-01 §4.3).
- Activity tab columns: **Time**, **Integration**, **Action**, **Investigation**, **Requested by**, **Status**. Status values: **Needs approval**, **Running**, **Executed**, **Failed**, **Blocked**, **Dismissed**, **Expired**. Actions proposed together are grouped in one expandable row. Filters: **Status**, **Requested by**, search, date range up to 90 days, **Export CSV** (T: traversal-01 §4.7).
- Approval card: **Approve** (run) and **Dismiss**; several can be approved or dismissed at once. Requests expire after one hour (T: traversal-01 §4.5).
- Default policy per action (T: traversal-01 §4.4; the table is verbatim from the source, with "Can be set to" options):

| Category | Action | Integrations | Default | Can be set to |
|---|---|---|---|---|
| Incident management | Declare an incident | PagerDuty, ServiceNow | Ask first | Blocked, Ask first, Always allow |
| Incident management | Resolve an incident | PagerDuty | Ask first | Blocked, Ask first, Always allow |
| Incident management | Update an incident | ServiceNow | Ask first | Blocked, Ask first, Always allow |
| Incident management | Silence or snooze an alert | Grafana, PagerDuty | Always allow | Blocked, Always allow |
| Tickets | Create an issue | Linear | Ask first | Blocked, Ask first, Always allow |
| Tickets | Update an issue | Linear | Ask first | Blocked, Ask first, Always allow |
| Dashboards | Create a dashboard | Grafana | Ask first | Blocked, Ask first, Always allow |
| Dashboards | Update a dashboard | Grafana | Ask first | Blocked, Ask first, Always allow |
| Code and pull requests | Comment on a PR | GitHub | Ask first | Blocked, Ask first, Always allow |
| Code and pull requests | Comment on a line of a PR | GitHub | Ask first | Blocked, Ask first, Always allow |
| Code and pull requests | Flag a PR as blocking | GitHub | Ask first | Blocked, Ask first, Always allow |
| Code and pull requests | Merge a PR | GitHub | Ask first | Blocked, Ask first |
| Code and pull requests | Close a pull request | GitHub | Always allow | Blocked, Always allow |
| Code and pull requests | Comment on an issue | GitHub | Always allow | Blocked, Always allow |
| Code and pull requests | Open or draft a PR | GitHub | Always allow | Blocked, Always allow |
| Code and pull requests | Edit a PR's title, description or base | GitHub | Always allow | Blocked, Always allow |
| Code and pull requests | Open or draft an MR | GitLab | Always allow | Blocked, Always allow |
| Code and pull requests | Edit an MR's title, description or target | GitLab | Always allow | Blocked, Always allow |
| Code and pull requests | Push commits to a branch | GitHub, GitLab | Always allow | Blocked, Always allow |

- Source notes: PagerDuty actions need a person behind them and are proposed for approval even under Always allow when a Worker or service account asks. Merge a PR has no Always allow option. Opening a PR also needs write access on the GitHub or GitLab connection (T: traversal-01 §4.4).

#### A1.9 Workers console (Traversal)

- Opened at `app.traversal.com/workers`. Three ways to deploy: **Scan workspace** (org admins), **Deploy new Worker** (Org member or higher), **auto-deploy rule** (org admins) (T: traversal-01 §3.7.1).
- Workspace scan: **Scan workspace** → review recommendations (Alert Worker channels listed one by one; Incident Worker naming conventions such as `inci-`, `retro-`) → adjust (remove channels, edit pattern, add pattern, attach instructions) → deploy. Nothing deploys until approved (T: §3.7.2).
- Deploy a single Worker (T: §3.7.3):
  1. **Deploy new Worker**. If none exist, the console opens on **Deploy your first workers** → **Manually select**.
  2. **Where does this worker live?** **Slack**, **Microsoft Teams** or **Traversal** (shared web Worker). Slack and Teams are selectable only when connected.
  3. **Pick a channel and a name**: Slack/Teams channel search; **Worker name** fills from channel name; web Worker name up to 80 characters. **Continue**.
  4. **Choose a Worker type**: **Incident worker** (default), **Alert worker** (only when Alert Workers are enabled), **Custom worker**.
  5. **Add instructions**: optional for Incident and Alert; required for Custom; up to 5,000 characters. Editable later from **Edit Worker**.
  6. **Deploy Worker**.
- Troubleshooting table: "Available once…" tooltip (disabled deploy controls); Slack/Teams cannot be selected (not connected); channel listed but not selectable with a Worker type next to it (already has a Worker; restart via **Proactive mode** in **Edit Worker**; replace via **Delete Worker**); channel shows **Read only** (admin changes **Mode** in **Settings → Channel management**); **Limited to admins only** (T: §3.7.5).
- Shared web Workers: created by choosing **Traversal**; anyone in the org sees and can post; talk to it in the **activity feed** via **Message this worker** at the bottom of the feed (T: §3.7.4).
- Fleet table (T: §3.7.7): columns and fields: Worker and location; last updated; status (**Urgent**, **Attention**, **Stable**); one-line summary. Rotating states **Working… / Deploying… / Configuring… / Traversing…** while catching up. Filters: Worker type, status, last update. **Stopped** Workers hidden unless requested. Search, pin, recent investigations and participants.
- Auto-deploy rules (admin only): match on channel name with **Prefix**, **Suffix**, **Contains**, **Exact**, each with a **negation**; public channels only; applies to open matching channels and future ones; custom instructions copied to each Worker (T: §3.7.6).
- **Worker Impact** toggle in the console header: "Engineering hours saved" and "Downtime averted", month over month (T: §3.7.10).
- **Edit Worker** (per Worker): rename, change type, instructions, **Proactive mode** toggle, schedules, **Delete Worker** (type the Worker name to confirm) (T: §3.6.6, §3.7.4).
- Worker detail view: scratchpad, activity feed, private chat, schedules, custom instructions (T: §3.6).
- Who can see a Worker: hosted orgs restrict Teams group chat, meeting chat and private-channel Workers to chat members; BYOC does not yet; visibility matched by email (T: §3.7.8).
- Worker status and fleet filters: see Part B.

#### A1.10 Knowledge Bank (Traversal)

- Opens on **Traversal Wiki**; tabs **Memories**, **Uploaded docs**, **Skills** (T: traversal-01 §6.1–§6.2). Earlier tab names: "Skills, Uploaded documentation, Memories, Auto-created" (Aug 24) and "Traversal Wiki, Memories, Uploaded docs, Skills" (Sep 15) (T: traversal-02 changelog [49], [39]).
- Search from the top of any section: matches file names, folder paths and one-line summaries only, not full text. The query is in the URL (T: §6.8).
- **Wiki**: view-only; **Comments** tab (whole page) and **Quote in comment** (selected passage); version summary shows when the latest pass ran and how many pages were added, updated, removed; earlier versions cannot be opened (T: §6.3).
- **Add → Add skill**: **Upload** or **Create new**; fields name, one-line description, instructions, optional parent folder; saved as `skill-name/SKILL.md`; **Edit** opens an editor (headings, lists, tables, links, inline formatting); concurrent edits are reported, not overwritten (T: §6.4).
- **Add → Add documentation**: upload or write in Traversal; choose folder; accepted formats Markdown, text, CSV, TSV, JSON, YAML, PDF; **Source** column names who added each file; a saved doc shows **Publishing** (T: §6.5; changelog [29]).
- **Memories**: Approve or Reject; **Download**; **Related investigation** column; memories cannot be added by hand (T: §6.6).
- Access: Org member or higher can browse, add skills and docs, edit team content, comment, review memories. Read-only members and Setup-only users cannot use Knowledge Bank (T: §6.7).

#### A1.11 Channel management and personalization (Traversal)

- Settings → **Personalization** → **Instructions for Traversal** (applies to every investigation you run) (T: traversal-01 §5.1).
- Settings → **Channel management** → **Custom instructions** per Slack channel; the page lists every Slack channel Traversal is active in, with **Alert Intelligence** toggle per channel (changelog [65], [70]; T: §5.1).
- Three layers and precedence: personal, channel, Worker. Channel instructions win on conflict; no layer overrides guardrails or citation rules (T: §5.1).
- **Edit custom instructions from chat**: a user states a change in Slack, Teams or a web Worker and the Worker updates its own instructions (changelog [43]).

#### A1.12 Usage and limits (Traversal)

- Settings → **Usage & limits** (changelog [18] writes "Settings → Usage"). Admins see credits used against **Human-triggered**, **Auto-triggered**, **Worker-triggered**; expand a row for usage by member, service account, or Worker. Other members see only their own usage. Page hidden if limits are not enabled (T: §7.2).
- Member list: **⋮** → **Edit limits** → **Set custom limit for this user only** → credits per cycle → **Save changes**; **Use default limit** to revert (T: §7.5).
- Group limits: switch Human-triggered row from **Member** to **Group**; per group: members, **Limit per member**, count near/at limit; **Edit limits** → **Set custom limit for this group's members only** → **Cycle limit per member** (T: §7.7).
- Worker limits per mode (**Incident Workers**, **Alert Workers**, **Custom Workers**): daily and cycle (T: §7.8).
- Usage alerts (email): limit, threshold (percent or credits), recipients (admins; admins and member; selected users), channel (email only) (T: §7.12).

#### A1.13 Integrations pages (Traversal)

- Integrations page: per-connection **health** check; tile counts (e.g. "2 connected · 1 needs attention"); live **connection-health badge** and test query from settings (changelog [85]).
- Connectors and Processors are managed from **Integrations** → **Connectors** tab and **Processors** tab (changelog [38], [78]). Connector creation path: **Settings → Infrastructure → Connectors → Add connector** (T: traversal-03 §2.2).
- Integration access (fine-grained, changelog [2]): restrict a connection to users, groups and service accounts; service accounts **Traversal Workers** and **Traversal Chat** need grant for Workers and auto-triggered investigations (changelog [2], [3]).
- Access level on Grafana, Linear, PagerDuty, ServiceNow: connection **Access level** set to **Read and write** on the Integrations page (T: traversal-01 §1.2.4).
- Slack/Teams install and MCP server integration: see A2, A3, A4.

#### A1.14 Resolve Teams and Slack web-side admin (cross-reference)

- Team Slack channels: Team > **Settings** > **Slack channels**, add a channel and set type **Alert**, **Change event** or **General** (R: resolve-01 §2.7, resolve-02 §11.1). Some sources place this under **Workplace Collaboration Tools** in Team Configuration (R: resolve-01 §10.2). Conflict in Part C.
- **Decide how Resolve acts** (org-wide Slack proactivity) (R: resolve-02 §11.1; resolve-01 §4.2).

---

### A2. Slack app

#### A2.1 Resolve app for Slack

##### A2.1.1 Install and onboarding

- **Resolve:**
  1. Log in at `agent.resolve.ai`; open **App Integration** at `agent.resolve.ai/integrations/slack/connect`.
  2. Add a **Name**; click **Install Application**.
  3. In Slack, pick the workspace and click **Allow**.
  4. In the alert channel (example `#monitoring-alerts-webstore`), type `/add` → **Add apps to this channel** → search **Resolve** → **Add**.
  5. List monitored channels with `/resolve list-channels` (R: resolve-02 §11.1).
  - Access is gated: "To get access to the ResolveAI application, request a demo" (R: resolve-02 §11.1).
  - Admin prerequisite for incident channels: user is an admin in Resolve (R: resolve-01 §4.2).
  - Remove: open channel → channel name → **Integrations** → **Apps** → remove **Resolve**. Limit who can add apps via Slack workspace app-management settings (R: resolve-02 §11.1).
- **Traversal:**
  - SaaS: Traversal > Integrations > Slack > **Add to Slack**; start from the Slack tile so the app is provisioned for the right org; a Slack workspace admin completes install; the Slack tile must pass its health check (T: traversal-04 §8.1).
  - Single-tenant SaaS / BYOC: Traversal creates a dedicated Slack app; install link requested from Traversal; workspace admin opens it (T: traversal-04 §8.1).
  - Verify: tag `@Traversal` in a channel the app was added to (T: traversal-04 §8.1).
  - Uninstall: Slack → **Settings & administration** → **Manage apps** → Traversal → **Remove**. Data deletion: email `support@traversal.com` with the workspace ID (T: traversal-04 §8.1).

##### A2.1.2 Bot scopes (Resolve, 29 required)

| OAuth scope | Use (source) |
|---|---|
| `app_mentions:read` | Receive @Resolve messages |
| `assistant:write` | Set chat titles and suggest prompts in the agent pane |
| `canvases:read` | Read canvases in conversations Resolve is in |
| `canvases:write` | Create and edit canvases, share in channels |
| `channels:history` | Read messages and threads in public channels |
| `channels:read` | Find public channels, details, members |
| `channels:write.invites` | Invite to public channels |
| `channels:write.topic` | Set topic and description of public channels |
| `chat:write` | Send, edit, schedule, delete own messages |
| `commands` | Slash commands such as `/resolve` |
| `files:read` | Read files and images in conversations |
| `files:write` | Upload files and images such as charts |
| `groups:history` | Read messages in private channels Resolve is in |
| `groups:read` | Details and members of private channels |
| `groups:write.invites` | Invite to private channels |
| `groups:write.topic` | Set topic of private channels |
| `im:history` | Read DMs with Resolve |
| `im:read` | Basic info about DMs with Resolve |
| `im:write` | Send DMs to people |
| `links:read` | See Resolve URLs in messages |
| `links:write` | Preview Resolve URLs in messages |
| `mpim:history` | Read messages in group DMs |
| `mpim:read` | Basic info about group DMs |
| `pins:read` | View pinned messages and files |
| `pins:write` | Pin the agent summary message in incident channels |
| `reactions:read` | Read emoji reactions |
| `reactions:write` | Add and remove own reactions |
| `usergroups:read` | Look up user groups (e.g. on-call group) and mention them |
| `users:read` | Look up people |
| `users:read.email` | Match Slack users to Resolve users by email |

- Required user scope (1): `channels:read` (basic info about public channels, on behalf of the installer).
- Optional bot scopes (2): `channels:join` (join channels configured via incident webhook or team settings; **on by default**; if declined, add Resolve manually; a 409 from the auto-join webhook means it was declined); `search:read.public` (search public channels when asked to search Slack) (R: resolve-02 §11.1; resolve-01 §4.6).
- More scopes: a workspace admin reinstalls from the App Integration page (R: resolve-02 §11.1).

##### A2.1.3 Channel connection modes (Resolve)

| Mode | How connected | Answers @Resolve | Team context | Acts without a mention |
|---|---|---|---|---|
| Team channel, type **Alert** | Team settings > Slack channels | Yes | Yes | Matches alert messages; replies with progress for filters with auto-investigate |
| Team channel, type **Change event** | same | Yes | Yes | Reads deploy and release notifications; does not post on its own |
| Team channel, type **General** | same | Yes | Yes | Nothing |
| Channel Resolve was invited to | `/invite @Resolve` or mention | Yes | No | Nothing; alerts not auto-investigated |
| Incident channel | Name matches pattern (e.g. `inc-*`) or created by incident webhook | Yes, with incident state | Incident context | Background incident investigation; with **Proactively share insights**: posts findings, answers thread follow-ups; with **Catch up new participants**: private summary to joiners |

(R: resolve-02 §11.1)

##### A2.1.4 Incident channel settings (Resolve)

- Set up under **Admin > Incident Channels** (`agent.resolve.ai/admin/incidents`), section **Set up** (R: resolve-01 §4.2):
  - **Auto-join webhook** (recommended for PagerDuty, incident.io, Rootly, custom Slack bots; public channels). **Create webhook** → copy URL and token (**token shown once**). Body: `{"channelId": "C1234567890", "channelType": "incident"}`, `Authorization: Bearer <token>`, `Content-Type: application/json`. `channelId` is the Slack channel ID.
  - **Channel name pattern** (for channels people create and invite @Resolve to, including private): `*` any characters, `?` one character. Examples: `inc-*` matches `inc-2291-checkout-errors`; `*-sev?` matches `payments-latency-sev1`; `inc-*-sev-*`.
- **Decide how Resolve acts** (every incident channel in the org):

| Setting | Effect | Platform |
|---|---|---|
| **Proactively share insights** | Posts findings and answers thread follow-ups without a mention. Off: posts only its agent summary and replies when mentioned | Slack and Teams |
| **Catch up new participants** | Private summary to each joiner | Slack only |
| **Auto-pin agent summary message** | Pins the summary; requires `pins:write` | Slack only |

- Agent summary message: sums up working theories, updated in place; pinned in Slack (R: resolve-01 §4.1).
- Quiet controls in channel: "Stop chiming in" / "only reply when mentioned"; "Stop posting updates" / "go quiet"; "You can chime in again". Scope: that incident. **Mute updates for everyone** on any proactive post stops proactive posts for all (R: resolve-01 §4.5).
- **Resume channel updates** button: appears after 96 hours (four days) with no new messages; selecting it resumes; @-mention also resumes and catches up (R: resolve-01 §4.6).

##### A2.1.5 Mentions, commands and follow-ups (Resolve Slack)

- @Resolve in any joined channel: answers in Slack and links to the investigation (R: resolve-02 §11.1).
- Reply in a thread with @Resolve to follow up; context kept. In incident channels with **Proactively share insights**, follow-ups in a thread Resolve is part of need no mention (R: resolve-02 §11.1).
- `@Resolve /rca` in an alert message thread: on-demand investigation (R: resolve-02 §11.1).
- Watch rules: plain-language request in chat or Slack creates an event-driven Task (example: "watch #deploys for rollbacks, check the SLO dashboard, and DM me…"). Several per channel; Task reporting destination can be a Slack channel, thread or DM (R: resolve-02 §11.1; resolve-01 §6.2–§6.3).
- Direct messages with Resolve (R: resolve-02 §11.1).
- `/resolve list-channels`: alert channels monitored across the org (R: resolve-02 §11.1).
- Feedback: thumbs up and thumbs down on responses and investigation output; recorded, not converted to long-term memory (R: resolve-02 §11.1).
- Slack output renders the Resolve report with an option to open in Resolve; **Open in…** picker on alert reports to continue in Devin (R: resolve-02 §13.1).
- Slack approval cards: a proposed action shows the exact change; **Approve** runs it; approvals from Slack open Resolve in the browser for GitHub user sign-in (R: resolve-02 §1.10; resolve-05 §3.2).

##### A2.1.6 Read and write tools in Slack (Resolve)

- Read tools (R: resolve-02 §11.1): read channel messages and threads; search messages; read change announcements from change event channels; search and list channels Resolve is in; list a channel's members; search users and read profiles; list user groups and members; read canvases and text files and get details of other files; get reactions on a message; list messages Resolve has scheduled.
- Write tools (R: resolve-02 §11.1): post, schedule, edit and delete its own messages and thread replies; ephemeral (single-person) replies; add and remove its own reactions; pin and unpin messages; create and edit canvases; invite people to a channel; set a channel topic and purpose.
- Resolve can always read the thread it was mentioned in and send and edit its own messages (cannot be turned off) (R: resolve-02 §1.3).
- Resolve can read every message, thread reply and edit in a channel it is in, plus images such as dashboard screenshots, and linked conversations; it does not read channels it is not in (R: resolve-01 §4.6).
- Slack does not let apps add themselves to private channels: invite @Resolve (R: resolve-01 §4.2).

##### A2.1.7 Limits (Resolve chat in Slack)

| Actor | Limit |
|---|---|
| User | 1 message per second, 5 per minute |
| Bot | 2 per second, 30 per minute |
| Organization total | 500 per minute |

- Auto-investigation budgets: Triage hourly 250 / daily 750; Deep investigation hourly 30 / daily 100 (R: resolve-01 §13.1–§13.2). Enterprise customers can run unlimited manual investigations (R: resolve-01 §13.2).
- Incident channel webhook: no rate limit or retry behaviour stated (R: resolve-01 §13.3).
- Defaults are per organization; change via help@resolve.ai (R: resolve-01 §13).

#### A2.2 Traversal app for Slack

##### A2.2.1 Slash commands

| Command | Description |
|---|---|
| `/traversal help` | Documentation and instructions for Traversal in Slack |
| `/traversal register-trigger` | Create a message trigger or channel join trigger |
| `/traversal show-triggers` | View and delete all triggers for the organization |
| `/traversal show-channel-triggers` | View triggers configured for the current channel |
| `/traversal worker start` | Start a Worker in the current channel (opens the start form) |
| `/traversal worker stop` | Stop the Worker in the current channel |
| `/traversal alert-summary` | Insights report over a chosen period in an alert channel (changelog [82]) |

(T: traversal-01 §8.2; changelog [23], [82])

##### A2.2.2 Triggers (Traversal Slack)

- **Message triggers:** fire on a message in a configured channel that matches conditions (keyword, sender filter). Inputs: channel ID (from channel details, near the bottom), conditions, type of context to pull in (T: traversal-01 §8.3).
- **Channel join triggers:** fire when Traversal is added to a channel matching a pattern on **name, topic or description** (example: name starts with `inci-`; topic contains `alert`). Context sources: channel topic, channel description, message content, thread content (T: §8.3).
- Only organization admins can register, view or delete triggers; others see a "restricted" message (T: §8.3). Conditions are case-sensitive; if triggers do not fire, check `show-channel-triggers` (T: §8.3, §9.11).

##### A2.2.3 Starting a Worker from Slack

- `/traversal worker start` opens a form (T: traversal-01 §8.4; changelog [23]):
  - **Worker type**: **Incident** (default), **Alerts**, **Custom**.
  - **Custom instructions**: optional for Incident and Alerts; required for Custom; up to 5,000 characters.
  - **Start Worker** button. Confirmation is private; the Worker posts its arrival message noting a Slack deployment.
- Refusals appear in the form. If the channel already has a Worker, the form shows its type instead of the fields.
- If the conversation's Worker was stopped earlier, the form opens with the previous type and instructions; submitting restarts it and Traversal posts a note naming who restarted it (T: traversal-01 §3.6.6).
- Private channel: invite `@Traversal` first. Direct messages and direct chats not supported for Workers (T: §3.6.6).
- `/traversal worker stop`: Worker signs off and names who stopped it; if none is running, Traversal says so privately (T: §8.4).
- Stop halts new proactive work and clears active schedules; activity and scratchpad remain readable; anyone in the channel may stop (T: §3.6.6).

##### A2.2.4 Output, follow-ups and approvals (Traversal Slack)

- Investigation output in Slack: the report, citations linking to observability sources, visuals posted as images, a link to open the investigation in the web app, a **feedback** option, and a **memory proposal card** in the thread (T: traversal-01 §8.6). Visuals in Slack: SaaS only (T: §8.12).
- Findings land in the thread as they are ready; chain-of-thought streamed live; status strings **Investigating · 4 data sources** and a checklist of steps (T: traversal-05 §5.2, §2.6).
- Follow-ups: tag `@Traversal` in the same thread (examples: `@Traversal what services were impacted?`; `@Traversal re-run this with the last 6 hours of data`) (T: §8.7).
- Cross-channel: Traversal reads any channel it was added to; examples: `@Traversal please summarize the alerts in #alerts-prod and #alerts-staging over the last 24 hours`; `@Traversal check #incidents-payments for related issues`. Read-only members cannot start investigations from Slack (T: §8.8–§8.9).
- Investigation links in Slack: titles name the subject, e.g. "Grafana query failures" (changelog [42]).
- Slack session visualisation in the web app: shows sender, channel, and whether custom instructions applied (changelog [68]).
- Approve memories from Slack: approve or reject a memory proposal in the same thread; stays pending until a person decides (changelog [46]).
- Approval of actions from Slack: Traversal must confirm the chat account belongs to the user; otherwise it replies with a web app approval link (T: traversal-01 §4.5).
- Workers' proposal of an action tags the requester and posts the request in the thread (T: §4.5).

##### A2.2.5 Slack behaviours of Alert Intelligence and channel instructions

- Alert Intelligence: replies to **every** alert in watched Slack channels with verdict, what is happening, impact and fixes; no tagging; reuses findings for alerts sharing a root cause (changelog [83]).
- Verdicts: **Address Now**, **Address Soon**, **Alert Needs Update** (T: traversal-01 §3.5.2).
- Alert Worker reactions on alert messages carry the verdict (T: traversal-01 §3.5.1 and §8.10, scope `reactions:write`).
- Channel instructions for every investigation in a channel, including auto-triggered ones (T: traversal-01 §5.1).

##### A2.2.6 Slack OAuth scopes (Traversal)

| Scope | Why (source) |
|---|---|
| `commands` | Enable slash commands |
| `chat:write` | Post updates, summaries, investigation results |
| `app_mentions:read` | Respond to `@Traversal` mentions |
| `channels:read`, `groups:read`, `im:read`, `mpim:read` | Basic channel and DM metadata |
| `channels:history`, `groups:history`, `im:history`, `mpim:history` | Read history when added to a channel or DM |
| `channels:join` | Auto-join configured incident channels |
| `files:read`, `files:write` | Ingest logs and traces; upload images in reports |
| `links:read`, `links:write` | Detect and unfurl links |
| `pins:read`, `pins:write` | Pull context from pinned messages; pin milestones |
| `reactions:read` | Interpret emoji reactions on bot messages as feedback |
| `reactions:write` | React to messages (e.g. Alert Worker verdicts) |
| `users:read`, `users:read.email` | Map Slack users to Traversal accounts |
| `incoming-webhook` | Post asynchronous alerts when no WebSocket is active |

(T: traversal-01 §8.10: 23 scope tokens in 13 rows.) Traversal's Slack tile page in T4 lists no scopes (T: traversal-04 §8.1). Write scopes "don't change anything in your other systems" (T: traversal-01 §8.10).

##### A2.2.7 Slack availability and security notes (Traversal)

- Data: not used to train LLMs; encrypted in transit; signature verification on every request (T: §8.11).
- Retention: per privacy policy; no period stated (T: §8.11).
- Channel read-only mode blocks Workers (T: §8.12).
- Messaging Slack Workers from the web app: SaaS only (T: §8.12; changelog [7]: available for organizations with Workers enabled).

---

### A3. Microsoft Teams app

#### A3.1 Resolve app for Microsoft Teams

##### A3.1.1 Features and availability

| Feature | Status (source) |
|---|---|
| Chat: ask questions and query data via `@ResolveAI` | Supported |
| Incident investigations in incident channels, threads, group chats | Supported |
| Proactive alert investigations when an alert fires | Supported |
| Change Events from deploy, release or infrastructure posts | **Coming soon** |

(R: resolve-02 §11.2.)

##### A3.1.2 Install

1. Install ResolveAI from the Teams marketplace.
2. Admin consent: Teams Admin Center (`admin.teams.microsoft.com`) → **Teams Apps** → ResolveAI → **Grant admin consent**. If the org restricts third-party apps: allow under **Org-wide app settings** or **App permission policies**.
3. Add to a channel (**[ + ]** icon) or group chat (**Add agents and bots**); may take minutes.
4. Configure: a welcome card with **Configure Channel**. Types **General**, **Alerts**, **Incident** (R: resolve-02 §11.2).
5. First use prompts sign-in to the ResolveAI organization.
6. Example prompts: `@ResolveAI get 5 error log lines from <clusterName>`; `@ResolveAI list a few alerts from PagerDuty from the last 6 hours`.
- Prerequisites: if the org restricts third-party Teams apps, a Teams admin must allow the app and grant admin consent (R: resolve-02 §11.2).

##### A3.1.3 Bot commands (mention the bot; leading slash optional)

| Command | Effect |
|---|---|
| `@ResolveAI configure` | Reopen the channel configuration card to change type (General / Alerts / Incident) |
| `@ResolveAI subscribe` | Subscribe the channel to proactive alert responses |
| `@ResolveAI unsubscribe` | Stop proactive responses; direct mentions still work |
| `@ResolveAI list` | List all channels org-wide subscribed to proactive investigations (tenant-wide; admin visibility not stated) |

- `subscribe` and `unsubscribe` are not available in Incident channels; change type with `configure` first (R: resolve-02 §11.2).
- Incident models: **Thread per incident**, **Group chat per incident**, **Channel per incident**, set in **Admin > Incident Channels** (R: resolve-02 §11.2; resolve-01 §4.3).
- Teams incident start: **Group chat** model: mention `@ResolveAI /incident`, or an **Incident mode webhook** (**Create webhook token**) with `{"channelId": "<group chat ID>", "channelType": "incident"}` or `chatUrl`. **Channel** model: first mention in a matching channel (patterns under **Channel name patterns**, e.g. `incident-*`, `*-sev?`). **Thread** model: **Selected channels** → **Browse Teams channels** or paste a **Get link to channel**; each new top-level post starts an investigation (R: resolve-01 §4.3).
- Name patterns and thread-per-incident only in standard channels; in private or shared channels mention `@ResolveAI` and choose **Configure channel** (R: resolve-01 §4.3).
- Teams cannot send private messages in a channel or pin messages: Catch up, Auto-pin and in-thread follow-ups without mention are Slack only. In Teams the agent summary shows incident headline and status only (R: resolve-01 §4.3).

##### A3.1.4 Read and write tools (Resolve Teams)

- Limits: only where installed (teams, group chats, one-to-one chats started with app); only what the asker can see; no file contents (SharePoint/OneDrive: name and link only); edits and deletes only its own messages (R: resolve-02 §11.2).
- Read: messages and threads in channels and group chats; find channels and chats by name; list channels and chats the asker is in; list members; find a person by name or email (searches installed teams and chats; exact email checked against org directory); read images pasted and attachment names and links; reactions; check app installation and permissions (R: resolve-02 §11.2).
- Write: post messages and thread replies; edit own messages; **delete own messages (a person must approve each deletion)**; add and remove own reactions (R: resolve-02 §11.2).
- Required RSC permissions (6) and tenant Graph permission: see A3.3.

##### A3.1.5 Limits and behaviours (Resolve Teams)

- Teams limit numbers (rate, size, concurrency): not documented (R: resolve-02 §16).
- Chat rate limits (user, bot, org) apply as in A2.1.7 (R: resolve-01 §13.1).
- Incident channel webhook behaviour as in A2.1.4.

#### A3.2 Traversal app for Microsoft Teams

##### A3.2.1 Triggering and commands

- Mention `@Traversal` in a channel, group chat, meeting chat, or direct chat with the incident description (changelog [50]; T: traversal-01 §9.1–§9.2).
- Example: `@Traversal checkout latency spiked around 14:05 UTC. What happened?` (T: §9.2).
- Reports post back into the same thread with citations, visuals as images, and a link to the Traversal UI (T: §9.5).
- Group and meeting chats: one conversation, each mention follows up earlier ones; direct chats: each message starts a new investigation (T: §9.6).
- Start Worker: `@Traversal worker-start`; Teams cannot open a form from a typed command, so Traversal sends a **private card** (possibly into the user's direct chat with Traversal): **Open Worker form** → choose **Incident** (default), **Alerts**, **Custom** → instructions → **Start Worker**. Invalid entries close the form and say why; Teams cannot redisplay entries; rerun `worker-start` (T: §9.4).
- Stop: `@Traversal worker-stop`; private note if none running (T: §9.4).
- If the conversation already has a Worker, Traversal sends its type instead of the card (T: §9.4).
- Private channel: add `@Traversal` first (T: §9.4). Changelog [23]: `@Traversal worker-start` and `worker-stop` work in channels, group chats and meeting chats.
- Follow-up: mention `@Traversal` in the same thread (T: §9.5).

##### A3.2.2 Triggers (Teams)

- `@Traversal register-trigger` opens a pop-up. Choose: **A new channel is created**, **A new meeting is created**, **A message is posted** (T: §9.3).
- Message triggers: channel, conditions (keyword, sender), context type.
- Channel join triggers: fire when a channel is created in a team where Traversal is installed; pattern matches **name or description** (not topic, unlike Slack). On match, deploys a Worker with chosen type and instructions (T: §9.3).
- Meeting triggers: match on **Meeting name**; under **What should Traversal do in the meeting?** choose **Deploy a worker** or **Just join, so attendees can @mention Traversal**. Auto-join requires a Microsoft 365 admin to grant application permissions; until then the option reads **Traversal is added to a meeting** (T: §9.3).
- Management: `@Traversal show-triggers` (org-wide, delete), `@Traversal show-channel-triggers` (current channel) (T: §9.3). Whether Teams trigger management is admin-only is unclear (Part C).
- Changelog [27]: `@Traversal` in private and shared Teams channels; Workers can join matching meetings on their own (requires updated package).

##### A3.2.3 Output and Worker behaviour (Teams)

- Feature parity claim: "Same agent, no lighter version for Teams" (T: traversal-05 §5.3).
- Deep investigation status lines and **View in Traversal** button in the Teams card; **Send to: thread only** dropdown (T: traversal-05 §5.3).
- The Teams output list does **not** include the feedback option or the memory proposal card (T: §9.5; Part C).
- Workers join new incident channels in Teams automatically ("nobody has to add or trigger them") per a launch post (T: traversal-08-blog-3 "Introducing Traversal for Microsoft Teams"); this conflicts with the trigger model in §9.3 (Part C).
- Changelog [9]: Workers in private Teams chats, meeting chats and private channels are visible only to members, in hosted orgs.

##### A3.2.4 Installation and permissions (Traversal Teams)

- Package: `.zip` Teams app package from Traversal; uploaded by a Microsoft 365 or Teams admin to the org app catalog; appears under **Built for your org**; can take a few hours (T: traversal-04 §8.2).
- Production package **1.6.0** adds `ChannelMember.Read.Group` (private-channel Workers); updating does not grant it to a team that already has the app; `TeamSettings.Read.Group`, `ChatSettings.Read.Chat`, `ChatMember.Read.Chat` present since 1.3.0 (T: §8.2).
- Availability: Teams Admin Center → **Teams apps** → **Manage apps** → Traversal → **Users and groups** → **Availability** (Everyone, Specific users or groups, No one). Permission policies and setup policies (pin / auto-install). Org-wide: **Manage apps** → **Actions** → **Org-wide app settings** → **Custom apps**; status can be set to **Blocked** (T: §8.2).
- Admin consent: Teams Admin Center: Traversal details → **Permissions** → **Grant admin consent** (or "Review permissions and consent") → **Accept**; Entra admin center: Enterprise applications → Traversal → Permissions → Grant admin consent. Consent needs Global Administrator or Privileged Role Administrator (T: §8.2).
- Connect the workspace: first interaction produces a prompt; a Traversal org admin clicks **Connect to Traversal** (T: §8.2; T: traversal-01 §9.11).
- RSC (resource-specific consent) is granted by whoever adds the app to a team, chat or meeting. Application permissions are tenant-wide and optional: `Chat.ReadBasic.All`, `TeamsAppInstallation.ReadWriteAndConsentSelfForChat.All`, `AppCatalog.Read.All` for auto-join; changes take up to an hour (T: §8.2; T: traversal-01 §9.8).
- Message delivery: `ChannelMessage.Read.Group` and `ChatMessage.Read.Chat` must be consented; otherwise Teams delivers only @mentions (T: §8.2).
- If RSC is `DisabledForAllApps` in the tenant, Traversal cannot be installed (T: §8.2).
- Uninstall: set status to Blocked, or availability to No one, or remove via team's Manage apps; revoke app permissions in Entra (T: §8.2).
- Data export or deletion: email `support@traversal.com` with the tenant ID (T: §8.2).
- Admin-consent URL uses Traversal's production client ID (cited in source; not reproduced).
- Visibility: private channels require package 1.6.0+ (T: traversal-01 §3.7.8).

#### A3.3 Microsoft permissions (Resolve Teams)

- App installed in `team` and `groupChat` scopes (R: resolve-02 §11.3).
- Six resource-specific (RSC) permissions:

| Permission | Scope | Description |
|---|---|---|
| `ChatMessage.Read.Chat` | Chat | Read messages in a group chat where installed |
| `TeamsAppInstallation.Read.Chat` | Chat | Check installation and permissions in a group chat |
| `ChannelMessage.Read.Group` | Team | Read channel messages; follows an incident channel without an @mention |
| `ChannelSettings.Read.Group` | Team | Read a channel's type (standard, private, shared) |
| `ChannelMember.Read.Group` | Team | List members of private and shared channels |
| `TeamsAppInstallation.Read.Group` | Team | Check installation and permissions in a team |

- Graph tenant-wide, Application type: `User.ReadBasic.All` (granted once by a Microsoft admin); reads name and email only. Without it, Resolve may not know who sent some messages and the health check warns (R: resolve-02 §11.3).
- Reinstall or re-consent needed if the app was installed before a permission was requested (R: resolve-02 §11.3).

---
### A4. MCP servers

#### A4.1 Resolve MCP server (`/mcp/v2`, the product as an MCP server)

- **Resolve:**
  - Endpoint `https://agent.resolve.ai/mcp/v2`; transport Streamable HTTP, **stateless** (no session management) (R: resolve-02 §12.1).
  - Authentication, two ways (R: resolve-02 §12.1, §13.1):
    - **OAuth**: clients that support it (Claude Code, Codex, Devin) discover Resolve OAuth and prompt sign-in on first connect. No API key for normal plugin use.
    - **API token**: personal token (User menu > Personal API Tokens / API Tokens) or organization token (Admin > API Tokens) for shared or service use. Header `Authorization: Bearer <token>`.
  - Static header config examples (R: resolve-02 §12.2):
    - JSON: `"resolve": { "type": "http", "url": "https://agent.resolve.ai/mcp/v2", "headers": { "Authorization": "Bearer ${RESOLVE_API_KEY}" } }`.
    - Codex TOML: `[mcp_servers.resolve]` with `url` and `bearer_token_env_var = "RESOLVE_API_KEY"`.
    - Cursor `mcp.json`: `Bearer ${env:RESOLVE_API_KEY}`.
  - Verification: `/mcp` in the host shows `resolve` connected.
  - Migration from the beta (`/mcp`): remove old entry; remove any old `RESOLVE_API_KEY` from shell profile or host config; install `resolve-ai` plugin; sign in with OAuth; restart the host (R: resolve-02 §12.2).
  - Legacy beta endpoint `https://agent.resolve.ai/mcp` (Streamable HTTP, stateless) kept for reference only (R: resolve-02 §12.2).

- Tools (11, v2) (R: resolve-02 §12.1). The sources name tools and purposes; parameter schemas are not documented (R: resolve-02 §16).

| Tool | Description (source) |
|---|---|
| `ask` | Send a question or request in a new or existing chat or investigation |
| `start_investigation` | Start a deep root-cause investigation from a problem description (billable) |
| `steer_investigation` | Send a finding, hypothesis or directive into an active investigation |
| `get_investigation` | Full state: report, theories, alerts, mitigations, resolution timing (`mttr_metrics`) |
| `list_investigations` | List by team, run type, use case, label and time range |
| `get_chat` | Messages and current state of a chat |
| `list_chats` | List recent chats |
| `list_alerts` | List and filter alerts |
| `read_file` | Read a file path Resolve returned (cited evidence, report sections) |
| `upload_attachment` | Upload an attachment for a chat or investigation |
| `submit_feedback` | Feedback on an investigation, chat answer or the product |

- `ask`, `start_investigation` and `steer_investigation` may return a `stream_command`: a self-contained `curl` for live progress. The host runs it as a background process and reads stdout until done. It carries a **short-lived scoped watch token** (lifetime not stated); no API key needed (R: resolve-02 §12.1).
- Usage: `ask` may start a new billable chat or continue one (the client chooses the tool); `start_investigation` always starts a billable deep investigation; follow-ups or steering of an investigation not started from plugin or MCP require **joining it first** (R: resolve-02 §12.1).
- `get_investigation` returns `mttr_metrics` in snake_case: `first_hypothesis`, `converged_rca`, `investigation_end`, each with `at`, `elapsed_seconds`, plus `measured` (R: resolve-02 §12.1, §12.3).
- Chats carry across platforms (start in Slack, continue in Codex) (R: resolve-02 §12.1).
- Versions: MCP server beta, May 2026; Public API, April 2026 (R: resolve-05-site-product-1.md §3.1 "Recent updates").
- Observed tool names in a marketing mockup (`resolve_query_telemetry(service, window)`, `resolve_get_investigation(canvasId)`) differ from the v2 names above (R: resolve-05 §3.1). Part C.

- Legacy `/mcp` tools (accordion in source; R: resolve-02 §12.2):

| Tool | Parameters | Notes |
|---|---|---|
| `resolve_start_chat` | `message` (required) | Returns full response text and a canvas URL; blocks until finished |
| `resolve_start_investigation` | `message` (required), `canvasId` (optional) | Deep RCA; returns transition message, canvas URL and canvas ID; equals **Deep Investigation** toggle |
| `reply` | `canvasId` (required), `message` (required) | Follow-up in an existing conversation |
| `resolve_list_investigations` | `startTime` (required), `endTime` (required), `labels` (optional object) | Labels AND-ed |
| `resolve_get_investigation` | `canvasId` (required) | Full details, status, RCA reports, theories |

- Resolve as an MCP **client** (integration side, not the server): see A4.3.

#### A4.2 Traversal MCP server

- **Traversal:**
  - Endpoint `https://api.traversal.com/mcp`; transport streamable-http (T: traversal-01 §10.1). Single-tenant SaaS or BYOC: organization API URL with `/mcp/` (trailing slash) (T: §10.1; Part C on trailing slash).
  - Server card `https://api.traversal.com/.well-known/mcp/server-card.json` (name, endpoint and auth) (T: traversal-05 §5.4).
  - Docs MCP server `https://docs.traversal.com/mcp` (search docs from an AI client; not product API) (T: traversal-05 §5.4).
  - Authentication (T: traversal-01 §10.3):
    - **A. Sign in with a Traversal account (OAuth):** add the server with the endpoint only, no `Authorization` header; sign in via browser when the client asks. If sign-in is not enabled for the org the client gets **403 Forbidden** after signing in.
    - **B. Key:** **MCP key** from **Settings → MCP** (`app.traversal.com/settings/mcp`): click **Set up**, choose client, name the key, **Create**; shown once; **works only with the MCP server, not the REST API**. **API key** from **Settings → API keys** (`app.traversal.com/settings/api-keys`). **Service-account key** from **Settings → Account management → Service accounts** (Org admin) for shared or unattended clients.
    - Header: `Authorization: Bearer YOUR_API_KEY`.
    - Rotation: create the replacement on the same account so existing investigations continue; follow-ups require the identity that owns the session.
  - Managed Claude Code: admin adds `{ "serverUrl": "https://api.traversal.com/mcp" }` to `allowedMcpServers` if an allowlist exists; `managed-mcp.json` or `deniedMcpServers` can still block (T: §10.4).
  - MCP endpoint accepts a request with or without trailing slash (changelog [71]).

- Client setup (T: traversal-01 §10.4):

| Client | Sign-in setup | Key setup |
|---|---|---|
| Claude Code | `claude mcp add --transport http traversal https://api.traversal.com/mcp`; in Claude Code run `/mcp`, choose **traversal**, sign in | `claude mcp add --transport http traversal https://api.traversal.com/mcp --header "Authorization: Bearer YOUR_API_KEY"` |
| Claude (web / desktop) | Connectors Directory: **Plugins** → search **Traversal** → **Connect** → sign in; older UI: **Customize → Connectors → +**; Team/Enterprise: an Owner adds it under **Organization settings → Connectors → Browse connectors → Add to your team**; single-tenant/BYOC: custom connector with the org's MCP URL | Claude Desktop JSON under **Settings → Developer → Edit Config**: `mcpServers` → `Traversal` with `type: "http"`, `url`, `headers.Authorization`; restart Claude Desktop |
| Codex | `codex mcp add traversal --url https://api.traversal.com/mcp`; re-login `codex mcp login traversal` | `~/.codex/config.toml`: `[mcp_servers.traversal]` with `url` and `[mcp_servers.traversal.http_headers]` `Authorization = "Bearer YOUR_API_KEY"`; restart |
| Cursor | `.cursor/mcp.json` with `auth` block: `CLIENT_ID` (SaaS only) and scopes `openid, profile, email, offline_access` | `.cursor/mcp.json` with `headers.Authorization` |
| OpenCode | `opencode plugin add @traversal/opencode`, then `opencode mcp auth traversal`; requires OpenCode 2; plugin adds MCP server and skills | Set `TRAVERSAL_API_KEY`; without plugin, `opencode.json` with `oauth: false` and `Bearer {env:TRAVERSAL_API_KEY}`; on OpenCode 1.x put `traversal` directly under `mcp` |
| ChatGPT | Add custom MCP server with URL; choose **OAuth**; depends on plan; on Business only admins can add | "any client supporting streamable-http" |
| VS Code | Command Palette → **MCP: Add Server** → **HTTP** → URL → **Allow** → sign in | Other clients |
| Other | Any streamable-http client (Windsurf, etc.) with URL and `Authorization: Bearer` | same |

- Tools (T: traversal-01 §10.5). Tool availability SaaS; single-tenant or BYOC: contact a representative; reconnect if the client caches an old list.

| Tool | Group | Description (source) |
|---|---|---|
| `investigate` | Investigations | Start an investigation, or follow up on one of the caller's own by passing `session_id` as `follow_up_session_id`. Runs `lightning` unless `mode` is `default`. Returns report if it finishes within `wait_seconds`, else the `session_id` |
| `read_investigation` | Investigations | Status, latest report, outline of earlier turns; waits for the report while running |
| `read_citation` | Investigations | Evidence behind the citations in a report |
| `list_investigations` | Investigations | Investigations the caller started or opened in web app, or those a Worker started; **Org admins signed in through OAuth** can list every investigation in the org |
| `product_feedback` | Investigations | Feedback about the MCP experience |
| `list_knowledge` | Knowledge | List Knowledge Bank contents |
| `read_knowledge` | Knowledge | Read one item |
| `list_workers` | Workers (where enabled) | List the org's Workers |
| `read_worker` | Workers | Mode, instructions, schedules, status, scratchpad |
| `read_worker_feed` | Workers | Activity feed |
| `send_to_worker` | Workers | Send a message; shows in the Worker's **feed in the web app, not** in its Slack or Teams channel; reply is not returned; call `read_worker_feed` afterwards |

- Named parameters (no full schemas in sources): `session_id`, `follow_up_session_id`, `mode` (`lightning` | `default`), `wait_seconds`, `ui_url` (returned by `investigate` and `read_investigation`) (T: §10.5). The `wait_seconds` default and full `mode` enum: not documented.
- Earlier demo transcript used different names: `traversal - investigate` (`question`, `diff`, `session_id`, `window`), `traversal - get_findings`, `traversal - recommend` (T: traversal-05 §3.4.1). Part C.
- Calls default to `lightning`; first pass typically 30 seconds to 2 minutes (vendor-stated) (T: traversal-01 §10.2).
- Agent-to-agent loop: call `investigate` → Traversal returns findings and next steps → agent acts locally → call `investigate` again with `follow_up_session_id` (T: §10.2).
- Write: MCP can change systems only through write-capable MCP tools or write-scoped connections; the only write tool among Traversal's own tools is `send_to_worker` (Traversal's own feed) (T: §10.7).
- Usage: MCP calls with a user's credentials count as Human-triggered; with a service account, Auto-triggered (T: traversal-01 §7.3).
- Background investigations over MCP: an agent can start one and collect later (changelog [64]); faster reconnects that open only the server owning a needed tool (changelog [19]).
- Error codes: 401 (key wrong or revoked); 403 after sign-in (sign-in not enabled); slow calls: `read_investigation` waits (T: §10.6).
- Demo and launch claim: "Traversal MCP works in Claude Code, Cursor, and other MCP-compatible interfaces" (T: traversal-07-blog-2.md) and "Claude Code, Cursor, ChatGPT" (T: traversal-08-blog-3 "Introducing Traversal MCP").
- MCP key and REST API: an MCP key does **not** work for the REST API (T: §10.3). Changelog [81] says personal API keys authenticate with both the API and MCP. Part C.

#### A4.3 MCP servers as a data source (client side)

- **Resolve** (Resolve calls external MCP servers; R: resolve-03-satellite-infra-code-integrations.md §15, resolve-04 §0.5, §5.2–§5.3, §6.1–§6.2):
  - Transports: Streamable HTTP (MCP spec 2025-03-26); HTTP with SSE (spec 2024-11-05).
  - Server must implement `tools/list` (called on first connect and periodically; fields `name` required, `description` required, `inputSchema` recommended; annotations `readOnlyHint`, `destructiveHint` used for read/write) and `tools/call` (JSON-RPC `params.name`, `params.arguments`).
  - Hosting: remotely hosted; provider-hosted servers on an allowlist of trusted MCP servers (adding one needs support); self-hosted via Satellite.
  - Auth methods: `token` (`Authorization: Bearer`, no prefix in config), `oauth` (public MCP integrations only, UI only), `oidc` (client credentials, e.g. Microsoft Entra), `custom` (header name and JSONPath value), `none`. Default `token`.
  - Satellite Helm connection keys: `mcpServerUrl` (required), `authMethod`, `token`, `toolCallTimeoutMs` (default 30000, max 300000), `oidcAuthData` (`clientId`, `clientSecret`, `externalOidcProviderUrl`, `externalOidcParameters`), `customAuthData` (`headerName`, `authSchema`), `secret` or `secretName`.
  - Tool permissions: classified read or write at connect and on change; visible under **Tool permissions** on the MCP integration page (`/integrations/mcpIntegration/edit`); new write tools start at **Needs approval** (R: resolve-03 §15.5; resolve-05 §3.2 "Unknown tools").
  - Public MCP integrations: `/integrations/mcpIntegration/connect`; example Devin server `https://mcp.devin.ai/mcp`.
  - Devin MCP: an enterprise or personal key also needs an `X-Org-Id` header, so Custom auth is used (see A4.3 note above).
  - Atlassian MCP (Jira and Confluence) and Linear MCP, Notion, Glean, incident.io (R: resolve-04 §5.2, §5.3, §6.1–§6.2).
- **Traversal** (T: traversal-04-integrations.md §9.1; changelog [62]):
  - "MCP Server" card or vendor cards (New Relic, Rootly, Wiz) open the same form. Each server is its own integration with its own URL and auth.
  - Transports: Streamable HTTP and SSE.
  - Discovery: Traversal lists the server's tools; the user enables tools and writes an agent-facing description for each.
  - Settings: Server URL; Network Access (connector or **Public internet**); Authentication (Bearer token, Client credentials, OAuth 2.0); **Blocked tools**; Tool Call Timeout (ms, under Advanced, default 30,000).
  - Bearer: Header Name (e.g. `X-Api-Key`) and Auth Scheme (empty sends token without prefix).
  - Client credentials: Token URL, Client ID, Client Secret; Advanced: Token Request Style (Basic auth + JSON body (default); Basic auth + form-encoded body; HMAC-signed request), Request Body (JSON), Token Response Key (default `access_token`).
  - OAuth 2.0: authorization-code with PKCE (RFC 7636) and Dynamic Client Registration (RFC 7591); **Authorize** popup; discovery RFC 9728 and RFC 8414; tokens encrypted and refreshed; HTTPS required.
  - Limits: up to **20** enabled tools across all MCP servers; tool description 500 characters or fewer; a tool without a description is not surfaced; both enforced at save.
  - Agent sees enabled tools and descriptions first, loads schemas when relevant.
  - Read-only by default; write tools go in Blocked tools; default policy for enabled tools not stated.

### A5. REST, SSE and other APIs

#### A5.1 Traversal public API (`api.traversal.com`)

- **Traversal** (T: traversal-02-api-and-changelog.md Part 1):
  - Base URL `https://api.traversal.com`; single-tenant and BYOC use their deployment's API endpoint. Sessions and Knowledge Files under `/v1`; event logs under `/v0` (beta).
  - OpenAPI 3.1.0 document; `https://docs.traversal.com/api/openapi.yaml` and `https://docs.traversal.com/api-reference/openapi.json` (T: traversal-05 §5.5, T2 spec).

- **Error envelope** (all endpoints): `{ "error": { "code": "...", "message": "...", "retry_after": 30 } }`. `retry_after` (integer) only on some 429 and 503; also sent as `Retry-After` header.
  - `error.code` enum: `conflict`, `internal`, `invalid_argument`, `not_found`, `payload_too_large`, `permission_denied`, `precondition_failed`, `resource_exhausted`, `unauthenticated`, `unavailable`, `unsupported_media_type`.
  - Code pairings stated: 400 `invalid_argument`; 404 `not_found`; 409 `conflict`; 412 `precondition_failed`; 413 `payload_too_large`; 415 `unsupported_media_type`; 405 uses `invalid_argument` in the spec. Pairings for 401, 403, 429, 500, 503 not written out.
- HTTP statuses: 400, 401 (`WWW-Authenticate: Bearer`), 403, 404, 405 (`Allow` header), 409, 412, 413, 415, 429 (`Retry-After`), 500, 503.

- **Authentication** (T: §Authentication, traversal-02 Part 1):

| Key type | Acts as | Managed at |
|---|---|---|
| Personal | The owning user with their current role | **Settings → API keys**; **Create key** (name e.g. `ci-pipeline`, `local-dev`); shown once; revoke under the same page |
| Service account | Organization-owned account with its current role | **Settings → Account management → Service accounts** (Admin only); per-account **API keys** under **Where it runs** → **Create API key** |
| MCP | Owning user; MCP server only | **Settings → MCP** |

- Header `Authorization: Bearer $TRAVERSAL_API_KEY`. Revocation immediate; later requests get 401. Rotation: deploy replacement before revoking; keep the same service account to preserve session ownership.
- Roles: Sessions endpoints **member**; Knowledge Files **member** or higher; event logs **Admin**; spec default requirement `member` (T2 Area: Required roles summary).
- Ownership: follow-ups require session ownership; a key from a different account cannot send follow-ups even in the same org; `GET /v1/sessions` scope depends on role (see endpoint 2).
- Read-only members and Setup-only users cannot create personal or MCP keys (T2 Authentication).
- Service-account keys cannot be used on an endpoint that requires a personal key (401); no endpoint is named as personal-only in the sources.

- **Sessions API** (`/v1/sessions`):
  - Concepts: investigations asynchronous; create and follow-up return immediately; wait on `/events`, then `GET` the session. Concurrency: **15 concurrent running sessions** per organization (running investigation and in-flight follow-up both count); over limit `429` with `retry_after` (default **30 s**). Investigation timeout: **1 hour** server-side → `failed`. V1 scope: lists only sessions created through the V1 API.

| # | Method and path | operationId | Role | Responses |
|---|---|---|---|---|
| 1 | `POST /v1/sessions` | `createSession` | member | `201` Session; `200` existing (idempotency key match); `400`, `401`, `403`, `405`, `429`, `500`, `503` |
| 2 | `GET /v1/sessions` | `listSessions` | member (scope by role) | `200` SessionList; `401`, `403`, `405`, `500` |
| 3 | `GET /v1/sessions/{session_id}` | `getSession` | member | `200` SessionWithMessages; `401`, `403`, `404`, `405`, `500`. Only endpoint that populates `messages` |
| 4 | `GET /v1/sessions/{session_id}/events` | `streamSessionEvents` | member | `200` `text/event-stream`; `401`, `403`, `404`, `405`, `500` |
| 5 | `POST /v1/sessions/{session_id}/messages` | `sendFollowUpMessage` | member | `202` FollowUpMessageResponse; `400`, `401`, `403`, `404`, `405`, `409`, `429`, `500`, `503` |

- Create request (`CreateSessionRequest`, required body):

| Field | Type | Required | Constraints |
|---|---|---|---|
| `input` | string | yes | Incident description or question |
| `idempotency_key` | string | yes | `maxLength` 128; same key returns original session with `200`; tie to upstream event (example PagerDuty incident ID) |
| `title` | string or null | no | `maxLength` 256; auto-generated if omitted |
| `time` | string or null | no | `date-time`; when the incident occurred |
| `thinking_mode` | `ThinkingMode` | no | see below; omitted runs as `default` per Sessions page |

- Example from spec: `input` "Our checkout service started returning 500 errors at 2024-03-15T14:30:00Z…", `title` "Elevated error rate in checkout service", `time` "2024-03-15T14:30:00Z", `idempotency_key` "pagerduty-incident-P12345".
- Follow-up request (`FollowUpMessageRequest`): `input` (required), `thinking_mode` (optional). Preconditions: session `idle`, or `cancelled` because a person stopped it; otherwise `409` with `retry_after`. Follow-ups count toward the 15-running limit. Read the reply by polling until `idle`.
- List query params: `page` (1-indexed, min 1), `limit` (min 1; no maximum stated). Neither given → all sessions in one response. Scope: Admin personal and Admin service-account keys: every V1 session in the org; Member personal: sessions their owner created **or has viewed**; Member service-account: only sessions that account created.
- Get: path `session_id` (uuid). Member keys can retrieve any session in the org by ID.
- Schemas:
  - `Session` (required `id`, `status`, `input`, `created_at`): `id` uuid; `status` `SessionStatus`; `title` nullable; `input`; `created_at` UTC; `updated_at` nullable; `messages` nullable (populated only by Get).
  - `SessionWithMessages`: `Session` with non-null `messages`.
  - `SessionList` (required `sessions`, `count`, `total`): `prev` and `next` (integers or null).
  - `FollowUpMessageResponse`: `Session` plus `user_message_id` and `assistant_message_id` (required).
  - `Message` (required `id`, `role`, `markdown_content`, `created_at`): `role` enum `user` | `assistant`.
  - `SessionStatus`: `running`, `idle`, `follow_up_running`, `failed`, `cancelled`.
  - `ThinkingMode` (spec default `auto`): `default` (current; thorough RCA scaled to request); `lightning` (current; quick first pass); `auto` (deprecated → `default`); `deep` (deprecated → `default`); `fast` (deprecated → `lightning`).
  - Response header `X-Traversal-Thinking-Mode`, e.g. `requested=deep; resolved=default; deprecated=true`.
  - Orgs whose web app shows **Auto / Fast / Deep** labels: API accepts only `auto`, `deep`, `fast`; `default` or `lightning` returns `400`; omitting runs as `auto` (a deep investigation). Part C.
- Lifecycle: `POST` create → `running`; `running` → `idle` (complete), `failed` (error or timeout), `cancelled`; `idle` + follow-up → `follow_up_running` → `idle` / `failed` / `cancelled`; `cancelled` → `follow_up_running` only if a person stopped it. Terminal: `idle`, `failed`, `cancelled`.
- Errors specific to Sessions: `404` session missing or other org (checked before stream opens); `409` follow-up not allowed (`running`, `follow_up_running`, `failed`, or cancelled other than by a person); `429` concurrency limit.
- Example in sources: curl create with `thinking_mode: default` and `idempotency_key`; Python `requests` example with `stream=True`, `timeout=(10, 30)`.

- **SSE stream** `GET /v1/sessions/{session_id}/events` (T2 SSE section; changelog [51]):
  - Request headers: `Authorization: Bearer ...`, `Accept: text/event-stream`. Response headers: `Cache-Control: no-cache, no-transform`; `X-Accel-Buffering: no`.
  - Named event: **`status`**, `data:` a `Session` JSON with `messages: null`. Sent immediately on connect and on every status change.
  - Keepalive: SSE comment `: keepalive` every **15 seconds** while `running` or `follow_up_running` with no status change; clients ignore it.
  - Stream closes after a terminal status (`idle`, `failed`, `cancelled`). Then `GET` the session for messages.
  - Reconnect: if closed before terminal, reconnect to the same endpoint; first event reports current status; no `Last-Event-ID` needed.
  - Client tip: read timeout above 15 seconds.
  - Polling fallback: `GET` the session at a steady interval (**5 s** default) until status is not `running` or `follow_up_running`.
  - Only one named event and one comment are documented. Webhook events: none documented.

- **Knowledge Files API** (`/v1/knowledge/files`; changelog [48], [29]):
  - Roots: `user_generated/` (runbooks, architecture notes, service catalogs, reference) and `skills/` (each skill a directory with `SKILL.md` and optional files). Traversal-generated Wiki and agent Memories are **not** exposed. Paths outside the roots: `400`.
  - Path rules: case-sensitive; `/` separators; relative; no `.` or `..`; no control characters; max **900 UTF-8 bytes** total, **255 bytes** per segment.
  - Formats (extension → accepted `Content-Type`): `.md`/`.markdown` → `text/markdown`; `.txt` → `text/plain`; `.csv` → `text/csv`; `.tsv` → `text/tab-separated-values`, `text/tsv`; `.json` → `application/json`; `.yaml`/`.yml` → `application/yaml`, `application/x-yaml`, `text/yaml`; `.pdf` → `application/pdf`. `application/octet-stream` accepted (type inferred from extension). Mismatch → `415`. `Content-Encoding` other than identity (e.g. `gzip`) → `415`.
  - Body: raw bytes (not JSON or multipart); maximum **10 MiB (10,485,760 bytes)**; over → `413`.

| # | Method and path | operationId | Notes | Responses |
|---|---|---|---|---|
| 1 | `GET /v1/knowledge/files` | `listKnowledgeFiles` | Query `prefix` (must be `user_generated`, `skills`, or a path under one), `page` (default 1, min 1), `limit` (default 50, min 1, max 100). Ordered by path | `200` KnowledgeFileList; `400`, `401`, `403`, `405`, `500`, `503` |
| 2 | `GET /v1/knowledge/files/{file_path}` | `getKnowledgeFile` | Metadata | `200`; `400`, `401`, `403`, `404`, `405`, `500`, `503` |
| 3 | `PUT /v1/knowledge/files/{file_path}` | `upsertKnowledgeFile` | Create or replace; headers `If-None-Match: *` (create only), `If-Match` (ETag or `*`), `Content-Type` (required) | `201` created (with `Location`, `ETag`); `200` replaced (`ETag`); `400`, `401`, `403`, `404`, `405`; `409` (conflict after retry); `412`; `413`; `415`; `500`, `503` |
| 4 | `DELETE /v1/knowledge/files/{file_path}` | `deleteKnowledgeFile` | Optional `If-Match`; unconditional retries one race | `204`; `400`, `401`, `403`, `404`, `405`, `409`, `412`, `500`, `503` |
| 5 | `GET /v1/knowledge/files/{file_path}/content` | `downloadKnowledgeFile` | Raw bytes; `If-None-Match` with ETag → `304` | `200` (headers `Content-Disposition`, `Content-Length`, `ETag`, `Cache-Control: private, no-cache, must-revalidate`, `X-Content-Type-Options: nosniff`); `304`; `400`, `401`, `403`, `404`, `405`, `409`, `500`, `503` |

- `KnowledgeFile` (required `path`, `content_type`, `size_bytes`, `sha256`, `etag`, `created_at`, `updated_at`); `sha256` pattern `^[0-9a-f]{64}$`. `KnowledgeFileUpsert` adds `created` (boolean). `KnowledgeFileList` (`files`, `count`, `total`, `prev`, `next`).
- Example create response: `path`, `content_type` `text/markdown`, `size_bytes` 2841, `sha256`, `etag`, `created_at`, `created: true`.
- ETag rules: create only if unused (`If-None-Match: *`); replace only the version read (`If-Match` with etag); `If-Match: *` replaces only if the path exists; delete with `If-Match`; download caching with `If-None-Match`. ETags are opaque.
- Skills: upload `SKILL.md` first (`If-None-Match: *`), then supporting files to the same directory; `SKILL.md` requires YAML frontmatter with unique `name` and `description`; invalid frontmatter or duplicate name → `400` (`invalid_argument`); name already taken → `409` (`conflict`). Example skill `checkout-triage`.
- Knowledge-specific errors table: 400 invalid path/root/frontmatter; 404 missing or hidden; 409 concurrent write or name taken; 412 stale `If-Match`, moved file, `If-Match` on missing path, failed `If-None-Match`; 413 >10 MiB; 415 unsupported or mismatched type or encoding.

- **Event logs (beta)** `GET /v0/event-logs` (operationId `listEventLogs`; T2 Event logs area):
  - Beta; `x-excluded: true` (not in public docs); Admin only; rate limit **100 requests per minute**; newest first.
  - Query: `type` (`EventLogType`), `start_time` (inclusive, ISO-8601 UTC), `end_time` (exclusive; must be greater than start_time), `page` (min 1), `limit` (1–100).
  - Responses: `200` EventLogList; `400`, `401`, `403`, `429`, `500`.
  - `EventLogType`: `integrations.create`, `integrations.update`, `integrations.delete`, `api_keys.create`, `api_keys.delete`, `users.invite_sent`, `users.invite_accepted`, `users.role_granted`, `users.archive`, `auth.login`, `auth.logout`, `sessions.create`, `sessions.update`, `sessions.delete`. New values may be added.
  - `EventLog` (required `id`, `time`, `type`, `user_id`, `user_email`, `data`): `id` integer; `user_id` and `user_email` nullable for system or deleted users; `data` is a snapshot for lifecycle events and a `{field: {old, new}}` diff for `.update` events.
  - `EventLogList` (`event_logs`, `count`, `total`, `prev`, `next`).

- **Usage and rate limits summary (Traversal):** Sessions concurrency 15; event logs 100/min. No other rate limits are stated (T2 Part 1 item 11). Service-account session activity viewable for the last **seven days** (changelog [32]).

#### A5.2 Resolve REST API (`agent.resolve.ai/api/v1`)

- **Resolve** (R: resolve-02 §12.3):
  - Purpose: query investigations and Satellite metadata from scripts, dashboards or HTTP clients; coding agents should use plugins or MCP.
  - Auth: `Authorization: Bearer <token>` on all requests. Personal token recommended (actions attributed to the user), from **User menu > API Tokens**; org token from **Admin > API Tokens** for shared scripts.

| # | Method and path | Role / token | Params and body | Response and errors |
|---|---|---|---|---|
| 1 | `GET /api/v1/satellites` | Token whose **creator is currently admin** | `limit` (integer 1–200, default 100), `cursor` (UUID, from `nextCursor`), `from` and `to` (ISO 8601 datetime with timezone; `from` earlier than `to`; keep same filters on next page) | `satellites[]` with `id` (UUID), `satelliteGroupId`, `hostName`, `firstSeenAt`, `lastSeenAt`, `lastConfigChangeAt` (null if none), plus top-level `nextCursor`. Rate limit **120 requests per minute per token**; `429` with `Retry-After` (seconds). Retention 30 days after last observation |
| 2 | `POST /api/v1/investigations` (base `https://agent.resolve.ai`) | **Personal token only**; org token → `401` | Body: exactly one of `source` (free text) or `alertId` (`alert.id` of an ingested alert) | `202 Accepted` immediately; response `canvasId`, `canvasUrl` (`https://agent.resolve.ai/canvas/<id>`). `400` (not exactly one, or event not an alert), `401` (org token), `404` (`alertId` not found) |
| 3 | `GET /api/v1/investigations` | Token | `startTime` (default 1 hour ago), `endTime` (default now), `cursor`, `label.*` (e.g. `label.service_name=checkout-api`; AND-ed) | `investigations[]` (`canvasId`, `name`, `alert {id, name, labels}`, `createdAt`), `nextCursor`. Example lookup: `label.number=INC12345678` |
| 4 | `GET /api/v1/investigations/:canvasId` | Token | path `canvasId` | `canvasId`, `name`, `status` (example `stopped`), `isComplete`, `reportFinishedAt`, `mttrMetrics` (null while running), `reports[]` (`filePath` e.g. `/problem.md`, `/status_update.md`; `versions[]` with `versionId`, `createdAt`, `content`) |

- Poll Get Investigation until `isComplete` is `true`. `canvasUrl` is the link to paste into ServiceNow work notes (example).
- `mttrMetrics`: milestones `firstHypothesis`, `convergedRca`, `investigationEnd`; each has `at` and `elapsedSeconds` (excludes time waiting on humans); `measured` true when from report revision history. `investigationEnd` always present; if `measured` is true `convergedRca` is present; `firstHypothesis` may be absent. Example average-time-to-RCA `jq` script in source.
- Known report file types: problem summary, status updates, theories.
- Not documented: pagination size for investigations; full status enum (only `stopped` shown).

#### A5.3 Resolve Audit Logs API

- **Resolve** (R: resolve-02 §2.2–§2.7):
  - Endpoint `GET https://api.app0.resolve.ai/audit_logs/:orgId` (`orgId` string, required).
  - Auth: API token from **API Tokens** (`https://agent.resolve.ai/admin/api-tokens`, sidebar **API Tokens**) → **Create API Token** → name → copy (shown once) → **I copied the token!**. Header `Authorization: Bearer <token>`. Admin role requirement not stated.

| Query | Type | Description |
|---|---|---|
| `start` | string | ISO 8601 start |
| `end` | string | ISO 8601 end; exclusive upper bound |
| `limit` | string (described as 1–1000) | max 1000, default 1000; type conflict flagged |
| `category` | string | `actions` or `tool_permissions` |
| `activity_type` | string | e.g. `action_approved` |
| `action_id` | string | one action's events |
| `team_id` | string | one team |

- Filters combine with AND. Time rules: both omitted → last 24 hours; only `start` → `end` = start + 1 day; only `end` → `start` = end − 1 day; maximum range **7 days**; `start` before `end`; violations → `400`.
- Errors: 400 invalid or missing range, malformed date, range over 7 days; 401 missing or invalid Bearer; 404 org not found; 500.
- Pagination: newest to oldest; response `{ "logs": [ { "timestamp": "...", "log": { ... } } ], "end_before": "..." }`. Send `end_before` as `end` on next request; continue until **no** `end_before` (do not stop on short page). Duplicates possible: dedupe with `event_id`.
- Categories: `actions` (one event per step); `tool_permissions` (one per save). Action activity types: `action_requested`, `action_approved`, `action_approval_denied`, `action_rejected`, `action_expired`, `action_execution_started`, `action_executed`, `action_failed`. Tool-permission types: `tool_permissions_updated`, `task_tool_permissions_updated`, `resolve_action_settings_updated`.
- Event fields: `event_id`, `time` (UTC), `category`, `activity_type`, `organization_id`, `actor {type: user|agent|system, id, email, surface: web|slack|msteams, platform_id, display_name}`; action fields `action_id`, `tool`, `integration_instance_id`, `integration_key`, `integration_name`, `permission` (`needs_approval`|`always_allow`), `granting_action_id`, `source_kind` (`chat`|`issue`|`alert`), `source_id`, `team_id`, `task_id`, `credential_used` (`shared`|`user`), `provider_login`, `outcome` (`applied`, `no_op`, `not_applied`, `partially_applied`, `unknown`).
- Tool-permission `changes[]`: `scope` (`organization`|`team`|`task`), `team_id`, `tool_kind` (`built_in`|`mcp`), `tool`, `from`/`to` (`permission` blocked/needs_approval/always_allow, `runs_as: approver`; `null` = inherits); `changes_truncated` (over 200 tools); `team_access_changes`; `cli_command_policy_changed`; `other_settings_changed`.
- Excluded: what was sent to the tool, what came back, and the reason (use Action History).
- Retention: **30 days** on the API. Integration Access Logs are not in the API (Satellite stdout/stderr or OTLP only).
- OCSF 1.5.0 classes: Authentication 6001, Authorization 6002, API Activity 6003 (samples in source).
- SIEM export procedure: 7-day windows, follow `end_before`, de-duplicate on `event_id`, run on schedule.

#### A5.4 Resolve Teams API (`agent.resolve.ai/api/v1`)

- **Resolve** (R: resolve-02 §10):
  - Preview; enable per org via `help@resolve.ai`. Until enabled every endpoint returns `403` `api_disabled`.
  - Scope: name and description (read/write); membership: directory group bindings and additional members (read/write); communication channels Slack and MS Teams (read/write); alert filters (**read only**; a write containing them returns `400` `unsupported_section`).
  - Auth: `Authorization: Bearer`; token created by an org admin at **Admin > API Tokens**; token decides the org; token acts with creator's current roles (creator deactivated → 401; creator not admin → 403).

| Method and path | Purpose | Required headers | Success |
|---|---|---|---|
| `GET /teams` | List (`id`, `displayName`, `version`), paged: `limit` default 100, max 500; `cursor` from `nextCursor` (null on last page) | none | 200 |
| `GET /teams?displayName=<name>` | Find by exact name | none | 200 |
| `POST /teams` | Create (body `schemaVersion`, `spec.displayName` required, optional `description`, `membership`) | none | 201 with `ETag`, `Location` |
| `GET /teams/{id}` | Read | none | 200, `ETag` |
| `PATCH /teams/{id}` | Update sections sent; `?dryRun=true` previews | `If-Match` | 200, new `ETag` |
| `DELETE /teams/{id}` | Delete | `If-Match` | 204 |
| `GET /groups` | Find directory groups to bind; filters `provider` (`SCIM`, `PAGERDUTY`, `IRM`, `ROOTLY`, `DATADOG`, `INCIDENT_IO`), `name`, `providerId`, `integrationInstanceId`; response `id`, `provider`, `integrationInstanceId`, `providerId`, `name`, `memberCount` | none | 200 |
| `GET /integrations?integrationKey=slack` | Connected integrations and their IDs | none | 200 |

- Team document: `id` (never changes), `version` (changes every change; also `ETag`), `schemaVersion` (`1`), `spec.displayName` (unique; required on create), `spec.description`, `spec.communicationChannels.channels[]` (`key.integrationInstanceId` + `key.slack.channelId` or Teams `conversationId`; `purposes` e.g. `ALERTS`), `spec.alertFilters` (read only), `spec.membership` (`groupBindings[]` `{groupId, role}`; `additionalMembers[]` `{email, role}`).
- Create: without `membership`, token creator joins as admin; with `membership` the roster is the entire team. `409` `name_conflict` with `details.existingTeamId`; retried creates never duplicate.
- PATCH: send only sections to change; a sent section replaces it completely; `If-Match: "<version>"` required; `dryRun` returns `dryRun: true` and `changes` per section; ETag unchanged on dry run; dry run does not check everything. Pending Resolve proposals touching the same parts are replaced and listed in `supersededProposals`.
- Membership: roles `MEMBER` or `ADMIN` (open strings); bound-group and additional-member users get the higher role; a second bound group with role `ADMIN` makes admins directory-managed and removes additional admins; sending `membership` replaces all; empty lists remove.
- Concurrency: stale version → `412` `stale_version` with `details.currentVersion`; missing `If-Match` → `428` `precondition_required`. Version changes on any source change but not on group joins or leaves.
- Errors:

| Status | `code` | When |
|---|---|---|
| 400 | `invalid_input` | Body or parameter invalid; `details` field errors |
| 400 | `unknown_email` | Additional member email matches no user; nothing written; `details` lists all |
| 400 | `unsupported_section` | Write contains read-only section (`alertFilters`) |
| 401 | `unauthorized` | Token missing, invalid or expired |
| 403 | `forbidden` | Token creator not an org admin |
| 403 | `api_disabled` | Not enabled for org |
| 404 | `not_found` | No such team or group in the org |
| 409 | `name_conflict` | `details.existingTeamId` |
| 412 | `stale_version` | `details.currentVersion` |
| 428 | `precondition_required` | `If-Match` missing |
| 429 | `rate_limited` | Wait `Retry-After` seconds |

- Error body: `{ "error": "<message>", "code": "<code>", "details": { ... } }`.
- Limits: reads **600 per minute per token**; writes **120 per minute per token**; teams per page 100 default / 500 max; communication channels per team **50**; group bindings per team **2** (one per role); additional members per team **500**.
- Compatibility: send `schemaVersion` on every write; responses may include unknown fields (ignore); **requests with unknown fields are refused**; enum values are open strings; breaking changes only under `/api/v2`.

#### A5.5 SCIM 2.0 directory API (Resolve)

- **Resolve** (R: resolve-02 §7.3–§7.7):
  - Base URL `https://api.app0.resolve.ai/scim/v2/i/<connection-id>` (use exactly as shown; Okta needs no suffix). Entra variant appends `?aadOptscim062020` (with or without accepted).
  - Credentials: **Admin > Authentication** → **Directory provisioning (SCIM)** → **Generate SCIM credentials**: base URL + SCIM token (shown on create or rotate only). **Rotate** (old token works 24 hours) and **Revoke** (immediate).
  - Endpoints: `/Users` and `/Groups`: list, create, read, replace, update, delete. `/ServiceProviderConfig` and `/Schemas`: read. Not supported: bulk, sorting, password changes.
  - Paging: default 100; max 200.
  - Accepted filters only: `/Users`: `userName eq "value"` (`externalId eq` not supported); `/Groups`: `displayName eq "value"` or `externalId eq "value"`. Other filters → explicit error.
  - Refused push: "Email domain is not configured for this SCIM connection." Exact domain match, no subdomains. Shown as **Sync needs attention** on **Admin > Authentication**.
  - Attribute mappings: `userName` (Okta `user.email`; Entra `mail`, not the default UPN; required), `givenName` (`user.firstName` / `givenName`), `familyName` (`user.lastName` / `surname`), `active` (Entra account enabled). Entra users with empty `mail` refused.
  - Deactivation: set inactive or delete freezes or tombstones and ends sessions; re-creation restores.

#### A5.6 Inbound webhooks and triggers (Resolve and Traversal)

- **Resolve Alert Webhooks** (generic) (R: resolve-04 §2.1):
  - Admin > **Integrations** > **Alert Webhook** > **Add Connection** → Name → **Save** → reopen → **Edit** → **Webhooks** → `+` → shows endpoint URL and token.
  - Monitor POSTs with `Authorization: Bearer <ingestToken>` or query `?token=<ingestToken>`.
  - Template (LiquidJS with custom filters) must output AlertEvent JSON: required `id`, `time` (ISO 8601), `action` (`fire`, `warn`, `resolve`); optional `name`, `summary`, `description`, `sourceUrl`, `labels`, `isHighPriority`, `threshold`, `metadata`, `attribution {entityKey, confidence}`. Context `webhook` (payload) and `now`. Filters: `to_number`, `to_boolean`, `iso8601`, `regex_extract`, `json`, `default`, `hash`, `date`, `truncate`. Loops discouraged (templates with loops cannot be health-checked).
  - Enable with **Enable Integration**. Validation tool and sample-payload testing "Coming Soon".
- **Alertmanager**: Alert Manager integration → **Edit** → **Webhooks** → `+` → **Save**; generated receiver configuration (R: resolve-04 §2.2).
- **Splunk alert webhooks** and vendor-specific webhooks (R: resolve-04 §2.3–§2.4).
- **Datadog**: Resolve token `Monitors` under **Webhooks** → paste into Datadog Webhooks integration (R: resolve-05-site-product-1.md, Datadog integration page).
- **Incident channel auto-join webhook** (`POST` with bearer token and channelId body) and **Teams incident webhook** (`channelId` or `chatUrl`) (R: resolve-01 §4.2–§4.3).
- **Traversal:** no inbound webhook endpoints documented; "Webhook events: none" for Sessions (T2 Part 1 item 11). Outbound Slack `incoming-webhook` scope used when no WebSocket is active (T: traversal-01 §8.10).

#### A5.7 Streaming and progress

- **Traversal:** SSE on `GET /v1/sessions/{id}/events` (A5.1). Web app: live chain-of-thought streamed in Slack and Teams (T: traversal-05 §5.2).
- **Resolve:** no SSE endpoint documented on the REST API; MCP `stream_command` runs a curl that reads live progress (A4.1). Resolve's MCP client may use "HTTP with SSE" to connect to external servers (A4.3).

#### A5.8 OpenAPI and developer references

- Traversal: OpenAPI 3.1.0 document; tag descriptions: Sessions "Create, list, retrieve, and continue investigation sessions."; Knowledge Files "List, upload, download, and delete customer-authored agent knowledge."; `llms.txt` at `traversal.com/llms.txt` and `docs.traversal.com/llms.txt` (T: traversal-05 §5.5; T2).
- Traversal docs search: `https://docs.traversal.com/.well-known/search?q={query}` (documentation metadata, not product API) (T: traversal-01 §0.1).
- Resolve developers index (order): AI Assistant Plugins; Resolve MCP Server; Resolve REST API; Teams API (R: resolve-02 §14).
- Resolve plugin GitHub repo: `resolve-ai-oss/resolve-ai-plugins` (R: resolve-02 §13.1).

---

### A6. Coding-agent plugins

#### A6.1 Resolve plugin `resolve-ai`

- **Resolve** (R: resolve-02 §13.1; resolve-05 §7.8–§7.10; resolve-08 blog "Resolve AI Extends Production Context to Coding Agents", 2026-09-01):
  - Hosts: Claude Code, Codex, Cursor, Devin. Pricing page also lists plugins for Slack, Cursor, Anthropic and OpenAI (R: resolve-05 §6 pricing).
  - Repo `resolve-ai-oss/resolve-ai-plugins` (also Claude community marketplace `claude-community`).
  - Authentication: OAuth. First connect discovers Resolve OAuth and prompts sign-in to the org. No API key for normal plugin use. Non-plugin users: MCP server page.
  - Install paths:

| Host | Install steps |
|---|---|
| Claude Code, option 1 | `/plugin marketplace add anthropics/claude-plugins-community`; `/plugin install resolve-ai@claude-community`; restart; `/mcp`; authenticate |
| Claude Code, option 2 | `/plugin marketplace add resolve-ai-oss/resolve-ai-plugins`; `/plugin install resolve-ai@resolve-ai-plugins`; restart; `/mcp`; authenticate |
| Codex | `codex plugin marketplace add resolve-ai-oss/resolve-ai-plugins`; `codex plugin add resolve-ai@resolve-ai-plugins`; `codex mcp login resolve`; restart; `/mcp` shows `resolve` |
| Cursor, option 1 | Cursor marketplace listing `cursor.com/marketplace/resolve-ai`, **Add to Cursor**, or `/add-plugin resolve-ai`; enable; authenticate |
| Cursor, option 2 | Cursor Dashboard → Plugins → add team marketplace from repo URL; assign distribution groups; install `resolve-ai`; restart; `resolve` in Settings → MCP |
| Devin, web | Customize → Plugins; scope **Myself** (or admin picks org); **Add plugin** → **From repository**; repo `resolve-ai-oss/resolve-ai-plugins`, subdirectory `plugins/devin/resolve-ai`; **Connect** |
| Devin, CLI | `devin plugins install resolve-ai-oss/resolve-ai-plugins#plugins/devin/resolve-ai`; `devin mcp login resolve` |

- Devin: do not also add Resolve under **MCPs** (second server). Devin skills run as `/resolve-ai:<skill>` (e.g. `/resolve-ai:overview`). Devin CLI install also adds the plugin to Devin Cloud sessions. Org install: each person signs in with own account.
- Continue in Devin: from an investigation or chat, **Continue in…** → **Devin** → copy prompt; same picker on Slack alert reports as **Open in…**; Devin loads with `get_investigation`.
- Skills (13) (R: resolve-02 §13.1):

| Skill | Use |
|---|---|
| `alerts` | List and filter firing alerts by team, time range, label, severity, auto-investigation status |
| `ask` | Ask in a new chat or follow up in an existing chat or investigation |
| `apply-fix` | Translate root-cause findings into local code changes and a PR |
| `chats` | List recent chats; see which are running |
| `create-skill` | Write or tune a skill for the plugin |
| `demo` | Guided tour using live data |
| `feedback` | Capture a verdict on an investigation, chat answer or product |
| `help-resolve` | Explain Resolve and route to a workflow |
| `investigate` | Open an existing investigation or start a new RCA |
| `investigations` | List and filter by team, run type, use case, time range |
| `overview` | Snapshot of investigations, alerts and chats |
| `prod-context` | Pull production context before a risky change |
| `steer` | Send a finding, hypothesis or directive into an active investigation |

- Invocation: Claude Code namespaced `/resolve-ai:<skill>` (e.g. `/resolve-ai:investigate`, tour `/resolve-ai:demo`); Claude Code also picks a skill from intent (R: resolve-05 §7.8). Cursor tour `demo` (R: resolve-05 §7.10). Codex skills named: `investigations`, `chats`, `ask`, `apply-fix`, `demo` (R: resolve-05 §7.9).
- Codex: after `apply-fix`, Codex applies changes, runs validation tools and prepares a PR; `/review` inspects the change before commit (R: resolve-05 §7.9).
- Cursor skill descriptions: `prod-context`, `overview`, `alerts`, `investigate`, `steer`, `apply-fix`, `investigations`, `chats`, `ask` (R: resolve-05 §7.10).
- Blog summary (2026-09-01): available for Cursor, Claude Code, Codex; PR creation needs GitHub connected; Linear update and Slack summary from CLI fix; SKILL.md syncing from user repos; "Any agent that supports MCP or HTTP can call it directly" (R: resolve-08 §17).
- Webinar on coding agents, 2026-09-17 (R: resolve-08 §17; resolve-09 coding-agents webinar: `@resolve` in Cursor, Claude Code or Codex CLI).
- ChatGPT and VS Code: not documented for Resolve.

#### A6.2 Traversal coding-agent connections

- **Traversal** has no plugin skill catalogue in the sources. Coding agents connect through the MCP server (A4.2). Documented per-client setups: Claude Code, Claude web/desktop, Codex, Cursor, OpenCode, ChatGPT, VS Code and other streamable-http clients (T: traversal-01 §10.4).
- OpenCode is the only documented plugin: `@traversal/opencode` (adds MCP server and skills; requires OpenCode 2; single-tenant or BYOC: see GitHub plugin guide) (T: §10.4).
- Claude Code example session: "MCP: traversal connected"; user asks to restore cart-api's DB pool and check production before committing; Traversal returns "Safe to merge" (T: traversal-05 §5.4).
- Traversal Code Resilience: MCP flow with tools `traversal - investigate`, `traversal - get_findings`, `traversal - recommend` in a marketing demo (T: traversal-05 §3.4.1; names differ from A4.2).
- Upgraded Traversal MCP carries context from any Worker session (incident, flagged deploy, PR review) into Claude Code and Cursor (T: traversal-09 §13.2).

#### A6.3 Outbound Devin MCP (note)

- Devin connection by MCP: the Devin MCP server at `https://mcp.devin.ai/mcp` is a Resolve **outbound** integration (A4.3), not a Resolve plugin for Devin. Both directions are documented separately.

---

### A7. Admin plugin (Resolve only)

- **Resolve** `resolve-ai-admin` (R: resolve-02 §13.2):
  - Companion for administrators who manage integrations. No MCP server of its own; reuses the `resolve-ai` plugin's `/mcp/v2` connection; hands off to the `ask` skill. **Install `resolve-ai` first.**
  - Prerequisite: admin role in Resolve; OAuth sign-in.
  - Functions: connect a new data source (route vendor name, e.g. Datadog, ClickHouse, ServiceNow, to SaaS REST API, satellite-backed config, or UI/OAuth flow); diagnose failing or quiet integrations (unhealthy, missing data, not auto-investigating); edit Satellite Helm `values.yaml` with schema walk-through.
  - Skills (3): `create-integration`, `debug-integration`, `satellite-configs`.
  - Install: Claude Code `/plugin install resolve-ai-admin@resolve-ai-plugins` (repo marketplace only); Codex `codex plugin add resolve-ai-admin@resolve-ai-plugins`; Cursor from the team marketplace after `resolve-ai`; Devin web (`plugins/devin/resolve-ai-admin`); Devin CLI `devin plugins install resolve-ai-oss/resolve-ai-plugins#plugins/devin/resolve-ai-admin`.
- **Traversal:** no admin plugin documented. Admin functions are in the web app (A1.9–A1.13) and the Admin-only API endpoints (A5.1 event logs).

---

### A8. CLI surfaces

- **Resolve** (R: resolve-02 §11.1, §13; resolve-07 blog 1 "delegate-oncall"; resolve-08 §17):
  - No standalone Resolve CLI binary is named in the sources. "Surfaces: Slack, MS Teams, Resolve UI, CLI, and inside your own agents over MCP" (blog, 2026-07-02). "Call Resolve from Slack, your CLI, your IDE, or another agent" (R: resolve-05 §3.1). Command-line usage is through the plugin skills and MCP tools (A6, A4), and "start a new one from the CLI" in the plugin post (R: resolve-08 §17). The CLI command syntax is not documented.
  - Slack command surface: `/resolve list-channels`; `/add` (invite app to channel) (R: resolve-02 §11.1).
  - Teams bot text commands: `@ResolveAI configure | subscribe | unsubscribe | list` (A3.1.3).
  - Helm and kubectl commands are Satellite install steps, not product CLI (R: resolve-03).
- **Traversal:**
  - No CLI documented. A launch post states "API, SDK, CLI, webhooks: none" as product details in the group (T: traversal-06 "blog-1" coverage notes).
  - Chat-based command surfaces: Slack `/traversal …` commands (A2.2.1) and Teams `@Traversal …` commands (A3.2).
  - Connector and Processor install commands (Helm, Docker) are deployment steps (T: traversal-03 §2.3–§2.4).


---

## Part B — Side-by-side comparison table

| Area | Resolve | Traversal |
|---|---|---|
| Web app host | `agent.resolve.ai` (sign-in `app0.resolve.ai`) | `app.traversal.com` |
| Web entry point | Sidebar **Investigations** with tabs **Investigations** and **Alerts** | **Investigations** composer with depth selector; **Workers** console |
| Alert automation setup | Team > Settings > On-call and Investigations > Alerts > Add filter; levels Off / Investigate / Handle pages; modes Adaptive / Triage / Always deep | Alert Workers (public beta); auto-deploy rules by channel name; Alert Intelligence per channel |
| Incident channel start | Name pattern (`inc-*`), auto-join webhook, or @mention in channel | Channel-join trigger (name, topic, description in Slack; name or description in Teams); Incident Worker deploy; auto-deploy (public channels) |
| Slack install entry | `agent.resolve.ai/integrations/slack/connect` → **Install Application** | Integrations → Slack → **Add to Slack** |
| Slack scopes | 29 bot + 1 user required; 2 optional | 23 tokens in 13 rows (incl. `incoming-webhook`) |
| Slack commands | `/resolve list-channels`, `/rca` in thread, `/add` (invite) | `/traversal help`, `register-trigger`, `show-triggers`, `show-channel-triggers`, `worker start`, `worker stop`, `alert-summary` |
| Teams bot commands | `configure`, `subscribe`, `unsubscribe`, `list`; `/incident` in group chat | `register-trigger`, `show-triggers`, `show-channel-triggers`, `worker-start`, `worker-stop` |
| Teams install | Marketplace; admin consent; add to channel or group chat; **Configure Channel** card | `.zip` package; admin upload; RSC on add; package 1.6.0 for private channels; **Connect to Traversal** |
| Incident model | Thread / group chat / channel per incident (org-wide setting) | Worker joins incident channel; private chat Worker per channel |
| MCP endpoint | `https://agent.resolve.ai/mcp/v2`, stateless streamable HTTP | `https://api.traversal.com/mcp`, streamable HTTP |
| MCP auth | OAuth; personal or org bearer token | OAuth sign-in; MCP key, API key or service-account key |
| MCP tool count | 11 (v2) + 5 legacy | 11 (5 investigations, 2 knowledge, 4 Workers) |
| MCP follow-up | `ask`, `steer_investigation`, `reply` (legacy) | `investigate` with `follow_up_session_id` |
| MCP long-run progress | `stream_command` (curl, watch token) | `wait_seconds` then `session_id`; `read_investigation` waits |
| REST base | `https://agent.resolve.ai/api/v1` (Satellites, investigations); `api.app0.resolve.ai` (Audit Logs, SCIM); `agent.resolve.ai/api/v1` (Teams API) | `https://api.traversal.com/v1` (Sessions, Knowledge Files); `/v0` event logs (beta) |
| REST auth | Bearer; personal token recommended; org token for shared scripts (investigation trigger needs personal) | Bearer; personal, service-account or MCP key (MCP key not for REST) |
| Create-investigation API | `POST /api/v1/investigations` with `source` or `alertId`; `202`; `canvasUrl` | `POST /v1/sessions` with `input`, `idempotency_key` required; `201` or `200` |
| Follow-up API | Not documented for REST (MCP `ask` / `steer_investigation`) | `POST /v1/sessions/{id}/messages` → `202` |
| Streaming | No SSE endpoint; MCP `stream_command` | SSE `GET /v1/sessions/{id}/events`; event `status`; keepalive 15 s |
| Polling interval | Not documented | 5 s default (SSE fallback) |
| Rate limits (documented) | Satellites list 120/min per token; Teams API 600 reads and 120 writes per min per token; chat 1 msg/s and 5/min per user, 2/s and 30/min per bot, 500/min per org; Audit Logs and SCIM: not stated | Sessions 15 concurrent running (429); event logs 100/min; others not stated |
| Pagination | Audit Logs `end_before` cursor (newest first); investigations and Teams `nextCursor`; SCIM page size (default 100, max 200) | Sessions `page` and `limit` (no max); Knowledge `page` and `limit` (default 50, max 100); event logs `page` and `limit` (max 100) |
| Error envelope | Teams API: `{error, code, details}`; Audit Logs and SCIM error bodies not documented beyond status codes | `{error: {code, message, retry_after}}` with 11-code enum |
| Concurrency control | Teams API `If-Match` (version ETag), `412 stale_version`, `428` | Knowledge `If-Match` / `If-None-Match`; Sessions idempotency key |
| Audit trail API | `GET /audit_logs/:orgId`; 7-day window; 30-day retention; OCSF 1.5.0 | `GET /v0/event-logs` (Admin, beta, excluded from docs) |
| Directory sync API | SCIM 2.0 `/scim/v2/i/<id>` (Users, Groups) | Not documented |
| Team/group API | Teams API: create, read, update, delete teams; bind groups; channels | Not documented; groups used in usage limits |
| Knowledge write API | Not documented (skills sync from Git) | Knowledge Files API: PUT, GET, DELETE, download; `user_generated/` and `skills/` |
| Coding-agent plugin | `resolve-ai` (Claude Code, Codex, Cursor, Devin); 13 skills; OAuth | No plugin catalogue; MCP per client; `@traversal/opencode` for OpenCode |
| Admin plugin | `resolve-ai-admin` (3 skills; admin role) | None documented |
| Approval model | Tool permission per tool: Blocked / Needs approval / Always allow; team and Task overrides | Action policy per action (org-wide): Blocked / Ask first / Always allow; 1-hour expiry |
| Approval channels | Web app, Slack, Teams (Teams deletes need approval) | Web app, Slack, Teams |
| Approval identity | Approver (GitHub App only) or shared credentials | Approver must be a user who can run investigations and use the connection; service accounts cannot approve |
| Action record | Action History (admin) + audit events | Activity tab (Time, Integration, Action, Investigation, Requested by, Status) |
| Feedback | Thumbs up/down; Analytics > Feedback | Feedback option (Slack); thumbs via reactions; Teams feedback not documented |
| Memory and learning | Feedback not auto-converted; Team Knowledge curated | Memories proposed and approved in web app or Slack thread; Knowledge Bank |
| Per-team/per-user controls | Team overrides, team Slack channels, team Members | Per-member, per-service-account, group and Worker limits; channel instructions |
| SSO | SAML 2.0 for Okta, Entra, Google (OIDC claimed, not documented) | Not documented in T1/T4 sources; single-tenant requires SSO (changelog [58]) |
| Analytics UI | Analytics > Feedback | Analytics page (Org Admins): usage, origin breakdown, CSV export |
| Worker concept | Background Tasks and Triggers (schedule, event, on demand) | Workers (Incident, Alert, Custom) in channels or web |
| Worker/Task destination | Slack channel or thread, DM, Teams conversation, or task page | Channel thread; web activity feed; private chat |
| Usage alerts (email) | Credit caps on Tasks; rate limits | Threshold emails (percent or credits, one per window) |

---

## Part C — Contradictions and unknowns

### C.1 Contradictions between sources

1. **Manual members with linked groups (Resolve, major).** `team-group-mapping` (R: resolve-02 §9.4, §9.6) says a linked team cannot have members added or removed by hand and linking removes hand-added people. `teams-api` (R: resolve-02 §10.5) allows `groupBindings` and `additionalMembers` together. Unresolved (R: resolve-02 §15.1).
2. **Admin keeps own access.** UI rule: a team admin cannot link a group that removes their own Admin role (R: resolve-02 §9.4). The API page has no such check (R: resolve-02 §15.2).
3. **Team group source list.** UI page: four sources (SCIM, PagerDuty, Grafana IRM, Rootly) (R: resolve-02 §9.1). API page adds Datadog and incident.io, and the `provider` filter lists them (R: resolve-02 §10.4, §15.3).
4. **Team Alerts tab location.** `agent.resolve.ai/teams` → Team → **Alerts** tab (R: resolve-02 §11.1) vs **Settings > On-call and Investigations > Alerts** (R: resolve-01 §2.2).
5. **Team Slack channel location.** Team settings > **Slack channels** (R: resolve-02 §11.1; resolve-01 §2.7) vs Team Configuration > **Workplace Collaboration Tools** (R: resolve-01 §10.2).
6. **Personal token name and path.** `User menu > Personal API Tokens` (MCP page), `User menu > API Tokens` (REST page), and "no API key needed" for the plugin (R: resolve-02 §15.12).
7. **MCP-only setup key.** Migration page tells users to set `RESOLVE_API_KEY` and points to the plugin page for generation; the plugin page has OAuth only (R: resolve-02 §12.2, §15.12). Key generation is undocumented.
8. **Org token and investigations.** REST: org tokens get `401` on `POST /api/v1/investigations` (R: resolve-02 §12.3). MCP: org token for "shared or service use", not stated whether `ask` or `start_investigation` accept it (R: resolve-02 §12.1, §15.14).
9. **Asker visibility in Teams vs incident-channel follow.** Teams reads only for the asker (R: resolve-02 §11.2) vs `ChannelMessage.Read.Group` letting Resolve follow an incident channel without a mention (R: resolve-02 §11.3). Unclear how they combine (R: resolve-02 §15.28).
10. **Slack vs Teams read scope.** Slack read tools have no asker restriction (R: resolve-02 §11.1); Teams has one (R: resolve-02 §11.2). Per-platform rule (R: resolve-02 §15.29).
11. **Integration Access Logs.** Audit page intro says three kinds through the audit stream; FAQ says Satellite-only (R: resolve-02 §2.1, §2.6, §15.5).
12. **Audit `limit` parameter.** Table says `string`; text says integer 1–1000 (R: resolve-02 §2.2, §15.24). OCSF field `event_time` vs `time` (R: resolve-02 §2.7, §15.23).
13. **Three API hosts.** `agent.resolve.ai` (REST, Teams API, MCP); `api.app0.resolve.ai` (Audit Logs, SCIM); `app0.resolve.ai` (SAML). Stated as facts (R: resolve-02 §15.22).
14. **SSO protocol.** "SAML and OIDC" (security FAQ) vs SAML 2.0 setup pages only (R: resolve-02 §3.5, §6.1, §15.4).
15. **Resolve Teams "Change events" status.** Coming soon for Teams (R: resolve-02 §11.2); Slack change-event channels are live (R: resolve-02 §11.1). Platform asymmetry, not a conflict.
16. **Traversal Teams auto-join of incident channels.** Launch post: Workers "automatically join any new incident channel in Teams" with nobody triggering them (T: traversal-08-blog-3 "Introducing Traversal for Microsoft Teams"). Docs: Teams channel-join triggers need a registered trigger and a name or description pattern; a Worker deploys on match (T: traversal-01 §9.3). Auto-deploy (§3.7.6) is public-channels only; channel-join triggers in Teams are not said to be public-only (T: traversal-01 §11.1 C8).
17. **Traversal trigger matching.** Slack channel-join match includes topic; Teams does not (T: traversal-01 §8.3, §9.3; C6).
18. **Traversal trigger administration.** Slack: only org admins register, view or delete triggers (T: §8.3). Teams: not stated (T: §9.3; C7).
19. **Traversal Teams feedback and memory cards.** Slack output has feedback and memory card (T: §8.6); Teams output list omits both (T: §9.5; C9). Slack memory approval shipped (changelog [46]); Teams not stated.
20. **Post-mortem location.** Proactive and manual post-mortems "in the channel" (T: traversal-01 §2.5.3) vs Worker posts "in a thread with a summary, 5 Whys…" (T: §2.5.3, §3.4.4; C1).
21. **Worker type labels.** Chat and Slack/Teams use **Alerts**; web deploy form uses **Alert worker** (T: traversal-01 §3.6.6, §3.7.3; C4).
22. **Traversal composer depth labels.** Docs: **Default** / **Lightning** in web app (T: traversal-01 §2.1.2). Mockups: **Now Auto**, **Fast**, **Fast Mode**, **Deep Mode** (T: traversal-05 §2.6, §5.1). API accepts `auto`, `deep`, `fast` for orgs on the older labels (T: traversal-02 Part 1 Sessions).
23. **Default `thinking_mode` when omitted.** Sessions page: `default` (T: traversal-02 Part 1, Sessions) vs same page note: `auto` (a deep investigation) for orgs on old labels; spec default `auto` (T: traversal-02 contradiction 1). Which applies to which org is not stated.
24. **Acceptance of `default` and `lightning`.** Changelog [10]/[53]: accepted; Sessions page: `400` for orgs on old labels; spec enum includes both (T: traversal-02 contradiction 2).
25. **Depth meaning over time.** `auto` default (July 20 changelog), `fast` as quick exploratory (July 20), renamed to `lightning` and `auto`/`deep` to `default` (Nov 11); "Lightning mode" introduced June 1 (T: traversal-02 contradiction 7; changelog [75], [10]).
26. **MCP default depth.** MCP calls default to `lightning` (T: traversal-01 §2.1.2, §10.2) and "lightning" is also the default for agent-to-agent work (changelog [10]). Consistent; listed for the record.
27. **MCP key vs REST API.** MCP key "works only with the MCP server, not the REST API" (T: traversal-01 §10.3; T2 Authentication). Changelog [81]: personal API keys authenticate with the API and the MCP server (T: traversal-02 contradiction 4).
28. **Service-account keys and MCP.** Changelog [32] and the 2026-10-07 entry: "Service-account keys support the Sessions API and Traversal MCP". Auth page: MCP is a separate personal-owner key type; spec: service accounts for Sessions and Knowledge only (T: traversal-02 contradiction 3).
29. **Read-only member and API/MCP access.** Changelog [4]: read-only members cannot run investigations via web, Slack, Teams, API or MCP. Sessions API requires `member` (T: traversal-02 contradiction 5). Inference only.
30. **MCP endpoint trailing slash.** Single-tenant or BYOC URL is org API URL with `/mcp/` (T: traversal-01 §10.1). Changelog [71]: endpoint works with or without a trailing slash (T: traversal-02 changelog [71]).
31. **MCP tool names and parameters.** Docs list `investigate`, `read_investigation`, `read_citation`, `list_investigations`, `product_feedback`, `list_knowledge`, `read_knowledge`, `list_workers`, `read_worker`, `read_worker_feed`, `send_to_worker` (T: traversal-01 §10.5). Demo transcript uses `traversal - investigate` with `question`, `diff`, `window` and tools `get_findings`, `recommend` (T: traversal-05 §3.4.1). Parameter list in docs is names only.
32. **Traversal usage page name.** `Settings → Usage & limits` (T: traversal-01 §7.2) vs `Settings → Usage` (changelog [18]).
33. **Knowledge Bank tab names.** Aug 24: Skills, Uploaded documentation, Memories, Auto-created (changelog [49]); Sep 15: Traversal Wiki, Memories, Uploaded docs, Skills (changelog [39]/T: traversal-05 §2.5). Renames over time; current names per docs.
34. **Visuals in Slack and Teams.** Docs: images in Slack and Teams SaaS only (T: traversal-01 §2.2.4, §8.12, §9.10). Changelog [11]: visuals appear as images in Slack and Teams without a deployment qualifier.
35. **Slack OAuth scopes.** Full list on the Slack docs page (T: traversal-01 §8.10); the T4 integration page lists no scopes (T: traversal-04 §8.1).
36. **Traversal Slack message in private channels.** Worker needs `@Traversal` invite for private channels (T: §3.7.2); Slack `channels:join` only for public (T: §8.10). Consistent; listed for the record.
37. **Resolve "Teams has no feedback" vs Teams feedback.** Resolve Teams: thumbs feedback in Slack documented; Teams not stated (R: resolve-02 §11.1). Gap, not conflict.
38. **Resolve Task override wording.** "for your Task" a user can only make a tool less permissive; "Admins can set any permission" (R: resolve-02 §1.6, §15.16). Non-admin scope not stated.
39. **Resolve admin for team overrides.** Admins change team overrides (R: resolve-02 §1.4); team admins link groups (R: resolve-02 §9.4). Unclear whether team admins can change tool permissions (R: resolve-02 §15.15).
40. **Action History retention.** Audit API 30 days (R: resolve-02 §2.7); Action History retention not stated (R: resolve-02 §15.27).

### C.2 Unknowns (not in sources)

- **Resolve MCP v2:** tool argument schemas; per-tool rate limits; OAuth token lifetime; watch-token lifetime in `stream_command` (R: resolve-02 §16).
- **Resolve REST:** investigation list page size and full status enum; whether `status` values beyond `stopped` exist; any REST endpoint for follow-ups or chats (R: resolve-02 §16).
- **Resolve Audit Logs:** activity-type catalogue for User Access Logs; full `actor.type` and `actor.surface` lists beyond those named; page-size statement beyond 1000 (R: resolve-02 §16).
- **Resolve Teams API:** `GET /groups` paging beyond `nextCursor`; ETag format beyond "opaque"; `GET /teams/{id}` example; preview end date; rate-limit headers beyond `Retry-After` (R: resolve-02 §16).
- **Resolve SCIM:** Entra unique identifier; PATCH behaviour on Groups; no SCIM for Google Workspace (R: resolve-02 §16).
- **Resolve Slack:** notification settings beyond **Proactively share insights**, **Catch up new participants** and **Auto-pin**; settings page not in sources (R: resolve-02 §16).
- **Resolve Teams:** rate, size and concurrency limits for Teams use; admin visibility of `list` (R: resolve-02 §16).
- **Resolve tool permissions:** which specific write tools default to Always allow (beyond the alert threshold example) (R: resolve-02 §16).
- **Resolve plugins:** minimum host versions (only a Claude Code screenshot version); ChatGPT and VS Code support; Devin skills list beyond `overview` (R: resolve-05-site-product-1.md, plugin pages; resolve-02 §13.1).
- **Resolve CLI:** no command syntax for any product CLI.
- **Traversal MCP:** argument schemas; `wait_seconds` default; full `mode` enum (T: traversal-01 §10.5, §11.2).
- **Traversal Sessions:** rate limits other than concurrency; `status` causes for `cancelled`; Knowledge Files list `prefix` default (T: traversal-02 Part 1 item 11).
- **Traversal API:** key format and prefixes; webhook events (none); SDK and CLI (none documented) (T: traversal-06 blog-1 coverage; traversal-02 Part 1).
- **Traversal Analytics:** CSV columns beyond the named breakdowns (T: traversal-02 changelog [15], [54]).
- **Traversal Teams:** Teams feedback and memory card; formats of Teams message content (T: traversal-01 §9.5, §11.2).
- **Traversal Workers:** whether channel instructions affect Worker timing (T: traversal-01 §5.5, C11); how "consensus" triggers the post-mortem (T: traversal-01 §11.2).
- **Traversal SSO:** SSO setup, session length and logout behaviour are not documented in the sources; single-tenant requires SSO (changelog [58]).
- **Traversal default limit values** per member, group, service account and Worker type; organization ceiling value; credit cost per investigation type (T: traversal-01 §7.11, §11.2).
- **Traversal Action defaults for MCP** write tools beyond the table (T: traversal-01 §4.4).
- **Resolve and Traversal web app Home layout, sidebar ordering, and mobile.** Not documented.
- **Resolve Action History filters and export.** Not documented (R: resolve-02 §16).

---

## Part D — Functional requirements

Format: one atomic, testable requirement per line; tag at the end shows which product has it. Codes: WEB (web app), SLK (Slack), TMS (Teams), MCP (MCP servers), API (REST, SSE, SCIM, audit, Teams API, webhooks), PLG (coding-agent plugins), ADM (admin pages, permissions, policy), CLI (command surfaces), GEN (both).

### D.1 Web app (WEB)

REQ-WEB-001 The Resolve sidebar Investigations page shall show an Investigations tab and an Alerts tab, and shall let a user start an investigation manually from the Alerts tab. [R]
REQ-WEB-002 The Resolve investigation view shall show theories, the evidence trail and a report panel whose citations open in a new tab. [R]
REQ-WEB-003 The Resolve investigation view shall offer Steer, @-mention, the report ⋯ menu with Reinvestigate alert (default option), and thumbs up and thumbs down controls. [R]
REQ-WEB-004 The Resolve Triage thread shall offer a Continue Investigation button that escalates to a deep investigation. [R]
REQ-WEB-005 A Resolve reply "go deeper" in a Triage thread shall continue as a chat, not start a deep investigation. [R]
REQ-WEB-006 The Resolve chat window shall offer a Deep Investigation button, and typing `/rca` shall escalate a standalone chat. [R]
REQ-WEB-007 The Traversal composer shall accept a free-text question or a pasted incident and shall extract entities and a time window from it. [T]
REQ-WEB-008 The Traversal composer shall show a time control with date, time and timezone, a **Use current time** action, and a **Set timezone** prompt when no timezone is known. [T]
REQ-WEB-009 The Traversal composer shall offer a depth selector beside send, with the labels configured for the organization. [T]
REQ-WEB-010 The Traversal composer shall show a Stop control while a run is active and keep the stopped chain and run time in the thread. [T]
REQ-WEB-011 A Traversal user shall be able to send a follow-up in the same thread after a stop. [T]
REQ-WEB-012 Traversal shall offer **Send in new session** on another person's investigation or a failed one, creating the user's own copy. [T]
REQ-WEB-013 Traversal shall offer a **Collaborate with Worker** button that hands the investigation to a Worker, or opens the Worker session if one exists. [T]
REQ-WEB-014 Traversal visuals shall be static, expandable with **Expand**, zoomable with buttons or pinch, and closed with Escape. [T]
REQ-WEB-015 Traversal investigations that trace a request across services shall render a request-analysis diagram inline. [T]
REQ-WEB-016 The Traversal web app shall offer ⌘K search for new investigations, past investigations, integrations and Workers with live status. [T]
REQ-WEB-017 The Traversal left navigation rail shall move between sessions, integrations and settings, and pinned Workers shall appear in the sidebar with a status beacon. [T]
REQ-WEB-018 The Traversal Settings area shall contain Personalization, Channel management, Actions, Usage & limits, Account management, Infrastructure (Connectors), API keys and MCP. [T]
REQ-WEB-019 The Traversal Actions page shall have Policies and Activity tabs, visible and editable only by Org admins. [T]
REQ-WEB-020 The Traversal Activity tab shall show Time, Integration, Action, Investigation, Requested by and Status columns, filters for status and requester, a 90-day date range and CSV export. [T]
REQ-WEB-021 The Traversal Knowledge Bank shall open on Traversal Wiki and offer Memories, Uploaded docs and Skills tabs. [T]
REQ-WEB-022 The Traversal Knowledge Bank search shall match file names, folder paths and one-line summaries and shall not match full document text. [T]
REQ-WEB-023 The Traversal Wiki shall be view-only and shall accept comments on a page or on a quoted passage. [T]
REQ-WEB-024 Traversal Skills shall save uploaded or created files as `skill-name/SKILL.md` and take effect at the next investigation. [T]
REQ-WEB-025 Traversal uploaded docs shall show a Source column and a Publishing state until new investigations can use them. [T]
REQ-WEB-026 Traversal Memories shall offer Approve, Reject and Download, and shall show the Related investigation for approved memories. [T]
REQ-WEB-027 The Traversal Workers console shall show a fleet table with Worker, location, last updated, status (Urgent, Attention, Stable) and summary, with filters for type, status and last update. [T]
REQ-WEB-028 The Traversal Workers console shall hide Stopped Workers unless the user asks to see them. [T]
REQ-WEB-029 The Traversal deploy flow shall offer location (Slack, Microsoft Teams, Traversal), channel or name, Worker type, and instructions of at most 5,000 characters, and shall show the Working / Deploying / Configuring / Traversing states while catching up. [T]
REQ-WEB-030 A shared Traversal web Worker name shall be at most 80 characters. [T]
REQ-WEB-031 The Traversal console shall offer an Edit Worker view with rename, change type, instructions, Proactive mode, schedules and Delete Worker (confirmed by typing the name). [T]
REQ-WEB-032 The Traversal Worker detail view shall show scratchpad, activity feed, private chat, schedules and custom instructions. [T]
REQ-WEB-033 The Traversal activity feed shall accept messages for shared web Workers, and for Slack or Teams Workers the message shall stay in the feed and not post to the channel. [T]
REQ-WEB-034 The Traversal Worker Impact panel shall show engineering hours saved and downtime averted, month over month, broken down by Incident and Alert Workers. [T]
REQ-WEB-035 The Traversal console shall show a disabled deploy state with a tooltip that names the missing integration or indexing step. [T]
REQ-WEB-036 Traversal Channel management shall list every Slack channel the org is active in and offer Alert Intelligence and custom instructions per channel. [T]
REQ-WEB-037 Traversal Personalization shall accept instructions that apply to every investigation the user runs in Slack and the web app. [T]
REQ-WEB-038 The Traversal Analytics page shall be available to Org Admins and show usage over time, sessions by origin (Web, Slack, API, MCP) and CSV export. [T]
REQ-WEB-039 The Traversal Connectors and Processors tabs shall show deploy commands, certificate status and connection status. [T]
REQ-WEB-040 Every Traversal integration shall show a connection-health badge and allow a test query from settings. [T]
REQ-WEB-041 Traversal Integrations tiles shall show counts such as 2 connected and 1 needs attention, and clicking a tile shall show each connection's health check. [T]
REQ-WEB-042 Resolve Team Knowledge shall have Knowledge and Configuration sections, with Configuration exposing Alerts, Workplace Collaboration Tools, Resources, Dashboards and Members. [R]
REQ-WEB-043 Resolve alert filters shall offer Add filter, condition builder with a live match count, and Save. [R]
REQ-WEB-044 Moving a Resolve alert filter into or out of Handle pages shall be a pending change until a user clicks Review and apply. [R]
REQ-WEB-045 Resolve Skills (team page) shall offer + Add with Import from template, Import from GitHub and New Skill, and shall show a skill invocation heatmap. [R]
REQ-WEB-046 Resolve Published Apps shall offer New (template or existing Grafana or Datadog dashboard), Publish with owners, Share link and highlight-to-pin. [R]
REQ-WEB-047 A Resolve app update shall create a new version, and the owner shall be able to roll back to an earlier version. [R]
REQ-WEB-048 Resolve Issues shall be reachable from the sidebar filtered by team and shall support Issue Workflow Tasks. [R]
REQ-WEB-049 Resolve chats shall have Me or Organization ownership, a pin-to-team action, a star action and rename via the pencil icon. [R]
REQ-WEB-050 Resolve Home shall show an Activity list of chats pinned to each team and the user's starred chats. [R]
REQ-WEB-051 Resolve Analytics > Feedback shall list thumbs up and thumbs down across investigations. [R]
REQ-WEB-052 Resolve shall show the tool permission for each tool as Blocked, Needs approval or Always allow, with organization default, team override and Task override, and shall explain greyed-out options on hover. [R]
REQ-WEB-053 Resolve Team Members shall let an admin add members by hand or link a group, with a warning that linking removes members not in the group. [R]
REQ-WEB-054 Resolve Incident Channels shall show a Create webhook action whose token is displayed once. [R]
REQ-WEB-055 Traversal sessions started from Slack shall render with the sender, channel and custom-instruction status in the web chat. [T]

### D.2 Slack (SLK)

REQ-SLK-001 Resolve Slack install shall require a named App Integration, then Slack OAuth with 29 bot scopes and 1 user scope (`channels:read`). [R]
REQ-SLK-002 Resolve shall request `channels:join` by default and shall keep working when it is declined, by requiring a manual invite. [R]
REQ-SLK-003 Resolve shall reply to every @Resolve mention in a joined channel and link the investigation it creates. [R]
REQ-SLK-004 Resolve shall keep thread context for follow-up @Resolve replies. [R]
REQ-SLK-005 Resolve shall start an on-demand investigation when `@Resolve /rca` is posted in an alert thread. [R]
REQ-SLK-006 Resolve shall support three channel types, Alert, Change event and General, that set whether it investigates alerts, reads change notices, or only discusses. [R]
REQ-SLK-007 Resolve shall start an incident investigation when a channel name matches an incident pattern with `*` and `?` wildcards, or when an auto-join webhook fires. [R]
REQ-SLK-008 Resolve shall offer Proactively share insights, Catch up new participants (private summary) and Auto-pin agent summary (`pins:write`) as incident-channel settings. [R]
REQ-SLK-009 Resolve shall stop proactive posts in a channel on a "stop" request and resume on "chime in again", scoped to the incident. [R]
REQ-SLK-010 Resolve shall show a Resume channel updates button after 96 hours with no new messages in an incident channel. [R]
REQ-SLK-011 Resolve shall read only channels it has joined and linked conversations it is asked about. [R]
REQ-SLK-012 Resolve shall answer `/resolve list-channels` with the alert channels monitored across the organization. [R]
REQ-SLK-013 Resolve shall accept thumbs up and thumbs down feedback on responses and investigation output. [R]
REQ-SLK-014 Resolve shall post an approval card showing the exact change, with Approve and Reject, and shall open the browser for GitHub sign-in when approval happens from Slack. [R]
REQ-SLK-015 Resolve shall enforce chat limits of 1 message per second and 5 per minute per user, 2 per second and 30 per minute per bot, and 500 per minute per organization. [R]
REQ-SLK-016 Resolve shall turn a plain-language watch request into an event-driven Task that watches a channel and reports to a destination. [R]
REQ-SLK-017 Resolve shall use only write tools that are switched on, with the permissions the admin set, in Slack. [R]
REQ-SLK-018 Resolve shall post, schedule, edit and delete only its own messages and thread replies in Slack. [R]
REQ-SLK-019 Resolve shall send ephemeral replies, add and remove its own reactions, pin and unpin messages, and create and edit canvases in Slack. [R]
REQ-SLK-020 Resolve shall invite people to a channel and set a channel topic or purpose in Slack only when a write tool is enabled. [R]
REQ-SLK-021 Resolve shall never add itself to a private channel; a person must invite it. [R]
REQ-SLK-022 Resolve shall always be able to read the thread it was mentioned in and send and edit its own messages in Slack, whatever the permissions say. [R]
REQ-SLK-023 Traversal Slack install shall start from the Traversal Integrations Slack tile in a session of the target organization, and the Slack tile shall pass its health check after install. [T]
REQ-SLK-024 Traversal single-tenant and BYOC deployments shall use a dedicated Slack app created for that organization. [T]
REQ-SLK-025 Traversal shall provide the slash commands help, register-trigger, show-triggers, show-channel-triggers, worker start, worker stop and alert-summary. [T]
REQ-SLK-026 Traversal message triggers shall fire on a configured channel and match keyword and sender conditions, case-sensitively. [T]
REQ-SLK-027 Traversal channel-join triggers shall match channel name, topic or description against a pattern when Traversal is added to a channel. [T]
REQ-SLK-028 Only Traversal org admins shall register, view or delete Slack triggers. [T]
REQ-SLK-029 `/traversal worker start` shall open a form with type Incident (default), Alerts or Custom, where Custom requires instructions and instructions are capped at 5,000 characters. [T]
REQ-SLK-030 A Slack channel shall have at most one Traversal Worker, and a start request on a channel that has one shall show its type. [T]
REQ-SLK-031 The confirmation of a Worker start or stop shall be visible only to the user who ran the command, while the arrival message is posted in the channel. [T]
REQ-SLK-032 `/traversal worker stop` shall stop the Worker, post who stopped it, and tell the requester privately if no Worker runs. [T]
REQ-SLK-033 Traversal shall post findings in the thread where `@Traversal` was mentioned, with progress updates and a reply box. [T]
REQ-SLK-034 Traversal shall reply to every alert in a watched channel with a verdict (Address Now, Address Soon or Alert Needs Update), impact and fixes. [T]
REQ-SLK-035 Traversal shall reuse an earlier finding and say so when a new alert shares a root cause with one already investigated. [T]
REQ-SLK-036 Traversal shall generate an alert summary report over a chosen period when `/traversal alert-summary` is run in an alert channel. [T]
REQ-SLK-037 Traversal arrival messages shall include a one-click remove control for the Worker. [T]
REQ-SLK-038 Traversal shall require the Slack user to be linked to a Traversal account before approving an action in Slack, and shall otherwise send a web approval link. [T]
REQ-SLK-039 Traversal shall offer a feedback option and a memory-proposal card in Slack investigation threads. [T]
REQ-SLK-040 Traversal shall let a person approve or reject a memory proposal in the same Slack thread. [T]
REQ-SLK-041 Traversal shall use the Slack scopes listed in A2.2.6 and shall not require any scope beyond them. [T]
REQ-SLK-042 Traversal shall not post a Worker into a read-only Slack channel; an admin shall change the channel Mode to allow it. [T]
REQ-SLK-043 Traversal shall pin milestone messages with `pins:write` and read pinned messages with `pins:read` for context. [T]
REQ-SLK-044 Traversal shall read any channel it has been added to when a user asks for a cross-channel summary. [T]
REQ-SLK-045 A Traversal investigation started from Slack shall run with the asker's access and shall post results where the investigation started. [T]
REQ-SLK-046 A Traversal read-only member shall not be able to start an investigation from Slack. [T]
REQ-SLK-047 Traversal shall process Slack webhook requests only after verifying the Slack signature. [T]

### D.3 Microsoft Teams (TMS)

REQ-TMS-001 Resolve Teams install shall require admin consent in the Teams Admin Center, and shall be allowed under Org-wide app settings or App permission policies when third-party apps are restricted. [R]
REQ-TMS-002 Resolve shall post a welcome card with a Configure Channel action when added to a channel. [R]
REQ-TMS-003 Resolve Teams channel configuration shall offer General, Alerts and Incident types. [R]
REQ-TMS-004 Resolve shall accept the commands configure, subscribe, unsubscribe and list, with or without a leading slash. [R]
REQ-TMS-005 Resolve shall reject subscribe and unsubscribe in an Incident channel and require configure first. [R]
REQ-TMS-006 Resolve shall read a Teams channel or chat only where it is installed, and only when the person asking can see it. [R]
REQ-TMS-007 Resolve shall not read file contents from SharePoint or OneDrive attachments, only the file name and link. [R]
REQ-TMS-008 Resolve shall delete its own Teams messages only after a person approves each deletion. [R]
REQ-TMS-009 Resolve shall choose one incident model for the whole organization: thread, group chat, or channel per incident, changeable in Admin > Incident Channels. [R]
REQ-TMS-010 Resolve name-pattern and thread-per-incident modes shall work only in standard channels, and private or shared channels shall use a mention and Configure channel. [R]
REQ-TMS-011 Resolve Teams agent summary shall show only the incident headline and status. [R]
REQ-TMS-012 Resolve Teams shall not send private messages in a channel, pin messages, or auto-reply in threads without a mention. [R]
REQ-TMS-013 Resolve Teams shall request six RSC permissions scoped to the team or chat where installed. [R]
REQ-TMS-014 Resolve Teams shall use the tenant-wide Graph application permission `User.ReadBasic.All` only to read name and email for matching senders. [R]
REQ-TMS-015 Resolve Teams shall show a health warning when `User.ReadBasic.All` is missing. [R]
REQ-TMS-016 `@Traversal` in a channel, group chat, meeting chat or direct chat shall start an investigation and post its report in the same thread. [T]
REQ-TMS-017 A second `@Traversal` mention in a group or meeting chat shall follow up on the earlier conversation, and a direct-chat message shall start a new investigation. [T]
REQ-TMS-018 `@Traversal worker-start` shall send a private card with an Open Worker form action, and the card shall offer Incident, Alerts or Custom. [T]
REQ-TMS-019 When a Teams form entry is invalid, Traversal shall close the form and say why, without redisplaying the entries. [T]
REQ-TMS-020 `@Traversal worker-stop` shall stop the Worker and name who stopped it, or tell the requester privately when none runs. [T]
REQ-TMS-021 Traversal `register-trigger` shall offer triggers for a new channel created, a new meeting created, and a message posted. [T]
REQ-TMS-022 A Traversal channel-join trigger in Teams shall match channel name or description, not topic. [T]
REQ-TMS-023 A Traversal meeting trigger shall match on meeting name and offer Deploy a worker or Just join. [T]
REQ-TMS-024 Traversal shall deploy a Worker into a new channel when a Teams channel-join trigger matches. [T]
REQ-TMS-025 Traversal Teams Workers in private chats, meeting chats and private channels shall be visible only to chat members in hosted organizations, matched by email. [T]
REQ-TMS-026 Traversal private-channel Workers shall require Teams package 1.6.0 or later and the `ChannelMember.Read.Group` permission. [T]
REQ-TMS-027 Traversal shall require `ChannelMessage.Read.Group` and `ChatMessage.Read.Chat` consent to receive messages beyond @mentions. [T]
REQ-TMS-028 Traversal shall be blocked from install when the tenant sets RSC to `DisabledForAllApps`. [T]
REQ-TMS-029 Traversal Teams admin consent shall be granted by a Global Administrator or Privileged Role Administrator. [T]
REQ-TMS-030 Traversal shall show **Connect to Traversal** on first interaction and shall link the tenant only when a Traversal org admin clicks it. [T]

### D.4 MCP servers (MCP)

REQ-MCP-001 Resolve shall serve MCP at `https://agent.resolve.ai/mcp/v2` as stateless Streamable HTTP. [R]
REQ-MCP-002 Resolve MCP shall accept OAuth sign-in and a bearer token (personal or organization) in the `Authorization` header. [R]
REQ-MCP-003 Resolve MCP shall expose the 11 tools `ask`, `start_investigation`, `steer_investigation`, `get_investigation`, `list_investigations`, `get_chat`, `list_chats`, `list_alerts`, `read_file`, `upload_attachment`, `submit_feedback`. [R]
REQ-MCP-004 Resolve `ask`, `start_investigation` and `steer_investigation` shall return a `stream_command` curl carrying a short-lived, scoped watch token when live progress is available. [R]
REQ-MCP-005 Resolve `start_investigation` shall create a billable deep investigation each time it is called. [R]
REQ-MCP-006 Resolve `get_investigation` shall return `mttr_metrics` with `first_hypothesis`, `converged_rca`, `investigation_end`, each with `at` and `elapsed_seconds`, and a `measured` flag. [R]
REQ-MCP-007 A Resolve MCP follow-up or steer on an investigation not started from plugin or MCP shall first require the caller to join it. [R]
REQ-MCP-008 Resolve legacy `/mcp` endpoint shall stay available with the five legacy tools for reference. [R]
REQ-MCP-009 Traversal MCP shall be served at `https://api.traversal.com/mcp` over streamable HTTP, and single-tenant or BYOC deployments shall use the organization API URL with `/mcp/`. [T]
REQ-MCP-010 Traversal MCP shall accept a connection with no `Authorization` header and start an OAuth sign-in in the browser. [T]
REQ-MCP-011 Traversal MCP shall return 403 after sign-in when sign-in is not enabled for the organization. [T]
REQ-MCP-012 Traversal MCP keys shall be created under Settings → MCP, shown once, and shall be rejected by the REST API. [T]
REQ-MCP-013 Traversal MCP `investigate` shall run in `lightning` mode unless `mode` is `default`. [T]
REQ-MCP-014 Traversal MCP `investigate` shall return the report when it completes within `wait_seconds`, and otherwise return the `session_id`. [T]
REQ-MCP-015 Traversal MCP `investigate` shall continue an existing investigation when given `follow_up_session_id`, for the same caller. [T]
REQ-MCP-016 Traversal MCP `read_investigation` shall wait for the report while the investigation runs. [T]
REQ-MCP-017 Traversal MCP `investigate` and `read_investigation` shall return a `ui_url` to the web app. [T]
REQ-MCP-018 Traversal MCP `list_investigations` shall list every organization investigation only for an Org admin signed in through OAuth. [T]
REQ-MCP-019 Traversal MCP `send_to_worker` shall post to the Worker's feed in the web app only, and shall not return a reply in the call. [T]
REQ-MCP-020 Traversal MCP Worker tools shall appear only where Workers are enabled. [T]
REQ-MCP-021 Resolve as an MCP client shall connect over Streamable HTTP or HTTP with SSE, call `tools/list` on first connect and periodically, and call `tools/call` with name and arguments. [R]
REQ-MCP-022 Resolve as an MCP client shall mark an MCP integration unhealthy when `tools/list` fails or is empty. [R]
REQ-MCP-023 Resolve as an MCP client shall classify each tool read or write from `readOnlyHint`, `destructiveHint`, name, description and inputs, and shall treat a tool as write when unsure. [R]
REQ-MCP-024 Resolve shall set a newly seen MCP write tool to Needs approval. [R]
REQ-MCP-025 Resolve as an MCP client shall time out a tool call after 30000 ms by default and no later than 300000 ms. [R]
REQ-MCP-026 Resolve as an MCP client shall support token, OAuth (public servers, UI only), OIDC client credentials, custom header and no-auth methods. [R]
REQ-MCP-027 Resolve shall accept MCP servers only from a trusted allowlist for provider-hosted servers. [R]
REQ-MCP-028 Traversal MCP-server integrations shall allow at most 20 enabled tools across all servers and descriptions of at most 500 characters. [T]
REQ-MCP-029 Traversal MCP-server integrations shall offer Bearer token, Client credentials and OAuth 2.0 (authorization code with PKCE and dynamic registration) authentication. [T]
REQ-MCP-030 Traversal MCP-server integrations shall let an admin list tools to block and shall default the tool call timeout to 30,000 ms. [T]

### D.5 REST, SSE, SCIM, audit, Teams API and webhooks (API)

REQ-API-001 Traversal API base URL shall be `https://api.traversal.com`, with Sessions and Knowledge under `/v1` and event logs under `/v0`. [T]
REQ-API-002 Traversal API errors shall use the envelope `{error: {code, message, retry_after}}` with the 11 documented codes. [T]
REQ-API-003 Traversal API shall send `Retry-After` whenever the body includes `retry_after`. [T]
REQ-API-004 Traversal API 401 responses shall include `WWW-Authenticate: Bearer`, and 405 responses shall include `Allow`. [T]
REQ-API-005 Traversal API shall accept personal, service-account and MCP keys in `Authorization: Bearer` and apply the role rule per endpoint. [T]
REQ-API-006 Traversal key revocation shall take effect immediately, and later requests shall return 401. [T]
REQ-API-007 Traversal `POST /v1/sessions` shall require `input` and `idempotency_key` (max 128 characters) and shall accept optional `title` (max 256), `time` and `thinking_mode`. [T]
REQ-API-008 Traversal `POST /v1/sessions` shall return 201 for a new session and 200 with the existing session when the idempotency key repeats. [T]
REQ-API-009 Traversal Sessions shall allow at most 15 concurrently running sessions per organization, counting follow-ups, and shall return 429 with `retry_after` (default 30) beyond that. [T]
REQ-API-010 Traversal investigations shall time out after one hour and move to `failed`. [T]
REQ-API-011 Traversal `GET /v1/sessions` shall return only V1 API sessions and shall scope them by role: admin keys all, member personal keys created or viewed, member service-account keys created by that account. [T]
REQ-API-012 Traversal `GET /v1/sessions/{id}` shall be the only Sessions endpoint that returns `messages`. [T]
REQ-API-013 Traversal `POST /v1/sessions/{id}/messages` shall return 202 when the session is `idle`, or `cancelled` by a person, and 409 with `retry_after` otherwise. [T]
REQ-API-014 Traversal SSE shall send a `status` event on connect and on every status change, with `messages` null. [T]
REQ-API-015 Traversal SSE shall send a `: keepalive` comment every 15 seconds while the session is `running` or `follow_up_running`. [T]
REQ-API-016 Traversal SSE shall close after a terminal status (`idle`, `failed`, `cancelled`). [T]
REQ-API-017 A Traversal SSE client that disconnects before a terminal status shall reconnect to the same URL with no cursor. [T]
REQ-API-018 Traversal Sessions shall support `thinking_mode` values `default`, `lightning`, `auto`, `deep` and `fast`, mapping `auto` and `deep` to `default` and `fast` to `lightning`. [T]
REQ-API-019 Traversal Sessions responses shall carry `X-Traversal-Thinking-Mode` showing requested and resolved modes and whether a deprecated name was sent. [T]
REQ-API-020 Traversal Knowledge paths shall be relative, case-sensitive and limited to `user_generated/` and `skills/`, with at most 900 UTF-8 bytes and 255 bytes per segment. [T]
REQ-API-021 Traversal Knowledge upload bodies shall be raw bytes, at most 10 MiB, and shall return 413 above that. [T]
REQ-API-022 Traversal Knowledge upload shall return 415 when the extension and `Content-Type` do not match, or when `Content-Encoding` is not identity. [T]
REQ-API-023 Traversal Knowledge writes shall honour `If-None-Match: *` (create only) and `If-Match` (replace or delete only the version read), returning 412 on failure. [T]
REQ-API-024 Traversal Knowledge list shall default to `limit` 50 and cap it at 100. [T]
REQ-API-025 Traversal Knowledge download shall return 304 when `If-None-Match` matches the current ETag. [T]
REQ-API-026 Traversal skill upload shall validate `SKILL.md` frontmatter and return 400 for invalid frontmatter, and 409 when the skill name is taken. [T]
REQ-API-027 Traversal Knowledge API shall not expose Traversal-generated Wiki content or agent Memories. [T]
REQ-API-028 Traversal event logs shall be Admin-only, rate-limited to 100 requests per minute, and return newest first with `type`, `start_time` and `end_time` filters. [T]
REQ-API-029 Traversal event-log `data` shall be a snapshot for create and delete events and a `{field: {old, new}}` diff for update events. [T]
REQ-API-030 Traversal shall publish its OpenAPI 3.1.0 document at the docs site. [T]
REQ-API-031 Resolve REST `GET /api/v1/satellites` shall require a token whose creator is currently an admin. [R]
REQ-API-032 Resolve Satellites list shall return at most 200 items per page, default 100, and shall retain replica metadata for 30 days after last observation. [R]
REQ-API-033 Resolve REST shall rate-limit each token to 120 requests per minute and return 429 with `Retry-After`. [R]
REQ-API-034 Resolve `POST /api/v1/investigations` shall accept exactly one of `source` or `alertId` and shall return 202 with `canvasId` and `canvasUrl`. [R]
REQ-API-035 Resolve `POST /api/v1/investigations` shall reject organization tokens with 401 and shall return 404 for an unknown `alertId`. [R]
REQ-API-036 Resolve `GET /api/v1/investigations` shall default to the last hour and support `label.*` filters combined with AND and a `cursor`. [R]
REQ-API-037 Resolve `GET /api/v1/investigations/:canvasId` shall return `isComplete`, `mttrMetrics` (null while running) and report versions with content. [R]
REQ-API-038 Resolve `mttrMetrics.elapsedSeconds` shall exclude time spent waiting on a human response. [R]
REQ-API-039 Resolve Audit Logs API shall serve `GET /audit_logs/:orgId` with a Bearer token from API Tokens. [R]
REQ-API-040 Resolve Audit Logs API shall default to the last 24 hours, cap a request at 7 days, and return 400 for a range violation. [R]
REQ-API-041 Resolve Audit Logs API shall page newest first with `end_before` and continue until a response has no `end_before`. [R]
REQ-API-042 Resolve Audit Logs API shall cap `limit` at 1000 and treat `end` as exclusive. [R]
REQ-API-043 Resolve audit events shall carry `event_id`, `time`, `category`, `activity_type`, `actor`, and for actions `action_id`, `tool`, `permission`, `credential_used` and `outcome`. [R]
REQ-API-044 Resolve audit events shall omit the tool payload, the reason and the tool result, which remain only in Action History. [R]
REQ-API-045 Resolve audit tool-permission events shall list `changes[]` with scope, tool kind, tool, from and to, and shall flag truncation above 200 tools. [R]
REQ-API-046 Resolve audit events shall be retained for 30 days in the API. [R]
REQ-API-047 Resolve audit events shall use OCSF 1.5.0 classes 6001 Authentication, 6002 Authorization and 6003 API Activity. [R]
REQ-API-048 Resolve Teams API shall return `403 api_disabled` on every endpoint until the organization is enabled. [R]
REQ-API-049 Resolve Teams API shall require the token creator to be an organization admin, returning 403 otherwise and 401 when the creator is deactivated. [R]
REQ-API-050 Resolve Teams API writes to a team shall send `If-Match` with the team version, and shall return 412 `stale_version` or 428 `precondition_required` when it is stale or missing. [R]
REQ-API-051 Resolve Teams API shall refuse a write that includes unknown fields. [R]
REQ-API-052 Resolve Teams API `PATCH` shall replace a sent section completely and leave omitted sections unchanged. [R]
REQ-API-053 Resolve Teams API `?dryRun=true` shall preview changes without changing the version or the ETag. [R]
REQ-API-054 Resolve Teams API shall refuse writes to `alertFilters` with `unsupported_section`. [R]
REQ-API-055 Resolve Teams API shall refuse an additional member whose email matches no user and shall write nothing, listing every unmatched email. [R]
REQ-API-056 Resolve Teams API shall enforce 600 reads and 120 writes per minute per token, 500 teams per page maximum, 50 channels per team, 2 group bindings and 500 additional members per team. [R]
REQ-API-057 Resolve Teams API `POST /teams` shall return 409 `name_conflict` with `details.existingTeamId` when the name exists, and shall not create duplicates on retry. [R]
REQ-API-058 Resolve Teams API `POST /teams` without `membership` shall add the token creator as admin. [R]
REQ-API-059 Resolve SCIM shall serve `/Users` and `/Groups` with list, create, read, replace, update and delete, and `/ServiceProviderConfig` and `/Schemas` as read-only. [R]
REQ-API-060 Resolve SCIM shall reject bulk operations, sorting and password changes. [R]
REQ-API-061 Resolve SCIM shall accept only `userName eq` on `/Users` and `displayName eq` or `externalId eq` on `/Groups`, and shall return an explicit error for any other filter. [R]
REQ-API-062 Resolve SCIM shall refuse a user whose email domain is not configured on the connection, using exact domain match. [R]
REQ-API-063 Resolve SCIM shall freeze the account and end its sessions when a user is set inactive, keep the record, and restore it only on a fresh create. [R]
REQ-API-064 Resolve SCIM push shall not grant access, and access shall begin at first sign-in. [R]
REQ-API-065 Resolve SCIM token rotation shall keep the old token working for 24 hours, and revoke shall stop it immediately. [R]
REQ-API-066 Resolve SCIM shall refuse an Entra user whose `mail` is empty. [R]
REQ-API-067 Resolve Alert Webhook shall accept POST with a bearer header or `token` query parameter and render a template into an alert event with `id`, `time` and `action` (`fire`, `warn` or `resolve`). [R]
REQ-API-068 Resolve Alert Webhook shall reject a template output that lacks `id`, `time` or `action`. [R]
REQ-API-069 Resolve incident auto-join webhook shall accept a bearer token and a body with `channelId` and `channelType`. [R]
REQ-API-070 Traversal shall expose no inbound webhook or event-push endpoint in the documented product API. [T]
REQ-API-071 Both products shall authenticate REST calls with a Bearer token over HTTPS. [R,T]

### D.6 Coding-agent plugins (PLG)

REQ-PLG-001 The Resolve `resolve-ai` plugin shall authenticate through OAuth on first MCP connect and shall not require an API key for normal use. [R]
REQ-PLG-002 The Resolve plugin shall install from the `resolve-ai-oss/resolve-ai-plugins` repository and from the Claude community marketplace for Claude Code. [R]
REQ-PLG-003 The Resolve plugin shall expose 13 skills: alerts, ask, apply-fix, chats, create-skill, demo, feedback, help-resolve, investigate, investigations, overview, prod-context, steer. [R]
REQ-PLG-004 In Claude Code the Resolve plugin skills shall be invocable as `/resolve-ai:<skill>`, and Claude Code shall choose a skill from intent. [R]
REQ-PLG-005 The Resolve Devin plugin shall be installable for Myself or the organization, and shall not be duplicated under MCPs. [R]
REQ-PLG-006 A Resolve investigation or chat shall offer **Continue in…** with Devin, and Devin shall load the investigation with `get_investigation`. [R]
REQ-PLG-007 The Resolve `apply-fix` skill shall translate findings into local code changes and a pull request, subject to the session's permissions. [R]
REQ-PLG-008 The Resolve plugin shall let a coding agent review the change before commit (Codex `/review`). [R]
REQ-PLG-009 The Resolve plugin shall support Cursor installation through `/add-plugin resolve-ai` or a team marketplace in Cursor Dashboard. [R]
REQ-PLG-010 The Resolve admin plugin `resolve-ai-admin` shall require the admin role and the `resolve-ai` plugin to be installed first. [R]
REQ-PLG-011 The Resolve admin plugin shall provide `create-integration`, `debug-integration` and `satellite-configs` skills. [R]
REQ-PLG-012 A Traversal coding-agent connection shall work through the MCP server with OAuth or a key, for Claude Code, Cursor, Codex, OpenCode, ChatGPT and VS Code. [T]
REQ-PLG-013 The Traversal OpenCode plugin `@traversal/opencode` shall add the MCP server and skills and shall require OpenCode 2. [T]
REQ-PLG-014 Coding-agent plugins shall make production context available before a change, including open alerts, recent deploys and error rates. [R]
REQ-PLG-015 Coding-agent plugins shall let a user join an investigation that started in the incident channel. [R]

### D.7 Admin pages, permissions and policy (ADM)

REQ-ADM-001 Resolve Admin > Authentication shall show SCIM credentials, the imported directory, linked groups, sync health and the sign-in enforcement review. [R]
REQ-ADM-002 Resolve sign-in enforcement shall stay off until an admin turns it on, and shall compute a comparison of Removals, Additions and Unaffected before confirmation. [R]
REQ-ADM-003 Resolve shall refuse to enable sign-in enforcement when the directory has no active user or when enabling would remove every admin. [R]
REQ-ADM-004 Resolve shall refuse a confirmation when the directory changed after the comparison was built, and shall ask the admin to start the review again. [R]
REQ-ADM-005 Resolve team group linking shall require a team admin or an organization admin, and shall replace all members not in a linked group. [R]
REQ-ADM-006 Resolve teams shall accept one group per role and one source per team. [R]
REQ-ADM-007 Resolve shall not allow the organization-wide team to be linked to a group. [R]
REQ-ADM-008 Resolve shall refuse a team-admin link that would remove the linking admin's own Admin role. [R]
REQ-ADM-009 Resolve shall give each tool a permission of Blocked, Needs approval or Always allow at organization, team or Task level, with the most specific setting winning. [R]
REQ-ADM-010 Resolve built-in read tools shall default to Always allow, and new write tools shall default to Needs approval. [R]
REQ-ADM-011 Resolve shall apply a team's tool override to alerts of that team and to chats and Tasks started by that team's members. [R]
REQ-ADM-012 Resolve shall let an admin disable an integration for one team and remove that team's access to all its tools. [R]
REQ-ADM-013 Resolve shall record each action request, approval or rejection, result and origin in Action History. [R]
REQ-ADM-014 Resolve shall expire a pending action approval that gets no answer and record `action_expired` without running the action. [R]
REQ-ADM-015 Resolve shall check tool permission at request, at approval and again before the action runs. [R]
REQ-ADM-016 Resolve shall run an approved action only for the single change shown on the card. [R]
REQ-ADM-017 Resolve GitHub actions set to approval shall run as the approver only when the approver has connected GitHub, and shall never fall back to shared credentials. [R]
REQ-ADM-018 Resolve tool-permission changes shall be recorded as `tool_permissions_updated` events, including the actor and each from and to value. [R]
REQ-ADM-019 Traversal Actions policy shall be one of Blocked, Ask first or Always allow for each action across the whole organization. [T]
REQ-ADM-020 Traversal shall require an extra confirmation when an admin sets an action to Always allow. [T]
REQ-ADM-021 Traversal approval requests shall expire after one hour, and an expired action shall be proposed again before it can run. [T]
REQ-ADM-022 Traversal service accounts shall not approve actions. [T]
REQ-ADM-023 Traversal shall run an approved action exactly as proposed. [T]
REQ-ADM-024 Traversal PagerDuty actions shall require a person behind them and shall be proposed for approval even under Always allow when a Worker or service account requests them. [T]
REQ-ADM-025 Traversal Merge a PR shall have a maximum policy of Ask first. [T]
REQ-ADM-026 Traversal Usage limits shall be checked before a new investigation starts, and a running investigation shall not be stopped when a limit is reached. [T]
REQ-ADM-027 Traversal follow-ups to an existing investigation shall not be metered again. [T]
REQ-ADM-028 Traversal changing a limit shall not reset current usage. [T]
REQ-ADM-029 Traversal shall send at most one usage email per threshold per usage window. [T]
REQ-ADM-030 Traversal Worker daily limits shall reset at the start of each day and cycle limits at the start of each month, in the configured timezone. [T]
REQ-ADM-031 Traversal shall block a Worker's new investigation when either its daily or its cycle limit is used up. [T]
REQ-ADM-032 Traversal per-member, per-service-account and per-Worker limits shall not share a pool. [T]
REQ-ADM-033 Traversal shall count auto-triggered and Worker-triggered investigations against organization-wide limits, not against a member's personal limit. [T]
REQ-ADM-034 Traversal shall let a read-only member open an investigation from its link without running new investigations. [T]
REQ-ADM-035 Traversal shall restrict a connection to named users, groups and service accounts when fine-grained access is set. [T]
REQ-ADM-036 Traversal Worker and auto-triggered investigations shall use a restricted connection only when the service accounts Traversal Workers and Traversal Chat are granted access. [T]
REQ-ADM-037 Traversal single-tenant SaaS shall require SSO. [T]
REQ-ADM-038 Resolve SAML sign-in shall use the ACS URL `https://app0.resolve.ai/auth/saml/callback` and audience `app0.resolve.ai` for Okta, Entra and Google Workspace. [R]
REQ-ADM-039 Resolve shall create a user on first sign-in unless sign-in enforcement is on. [R]
REQ-ADM-040 Resolve shall show a Sync needs attention banner on Admin > Authentication when a directory push is refused, with the reason. [R]
REQ-ADM-041 Resolve Team Slack channels shall be typed Alert, Change event or General, and the type shall set the channel's behaviour. [R]
REQ-ADM-042 Resolve Decide how Resolve acts shall apply to every incident channel in the organization. [R]

### D.8 Command surfaces (CLI)

REQ-CLI-001 Resolve shall accept `/resolve list-channels` in Slack and return the alert channels monitored across the organization. [R]
REQ-CLI-002 Traversal shall accept the slash commands in A2.2.1 in Slack. [T]
REQ-CLI-003 Resolve Teams shall accept `configure`, `subscribe`, `unsubscribe` and `list` as bot commands. [R]
REQ-CLI-004 Traversal Teams shall accept `register-trigger`, `show-triggers`, `show-channel-triggers`, `worker-start` and `worker-stop` as bot commands. [T]
REQ-CLI-005 Traversal Teams and Slack command replies that refuse an action shall be visible only to the requester. [T]
REQ-CLI-006 Any standalone CLI for either product shall have its command set specified before it is built, because neither product's sources document one. [R,T]

### D.9 Both products (GEN)

REQ-GEN-001 Both products shall start an investigation from a chat mention in Slack and Microsoft Teams. [R,T]
REQ-GEN-002 Both products shall post investigation output into the thread where the request was made. [R,T]
REQ-GEN-003 Both products shall link chat output to the full investigation in the web app. [R,T]
REQ-GEN-004 Both products shall require approval for a write action unless its policy is Always allow, and shall show the approval request in the web app, Slack and Teams. [R,T]
REQ-GEN-005 Both products shall record each action with its approver identity and its outcome in an exportable audit log. [R,T]
REQ-GEN-006 Both products shall let a user give thumbs or a written feedback on an investigation. [R,T]
REQ-GEN-007 Traversal investigations started from chat shall run with the asker's own Traversal access, and results shall post where the investigation started. [T]
REQ-GEN-008 Both products shall offer a chat command that opens or pauses proactive behaviour in a channel. [R,T]
REQ-GEN-009 Both products shall expose the investigation in an API or MCP tool by its identifier. [R,T]

---

## Coverage notes

- Read in full: `resolve-02-governance-security-surfaces.md` (all 17 sections), `traversal-01-using-traversal.md` (all 11 sections), `traversal-02-api-and-changelog.md` (Part 1 API, and the changelog entries that touch interfaces).
- Keyword search with section reads: `resolve-01-core-workflows.md` (entry points, incident channels, chats, tasks, skills, limits, UI), `resolve-03-satellite-infra-code-integrations.md` (MCP client §15, numbers §18), `resolve-04-observability-paging-knowledge-integrations.md` (alert webhooks §2, MCP and API model §0.5), `resolve-05-site-product-1.md` (custom agents, plugins, pricing), `resolve-07`, `resolve-08`, `resolve-09` (blogs, plugin post, REST and MCP launch, Teams and Slack surfaces), `traversal-03-architecture-setup-security.md` (Connector setup in web app), `traversal-04-integrations.md` (Slack, Teams, MCP servers), `traversal-05-site-product.md` (surfaces, MCP, API, automations, Workers console), `traversal-06` to `traversal-10` (blogs; Teams and MCP launches).
- Not in this area and not expanded: investigation logic, Satellite install internals, redaction, secrets, PrivateLink, pricing tiers.
