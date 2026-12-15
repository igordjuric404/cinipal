# Traversal (AI SRE): Product Specification, Part 1 (Using Traversal, Integrations, Workers)

Source: 20 pages from the official Traversal docs (`docs.traversal.com`), downloaded to `/tmp/cinipal-research/groups/T1`. Every page was read in full. File names in square brackets are the source pages.

Conventions used in this document:
- Facts are stated as the docs state them. Vendor marketing claims are labelled **Vendor claim**.
- **Not specified in source** marks a gap: the source does not say, and nothing here is filled in from general knowledge.
- **Contradiction** and **Unclear** flags are collected in the last section, and also marked inline.
- SaaS / single-tenant SaaS / BYOC differences are marked where the source states them.

---

## 0. Product overview

### 0.1 What Traversal is

- Traversal is an "AI platform for site reliability engineering (AI SRE)" [introduction.md].
- Two named proprietary components [introduction.md]:
  - **Production World Model**: "continuously updated... maps your system in real time" [introduction.md]. Described in the Knowledge Bank page as "a live map of your production environment" built from "current and available historical data in your connected systems" [using-traversal__knowledge-bank.md].
  - **Causal Search Engine**: "re-indexes telemetry so AI can run thousands of targeted queries in parallel, identifying multi-hop root causes and enabling self-healing" [introduction.md].
- Vendor claim: "can handle petabytes of data across siloed platforms – reducing investigation time from hours to minutes" [introduction.md].
- Positioning: "agent-less and schema-less", "no manual setup" [introduction.md].
- Vendor claim: learns "through self-play and passive observation, improving accuracy over time without hard-coded prompts or brittle heuristics" [introduction.md].
- How the system works, per the intro [introduction.md]:
  - Builds a system world model "by mining telemetry and code" covering "millions of entities, statistical baselines, and relationships".
  - Applies causal search by "compressing, re-indexing, and ranking telemetry".
  - Scales "from team to enterprise with no agents, schemas, or per-service configuration required".
- Where Traversal works [introduction.md]:
  - Web app at `app.traversal.com`: timelines, signal previews, post-mortem creation.
  - Slack: start or auto-trigger investigations, RCA summaries, in-thread follow-ups.
  - MCP: from Claude, Cursor, ChatGPT and other AI clients.
- Stated capabilities [introduction.md]:
  - Automatic incident detection and RCA across metrics, logs, traces and alerts.
  - Live incident response by a proactive Incident Worker that "joins the channel, investigates on its own, and produces a draft post-mortem".
  - Triage of high-volume alert streams into a prioritized list.
  - Causal reasoning over "millions of events".
  - Runbook and tribal-knowledge capture.
  - SLA/SLO breach prevention through early detection.
  - One-click post-mortems from any investigation.
- Target users [introduction.md]: SREs and platform engineers; on-call engineers; mission control / first-line teams; new or junior engineers; product managers and customer success teams.
- Changelog: "Traversal ships continuously" [introduction.md]. The changelog page is linked but not in this folder.
- Support contact: `support@traversal.com` [introduction.md, get-started__quickstart.md, others].
- The docs site has a search API at `https://docs.traversal.com/.well-known/search?q={query}` [all get-started and using-traversal pages, front matter]. This is documentation metadata, not product API.

### 0.2 Product areas covered by these pages

| Area | Pages |
|---|---|
| Get started | Introduction, Quickstart, Integrations |
| Investigations | Investigations, Understanding results, Prompt library, Best practices |
| Workers | Workers, Incident Workers, Alert Workers, Worker features, Workers console |
| Configuration and governance | Actions, Customization, Usage limits, Knowledge Bank |
| Outputs | Post-mortems |
| Channels and clients | Slack, Microsoft Teams, MCP |

---

## 1. Get started

### 1.1 Quickstart

Source: [get-started__quickstart.md]

- Purpose: "Spin up your first investigation, ask about an incident, or explore your system using natural-language questions."
- Entry point: the **Investigations** page. The user describes an incident or question in plain language.
- Output: "a triage with root cause candidates, timelines, and cited evidence".
- Prerequisite: connect integrations first (see section 1.2).

#### 1.1.1 Setup checklist

1. If the organization still needs setup, the Investigations page shows a **checklist under the input**.
2. While the checklist is open, the user **cannot start an investigation**.
3. Click **Connect** next to each missing integration.
4. After Traversal finishes indexing the integrations, the user can start investigating.
- Availability: "The setup checklist is available on SaaS. For single-tenant SaaS or BYOC, contact your Traversal representative."

#### 1.1.2 Adding context

- Paste an incident description: a snippet from a ticket, Slack thread or alert.
- Tip given: include when the issue started, error messages, affected teams and services, alert or runbook links.

#### 1.1.3 Time window

- The time control in the input sets the **reference time** for the investigation. It starts at the current time.
- To change it, click the time control and pick a different date, time or timezone.
- To change the analysis window, the docs say to start a **new investigation** with the revised time range (not a follow-up).

#### 1.1.4 Follow-ups

- Follow-up questions can be asked in the web app or in the Slack thread.
- Examples: drill into a symptom, slice the timeline, ask for more detail on a signal.
- Tip: reply with `@Traversal` and more context, for example "focus on payments-api in prod-us-east after 12:05 UTC".
- Tip (Slack): deploy the Traversal Slack app or Microsoft Teams app so the team can start investigations, receive reports and ask follow-ups from chat.

### 1.2 Integrations

Source: [get-started__integrations.md]

#### 1.2.1 Access model

- Traversal "doesn't install anything on your hosts, applications or production services".
- Optional **Connector**, for private networks: runs in the customer's environment, managed by the customer. Connector detail page is linked (`architecture/connector`) but not in this folder.
- **Read-only by default.** Traversal reads from systems unless given write access (a token with write scope, or an MCP tool that can change things). Exception: Slack and Microsoft Teams, where Traversal posts findings.
- For Slack and Teams: Traversal reads conversation context where the bot participates and posts results back, including charts and files. "These permissions don't give Traversal access to your observability, code, or ticketing systems."

#### 1.2.2 Connecting

1. Log in, then go to **Integrations** in the left navigation.
2. Connect integrations. Guidance: "Start with telemetry... If you're on Datadog, connect that first. Once telemetry is in place, add GitHub and productivity tools."
3. Connected integrations appear under **Connected**. Each tile shows counts such as "2 connected · 1 needs attention". Clicking a tile shows each connection's health check.
4. Start asking natural-language questions on the **Home** page. Example prompts: "What are the most recent PRs?", "What are the impacts of my deployment on the `[endpoint]` endpoint?"

#### 1.2.3 Supported integrations (as listed in the source)

Total named integrations in this page: 35 plus "MCP servers" (19 telemetry + 6 developer + 10 productivity). Each has its own page, linked but not in this folder.

| Category | Integrations (as listed) |
|---|---|
| Telemetry: alerts, dashboards, logs, metrics, traces (19) | Alertmanager, AppDynamics, Azure Monitor, CloudWatch, Coralogix, Datadog, Dynatrace, Elasticsearch, Grafana, Kubernetes, Loki, Mimir, OpenSearch, Prometheus, Sentry, Splunk, Tempo, ThousandEyes, VictoriaMetrics |
| Developer tools: code changes and infrastructure changes (6) | AWS Account, Azure DevOps, Azure Resource Manager, GitHub, GitLab, MotherDuck |
| Productivity: communication, documentation, incident management (10) | Confluence, FireHydrant, incident.io, Jira, Linear, Microsoft Teams, Notion, PagerDuty, ServiceNow, Slack |
| Custom integrations | MCP servers ("connect tools from any MCP server") |

- If a needed source is missing: "reach out and the Traversal team will guide you through the custom integration workflow."
- **Contradiction**: the Knowledge Bank page lists **Honeycomb** as a logs and traces source [using-traversal__knowledge-bank.md], but Honeycomb is not in the Integrations list [get-started__integrations.md].
- **Unclear**: the Knowledge Bank page also names Datadog monitors, incident.io, Confluence, Notion, Jira and ServiceNow as sources it reads. These match the Integrations list, but the page does not say which connections are required for each Wiki section.

#### 1.2.4 Integration access levels

- For Grafana, Linear, PagerDuty and ServiceNow, write access is set by the connection's **Access level** on the **Integrations** page, set to **Read and write** [using-traversal__actions.md].
- For code actions, see the GitHub and GitLab pages (not in this folder).

---

## 2. Using Traversal

### 2.1 Investigations

Source: [using-traversal__investigations.md]

#### 2.1.1 Starting an investigation

- Type a question or paste an incident description into the input.
- The time control below the text sets the reference time. It starts at the current time.
- Click the time control to pick date, time and timezone, or click **Use current time**.
- If no default timezone is saved and Traversal cannot read the browser timezone, the time control and the send button show **Set timezone** until one is picked.

#### 2.1.2 Investigation depth

| Mode | What it does |
|---|---|
| `default` | A thorough root cause analysis. It adjusts how much it thinks to the scope of the question. |
| `lightning` | A quick first pass. Suits Workers and agent-to-agent work over MCP. |

- Naming: these are the newer names for `deep` and `fast`.
- Web app: pick **Default** or **Lightning** next to the send button.
- Sessions API: set `default` or `lightning` with `thinking_mode`. Sessions API page is linked (`api/sessions.md`) but not in this folder.
- MCP: calls use `lightning` unless the agent asks for `default`.
- Best-practices page says Traversal picks depth automatically when the user does not choose [best-practices.md]. This is consistent with "adjusts how much it thinks" but the page does not say the user can always override it in the web app; the Investigations page says the user can pick.

#### 2.1.3 Writing effective descriptions

Include: when the issue started; error messages; affected teams or services; links to alerts or runbooks.

#### 2.1.4 What an investigation returns

- **Root cause summary**: a summary statement with a confidence level and supporting evidence.
- **Evidence citations**: clickable citations for metrics anomalies, log lines, deployments, code diffs and topology relationships.
- **Timeline**: when symptoms began, anomalies were detected, deployments occurred, dependent services started failing.
- **Recommended next steps**: diagnostic suggestions, remediation steps, runbook-style guidance, suggested team escalations.

#### 2.1.5 Confidence levels

| Level | Meaning (investigations page) |
|---|---|
| **High** | Strong correlation patterns with consistent evidence across multiple signals. |
| **Medium** | Theory is plausible and likely, but missing full visibility or traces. |
| **Low** | Weak or partial signals. Requires human confirmation. |

- Confidence is shown on each root cause analysis and alert assessment [understanding-results.md].
- Hovering over the label in the web app shows an inline explanation for that investigation [understanding-results.md].
- The docs say confidence "reflects **data completeness**, not certainty". Low confidence often means missing logs or traces, or ambiguous symptoms [understanding-results.md].

#### 2.1.6 Follow-ups and new investigations

- Follow-ups in the web app or in the Slack thread: drill into a symptom, slice the timeline to a narrower window, request more detail on a signal.
- If someone else started the investigation, or it failed, a follow-up runs in **your own copy** of it. Click **Send in new session** to start the copy [investigations.md].
- In Slack, reply with `@Traversal` and more context in the investigation's thread.
- Changing the analysis time window requires a **new investigation** with the revised range, not a follow-up.
- Best practices: use a follow-up for more detail on an existing RCA, exploring evidence or timelines, validating or disproving a hypothesis. Start a new investigation when the incident time changes, when switching alert or service, or when new information reframes the problem [best-practices.md].

#### 2.1.7 Recommended next steps are not actions

- Recommendations are suggestions. Traversal changes something only where write access was given (write-scoped connection or write-capable MCP tool). Organization policies on the Actions page also decide whether an action runs, asks first, or is blocked [investigations.md, understanding-results.md].

#### 2.1.8 Where to go next (from the page)

- Understanding results; Workers; Slack, Microsoft Teams, or MCP; Knowledge Bank.

### 2.2 Understanding results

Source: [using-traversal__understanding-results.md]

#### 2.2.1 RCA structure

| Element | Contents |
|---|---|
| Summary statement | Concise description of the identified root cause |
| Confidence level | High, Medium or Low |
| Evidence citations | Signals and data supporting the conclusion |
| Relevant anomalies | Detected deviations from baseline behaviour |
| Timeline context | Sequence of events leading to and during the incident |
| Impact estimation | Scope and severity of the failure |

#### 2.2.2 Evidence citations

- Evidence can include: metrics anomalies, log lines, error rate spikes, deployment events, code diffs, upstream and downstream failures, topology relationships, pull requests.
- In the investigation view:
  - Hover to preview inline.
  - Click to expand to a full detail view.
  - Follow the source link (when available) to the underlying data in the observability platform (for example Datadog or Elasticsearch).
- Tip: use source links to check raw signals.

#### 2.2.3 Timelines

- Shows when symptoms began, when anomalies were detected, when deployments occurred, when related alerts fired, when dependent services began failing.

#### 2.2.4 Visuals

- Traversal adds a visual when one helps. Users can also ask for one. Not added to every answer.
- Visuals work in investigations, with Workers, in a Worker's **scratchpad** and **private chat**.
- Visuals are static: they do not respond to hover or clicks. To dig into a number, ask a follow-up.

**Kinds of visuals**

| Visual | Use it for |
|---|---|
| Health board | Whether one or more services are healthy across several signals |
| Trend card | How one metric moved over time, with its worst moment called out |
| Comparison board | Before and after a change, or A vs B: versions, regions, clusters, deployments |
| Timeline report | An incident or change timeline, or a one-page report to share |
| Topology map | What a service depends on, blast radius if it fails, how dependencies changed, or an architecture diagram |
| Alert noise board | Whether an alert storm is one problem or several |

- Traversal starts from a template when one fits, and designs from scratch when none does.
- Reading a template visual: the title states the finding. Colour shows state: **green** is good, **orange** means watch, **red** means act. The queries and links behind the visual are in the answer text.
- Expand: in the web app, hover over a visual and click **Expand**. Zoom with buttons or trackpad pinch; drag to move when zoomed. Escape or the close button returns to the answer.
- In Slack and Microsoft Teams, visuals are posted as images with the answer. To expand, open the investigation in the web app.
- Images in Slack and Teams: available on SaaS. Single-tenant SaaS or BYOC: contact a representative.

#### 2.2.5 Recommended next steps

- Diagnostic suggestions, remediation steps, runbook-style guidance, suggested team escalations.
- Warning: these are recommendations. Actions run only per write access and organization policy (see section 4).

### 2.3 Prompt library

Source: [using-traversal__prompt-library.md]

Example prompts, grouped. These are examples, not features. Use them as a set of supported question types.

| Group | Example prompts (verbatim) |
|---|---|
| Active incident | "We're seeing elevated 500s in `auth-service` since around 14:30 UTC. What's going on?"; "Investigate latency spikes in `payments-api` starting 14:32 UTC. Trace ID: `abc-123`, error: `connection pool exhausted`."; "Deployment `a3f9c21` went out at 15:45 UTC. Did it cause the error spike we're seeing in `checkout-service`?"; "There's a Jira ticket INC-8823 open for this. Can you investigate?" |
| Follow-ups | "Can you focus on the database layer specifically?"; "What happened in the 15 minutes before the spike?"; "What's the blast radius? Which other services are affected?" |
| Service health | "What's the health of `auth-service` over the last 24 hours?"; "Are there any anomalies in the data pipeline right now?"; "What typically goes wrong with the database cluster?" |
| Dashboards | "Take a look at the payments dashboard and tell me if anything looks off."; "Walk me through what you see in the `prod-us-east` latency dashboard from this morning."; "Is the spike on the error rate dashboard related to the deployment that went out at 15:45?" |
| Visuals | "Show the health of `checkout-api` as a board."; "Chart p95 latency for the last day."; "Make a one-page report of this investigation." |
| System exploration / onboarding | "What does `payments-api` depend on, and has anything changed recently?"; "Walk me through the checkout flow and its dependencies."; "I'm new to the payments team. What are the most common failure modes in this service?"; "What should I know about this service before going on-call?" |
| Code and PRs | "Look at recent changes to `checkout-service` and tell me if any of them could have caused this."; "Which commit introduced this regression?"; "The root cause is a missing null check in `payments-api`. Can you open a PR to fix it?" |
| Alert trends | "Which alerts are firing most frequently this week?"; "Are there any alerts that keep firing and resolving on their own?..."; "Give me recommendations for which alerts we should tune or suppress."; "This alert has fired 47 times in the last 7 days..." |
| Post-mortems | "@Traversal write a post-mortem for this incident."; "Create a blameless post-mortem for today's auth outage starting at 09:12 UTC." |

- Code and PRs: Traversal can look at commits and PRs to find the change that introduced a regression. It can open a PR with a fix. This is **off by default**. It needs PR opening turned on for the organization and write access on the GitHub or GitLab connection [prompt-library.md, linking GitHub and GitLab pages].
- Alert trend analysis is possible across alert channels [prompt-library.md].

### 2.4 Best practices (Tips)

Source: [using-traversal__best-practices.md]

- **Time anchor**: use the moment symptoms were **first observed**, not when the alert fired or the ticket opened. Traversal "looks mainly backwards from the time you provide". If the time is too early, too late or missing, results may be vague or low confidence. When in doubt, the incident ticket start time is a reasonable proxy.
- **Ask naturally and be specific**: if unsure where to start, use the **Investigations** search bar. Traversal picks depth automatically.
- **Specific identifiers** (table):

| Identifier | What it does |
|---|---|
| Trace or request IDs | Correlates activity across services |
| Service or application names | Scopes to the right part of the stack |
| Error messages or codes | Matches logs and alerts |
| Deployment SHAs or version numbers | Ties symptoms to a specific change |
| UUIDs from tickets or alerts | Links to the triggering event |

- Good example in source: "Investigate latency spikes in `payments-api` starting 14:32 UTC. Trace ID: abc123, error: `connection pool exhausted`."
- Tribal knowledge: record runbooks, preferred debugging paths, business-critical services and known failure modes in Knowledge Bank. Give feedback when an investigation misses nuance.
- Learning and onboarding use: explore past incidents; ask what usually goes wrong; onboard new engineers; build shared system knowledge. These are cards with no further detail in the source.

### 2.5 Post-mortems

Source: [using-traversal__post-mortems.md]. See also [using-traversal__incident-workers.md] for the Worker side.

Traversal drafts a post-mortem for a resolved incident: a timeline, a root cause analysis and suggested follow-ups. The user reviews and edits the draft.

#### 2.5.1 Generation paths

| Path | Where | Trigger |
|---|---|---|
| Proactive | Slack incident channel | An Incident Worker is active. When the room reaches consensus that the incident is resolved, Traversal generates and posts the post-mortem. No mention needed. |
| Manual | Slack | Tag `@Traversal` in the channel after resolution, e.g. `@Traversal can you write a post-mortem for this incident?` |
| Web app | Traversal web app | Provide a description, a link to the Slack channel, or both. Example: "Write a post-mortem for the checkout service outage on April 14 starting at 14:32 UTC. Here's the thread: [link]". |

- Manual Slack steering: `@Traversal write a post-mortem focusing on the database layer; the root cause was connection pool exhaustion`.
- Traversal reads the full channel in either path.
- Format changes for a Worker's post-mortems are made with Worker instructions [post-mortems.md, customization.md].

#### 2.5.2 Proactive post-mortem assembly

- Sources, in order:
  1. The initial investigation: timeline, evidence, hypothesized root cause produced at incident start.
  2. The channel conversation: what the team said, shared, concluded, including decisions, handoffs, fixes applied, final resolution.
- Traversal reconciles the two. It calls out where the initial analysis was correct, where it diverged from what the team found, and where it lacked visibility to make a call.

#### 2.5.3 Proactive post-mortem sections

| Section | Contents |
|---|---|
| Summary | Severity, duration, date, paragraph on customer and system impact |
| Timeline | Chronological sequence of alerts firing, log patterns, user actions, remediation steps, from investigation and channel |
| 5 Whys root cause analysis | Layered walk from symptom to underlying cause |
| Traversal's initial analysis | Comparison of initial analysis with final root cause: where correct, off, or lacking visibility |
| Suggested alerts and tests | Alert conditions, log queries, or test ideas that would have caught the incident earlier, with rationale tied to data seen |

- **Contradiction** (location of post-mortem): [using-traversal__post-mortems.md] says a proactive post-mortem is posted "in the channel" and a manual one "in the channel". [using-traversal__incident-workers.md] says the Worker "posts the post-mortem in a thread with a summary, 5 Whys, and an account of what it got right and what it missed".
- Section names differ slightly between the two pages: the Worker page says "cited summary, timeline, root cause analysis, and prevention recommendations" [incident-workers.md]. The post-mortem page lists five named sections above.

#### 2.5.4 Following up on a post-mortem

- Keep the conversation going in the same Slack thread or the web app.
- Example requests:
  - Rewrite a section: "make the summary more concise", "expand the timeline with anything that happened before 10:15 UTC".
  - Explain reasoning: "why do you think the DB was the bottleneck and not the upstream service?"
  - Go deeper: "run a new investigation on the database connection pool during this window", "what else was deployed that day?"
  - Draft follow-ups: "turn the suggested alerts into a list of Jira tickets", "write up the action items for the next review meeting".
- Note: "Traversal's post-mortem is a draft, not a replacement for your post-incident review process."

### 2.6 Visuals and Understanding results (cross-ref)

See section 2.2.4.

---

## 3. Workers

Sources: [using-traversal__workers.md], [using-traversal__incident-workers.md], [using-traversal__alert-workers.md], [using-traversal__worker-features.md], [using-traversal__workers-console.md].

### 3.1 Worker concept

- A **Worker** is a "proactive AI SRE" that joins a channel, reads the situation, and acts without being prompted [workers.md].
- Runs on the Causal Search Engine and Production World Model, "the same engines behind every Traversal investigation" [workers.md].
- Belongs to the **channel, not to one person**. Everyone sees the same investigation and running picture.
- Does not need summoning, but can be talked to: mention `@Traversal` or reply in a thread. It answers using what it knows about the channel [workers.md].
- Workers follow the full channel including threads, back conclusions with evidence, and accept custom instructions and schedules [workers.md].

### 3.2 Worker kinds

| Kind | Purpose | Status (per source) |
|---|---|---|
| **Incident Worker** | High-severity incidents. Joins when the incident is declared and helps through to resolution. | Default experience [incident-workers.md]. Generally available per the link "traversal-workers-are-now-generally-available" [workers.md]. |
| **Alert Worker** | Alert channels a team works from on an ongoing basis. Triage alerts and catch incidents sooner. | **Public beta**. Contact a representative for access [alert-workers.md]. |
| **Custom Worker** | Work that is neither an incident nor an alert feed. Given a mission in plain language at deploy time. | Not stated. |

- Custom Worker examples: watch a rollout in a deployment channel; surface the recurring problem behind customer reports in a support channel; keep a running picture of ongoing work in a project channel [workers.md].
- **Unclear**: whether Custom Workers are in beta. Only Alert Workers are labelled beta in the source.
- Note: Alert Workers "replace the earlier Alert Intelligence feature" [alert-workers.md].

### 3.3 Where Workers run

- Slack and Microsoft Teams channels, alongside responders.
- The Traversal web app: a **shared web Worker** when the work is not tied to an existing channel [workers.md, workers-console.md].

### 3.4 Incident Workers

Source: [using-traversal__incident-workers.md]

#### 3.4.1 Behaviour across the incident

1. **Arrival**: joins the channel when it opens and starts investigating. "The first round of investigation is often done by the time responders arrive."
2. **Investigation**: uses channel context plus telemetry, code, deployments, tickets and knowledge.
3. **Impact assessment**: which services, users and regions are affected, kept current.
4. **Hypothesis testing**: chases new clues, rules out weak paths, corrects earlier conclusions when evidence changes.
5. **Mitigation input**: shows evidence behind a proposed action, including when it would make things worse. Example in source: the Worker "stops a failover that would have extended the outage".
6. **Recovery verification**: against live signals, not just "a fix shipped".
7. **Post-mortem**: drafts a cited summary, timeline, RCA and prevention recommendations.

- If the root cause is already known on arrival, it spends its time on impact and verification [incident-workers.md].

#### 3.4.2 Working with the team

- Messages, threads, reactions, and (where configured) **live incident-call transcripts** become context as they arrive.
- Backs substantive conclusions with citations.
- Threads its findings so the main channel stays for updates the room needs.
- Stays quiet rather than react to chatter.
- Mention Traversal or reply in a thread for a deeper investigation, clarification or update.
- Late joiners: read the **scratchpad** to catch up, or follow up in **private chat** without posting to the channel.

#### 3.4.3 Schedules during an incident

- Example from source: "recheck the error rate in 15 minutes and post only if recovery stalls." The Worker comes back on its own.

#### 3.4.4 Resolution

- Follows the incident to the end. Checks recovery against live telemetry, not a deployed fix.
- After the room reaches **consensus** that the incident is resolved, posts a draft post-mortem. It reconciles its own investigation with what the team said and did, and says why it's posting.
- Assesses its own work: what it got right, where it was slow or wrong. Recommends alerting improvements so a similar incident is caught earlier.
- Per the video caption, the post-mortem is posted "in a thread with a summary, 5 Whys, and an account of what it got right and what it missed" [incident-workers.md]. See the contradiction in section 2.5.3.

#### 3.4.5 Staying in control

- Investigates, explains, recommends. Changes systems only where write access is given and organization action policies allow.
- Can be stopped at any time (stop proactive mode). Still answers `@Traversal` questions afterwards.
- Custom instructions can say where to look first, what to prioritize, who to tag.

#### 3.4.6 Deploying an Incident Worker

- Auto-deploy rule matching the incident channel naming convention, e.g. names starting with `inci-`, `sev-`, or `incident-`.
- Or scan the workspace for recommendations, or deploy to a specific channel.

### 3.5 Alert Workers (public beta)

Source: [using-traversal__alert-workers.md]

#### 3.5.1 Behaviour when an alert fires

1. The Worker investigates the alert.
2. Replies **in that alert's thread** with what it found and what it recommends.
3. **Reacts** to the alert with its assessment so the channel can be scanned by urgency.

#### 3.5.2 Verdicts

| Verdict | Meaning |
|---|---|
| **Address Now** | Active impact on users or the product right now. On-call should act, route to the owning team, or escalate. |
| **Address Soon** | A real problem with no user-facing impact yet, such as tech debt, resource pressure or an internal issue. |
| **Alert Needs Update** | The system is healthy and the alert is at fault. Where the data supports it, the Worker names the specific tuning fix. |

- A verdict comes from: current telemetry, prior investigations, linked tickets, and what the team said in earlier threads. It does **not** come from how often the alert fires [alert-workers.md].
- Alert channels run at high volume. If an alert repeats something already worked out, the Worker says so and links to the earlier work instead of investigating again.
- Reply in the thread to push back or ask for more detail.
- Video caption example in source: "A familiar disk alert closed out with the threshold change that removes all 31 of its false fires, and a replication-lag alert escalated when it crosses the paging threshold." This is illustrative, not a measured result.

#### 3.5.3 Scratchpad and private chat (alerts)

- Scratchpad written for the engineer who just came on call.
- Private chat examples: "why did this fire, is it getting more frequent, did other alerts share the same cause, how should we update this definition".

#### 3.5.4 Steering alerts

- Set policy in plain English with custom instructions. No regex or rules file needed.
- Example from source:
  ```text
  Only escalate Sev1 and Sev2 alerts. Ignore staging unless it affects a customer test.
  Always run a fresh investigation for payments-api, and tag the payments on-call
  when an alert affects checkout.
  ```
- Schedules cover shift handoffs and alert-health reviews. A handoff covers what happened and what is still open.

#### 3.5.5 Alert Worker FAQ facts

- Noise filters count how often an alert fires. Alert Workers investigate why it fired.
- Does not page people or change routing unless write access is given and action policies allow. Example: silencing a Grafana alert, which is **Always allow** by default.
- Each response goes in its alert's own thread. When one monitor double-posts the same fire, the Worker responds once in full and links the duplicates to it.
- A wrong verdict can be corrected by replying `@Traversal` in the thread. The Worker re-investigates when the new context changes the picture.

### 3.6 Worker features (every Worker)

Source: [using-traversal__worker-features.md]

Every Worker opened in the web app has the same features: **scratchpad**, **activity feed**, **private chat**, **schedules**, **custom instructions**. Reached from the Workers console or from the link the Worker posts in its channel.

#### 3.6.1 Scratchpad

- The Worker's up-to-date synthesis of its channel.
- Incident Worker: current impact, conclusions so far, mitigation status, remaining risk, and evidence behind each. "It keeps evolving until it becomes the post-mortem."
- Alert Worker: what needs action now; what is recurring and why; known causes and prior fixes; where alerts are worth improving.
- The Worker keeps it current and tells the user when there is an update. Click **Refresh** to pull it in.
- Every item carries citations. Highlight any line to ask about it in private chat.
- Can include visuals.

#### 3.6.2 Activity feed

- A mirrored, searchable view of everything the Worker sees and does. For Slack or Teams Workers: each channel message plus the tool calls the Worker makes.
- You can message a running Worker from the feed. For a Slack or Teams Worker, the message is **not posted to the channel**; the Worker replies in the feed.
- Threads that started in the channel are **read-only** in the feed. Use **View in Slack** or **View in Teams** to reply at the source.
- For a shared web Worker, the feed is where you talk to it.
- Messaging Slack/Teams Workers from the web app: available on SaaS. Single-tenant or BYOC: contact a representative.

#### 3.6.3 Private chat

- A personal conversation with the Worker using the same channel context and evidence. Never appears in the shared channel.
- Use: catch up after joining late; test a theory; work through alerts on call; ask for a role-specific summary.
- Select text in the scratchpad and pull it into private chat as context.

#### 3.6.4 Schedules

- Sends a Worker back to a task at a specific time or on a recurring cadence, waking it even when otherwise dormant.
- Runs with the Worker's full channel context.
- Created in plain English, in the channel or in private chat. Examples:
  - `Recheck the error rate in 15 minutes. Post only if recovery stalls.`
  - `Every weekday at 9:00 AM America/New_York, post an on-call handoff with unresolved alerts and owners.`
- The Worker can create, list, update and delete **its own** schedules when asked. If a time or timezone is ambiguous, it asks.
- Schedules view (Worker detail view): see queued and run schedules, edit or delete active ones, create without chat. Creation without chat is either a **one-time** date and time, or **recurring in hours or days**. Each schedule shows who created it.
- **Expiry**: a recurring schedule that runs **more than once a day** expires between **12 hours and 3 days** after its first run, depending on frequency. Daily, less frequent, and one-time schedules do not expire. The Worker gives notice during the last few runs. Any edit restarts the lifetime.
- Usage: a Worker "turns down a schedule its usage can't support, and suggests a lower frequency" [usage-limits.md].

#### 3.6.5 Custom instructions

- Change default behaviour: where to look first, what to prioritize, when to engage, who to notify, how to format output.
- A Worker works without them.
- Three places to set them:

| Where | Applies to |
|---|---|
| When you deploy a Worker | That one Worker |
| On an auto-deploy rule | Every future Worker the rule creates |
| **Edit Worker** on an existing Worker | That one Worker, from now on |

- Example from source:
  ```text
  Check the deployment dashboard before investigating application code.
  Post major status changes in the main channel instead of a thread.
  ```
- Tip: standing behaviour uses custom instructions; later work uses a schedule; something wanted now uses a plain message.
- Worker instructions are the only layer that can shape **when** a Worker acts, as well as how it investigates [customization.md].
- See section 5 for the full instruction hierarchy.

#### 3.6.6 Starting and stopping a Worker from chat

| Platform | Start | Stop |
|---|---|---|
| Slack | `/traversal worker start` | `/traversal worker stop` |
| Microsoft Teams | `@Traversal worker-start` | `@Traversal worker-stop` |

- Available to organizations where Workers are enabled. Otherwise the form or reply says Workers aren't enabled and the user must contact the Traversal team.
- **Start form**: a Worker type and custom instructions.
  - Type options: **Incident**, **Alerts**, **Custom**. Default: **Incident**.
  - Instructions: optional for Incident and Alerts; **required** for Custom; up to **5,000 characters**.
  - Posts an arrival message noting it was deployed with a chat command.
- Rules (same as the web deploy):
  - Requires the **Org member** role or higher.
  - One Worker per channel or conversation. If one is running, the user sees its type instead of the form.
  - Direct messages and direct chats are **not supported**. Use a channel or group chat.
  - Traversal must be able to join. For a private channel, invite `@Traversal` first.
- Refusals and confirmations are visible only to the user who ran the command.
- If the conversation's Worker was stopped earlier, the form opens with its previous type and instructions filled in. Submitting restarts the Worker with what the form holds, and Traversal posts a note naming who restarted it. Alternatively, turn **Proactive mode** back on in **Edit Worker**.
- **Stop**: halts new proactive work and **clears active schedules**. Activity and scratchpad stay readable. The Worker signs off and names who stopped it.
- **Who can stop**: anyone in the channel or conversation (via the command or the **Stop proactive mode** control on the arrival message). Anyone with **Org member** or higher can stop from **Edit Worker**.
- If no Worker is running, the command tells the user privately.
- **Delete**: in **Edit Worker**, click **Delete Worker** and type the Worker's name to confirm. Deleting stops it and removes it from the web app. You can then deploy a new one to the same channel. Auto-deploy rules and triggers do not bring it back.
- Stopping does not remove `@Traversal` access; the Worker still answers questions.

### 3.7 Workers console

Source: [using-traversal__workers-console.md]. Open at `app.traversal.com/workers`.

#### 3.7.1 Three ways to deploy

1. **Workspace scan** (org admins only).
2. **Deploy a single Worker** (Org member role or higher).
3. **Auto-deploy rule** (org admins only).

#### 3.7.2 Workspace scan

Steps:
1. Click **Scan workspace**. Traversal looks at operational activity and recurring channel-name patterns across accessible channels.
2. Review recommendations. Alert Worker channels are listed individually. Incident Workers come with detected naming conventions (e.g. `inci-`, `retro-`).
3. Adjust the selection: remove channels, edit a proposed pattern, add another, attach custom instructions to any rule.
4. Deploy. Nothing deploys until approved. On confirmation, Workers come online and catch up on channel history.

- Private channels: Traversal cannot join them on its own. Invite `@Traversal` first.

#### 3.7.3 Deploy a single Worker

Steps:
1. In **Workers**, click **Deploy new Worker**. If the org has no Workers, the console opens on **Deploy your first workers**. Click **Manually select**.
2. **Where does this worker live?**: **Slack**, **Microsoft Teams**, or **Traversal** (shared web Worker). Slack and Teams are selectable only once that integration is connected.
3. **Pick a channel and a name**:
   - Slack or Teams: open **Channel** and search. **Worker name** fills in from the channel name and can be changed.
   - Web Worker: no channel. Give a **Worker name** up to **80 characters**.
   - Click **Continue**.
4. **Choose a Worker type**: **Incident worker** (default), **Alert worker**, or **Custom worker**. Alert worker appears only when Alert Workers are enabled for the org.
5. **Add instructions**: optional for Incident and Alert; **required** for Custom. Up to **5,000 characters**. Editable later from **Edit Worker**.
6. Click **Deploy Worker**. A channel Worker posts an arrival message and starts catching up on history.

- Tip: already in the channel? Use `/traversal worker start` (Slack) or `@Traversal worker-start` (Teams).

#### 3.7.4 Shared web Workers

- Created by choosing **Traversal** as the location. For work not tied to a Slack or Teams channel.
- Belongs to the team. Anyone in the org sees the same investigation and can post to it.
- No channel: talk to it in its **activity feed**. Type in **Message this worker** at the bottom of the feed, or reply in any thread. Everyone sees those messages.
- Has the same scratchpad, schedules and custom instructions. Rename, change type, or delete from **Edit Worker**.

#### 3.7.5 Can't deploy: troubleshooting table

| What you see | What to do |
|---|---|
| Deploy controls disabled, tooltip starts **Available once…** | Traversal is not ready. If the tooltip mentions integrations, finish connecting them. If it mentions indexing, check back in a few hours. |
| **Slack** or **Microsoft Teams** can't be selected | Integration not connected for the org. Ask an admin, or choose **Traversal** for a web Worker. |
| Channel listed but not selectable, with a Worker type next to it | The channel already has a Worker, even if stopped. Open it from the console. To restart, turn **Proactive mode** back on in **Edit Worker**. To replace, **Delete Worker** in **Edit Worker**, then deploy. |
| Channel shows **Read only** | The Slack channel is read-only, which does not allow Workers. An org admin can change the **Mode** in **Settings → Channel management**. |
| **Scan workspace** or auto-deploy settings disabled, **Limited to admins only** | Ask an admin, or deploy one at a time with **Deploy new Worker**. |

- Still stuck: `support@traversal.com`.

#### 3.7.6 Auto-deploy to future channels

- Brings an **Incident Worker** online in each channel whose name matches a pattern.
- Admin only.
- Match on channel name. Options:
  - **Prefix** (common, e.g. `inci-`, `sev-`, `incident-`).
  - Suffix, contains, exact-match. Each with a **negation**.
- Each rule can carry custom instructions, copied to each Worker it deploys.
- **Public channels only.** A new rule deploys to matching channels open now and to future matches. It does not reach back into old, closed channels.
- Contrast: Teams channel-join triggers (section 9.3) deploy Workers into newly created channels in teams where Traversal is installed. Scope differences are not spelled out for Teams.

#### 3.7.7 Fleet tracking

Each row shows: the Worker and where it lives; when it last updated; current status; one-line summary.

| Status | Meaning |
|---|---|
| **Urgent** | Found something that needs immediate attention. |
| **Attention** | Tracking something that could escalate. |
| **Stable** | No action required. |

- The Worker sets its own status and re-evaluates it. A row reflects current assessment, not last post.
- Newly deployed Workers show a rotating **Working… / Deploying… / Configuring… / Traversing…** state while catching up.
- Filter by Worker type, status and last update. **Stopped** Workers are hidden unless requested.
- Other capabilities: search Workers and recent activity; pin Workers; see recent investigations and participants; open any Worker for scratchpad, activity feed and private chat.

#### 3.7.8 Who can see a Worker

- Most Workers are visible to everyone in the Traversal organization.
- Hosted orgs only: a Worker in a **Microsoft Teams group chat, meeting chat or private channel** is visible only to members of that chat. **BYOC does not restrict these yet.**
- For such a Worker:
  - It appears, and can be opened, only while you are a member. Leaving the chat removes access.
  - Org admins follow the same rule.
  - You can deploy only into a chat you are a member of.
  - Opening a link to a Worker you can't see sends you back to the Workers list.
  - A **service account** sees these only if its creator is a member of the chat.
- Matching: Traversal matches users to chat members **by email**. The Traversal and Teams accounts need the same email.
- Teams standard and shared channels stay visible to the whole organization.
- Investigations started from a private chat are still visible to the organization in the web app.
- Private channels need the Teams app from **package 1.6.0 or later**. Updating an existing installation does not grant the permission needed to read a private channel's members. An older package leaves private-channel Workers hidden from everyone. Fix: email support to reinstall in that team. If the tenant allows only preapproved apps, also add `ChannelMember.Read.Group` to the preapproval policy first.

#### 3.7.9 Limits (from the console)

- Admins can cap how many investigations each Worker starts, per day and per cycle. Set per Worker from the Workers view, or leave on the default for its type. See section 7.8.

#### 3.7.10 Worker Impact

- A panel reporting what Workers did **this month compared with last month**.
- Toggle from **Worker Impact** in the console header.
- Two measures:
  - **Engineering hours saved**: time the team did not spend. Broken out by Incident and Alert Workers.
  - **Downtime averted**: wall-clock time systems stayed up. Reported separately, not added to hours saved.
- Month-over-month uses the same number of elapsed days (e.g. on the 3rd, days 1-3 vs. days 1-3 of the previous month).
- Both figures are "high-level estimates". The same fixed assumptions apply to every organization.
- Method:
  - Incidents: each **responder** (a person who posted in the channel shortly after the Worker joined) is credited with the share of their time Traversal removed.
  - Alerts: each Worker response is credited with the time a person didn't spend reading the alert, deciding whether it mattered, and finding the cause.

**Assumptions table (verbatim values)**

| Assumption | Value |
|---|---|
| Incident length | 4 h |
| Share of an incident a responder is hands-on | 30% |
| Share of that effort Traversal removes | 10% |
| Responders never pulled in at all | 10% |
| Time saved per alert response | 10 min |

- Downtime averted applies the same 10% to incident length.

### 3.8 Worker-level setting summary

| Setting | Where set | Source |
|---|---|---|
| Worker type | Deploy form, `worker start` form, Edit Worker | workers-console.md, worker-features.md |
| Worker name | Deploy form (max 80 chars for web Worker) | workers-console.md |
| Custom instructions | Deploy form, Edit Worker, auto-deploy rule (max 5,000 chars) | worker-features.md |
| Proactive mode | Edit Worker (turn off to stop; on to restart) | worker-features.md |
| Schedules | Chat or Worker detail view | worker-features.md |
| Investigation limits (daily and cycle) | Workers view (per Worker) | usage-limits.md |
| Pin | Console | workers-console.md |
| Rename, change type, delete | Edit Worker | workers-console.md |

---

## 4. Actions and write access

Source: [using-traversal__actions.md]. Also [get-started__integrations.md], [using-traversal__investigations.md], [using-traversal__understanding-results.md], [using-traversal__worker-features.md], [using-traversal__alert-workers.md].

### 4.1 Core model

- **Actions** are changes Traversal can make in other systems during an investigation: declaring an incident, creating an issue, commenting on a PR.
- For each action the organization chooses one **policy**: run, ask first, or never run.
- Read-only by default. Write happens only through a connection with write access (token with write scope, or a write-capable MCP tool).
- Slack and Teams posting is not an "action" in this sense; it is the normal output channel.

### 4.2 Finding the page

- Click the profile at the bottom of the left navigation, then **Settings → Actions**.
- Two tabs: **Policies** and **Activity**.
- Only **Org admins** can see the page and change a policy. See roles and groups (not in folder).

### 4.3 Policies

| Policy | What Traversal does |
|---|---|
| **Blocked** | Does not run the action. |
| **Ask first** | Proposes the action and waits for someone to approve it. |
| **Always allow** | Runs without asking. |

- Each action has **one policy for the whole organization**. It applies wherever the investigation started, including investigations a Worker starts.
- Choosing **Always allow** prompts a confirmation, because it applies to the whole organization.
- If an integration the action needs is not connected, its row offers to connect it.

### 4.4 Available actions and defaults (verbatim table from source)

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

Notes from the source:
- Some rows cover the same action in several integrations. Expand a row to set a separate policy per integration and see its connections.
- **PagerDuty** actions need a person behind them. When a Worker or a service account asks for one, Traversal proposes it for approval **even under Always allow** [actions.md; see PagerDuty write access].
- Opening a PR also needs write access on the GitHub or GitLab connection.
- Observed in the table, not stated as a rule: several code actions default to **Always allow** (for example "Push commits to a branch", "Open or draft a PR") while "Comment on a PR" defaults to **Ask first**. The docs give no rationale.
- Merge a PR has no "Always allow" option. Its maximum is Ask first.

### 4.5 Approving an action

- The approval request appears where the investigation runs: web app, or as a card in Slack or Teams. It shows the action and the details Traversal will send.
- Buttons: **Approve** (run) or **Dismiss** (drop). Several requests can be approved or dismissed at once. If one cannot be approved, dismiss it to approve the others.
- Who can approve: anyone in the organization who can run investigations **and** can use the connection the action needs, including the requester. **Service accounts cannot approve.**
- When a Worker proposes an action, it tags the person who asked and posts the request in that thread.
- **Expiry**: a request expires after **one hour**. To run an expired action, ask Traversal to propose it again.
- In Slack or Teams, Traversal must confirm the chat account belongs to the user. If it cannot, it replies with a link to approve in the web app.
- Traversal runs an approved action **exactly as proposed**.

### 4.6 Blocked actions

- Blocked actions are not run. Traversal usually says the organization's policy blocks it. An Org admin can change the policy on the **Policies** tab.

### 4.7 Activity tab

- Lists actions proposed or run, with who requested, who approved or dismissed, and the source investigation.
- Columns: **Time**, **Integration**, **Action**, **Investigation**, **Requested by**, **Status**.
- Status values: **Needs approval**, **Running**, **Executed**, **Failed**, **Blocked**, **Dismissed**, **Expired**.
- Actions proposed together are grouped under one expandable row.
- Filter by **Status** or **Requested by**; search; date range **up to 90 days**; **Export CSV**.

### 4.8 Next steps linked from the page

- Restrict a connection to the people and service accounts who need it (integration access page, not in folder).
- Change a role to choose who can approve actions (roles page, not in folder).

---

## 5. Customization (instructions)

Source: [using-traversal__customization.md]. Related: [using-traversal__worker-features.md], [using-traversal__alert-workers.md], [using-traversal__post-mortems.md].

### 5.1 Three layers

| Layer | Applies to | Set it in |
|---|---|---|
| **Personalization** | Every investigation you run, in Slack (channels and DMs) and the web app | Settings → Personalization, under **Instructions for Traversal** |
| **Channel custom instructions** | Every investigation in a Slack channel, from anyone, including auto-triggered ones | Settings → Channel management, under **Custom instructions** |
| **Worker custom instructions** | One Worker, or future Workers matching an auto-deploy rule | Workers → Edit Worker, or Auto-deploy settings |

- **Precedence**: in a Slack channel, personalization and channel instructions both apply, and the **channel instructions win** on conflict.
- In a DM or the web app, only personal instructions apply.
- **No layer can override Traversal's security guardrails or its evidence and citation rules** [customization.md].

### 5.2 What to include (types, from the source)

| Type | Example from source |
|---|---|
| Investigation steps | "Check the deploys dashboard and recent releases before anything else." |
| Known failure modes | "Latency spikes on checkout are usually the payments provider rate-limiting at peak. Check that first." |
| Runbooks and references | "For database incidents, follow our failover runbook: `<link>`." |
| Response format | "Lead with customer impact, then the root cause with evidence. Keep it to a few bullets." |
| Priorities | "Prioritize customer-facing services, and call out anything touching checkout." |

- Keep instructions specific and durable: standing preferences, not one-off requests.

### 5.3 Worker instructions

- Set on deploy, from **Edit Worker** on the detailed view, or on an auto-deploy rule.
- Only layer that can shape **when** a Worker acts. Can say which alerts to ignore, which to investigate fresh each time, when to escalate, who to notify.
- Also cover where to look first, priorities, and output format (for example post-mortem format).

### 5.4 How they combine

- Personalization and channel instructions shape investigations.
- Worker instructions shape the Worker's judgment about when to engage and what to say.
- If a channel has a Worker, use Worker instructions to change its behaviour.

### 5.5 Deliberate caveats

- The customization page says Worker instructions are the only layer that shapes when a Worker acts. The Slack channel layer applies to "every investigation in a Slack channel" including auto-triggered ones, but the page does not say whether channel instructions affect Worker behaviour. **Unclear.**

---

## 6. Knowledge Bank

Source: [using-traversal__knowledge-bank.md]. Related: [using-traversal__investigations.md], [using-traversal__workers.md], [using-traversal__mcp.md], [using-traversal__best-practices.md].

### 6.1 Purpose

- Shows what Traversal knows about the environment, and lets the team add what only it knows (business-critical services, noisy alerts, past breakages and causes).
- Opens on the **Traversal Wiki** tab. Memories, Uploaded docs and Skills are one tab away.

### 6.2 Sections

| Section | What's in it | What you can do |
|---|---|---|
| **Traversal Wiki** | A view of the Production World Model: Traversal's own documentation of the environment, regenerated as it changes | Browse any page; comment to correct it |
| **Memories** | What Traversal learned working with the team | Approve or reject proposals |
| **Uploaded docs** | Docs, runbooks, context files the team adds | Add, edit, organize, delete |
| **Skills** | Reusable procedures that shape the steps Traversal takes | Write or upload a skill, then edit in place |

- The Wiki and Memories carry an **Auto-created** chip, marking Traversal-produced content versus team content.
- Traversal uses Knowledge Bank in investigations and Workers. The MCP server can browse it too (`list_knowledge`, `read_knowledge`).

### 6.3 Traversal Wiki (auto-learned)

- No writing is required. Once integrations are connected, Traversal reads them and writes the Wiki.
- **Sources** [knowledge-bank.md]:

| Source | Examples |
|---|---|
| Code | GitHub or GitLab repositories, including how services are wired and what they log |
| Metrics | Prometheus, Mimir, Datadog, Dynatrace, AppDynamics, VictoriaMetrics |
| Logs and traces | OpenSearch, Elasticsearch, Splunk, Loki, Honeycomb (see contradiction in section 11) |
| Alerts and incidents | Alertmanager, Datadog monitors, incident.io |
| Documentation and tickets | Confluence, Notion, Jira, ServiceNow |

- The Wiki links a service to its code, logs and metrics, traces, alerts and related incidents. It updates "as new data becomes available through those APIs or is pushed to Traversal" [knowledge-bank.md].
- Data access: reads through APIs, takes data pushed to Traversal, fetches code repositories "as they change".
- **Setup**: connecting integrations "is the whole setup" [knowledge-bank.md].
- **Versioning**: each regeneration is committed against the previous one. The section header reports when the latest pass ran and how many pages were **added, updated and removed**.
- A pass that adds many pages usually means new services were found. A pass that updates a page the team relies on is worth reading.
- **Limit**: you see only the **summary of the most recent regeneration**. You **cannot open an earlier version** of a page or compare two versions.
- The Wiki is **view-only**. You cannot edit pages by hand, because regeneration would overwrite the edit.
- **Comments**:
  - Open a file and use the **Comments** tab for the whole page.
  - Or select a passage and choose **Quote in comment** to attach a note to that exact line.
  - Team sees the note immediately; Traversal folds it in when it refreshes the page.

### 6.4 Skills

- A **skill** captures the team's way of working: the steps and their order. Example: how to work a stuck worker pool, or what to pull first when the payments service alerts. Traversal uses the right skill when the situation calls for it.
- **Create**:
  1. **Add → Add skill**.
  2. **Upload** a skill file, or **Create new** to write one. Uploads are saved as `skill-name/SKILL.md` whatever the file is called.
  3. Give a name, a one-line description, and the instructions. Optionally choose a parent folder.
  4. Create. Saved as a `SKILL.md`; usable in the next investigation.
- Write the **description for the trigger, not the content**. Example from source: "When the payments service alerts" is better than "payments runbook".
- Use in an investigation: **+** → **Add skills** in the input, or type the skill's name and press **Tab**.
- Skill files must be **Markdown, up to 10 MB each**.
- Saving a skill takes effect right away.
- Edit in place: open the file, choose **Edit**. Editor handles headings, lists, tables, links, inline formatting.
- If a teammate changed the file while you had it open, Traversal tells you instead of overwriting.

### 6.5 Uploaded docs

- Add docs for information the systems do not carry, such as a business constraint or an undocumented exception.
- **Create**: **Add → Add documentation**. Upload files, or write a document in Traversal. Choose a folder (existing or new).
- **Accepted formats**: Markdown, text, CSV, TSV, JSON, YAML, PDF.
- Drag files onto the Skills or documentation list to add them.
- Shared org-wide: whatever one person adds, everyone can find and edit. A **Source** column names who added each file.
- A saved doc shows **Publishing** until new investigations can use it.
- Tip from source: make each document specific enough to act on.

### 6.6 Memories

- When something durable comes up mid-investigation (a correction, or an instruction to remember), Traversal **drafts a memory and asks before keeping it**.
- The proposal appears in the session. If the investigation started in Slack, a review card is also posted in the same thread.
- Actions:
  - **Approve**: files it into Memories for future investigations.
  - **Reject**: discards it.
  - **Download**: saves the file to read in full.
- "A person approves or rejects every proposal; Traversal doesn't apply one itself."
- The **Related investigation** column names the investigation that produced each approved memory, linking to the session.
- Memories cannot be added by hand. To capture something, tell Traversal to remember it in a session.
- Approved memories show **Publishing** until new investigations can use them.

### 6.7 Access and roles

- Anyone with the **Org member** role or higher can browse, add skills and docs, edit team-written content, comment on the Wiki and review memories. Admin is **not** required.
- **Read-only** members and **Setup-only** users cannot use Knowledge Bank [roles page, linked; not in folder].

### 6.8 Search

- Search from the top of any section. Matches file names, folder paths, and Traversal's one-line summary of each file. **Does not match the full text of documents.**
- Results grouped by section; matching part of name highlighted. The query is in the URL, so searches can be linked.

### 6.9 Timing of effect

| Item | When it takes effect |
|---|---|
| Skills | Next investigation, right away on save |
| Uploaded docs and approved memories | New investigations once they finish publishing |
| Comments | Visible immediately; folded into understanding on the next refresh |
| Investigations already running | Keep the version they started with |

### 6.10 FAQ (source answers)

- Must the team write runbooks first? No. Traversal investigates without Knowledge Bank setup. What is added refines it.
- What to add first: something that changes response often, for example a runbook followed often, an alert everyone knows to ignore, or a service whose downtime is a business emergency.

---

## 7. Usage limits

Source: [using-traversal__usage-limits.md]. Related: [using-traversal__workers-console.md], [using-traversal__worker-features.md].

### 7.1 Metering model

- Every new investigation is metered in **credits**. Limits cap investigations separately for people, automation and Workers.
- Three kinds of control:
  - **Organization limits**: cap total usage by how an investigation starts.
  - **Member, service account and Worker limits**: cap each one's usage.
  - **Usage alerts**: email admins before a limit is reached.

### 7.2 Finding the page

- Profile at the bottom of the left navigation → **Settings → Usage & limits**.
- Admins see credits used this metering cycle against each limit: **Human-triggered**, **Auto-triggered**, **Worker-triggered**. Expand a row to see usage by member, by service account, or by Worker. Other members see only their own usage.
- If **Usage & limits** does not appear, usage limits are not enabled for the organization. Contact a representative.

### 7.3 Usage type by investigation source

| Investigation source | Usage type |
|---|---|
| Traversal web app | Human-triggered |
| `@mention` or DM in Slack or Teams | Human-triggered |
| Alert or escalation | Auto-triggered |
| Scheduled or automated trigger | Auto-triggered |
| Public API or MCP, called with a user's credentials | Human-triggered |
| Public API or MCP, called by a service account | Auto-triggered |
| Investigation started by a Traversal Worker | Worker-triggered |

- **Follow-ups** to an existing investigation are not new investigations and are **not metered again**.
- Traversal does not meter its own test traffic, or users the organization excluded from analytics.

### 7.4 Limit types

| Limit | Applies to | What it does |
|---|---|---|
| **Human-triggered** | Organization | Limits investigations started by people. |
| **Auto-triggered** | Organization | Limits investigations from alerts, schedules, and service-account API or MCP calls. |
| **Worker-triggered** | Organization | Limits investigations started by Workers. |
| **Per-member** (`Max per member`) | Every member | Default applied to each member separately. One member can have their own limit. |
| **Per-service-account** (`Max per service account`) | Every service account | Default applied to each separately. One can have its own. |
| **Group** | Every member of a group | One limit per group, applied to each member separately. |
| **Per-Worker** | Every Worker in a mode | One limit per Worker mode, applied to each Worker separately, for a day and for a cycle. |

- Per-member, per-service-account and per-Worker limits are **not shared pools**. Each gets the full applicable limit.

### 7.5 Per-member limits

- Default for every member. Example from source: set to 50 and each member can use 50 credits independently.
- **Counts only** investigations with a person behind them:
  - Anything started in the web app.
  - An `@mention` or DM to Traversal in Slack or Teams.
  - API or MCP calls made with that member's credentials.
  - Investigations started by a **private chat Worker** that the member owns.
- **Does not count** auto-triggered or Worker-triggered investigations. Those have organization-wide caps, "so an alert storm cannot consume a member's limit."
- The organization-wide Human-triggered limit still applies on top.

**Setting one member's limit**
1. **Settings → Usage & limits**.
2. In the member list, click **⋮** on the member's row, then **Edit limits**.
3. Select **Set custom limit for this user only** and enter the limit in credits per cycle.
4. Click **Save changes**.
- Custom limit can be higher or lower than the default. Applies to that member only.
- To revert: **Edit limits** → **Use default limit**.
- If the row has no **Edit limits** option, custom limits are not on for the organization.
- A limit can be set below current usage. Traversal warns first; the member cannot start new investigations until the limit is raised or the cycle resets.

### 7.6 Per-service-account limits

- Applies to each service account separately. Counts investigations that run as that account, including API and MCP calls with its key.
- The organization-wide Auto-triggered limit still applies.
- Set a custom one from the service account list, via **Set custom limit for this service account only**.

### 7.7 Group limits

- A group limit sets the per-member limit for everyone in the group. Each member gets the full amount; not a shared pool.
- **Member's effective limit**, in order:
  1. A limit set on that member alone. Applies whether higher or lower than group limits.
  2. The **lowest** limit among the member's groups. A group without its own limit uses the org's **default group limit**, if set.
  3. The organization's per-member limit, for a member with neither.
- Example from source: groups at 100 and 20 give 20. A personal limit of 200 then gives 200, as long as Human-triggered usage is available.
- The organization-wide Human-triggered limit still applies on top.
- **Set a group limit**: on **Usage & limits**, switch the Human-triggered row from **Member** to **Group**. The table shows each group's members, its **Limit per member**, and how many members are near or at the limit. Open a group's menu → **Edit limits** → **Set custom limit for this group's members only** → enter **Cycle limit per member**.

### 7.8 Worker limits

- Configured separately for each Worker mode: **Incident Workers**, **Alert Workers**, **Custom Workers**.
- Two periods per mode:
  - **Daily limit**: resets at the start of each day.
  - **Cycle limit**: resets at the start of each month.
- Resets happen in the time zone configured for the limit.
- A Worker must have usage under **both** limits to start a new investigation.
- A single Worker can have its own limit, set from the **Workers** view. It applies to that Worker only. Clear it to return to the mode's limit.
- Default values are not stated in the source ("leave it on the default for its type").

### 7.9 Organization ceiling

- Set by Traversal based on the contract.
- Human-triggered, Auto-triggered and Worker-triggered limits **cannot exceed** the ceiling. Per-member and per-service-account limits do not count toward it.
- Value not stated in the source.

### 7.10 Enforcement

- Checked **before** a new investigation starts. Two checks: the organization-wide limit for that investigation type, and the limit for the member, service account or Worker it counts against. Both must have usage available.
- Reaching a limit stops **new** investigations covered by it. The message names the limit and when it resets.
- Still allowed:
  - Investigations already running (not stopped mid-run).
  - Follow-ups to existing investigations.
  - Reading and searching past investigations.
  - Work covered by a different limit.
- Example from source: reaching Auto-triggered does not stop a person if Human-triggered still has usage.

### 7.11 Workers at a limit

- Stay in the channel and keep answering from the channel and from existing investigations. Can follow up on existing investigations.
- Cannot start a new investigation until the limit resets.
- A Worker will:
  - Warn the channel when approaching a limit.
  - Explain when a limit blocks a new investigation, and when it resets.
  - Keep answering from the channel and existing investigations.
  - Turn down a schedule its usage cannot support, and suggest a lower frequency.
  - Pick up a limit increase while running.
- A Worker reaching its **daily** limit stops until the daily limit resets, even with cycle usage left.

### 7.12 Usage alerts (email)

| Setting | Options |
|---|---|
| **Limit** | Any configured usage limit |
| **Threshold** | A percentage, or a number of credits |
| **Recipients** | Organization admins; admins and the affected member; or selected users |
| **Channel** | Email (the only channel listed) |

- Multiple thresholds per limit are allowed (example: 50% and 80%). A separate notification fires when the limit is reached.
- Each threshold sends **at most one email per usage window**. Raising the limit so the threshold is no longer met lets it fire again later in the same window.
- Alerts stay attached when the limit is changed.

### 7.13 Changing limits

- Changing a limit does **not** reset current usage. Example: 500 limit with 400 used; raising to 800 leaves 400 available.
- **0** blocks all new usage covered by the limit.
- **Unlimited** removes the limit. Organization-wide limits that count toward the ceiling **cannot** be set to Unlimited.

### 7.14 FAQ (source answers)

- Who can change limits? Organization admins. The ceiling is set by Traversal.
- Does reaching a limit stop a running investigation? No. Limits are checked before a new one starts.
- Are follow-ups metered? No.
- Can one member exceed the org-wide limit? No. Both apply.
- Does a member's limit cover alert or Worker investigations? No, except a private chat Worker, whose investigations count against its owner.
- Auto-triggered vs Worker-triggered: Auto covers alerts, schedules and service-account API or MCP calls. Worker covers Worker-started investigations. An investigation counts against one, never both.
- What if Traversal cannot read our limits? The investigation runs. A limit-read problem is never reported as a reached limit, and unmetered usage still appears in session history.

---

## 8. Slack

Source: [using-traversal__slack.md]. Related: [using-traversal__workers.md], [using-traversal__worker-features.md], [using-traversal__workers-console.md], [using-traversal__customization.md].

### 8.1 What engineers can do in Slack

- Start investigations from any channel or DM, manually (mention) or through auto-triggers.
- See investigations for incidents or alerts shared in their channels or DMs.
- Ask follow-ups in natural language to refine analysis.
- Work with Incident and Alert Workers.
- Mention `@Traversal` in any channel the app was added to, or DM the app directly.

### 8.2 Slash commands

| Command | Description |
|---|---|
| `/traversal help` | Documentation and instructions for Traversal in Slack |
| `/traversal register-trigger` | Create a message trigger or channel join trigger |
| `/traversal show-triggers` | View and delete all triggers for the organization |
| `/traversal show-channel-triggers` | View all triggers configured for the current channel |
| `/traversal worker start` | Start a Worker in the current channel |
| `/traversal worker stop` | Stop the Worker in the current channel |

### 8.3 Triggers

- **Message triggers**: fire when a message in a configured channel matches conditions (keyword, sender filter). Created with `/traversal register-trigger`. Inputs:
  - A **channel ID** to monitor. Find it by opening channel details in Slack; the ID is near the bottom.
  - **Conditions** (keyword matches, sender filters).
  - The **type of context** to pull in.
- **Channel join triggers**: fire when Traversal is added to a channel matching a pattern. Pattern can match the channel **name, topic, or description**. Example: name starts with `inci-`, or topic contains `alert`. If the condition holds when Traversal is added, Traversal runs an investigation automatically.
  - Context sources: channel topic; channel description; message content; message thread content.
- Managing: `/traversal show-triggers` (org-wide), `/traversal show-channel-triggers` (current channel).
- **Who can set up triggers**: only **organization admins** can register, view or delete triggers. Others see a "restricted" message.
- Trigger conditions are **case-sensitive**. FAQ: if triggers do not fire, check with `/traversal show-channel-triggers` that the trigger is enabled in the intended channel, and that message content matches exactly.

### 8.4 Workers in Slack

- `/traversal worker start` opens a form:
  - **Worker type**: **Incident** (default), **Alerts**, or **Custom**.
  - **Custom instructions**: optional for Incident and Alerts; required for Custom.
  - Click **Start Worker**. Confirmation is private; the Worker posts its arrival message in the channel, noting a Slack deployment.
- Refusals appear in the form. If the channel has a Worker, the form shows its type instead of the fields.
- Private channel: invite `@Traversal` first.
- `/traversal worker stop`: Worker signs off and names who stopped it. If none is running, Traversal says so privately.

### 8.5 DMs

- Open the Traversal app in Slack and send a message. No channel needed. Each message starts an investigation.

### 8.6 Investigation output in Slack

- Renders the report in Slack, including:
  - Citations with links to the observability sources.
  - Visuals, posted as images.
  - A link to open the investigation in the web app.
  - A **feedback** option so Traversal can learn over time.
  - A **memory proposal card** in the thread when Traversal wants to remember something. Approve or reject there, or in Knowledge Bank.

### 8.7 Follow-ups

- Tag `@Traversal` in the same thread as the report.
- Examples: `@Traversal what services were impacted?`; `@Traversal re-run this with the last 6 hours of data`.

### 8.8 Cross-channel context

- Traversal can read any channel it was added to. Can summarize across channels or in DMs.
- Examples:
  - `@Traversal please summarize the alerts in #alerts-prod and #alerts-staging over the last 24 hours`
  - `@Traversal summarize the alerts over the last 24 hours in this channel`
  - `@Traversal check #incidents-payments for related issues`
- Note: Traversal can only read channels it has been added to.

### 8.9 Access

- An investigation from Slack uses **the asker's** Traversal access. Results are posted where the investigation started, so everyone there can read them.
- **Read-only** members cannot start investigations from Slack.

### 8.10 Slack OAuth scopes (verbatim)

| Scope | Why it is needed (source) |
|---|---|
| `commands` | Enable the slash commands |
| `chat:write` | Post updates, summaries, investigation results |
| `app_mentions:read` | Respond to `@Traversal` mentions |
| `channels:read`, `groups:read`, `im:read`, `mpim:read` | Read basic channel and DM metadata |
| `channels:history`, `groups:history`, `im:history`, `mpim:history` | Read recent history when added to a channel or DM |
| `channels:join` | Auto-join configured incident channels so Traversal is available when one is created |
| `files:read`, `files:write` | Ingest logs and traces; upload images in reports |
| `links:read`, `links:write` | Detect and unfurl links |
| `pins:read`, `pins:write` | Pull context from pinned messages; pin milestones |
| `reactions:read` | Interpret emoji reactions on bot messages as feedback |
| `reactions:write` | React to messages, for example Alert Worker verdicts |
| `users:read`, `users:read.email` | Map Slack users to Traversal accounts |
| `incoming-webhook` | Post asynchronous alerts when no active WebSocket is available |

- The page says the write scopes "don't change anything in your other systems".
- Workers operate within these same Slack scopes [workers.md, FAQ "What can a Worker see?"].

### 8.11 Security and data handling (Slack)

- **Data usage**: Slack data is used only to deliver described features. "We do not use Slack data to train LLMs."
- **Transport and storage**: encrypted in transit; tokens stored securely; Slack signature verification enforced on every request.
- **Retention**: per the privacy policy (linked, not in folder). No retention period stated.
- Note: "Traversal uses generative AI and may produce inaccurate or incomplete outputs. Validate recommendations before acting."

### 8.12 Slack availability notes

- Visuals in Slack: images in Slack are available on SaaS only [understanding-results.md].
- Messaging Slack Workers from the web app: SaaS only [worker-features.md].
- Channel read-only mode blocks Workers [workers-console.md].

---

## 9. Microsoft Teams

Source: [using-traversal__microsoft-teams.md]. Related: [using-traversal__worker-features.md], [using-traversal__workers-console.md], [using-traversal__understanding-results.md].

### 9.1 What engineers can do in Teams

- Start investigations from any channel, group chat or direct chat by mentioning `@Traversal`, or through triggers.
- Receive investigation reports **in the thread** where the investigation started.
- Ask follow-up questions.
- Work with Incident and Alert Workers.

### 9.2 Starting an investigation

- Mention `@Traversal` with what you're seeing, plus context such as symptoms, services and timeframe.
- Example from source: `@Traversal checkout latency spiked around 14:05 UTC. What happened?`
- The report is posted back into the same thread.

### 9.3 Triggers

- `@Traversal register-trigger` opens a pop-up. The user chooses what Traversal responds to:
  - **A new channel is created**
  - **A new meeting is created**
  - **A message is posted**

**Message triggers**
- Fire when a message in a configured channel matches conditions. Inputs: the **channel**, **conditions** (keyword, sender), and the **type of context**.

**Channel join triggers**
- Fire when someone creates a channel in a team where Traversal is installed, and the channel matches a pattern. Pattern matches the channel **name or description** (no topic option in this page, unlike Slack).
- Example: name starts with `inci-`.
- On a match, Traversal deploys a **Worker** into the new channel. The user chooses the **Worker type** and can add instructions.

**Meeting triggers**
- Fire when a new meeting's **Meeting name** matches a pattern.
- Under **What should Traversal do in the meeting?**, choose **Deploy a worker** or **Just join, so attendees can @mention Traversal**.
- Auto-join of new meetings requires a **Microsoft 365 admin** to grant application permissions. Until then, the option reads **Traversal is added to a meeting**, and the trigger applies only when someone adds Traversal to a matching meeting.

**Managing**
- `@Traversal show-triggers` (org-wide, delete), `@Traversal show-channel-triggers` (current channel).
- Note: the Slack page says only org admins can register, view or delete triggers. The Teams page does not say the same. **Unclear** whether the same admin restriction applies in Teams.

### 9.4 Workers in Teams

- `@Traversal worker-start` in the channel, group chat or meeting chat.
- Teams cannot open a form straight from a typed command. Traversal sends a **private card**, which may arrive in the user's direct chat with Traversal.
  1. Click **Open Worker form**.
  2. Choose **Incident** (default), **Alerts** or **Custom**.
  3. Add custom instructions: optional for Incident and Alerts; required for Custom.
  4. Click **Start Worker**. The form closes with a private confirmation. The Worker posts its arrival message, noting a Teams deployment.
- If a field is invalid, the form closes and says why. **Teams cannot redisplay the form with entries**; run `@Traversal worker-start` again.
- If the conversation already has a Worker, Traversal sends its type instead of the card.
- Private channel: add `@Traversal` first.
- Stop: `@Traversal worker-stop`. The Worker signs off and names who stopped it. If none is running, a private note.

### 9.5 Output and follow-ups

- Report includes citations with links, visuals as images, and a link to the Traversal UI.
- **Note**: the Teams output list does **not** include the feedback option and memory proposal card listed for Slack. **Unclear** whether those exist in Teams.
- Follow-ups: mention `@Traversal` in the same thread (`@Traversal what services were impacted?`, `@Traversal re-run this with the last 6 hours of data`).

### 9.6 Group chats and direct chats

- Add the Traversal app to a group chat or open a direct chat, then mention `@Traversal`.
- In a **group or meeting chat**, the whole chat is one conversation, so each mention follows up on earlier ones.
- In a **direct chat**, each message starts a new investigation.

### 9.7 Access

- Investigations use the asker's Traversal access. Results post where the investigation started.
- Read-only members cannot start investigations from Teams.

### 9.8 Permissions

- Least-privilege principle. The bot runs as a registered Microsoft app that a Teams admin uploads to the org catalog.
- Two kinds of Microsoft Graph permissions:
  - **Resource-specific consent (RSC)**: applies only to the team, group chat or meeting Traversal is added to. Granted by whoever adds it there. Covers `@Traversal` investigations, triggers and Workers in those conversations.
  - **Application permissions**: tenant-wide and optional. An admin grants once to unlock org-wide features such as auto-joining new meetings and reading channels Traversal is not in.
- Full list: linked page "Microsoft Teams data privacy and security" (not in folder). Not reproduced here.

### 9.9 Security and data handling (Teams)

- Data used only to deliver described features. "We do not use Teams data to train LLMs."
- **Scoped engagement**: the organization decides where Traversal participates. It acts only on mentions, configured triggers, or Workers the team has enabled.
- Transport encrypted; credentials stored securely; inbound requests validated against Microsoft-signed tokens.
- Retention: per the privacy policy (not stated here).

### 9.10 Teams availability and visibility

- Private channels need package **1.6.0** or later (see section 3.7.8).
- Workers in group chats, meeting chats and private channels are visible only to chat members in hosted orgs. BYOC does not restrict these yet.
- Messaging Teams Workers from the web app: SaaS only.
- Images in Teams: SaaS only.

### 9.11 FAQ (source answers)

- Mentioning `@Traversal` but no response: if Traversal replies with a prompt to connect the workspace, an admin clicks **Connect to Traversal** to pair the org. If there is no response, the app may not be installed correctly. See the installation guide.
- Message triggers not firing: run `@Traversal show-channel-triggers`. Conditions are case-sensitive.

---

## 10. MCP (Model Context Protocol)

Source: [using-traversal__mcp.md]. Related: [using-traversal__investigations.md], [using-traversal__actions.md], [using-traversal__usage-limits.md], [using-traversal__knowledge-bank.md].

### 10.1 Overview

- Lets MCP-compatible clients (Claude Code, Cursor, Claude Desktop, and others) run investigations, ask follow-ups, read reports and citations, browse the Knowledge Bank, and catch up on and message Workers.
- Transport: **streamable-http**.
- Auth: sign in with a Traversal account, or use a key.
- **Endpoint**: `https://api.traversal.com/mcp`.
- Single-tenant SaaS or BYOC: use the organization's API URL with `/mcp/` appended (trailing slash shown in source). Note the trailing slash differs from the SaaS URL.
- Division of labour: "Your local agent handles what's local... Traversal investigates across your production stack."

### 10.2 Agent-to-agent mode

- Calls from an agent run at **`lightning`** depth by default. A first pass typically returns in **30 seconds to 2 minutes** [mcp.md, vendor-stated typical time].
- Pass `mode="default"` to `investigate` for default depth.
- The user describes the problem to their AI agent, which decides when to bring in Traversal.
- Two-way: Traversal hands back next steps the agent can run locally, such as "check `src/checkout/handler.go:142`" or "run `kubectl logs -n prod checkout-service-xyz`". The agent runs them and feeds the results back.

**Collaboration loop (verbatim steps)**
1. The agent calls `investigate` with the problem, what it can access locally, and how focused to be.
2. Traversal investigates and returns findings plus next steps.
3. The agent acts locally (reads file, runs command, queries a tool).
4. The agent calls `investigate` again, passing the first call's `session_id` as `follow_up_session_id`.
5. Repeat until resolved. Each call builds on the same context.

- Context the agent should pass: local access (codebase, `kubectl`, other tools); focus (tight on one service, or broad sweep); affected services and time window.

### 10.3 Authentication

**A. Sign in with a Traversal account (OAuth)**
- Add the server with the endpoint only, no `Authorization` header. Sign in via browser when the client asks.
- If sign-in is not enabled for the org, the client gets **403 Forbidden** after signing in. Use a key instead, or ask a representative to enable sign-in.

**B. Connect with a key**
- **MCP key**: Settings → MCP (`app.traversal.com/settings/mcp`). Click **Set up**, choose the client, name the key, click **Create**. Shown once, with config filled in. An MCP key works **only** with the MCP server, **not the REST API**.
- **API key**: Settings → API keys (`app.traversal.com/settings/api-keys`). Shown once.
- **Service-account key** for shared or unattended clients: an Org admin creates it under **Settings → Account management → Service accounts**. The client acts as the service account, which owns its investigations.
- Header: `Authorization: Bearer YOUR_API_KEY`.
- **Rotation**: create the replacement on the **same account** so it can continue existing investigations. Follow-ups require the identity that owns the session; a different account cannot take over those follow-ups.

### 10.4 Client setup

| Client | Sign-in setup | Key setup |
|---|---|---|
| Claude Code | `claude mcp add --transport http traversal https://api.traversal.com/mcp`; in Claude Code run `/mcp`, choose **traversal**, sign in | `claude mcp add --transport http traversal https://api.traversal.com/mcp --header "Authorization: Bearer YOUR_API_KEY"` |
| Claude (web/desktop) | Connectors Directory: **Plugins** → search **Traversal** → **Connect** → sign in. Older UI: **Customize → Connectors → +**. Team/Enterprise: an Owner adds it under **Organization settings → Connectors → Browse connectors → Add to your team**. Single-tenant/BYOC: add a custom connector with the org's MCP URL. | Claude Desktop JSON config under **Settings → Developer → Edit Config** (see below) |
| Codex | `codex mcp add traversal --url https://api.traversal.com/mcp`; re-login with `codex mcp login traversal` | `~/.codex/config.toml`: `[mcp_servers.traversal]` with `url`, and `[mcp_servers.traversal.http_headers]` `Authorization = "Bearer YOUR_API_KEY"`. Restart Codex. |
| Cursor | `.cursor/mcp.json` with `auth` block: `CLIENT_ID` `tpc_vvacDBQZqT3Lqk3Ldc9x7h` and scopes `openid, profile, email, offline_access`. **This CLIENT_ID works for SaaS only.** | `.cursor/mcp.json` with `headers.Authorization` |
| OpenCode | `opencode plugin add @traversal/opencode`, then `opencode mcp auth traversal`. Requires OpenCode 2. Plugin adds the MCP server and skills. Single-tenant/BYOC: see plugin guide on GitHub. Direct config also given (`opencode.json`, `mcp.servers.traversal`, `type: remote`). | Set `TRAVERSAL_API_KEY`. Without plugin: `opencode.json` with `oauth: false` and `Bearer {env:TRAVERSAL_API_KEY}`. On OpenCode 1.x, put `traversal` directly under `mcp` not `mcp.servers`. |
| ChatGPT | Add custom MCP server with the URL; choose **OAuth**. Depends on plan; on Business only admins can add. | Other clients: "any client supporting streamable-http" |
| VS Code | Command Palette → **MCP: Add Server** → **HTTP** → enter URL → **Allow** → sign in | Other clients |

- Claude Desktop key config (verbatim structure): `mcpServers` → `Traversal` with `type: "http"`, `url`, and `headers.Authorization: "Bearer YOUR_API_KEY"`. Restart Claude Desktop after saving.
- Managed Claude Code environments: an admin must add `{ "serverUrl": "https://api.traversal.com/mcp" }` to `allowedMcpServers` if an allowlist exists. `managed-mcp.json` or `deniedMcpServers` can still block it.
- Other clients: any streamable-http client can connect (ChatGPT, Windsurf, VS Code, etc.) with the URL and `Authorization: Bearer` header.

### 10.5 Available tools

Tool availability: on SaaS. Single-tenant or BYOC: contact a representative. If the client lists different tools, reconnect the server.

**Investigations**

| Tool | Description |
|---|---|
| `investigate` | Start an investigation, or follow up on one of the caller's own by passing `session_id` as `follow_up_session_id`. Runs in `lightning` unless `mode` is `default`. Returns the report if it finishes within `wait_seconds`, otherwise returns the `session_id`. |
| `read_investigation` | Status, latest report, and an outline of earlier turns. Waits for the report while it runs. |
| `read_citation` | Evidence behind the citations in a report. |
| `list_investigations` | Investigations the caller started or opened in the web app, or those a Worker started. **Org admins signed in through OAuth** can list every investigation in the org. |
| `product_feedback` | Send feedback about the MCP experience to the Traversal team. |

- Tip: a single `investigate` call is a first pass. Follow up at least once.

**Knowledge**

| Tool | Description |
|---|---|
| `list_knowledge` | List the Knowledge Bank contents |
| `read_knowledge` | Read one item |

**Workers** (available only where Workers are enabled)

| Tool | Description |
|---|---|
| `list_workers` | List the org's Workers |
| `read_worker` | Mode, instructions, schedules, status, scratchpad |
| `read_worker_feed` | Activity feed |
| `send_to_worker` | Send a message. Shows in the Worker's feed in the web app, **not** in its Slack or Teams channel. |

- `send_to_worker` does not return the answer. The Worker reads the message on its next turn and decides whether and where to reply. Call `read_worker_feed` afterward.

**Parameters named in the source** (no full schemas in the folder): `session_id`, `follow_up_session_id`, `mode` (`lightning` | `default`), `wait_seconds`, and a `ui_url` returned by `investigate` and `read_investigation`.

### 10.6 MCP FAQ (source answers)

- Why is MCP faster than the web app? MCP calls default to `lightning`, which returns a first pass quickly. Follow up, or pass `mode="default"`, for more depth.
- Does Traversal run commands on my machine? No. It suggests next steps; the local agent decides whether to run them, using its own permissions.
- **401**: API key wrong or revoked. If regenerated, update the client config. If signed in, sign in again.
- **403 after signing in**: sign-in not enabled for the org. Use a key or ask a representative.
- Slow or timed out: a first pass usually returns within two minutes. If not ready within `wait_seconds`, `investigate` returns the `session_id`; the agent can wait with `read_investigation`. Try a narrower investigation first.
- Results in the web app: `investigate` and `read_investigation` return a `ui_url`.
- "Traversal's tools have changed": the client cached an old tool list. Reconnect the server.

### 10.7 MCP and write access

- MCP calls can change systems only through write-capable MCP tools or write-scoped connections [investigations.md, actions.md]. The MCP tool list in the source does not include any write tool for systems outside Traversal itself (write tools for Workers are `send_to_worker` only, which writes to Traversal's own feed).
- MCP-triggered investigations count as **Human-triggered** when made with a user's credentials, and **Auto-triggered** when made by a service account [usage-limits.md].

---


---

## 11. Contradictions, unclear points and gaps

### 11.1 Contradictions between pages

| # | Topic | Page A says | Page B says |
|---|---|---|---|
| C1 | Where an incident post-mortem is posted | Posted "in the channel" (proactive and manual) [post-mortems.md] | Worker posts "in a thread with a summary, 5 Whys..." [incident-workers.md] |
| C2 | Honeycomb support | Knowledge Bank lists Honeycomb as a logs and traces source [knowledge-bank.md] | Honeycomb is not in the integrations list [integrations.md] |
| C3 | Worker availability | Workers are described as GA; the launch link slug reads "traversal-workers-are-now-generally-available" [workers.md] | Alert Workers are public beta [alert-workers.md]. Custom Workers' status is not stated. |
| C4 | Worker type labels | Chat form and Slack/Teams use **Alerts** [worker-features.md, slack.md, microsoft-teams.md] | Web deploy form uses **Alert worker** [workers-console.md] |
| C5 | MCP endpoint, single-tenant or BYOC | SaaS endpoint is `https://api.traversal.com/mcp` [mcp.md] | Single-tenant or BYOC: organization API URL plus `/mcp/` (trailing slash) [mcp.md]. The trailing slash differs from the SaaS URL. |
| C6 | Channel-join trigger matching | Slack: name, **topic** or description [slack.md] | Teams: name or description only [microsoft-teams.md]. Not a contradiction, but the two platforms differ. |
| C7 | Admin-only trigger management | Slack: only org admins can register, view or delete triggers [slack.md] | Teams page: does not state the same restriction [microsoft-teams.md] |
| C8 | Auto-deploy scope | Auto-deploy covers public channels only [workers-console.md] | Teams channel-join triggers deploy a Worker on channel creation, in any team where Traversal is installed [microsoft-teams.md]. Whether the public-only rule applies to Teams is not stated. |
| C9 | Follow-up memories and feedback in Teams | Slack output includes a feedback option and a memory proposal card [slack.md] | Teams output list omits both [microsoft-teams.md] |
| C11 | Worker and Slack channel-instruction layers | Channel instructions apply to "every investigation in a Slack channel", including auto-triggered ones [customization.md] | Worker instructions are "the only layer that can shape when a Worker acts" [customization.md]. Whether channel instructions can affect a Worker's timing is not stated. |

### 11.2 Unclear points

- Whether **Custom Workers** are in beta. Only Alert Workers are labelled beta.
- Default values for per-member, per-service-account, group and Worker limits: not stated. Organization ceiling value: not stated. Credit cost per investigation type: not stated.
- Whether channel-level Slack instructions are honoured inside Worker decisions.
- Whether trigger management in Teams is admin-only (see C7).
- Whether Teams supports feedback and memory proposal cards (see C9).
- Default Worker limit values "for its type": not given.
- The model used for investigations, the models behind the Causal Search Engine, and any evals: **not in these pages**.
- Architecture of the Connector and data residency: linked pages only, not in this folder.
- Retention periods for Slack and Teams data: "see the privacy policy" (linked), no periods stated.
- The Sessions API (`thinking_mode`) and the investigation API: linked pages, not in this folder.
- MCP tool parameter schemas beyond the names listed in section 10.5.
- The `investigate` tool's `wait_seconds` default and the `mode` enum beyond `lightning` and `default`.
- How the proactive post-mortem is triggered by "consensus" (the detection logic is not described).
- Whether a Worker's **Stop proactive mode** is reversible by any member or only by Org member or higher: the source says that anyone in the channel can stop it, and that restart requires turning Proactive mode back on in Edit Worker (which requires Org member or higher, per the deploy rules). This is consistent but not explicit.

### 11.3 Deployment-variant gaps (SaaS, single-tenant SaaS, BYOC)

Features the source says are **SaaS only** or need a representative for other deployments:

| Feature | Note in source |
|---|---|
| Setup checklist on Investigations page | SaaS only [quickstart.md] |
| Visuals as images in Slack and Teams | SaaS only [understanding-results.md] |
| Messaging Slack or Teams Workers from the web app | SaaS only [worker-features.md, workers.md] |
| MCP tool list | SaaS; contact representative otherwise [mcp.md] |
| Private-channel Worker visibility restriction | Hosted orgs only; BYOC does not restrict yet [workers-console.md] |
| Usage limits | Enabled per org; contact representative if not shown [usage-limits.md] |

### 11.4 Vendor claims and illustrative figures (marked)

| Claim | Where | Type |
|---|---|---|
| "reducing investigation time from hours to minutes" | introduction.md | **Vendor claim** |
| "petabytes of data across siloed platforms" | introduction.md | **Vendor claim** |
| "learns autonomously through self-play and passive observation" | introduction.md | **Vendor claim** |
| First-pass MCP investigation "typically returns in 30 seconds to 2 minutes" | mcp.md | Stated typical time, not a guarantee |
| Worker Impact assumptions (4 h incident, 30% hands-on, 10% removed, 10 min per alert) | workers-console.md | Fixed estimate, same for every org |
| Disk alert "removes all 31 of its false fires" | alert-workers.md (video caption) | Illustrative example |
| Downtime averted: "the same 10%" applied to incident length | workers-console.md | Estimate |

### 11.5 Notable details for a rebuild (summary of hard values)

| Item | Value | Source |
|---|---|---|
| Worker custom instructions maximum length | 5,000 characters | worker-features.md, workers-console.md |
| Web Worker name maximum length | 80 characters | workers-console.md |
| Investigation action approval expiry | 1 hour | actions.md |
| Actions activity date range | up to 90 days | actions.md |
| Skill file size maximum | 10 MB per skill file (Markdown) | knowledge-bank.md |
| Schedule expiry, recurring more than once a day | 12 hours to 3 days after first run | worker-features.md |
| Worker limits | Daily (resets at start of each day); Cycle (resets at start of each month) | usage-limits.md |
| Limit resets timezone | The time zone configured for the limit | usage-limits.md |
| Usage alert thresholds | Percent or credits; at most one email per threshold per window | usage-limits.md |
| Confidence levels | High, Medium, Low | investigations.md |
| Alert verdicts | Address Now, Address Soon, Alert Needs Update | alert-workers.md |
| Worker status values | Urgent, Attention, Stable | workers-console.md |
| Investigation status values in Actions | Needs approval, Running, Executed, Failed, Blocked, Dismissed, Expired | actions.md |
| Worker deploy types | Incident (default), Alerts, Custom | worker-features.md, workers-console.md |
| Investigation depths | default, lightning (formerly deep and fast) | investigations.md |
| Accepted uploaded doc formats | Markdown, text, CSV, TSV, JSON, YAML, PDF | knowledge-bank.md |
| Private channel Teams app package minimum | 1.6.0 | workers-console.md |
| Teams permission to add for preapproved apps | `ChannelMember.Read.Group` | workers-console.md |
| Slack app scopes | 23 scope tokens in 13 rows, listed in section 8.10 | slack.md |
| Usage types | Human-triggered, Auto-triggered, Worker-triggered | usage-limits.md |

### 11.6 Coverage notes

- All 20 files in `/tmp/cinipal-research/groups/T1` were read in full.
- Not covered by these pages: pricing, credit cost per investigation, customer case studies, security certifications, model providers, evals, architecture internals beyond the named engines, and the changelog. These are either absent or linked to pages outside this folder.
- Each page has a linked search API and documentation index (`llms.txt`), which are meta-data for the docs site and are not product features.
