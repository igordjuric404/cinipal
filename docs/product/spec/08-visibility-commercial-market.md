# Visibility and commercial: dashboards, analytics, usage, billing, onboarding, company and market

Scope: dashboards and analytics; investigation history and decision and action logs; Workers console metrics; MTTR and timing metrics; feedback and skill analytics; exports; usage, caps and rate limits; plans, rate cards, credits, trials and billing; onboarding and time to value; company facts, funding, launches, customers and case-study metrics; market and positioning.
Covers Resolve AI (R) and Traversal (T) as documented in the research folder. Numbers are vendor claims unless a source says otherwise. Where the sources disagree, both versions are kept and the conflict is listed in Part C.
Source key: `(R: resolve-NN §x)` and `(T: traversal-NN §x)` point to `docs/product/research/resolve-NN-*.md` and `traversal-NN-*.md`. Where a page name is useful it follows the section, for example `/ billing-and-credit-controls.md`.

---

## Part A — Capability tree

### A1. Dashboards and analytics

#### A1.1 Resolve: analytics surfaces

- **Analytics > Feedback**: shows all thumbs up and down across investigations (R: resolve-01 §2.8 / tuning-accuracy.md).
- **On-call & Investigations page** (sidebar):
  - Column **Escalation decision**: Closed, Escalated, Would close, Would escalate. Non-paging investigations have no decision (R: resolve-01 §3.10).
  - Filter **Escalation decision** narrows to one outcome.
  - Summary chart: investigations per day by decision; clicking a group filters the list.
  - **Export investigations as CSV** includes the decisions (R: resolve-01 §3.10).
  - Investigation list filter by team (R: resolve-01 §2.1, §17.3).
- **Daily digest** (DM in Slack or MS Teams to current primary on-call engineers, covers previous 24 h) (R: resolve-01 §3.10 / where-escalation-decisions-appear.md):
  - Short summary; pages Resolve handled (closed and escalated counts); pages a person handled (how many Resolve would have closed and escalated); next steps (issues most worth following up).
  - Reply in the digest thread and mention Resolve to ask questions.
- **Digest settings** (Team > Settings > On-call and Investigations > Integration & Notifications):

| Setting | Behaviour | Default |
|---|---|---|
| Send time | When the digest is sent | 09:00 Pacific Time |
| End-of-workday digest | Optional second summary covering activity since the daily digest | Optional |
| Daily digest channels | Post the same digest to up to 10 channels as well | Not stated |

  (R: resolve-01 §3.10)
- **Chat summaries**: ask in Chat (UI or MCP), for example "How many pages did Resolve close and escalate for the payments team in the last 7 days?" (R: resolve-01 §3.10).
- **Apps as dashboards**: a report or dashboard built in a chat is published as a live page, data loaded from integrations on each open (R: resolve-01 §8.1). Example apps: feature rollout (headline tiles for daily active users, orgs using the feature, page views, publishes, errors; daily adoption chart; environment and user filters); issue fix tracking (key numbers, timeline tree, time ranges full / since fix merged / last 7 days); analysis tool (run picker with first run as baseline, quality, cost and latency tabs with confidence intervals, cost and latency by agent type) (R: resolve-01 §8.4).
- **Usage analytics, team spend limits, chargeback by team, alert hygiene report, team reliability reports**: listed in the plan matrix as Enterprise and Custom features (R: resolve-05 §5.5 and §5.6 / pricing.html.txt).
- **Skill heatmap** on the Skills page (see A6).
- **Shared context for dashboards**: Resolve builds per-investigation generated dashboards "on the fly" in its 2024 architecture (2024 concept, not a current feature) (R: resolve-08 B4 / how-we-built-resolve-ai.html.txt).

#### A1.2 Traversal: Analytics page

- Route `app.traversal.com/analytics`. Available to **Org Admins** only (T: traversal-02 changelog [54]).
- Title on the site: "Understand how your team uses Traversal." (T: traversal-05 §7 / platform__analytics.html.txt).
- Date ranges: **7d, 30d, 90d**. Example range shown "Sep 30 - Oct 6, 2026" (T: traversal-05 §7.1).
- Tabs: **At a glance**, **Usage**, **Trend**, **Heatmap** (T: traversal-05 §7.1).
- Metric cards: **Sessions**, **Active users**, **Sessions per user**, **New users** (T: traversal-05 §7.1).
- Named charts: "Sessions over time" (daily total, last 7 days), "Team adoption", "Top users (# of sessions)", "Top channels (# of sessions)", "Top investigators" (T: traversal-05 §7.2).
- Investigator summary sample: "1,148 investigators this period, 64 new, 402 on a streak" (mockup) (T: traversal-05 §7.2).
- Session list table: columns **Investigation name**, **User**, **Timestamp (UTC)**, sortable descending. Click a number to see the sessions behind it (T: traversal-05 §7.2).
- Breakdowns by origin: **Web, Slack, API, MCP** (T: traversal-02 [54]).
- Usage over time shows **period-over-period comparison** (T: traversal-02 [54]).
- Daily heatmap of sessions showing weekly rhythm (T: traversal-05 §7.2).
- Filters and date ranges live in the URL ("shareable views") (T: traversal-05 §7.2).
- Every metric has a hover definition ("Every metric defined") (T: traversal-05 §7.2).
- **Account-type filter**: Service accounts, Users, All accounts (T: traversal-03 §9.3.7 / setup__service-accounts.md).
- Excluded from analytics and metering: Traversal's own test traffic and users the organization excludes from analytics (T: traversal-01 §7.3).
- Not stated: retention period for analytics data; role restriction on who can see usage (T: traversal-05 §14).
- Analytics API: "Pull the same metrics into your own dashboards and scorecards" (T: traversal-05 §7.2). No endpoint named in the folder.

#### A1.3 Traversal: Workers console (fleet view)

- Console at `app.traversal.com/workers`. Each row shows the Worker and where it lives, last update time, current status and a one-line summary (T: traversal-01 §3.7.7).
- Status values: **Urgent** (needs immediate attention), **Attention** (could escalate), **Stable** (no action needed). The Worker sets its own status and re-evaluates it (T: traversal-01 §3.7.7).
- Newly deployed Workers show a rotating state: **Working… / Deploying… / Configuring… / Traversing…** while catching up (T: traversal-01 §3.7.7).
- Filters: Worker type, status, last update. **Stopped** Workers hidden unless requested (T: traversal-01 §3.7.7).
- Other capabilities: search Workers and recent activity; pin Workers; see recent investigations and participants; open a Worker for scratchpad, activity feed and private chat (T: traversal-01 §3.7.7).
- Alert-worker list mockup: columns Name (channel), Updated, Status, Summary; filters "Worker type: Alert", "Updated: Last 48h", "Severity: All", "Sort: Updated"; counter "All Workers 8 / 12" (T: traversal-05 §3.1.1, mockup).
- Worker detail mockup: buttons **Schedule** and **Edit worker**; status line such as "Stable - Updated today at 9:05 AM" (T: traversal-05 §4.5, mockup).

#### A1.4 Traversal: web app home and investigation panels

- Recent escalations list on the composer (mockup): "INC 2290 - Elevated latency on search" with timestamps (T: traversal-05 §5.1).
- Investigation panel: title, **Share** button, status line, PR / title / merged / key changes table (T: traversal-05 §5.1, mockup).
- Investigation status strings: "Traversing in Deep Mode...", "Traversed in Deep Mode for 3 minutes", "Traversing in Fast Mode...", "Traversed in Fast Mode for 6 seconds" (T: traversal-05 §2.6, mockups).
- Chart styling: lighter labels, clearer gridlines, dotted hover guide, hover cards that align each series value; named chart uses **Worker impact, investigation evidence, cost trends** (T: traversal-02 [16]).

### A2. Investigation history and decision and action logs

#### A2.1 Investigation lists

- **Resolve** Investigations sidebar: tab **Investigations** (completed and in-progress RCAs) and tab **Alerts** (incoming alerts; start an investigation manually or set auto-investigate) (R: resolve-01 §2.1).
- **Resolve** investigation lookup skill in the plugin: `investigations` finds completed or active investigations by team, run type, use case and time range (R: resolve-05 §7.9, Codex plugin).
- **Resolve REST**: `GET /api/v1/investigations` pages investigations by alert label filters (`label.*`, AND-ed), `startTime` (default 1 hour ago), `endTime` (default now), `cursor`; response `investigations[]` with `canvasId`, `name`, `alert {id, name, labels}`, `createdAt`, plus `nextCursor` (R: resolve-02 §12, REST API).
- **Resolve REST**: `GET /api/v1/investigations/:canvasId` returns status, `isComplete`, `reportFinishedAt`, `mttrMetrics`, and report files (`/problem.md`, `/status_update.md`, theories) with `versions[]` (R: resolve-02 §12, REST API).
- **Traversal** investigations list via `list_investigations` (MCP): investigations the caller started or opened in the web app, or those a Worker started. **Org admins signed in through OAuth** can list every investigation in the org (T: traversal-01 §10.5).
- **Traversal** Sessions API: create, list (`GET /v1/sessions`), get, stream status over SSE (`GET /v1/sessions/{session_id}/events`), send follow-up, and a beta event-log endpoint (T: traversal-02 Sessions API; traversal-05 §5.5).
- **Traversal** web app shows all sessions; a follow-up on someone else's or a failed investigation runs in **your own copy**, started with **Send in new session** (T: traversal-01 §2.1.6).
- **Traversal** read-only members can open an investigation from its link but cannot run investigations (T: traversal-02 [4]).

#### A2.2 Escalation decision log (Resolve)

- Each paging alert gets a decision: Closed, Escalated (or Would close, Would escalate during trust building) (R: resolve-01 §3.6).
- Each decision shows: the reason in plain language under **Why it closed** or **Why it escalated**; evidence (observations, each with a citation); timing (when Resolve decided and how long after the alert fired) (R: resolve-01 §3.6).
- Decisions appear in the alert thread (Slack or MS Teams reply with outcome, who was paged, reason and evidence, feedback buttons), in the daily digest, and on the On-call & Investigations page (R: resolve-01 §3.10).
- Optional note in the paging tool stating the decision and reason; off by default; turned on with **Post decisions to your paging system** under **How Resolve responds** (R: resolve-01 §3.10).
- Escalation criteria revision history: every save creates a revision; **History** lists earlier revisions and who saved each; **Restore** any of them. Feedback is recorded against the exact decision and the criteria revision it used (R: resolve-01 §3.7, §3.8).
- A decision shows whether the page was **acknowledged, closed or left for rotation**, per the setting **How Resolve responds**: **Resolve alert group** (default: Yes) or **Acknowledge only** (R: resolve-01 §3.9).

#### A2.3 Action history and audit logs (Resolve)

- **Action History** (admin only; `agent.resolve.ai/admin/actions`): lists every action Resolve requested: what and why, who approved or rejected, the result, and the investigation or Task it came from (R: resolve-02 §1.12 / tool-permissions.md).
- **Proposal ID** in Action History equals `action_id` in audit events (R: resolve-02 §1.12 / audit-logs.md).
- Action History retention not stated. Filters and export UI beyond "lists every action" not described (R: resolve-02, gaps list).
- **Three kinds of audit log** (R: resolve-02 §2.1):
  1. **User Access Logs**: authentication and logout, authorization, role and group changes, API requests, team configuration changes. Intended use: security monitoring and compliance review. No activity-type catalogue given (R: resolve-02 §2.2).
  2. **Action and tool-permission events**: each action, approvals, outcomes, tool-permission changes. Event names include `tool_permissions_updated` (organization default or team overrides saved) and `task_tool_permissions_updated` (R: resolve-02 §2.3).
  3. **Integration Access Logs**: each API request to configured integrations made by the Satellite. Fields: integration and endpoint, HTTP method and status, request and response sizes, outcome, sanitized metadata. Read from the Satellite via stdout/stderr or OTLP only; not in the Audit Logs API; not retained by Resolve (R: resolve-02 §2.6).
- **Audit Logs API**: pages newest to oldest; default and maximum 1000 entries per request (`limit` 1 to 1000); `end_before` cursor; keep requesting until no `end_before`; a window of up to 7 days (range over 7 days returns 400); duplicates possible, dedupe by `event_id` (R: resolve-02 §2.4 and §2.5).
- Event schemas are OCSF classes Authentication, Authorization and API Activity, OCSF 1.5.0. Timestamps ISO 8601 UTC (R: resolve-02 §2.7).
- Audit logs never capture authentication secrets or tokens in request headers. They do not record what was sent to the tool, what came back, or why the action was requested; those are only in Action History (R: resolve-02 §2.4).
- **Retention**: everything on the Audit Logs API, including action and tool-permission events, kept **30 days**. For longer retention, export to your own SIEM (R: resolve-02 §2.7 FAQ 2).
- **SIEM export procedure**: request windows of up to 7 days; follow `end_before`; skip stored `event_id`s; run on a schedule where each run starts where the last ended (R: resolve-02 §2.5).
- OTLP export: JSON logs with `audit: true`; falls back from `OTLP_LOGS_RECEIVER_URL` to `OTLP_RECEIVER_URL`; disabled if neither is set (R: resolve-02 §2.5).
- Resolve's plan matrix lists **Audit logs** as Enterprise and Custom only (R: resolve-05 §5.6).

#### A2.4 Action and activity logs (Traversal)

- **Settings > Actions**, two tabs: **Policies** and **Activity** (T: traversal-01 §4.2).
- **Activity** columns: **Time**, **Integration**, **Action**, **Investigation**, **Requested by**, **Status**. Status values: **Needs approval, Running, Executed, Failed, Blocked, Dismissed, Expired** (T: traversal-01 §4.7).
- Actions proposed together are grouped under one expandable row (T: traversal-01 §4.7).
- Filter by **Status** or **Requested by**; search; date range **up to 90 days**; **Export CSV** (T: traversal-01 §4.7).
- The Actions launch post says activity "can be reviewed alongside changes to access and policies" and the record can be exported "for internal reviews and audits" (T: traversal-08 blog, Actions launch, dated Nov 25, 2026 in the folder).
- Service-account activity: admins can issue and rotate API keys, disable access, and review session activity from the **last seven days** (T: traversal-02 [32]).
- Service accounts list: **Activity last 7d** column (sessions started in 7 days, not API request count); search; filter by status; **Export** CSV (T: traversal-03 §9.3.7).
- Investigations started with a service-account key are attributed to that account. The key list records the admin who created each key. Audit records identify the machine caller without the token (T: traversal-03 §9.3.7).
- Memories: each approved memory has a **Related investigation** column linking to the session that produced it (T: traversal-01 §6.6).
- Knowledge Bank Wiki history: each regeneration is committed against the previous one; the section header reports when the latest pass ran and how many pages were **added, updated and removed**. Only the summary of the most recent regeneration is visible; **earlier versions cannot be opened or compared** (T: traversal-01 §6.3).
- Worker activity feed: mirrored, searchable record of everything the Worker sees and does (channel messages and tool calls for Slack or Teams Workers) (T: traversal-01 §3.6.2).
- Usage history: unmetered usage "still appears in session history" when limit data cannot be read (T: traversal-01 §7.14).

#### A2.5 Lineage and history of an incident record

- Resolve **Issue Timeline** opens earlier investigations linked to one Issue; an investigation linked to the wrong Issue can be unlinked (R: resolve-01 §7.3).
- Resolve **Reinvestigate alert** (⋯ menu on a report) re-runs the same alert with updated knowledge (R: resolve-01 §2.8, §15).
- Traversal investigation timelines: symptoms began, anomalies detected, deployments, related alerts fired, dependent services failing (T: traversal-01 §2.2.3).
- Traversal Worker scratchpad "keeps evolving until it becomes the post-mortem" (T: traversal-01 §3.6.1).

### A3. Workers and agent fleet metrics

#### A3.1 Traversal: Worker Impact

- Panel reporting what Workers did **this month compared with last month**. Toggle **Worker Impact** in the console header (T: traversal-01 §3.7.10).
- Two measures, reported separately (not added together):
  - **Engineering hours saved**: time the team did not spend, broken out by Incident and Alert Workers.
  - **Downtime averted**: wall-clock time systems stayed up.
- Month-over-month uses the same number of elapsed days (on the 3rd, days 1–3 against days 1–3 of the previous month) (T: traversal-01 §3.7.10).
- Both are "high-level estimates" with the same fixed assumptions for every organization (T: traversal-01 §3.7.10).
- Method:
  - Incidents: each **responder** (a person who posted in the channel shortly after the Worker joined) is credited with the share of their time Traversal removed.
  - Alerts: each Worker response is credited with the time a person did not spend reading the alert, deciding whether it mattered, and finding the cause.
- Assumptions (verbatim values):

| Assumption | Value |
|---|---|
| Incident length | 4 h |
| Share of an incident a responder is hands-on | 30% |
| Share of that effort Traversal removes | 10% |
| Responders never pulled in at all | 10% |
| Time saved per alert response | 10 min |

- Downtime averted applies the same 10% to incident length (T: traversal-01 §3.7.10).
- Not MTTR. Not stated: whether these numbers are exported or available through the Analytics API.

#### A3.2 Traversal: Alert Worker outputs visible to operators

- Verdicts: **Address Now** (active impact; on-call should act, route or escalate), **Address Soon** (real problem, no user impact yet), **Alert Needs Update** (system healthy, alert at fault; names the tuning fix where data supports it) (T: traversal-01 §3.5.2).
- Verdict comes from current telemetry, prior investigations, linked tickets and earlier team threads. It does **not** come from alert frequency (T: traversal-01 §3.5.2).
- Each Alert Worker reacts to the alert with its assessment so the channel can be scanned by urgency (T: traversal-01 §3.5.1).
- Scratchpad sections (mockup): **Current State**, **Latest Updates**, **Worth Fixing**; tagged `WORKER-MAINTAINED` (T: traversal-05 §3.1.2).
- Proposed alert changes with **Review** and **Approve** buttons; the mockup shows "Applied" and an expected drop from "~11 fires a day to about one a week" (T: traversal-05 §3.1.3, mockup).
- Duplicate fires are linked to the first full response (T: traversal-01 §3.5.5).

#### A3.3 Traversal: schedules and running work

- Schedules view in the Worker detail: queued and run schedules; edit or delete active ones; create without chat as one-time or recurring in hours or days; each shows who created it (T: traversal-01 §3.6.4).
- Recurring schedules running more than once a day expire 12 hours to 3 days after their first run; daily, less frequent and one-time schedules do not expire; the Worker gives notice in the last few runs; any edit restarts the lifetime (T: traversal-01 §3.6.4).
- A Worker "turns down a schedule its usage can't support, and suggests a lower frequency" (T: traversal-01 §7.11).

#### A3.4 Resolve: background agent and task visibility

- Tasks run on schedule, event or on demand; each task has one reporting destination (Slack channel or thread, DM, MS Teams conversation, or its Resolve task page). Reports, files and links are attached to the task's run history; Slack and Teams show an abbreviated output (R: resolve-01 §6.3).
- Task lifecycle states: active, paused (waiting on the user), done, canceled (R: resolve-01 §6.5).
- Resolve "Your agents · 4 active" mockup: agent name, trigger (for example "On deploy event", "Daily at 7:00 AM", "Weekly · Fridays") (R: resolve-05 §3.1.3, mockup).

### A4. MTTR and timing metrics

#### A4.1 Resolve

- Each investigation returns `mttrMetrics` (REST): `null` while running; milestones `firstHypothesis` (report first stated a candidate root cause), `convergedRca` (report settled on its final root cause), `investigationEnd`. Each milestone has `at` and `elapsedSeconds` (R: resolve-02 §12, REST API).
- `elapsedSeconds` excludes time waiting on a human response, so it is deliberately not `at` minus start (R: resolve-02 §12).
- `measured` is `true` when milestones are measured from report revision history; `false` when only `investigationEnd` is known. If `measured` is true, `convergedRca` is always present; `firstHypothesis` may be absent (R: resolve-02 §12).
- Example script: average time to RCA with jq over `convergedRca.elapsedSeconds` (R: resolve-02 §12).
- The same fields are returned as `mttrMetrics` in `get_investigation` (MCP) (R: resolve-02 §12).
- Resolve's own UI has no MTTR dashboard in the folder. Marketing MTTR claims: "10x faster MTTR for alerts, incidents, and tickets" and "~60% decrease in MTTR across production incidents" on the same page (R: resolve-06 §10, §12.1 / product__issues.html.txt).
- Other time claims: decision time "50 s average" (R: resolve-06 §10 / on-call); "faster investigations 72%" (R: resolve-06 §10); "Minutes to best pass rate" (R: resolve-05 §2.2).
- Night alert triage moved from "30-45 minutes" to seconds (customer quote) (R: resolve-05 §8.8).

#### A4.2 Traversal

- No MTTR metric is documented in the product docs. Measured items: sessions, active users, Worker Impact (A3.1), status timings of each investigation (mockup strings "Traversed for 1m 12s") (T: traversal-05 §5.3, mockup).
- Confidence level shown per RCA (High, Medium, Low). Confidence "reflects data completeness, not certainty" (T: traversal-01 §2.1.5).
- Benchmark latency: "Minutes per incident (lower is better)": Traversal (Jul 2026) 9.5 min; best direct-access baseline 19.7 min (T: traversal-05 §9.5, internal benchmark).
- MTTR definition in a Traversal blog: total downtime ÷ number of incidents (T: traversal-06 blog "How AI SRE Reduces MTTR").
- Traversal blog on DORA: DORA "renamed and redefined MTTR in 2023 as failed deployment recovery time, scoped to change-caused failures" (T: traversal-07 blog, best-tools-for-reducing-mttr).

### A5. Feedback analytics

#### A5.1 Resolve

- Thumbs up or down on any investigation (R: resolve-01 §2.8, §15).
- Thumbs up or down on an escalation decision, then **Was Resolve's response correct?** (Looks right / Needs work), **Should Resolve have paged a human?** (Yes / No), optional comment (R: resolve-01 §3.8).
- Slack alert thread buttons **Right call** and **Wrong call** use the same questions (R: resolve-01 §3.8).
- Slack proposal flow: select **Propose a decision-criteria change**; Resolve replies in a separate thread; **Approve** saves a new revision, **Adjust** asks for a different change, **Reject** leaves criteria unchanged. Approval needs the same role as editing criteria. MS Teams has no proposal flow (R: resolve-01 §3.8).
- Feedback alone does not change criteria (R: resolve-01 §3.8).
- Feedback on responses and investigation output is recorded for ResolveAI quality review and is "not automatically converted into long-term memory" (R: resolve-02, Slack and Teams feedback paragraph).
- Tuning procedure: review every **Would close** first; a wrong close is the most important error to catch (R: resolve-01 §3.8).
- Track this investigation through iterations after feedback (R: resolve-01 §15).

#### A5.2 Traversal

- A **feedback** option on each investigation in Slack "so Traversal can learn over time" (T: traversal-01 §8.6).
- Feedback button on the web report and in Worker scratchpad context (T: traversal-05 §3.1.2 and §5.1, mockups).
- Reactions: `reactions:read` lets Traversal interpret emoji reactions on bot messages as feedback (T: traversal-01 §8.10).
- Whether Teams has a feedback option is unclear: the Teams output list omits it (T: traversal-01 §9.5).
- Product feedback about the MCP experience: MCP tool `product_feedback` (T: traversal-01 §10.5).
- Corrections in a thread: reply `@Traversal` to push back; the Alert Worker re-investigates when new context changes the picture (T: traversal-01 §3.5.5).
- Analytics page has no feedback metric (T: traversal-05 §7).

### A6. Skill usage analytics

- **Resolve**: a **skill heatmap** on the Skills page shows how often each skill was invoked and for which alerts, to tune descriptions. Invocation logging is "described, not specified" (R: resolve-01 §9.6, §17.2).
- **Resolve**: slash-command invocation by skill name; the agent auto-selects skills by description match during investigations (R: resolve-01 §9.2, §9.5).
- **Traversal**: Skills table columns **Skill**, **Source**, **Last used** (for example "Just now", "1m ago") (T: traversal-05 §2.5.4, mockup).
- **Traversal**: a proposed skill shows "From live investigation INC-2187 - checkout latency spike" with **Dismiss** and **Add skill** buttons (T: traversal-05 §2.5.4).
- **Traversal**: the analytics heatmap is sessions by day, not skill invocations (T: traversal-05 §7.2).

### A7. Exports and data access

| Export | Product | Format and scope | Source |
|---|---|---|---|
| Investigations with escalation decisions | Resolve | CSV, On-call & Investigations page | R: resolve-01 §3.10 |
| Apps | Resolve | Markdown, CSV, or a link from the analysis tool | R: resolve-01 §8.4 |
| Audit logs | Resolve | Audit Logs API, JSON OCSF events, 30-day retention; SIEM export procedure | R: resolve-02 §2.5 |
| Task reports | Resolve | Reports, files and links in run history; Markdown, rich HTML, images; workspace files attached to task outputs | R: resolve-01 §6.3, §6.5 |
| Analytics (every chart) | Traversal | CSV or PNG per chart ("labeled and ready for a slide") | T: traversal-05 §7.2 |
| Analytics sessions | Traversal | CSV with standards-based columns; no internal turn fields; origin label; Teams distinguished from Slack | T: traversal-02 [15] |
| Actions activity | Traversal | Export CSV, date range up to 90 days | T: traversal-01 §4.7 |
| Service accounts | Traversal | Export CSV | T: traversal-03 §9.3.7 |
| Analytics metrics | Traversal | Analytics API for dashboards and scorecards | T: traversal-05 §7.2 |
| Generated files | Traversal | Downloadable reports, PDFs, spreadsheets generated inline in a session | T: traversal-02 [67] |
| Memories | Traversal | Download to read in full | T: traversal-01 §6.6 |
| Knowledge Files API | Traversal | List, get metadata, create or replace, delete, download (with ETag rules) | T: traversal-02 Knowledge Files API |
| Sessions API | Traversal | List, get, stream | T: traversal-02 Sessions API |

- Traversal does not document a bulk export for the Wiki; earlier Wiki versions are not retrievable (T: traversal-01 §6.3).
- Resolve Action History export: not described (R: resolve-02 §15).

---

## Part A (continued: usage, billing, onboarding)

### B. Usage and consumption

#### B1. Metering units

- **Resolve** bills five actions (R: resolve-01 §14.2 / billing-and-credit-controls.md):

| Action | Definition |
|---|---|
| Chats | Conversations in the app or Slack |
| Tasks | Task runs, scheduled or on demand. Grouped with Chats unless the contract lists Tasks separately |
| Investigations | Deep root-cause analysis |
| Incidents | Incidents Resolve works |
| Triages | Lightweight impact analysis |

- Adaptive mode starts every alert as a triage and meters an investigation only if it escalates (R: resolve-01 §14.2).
- How each action is metered and how many credits it costs is defined in the customer's contract (R: resolve-01 §14.2).
- **Resolve** pricing unit is described three different ways across pages (see Part C): tokens ("Priced by tokens: everything the AI reads and writes, at your model's rate", R: resolve-05 §5.7), credits ("We price on credits, not tokens", R: resolve-07 blog, AWS Summit recap), and work completed ("charges for the amount of work completed", R: resolve-09 §7.1).
- **Resolve Units (RU)**: "1 RU = $1 of usage, prepaid". Drawn down by usage (R: resolve-05 §5.7, §5.8).
- **Resolve** Usage page shows credits billed against the contract allowance, broken down by billable action (R: resolve-01 §14.3).
- **Traversal**: every new investigation is metered in **credits**. Follow-ups to an existing investigation are not new investigations and are not metered again (T: traversal-01 §7.1, §7.3).
- **Traversal** usage type by investigation source (T: traversal-01 §7.3):

| Investigation source | Usage type |
|---|---|
| Traversal web app | Human-triggered |
| `@mention` or DM in Slack or Teams | Human-triggered |
| Alert or escalation | Auto-triggered |
| Scheduled or automated trigger | Auto-triggered |
| Public API or MCP, called with a user's credentials | Human-triggered |
| Public API or MCP, called by a service account | Auto-triggered |
| Investigation started by a Traversal Worker | Worker-triggered |

- An investigation counts against one usage type, never both (T: traversal-01 §7.14).
- Credit cost per investigation type and default credit price: not stated (T: traversal-01 §11.2).
- A private-chat Worker's investigations count against its owner's per-member limit, not against the Worker limit (T: traversal-01 §7.5).

#### B2. Usage pages and admin views

- **Resolve**: **Settings > Organization settings > Billing**, tabs **Usage** and **Credit controls**. Billing is for organization administrators; others must ask an admin (R: resolve-01 §14.1).
- **Traversal**: profile at the bottom of the left navigation > **Settings > Usage & limits**. Admins see credits used this metering cycle against each limit (**Human-triggered**, **Auto-triggered**, **Worker-triggered**). Expand a row to see usage by member, by service account or by Worker. Other members see only their own usage (T: traversal-01 §7.2).
- Traversal changelog names the page **Settings → Usage** (T: traversal-02 [18]). The docs name it **Settings → Usage & limits**.
- If **Usage & limits** does not appear, usage limits are not enabled for the organization; contact a representative (T: traversal-01 §7.2).

#### B3. Caps and limits (Resolve)

- A **cap** is a monthly ceiling on **automated work**. Reaching it pauses automated work until the month ends or the cap is raised. It is not a hard spend stop; it pauses automation rather than only notifying (R: resolve-01 §14.4).
- **Calendar-month** window (R: resolve-01 §14.4).
- **Paused when a cap is reached** (automated work) (R: resolve-01 §14.4):
  - Auto-investigations, including triage and adaptive mode
  - Scheduled task runs
  - Work triggered by external bots
  - API and MCP usage from an organization-scoped token
- **Keep running unless Block manual work is set** (R: resolve-01 §14.4):
  - Chats, investigations, tasks, incidents started by a person
  - Manual **Run now** on tasks
  - API and MCP usage from a personal token or OAuth
  - On-call paging (always continues; skips only the analysis it would have run first)
  - Anything already running
- **Block manual work**: makes the cap apply to all usage; also pauses manual chats, investigations, tasks, incidents, manual Run now, and personal-token or OAuth API and MCP usage. Incidents are always attributed to the organization team: with Block manual work, incidents can be blocked by the org-wide cap or the org team cap, never by another team's cap. Work already running finishes; on-call paging continues; manual work resumes at month end or when the cap is raised (R: resolve-01 §14.4).
- **Two independent cap kinds** (R: resolve-01 §14.5):
  - **Organization cap**: one cap for the whole org. When reached, new automatic work pauses everywhere.
  - **Team caps**: each team uses the org default team cap, a custom amount, or no cap. A team without a custom amount follows the default; default changes carry over.
  - Usage not attributable to a team goes to the **organization team**, which has its own team cap.
  - Automatic work runs only while both the org cap and the team cap are under their limits.
- **Notifications** (R: resolve-01 §14.6): one notification policy covers the org cap and every team cap; warning levels as percentages of a cap plus a 100% notice; delivered to a Slack channel chosen in the Notifications section; no channel, no notifications.
- **Per-run spend limits** (R: resolve-05 §5.8): "Set a spend limit on every run, and a monthly cap for your whole organization and for each team. A run that hits its limit pauses for a person to approve more."
- **Team spend limits** appear in the plan matrix as Enterprise and Custom only, while the FAQ states the team cap generally (R: resolve-05 §5.6 and §13 item 4).
- Primary On-call offer terms: a monthly usage limit set by Resolve; if reached, Resolve "may restrict further use for the rest of that month" unless both parties agree in writing. No number is given (R: resolve-05 §10.4 / on-call-offer-terms.html.txt).

#### B4. Caps and limits (Traversal)

- Three kinds of control (T: traversal-01 §7.1): **organization limits** (cap total usage by how an investigation starts), **member, service-account and Worker limits** (cap each one's usage), and **usage alerts** (email admins before a limit is reached).
- Limit types (T: traversal-01 §7.4):

| Limit | Applies to | What it does |
|---|---|---|
| Human-triggered | Organization | Limits investigations started by people |
| Auto-triggered | Organization | Limits investigations from alerts, schedules, and service-account API or MCP calls |
| Worker-triggered | Organization | Limits investigations started by Workers |
| Per-member (`Max per member`) | Every member | Default applied to each member separately; one member can have their own |
| Per-service-account (`Max per service account`) | Every service account | Default applied to each separately; one can have its own |
| Group | Every member of a group | One limit per group, applied to each member separately |
| Per-Worker | Every Worker in a mode | One limit per Worker mode, for a day and for a cycle |

- Per-member, per-service-account and per-Worker limits are **not shared pools**; each gets the full applicable limit (T: traversal-01 §7.4).
- **Per-member limit** (T: traversal-01 §7.5): default for every member (example: 50 credits each, independently). Counts only investigations with a person behind them (web app, @mention or DM in Slack or Teams, API or MCP with the member's credentials, private-chat Worker the member owns). Does not count auto-triggered or Worker-triggered investigations, which have org-wide caps "so an alert storm cannot consume a member's limit." Org-wide Human-triggered limit still applies on top.
- **Setting one member's limit**: Settings > Usage & limits > row **⋮** > **Edit limits** > **Set custom limit for this user only** > credits per cycle > **Save changes**. Revert with **Use default limit**. A limit can be set below current usage: Traversal warns first; the member cannot start new investigations until the limit is raised or the cycle resets (T: traversal-01 §7.5).
- **Per-service-account limit** (T: traversal-01 §7.6): counts investigations run as that account, including API and MCP calls with its key. Set via **Set custom limit for this service account only**.
- **Group limit** (T: traversal-01 §7.7): sets the per-member limit for everyone in the group. Member's effective limit, in order: (1) a limit on that member alone, whether higher or lower; (2) the **lowest** limit among the member's groups, a group without its own limit using the org **default group limit** if set; (3) the organization's per-member limit for a member with neither. Example: groups at 100 and 20 give 20; a personal limit of 200 gives 200. Set on Usage & limits by switching the Human-triggered row from **Member** to **Group**; menu > **Edit limits** > **Set custom limit for this group's members only** > **Cycle limit per member**.
- **Worker limits** (T: traversal-01 §7.8): configured per mode (**Incident Workers**, **Alert Workers**, **Custom Workers**). Two periods per mode: **Daily limit** (resets at start of each day) and **Cycle limit** (resets at start of each month). Resets happen in the time zone configured for the limit. A Worker needs usage under **both** limits to start a new investigation. A single Worker can have its own limit set from the Workers view. Default values not stated.
- **Organization ceiling** (T: traversal-01 §7.9): set by Traversal from the contract. Human-triggered, Auto-triggered and Worker-triggered limits cannot exceed it; per-member and per-service-account limits do not count toward it. Value not stated.
- **Enforcement** (T: traversal-01 §7.10): checked before a new investigation starts. Two checks: the organization limit for that investigation type and the limit for the member, service account or Worker it counts against. Both must have usage available. The message names the limit and when it resets.
- **Still allowed at a limit** (T: traversal-01 §7.10): investigations already running (not stopped mid-run); follow-ups to existing investigations; reading and searching past investigations; work covered by a different limit.
- **Workers at a limit** (T: traversal-01 §7.11): stay in the channel and keep answering from the channel and existing investigations; warn the channel when approaching a limit; explain when and why a limit blocks a new investigation; turn down unsupported schedules; pick up a limit increase while running. A Worker that reaches its **daily** limit stops until the daily limit resets, even with cycle usage left.
- **Usage alerts** (T: traversal-01 §7.12):

| Setting | Options |
|---|---|
| Limit | Any configured usage limit |
| Threshold | A percentage, or a number of credits |
| Recipients | Organization admins; admins and the affected member; or selected users |
| Channel | Email (the only channel listed) |

  Multiple thresholds per limit allowed (example 50% and 80%). A separate notification fires when the limit is reached. Each threshold sends at most one email per usage window. Alerts stay attached when the limit changes.
- **Changing limits** (T: traversal-01 §7.13): does not reset current usage (500 limit with 400 used; raising to 800 leaves 400 available). **0** blocks all new usage covered by the limit. **Unlimited** removes the limit, except organization-wide limits that count toward the ceiling cannot be set to Unlimited.
- **Who can change limits**: organization admins; the ceiling is set by Traversal (T: traversal-01 §7.14).
- **Limit-read failure**: if Traversal cannot read limits the investigation runs; a limit-read problem is never reported as a reached limit (T: traversal-01 §7.14).
- **Usage limits feature**: "Usage limits for investigations across the organization, members and Workers. Managed by org admins"; email alerts at percentage or credit thresholds; usage shown against every configured limit (T: traversal-02 [18]).
- Traversal launch post "Metering and Usage": admins can set usage limits across the organization; no limit units, defaults or enforcement behaviour described (T: traversal-07 blog, seven-launches post, Launch 7).
- Traversal group limits: members of a group carry the group's role, integration access and usage limits; removing a member ends the group's limit, and usage history stays (T: traversal-03, roles and groups section).

#### B5. Rate limits (Resolve)

- **Chat messages** (R: resolve-01 §13.1):

| Actor | Limit |
|---|---|
| User | 1 message per second, 5 per minute |
| Bot | 2 per second, 30 per minute |
| Organization total | 500 per minute |

- **Auto-investigation budgets** (R: resolve-01 §13.2): two independent budgets, so cheap triages cannot exhaust deep capacity.

| Investigation type | Hourly | Daily |
|---|---|---|
| Triage | 250 | 750 |
| Deep investigation | 30 | 100 |

- Budget charged by mode: Triage mode uses the triage budget; Always deep investigate uses the deep budget; Adaptive starts every alert as a triage and charges the deep budget only when it escalates (R: resolve-01 §13.2).
- Enterprise customers can run unlimited manual investigations even when auto-investigations are rate limited (R: resolve-01 §13.2).
- Handling pages "costs nothing extra. Only the underlying investigation is billed"; each handled page draws from the deep budget (R: resolve-01 §13.3).
- Daily window timezone not stated (R: resolve-01 §17.2).
- **Incident quiet period**: after 4 days (96 hours) with no new messages Resolve stops reading the channel and posts **Resume channel updates**; @-mention resumes and catches up (R: resolve-01 §4.6, §13.4).
- Limits are per organization; contact help@resolve.ai to change them (R: resolve-01 §13).
- Not stated: API rate limits, MCP quotas, timeouts, retention in days, incident concurrency (R: resolve-05 §14).

#### B6. Rate limits (Traversal)

- **Concurrency**: each organization is limited to **15 concurrent running sessions**. A running investigation and an in-flight follow-up both count. Over the limit returns `429` with `retry_after` (default 30 s on the Sessions page) (T: traversal-02 Sessions API).
- **Event logs**: rate limit **100 requests per minute**; responses `400`, `401`, `403`, `429`, `500` (T: traversal-02 Event logs).
- **Query limits on connected sources** are "configured by you" (which query types are permitted and what rate limits apply) (T: traversal-05 §2.4).
- **MCP**: calls run at `lightning` depth by default; first pass typically returns in 30 seconds to 2 minutes (vendor-stated) (T: traversal-01 §10.2).
- Not stated: other endpoint rate limits; the `wait_seconds` default (T: traversal-02 §11).

### C. Billing and pricing

#### C1. Resolve plans and packaging

Plan descriptions (R: resolve-05 §5.5 / pricing.html.txt):

- **Standard**: "Pay-as-you-go, for teams getting started."
  - Access to all products: On-call, Issues, Incidents, scheduled tasks and live dashboards.
  - Usage at the published rates.
  - Up to 100 users and 5 integrations.
  - Spend limits and live cost per investigation.
  - Monthly credit card billing without a commit.
- **Enterprise**: "For many teams that need more control and governance." Everything in Standard, plus:
  - SAML/OIDC SSO, SCIM provisioning and audit logs.
  - Team spend limits, chargeback and usage analytics.
  - Alert hygiene and team reliability reports.
  - Priority support and custom data retention.
  - Early access to new products and models.
- **Custom**: "Run ResolveAI in your own environment, deployed to your requirements." Everything in Enterprise, plus:
  - Single-tenant deployment.
  - Use your own encryption keys.
  - Deploy in your VPC.
  - Data residency.
  - Forward-deployed engineers.

Feature matrix (R: resolve-05 §5.6; flat text, inferred per cell):

| Row | Standard | Enterprise | Custom |
|---|---|---|---|
| Products: Alert investigations, Issues, Incidents, Chat, Scheduled tasks, Live dashboards, Shareable reports | Included | Included | Included |
| Users | up to 100 | unlimited | unlimited |
| Integrations | up to 5 | unlimited | unlimited |
| Live cost per investigation and spend limits | Included | Included | Included |
| Early access to new products and models | Not included | Included | Included |
| SAML/OIDC SSO | Not included | Included | Included |
| SCIM provisioning | Not included | Included | Included |
| Role-based access control | Not included | Included | Included |
| Audit logs | Not included | Included | Included |
| Custom data retention, PII redaction | Not included | Included | Included |
| Team spend limits | Not included | Included | Included |
| Chargeback by team | Not included | Included | Included |
| Usage analytics | Not included | Included | Included |
| Alert hygiene report | Not included | Included | Included |
| Team reliability reports | Not included | Included | Included |
| Priority support | Not included | Included | Included |
| Forward-deployed engineers | Not included | Not included | Included (inferred) |
| Customer-managed encryption keys | Not included | Not included | Included (inferred) |
| Data residency | Not included | Not included | Included (inferred) |
| Hosted in | ResolveAI's cloud | ResolveAI's cloud | Single-tenant or your VPC |
| Resolve Units (1 RU = $1) | Pay as you go | Annual commitment | Annual commitment |
| Payment | Credit card | Invoice | Invoice |

- Payment: Standard billed monthly by credit card with no commitment; Enterprise and Custom invoiced against an annual commitment; also buyable through AWS Marketplace with an existing AWS agreement (R: resolve-05 §5.8).
- The matrix says customer-managed keys and data residency are absent from Enterprise, while the Enterprise security page lists them (R: resolve-05 §13 item 5).

#### C2. Traversal plans and packaging

- No public tiers, plans, prices or unit definitions. "Get pricing" page: pricing is discussed in a walkthrough covering investment volume (alert and incident volume by severity, stack, telemetry footprint), deployment and rollout (team size, on-call structure, coding agents and MCPs), and which agentic capabilities will matter most. Output: "clear pricing for your use case and a path to a pilot or production deployment" (T: traversal-05 §8.5).
- Rollout shape: "Start narrow with one team, broad across the org, or somewhere in between" (T: traversal-05 §8.5).
- The named commercial product is **Traversal Workers**: "your superintelligent, proactive AI SRE teammates" (T: traversal-05 §4.9).
- Go-to-market: demos and pilots on read-only API access (T: traversal-07 blog, commercial section).
- Pricing is "quote-based" or "through sales" (T: traversal-07 blog, best-ai-for-reliability and best-ai-sre-tools-for-financial-services).
- Deployment variants that affect packaging (T: traversal-05 §8.2; traversal-03 §1): SaaS; single-tenant SaaS (changelog 2026-07-07); BYOC; BYOM (bring your own model); private on-premises. BYOC billing split: cloud account and infrastructure costs are the customer's; Traversal licensing and metering-based invoices for usage (T: traversal-03, deployment responsibility matrix).
- Enterprise controls are a named product group: Actions "part of our new Enterprise Controls" (T: traversal-08 blog).
- Seven platform launches under "Built for the enterprise, run by the enterprise" include service accounts, metering and usage limits, and the stated next step of RBAC and FGA (T: traversal-07 blog).

#### C3. Rate cards

**Resolve token rate cards** (R: resolve-05 §5.2 / pricing.html.txt). USD per million tokens, list, excluding tax, dated "November 2026".

Set 1 (labelled "Standard" by tab order):

| Model | Input | Output | Prompt caching write | Prompt caching read |
|---|---|---|---|---|
| Resolve Pro | $4 | $20 | $5 | $0.20 |
| Resolve Pro Fast | $12 | $60 | $15 | $0.60 |

Set 2 (second table; attributed to Enterprise by order and tab label, inferred):

| Model | Input | Output | Prompt caching write | Prompt caching read |
|---|---|---|---|---|
| Resolve Pro | $6 | $30 | $7.50 | $0.30 |
| Resolve Pro Fast | $18 | $90 | $22.50 | $0.90 |

- Descriptions: Resolve Pro, "Frontier quality, priced for everyday workloads." Resolve Pro Fast, "For incidents and paging alerts, when every minute to a root cause counts." (R: resolve-05 §5.2)
- "When our published rates fall, you get the lower rate." (R: resolve-05 §5.1)
- Two model families only: **Resolve Pro** and **Resolve Pro Fast**. **Resolve SRE-1** "is coming soon" on the pricing page; no SRE-1 rate (R: resolve-05 §5.8, §13 item 2).
- Model choice: "You choose a model family for each alert rule, chat or task." Incidents default to Pro Fast (R: resolve-05 §5.3, §5.8).

**Typical cost per run, median, at Standard rates** (R: resolve-05 §5.3):

| Run type | Resolve Pro | Resolve Pro Fast |
|---|---|---|
| Interactive session | $1.85 | $4.72 |
| Page | $6.90 | $20.63 |
| Task | $0.95 | $2.84 |
| Incident | not shown | $193.64 |

Footnote: "Typical costs are medians; your cost depends on the work, and every run shows its cost live."

**Competitor list prices as printed** (R: resolve-05 §5.4; the page does not say how they were verified):

| Model | Input | Output | Cache write | Cache read |
|---|---|---|---|---|
| Claude Opus 5.5 | $4 | $20 | $5 | $0.20 |
| Claude Fable 5.2 | $8 | $40 | $10 | $0.20 |
| GPT-6.2 Astra | $8 | $40 | $10 | $0.40 |
| Claude Fable 5.2 fast | $16 | $80 | $20 | $0.40 |
| GPT-6.2 Astra fast | $16 | $80 | $20 | $0.80 |

Headline price claims (vendor): "50% less than Claude Fable 5.2 and GPT-6.2 Astra: $4 input and $20 output, against $8 and $40"; "25% less than the fast modes: $12 input and $60 output, against $16 and $80"; "2× faster to the coding agents' best pass rate" (R: resolve-05 §5.4). The 25% claim uses the Standard table only; the second table prices Pro Fast input at $18, above the $16 competitor fast price (R: resolve-05 §13 item 21).

**Resolve Unit**: 1 RU = $1 of usage at published token rates (R: resolve-05 §5.8).

**Traversal rate card**: none published in the folder (T: traversal-05 §8.5; traversal-06 "Pricing, plans and limits").

#### C4. Billing model and payment

- **Resolve** (R: resolve-05 §5.7, §5.8):
  1. Buy Resolve Units: "1 RU = $1 of usage, prepaid."
  2. ResolveAI does the work: investigates an alert or incident, answers a chat, or runs a task.
  3. Priced by tokens: everything the AI reads and writes, at the model's rate. Each investigation's cost is visible live.
  4. Units drawn down: only usage draws from the balance.
- **Resolve** Standard is "pay-as-you-go" with "monthly credit card billing without a commit", while the steps above say units are prepaid. Whether Standard is prepaid or postpaid is not clear (R: resolve-05 §5.7, §13 item 3).
- **Resolve** pricing FAQ: "a token is about three quarters of a word" (R: resolve-05 §5.8).
- **Resolve** background work (alert investigations and scheduled tasks) is "usage like any other", priced by tokens, with spend limits and team caps applying (R: resolve-05 §5.8).
- **Resolve** blog position (July 2026): "Resolve AI charges for the amount of work completed." Every inefficiency "comes out of Resolve AI's margin rather than a customer's invoice." Budget sized against "the number of alerts and incidents they expect to handle" (R: resolve-09 §7.1). Video version: charges "for the amount of work the agents do, the investigations run, and the root causes found, not for the tokens burned" (R: resolve-09 §7.2).
- **Resolve** summit recap: "We price on credits, not tokens"; credits "tie cost to the work the agent completes"; token billing described as unpredictable. No credit price or unit definition given (R: resolve-07 blog, AWS Summit NYC recap, Jun 16, 2026).
- **Resolve** re:Invent 2026 recap: buyers ask about pricing units (per investigation, per alert, per seat, per token), spend during alert spikes, and budgeting a year out (R: resolve-07 blog).
- **Resolve** AWS Marketplace: "Pay-as-you-go or through a private offer, drawn down against your AWS commit" (R: resolve-05 §7.6, Omni page).
- **Resolve** Omni trial: a new Omni customer gets up to $1,000 in Resolve tokens over 14 days; Resolve tokens spend against AWS commit (R: resolve-05 §7.6).
- **Resolve** Enterprise pricing claim: "Predictable pricing, known upfront: One rate card for your entire stack. No charge per seat, service, or volume of data." (R: resolve-05 §4.8).
- **Traversal** invoices: BYOC metering-based invoices for usage; licensing costs of Traversal billed separately (T: traversal-03 §9.3.6).
- **Traversal** does not publish a pricing unit beyond credits for usage limits (T: traversal-01 §7).

#### C5. Trials, offers and promotions

| Offer | Product | Terms | Eligibility | Source |
|---|---|---|---|---|
| "$30K in ResolveAI tokens" | Resolve | Set-up by the Resolve team; shadow first; go live on your terms; "No auto-renewal" | "Qualifying teams"; form requires first name, last name, work email, offer terms checkbox | R: resolve-05 §3.2; resolve-06 §9.1 try-for-free |
| Primary On-call 3-month offer | Resolve | 3 months at no cost from the date Resolve activates the account; access to on-call, alert investigation, incident, task and chat workflows | Approved "at its sole discretion"; not existing customers or paid POCs; must use PagerDuty, Grafana, Datadog or Rootly; not competitors | R: resolve-05 §10.4 on-call-offer-terms.html.txt |
| Primary On-call "first three months free" | Resolve | Launch offer in the SRE-1 post | Not stated | R: resolve-08 B15 / introducing-sre-1 |
| CloudWatch Omni trial | Resolve via AWS | Two weeks, up to $1,000 in Resolve Pro tokens | Omni customers only, started from Omni's admin portal | R: resolve-05 §10.5; resolve-07 |
| Combined AWS offer | Resolve + AWS | $1,000 in Resolve tokens over two weeks plus $1,000 AWS CloudWatch credits valid 30 days (OpenTelemetry ingestion) | Organizations new to both platforms; eligibility applies | R: resolve-05 §10.5; resolve-07 |
| Limited-time $30K token offer | Resolve | "for select customers who sign up this year" | Select customers | R: resolve-07 (Actions launch, Dec 14, 2026) |

- Offer deadline: accepted and activated "by December 31, 2026". One use per organization; not transferable; not combinable; no cash value; does not renew or convert automatically; Resolve may change, suspend or end it at any time (R: resolve-05 §10.4).
- The landing page says "Get $30K in tokens"; the T&C state no dollar amount (R: resolve-05 §10.4, §13 item 20).
- The offer requires that the customer "deploy Resolve AI in their production environment and add it to their paging path during the offer period" (R: resolve-05 §10.4).
- **Traversal** has no published trial or pricing offer in the folder (T: traversal-05 §8.5; traversal-06 "Pricing, plans and limits").

#### C6. Cost visibility and spend controls per run

- **Resolve**: live cost on every run; "Live cost per investigation and spend limits" included in all plans; spend limit per run; monthly cap per team and per org; run over its limit pauses for approval (R: resolve-05 §4.8, §5.6, §5.8).
- **Resolve** Apps: the analysis tool shows cost and latency by agent type with confidence intervals (R: resolve-01 §8.4).
- **Traversal**: no per-run cost display documented. Usage is in credits per investigation (T: traversal-01 §7).
- **Traversal** Worker cost is governed by Worker limits, not a per-run cap (T: traversal-01 §7.8).

### D. Onboarding and time to value

#### D1. Resolve onboarding

- **Entry**: sign up at `agent.resolve.ai`, use a playground organization, then **Switch to my org** and connect integrations (R: resolve-01 §17.3 / get-started.md).
- **Five use cases** offered at onboarding: debug with chat, alert triage, incident remediation, accelerate onboarding, code with production context (R: resolve-01 §1.1).
- **Adoption model** (four steps; R: resolve-05 §4.5, enterprise.html.txt):
  1. **Connect**: reads alerts, tickets and telemetry; credentials stay in your environment.
  2. **Shadow mode**: shows what it would do on every alert; production stays untouched. Stated as coming first.
  3. **Approve**: teams approve each action; every decision carries its evidence.
  4. **Delegate**: you choose which routine work runs on its own, team by team.
- **Speed claims**: "ResolveAI deploys in a day. Two weeks from shadow mode to taking live alerts." (R: resolve-06 §1.1, §10 "Time to live"). Two weeks is not stated as fixed or typical (R: resolve-06 §12 item 18).
- **Primary On-call setup** (five steps; R: resolve-01 §3.4):
  1. Connect the paging tool; send a test event where supported; check health checks on **Integrations**.
  2. Turn on auto-investigations: Team > Settings > On-call and Investigations > Alerts > Add filter; set **Investigate**.
  3. Trust building: leave on **Investigate**; the engineer is still paged; Resolve records **Would close** or **Would escalate**; review, leave feedback, tune. Expect many **Would escalate** at first.
  4. Put Resolve on the pager: change to **Handle pages**; the change is pending until **Review and apply**.
  5. Keep reviewing decisions; review each other filter the same way before **Handle pages**.
  - Warning: do not set a filter to **Handle pages** before reviewing its decisions. Activity line on a Handle-pages filter counts pages handled, closed and escalated over the last 30 days (R: resolve-01 §3.4).
  - Trust-building duration not stated (R: resolve-01 §17.2).
- **Incident channel setup** (R: resolve-01 §4.2): choose auto-join webhook or channel name pattern; set Proactively share insights, Catch up new participants, Auto-pin agent summary; test with `inc-test-sev3`.
- **Knowledge setup order** (seven steps; R: resolve-01 §10.11): create the team with a description and mirror on-call rotations; write Resolve.md; add dashboard guidance for most-used dashboards; attach runbooks to highest-volume alerts; include general documents; add skills; iterate.
- **Guidance files** (customer): "where a new human engineer might take months... Resolve AI gets there in days" (R: resolve-05 §8.8, Gametime). Setup "not plug-and-play; trust develops over days" (R: resolve-08 B19).
- **Pilot without logs or Satellite** still worked on Datadog APM alone (R: resolve-08 B19, Gametime).
- **Production readiness claim (2024)**: "in under six months" (company claim) (R: resolve-08 B-section / introducing-resolve-ai).
- **Satellite install** is a Helm chart with a single `helm install` and a verification on the Kubernetes Integrations page (four steps) (R: resolve-05 §7.3).

#### D2. Traversal onboarding

- **Setup checklist** on the Investigations page: shown under the input; the user cannot start an investigation while it is open. Click **Connect** next to each missing integration; start once indexing finishes. SaaS only (T: traversal-01 §1.1.1).
- **Integrations**: "Start with telemetry... If you're on Datadog, connect that first. Once telemetry is in place, add GitHub and productivity tools." Tiles show counts ("2 connected · 1 needs attention") and per-connection health checks (T: traversal-01 §1.2.2).
- **No Knowledge Bank setup required**: "Traversal investigates without Knowledge Bank setup. What is added refines it." (T: traversal-01 §6.10). "Traversal maps entities, dependencies, and baselines the moment it connects" (T: traversal-05 §2.1.3).
- **Production World Model getting started** (three steps): connect your stack (read-only, agentless), the model builds itself, it keeps itself current (T: traversal-05 §2.1.3).
- **Worker deploy**: six steps in the console (location, channel and name, type, instructions, deploy); channel Worker posts an arrival message and starts catching up on history (T: traversal-01 §3.7.3).
- **Workspace scan**: admin-only; recommendations; nothing deploys until approved (T: traversal-01 §3.7.2).
- **Access tiers for a pilot** (T: traversal-07 blog, procurement post): telemetry-store API (default and fastest, read-only), data pipeline (Kafka, Cribl, OpenTelemetry), agent or sidecar (not the default).
- **Pilot method**: a four-step pilot with data buckets and a five-tier confidence scorecard (T: traversal-07 blog, how-should-you-evaluate post).
- **Shadow or pilot results**: a four-week pilot on four business-critical applications (PepsiCo) (T: traversal-05 §10.2); a four-day backtest on 25 real incidents (crypto exchange) (T: traversal-05 §10.2).

#### D3. Time-to-value claims

| Claim | Product | Source |
|---|---|---|
| Deploys in a day; two weeks from shadow to live alerts | Resolve | R: resolve-06 §1.1 |
| Production-ready in under six months (2024) | Resolve | R: resolve-08 (introducing-resolve-ai) |
| Guidance gets a new engineer's knowledge "in days" | Resolve | R: resolve-05 §8.8 |
| "7 days from deployment to actionable RCA" | Traversal | T: traversal-05 §2.1.4 |
| Crypto exchange: production-ready within 7 days | Traversal | T: traversal-05 §8.2 |
| Initial version within about a week of data access, then about a week to calibrate; production-ready RCA under two weeks | Traversal | T: traversal-07 blog |
| "Customers seeing value in under two weeks" | Traversal | T: traversal-06 blog |
| "Days to weeks, not quarters" | Traversal | T: traversal-06 blog (FAQ) |
| Fortune 100 on-prem: integrated into frontline operations in under six months | Traversal | T: traversal-05 §8.2 |
| Average engineer loses seven hours per week to troubleshooting (no source) | Traversal | T: traversal-06 blog |

---

## Part A (continued, company and market)

### E. Company facts

#### E1. Identity and positioning

- **Resolve**: company name used interchangeably as "Resolve AI", "ResolveAI", "Resolve" and "Resolve.ai" (R: resolve-05 §0; resolve-09 §11.1).
  - Taglines seen over time: "the agentic AI company for software engineering" (2025); "AI for prod" / "AI for running and operating software in production" (2026); "the AI Lab building models and SRE agents" (Nov 2026 press dateline) (R: resolve-09 §11.1; resolve-05 §1.1).
  - Category vocabulary: "AI SRE", "AI for prod", "AI for building on prod", "Superhuman SREs", "Digital SREs for all production work", "Machines on call for humans" (R: resolve-05 §1.1).
  - Mission lines: "Advancing how AI runs software"; "help every engineer run software effortlessly" (R: resolve-05 §1.1). Labs mission: "Enable AI systems to safely and reliably operate the world's production software" (R: resolve-05 §1.1, §6.1).
  - Positioning: "Connect, don't consolidate" (R: resolve-05 §1.1, §4.3); "Alert correlation groups related alerts. Resolve investigates them." (R: resolve-05 §1.1).
  - Thesis: "Systems of Record ... Systems of Knowledge"; Resolve calls itself "the System of Knowledge that drives the business" (R: resolve-05 §1.1).
- **Traversal**: "the AI SRE (site reliability engineering) platform" and "the AI SRE for the enterprise" (T: traversal-05 §1.1).
  - Thesis: "This is a causality problem. Not an observability problem." (T: traversal-05 §1.1).
  - Direction: "self-driving production" (T: traversal-05 §1.1, §12).
  - Maturity framing: an "L0-L5 maturity ladder" for AI SRE, and "a frontier model pointed at your observability stack is not an AI SRE" (T: traversal-05 §1.1, ebook).
  - Named components: **Production World Model** and **Causal Search Engine**, with **Causal Indexer** and **Agentless Data Capture** (T: traversal-05 §2).

#### E2. Founding and founders

- **Resolve**:
  - Founded: "October 2024" (About page) (R: resolve-05 §1.2). Launch posts are dated September 2024 ("Introducing Resolve AI", Sept 24, 2024; "How we built Resolve AI", Sept 26, 2024). See Part C.
  - **Spiros Xanthos**, Founder and CEO. Helped create OpenTelemetry; founded Log Insight (acquired by VMware) and Omnition (acquired by Splunk); SVP and GM Observability at Splunk (R: resolve-06 §5.2 author bio; resolve-05 §1.2; resolve-08 B17).
  - **Mayank Agarwal**, Founder and CTO. Chief Architect of Splunk Observability (R: resolve-05 §1.2). Met Xanthos about 20 years ago at University of Illinois Urbana-Champaign; working together since 2012 (R: resolve-05 §1.2).
  - Two prior exits, to Splunk and VMware. Co-created OpenTelemetry (R: resolve-05 §1.2; resolve-09 §1.1).
  - **Steven Karis**: Chief Architect and Founding Engineer (R: resolve-08 B17).
  - **Dhruv Mahajan**: joined Apr 2026 as Chief AI Scientist to lead Labs; previously led post-training for Llama at Meta (R: resolve-09 §1.2).
  - **Jason Forget**: appointed President and founding Chief Revenue Officer, press release Aug 17, 2026; previously President and CRO at Cockroach Labs; claims scaling companies "from less than $1M ARR to $350M+ in ARR" and new bookings "up 128% quarter over quarter" (company claims) (R: resolve-05 §1.2; resolve-09 §1.3).
  - Emilios Nicolaou joined "when ResolveAI had zero funding, zero customers, and not even an office" (R: resolve-05 §1.2).
- **Traversal**:
  - Founding year not stated in the folder (T: traversal-05 §14).
  - Founders on the About page: **Anish Agarwal** (Professor of Operations Research and Computer Science, Columbia University; MIT PhD; formerly Boston Consulting Group, Amazon Core AI and Microsoft Research). Named as CEO in videos and podcasts (T: traversal-05 §1.3).
  - **Raaz Dwivedi** (Professor, Cornell Tech; UC Berkeley PhD; postdoc at Harvard and MIT; formerly Microsoft Research and WorldQuant; causal ML and RL) (T: traversal-05 §1.3).
  - **Raj Agrawal** (MIT PhD; formerly Basis and Arbilex; graphical models and large-scale ML) (T: traversal-05 §1.3).
  - **Ahmed Lone** (Penn bachelor's in Computer Science and Finance; formerly Citadel Securities; previously a high-frequency quant trader) (T: traversal-05 §1.3).
  - "Three of our cofounders hold PhDs in machine learning, and two are professors." (T: traversal-05 §9.6).
  - Traversal blog names cofounders as "from MIT, Berkeley, Columbia, and Cornell" (T: traversal-09 §15.1).
  - Traversal is described as "NYC-based" (T: traversal-06 blog, American Express announcement).

#### E3. Funding and valuation

| Date | Company | Event | Amount and terms | Investors named | Source |
|---|---|---|---|---|---|
| Sep 2024 | Resolve | Seed | $35M, led by Greylock | Unusual Ventures; angels | R: resolve-08 B17 / introducing-resolve-ai |
| Jun 17, 2025 | Traversal | Emerges from stealth | $48M | Sequoia, Kleiner Perkins | T: traversal-05 §1.4 press |
| Jun 19, 2025 | Traversal | Seed and Series A announced | $48M combined seed and Series A | Sequoia, Kleiner Perkins; participation from NFDG and Hanabi | T: traversal-06 blog; traversal-08 launch |
| Feb 2, 2026 (blog); Feb 4, 2026 (press); Feb 11, 2026 (roundtable) | Resolve | Series A | $125M non-blended at $1B valuation; total funding more than $150M, "16 months after emerging from stealth" | Lightspeed (lead); Greylock, Unusual Ventures, Artisanal Ventures and A* above pro rata | R: resolve-08 B17; resolve-09 §1.1; resolve-07 |
| Mar 3, 2026 | Traversal | Strategic investment and partnership | Investment not quantified | American Express (Amex Ventures) | T: traversal-05 §1.4; traversal-06 |
| Apr 16, 2026 | Resolve | Series A extension and Labs launch | $40M at $1.5B valuation; total raised above $190M, "18 months after emerging from stealth" | DST Global, Salesforce Ventures (lead) | R: resolve-09 §1.2 |
| Nov 3, 2026 | Traversal | Series B | $120M at $1B valuation | Co-led by Kleiner Perkins, Redpoint and Khosla Ventures; participation from Sequoia, Battery Ventures and Amex Ventures | T: traversal-05 §1.4; traversal-09 §15.1 |

- Resolve "About" page: valuation $1.5B; "more than $190M" funding (R: resolve-05 §1.2).
- Named angels (Resolve blog, Sept 2024 launch): Fei-Fei Li, Jeff Dean, Matt Garman, Sridhar Ramaswamy. The About page lists them under "AI Visionaries" without saying who invested (R: resolve-08 B-section; resolve-05 §1.2).
- Resolve About page investor names: Rahul Mehta (DST Global), Sebastian Duesterhoeft (Lightspeed), Saam Motamedi (Greylock), John Vrionis (Unusual Ventures) (R: resolve-05 §1.2).
- Resolve Greylock claim: "largest seed check they have written for any company ever", as stated (R: resolve-08 B-section, post-resolve-is-live).
- Traversal growth claims (vendor): "ARR increasing more than 9x and usage growing 100x" over the past year (T: traversal-05 §1.4); "monthly investigations have grown more than 100-fold, from 513 to nearly 73,000" this year (T: traversal-09 §15.3); "roughly two-thirds of usage now extends beyond root cause analysis" (T: traversal-09 §15.2).
- Traversal total raised: not stated in the folder.
- Resolve stated use of funds (Series A): product development, expansion of engineering and go-to-market teams, enterprise adoption (R: resolve-09 §1.1). Traversal Series B priorities: hiring for research, engineering and go-to-market (T: traversal-09 §15.1).

#### E4. Team, headcount and hiring

- **Resolve**: "125+ team members" (Feb 2026) (R: resolve-08 B17). Labs staff: researchers ("advancing reasoning, post-training, reinforcement learning, evaluation, and agent systems"), systems engineers ("including the co-creators of OpenTelemetry") and customers (R: resolve-05 §6.1).
- Resolve SRE-1 training: "a team of 16 AI researchers over a final run of 7.4 days on up to 512 GPUs" (R: resolve-09 §2.2).
- Resolve SRE-1 build: "one researcher oversaw 16,182 agents over 19 weeks; 70% to 95% of agents were started by other agents" (R: resolve-08 B11).
- Resolve hiring areas for Labs: complex reasoning, long-horizon multi-agent interaction, RL over massive environments, ambiguous evaluations (R: resolve-08 B-section, introducing-resolve-ai-labs).
- Resolve "Labs ... a strategic investment" (R: resolve-09 §1.2).
- Resolve People titles conflict across pages: Brooke Daniels (byline "Head of Operations", body "Head of Enterprise and Partnerships"); Josh Grose ("Founding Team Member" and "Head of GTM"); Sean Bell ("runs ResolveAI's Applied labs" and "Member of Technical Staff, ResolveAI Labs"); Edward Li (R: resolve-09 §11.1).
- **Traversal**: headcount not stated. Team categories: **AI Researchers** (PhDs and professors in causal ML, scalable data systems and AI explainability), **AI Engineers**, **High-Stakes Operators** (from high-frequency trading and similar), **Enterprise Infra Builders** (PMs and designers from observability, DevOps and infrastructure) (T: traversal-05 §1.3).
- Traversal research: "broader team of accomplished PhD researchers" with no numbers (T: traversal-05 §13.1 item 23).
- Careers: "See open roles" link on the research page (T: traversal-05 §9.6).

#### E5. Customers and case-study metrics

Both tables are vendor claims unless noted. Anonymised customers are listed as the sources describe them.

**Resolve**

| Customer | Metric as printed | Basis | Source |
|---|---|---|---|
| MSCI | Time to root cause up to 17x faster; reported incidents down 77%; 80%+ of critical incident triage by Resolve; client cases down 46% from peak (June 2026) | Company-level; one P3 incident at 14 min; historic 3–4 hours to identify the system | R: resolve-05 §8.2, §8.11 |
| DoorDash Ads | Time to root cause up to 87% faster; investigation 40 min to 1 min (one example); 2x accuracy vs an alternative; over 50 engineers in Ads use it in incidents; "$1B+ ads platform" | Vendor; evaluation | R: resolve-05 §8.3 |
| DoorDash (incident) | 105-minute difference "could represent up to $200,000 in potential revenue preservation" | Vendor estimate | R: resolve-05 §8.3 |
| Coinbase | Investigation time 72% faster; root cause under 10 minutes; 100+ engineers in 250+ weekly sessions; median first response "in seconds" | Vendor; usage | R: resolve-05 §8.4, §8.11 |
| Zscaler | Investigation time 75% faster; 30%+ fewer engineers per incident; 150K+ alerts a month with about 120 escalating to incidents; DNS issue found 2+ hours before a bridge | Vendor; one evaluation case | R: resolve-05 §8.5 |
| Salesforce | MTTR about 60% reduction; alert triage about 70% faster; investigation time about 30% reduction; one incident diagnosed in 10 minutes; 70%+ of paging alerts closed without waking an engineer (dark launch, CRM Analytics team) | Vendor; dark-launch scope | R: resolve-05 §8.6; resolve-06 §10 |
| Blueground | Time to root cause 4x; incidents over 20 minutes now under 5; 100% of alerts investigated; "10-15 minutes saved per alert" (customer quote, Mar 2025) | Vendor; customer quote | R: resolve-05 §8.7; resolve-07 §Blueground |
| Gametime | Night-time "is this critical?" answer from 30–45 minutes to seconds; about 200 PRs a week, 70–80% AI-generated | One engineer's account | R: resolve-05 §8.8; resolve-08 B16 |
| Global NoSQL database (anonymised) | "Expected reductions: 60% in MTTR"; "100s of eng hrs saved per month" | Expected, not measured | R: resolve-05 §8.9 |
| Financial Services Co. (anonymised) | "2x productivity lift" | Anonymous | R: resolve-05 §8.10 |
| Cloud Security Provider (anonymised) | Same root cause as humans "4-5 hours before an incident actually happened" | Anonymous | R: resolve-05 §8.10 |
| Platform-wide (SRE-1 press) | Up to 80% of paged alerts handled without escalating; 10x improvement in MTTR; up to 95% root-cause accuracy; about 2x incidents solved vs coding-agent harnesses (178 alerts) | Vendor | R: resolve-09 §2.2; resolve-08 B16 |
| Platform-wide (home) | 2x accuracy: 63% vs Codex 31% and Claude Code 29% of verified production incidents solved; 4.9 min vs 10.6 and 13.5 min to coding agents' best pass rate; 50% relative cost; 80% of pages closed; 10x faster MTTR; 64% fewer incidents | Vendor; no sample size or window | R: resolve-05 §2.2 |
| Platform-wide (about) | "95% RCA accuracy" with no definition | Vendor | R: resolve-05 §13 item 17 |

**Traversal**

| Customer | Metric as printed | Basis | Source |
|---|---|---|---|
| Aggregate (all customers) | 43% MTTR reduction average; 4,510 engineering hours saved "average per customer" | Site figure | T: traversal-05 §10.1 |
| Aggregate (blog) | "around 40% reduction in MTTR" across enterprise clients; FAQ "roughly 40% average" | Blog figure (conflicts with 43%) | T: traversal-06 blog |
| Nubank | 92% of root causes helpful; 0 misleading responses; 10 min median to final answer; "Five weeks into our Traversal rollout" | Helpfulness, not accuracy | T: traversal-05 §10.2 |
| PepsiCo | Pilot: 4 weeks on 4 applications; over 80% RCA accuracy; 500+ engineering hours saved per month; 700+ high-severity alerts eliminated; investigation time down 70%; 200%+ more alert processing capacity; 500,000+ alerts a month; planned rollout to 66 applications | Vendor; reuses 500 hours for two metrics | T: traversal-05 §10.2; §13 item 7 |
| PepsiCo (Alert Intelligence page) | 500K+ alerts triaged autonomously a month; $10M projected annual savings | Projected | T: traversal-05 §3.1.4 |
| DigitalOcean | 38% MTTR reduction (video body says 40%); about 3,600 engineering hours a year; 73% of in-scope incidents with the right logs, metrics or PRs found; 50+ engineers a month; 30 to 300 million logs per incident | Vendor | T: traversal-05 §10.2, §10.3, §13 item 5 |
| DigitalOcean (Code Resilience) | 21% fewer incidents across the organization | Not on the case study | T: traversal-05 §3.4.4 |
| Cloudways (Copilot) | 70% MTTR reduction; 96,000 engineering hours a year ("on track to save"); 845k+ customer applications; 125k+ annual investigations; over 1,000 investigations a day, expected to reach 4,000 | Vendor | T: traversal-05 §10.2 |
| Fortune 100 financial services (unnamed) | 32% reduction in potential MTTR; 82% RCA accuracy in scope; 250 billion logs of interest a day; 92% faster production queries and about 34 hours a week per team (Production Support) | Vendor; Amex mentioned but not confirmed as this customer | T: traversal-05 §10.2, §3.5 |
| Leading global crypto exchange (anonymised) | Exact root cause on about one third of 25 incidents; 75% RCA accuracy (bullseye or narrowed scope); projected 40%+ MTTR reduction; 2,000+ senior engineering hours a month (site: projected; blog: "reclaimed roughly") | Vendor | T: traversal-05 §10.2; traversal-09 §10 |
| Harvey | Quote only (CTO); metrics beside the quote on the home page are ambiguous | Vendor | T: traversal-05 §10.2, §13 item 6 |
| Amex, Capital One | Named as production customers; no case study in folder | Named only | T: traversal-05 §10.2; traversal-06 |
| Home page cards | 700+ high-severity alerts eliminated (PepsiCo); 2,000+ senior engineer hours a month projected (crypto); 32% MTTR (Amex-linked card) | Vendor | T: traversal-05 §10.4 |

**Customer names by date (Resolve)**: Blueground, DataStax, Uni (2024); DoorDash, Coinbase, Zscaler, Salesforce (2025); MongoDB and MSCI added Feb 2026 (MongoDB absent from Apr 2026); Autodesk added Aug 2026; Figma, Nasdaq and SAP added Nov 2026 (R: resolve-09 §11.1). Other named references: Snowflake (design partner for SRE-1 training), AWS (exclusive SRE agent partner at Omni launch), Robinhood (About page), Toast (heroes story), Yelp, Guidewire (insight quotes) (R: resolve-05 §8.10).

**Customer names by date (Traversal)**: PepsiCo, DigitalOcean, Cloudways (2025 case studies); Fortune 100 financial services (Mar 2026); crypto exchange (Jun 2026); Nubank, Harvey, Blackstone, American Express, Capital One, Kraken (mentioned in BYOC post) across later pages; the folder notes these lists differ between pages (T: traversal-09 §11).

#### E6. Recognition and press

- **Resolve**: press releases and coverage listed on the About page: SRE-1 release (Nov 18, 2026); Jason Forget appointment (Aug 17, 2026); McKinsey "ResolveAI CEO Spiros Xanthos: AI's impact on software production systems" (Jun 25, 2026); SiliconANGLE "Custom model training is bringing enterprise AI from experimentation to production" (Jun 2, 2026). Named as one of the TechCrunch Disruptors 60 Class of 2026 (title only in folder) (R: resolve-05 §1.3; resolve-09 §10).
- **Traversal** awards (listed, no criteria): Best in Business 2026 (Inc.); Next Big Things in Tech 2026 (Fast Company); Best Workplaces for Innovators 2026 (Fast Company); The InfraRed Report (Redpoint); Talent Density Index (Paraform); AI64 (Redpoint); 60 AI Disruptors (Greenfield and Disrupt); Hot 25 Startups (Harmonic); 2026: This is AGI (Sequoia); Autonomous IT Platforms (Constellation ShortList) (T: traversal-05 §1.5).
- **Traversal** press headlines: "American Express Taps Traversal to Transform Site Reliability Engineering with AI" and "American Express Partners with and Invests in AI Operations Startup Traversal" (Mar 3, 2026); "The Billion-Dollar Business Of Fixing What AI Builds" (Nov 3, 2026) (T: traversal-05 §1.6).

#### E7. Testimonials and endorsements used in marketing

- Resolve: Mukul Karnik, VP of AWS Observability: CloudWatch Omni launch (R: resolve-05 §7.6). Vivek Raghunathan (Snowflake SVP Engineering): design partner for Cortex Training used for SRE-1 (R: resolve-05 §6.2). Misha Kuperman (Chief Reliability Officer and GM, Zscaler): "significant opportunity" on SRE-1 (R: resolve-05 §6.2).
- Traversal: Shay Banon (Elastic CTO) and Harrison Chase (LangChain CEO) on the About page; "Traversal uses Elasticsearch with AI agents" (T: traversal-05 §1.3). Alex Palcuie (SRE Lead, Anthropic): "We can't trust LLMs for incident response..." (T: traversal-09 §15.4, context not stated). Bratin Saha (ex-CTO and CPO, DigitalOcean): "root causes in under a minute" (T: traversal-05 §10.5).

### F. Market and positioning

#### F1. Market and category claims

- **Resolve**:
  - "$100B opportunity" in software operations (2024 claim) (R: resolve-08 B-section, introducing-resolve-ai-labs / post-resolve-is-live).
  - Engineering teams "spend up to 70% of their time running production" (vendor claim) (R: resolve-01 §1.1).
  - "Only 35% of engineering leaders report significant ROI from AI investments" (no source on page) (R: resolve-09 §7.4).
  - Build-vs-buy TCO calculator: sample output (illustrative, not a price): Year 1 TCO $1.56M; steady state $1.27M; time to production 3 months; people $801K; infrastructure $582K; ops tooling $175K; LLM tokens $0K; defaults "drawn from 800+ real account profiles" (vendor claim) (R: resolve-06 §9.3).
  - DIY cost model (Resolve blog, not Resolve pricing): evaluations about $1.8M in year one; "a hundred investigations a month run about $6K"; about 4.5 FTE specialised engineers steady state (R: resolve-08 B-section, six-reasons post).
- **Traversal**:
  - Problem statistics on the Why page, unsourced on the page: $600B lost annually to downtime across the Global 2000; 41% of executives say customers detect outages first; 50% of developers spend 10+ hours weekly on incidents (T: traversal-05 §1.2).
  - Series B post (vendor-cited): unplanned outages cost Global 2000 companies "a combined $600 billion in 2026, up 50% in two years" (T: traversal-09 §15.3).
  - Ebook: Gartner forecast that 85% of enterprises will use an AI SRE platform by 2029, up from under 5% in 2025 (Gartner source not in folder) (T: traversal-05 §12).
  - Blog: Gartner 40% of enterprise applications with task-specific AI agents by 2026, from under 5% in 2025 (T: traversal-06 blog, cited) (T: traversal-06).
  - Blog: ITIC 2024, downtime above $300,000 an hour for over 90% of mid-size and large enterprises (T: traversal-06, traversal-08).
  - Blog: Uptime Institute, 57% of respondents said their most recent major outage cost over $100,000 (T: traversal-07 blog).

#### F2. Positioning against adjacent categories

- **Observability vendors**: Traversal: "Observability surfaces signals for a human to interpret... An AI SRE reasons over those signals causally" (T: traversal-05 §1.1). Traversal: "does not replace your observability stack" (T: traversal-05 §11.2).
- **Alert correlation and alert routing**: Resolve: "Alert correlation groups related alerts. Resolve investigates them." (R: resolve-05 §1.1). Traversal Alert Intelligence: ranks by business impact, not frequency (T: traversal-05 §3.1).
- **Incident management platforms**: Traversal "works before, during and after incidents" and does not replace on-call or status pages (T: traversal-05 §11.2, incident.io row).
- **DIY agents**: Resolve: "Agents that can fix your production issues need research-grade architecture around the model" (R: resolve-05 §1.1). Four DIY failure modes: Context, Hallucinations, Guardrails, Memory (R: resolve-05 §10.1). Resolve's build-vs-buy page: "Ten million log lines don't fit in any context window" (R: resolve-05 §10.1).
- **Frontier coding agents**: Resolve compares to Codex and Claude Code (R: resolve-05 §6.4, §2.2). Traversal benchmarks against frontier models with MCP or raw API access (T: traversal-05 §9.5).

#### F3. Comparison pages and named competitors

- **Traversal** comparison pages: vs Datadog, vs incident.io, vs NeuBird, vs Resolve AI, vs Rootly (T: traversal-05 §11). Shared claims: causal reasoning, "Nothing to teach it. Nothing to maintain.", "82%+ accurate remediation", "<5 min from alert to root cause", "85%+ MTTR reduction", "3,600 engineering hours saved a year" (T: traversal-05 §11.1).

| Competitor | Traversal's characterisation | Traversal's counter-position | Source |
|---|---|---|---|
| Datadog | Watchdog RCA is scoped to APM and four supported cause types; Bits AI is powered primarily by Datadog-native data | Reasons over multi-vendor telemetry; "most enterprises" run both | T: traversal-05 §11.2 |
| incident.io | Incident management platform with on-call, status pages and an AI Investigations product that starts only when an incident is declared; Nexus is "a production intelligence model" | Works before, during and after incidents | T: traversal-05 §11.2 |
| NeuBird | Queries telemetry when the investigation starts; memory grows only from conclusions engineers approve; relies on runbooks | Continuously updated model; learns on its own; works for novel failures | T: traversal-05 §11.2 |
| Resolve AI | "Lives in markdown"; skills maintained manually and "decay with every deploy if untouched"; a "reasonable entry point" for routine incidents in small environments | Self-maintaining model; auto-learning Knowledge Bank | T: traversal-05 §11.2 |
| Rootly | AI SRE is an investigation layer that "surface[s] probable root causes with confidence scores" (Rootly's own description) | One evidence-backed causal diagnosis and a remediation path; Rootly leaves a ranked shortlist | T: traversal-05 §11.2 |

- All competitor descriptions are Traversal's characterisation; no competitor source is in the folder (T: traversal-05 §11.3).
- Competitor pricing data cited in Traversal blogs (not Traversal product data): Datadog Bits Investigation about 2 minutes and about $2.50 per investigation (Dec 2026); Datadog AI usage metered in AI credits, "about 6.5 credits per investigation" in one post and "about four credits" in another; Dynatrace Intelligence SRE Agent GA Nov 11, 2026, not available to Dynatrace Managed customers, $0.10 per AI unit; PagerDuty "per-user pricing"; Rootly and others "through sales" (T: traversal-07 blog).
- Resolve comparisons in its own pages: "Connected, never replaced" (Resolve vs observability stack) and "Connect, don't consolidate" (R: resolve-05 §4.2–4.3). Resolve does not publish named-competitor comparison pages in the folder.

#### F4. Benchmarks used as market proof

| Benchmark | Owner | Scope | Headline | Source |
|---|---|---|---|---|
| SRE-1 pass rate on 49 difficult live cases | Resolve | 49 cases, each run five times; LLM judges score causal chain at least 0.8 | Pareto frontier of pass rate vs cost; single-run pass rate 6.9% before RL, 38.8% after | R: resolve-05 §6.2; resolve-08 B19; resolve-09 §2.2 |
| Whole-system alert benchmark | Resolve | 178 production alert investigations graded against verified root causes | About twice as many incidents solved as general coding agents; 15–25% higher root-cause score on the hardest third | R: resolve-09 §2.2 |
| Traversal-bench (internal) | Traversal | Fortune 100 financial services; 25 real Sev 1–3 incidents; 4,000+ services; 500+ TB/day telemetry; blinded pairwise RCA | Incident RCA Elo: Traversal (Jul 2026) 1696 vs best direct-access 1441; +255 Elo; 83% RCA win rate vs strongest baseline; 9.5 min vs 19.7 min median | T: traversal-05 §9.5 |
| ORCA-bench | Traversal with Columbia and Cornell Tech | 19 microservices in 13 languages; 1,079 expert-validated RCA tasks; 50+ GB telemetry; five frontier models | Best frontier-model RCA accuracy on medium tasks 25.3%; implausible root causes 7% to 40%; accuracy drop without source code 9–16 points | T: traversal-05 §9.4 |
| OpenRCA 2.0 | Third party | Fault-injection testbeds | 11 frontier LLMs recovered exact root-cause set in 20.7% of cases | T: traversal-07 blog |
| Crypto exchange backtest | Traversal (customer) | Four-day backtest on 25 real incidents | Bullseye on about one third; 75% RCA accuracy | T: traversal-05 §10.2 |

- Resolve's "passes" are scored by LLM judges against a reference chain (SRE-1 page) and by "verified reference, expert SREs" (pricing and agentic-system pages). The calibration groups differ (R: resolve-05 §13 item 8).
- Traversal-bench latency "9.5 min" does not match the headline "<5 min" to root cause (T: traversal-05 §13 item 11).

### G. Launch and milestone timelines

#### G1. Combined milestone timeline (both companies, date order)

Dates are as printed in each source. Conflicts within a row are kept.

| Date | Company | Milestone | Source |
|---|---|---|---|
| Sep 24, 2024 | Resolve | "Introducing Resolve AI": launch product AI Production Engineer; $35M seed led by Greylock with Unusual Ventures | R: resolve-08 (index #8) |
| Sep 26, 2024 | Resolve | "How we built Resolve AI"; "AI Production Engineer" deep dive | R: resolve-08 (#4, #16) |
| Oct 2024 | Resolve | "Founded" (About page) | R: resolve-05 §1.2 |
| Nov 25, 2024 | Resolve | "Resolve AI is Live: Launch Success and What's Next" ("over 100 demos") | R: resolve-08 (#13) |
| Jun 17, 2025 | Traversal | Emerges from stealth with $48M from Sequoia and Kleiner Perkins | T: traversal-05 §1.4 |
| Jun 19, 2025 | Traversal | Seed and Series A announced to "launch the AI SRE for the Enterprise" | T: traversal-06 |
| Jul 16, 2025 | Resolve | Resolve AI available on AWS Marketplace ("AI Agents and Tools" category) | R: resolve-07 |
| Oct 9, 2025 | Traversal | DigitalOcean case study | T: traversal-06 |
| Oct 14, 2025 | Traversal | Cloudways launches Copilot (Agentic SRE) powered by Traversal | T: traversal-06; traversal-05 §10.2 |
| Nov 13, 2025 | Resolve | Expands coverage for AWS (IAM integration, conversational investigation, five-step onboarding) | R: resolve-08 (#12) |
| Nov 26, 2025 | Resolve | Atlassian MCP support (Jira, Confluence) | R: resolve-07 |
| Dec 13, 2025 | Resolve | AWS re:Invent 2025 recap: free preview of self-service product with sandbox | R: resolve-07 |
| Feb 2, 2026 | Resolve | $125M Series A at $1B, led by Lightspeed (blog); press release dated Feb 4 | R: resolve-08 (#19); resolve-09 §1.1 |
| Feb 4, 2026 | Resolve | "Introducing AI for prod" (vision post says it was introduced in March) | R: resolve-08 (#6) |
| Feb 17, 2026 | Traversal | "Announcing Alert Intelligence" (changelog dates the feature Apr 28, 2026) | T: traversal-06 |
| Mar 1, 2026 | Traversal | Production World Model introduced | T: traversal-06 |
| Mar 2, 2026 | Traversal | Causal Search Engine introduced | T: traversal-06 |
| Mar 3, 2026 | Traversal | Amex Ventures strategic investment | T: traversal-06 |
| Mar 28, 2026 | Traversal | Traversal MCP introduced (changelog dates MCP Apr 15, 2026) | T: traversal-06; traversal-02 [86] |
| Apr 7, 2026 | Resolve | "Introducing Resolve AI Labs" (press release dated Apr 16) | R: resolve-08 (#7) |
| Apr 10, 2026 | Traversal | Knowledge Bank (changelog entry 88) | T: traversal-02 [88] |
| Apr 13, 2026 | Traversal | Post-mortems (changelog) | T: traversal-02 [87] |
| Apr 16, 2026 | Resolve | $40M Series A extension at $1.5B led by DST Global and Salesforce Ventures; Resolve AI Labs launched | R: resolve-09 §1.2 |
| Apr 27, 2026 | Traversal | Sessions API (changelog entry 84); "AI SRE for the Enterprise" solution brief | T: traversal-02 [84]; traversal-05 §12 |
| Apr 28, 2026 | Traversal | Alert Intelligence (changelog entry 83) | T: traversal-02 [83] |
| May 18, 2026 | Resolve | "Our Vision for AI for Prod" | R: resolve-08 (#25) |
| May 21, 2026 | Resolve | Always-on background agents; multi-agent investigation architecture (more than 2x accuracy); REST API and MCP server access; governed actions | R: resolve-09 §2.1; resolve-07 |
| Jun 1, 2026 | Traversal | Lightning mode (changelog) | T: traversal-02 [75] |
| Jun 2, 2026 | Resolve | SiliconANGLE feature, "Custom model training..." | R: resolve-05 §1.3 |
| Jun 2, 2026 | Traversal | Crypto exchange case study date | T: traversal-05 §10.2 |
| Jun 16, 2026 | Resolve | AWS Summit NYC recap: "We price on credits, not tokens"; "Bag More 9s" | R: resolve-07 |
| Jun 25, 2026 | Resolve | McKinsey feature on Xanthos | R: resolve-05 §1.3 |
| Jun 26, 2026 | Resolve | "The Failures That Led to 2x Agent Accuracy Improvement" | R: resolve-07 |
| Jun 30, 2026 | Traversal | Traversal Workers introduced; beta, enabled per team (changelog entry 60) | T: traversal-02 [60]; traversal-06 |
| Jul 1, 2026 | Resolve | "6 Pillars of an Agentic Harness" | R: resolve-07 |
| Jul 2, 2026 | Resolve | "How to delegate your on-call workload to AI agents" | R: resolve-07 |
| Jul 7, 2026 | Traversal | Single-tenant SaaS deployment (changelog entry 58) | T: traversal-02 [58] |
| Jul 14, 2026 | Resolve | "6 reasons DIY agents fail" (ebook) | R: resolve-08 (#20) |
| Jul 17, 2026 | Resolve | "Proactively run production tasks with background agents" (earlier index says Jun 23) | R: resolve-08 (#15); resolve-07 |
| Jul 20, 2026 | Traversal | Analytics page revamped; thinking depth on the Sessions API (changelog entries 53–54); Causal Indexer post | T: traversal-02 [53][54]; traversal-06 |
| Jul 29, 2026 | Resolve | "Why Resolve AI: Token Efficiency at Scale" (charges for completed work) | R: resolve-09 §7.1 |
| Jul 29, 2026 | Traversal | Agentless Data Capture post | T: traversal-06 |
| Aug 10, 2026 | Traversal | Traversal comes to Microsoft Teams (changelog entry 50; blog dated Aug 11) | T: traversal-02 [50]; traversal-06 |
| Aug 17, 2026 | Resolve | Jason Forget appointed President and founding CRO | R: resolve-05 §1.2 |
| Aug 24, 2026 | Traversal | New Knowledge Bank with four kinds of knowledge (changelog entry 49) | T: traversal-02 [49] |
| Aug 25, 2026 | Traversal | Amazon CloudWatch integration (changelog entry 47) | T: traversal-02 [47] |
| Sep 1, 2026 | Resolve | Resolve AI extends production context to coding agents (plugin for Claude Code, Codex, Cursor) | R: resolve-08 (#17) |
| Sep 2, 2026 | Traversal | Traversal Workers generally available (Incident GA; Alert public beta; changelog entry 45) | T: traversal-05 §1.4; traversal-02 [45] |
| Sep 15, 2026 | Traversal | Knowledge Bank 2.0 announced; Knowledge Bank GA (changelog entry 39) | T: traversal-05 §1.4; traversal-02 [39] |
| Sep 17, 2026 | Traversal | Pinned Workers; connector and processor self-setup (changelog entries 37–38) | T: traversal-02 |
| Oct 2, 2026 | Traversal | Datadog RUM; Kubernetes; GitHub repositories investigations (changelog 33–35) | T: traversal-02 |
| Oct 8, 2026 | Traversal | "AI SRE Use Cases: From Incident Response to Asking Production Anything" (blog) | T: traversal-06 |
| Oct 19, 2026 | Traversal | Usage limits released (changelog entry 18) | T: traversal-02 [18] |
| Oct 20, 2026 | Traversal | Analytics CSV export (changelog entry 15) | T: traversal-02 [15] |
| Oct 26, 2026 | Traversal | Seven launches that put platform teams in control (incl. metering and usage, service accounts) | T: traversal-06; traversal-07 |
| Oct 28, 2026 | Traversal | CloudWatch and AWS account integrations | T: traversal-05 §1.4 |
| Nov 3, 2026 | Traversal | $120M Series B at $1B valuation | T: traversal-05 §1.4 |
| Nov 11, 2026 | Traversal | Lightning mode renamed from "Fast" (changelog entry 10) | T: traversal-02 [10] |
| Nov 18, 2026 | Resolve | SRE-1 (27B) and Primary On-call launched; Primary On-call generally available (press release) | R: resolve-09 §2.2; resolve-05 §1.3 |
| Nov 19, 2026 | Traversal | Slack and Teams Workers from the web app (changelog entry 7) | T: traversal-02 [7] |
| Nov 25, 2026 | Traversal | "Introducing Actions" (Automatic, Approval required, Blocked) | T: traversal-08 blog |
| Nov 29, 2026 | Resolve | Run ResolveAI inside Amazon CloudWatch Omni | R: resolve-07 |
| Dec 2, 2026 | Traversal | Connector telemetry on HTTPS 443 (changelog entry 5) | T: traversal-02 [5] |
| Dec 7, 2026 | Resolve | AWS re:Invent 2026 recap (event "November 30" per events index) | R: resolve-07; resolve-09 §11.1 |
| Dec 8, 2026 | Traversal | Fine-grained access on integrations; groups; read-only member (changelog entries 2–4) | T: traversal-02 [2–4] |
| Dec 11, 2026 | Traversal | Connector 0.12.0 stops without cutting requests (changelog entry 1) | T: traversal-02 [1] |
| Dec 14, 2026 | Resolve | "Building agents you can trust to act in production" (Actions; $30K token offer) | R: resolve-07 |
| Dec 31, 2026 | Resolve | Primary On-call offer activation deadline | R: resolve-05 §10.4 |

#### G2. Traversal changelog (88 dated entries, Apr 10 to Dec 11, 2026)

Source: `traversal-02` Part 2 (changelog.md). Numbers are the source's own entry numbers.

| Date | No. | Entry |
|---|---|---|
| 2026-12-11 | 1 | Traversal Connector stops without cutting requests (0.12.0) |
| 2026-12-08 | 2 | Fine-grained access (FGA) controls on integrations |
| 2026-12-08 | 3 | Groups |
| 2026-12-08 | 4 | Read-only member role |
| 2026-12-02 | 5 | Connector telemetry uses HTTPS on port 443 |
| 2026-12-02 | 6 | Investigate with ClickHouse |
| 2026-11-19 | 7 | Message Slack and Teams Workers from the web app |
| 2026-11-19 | 8 | More Traversal context in your MCP client |
| 2026-11-17 | 9 | Workers in private Teams chats are visible only to their members |
| 2026-11-11 | 10 | Lightning and default modes |
| 2026-11-10 | 11 | See answers as visuals |
| 2026-10-22 | 12 | Stop a running investigation |
| 2026-10-22 | 13 | Keep investigations on the time window you asked for |
| 2026-10-22 | 14 | Read Worker updates as structured summaries |
| 2026-10-20 | 15 | Export cleaner analytics data to CSV |
| 2026-10-19 | 16 | Compare chart values at a glance |
| 2026-10-19 | 17 | Connect GitHub Enterprise Server with an app |
| 2026-10-19 | 18 | Usage limits |
| 2026-10-18 | 19 | Faster, more resilient MCP connections |
| 2026-10-16 | 20 | A more capable ⌘K |
| 2026-10-16 | 21 | Smoother long investigations |
| 2026-10-16 | 22 | Better GitHub Actions investigations and clearer fixes |
| 2026-10-15 | 23 | New Worker commands in Slack and Microsoft Teams |
| 2026-10-14 | 24 | Azure integrations |
| 2026-10-14 | 25 | Use Skills in any investigation |
| 2026-10-13 | 26 | Attach any file to an investigation |
| 2026-10-12 | 27 | Traversal in private channels, shared channels, and meetings |
| 2026-10-12 | 28 | Search Datadog Flex Logs |
| 2026-10-09 | 29 | Add PDFs to your Knowledge Bank |
| 2026-10-08 | 30 | Turn any investigation into a team debugging session |
| 2026-10-07 | 31 | Ask a Worker what it has found so far |
| 2026-10-07 | 32 | Service accounts for API and MCP workflows |
| 2026-10-02 | 33 | Investigate real-user impact with Datadog RUM |
| 2026-10-02 | 34 | Investigate Kubernetes clusters |
| 2026-10-02 | 35 | Investigate GitHub repositories in depth |
| 2026-09-25 | 36 | PagerDuty integration |
| 2026-09-17 | 37 | Pinned Workers in the sidebar |
| 2026-09-17 | 38 | Set up the Traversal Connector and Processor yourself |
| 2026-09-15 | 39 | The new and improved Knowledge Bank is generally available |
| 2026-09-15 | 40 | Investigate live AWS infrastructure |
| 2026-09-10 | 41 | Deploying a new Worker explains your options |
| 2026-09-08 | 42 | Investigation links in Slack |
| 2026-09-04 | 43 | Edit custom instructions from chat |
| 2026-09-03 | 44 | Custom Workers |
| 2026-09-02 | 45 | The Traversal Workers release |
| 2026-08-31 | 46 | Approve memories from Slack |
| 2026-08-25 | 47 | Amazon CloudWatch integration |
| 2026-08-24 | 48 | Manage Knowledge Bank content through the API |
| 2026-08-24 | 49 | The new Knowledge Bank |
| 2026-08-10 | 50 | Traversal comes to Microsoft Teams |
| 2026-08-10 | 51 | Stream session status over the API |
| 2026-07-23 | 52 | Throughput improvements for the Traversal Processor |
| 2026-07-20 | 53 | Choose investigation depth over the Sessions API |
| 2026-07-20 | 54 | A clearer picture of Traversal adoption (Analytics page revamp) |
| 2026-07-13 | 55 | Workers read live incident transcripts |
| 2026-07-11 | 56 | Jump to anything with ⌘K |
| 2026-07-09 | 57 | 24-hour time format |
| 2026-07-07 | 58 | Single-tenant SaaS deployment |
| 2026-07-01 | 59 | Navigate long sessions |
| 2026-06-30 | 60 | Traversal Workers (beta) |
| 2026-06-26 | 61 | Timezone preference |
| 2026-06-25 | 62 | Connect your own MCP servers |
| 2026-06-23 | 63 | New navigation rail |
| 2026-06-22 | 64 | Run MCP investigations in the background |
| 2026-06-21 | 65 | Channel management |
| 2026-06-20 | 66 | Smoother follow-up quoting |
| 2026-06-18 | 67 | Generate files to download |
| 2026-06-16 | 68 | Slack session visualization |
| 2026-06-14 | 69 | Ask Traversal how it works |
| 2026-06-12 | 70 | Custom instructions |
| 2026-06-12 | 71 | Connect over MCP with or without a trailing slash |
| 2026-06-11 | 72 | Overhauled chain-of-thought |
| 2026-06-09 | 73 | Redesigned login page |
| 2026-06-07 | 74 | A new design system |
| 2026-06-01 | 75 | Lightning mode |
| 2026-05-22 | 76 | Tune the definitions of noisy alerts |
| 2026-05-22 | 77 | PrivateLink connectivity |
| 2026-05-15 | 78 | Traversal Connector |
| 2026-05-14 | 79 | Redaction with the Processor |
| 2026-05-12 | 80 | Request analysis |
| 2026-05-07 | 81 | Personal API keys |
| 2026-05-05 | 82 | Alert summary reports |
| 2026-04-28 | 83 | Alert Intelligence |
| 2026-04-27 | 84 | Programmatic investigations (Sessions API) |
| 2026-04-24 | 85 | Easier integration setup |
| 2026-04-15 | 86 | Work with Traversal from your AI client (MCP) |
| 2026-04-13 | 87 | Post-mortems |
| 2026-04-10 | 88 | Knowledge Bank |

- Changelog naming notes: Knowledge Bank tabs renamed between Aug 24 ("Skills, Uploaded documentation, Memories, Auto-created") and Sep 15 ("Traversal Wiki, Memories, Uploaded docs, Skills"); Workers beta on Jun 30, GA for Incident Workers on Sep 2; Alert Intelligence appears again in the Jun 12, Jun 20 and May 22 entries as a per-channel toggle (T: traversal-02 changelog naming notes).
- The changelog gives no release version for the web app (T: traversal-02).


---

## Part B — Side-by-side comparison table

| Feature | Resolve AI | Traversal |
|---|---|---|
| Analytics page for admins | Not a single page in folder. On-call & Investigations page, Analytics > Feedback, Enterprise usage analytics (R: resolve-01 §3.10, §2.8; resolve-05 §5.6) | Analytics page at `/analytics`, Org Admins only; 7d/30d/90d; At a glance, Usage, Trend, Heatmap (T: traversal-02 [54]; traversal-05 §7) |
| Usage over time | Usage analytics (Enterprise and Custom only) (R: resolve-05 §5.6) | Sessions and active users with period-over-period comparison (T: traversal-02 [54]) |
| Per-origin breakdown | Not stated | Web, Slack, API, MCP (T: traversal-02 [54]) |
| CSV export of investigations | Yes, On-call & Investigations page, includes escalation decisions (R: resolve-01 §3.10) | Yes, Analytics per chart CSV or PNG; session CSV with origin labels (T: traversal-05 §7.2; traversal-02 [15]) |
| Analytics API | Public REST and MCP access to investigations; no analytics endpoint named (R: resolve-02 §12; resolve-09 §2.1) | "Analytics API" for the same metrics (T: traversal-05 §7.2) |
| Escalation or decision outcomes | Closed, Escalated, Would close, Would escalate (R: resolve-01 §3.6) | Verdicts Address Now, Address Soon, Alert Needs Update; status Urgent, Attention, Stable (T: traversal-01 §3.5.2, §3.7.7) |
| Investigation history | Investigations tab; Issue timeline; REST list with label and time filters (R: resolve-01 §2.1, §7.3; resolve-02 §12) | Investigations list; list_investigations MCP tool; Sessions API list (T: traversal-01 §10.5; traversal-02) |
| Action history | Action History, admin only; audit logs 30-day API retention (R: resolve-02 §1.12, §2.7) | Actions Activity tab with status, filters, 90-day range, CSV export (T: traversal-01 §4.7) |
| Audit log retention | 30 days on Audit Logs API; SIEM export recommended (R: resolve-02 §2.7) | Not stated in folder |
| MTTR metric in API | `mttrMetrics` with firstHypothesis, convergedRca, investigationEnd; elapsedSeconds excludes human wait (R: resolve-02 §12) | No MTTR field documented; elapsed_seconds appears on a review response in a mockup (T: traversal-05 §3.4.1) |
| MTTR marketing claim | 10x faster MTTR; ~60% reduction on the same page; 4x to 17x in case studies (R: resolve-06 §12; resolve-05 §8) | ">85%" in product pages; 43% average (site) vs ~40% (blog); per-customer 32%–70% (T: traversal-05 §13 item 3) |
| Worker or agent fleet view | Background agents and tasks with trigger and run history (R: resolve-01 §6; resolve-05 §3.1.3) | Workers console with fleet status, filters, pins (T: traversal-01 §3.7) |
| Impact measurement | Not stated beyond cost and metrics in marketing | Worker Impact: engineering hours saved and downtime averted, month over month, fixed assumptions (T: traversal-01 §3.7.10) |
| Feedback on outputs | Thumbs up or down; decision feedback with "Right call / Wrong call" (R: resolve-01 §2.8, §3.8) | Feedback option in Slack; emoji reactions as feedback; Teams option unclear (T: traversal-01 §8.6, §8.10) |
| Skill usage | Skill heatmap by skill and alert (R: resolve-01 §9.6) | "Last used" column per skill; no heatmap (T: traversal-05 §2.5.4) |
| Usage unit | Five billable actions (Chats, Tasks, Investigations, Incidents, Triages), metered by contract (R: resolve-01 §14.2) | Credits per investigation by source type (Human, Auto, Worker) (T: traversal-01 §7) |
| Usage page location | Settings > Organization settings > Billing > Usage (R: resolve-01 §14.1) | Settings > Usage & limits (T: traversal-01 §7.2) |
| Caps on automated work | Organization cap and team caps; automation pauses; manual work continues unless Block manual work (R: resolve-01 §14.4–14.5) | Organization limits by trigger type; member, service-account, group and Worker limits; daily and cycle for Workers (T: traversal-01 §7.4–7.8) |
| Per-person limits | Not stated | Per-member default with custom override; group effective-limit order (T: traversal-01 §7.5, §7.7) |
| Cap notifications | One policy; percentage thresholds; 100% notice; Slack channel (R: resolve-01 §14.6) | Email thresholds in percentage or credits; one email per threshold per window (T: traversal-01 §7.12) |
| Limit ceiling set by vendor | Not stated | Organization ceiling set by Traversal from contract; value not stated (T: traversal-01 §7.9) |
| Chat or session rate limits | User 1/s 5/min; bot 2/s 30/min; org 500/min (R: resolve-01 §13.1) | 15 concurrent running sessions; event logs 100/min (T: traversal-02) |
| Investigation budgets | Triage 250/h, 750/day; deep 30/h, 100/day; separate budgets (R: resolve-01 §13.2) | Not stated; limits are credit-based (T: traversal-01 §7) |
| Pricing model | Standard (pay-as-you-go), Enterprise and Custom (annual commit); token rate card; RU = $1 (R: resolve-05 §5) | Quote-based; no public rate card; credits for usage limits (T: traversal-05 §8.5; traversal-07 blog) |
| Published price per token | Yes: Pro $4 input / $20 output per million (Standard table) (R: resolve-05 §5.2) | No |
| Plan tiers | Standard (up to 100 users, 5 integrations); Enterprise; Custom (R: resolve-05 §5.5) | None published; deployment variants SaaS, single-tenant SaaS, BYOC, BYOM, on-prem (T: traversal-03; traversal-02 [58]) |
| Trial | $30K token grant (qualifying teams); 3-month Primary On-call offer; Omni trial $1,000 for 2 weeks (R: resolve-05 §10) | None published in folder (T: traversal-05 §8.5) |
| Card vs invoice | Standard by card monthly; Enterprise and Custom invoiced (R: resolve-05 §5.8) | Not stated; BYOC metering-based invoices (T: traversal-03) |
| Cloud marketplace | AWS Marketplace, Slack Marketplace (R: resolve-05 §7.1) | Not stated in folder |
| Onboarding entry | Sign up, playground org, switch to my org (R: resolve-01 §17.3) | Setup checklist on Investigations (SaaS only) (T: traversal-01 §1.1.1) |
| Time-to-value claim | Deploys in a day; two weeks shadow to live (R: resolve-06 §1.1) | 7 days to actionable RCA; under two weeks to value for many customers (T: traversal-05 §2.1.4; traversal-06) |
| Knowledge setup needed | Resolve.md, runbooks, dashboard guidance, docs, skills; ordered seven-step setup (R: resolve-01 §10.11) | None required; the Wiki is auto-created; uploaded docs and skills optional (T: traversal-01 §6.10) |
| Founded | October 2024 (About page); launch posts Sept 2024 (R: resolve-05 §1.2; resolve-08) | Not stated in folder |
| Latest priced round | $40M extension at $1.5B, Apr 16, 2026; total above $190M (R: resolve-09 §1.2) | $120M Series B at $1B, Nov 3, 2026 (T: traversal-09 §15.1) |
| Headcount | 125+ (Feb 2026) (R: resolve-08 B17) | Not stated |
| Named leadership | Xanthos (CEO), Agarwal (CTO), Forget (President and CRO), Mahajan (Chief AI Scientist) (R: resolve-05 §1.2; resolve-09 §1.2–1.3) | Agarwal (CEO), Dwivedi, Agrawal, Lone (cofounders) (T: traversal-05 §1.3) |
| Customer count | Not stated; logo grids empty (R: resolve-05 §0) | "Trusted by Fortune 100 enterprises" (no count) (T: traversal-05 §10.1) |
| Market claim headline | Superhuman SREs; "AI for prod" (R: resolve-05 §1.1) | AI SRE; "causality problem" (T: traversal-05 §1.1) |

---

## Part C — Contradictions and unknowns

### C.1 Contradictions

**Pricing and billing (Resolve)**

1. **Pricing unit.** Pricing page: "Priced by tokens: everything the AI reads and writes, at your model's rate" (R: resolve-05 §5.7). AWS Summit recap: "We price on credits, not tokens" (R: resolve-07). Token-efficiency post: "Resolve AI charges for the amount of work completed" (R: resolve-09 §7.1); video: "for the amount of work the agents do... not for the tokens burned" (R: resolve-09 §7.2). Three framings for one model.
2. **Prepaid or pay-as-you-go.** Standard is "pay-as-you-go... monthly credit card billing without a commit" and also "buy Resolve Units up front" with drawdown on all usage (R: resolve-05 §5.5, §5.7, §13 item 3).
3. **Team spend limits.** FAQ: "a monthly cap for your whole organization and for each team" (general). Matrix: team spend limits are Enterprise and Custom only (R: resolve-05 §5.6, §13 item 4).
4. **Token rate set attribution.** The second rate table is labelled Enterprise by inference only; the Standard tab label is printed once (R: resolve-05 §0, §5.2). The second table prices Pro Fast input at $18, above the $16 competitor fast price; the "25% less than the fast modes" headline uses the Standard table only (R: resolve-05 §13 item 21).
5. **Primary On-call price.** Landing page: "Get $30K in ResolveAI tokens" (R: resolve-05 §3.2). Launch post: "the first three months of Primary On-call free" (R: resolve-08 B15). Offer terms: 3 months at no cost, monthly usage limit, no dollar amount (R: resolve-05 §10.4, §13 item 20).
6. **"$30K" wording.** Trial page: "$30K in ResolveAI tokens" (R: resolve-06 §9.1); AWS 2026 recap: "$30K in free tokens" (R: resolve-07); Actions post: "limited-time... for select customers" (R: resolve-07).
7. **Pricing page vs SRE-1 availability.** Pricing page: "Resolve SRE-1... is coming soon" and no SRE-1 rate; press release (Nov 18, 2026) says SRE-1 is launched and Primary On-call is generally available (R: resolve-05 §13 item 2; resolve-09 §2.2).
8. **Enterprise security features vs matrix.** Enterprise security page lists customer-managed keys and data residency; matrix marks both absent from Enterprise (R: resolve-05 §13 item 5).

**Usage, caps and limits (Traversal)**

9. **Limit page name.** Docs: **Settings → Usage & limits** (T: traversal-01 §7.2). Changelog: **Settings → Usage** (T: traversal-02 [18]).
10. **Worker limit defaults.** Docs: defaults "for its type" and not stated (T: traversal-01 §7.8). The Worker limit labels "Daily" and "Cycle" are consistent across docs and changelog; the values are not.

**MTTR and outcome metrics**

11. **Resolve MTTR.** "10x faster MTTR" and "~60% decrease in MTTR" on the same page (R: resolve-06 §12 item 1). Case studies show 4x (Blueground), 75% (Zscaler), 72% (Coinbase), 87% (DoorDash), 17x on one incident (MSCI) (R: resolve-05 §13 item 10). A 60% reduction is about 2.5x, not 10x.
12. **Resolve automation rate.** "Up to 80% of paged alerts without escalating" (press), "more than 70%" (Salesforce dark launch), "can handle 80% of your on-call alerts" (AWS CTA) (R: resolve-09 §11.1).
13. **Resolve accuracy baselines.** ">2x accuracy vs earlier versions" (internal), "about twice as many incidents solved vs coding agents" on 178 alerts, "15–25% higher" on the hardest third. Not comparable (R: resolve-09 §11.1).
14. **Resolve "95% accuracy".** On About and Omni pages with no definition; the pass rate is a different measure (R: resolve-05 §13 item 17).
15. **Resolve time-to-root-cause examples.** "Root cause in 10 minutes" (AWS, Nov 2025), "less than a minute" to a theory (2024), "within 90 seconds" (illustrative) (R: resolve-08 B20 item 7).
16. **Resolve Coinbase label.** "72% faster investigation" (site), "72% MTTR reduction" (bag-more-9s page), "72% reduction in time to investigate" (blog) (R: resolve-05 §10.2 note; resolve-08 B20 item 5).
17. **Resolve MSCI average.** "4 hrs to 14 min average time to root cause, 17x faster" (enterprise page) vs one P3 incident at 14 minutes (R: resolve-05 §13 item 9).
18. **Traversal average MTTR.** 43% (customers page, site) vs roughly 40% (blog) (T: traversal-05 §10.1; traversal-06).
19. **Traversal MTTR headline.** ">85%" and "85%+" on Incident RCA and comparison pages; ">32%" on the Incident RCA customer proof; per-customer 32%, 38%, 40%+ projected, 70% (T: traversal-05 §13 item 3).
20. **Traversal latency.** "<5 min" to root cause (home, comparison pages) vs "9.5 min" median in the internal benchmark (T: traversal-05 §13 item 11).
21. **Traversal RCA accuracy definitions.** Comparison pages: "output that produces mitigation steps"; crypto story: bullseye or narrowed scope; Fortune 100 story: no definition (T: traversal-05 §13 item 4).
22. **DigitalOcean MTTR.** Video description "cut MTTR 38%" vs body "reduced mean time to resolution by 40%" (T: traversal-05 §13 item 5).
23. **PepsiCo engineering hours.** "500 hours a month" attributed to both alert triage and RCA (T: traversal-05 §13 item 7).
24. **Crypto exchange engineering hours.** "2,000+ hours a month" projected (site) vs "reclaimed roughly 2,000 per month" (blog) (T: traversal-09 §10 item 5).
25. **Amex vs Fortune 100.** The Amex card cites 32% MTTR; the Fortune 100 story gives 32% with an unnamed customer; the folder does not confirm they are the same (T: traversal-05 §13 item 9).
26. **Production Support metric.** "92% faster production queries, 34 hours per week per team" is attributed to a Fortune 100 customer but is not in that case study (T: traversal-05 §13 item 10).
27. **Traversal customer scale.** "Fortune 100" in some posts and "Fortune 500" for the same customers in others (T: traversal-08 blog, item 4).

**Company, funding and launch dates (Resolve)**

28. **Founding date.** "Founded October 2024" (About page) vs the seed launch and "How we built Resolve AI" posts dated September 2024 (R: resolve-05 §1.2; resolve-08 #8, #4).
29. **Series A date.** Feb 2, 2026 (blog), Feb 4, 2026 (press), Feb 11, 2026 (roundtable) (R: resolve-08 B17; resolve-09 §1.1; resolve-07).
30. **Series A extension and Labs date.** Labs post dated Apr 7, 2026; press release Apr 16, 2026 (R: resolve-08 #7; resolve-09 §1.2).
31. **AI for prod launch.** Launch post Feb 4, 2026; vision post: "In March, we introduced AI for prod" (R: resolve-08 B20 item 4).
32. **Background agents launch date.** Jun 23, 2026 (R: resolve-07 index) vs Jul 17, 2026 (R: resolve-08 #15).
33. **Actions shipping.** Governed actions "shipped" on May 21, 2026 (R: resolve-07 notes) vs Actions launch post Dec 14, 2026 (R: resolve-07).
34. **SRE-1 first model.** "Our first model" (blog index) vs "our new model" (Omni post, Nov 29) and "we recently launched SRE-1" (re:Invent recap) (R: resolve-07 §11).
35. **Customer lists change by release.** MongoDB in Feb 2026, absent Apr 2026; Autodesk added Aug 2026; Figma, Nasdaq, SAP added Nov 2026; Toast and Motive called "customers" in one blog only (R: resolve-09 §11.1).
36. **Resolve Labs lead title.** Dhruv Mahajan (Chief AI Scientist, Apr 2026 release) and Sean Bell (Applied labs; Member of Technical Staff) on different pages (R: resolve-09 §1.2, §11.1).
37. **Human role in critical path.** "Humans on the loop, not in the critical path" (May 2026 vision), "Human-on-the-Loop" (Labs, Apr 2026), "Resolve goes on the critical path" (Nov 2026) (R: resolve-08 B20 item 3).
38. **Training on customer data.** "We never train any model on customer data" (2024) vs post-trained models built from RL on "our own production" (2026) (R: resolve-08 B20 item 1).

**Company, funding and launch dates (Traversal)**

39. **Alert Intelligence launch.** Feb 17, 2026 (blog) vs changelog entry dated Apr 28, 2026 (T: traversal-06; traversal-02 [83]).
40. **MCP launch.** "Introducing Traversal MCP", Mar 28, 2026 (blog) vs changelog "Work with Traversal from your AI client (MCP)", Apr 15, 2026 (T: traversal-06; traversal-02 [86]).
41. **Knowledge Bank launch.** Blog "Knowledge Bank", Feb 3, 2026; changelog entry 88 dated Apr 10, 2026; "new Knowledge Bank" entry 49 dated Aug 24, 2026; GA entry 39 dated Sep 15, 2026 (T: traversal-06; traversal-02).
42. **Workers launch date.** Beta on Jun 30, 2026 (blog and changelog); "Introducing Traversal Workers" dated Jul 30, 2026 in the resource hub; GA Sep 2, 2026 (T: traversal-05 §4.1, §13 item 21; traversal-06).
43. **Teams launch.** Aug 10, 2026 (changelog) vs Aug 11, 2026 (blog) (T: traversal-02 [50]; traversal-06).
44. **Workers beta or GA.** Custom Workers' status not stated; only Alert Workers labelled beta (T: traversal-01 §11.1 C3).
45. **Traversal Actions policy names.** Docs: Blocked, Ask first, Always allow (T: traversal-01 §4.3). Launch post: Automatic, Approval required, Blocked (T: traversal-08 blog). Default policies per action are only in the docs.
46. **Traversal Series B lead.** "Redpoint" (site) and "Redpoint Ventures" (blog) for the same round (T: traversal-05 §1.4; traversal-09 §15.1). Not a conflict in substance.
47. **Traversal Series B growth.** "ARR increasing more than 9x and usage growing 100x" (site); "monthly investigations... from 513 to nearly 73,000" (blog). Different metrics; neither is an ARR figure (T: traversal-05 §1.4; traversal-09 §15.3).
48. **Traversal analytics export.** Site: every chart downloads "as CSV or PNG" (T: traversal-05 §7.2). Changelog: "Export cleaner analytics data to CSV" (T: traversal-02 [15]). Not stated whether PNG is available for every chart in the product release.

**Market and benchmark claims**

49. **Causal Indexer ratio.** "1/100th the size" (Why page) vs "1:1000 scale" (comparison pages) vs "1000x with zero signal loss" (crypto story) (T: traversal-05 §13 item 1).
50. **Resolve pass threshold calibration.** 0.8 threshold "calibrated with expert SREs" (pricing, agentic page) vs "LLM judges... on-call engineers" (SRE-1 page) (R: resolve-05 §13 item 8).
51. **"Read-only" in both products.** Traversal "Read-only access, always" (security page) vs self-healing flows that open and merge PRs and roll back deploys (T: traversal-05 §13 item 2). Resolve "read-only by default" vs fix PRs and rollbacks (R: resolve-06 §12 item 2).

### C.2 Unknowns and gaps in this area

- Resolve: the Analytics page itself is not described beyond Feedback and On-call & Investigations (R: resolve-01 §2.8).
- Resolve: Action History retention and export UI (R: resolve-02, gaps list).
- Resolve: escalation timeout length on the paging policy (R: resolve-01 §17.2).
- Resolve: trust-building duration (R: resolve-01 §17.2).
- Resolve: credit price, credit-to-token or RU conversion, contract terms (R: resolve-01 §14.2; resolve-05 §13 item 3; resolve-07).
- Resolve: how each billable action is priced; Tasks metered as chats vs separately (R: resolve-01 §14.2, §17.1 B2).
- Resolve: whether Reinvestigate creates a new billable investigation (R: resolve-01 §17.2).
- Resolve: what an included "live dashboard" is in the plan matrix (R: resolve-05 §5.6).
- Resolve: post-free price of Primary On-call (R: resolve-08 B20 item 13).
- Resolve: SRE-1 rate (R: resolve-05 §5.8).
- Resolve: whether a per-run cap is per run or per investigation type (R: resolve-05 §5.8).
- Resolve: how the "two weeks from shadow to live" claim is measured (R: resolve-06 §12 item 18).
- Resolve: incident channel webhook rate limit or retry (R: resolve-01 §17.2).
- Resolve: daily budget reset timezone (R: resolve-01 §17.2).
- Resolve: who may change an organization-owned chat (R: resolve-01 §17.2).
- Resolve: what Hivemind and the Live Production Graph persist (R: resolve-06 §12 item 3).
- Traversal: Worker limit default values (T: traversal-01 §11.2).
- Traversal: credit cost per investigation type; organization ceiling value (T: traversal-01 §11.2).
- Traversal: unit, default and enforcement behaviour of "Metering and Usage" in the seven-launches post (T: traversal-07 blog).
- Traversal: whether Teams trigger management is admin-only (T: traversal-01 §11.1 C7).
- Traversal: Teams feedback and memory proposal card availability (T: traversal-01 §11.1 C9).
- Traversal: whether analytics data is retained and who can see it (T: traversal-05 §14).
- Traversal: founding year, headcount, total raised (T: traversal-05 §14; traversal-09).
- Traversal: whether Amex is the Fortune 100 customer (T: traversal-05 §13 item 9).
- Traversal: pricing, tiers, trial terms (T: traversal-05 §8.5, §14).
- Traversal: whether Workers' Stop proactive mode is reversible by any member (T: traversal-01 §11.2).
- Both: whether customer data is used for model training (R: resolve-08 B20; T: traversal-05 §8.4).
- Both: whether analytics and usage are visible to non-admins beyond "own usage" (T: traversal-01 §7.2; R: resolve-01 §14.1).


---

## Part D — Functional requirements

Each line is one testable requirement. The tag at the end names the product that has the behaviour: [R] Resolve AI, [T] Traversal, [R,T] both. Where a requirement comes from a vendor claim rather than a documented behaviour, the Part C entry covers the difference.


### D.1 Analytics and dashboards

REQ-VIS-001 The analytics page shall be visible to organization admins only and show sessions, active users, sessions per user and new users for a selectable 7-, 30- or 90-day window. [T]

REQ-VIS-002 The analytics page shall break sessions down by origin: web, Slack, API and MCP. [T]

REQ-VIS-003 Each analytics number shall link to the list of sessions behind it, showing investigation name, user and UTC timestamp, sortable descending. [T]

REQ-VIS-004 The analytics page shall rank top users, top channels and top investigators by session count. [T]

REQ-VIS-005 The analytics page shall compare usage over time against the previous period of equal length. [T]

REQ-VIS-006 The analytics page shall show a daily heatmap of sessions that makes weekly rhythm visible. [T]

REQ-VIS-007 Analytics filters and date ranges shall be stored in the page URL so a view can be shared by link. [T]

REQ-VIS-008 Every analytics metric shall show a hover definition of what it counts. [T]

REQ-VIS-009 Analytics shall filter accounts by type: service accounts, users or all accounts. [T]

REQ-VIS-010 Analytics and metering shall exclude the vendor's own test traffic and users the organization has excluded from analytics. [T]

REQ-VIS-011 The on-call and investigations view shall list every investigation with an escalation decision column and a filter for each decision. [R]

REQ-VIS-012 The on-call and investigations view shall show a per-day summary of investigations by decision, where clicking a group filters the list. [R]

REQ-VIS-013 The product shall show all thumbs-up and thumbs-down ratings across investigations on one feedback analytics view. [R]

REQ-VIS-014 The product shall send a daily digest to current primary on-call engineers covering the previous 24 hours, at 09:00 Pacific by default. [R]

REQ-VIS-015 The daily digest shall report closed and escalated counts for pages Resolve handled, and would-close and would-escalate counts for pages a person handled. [R]

REQ-VIS-016 The digest send time shall be configurable, and an optional end-of-workday digest shall be available. [R]

REQ-VIS-017 The daily digest shall be postable to up to 10 additional channels. [R]

REQ-VIS-018 Chat shall answer decision-count questions over a stated time window and team, such as pages closed and escalated in the last 7 days. [R]

REQ-VIS-019 A dashboard built in chat shall be publishable as a live page that reloads its data from integrations each time it is opened. [R]

REQ-VIS-020 A published page shall let anyone in the organization open, search and comment, and shall let only owners publish updates, roll back, rename, relabel and delete. [R]

REQ-VIS-021 Chart hover cards shall show each series value aligned in the card, with a dotted hover guide. [T]


### D.2 Workers, fleet and impact

REQ-VIS-022 The Workers console shall show each Worker's status as Urgent, Attention or Stable, with a one-line summary and a last-updated time. [T]

REQ-VIS-023 The Workers console shall filter by Worker type, status and last update, and shall hide stopped Workers unless requested. [T]

REQ-VIS-024 The Workers console shall show Worker Impact for this month against last month, using the same number of elapsed days in each. [T]

REQ-VIS-025 Worker Impact shall report engineering hours saved and downtime averted as separate figures and shall not add them together. [T]

REQ-VIS-026 Worker Impact shall use the fixed assumptions of a 4-hour incident, 30% hands-on share, 10% of effort removed, 10% of responders never pulled in and 10 minutes saved per alert response. [T]

REQ-VIS-027 Each alert verdict shall be one of Address Now, Address Soon or Alert Needs Update, and shall come from current telemetry, prior investigations, linked tickets and team threads, not from alert frequency. [T]

REQ-VIS-028 An Alert Worker shall react to each alert with its verdict so that a channel can be scanned by urgency. [T]

REQ-VIS-029 Duplicate fires of one monitor shall receive one full response, and the duplicates shall link to it. [T]

REQ-VIS-030 Each background agent or task shall show its trigger type (schedule, event or on demand) and its run history. [R]

REQ-VIS-031 Task output in chat shall be abbreviated and shall link to the full report attached to the run. [R]

REQ-VIS-032 A Worker's schedule view shall list queued and run schedules, show who created each, and allow edits and deletes. [T]

REQ-VIS-033 A recurring schedule that runs more than once a day shall expire between 12 hours and 3 days after its first run, and shall give notice in its last few runs. [T]

REQ-VIS-034 Any edit to a schedule shall restart its lifetime. [T]


### D.3 Investigation history, decisions and actions

REQ-VIS-035 Each investigation shall keep a revision history of its report, and milestone times shall be derived from that history. [R]

REQ-VIS-036 The product shall list investigations filtered by team, time window and alert labels, with cursor-based pagination. [R]

REQ-VIS-037 A user shall see every investigation they started or opened, and a Worker's investigations, through the investigations list. [T]

REQ-VIS-038 An org admin signed in through OAuth shall be able to list every investigation in the organization. [T]

REQ-VIS-039 Each escalation decision shall record its plain-language reason, the evidence with citations, and the time between alert firing and decision. [R]

REQ-VIS-040 Each save of escalation criteria shall create a revision that records who saved it, and any earlier revision shall be restorable. [R]

REQ-VIS-041 Each action record shall show what the action was, why it was requested, who approved or rejected it, the result, and the source investigation or task. [R]

REQ-VIS-042 The action history shall be visible to administrators only. [R]

REQ-VIS-043 The actions activity view shall show status values Needs approval, Running, Executed, Failed, Blocked, Dismissed and Expired. [T]

REQ-VIS-044 The actions activity view shall filter by status and requester, search, cover a date range of up to 90 days, and export as CSV. [T]

REQ-VIS-045 Audit events for an action shall carry the same identifier as the Proposal ID shown in action history. [R]

REQ-VIS-046 The audit log query shall return entries newest first, up to 1,000 per page, with an end cursor, and shall reject time windows longer than 7 days with a 400 response. [R]

REQ-VIS-047 Clients shall keep requesting audit log pages until no end cursor is returned, even when a page is smaller than the limit. [R]

REQ-VIS-048 Audit log events shall carry an event identifier so that duplicates across pages can be removed. [R]

REQ-VIS-049 Audit log events shall be kept for 30 days and shall be exportable to an external SIEM for longer retention. [R]

REQ-VIS-050 Audit logs shall never contain authentication secrets or tokens from request headers. [R]

REQ-VIS-051 Audit logs shall not contain the content sent to a tool, the tool's result or the reason for the action; those shall stay in action history. [R]

REQ-VIS-052 Service-account investigations shall be attributed to the account, and the key list shall record the admin who created each key. [T]

REQ-VIS-053 Each service account shall show activity over the last seven days. [T]

REQ-VIS-054 An approved memory shall link to the investigation that produced it. [T]

REQ-VIS-055 Knowledge Bank regeneration shall report, for each pass, when it ran and how many pages were added, updated and removed. [T]

REQ-VIS-056 The Traversal Wiki shall be read-only for people, with comments that the next refresh folds in. [T]

REQ-VIS-057 A user shall be able to stop a running investigation. [T]

REQ-VIS-058 Each root-cause answer shall show a confidence level of High, Medium or Low with an explanation that confidence reflects data completeness. [T]

REQ-VIS-059 Each root-cause answer shall cite the evidence behind each claim, with clickable citations that open the underlying data. [R,T]


### D.4 MTTR and timing

REQ-VIS-060 The investigation API shall return three milestones with timestamp and elapsed seconds: first hypothesis, converged root cause and investigation end. [R]

REQ-VIS-061 Elapsed-seconds values for milestones shall exclude time spent waiting for a human response. [R]

REQ-VIS-062 A milestone record shall carry a measured flag that is true only when milestones come from report revision history. [R]

REQ-VIS-063 When the measured flag is false, the API shall still return the investigation end time. [R]

REQ-VIS-064 When the measured flag is true, the API shall return a converged root cause milestone. [R]

REQ-VIS-065 The Worker productivity measure shall be reported as engineering hours saved and downtime averted, not as MTTR. [T]


### D.5 Feedback

REQ-VIS-066 Each investigation shall accept a thumbs-up or thumbs-down rating. [R,T]

REQ-VIS-067 A thumbs-down rating shall allow a free-text description of what was wrong. [R]

REQ-VIS-068 A decision rating shall ask whether the response was correct (Looks right or Needs work), whether a person should have been paged (Yes or No), and shall take an optional comment. [R]

REQ-VIS-069 A Slack alert thread shall offer Right call and Wrong call buttons that record the same two questions as the web form. [R]

REQ-VIS-070 Feedback alone shall never change escalation criteria; criteria change only on an explicit save or on an approved proposal. [R]

REQ-VIS-071 A criteria change proposed from Slack shall apply only on Approve, and shall offer Adjust and Reject. [R]

REQ-VIS-072 An approval of a criteria change shall require the same role as editing criteria. [R]

REQ-VIS-073 Emoji reactions on bot messages shall be captured as feedback signals. [T]

REQ-VIS-074 Feedback kept for quality review shall not become long-term memory automatically. [R]

REQ-VIS-075 A correction given in an investigation thread shall make the Worker re-investigate when the new context changes the picture. [T]

REQ-VIS-076 Feedback shall be recorded against the exact decision and the criteria revision it used. [R]


### D.6 Skills

REQ-VIS-077 The Skills view shall show a heatmap of how often each skill was invoked and for which alerts. [R]

REQ-VIS-078 The Skills view shall show each skill's source and when it was last used. [T]

REQ-VIS-079 A skill name shall be 1 to 64 characters, using lowercase letters, digits and single hyphens, with no leading, trailing or consecutive hyphens. [R]

REQ-VIS-080 A skill description shall be at most 1,024 characters. [R]

REQ-VIS-081 A skill file shall be Markdown and at most 10 MB. [T]

REQ-VIS-082 A saved skill shall be available in the next investigation without further configuration. [R,T]

REQ-VIS-083 Scripts, reference files and assets in a skill's folder shall not be executed or fetched by the agent. [R]


### D.7 Exports

REQ-VIS-084 Every investigation export shall include the escalation decision for each row. [R]

REQ-VIS-085 Each analytics chart shall export as CSV or PNG. [T]

REQ-VIS-086 The analytics session export shall be standards-based CSV, shall omit internal turn fields, shall label each investigation's origin, and shall distinguish Teams sessions from Slack sessions. [T]

REQ-VIS-087 An app's data shall export as Markdown, as CSV, or through a shareable link. [R]

REQ-VIS-088 Analytics metrics shall be available through an API for external dashboards. [T]

REQ-VIS-089 Files generated in a session shall be downloadable from that session. [T]

REQ-VIS-090 A memory shall be downloadable as a file that can be read in full. [T]

REQ-VIS-091 Session status shall be streamable as server-sent events until the session reaches idle, failed or cancelled. [T]


### D.8 Usage metering

REQ-VIS-092 Every new investigation shall count as one unit against exactly one usage type: human-triggered, auto-triggered or worker-triggered. [T]

REQ-VIS-093 An investigation started from the web app, from an @mention or DM in Slack or Teams, or by an API or MCP call with a user's credentials shall count as human-triggered. [T]

REQ-VIS-094 An investigation started by an alert, a schedule, or a service-account API or MCP call shall count as auto-triggered. [T]

REQ-VIS-095 An investigation started by a Worker shall count as worker-triggered. [T]

REQ-VIS-096 A follow-up to an existing investigation shall not be metered again. [T]

REQ-VIS-097 An investigation started by a private-chat Worker shall count against its owner's per-member limit. [T]

REQ-VIS-098 Resolve shall meter five billable actions: chats, tasks, investigations, incidents and triages. [R]

REQ-VIS-099 In adaptive mode, each alert shall start as a triage and shall be metered as an investigation only if it escalates. [R]

REQ-VIS-100 The usage page shall show credits billed against the contract allowance, broken down by billable action. [R]

REQ-VIS-101 Non-admin members shall see only their own usage in the usage view. [T]

REQ-VIS-102 Billing and credit controls shall be visible to organization administrators only. [R]


### D.9 Caps and limits

REQ-VIS-103 An organization administrator shall be able to set a monthly cap on automated work. [R]

REQ-VIS-104 Reaching a cap shall pause new automated work until the month ends or the cap is raised. [R]

REQ-VIS-105 A cap shall not block manual work unless the Block manual work option is set. [R]

REQ-VIS-106 With Block manual work set, a cap shall also pause manual chats, investigations, tasks, incidents, manual Run now, and personal-token API and MCP use. [R]

REQ-VIS-107 On-call paging shall continue when any cap is reached, skipping only the analysis it would otherwise run first. [R]

REQ-VIS-108 Work already running when a cap is reached shall finish. [R,T]

REQ-VIS-109 An organization cap shall pause new automated work everywhere; a team cap shall pause only that team's automation. [R]

REQ-VIS-110 Incidents shall be attributed to the organization team, and shall be blocked only by the organization cap or the organization team cap. [R]

REQ-VIS-111 Each team shall use the organization default team cap, a custom amount, or no cap, and a team on the default shall follow later changes to the default. [R]

REQ-VIS-112 Cap notifications shall fire at configurable percentage thresholds and at 100%, and shall go to one chosen Slack channel. [R]

REQ-VIS-113 The usage limit model shall keep organization limits separate for human-triggered, auto-triggered and worker-triggered investigations. [T]

REQ-VIS-114 Each member shall have a per-member limit that applies to each member separately, with a custom override and a reset to the default. [T]

REQ-VIS-115 A member's effective group limit shall be a personal limit if set; otherwise the lowest group limit; otherwise the organization per-member limit. [T]

REQ-VIS-116 Each service account shall have a per-account limit that applies separately, with an optional custom override. [T]

REQ-VIS-117 Each Worker mode and each individual Worker shall have daily and cycle limits. [T]

REQ-VIS-118 A Worker shall start a new investigation only when both its daily and its cycle limit have usage available. [T]

REQ-VIS-119 Before a new investigation starts, the system shall check the organization limit and the owner's limit, and shall refuse it if either is exhausted. [T]

REQ-VIS-120 Reaching a limit shall not stop running investigations, follow-ups or reading past investigations. [T]

REQ-VIS-121 Usage alerts shall be emailed at each configured percentage or credit threshold, at most once per threshold per usage window. [T]

REQ-VIS-122 Changing a limit shall not reset current usage. [T]

REQ-VIS-123 A limit set to 0 shall block all new usage it covers. [T]

REQ-VIS-124 An organization-level limit that counts toward the vendor ceiling shall not be set to unlimited. [T]

REQ-VIS-125 The vendor-set organization ceiling shall bound every organization-level limit. [T]

REQ-VIS-126 A limit set below current usage shall warn the user and block new investigations until the limit is raised or the cycle resets. [T]

REQ-VIS-127 If usage limits cannot be read, the investigation shall run and shall not be reported as a limit reached. [T]

REQ-VIS-128 A run that reaches its per-run spend limit or a team's monthly cap shall pause until a person approves more. [R]

REQ-VIS-129 Every run shall display its live cost. [R]

REQ-VIS-130 A Worker at its limit shall warn the channel when it approaches the limit and shall explain when the limit blocks new work and when it resets. [T]

REQ-VIS-131 A Worker shall decline a schedule its usage cannot support and shall suggest a lower frequency. [T]


### D.10 Rate limits

REQ-VIS-132 Chat messages shall be limited to 1 per second and 5 per minute per user, 2 per second and 30 per minute per bot, and 500 per minute per organization. [R]

REQ-VIS-133 Triage investigations shall draw from a budget of 250 per hour and 750 per day, separate from the deep budget of 30 per hour and 100 per day. [R]

REQ-VIS-134 Alerts in always-deep mode shall draw from the deep budget, and alerts in triage mode from the triage budget. [R]

REQ-VIS-135 Each organization shall be limited to 15 concurrent running sessions, counting follow-ups, and an excess request shall return 429 with a retry_after value. [T]

REQ-VIS-136 Event-log requests shall be limited to 100 per minute. [T]

REQ-VIS-137 Enterprise customers shall be able to run unlimited manual investigations when automatic investigations are rate limited. [R]

REQ-VIS-138 An incident channel with no new messages for 96 hours shall stop being read and shall offer a Resume channel updates control. [R]


### D.11 Plans, billing and pricing

REQ-VIS-139 The product shall offer three plans: Standard (pay as you go by card, up to 100 users and 5 integrations), Enterprise (invoiced against an annual commitment) and Custom (single-tenant or in the customer's VPC, annual commitment). [R]

REQ-VIS-140 Enterprise and Custom plans shall include SSO, SCIM, RBAC, audit logs, team spend limits, chargeback and usage analytics; Standard shall not. [R]

REQ-VIS-141 Standard plans shall have no more than 100 users and 5 integrations; Enterprise and Custom shall have no such limit. [R]

REQ-VIS-142 The rate card shall publish, per million tokens, input, output, prompt-cache write and prompt-cache read prices for each model family. [R]

REQ-VIS-143 The product shall offer two model families, Resolve Pro and Resolve Pro Fast, and shall default incidents to Pro Fast. [R]

REQ-VIS-144 The price unit shall be one Resolve Unit equal to $1 of usage, drawn down by usage. [R]

REQ-VIS-145 Published rates shall be list prices in US dollars excluding tax, and a customer shall pay the lower rate when published rates fall. [R]

REQ-VIS-146 Standard billing shall be monthly by card with no commitment. [R]

REQ-VIS-147 Enterprise and Custom billing shall be invoiced against an annual commitment of Resolve Units. [R]

REQ-VIS-148 The product shall be purchasable through AWS Marketplace against an existing AWS agreement. [R]

REQ-VIS-149 The Primary On-call offer shall give three months at no cost from account activation, shall not renew automatically, and shall be activatable until December 31, 2026. [R]

REQ-VIS-150 The Primary On-call offer shall carry a monthly usage limit set by the vendor, and on reaching it the vendor may restrict use for the rest of that month. [R]

REQ-VIS-151 The Omni trial shall give Omni customers up to $1,000 of Resolve tokens for 14 days on AWS. [R]

REQ-VIS-152 A combined AWS trial shall give up to $1,000 of Resolve tokens over two weeks plus $1,000 of CloudWatch credits valid 30 days, subject to eligibility. [R]

REQ-VIS-153 Traversal pricing shall be quote-based, set after a use-case walkthrough of alert volume, stack, team size and capabilities. [T]

REQ-VIS-154 In a BYOC deployment the customer shall pay its own cloud and infrastructure costs, and the vendor shall invoice licensing and metered usage. [T]

REQ-VIS-155 The product shall show a settings page where billing and credit controls appear in separate Usage and Credit controls tabs. [R]


### D.12 Onboarding and time to value

REQ-VIS-156 Investigations shall not start while the setup checklist is open; each missing integration shall offer a Connect action and the checklist closes once indexing finishes. [T]

REQ-VIS-157 Traversal investigations shall run without any knowledge-base setup, and uploaded docs and skills shall refine them when added. [T]

REQ-VIS-158 Traversal shall build its model of entities, dependencies and baselines automatically from connected integrations, with no manual topology definition. [T]

REQ-VIS-159 Connection health shall be visible per integration, with counts of connected and needs-attention connections. [T]

REQ-VIS-160 Resolve primary on-call setup shall begin with a paging-tool connection test and a filter set to Investigate for trust building. [R]

REQ-VIS-161 A change of a filter to Handle pages shall stay pending until a person reviews and applies it. [R]

REQ-VIS-162 A Handle-pages filter shall show pages handled, closed and escalated over the last 30 days. [R]

REQ-VIS-163 Shadow mode shall record the decision it would have made on every alert while the existing rotation runs unchanged. [R]

REQ-VIS-164 Each action shall start at Needs approval and move to Always allow only after its record is reviewed. [R]

REQ-VIS-165 Workers shall deploy into a channel with a type selector and optional instructions of at most 5,000 characters. [T]

REQ-VIS-166 Only organization admins shall be able to run a workspace scan or create an auto-deploy rule. [T]

REQ-VIS-167 Resolve shall draft proposed Resolve.md updates when a new integration is connected, and shall keep them as pending suggestions to accept or reject. [R]

REQ-VIS-168 Team knowledge imported from GitHub or Confluence shall be fetched at investigation time and synced on a recurring schedule. [R]

REQ-VIS-169 Imported documents shall be read-only in Resolve; edits shall be made in the source system. [R]

REQ-VIS-170 Uploaded docs shall accept Markdown, text, CSV, TSV, JSON, YAML and PDF. [T]

REQ-VIS-171 A newly saved doc or memory shall show Publishing until new investigations can use it. [T]

REQ-VIS-172 Traversal Worker and connection access shall be restricted per connection to named users, groups and service accounts. [T]


### D.13 Company, funding and launch facts

REQ-VIS-173 The company facts page shall list each funding round with its date, amount, valuation, lead investor and source. [R,T]

REQ-VIS-174 Where two sources give different dates or amounts for one round, both values and both sources shall be shown. [R,T]

REQ-VIS-175 Each customer metric shall state whether it is measured, projected or expected, and the baseline it is measured against. [R,T]

REQ-VIS-176 Each customer metric shall name the customer, or state that the customer is anonymised. [R,T]

REQ-VIS-177 Each launch entry shall give the date as printed in its source and its release state (announced, beta, generally available). [R,T]

REQ-VIS-178 Benchmark results shall state the sample, the baseline and the date of measurement. [R,T]

REQ-VIS-179 Resolve research results shall be labelled separately from generally available product features. [R]

REQ-VIS-180 Traversal internal benchmark results shall be labelled as vendor-run. [T]


### D.14 Positioning and comparison

REQ-VIS-181 Each competitor statement on a comparison page shall be labelled as the vendor's characterisation and shall cite its source. [T]

REQ-VIS-182 Each positioning claim shall be marked as a vendor claim or a measured result. [R,T]

REQ-VIS-183 A list of write actions, with each action's default policy and approval requirement, shall accompany any claim of read-only operation. [R,T]

