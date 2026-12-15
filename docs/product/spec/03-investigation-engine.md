# Investigation engine and agent architecture

Scope: how an AI SRE turns a trigger (alert, page, incident channel, chat question, schedule, API or MCP call) into an investigation: depth modes, hypothesis generation and parallel testing, verifiers, causal chains, evidence and citations, the report, confidence, steering, follow-up and stop, runtime internals, the world-model and causal engines, model choice and routing, own models, benchmarks, evals and accuracy claims.
Products covered: Resolve AI ("Resolve", also "ResolveAI") and Traversal ("Traversal"). Both are merged here; where they differ, both are kept and the difference is flagged.
Built from: 19 synthesized research files in `docs/product/research/` (resolve-01..09, traversal-01..10) plus targeted keyword hits across all of them (`/tmp/cinipal-research/SYNTH-hits-other.txt`). Vendor marketing claims are labelled **Vendor claim** everywhere. Nothing is filled in from general knowledge; "not stated" means the sources are silent.

Citation form: `(R: <research-file> §<section>)` for Resolve and `(T: <research-file> §<section>)` for Traversal. Where the citation is a blog or site page, the source page name from the research file is given after the section, for example `(R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)`.

Short forms used in Parts B and C: `R: NN` and `T: NN` mean the research file whose name starts with `resolve-NN` or `traversal-NN`. The map is: 01 core workflows; 02 governance, security and surfaces (MCP, REST); 03 satellite, infra and code integrations; 04 observability, paging and knowledge integrations; 05 site product (1); 06 site product (2); 07 blog (1); 08 blog (2); 09 blog (3), news and webinars; for Traversal, 01 using Traversal; 02 API and changelog; 03 architecture, setup and security; 04 integrations; 05 site product; 06 blog (1); 07 blog (2); 08 blog (3); 09 blog (4); 10 blog (5). Files are in `docs/product/research/`.

---

## Part A: Capability tree

### A1. Triggers and entry points

#### A1.1 Alert-triggered investigation (auto-investigation)

- **Alert filter levels.** Each team's alert filter has one of three levels: **Off** (ignore), **Investigate** (investigate each alert; the on-call engineer is still paged as usual), **Handle pages** (pages go to Resolve first; the engineer is paged only if Resolve escalates). (R: resolve-01-core-workflows.md §2.3)
- **Mode per filter.** The investigation mode is chosen per filter: Adaptive (default), Triage, or Always deep investigate for the Investigate level. Handle pages always runs a deep investigation with no mode choice. (R: resolve-01-core-workflows.md §2.3, §2.4)
- **Setup steps.** Team > Settings > On-call and Investigations > Alerts > Add filter; add a condition (example: severity is critical); the view shows matches (example: 41 in the last 24 h); Save. Runbooks are attached to matched alerts through the Knowledge Setup Guide. (R: resolve-01-core-workflows.md §2.2)
- **Slack or MS Teams trigger.** Connect App for Slack or App for MS Teams; add the alert channel under Slack channels; set the channel type to **Alert**. Any matching alert in that channel gets an automatic reply in the alert's thread. (R: resolve-01-core-workflows.md §2.7)
- **Volume example.** Guide example: 188 alerts in 24 h versus 39 investigations. (R: resolve-01-core-workflows.md §2.1)
- **Traversal equivalent.** Alert or escalation sources are auto-triggered for usage metering; Alert Workers in alert channels react to every alert. Traversal has no per-filter level setting in the sources; channel-level Worker deployment and channel-join triggers serve that role. (T: traversal-01-using-traversal.md §7.3, §3.5)

#### A1.2 Primary On-Call (paging, escalation decision)

- Resolve sits ahead of the on-call engineer on the team's escalation policy and is paged first. It starts a deep investigation and makes a **decision right away** (close the page or escalate), without waiting for the deep investigation to finish. (R: resolve-01-core-workflows.md §3.1)
- Decision outcomes: **Closed**, **Escalated**, **Would close**, **Would escalate** (trust-building). No decision means the policy timeout moves the page on. (R: resolve-01-core-workflows.md §3.6)
- The deep investigation "runs in full whichever way the decision goes" and its root cause is tracked as an Issue. (R: resolve-01-core-workflows.md §3.1)
- Escalation criteria are free text up to **40,000 characters**; each save creates a revision; History and Restore are available. (R: resolve-01-core-workflows.md §3.7)
- Safety: Resolve always escalates when it is unsure, cannot support a close with evidence (every close must cite evidence), a close fails in the paging tool, criteria changed during the investigation, or a credit limit is reached. (R: resolve-01-core-workflows.md §3.9)
- Escalation package: evidence, current assessment and proposed next step. (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)
- Paging tools supported: Datadog On-Call, incident.io, PagerDuty, Rootly, Splunk On-Call. (R: resolve-01-core-workflows.md §3.3)
- Traversal has no equivalent paging-decision product in the sources; its Worker "never touches alerting, paging, or routing on its own". (T: traversal-08-blog-3.md / blog__managing-production-incidents-in-slack.html.txt)

#### A1.3 Incident channels and Incident Workers

- **Resolve.** Add Resolve to incident channels; it captures context from what responders posted, then investigates in the background, posts findings with evidence links, keeps an **agent summary message** current (pinned in Slack), helps mitigate within tool permissions, and drives a postmortem. (R: resolve-01-core-workflows.md §4.1)
- **Resolve channel discovery.** (a) Auto-join webhook (public channels; "Create webhook"; token shown once; `POST` with `Authorization: Bearer <token>`, body `{"channelId": "<Slack channel ID>", "channelType": "incident"}`; HTTP 409 means the workspace declined `channels:join`). (b) Channel name pattern (`*` any characters, `?` one character): examples `inc-*`, `*-sev?`, `inc-*-sev-*`. Inviting @Resolve to a matching channel starts an investigation; private channels need a manual invite. (R: resolve-01-core-workflows.md §4.2, §4.6)
- **Resolve MS Teams models.** One model per organization: (1) group chat per incident (`@ResolveAI /incident`, or an incident-mode webhook with `channelId` or `chatUrl`); (2) channel per incident (name patterns like `incident-*`); (3) thread per incident (each new top-level post in a selected channel starts an investigation). (R: resolve-01-core-workflows.md §4.3)
- **Resolve acting settings (apply to all incident channels).** Always replies when mentioned; **Proactively share insights** (posts findings and answers follow-ups without a mention; off = only the agent summary plus replies when mentioned); **Catch up new participants** (Slack only); **Auto-pin agent summary message** (needs `pins:write`, Slack only). (R: resolve-01-core-workflows.md §4.2)
- **Resolve quiet period.** After 96 hours (4 days) with no new messages Resolve stops reading the channel and posts a **Resume channel updates** button; an @-mention resumes it and it catches up. (R: resolve-01-core-workflows.md §4.6, §13.4)
- **Traversal Incident Worker.** A proactive Worker that "joins the channel, investigates on its own, and produces a draft post-mortem". It joins when the incident is declared (or auto-deploys on a naming-convention match such as `inci-`, `sev-`, `incident-`). (T: traversal-01-using-traversal.md §3.2, §3.4.1, §3.4.6; T: traversal-09-blog-4.md §16.2)
- **Traversal Incident Worker arrival.** "The first round of investigation is often done by the time responders arrive." If the root cause is known on arrival it spends time on impact and verification. (T: traversal-01-using-traversal.md §3.4.1)
- **Traversal chat-side deployment.** `/traversal worker start` (Slack) or `@Traversal worker-start` (Teams); form fields Worker type (Incident default, Alerts, Custom) and instructions (optional for Incident/Alerts, required for Custom, up to 5,000 characters). One Worker per channel. Requires Org member role or higher. Direct messages not supported. (T: traversal-01-using-traversal.md §3.6.6, §8.4, §9.4)

#### A1.4 Alert Workers (alert channels)

- **Traversal Alert Worker** (public beta per the Workers GA post and alert-workers page; described in the SDLC launch post as "generally available since this summer" — see Part C). Investigates each alert, replies in that alert's thread, and reacts to the alert with its verdict. (T: traversal-01-using-traversal.md §3.5.1)
- **Verdicts.** Address Now (active user impact; on-call should act, route or escalate); Address Soon (real problem with no user impact yet, such as tech debt or resource pressure); Alert Needs Update (system healthy, alert at fault; names the tuning fix where data supports it). (T: traversal-01-using-traversal.md §3.5.2)
- **Verdict inputs.** Current telemetry, prior investigations, linked tickets, and what the team said in earlier threads. **Not** how often the alert fires. (T: traversal-01-using-traversal.md §3.5.2)
- **Dedupe and reuse.** Repeats of already-worked issues are linked to earlier work instead of re-investigated; duplicate monitor posts are answered once in full and duplicates linked. (T: traversal-01-using-traversal.md §3.5.2, §3.5.5)
- **Correction.** Replying `@Traversal` in the thread pushes back; the Worker re-investigates when the new context changes the picture. (T: traversal-01-using-traversal.md §3.5.5)
- **Steering.** Plain-English custom instructions (no regex or rules file), for example "Only escalate Sev1 and Sev2 alerts. Ignore staging unless it affects a customer test. Always run a fresh investigation for payments-api, and tag the payments on-call when an alert affects checkout." (T: traversal-01-using-traversal.md §3.5.4)
- **Alert Worker status (T).** Public beta; "Alert Workers replace the earlier Alert Intelligence feature." (T: traversal-01-using-traversal.md §3.2, §3.5)
- **Resolve Triage early access (R).** One blog says Triage mode is "currently in early access" (May 2026); a later July 2026 post describes Triage as a normal option. Current availability is not stated. (R: resolve-07-blog-1.md §Delegate on-call)

#### A1.5 Chat and on-demand investigation

- **Resolve.** Chat is the interface to everything; any question can be escalated to a deep investigation with **Deep Investigation** in the chat window or `/rca`. (R: resolve-01-core-workflows.md §5.2, §5.5)
- **Resolve surfaces.** Resolve UI sidebar or inside any investigation; Slack or MS Teams (@-mention in a connected channel or DM); AI assistant plugin or MCP `ask` tool. (R: resolve-01-core-workflows.md §5.3)
- **Traversal.** Natural-language question or pasted incident description in the Investigations input (web app), Slack @mention or DM, Teams @mention or direct chat, MCP `investigate`, or Sessions API. (T: traversal-01-using-traversal.md §2.1.1; §8.1; §9.1; §10.5)
- **Traversal Slack DM.** Each message in a DM starts an investigation; in a group or meeting chat, each mention follows up on earlier ones; in a Teams direct chat, each message starts a new investigation. (T: traversal-01-using-traversal.md §8.5, §9.6)
- **Traversal reference time.** The time control sets the reference time, starting at now; it looks mainly backwards from the time given. Use the moment symptoms were **first observed**. (T: traversal-01-using-traversal.md §1.1.3, §2.1.1, §2.4)

#### A1.6 Schedules, tasks and event watches

- **Resolve Tasks.** Three triggers: **Schedule** (interval or cron in the user's time zone), **Event** (watch a Slack or MS Teams channel for topics and wake on a matching message), **On demand** (one-off, now or at a due time). Vendor guidance: do not use tasks for root-cause analysis; use deep or auto-investigation. (R: resolve-01-core-workflows.md §6.1, §6.2)
- **Resolve task run destinations.** One destination per task: Slack channel or thread, DM, MS Teams conversation, or task page. Personal agents DM by default. (R: resolve-01-core-workflows.md §6.3)
- **Resolve task runs.** Metered as Chats unless the contract lists Tasks separately. (R: resolve-01-core-workflows.md §6.6)
- **Traversal Worker schedules.** Send a Worker back to a task at a set time or cadence, with full channel context. Created in plain English or in the Worker's schedules view. Views: one-time date/time, or recurring in hours or days. Examples: "Recheck the error rate in 15 minutes. Post only if recovery stalls." and "Every weekday at 9:00 AM America/New_York, post an on-call handoff". (T: traversal-01-using-traversal.md §3.4.3, §3.6.4)
- **Traversal schedule expiry.** A recurring schedule that runs more than once a day expires between 12 hours and 3 days after its first run, depending on frequency; daily, less frequent and one-time schedules do not expire; the Worker warns in the last few runs; any edit restarts the lifetime. (T: traversal-01-using-traversal.md §3.6.4)
- **Traversal usage guard on schedules.** A Worker "turns down a schedule its usage can't support, and suggests a lower frequency." (T: traversal-01-using-traversal.md §7.11)

#### A1.7 Programmatic triggers: MCP, REST API, Sessions API

- **Resolve MCP server (11 tools).** `ask` (new or existing chat or investigation; may start a billable chat); `start_investigation` (starts a new **billable** deep investigation from a problem description; takes `message` required and optional `canvasId`; returns transition message, canvas URL and canvas ID); `steer_investigation` (send a finding, hypothesis or directive); `get_investigation` (report, theories, alerts, mitigations, resolution timing); `list_investigations` (filter by team, run type, use case, label, time range); `get_chat`; `list_chats`; `list_alerts`; `read_file`; `upload_attachment`; `submit_feedback`. (R: resolve-02-governance-security-surfaces.md, MCP tools table)
- **Resolve live progress.** `ask`, `start_investigation` and `steer_investigation` may return a `stream_command` (self-contained `curl`) with a short-lived scoped watch token; the host agent runs it as a background process. (R: resolve-02-governance-security-surfaces.md, MCP "Live progress")
- **Resolve follow-up rule.** Follow-ups or steering of an investigation not started from the plugin or MCP require **joining it first**. (R: resolve-02-governance-security-surfaces.md, MCP "Usage and billing")
- **Resolve REST.** `GET /api/v1/investigations/:canvasId` returns status, `isComplete`, `reportFinishedAt`, `mttrMetrics`, `reports[]`. Mockup create: `POST /v1/investigations` with fields `Trigger`, `Title`, `Services`, `Context` (map), `Runbook`. (R: resolve-02-governance-security-surfaces.md; R: resolve-05-site-product-1.md §Primitive 2)
- **Traversal MCP.** `investigate` starts an investigation or follows up on the caller's own one via `follow_up_session_id`; runs at `lightning` unless `mode="default"`; returns the report if it finishes within `wait_seconds`, otherwise the `session_id`. Companion tools: `read_investigation` (waits for the report while running), `read_citation`, `list_investigations`, `product_feedback`. (T: traversal-01-using-traversal.md §10.5)
- **Traversal MCP collaboration loop.** Agent calls `investigate` with problem, local access and focus; Traversal returns findings plus next steps (for example "check `src/checkout/handler.go:142`"); the agent acts locally and calls again with `follow_up_session_id`. Traversal does not run commands on the user's machine. (T: traversal-01-using-traversal.md §10.2, §10.6)
- **Traversal Sessions API.** Create or follow up a session with optional `thinking_mode` (default `auto` in spec); idempotency key supported (example `pagerduty-incident-P12345`); session statuses `running`, `idle`, `follow_up_running`, `failed`, `cancelled` (a session a person stopped still accepts follow-ups). Endpoint details in the depth-mode section (A2.3). (T: traversal-02-api-and-changelog.md, Sessions API and ThinkingMode)

#### A1.8 Chat-platform trigger rules (Traversal)

- **Slack message triggers.** Fire when a message in a configured channel matches keyword or sender conditions; created with `/traversal register-trigger`; inputs are the channel ID, conditions and the type of context to pull in. Conditions are **case-sensitive**. (T: traversal-01-using-traversal.md §8.3)
- **Slack channel-join triggers.** Fire when Traversal is added to a channel matching a pattern on name, topic or description (for example name starts with `inci-`, or topic contains `alert`); if the condition holds at add time, an investigation runs. Context sources: channel topic, channel description, message content, thread content. (T: traversal-01-using-traversal.md §8.3)
- **Slack trigger administration.** Only organization admins can register, view or delete triggers; `/traversal show-triggers` (org-wide), `/traversal show-channel-triggers` (current channel). (T: traversal-01-using-traversal.md §8.2, §8.3)
- **Teams triggers.** `@Traversal register-trigger` offers: a new channel is created, a new meeting is created, or a message is posted. Channel-join triggers match channel name or description only (no topic). Meeting triggers match meeting name; the action is "Deploy a worker" or "Just join, so attendees can @mention Traversal"; auto-join of new meetings needs a Microsoft 365 admin to grant application permissions. (T: traversal-01-using-traversal.md §9.3)
- **Teams admin restriction.** Not stated on the Teams page (Slack says admin-only). (T: traversal-01-using-traversal.md §9.3; Part C)

#### A1.9 Traversal Worker types as triggers

- **Incident Worker.** Default experience; proactive; generally available (Workers GA post). (T: traversal-01-using-traversal.md §3.2)
- **Alert Worker.** Public beta. (T: traversal-01-using-traversal.md §3.2)
- **Custom Worker.** Mission in plain language at deploy time; examples: watch a rollout in a deployment channel; surface recurring problems behind customer reports in a support channel; keep a running picture of a project channel. Beta status not stated. (T: traversal-01-using-traversal.md §3.2)
- **Trigger for Workers.** Anomalies: "any sort of anomaly triggers (e.g., incidents, alerts)"; signals wake a dormant workflow. (T: traversal-09-blog-4.md §15.2, §1.4)
- **Auto-deploy (Traversal).** Admin only; matches channel-name prefix, suffix, contains or exact match, each with negation; public channels only; applies to matching channels open now and to future matches; does not reach back into old closed channels. (T: traversal-01-using-traversal.md §3.7.6)
- **Workspace scan.** Org admins; Traversal recommends Workers from operational activity and naming patterns; nothing deploys until approved. (T: traversal-01-using-traversal.md §3.7.2)
- **Workers in Teams.** Traversal sends a private card (may arrive in the user's direct chat with Traversal). Teams cannot redisplay the form with entries after an invalid field. (T: traversal-01-using-traversal.md §9.4)

---

### A2. Depth modes and triage

#### A2.1 Resolve: per-alert modes

| Mode | Behaviour (as documented) | Use for | Source |
|---|---|---|---|
| **Triage** | Follows the team's runbook if attached, or builds one on the fly to determine impact when none is attached. Summarises and pauses. Anyone can escalate to deep investigation at any time (Slack, MS Teams, UI). | High-volume, low and medium severity alerts | R: resolve-01-core-workflows.md §2.4 |
| **Adaptive** (default) | Weighs impact, runbook findings and past engagement with similar alerts. Decides how much effort to spend. "Resolve on every alert and let it decide how deep to go." | Default when unsure | R: resolve-01-core-workflows.md §2.4, §2.5 |
| **Always deep investigate** | Thorough multi-agent deep investigation exploring multiple theories in parallel. Can use write tools based on findings. Triage and Adaptive alerts can still be escalated to it. | Critical or P0 alerts, complex migrations | R: resolve-01-core-workflows.md §2.4 |

- Other investigation types (chat-driven, incident) follow their own flows and are not affected by the mode. (R: resolve-01-core-workflows.md §2.4)
- The blog names the same three modes as "Triage (known alert, execute an existing runbook, or infer impact without one); Investigation (deep root-cause analysis); Adaptive (Resolve weighs the alert and the team's past engagement with similar alerts and picks the effort level)". (R: resolve-07-blog-1.md §Delegate on-call; R: resolve-07-blog-1.md / blog__delegate-oncall-workload-to-agents.html.txt)
- **Adaptive: how it behaves.** The docs say Adaptive "runs Triage first, then decides whether to escalate" (FAQ); another FAQ entry says it "may skip Triage for alerts that appear consistently low-value"; billing and limits say it "starts every alert as a triage". (R: resolve-01-core-workflows.md §2.5; Part C)
- **Adaptive stop signals.** Stops for no-ops, known transient issues, alerts routinely ignored. Past-engagement signals: viewing the report in the Resolve UI; reacting, replying in-thread or @-mentioning Resolve on the alert; clicking buttons such as Continue Investigation; asking follow-up questions. The weighting is not stated. (R: resolve-01-core-workflows.md §2.5)
- **Shaping Adaptive.** Attach a runbook; put decision criteria in the runbook. Keywords "deep investigation", "RCA" or "/rca" in the runbook are named as directing action. To always go deep, set **Always deep investigate**. (R: resolve-01-core-workflows.md §2.5)
- **Triage behaviour.** Always stops after running the runbook. Click **Continue Investigation** on the Triage result to go deeper. Replying "go deeper" in the alert thread continues as a **chat**, not a deep investigation. Escalation works regardless of the configured mode. (R: resolve-01-core-workflows.md §2.6)
- **Triage customer impact.** Works best with a runbook naming SLOs, critical user journeys or dashboards; without one it makes a quick attempt. (R: resolve-01-core-workflows.md §2.6)
- **Triage decision outputs (blog).** Silence, group with a similar alert, route to a different team, or continue with an exploratory investigation; output includes impact assessment and blast radius; low-severity alerts dismissed (claim). (R: resolve-07-blog-1.md §Triage)
- **Triage-era separate budgets.** Triage and deep investigations use two independent budgets (see A5.5 and Part D). (R: resolve-01-core-workflows.md §2.6, §13.2)
- **Escalation reason in chat.** A chat question can escalate via `/rca`; applies to standalone chats only. (R: resolve-01-core-workflows.md §5.5)
- **Resolve Pro tiers (model tiers for investigations, see A7).** Default for incidents is Pro Fast; Pro for everyday work. (R: resolve-05-site-product-1.md §5.3 Pricing)

#### A2.2 Resolve: effort and "how much to think" controls (per the Labs posts)

- Resolve posts describe **effort** as a per-agent setting: the Sonnet 4.6 post says "Set `effort` explicitly. Sonnet 4.6 defaults to high effort. Start at medium." (R: resolve-07-blog-1.md §Claude Sonnet 4.6)
- **Adaptive thinking.** Model decides how much to reason: light on early evidence gathering, heavier when correlating timestamps, checking hypotheses and reasoning about causal chains between services. (R: resolve-07-blog-1.md §Claude Sonnet 4.6)
- **Max output tokens.** At least 16k, because thinking and output share the budget; Resolve defaults to 32k and lowers it for simpler subagent tasks. (R: resolve-07-blog-1.md §Claude Sonnet 4.6)
- **Prompt guidance.** Avoid "be thorough" or "think carefully" prompts on 4.6 models (they cause overthinking loops). Precise tool names and parameter descriptions drive tool choice. (R: resolve-07-blog-1.md §Claude Sonnet 4.6)
- **Reasoning depth finding (Resolve).** Opus 4.6 as a drop-in gave a 5-10% lift across Resolve benchmarks (vendor claim), with about 40% longer task completion, so prompts were retuned for latency targets. (R: resolve-07-blog-1.md §Claude Opus 4.6)
- **SRE-1 effort.** A frontier comparison model is run "at medium effort" or "xhigh effort". (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)

#### A2.3 Traversal: depth modes

| Mode | Documented behaviour | Source |
|---|---|---|
| `default` | A thorough root cause analysis. Adjusts how much it thinks to the scope of the question. Newer name for `deep`. | T: traversal-01-using-traversal.md §2.1.2; T: traversal-02-api-and-changelog.md, changelog 2026-11-11 [10] |
| `lightning` | A quick first pass. Suits Workers and agent-to-agent work over MCP. Newer name for `fast`. Returns results "in seconds" (blog). | T: traversal-01-using-traversal.md §2.1.2; T: traversal-09-blog-4.md §13.2 |
| `auto` | Spec default. Lets Traversal decide depth when the user does not choose. Deprecated name for `default` in the Sessions spec. | T: traversal-02-api-and-changelog.md, ThinkingMode enum; T: traversal-01-using-traversal.md §2.1.2 |
| `deep` | Deprecated name for `default`. | T: traversal-02-api-and-changelog.md |
| `fast` | Deprecated name for `lightning` ("quick exploratory pass"). | T: traversal-02-api-and-changelog.md |
| **Ultra** (blog launch) | "For the hardest problems." Vendor claim: 82% accuracy against 72% for the default mode and 9% for a coding agent running GPT-6 Astra (xhigh). Not in the API enum or the docs page. | T: traversal-09-blog-4.md §13.2 |

- **Web app labels.** Docs say pick **Default** or **Lightning** next to the send button. Mockups show a composer dropdown "Fast" or "Auto" and status strings "Traversing in Deep Mode...", "Traversed in Deep Mode for 3 minutes", "Traversing in Fast Mode...", "Traversed in Fast Mode for 6 seconds". Composer "Now Auto" appears in the web app. (T: traversal-01-using-traversal.md §2.1.2; T: traversal-05-site-product.md §2.6)
- **Organizations on Auto/Fast/Deep labels.** For those orgs, the Sessions API accepts only `auto`, `deep` and `fast`; sending `default` or `lightning` returns `400`; omitted `thinking_mode` runs as `auto` (a deep investigation). (T: traversal-02-api-and-changelog.md, ThinkingMode notes)
- **Mapping summary.** `auto` and `deep` run as `default`; `fast` runs as `lightning`. Response header `X-Traversal-Thinking-Mode` shows request and resolution, for example `requested=deep; resolved=default; deprecated=true`; `deprecated=true` appears only for deprecated names. (T: traversal-02-api-and-changelog.md, ThinkingMode notes)
- **Choosing depth on the Sessions API.** `thinking_mode` on session creation and on follow-ups; `deep` forces thorough root-cause analysis; `fast` is a quick exploratory pass; default `auto` lets Traversal decide (changelog entry [53], dated 2026-07-20). (T: traversal-02-api-and-changelog.md, changelog [53])
- **MCP depth.** Calls use `lightning` unless the agent passes `mode="default"`. Typical first pass: **30 seconds to 2 minutes** (vendor-stated). Tip: a single `investigate` call is a first pass; follow up at least once. (T: traversal-01-using-traversal.md §2.1.2, §10.2, §10.5)
- **Workers choose depth.** A Worker "picks depth and effort per question, from a fast first pass to a full investigation"; Workers can select the mode automatically, balancing accuracy, runtime and efficiency; user mode selection by Workers is not described. (T: traversal-07-blog-2.md §Lightning Mode / Worker as liaison; T: traversal-09-blog-4.md §13.2)
- **Lightning principles (blog).** (1) output written for an agent, not a human reader; (2) asymmetric context: Traversal sees production, the client sees code and terminal, so the response names what the client can do and suggests next directions; (3) the client drives: follows a direction, asks for more depth, or concludes the investigation is deep enough. (T: traversal-07-blog-2.md §Lightning Mode)
- **Lightning vs coding agent (vendor claim).** About 40% more accurate at less than half the cost of a coding agent running "GPT-6.1 Sol (low)" on the same tools. (T: traversal-09-blog-4.md §13.2)
- **Lightning history.** Lightning mode introduced 2026-06-01 as "a fast investigation path for the rapid back-and-forth of agent-to-agent work over MCP"; "Fast" renamed to "lightning" and "deep" to "default" on 2026-11-11. (T: traversal-02-api-and-changelog.md, changelog [75] and [10])
- **Depth and metering.** Depth does not change usage type; investigation source sets usage type (human, auto, Worker). (T: traversal-01-using-traversal.md §7.3)

#### A2.4 Escalating depth and triage-to-deep

- **Resolve.** Triage → deep via **Continue Investigation**; chat thread reply does not escalate; `/rca` or **Deep Investigation** in chat escalates a chat. (R: resolve-01-core-workflows.md §2.6, §5.5)
- **Traversal.** A follow-up can ask for more detail or "run a new investigation on the database connection pool during this window"; changing the analysis time window needs a **new** investigation; follow-ups are not metered again. (T: traversal-01-using-traversal.md §1.1.3, §2.5.4, §7.3)
- **Traversal Worker escalation.** Alert Worker verdict Address Now routes or escalates to on-call; a Worker can start an investigation under its own usage limits (see A5.5). (T: traversal-01-using-traversal.md §3.5.2, §7.8)

---

### A3. Investigation lifecycle, hypotheses, verification and report

#### A3.1 Investigation start, inputs and scope

- **Resolve inputs.** Telemetry, code, infrastructure, deploys, feature flags, team knowledge (Resolve.md, runbooks, dashboard guidance, docs, skills), alert and runbook, incident channel conversation and linked threads. Resolve reads every message, thread reply and edit in a channel, plus images such as dashboard screenshots; it reads linked conversations and other channels it is in when asked. (R: resolve-01-core-workflows.md §4.6; R: resolve-01-core-workflows.md §10.1)
- **Resolve knowledge priority.** Org and team knowledge are searched together; team guidance is prioritised when it is a closer match. Alerts owned by several teams fetch knowledge from all owning teams. Runbooks linked to an alert rule are used in full; unlinked runbooks are retrieved by relevance. (R: resolve-01-core-workflows.md §10.1, §10.6)
- **Traversal inputs.** Metrics, events, logs, traces, code, deploys (per the Temporal post); tickets and channel context; Knowledge Bank runbooks, docs, memories and skills. Investigations can open a **scoped shell** against the customer's cluster. Traversal "delegates narrower lines of inquiry to sub-agents that report back". (T: traversal-09-blog-4.md §1.1; T: traversal-01-using-traversal.md §6.5)
- **Traversal Knowledge Bank use.** Used in investigations and Workers. Skills are used "when the situation calls for it"; new skills take effect on the next investigation. Investigations already running keep the version they started with. (T: traversal-01-using-traversal.md §6.2, §6.9)
- **Traversal code access.** Read-only code by default; may check out an allowed repository into an **ephemeral sandbox** for wider code search; **writes rejected by default**. (T: traversal-03-architecture-setup-security.md, responsible-use__data-privacy)
- **Resolve context work.** Decide what to retrieve, compress and leave out of the model's context against a changing production system; avoid context saturation on long incidents. (R: resolve-07-blog-1.md §6 Pillars)
- **Resolve context moat.** "Context quality, not raw API access, is the moat for systems of record" (Resolve blog on Davos insights). (R: resolve-07-blog-1.md §5 Insights from Davos)
- **Traversal context work.** Traversal argues the model should decide what to investigate, with runtime sub-agents returning "a tight result" to a fresh context window. (T: traversal-06-blog-1.md §11)

#### A3.2 Multi-agent team, roles and orchestration

**Resolve**

- **2024 architecture (fixed DAG).** Fixed stages, each a narrow prompt: classify the alert, gather evidence from logs and metrics, generate a query, extract insights, rank hypotheses. JSON repair ran between stages. Failure: tail incidents outside the scripted path produced complete-looking reports that missed the cause. (R: resolve-07-blog-1.md §Failures blog; R: resolve-08-blog-2.md / blog__introducing-AI-for-prod.html.txt)
- **Mid-2025 architecture (single primary agent).** One agent receives the alert, consults the knowledge graph (services, dependencies, deployments, runbooks), chooses data sources and order; task-specific subagents handle bounded tasks. Failure modes: context saturation in long multi-service incidents; single-process confirmation (one hypothesis confirmed by the reasoning that produced it); organizational learning gaps. (R: resolve-07-blog-1.md §Failures blog)
- **May-2026 architecture (multi-agent).** Investigators (pursue specific hypotheses in parallel, each with only its relevant evidence); Verifiers (adversarial checks that the evidence supports each claim; the post calls this the main driver of the accuracy gain); Communicators (stakeholder updates while the investigation runs); a shared evidence layer that outlives a session. (R: resolve-07-blog-1.md §Failures blog)
- **Planner wording (2024 launch post).** "Creates a plan that spans multiple systems and teams. It spawns agents that pursue several hypotheses in parallel." It rules hypotheses in or out as evidence arrives and converges "until it reaches the root cause, meeting the planner's bar for causality, citation grounding, evidence, and more." (R: resolve-08-blog-2.md / blog__introducing-AI-for-prod.html.txt)
- **Role names in the product pages.** "Lead, Triager, Investigator, Verifier, Mitigator, +2 more." (R: resolve-05-site-product-1.md / product__incidents.html.txt, §Agent roles)
- **Lead framing.** "A lead frames the investigation; specialized agents pursue competing hypotheses in parallel; a verifier checks each finding against production evidence" (6 Pillars post). A 2025 description names a central planner over metrics, log, infra, code and knowledge agents. Resolve's roles are named inconsistently across posts (Part C). (R: resolve-07-blog-1.md §6 Pillars; R: resolve-07-blog-1.md §aws-reInvent-2025)
- **Coordinated team (customer-described, 2026).** Agents pursue independent threads across logs, metrics, traces and code at once; a verification agent re-runs the same queries to reproduce the team's conclusions before standing behind them; a workbench for co-working and steering. (R: resolve-05-site-product-1.md §6.3, customer Gametime)
- **Background agents.** Always-on: "first responders for every on-call alert, typically triaging within five minutes". (R: resolve-09-blog-3-news-webinars.md / news__always-on-agents-investigation-architecture.html.txt)
- **Agent Teams.** Named as the topic of the 2x-accuracy session ("How Resolve's Agent Teams hit 2x root cause accuracy"). (R: resolve-09-blog-3-news-webinars.md, events)
- **Resolve harness.** "Resolve's harness adds the organization's context, safe read-only access to live systems, and an agent team that keeps users informed." (R: resolve-05-site-product-1.md / labs__agentic-system.html.txt)
- **Orchestration over time.** Orchestration changes with each frontier release; "orchestration frameworks that coordinate multiple agents across fragmented evidence in real time" is a Labs focus. (R: resolve-07-blog-1.md §Agents to run and fix; R: resolve-08-blog-2.md / blog__introducing-resolve-ai-labs.html.txt)

**Traversal**

- **Agent loop.** The core loop lives in a Temporal workflow; the loop "executes none of the work itself". It decides the next step: one model call, three tool calls, a delegated question, or a conclusion; each decision is dispatched outward as an activity or child workflow. (T: traversal-09-blog-4.md §1.3)
- **Sub-agents.** Delegated work is a **child workflow** with its own ID, budget and cancellation. Sub-agents and background analysis are addressable. The parent collects child results at its next decision point and does not block. Analysis dispatched in the same turn runs in parallel. (T: traversal-09-blog-4.md §1.3, §1.5)
- **Harness design principles (vendor-authored; not stated as the exact production implementation).** General-purpose sub-agents spawned at runtime with a fresh context window, returning "a tight result"; tool search over a large catalog; skills loaded on demand; no hand-built router, separate summarizer or fixed sequence ("DB specialist, then metrics, then logs, then summarize, then write"). (T: traversal-06-blog-1.md §11)
- **Internal harness.** "Unusual"; the research team updates it continuously; "a general-purpose harness would put a ceiling on that work." Existing agent harnesses were considered and rejected. (T: traversal-09-blog-4.md §1.3)
- **Autonomy ladder (Traversal).** Summarization (assist) → investigation within a single domain → reasoning across the full environment with remediation "within policy". Low-risk well-understood incidents are remediated "within explicit, pre-authorized boundaries"; higher-risk actions go to a human. (T: traversal-06-blog-1.md §6)

#### A3.3 Hypothesis generation and parallel testing

**Resolve**

- **Massively parallel reasoning.** "Massively parallel reasoning runs each hypothesis against metrics, logs, traces, deploys, and code. Each one is confirmed, ruled out, or traced downstream." (R: resolve-05-site-product-1.md / product__incidents.html.txt)
- "Investigators chase hypotheses at once, each on the model that fits its job." (R: resolve-06-site-product-2.md / product__overview.html.txt)
- Hypotheses are "explored, converged on, and ruled out" and shown as **Theories** in the investigation UI. (R: resolve-01-core-workflows.md §2.8)
- Hypothesis tests are visible: "Hypotheses run at once, and a verifier checks each one against production before it acts." (R: resolve-06-site-product-2.md / product__on-call.html.txt)
- Resolve's stated tests include specific hypotheses such as "Was it an OOMKilled error due to CPU or memory limits?" (R: resolve-08-blog-2.md / blog__introducing-AI-for-prod.html.txt, automated investigation list)
- Parallel work count is not published by Resolve. Claims: "Massively parallel" with no number.

**Traversal**

- **Hypothesis counts (vendor claims, differ by page).** "Over 1,000 hypotheses are evaluated at once" (architecture post); "1K+ hypotheses in parallel" (site); "thousands of hypotheses in parallel" (several posts); "roughly 10,000 analytical tests in the time a standard API-driven approach manages 100" (CSE and PWM launch posts); "roughly 10,000 parallel tests" (BYOC post); "10,000+ hypotheses in parallel" (debugging post); "roughly 1,000 parallel tests across 10+ dependency hops" (one post); "roughly 10,000 parallel analytical queries in the time an older approach gets through a few hundred" (MCP post). These are not reconciled (Part C). (T: traversal-05-site-product.md §2.2; T: traversal-06-blog-1.md §Engine parallel counts; T: traversal-08-blog-3.md; T: traversal-07-blog-2.md)
- **Hypothesis testing method.** Each hypothesis is tested against "your system's actual dependency structure, timing constraints, and propagation patterns"; explanations that violate timing, dependencies or behavioural baselines are eliminated early; "many explanations tested in parallel against topology and timing; discard those that contradict the system". (T: traversal-08-blog-3.md §CSE; T: traversal-10-blog-5.md §CSE; T: traversal-07-blog-2.md §ORCA/causal table)
- **Coverage argument.** A complex incident may have "hundreds or thousands of plausible explanations"; sequential tools "evaluate them one at a time". (T: traversal-08-blog-3.md §CSE)
- **Sequential narrowing.** Time filtering with proprietary causal anomaly detection algorithms; field filtering that selects fields as the investigation evolves ("over 3x" faster, vendor claim, no benchmark given). (T: traversal-07-blog-2.md §Access ceiling / scale)
- **Access ceiling argument.** Observability APIs were built for one-view-at-a-time human queries, so an agent tests a narrow slice of hypotheses before cost and latency stop it. (T: traversal-07-blog-2.md §ORCA/causal)
- **Ruled-out table (mockup).** Columns "Hypothesis" and "Result"; examples: a deploy to orders-api or checkout-svc in the prior 12 hours (none, ruled out); orders-db pool exhaustion (34% of max, flat latency); credential rotation at 14:12 UTC (keys belong to the analytics cluster). (T: traversal-05-site-product.md §3, investigation mockup)
- **Hypothesis source tags (mockup).** Each tested hypothesis tagged with a source: Deploys, Metric, Logs, Trace; the step label "Using Production World Model". (T: traversal-05-site-product.md §3 mockup)

#### A3.4 Verifiers and disconfirmation

**Resolve**

- **Verifier role.** "A verifier that checks every hypothesis against production evidence before anything is reported." (R: resolve-05-site-product-1.md / marketplaces__amazon-cloudwatch-omni.html.txt)
- "Verifiers: adversarial checks that the evidence supports each claim; the post calls this the main driver of the accuracy gain." (R: resolve-07-blog-1.md §Failures blog)
- Verifier outcome: a conclusion that fails verification is discarded (Omni page). (R: resolve-07-blog-1.md §Omni)
- "Disconfirming checks": "an independent agent spends queries trying to kill the hypothesis before the system commits"; the system "holds its ground under pushback." (R: resolve-08-blog-2.md / blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt; described as the expected standard, not documented Resolve internals)
- Verification of recovery after action: confirm alerts stopped and the deploy landed on the right commit; watch period after action. (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt; R: resolve-09-blog-3-news-webinars.md)
- Verifier models: Resolve's Labs is building "verifier models for evaluating the quality of open-ended investigations" and "verifier models for open-ended RCA conclusions". (R: resolve-08-blog-2.md / blog__introducing-resolve-ai-labs.html.txt; R: resolve-07-blog-1.md §Failures)

**Traversal**

- No named verifier agent appears in the sources. The equivalent behaviours are described as: hypothesis elimination against topology, timing and baselines; "independently verified" evidence is not described as a separate role. Recovery verification is "against live signals, not just 'a fix shipped'" (Incident Worker). (T: traversal-01-using-traversal.md §3.4.1; T: traversal-08-blog-3.md §CSE)
- Traversal's post-incident self-assessment: "what it got right, where it was slow or wrong"; a "candid self-evaluation of how Traversal performed"; reconciles its initial analysis with the team's final root cause. (T: traversal-01-using-traversal.md §2.5.2–2.5.3; T: traversal-06-blog-1.md §Workers)
- Scoring ("grading") of Traversal output is done by blind engineer review in evaluation, not by a product verifier. (T: traversal-07-blog-2.md §Evaluation method)

#### A3.5 Causal chain and causal reasoning

**Resolve**

- Output is "a cited causal chain, explaining all steps from the root cause to what triggered the alert" (SRE-1). Each link tied to evidence. (R: resolve-05-site-product-1.md / labs__sre-1.html.txt; R: resolve-08-blog-2.md, Evaluate section)
- "Causal chain: processing delay causes missed poll() calls within the 45-second session timeout; consumer group ejections; rebalance cascades" (example output for a Kafka case). (R: resolve-06-site-product-2.md, prompt-library Kafka consumer lag)
- Causal-chain pass threshold: a run passes when a judged score for the causal chain is at least **0.8** against a reference chain. (R: resolve-05-site-product-1.md §5.3 / pricing.html.txt; labs__sre-1.html.txt)
- Output structure of prompt-library incident reports: Root Cause Analysis, Causal Timeline, Impact Assessment, sometimes "Recommended resolution path" (three named; "four critical components" stated). (R: resolve-06-site-product-2.md §Structured incident reports)
- Resolve says frontier models are weak at multi-hop causal reasoning, for example a change in one service causing latency three hops away. (R: resolve-07-blog-1.md §Failures blog)

**Traversal**

- Causal reasoning = "determines whether one alert caused another, whether alerts share a cause, or whether they are independent" (Alert Intelligence). (T: traversal-06-blog-1.md §Alert Intelligence)
- CSE "reasons across 10+ dependency hops, from applications to services to infrastructure to networking" and returns "one causally consistent, evidence-backed root cause, with the evidence chain that supports it and a remediation path". Hop depth also "10, 15, or 20+" and "5, 10, or 15" in other posts. (T: traversal-06-blog-1.md §Causal Search Engine; T: traversal-10-blog-5.md §CSE)
- "Traversal does not return 'correlation masquerading as causation'. It distinguishes cause from symptom." (T: traversal-07-blog-2.md §CSE)
- Multi-hop example: "a change in one service causing latency three hops away" is the frontier-model gap Resolve cites; Traversal's example: a connection-limit change caused downstream API and payment failures; fix is to review and revert it, then confirm recovery. (T: traversal-06-blog-1.md §Alert routing; R: resolve-07-blog-1.md)
- Output shape: "a ranked causal chain: this change, propagating through these services, produced that failure". (T: traversal-10-blog-5.md §RCA at enterprise scale)
- Autonomous causal investigation level L4 ("autonomous causal investigation across the full production environment; humans control critical decisions"). (T: traversal-09-blog-4.md §6)
- Causal chain is shown with a timeline and an evidence chain (examples under A3.8).

#### A3.6 Evidence, citations and source links

**Resolve**

- Findings carry **citations**: hover a claim to see the citation; open it in a new tab to see the underlying metrics or logs. (R: resolve-01-core-workflows.md §2.8)
- Evidence trail: every query and data point used is kept. (R: resolve-01-core-workflows.md §2.8)
- Code analysis output: file citations and line numbers on every finding. (R: resolve-06-site-product-2.md, code-resiliency prompt)
- **Workbench**: "Evidence is embedded in the report; users can pull and edit source queries and run actions." (R: resolve-07-blog-1.md §Agents to run and fix)
- Output is interrogable: follow-ups or requests for underlying IDs behind an aggregated finding. (R: resolve-07-blog-1.md §Failures blog)
- Each query shows its evidence. "Evidence shown for each query." (R: resolve-05-site-product-1.md / labs__sre-1.html.txt)
- Evidence requirement for a close: every Primary On-call close must cite evidence; an unconfirmed close becomes an escalation. (R: resolve-01-core-workflows.md §3.9)
- Resolve's "evidence" is also the Primary On-call decision evidence: observations each with a citation; timing. (R: resolve-01-core-workflows.md §3.6)

**Traversal**

- Evidence citations: clickable citations for metrics anomalies, log lines, deployments, code diffs and topology relationships. (T: traversal-01-using-traversal.md §2.1.4)
- Evidence kinds: metrics anomalies, log lines, error-rate spikes, deployment events, code diffs, upstream and downstream failures, topology relationships, pull requests. (T: traversal-01-using-traversal.md §2.2.2)
- In the investigation view: hover to preview inline; click to expand to a full detail view; follow the source link to the underlying data in the observability platform (for example Datadog or Elasticsearch). (T: traversal-01-using-traversal.md §2.2.2)
- Every Worker scratchpad item carries citations; highlight a line to ask about it in private chat. (T: traversal-01-using-traversal.md §3.6.1)
- Read citations: the `read_citation` MCP tool returns the evidence behind a report's citations. (T: traversal-01-using-traversal.md §10.5)
- Evidence to demand (Traversal's buyer guidance): supporting telemetry, changes involved, and hypotheses rejected. (T: traversal-07-blog-2.md §Evaluation advice)
- Traversal's stated rule: "Backs substantive conclusions with citations" (Worker). (T: traversal-01-using-traversal.md §3.4.2)

#### A3.7 Timeline, impact and blast radius

- **Resolve.** Report sections typically: What happened; Root cause; Key evidence; Recommendations; structure adapts. Causal Timeline and Impact Assessment appear in the structured incident report. (R: resolve-01-core-workflows.md §2.8; R: resolve-06-site-product-2.md)
- **Resolve blast radius.** Triage output includes impact assessment and blast radius. (R: resolve-07-blog-1.md §Triage)
- **Traversal.** Timeline shows when symptoms began, anomalies detected, deployments occurred, related alerts fired, dependent services began failing. (T: traversal-01-using-traversal.md §2.2.3)
- **Traversal impact estimation.** Scope and severity of the failure; "which services, users and regions are affected, kept current" (Incident Worker). (T: traversal-01-using-traversal.md §2.2.1, §3.4.1)
- **Traversal blast radius.** "What's the blast radius? Which other services are affected?" is a prompt-library example; blast radius is a visual kind (Topology map). (T: traversal-01-using-traversal.md §2.3, §2.2.4)

#### A3.8 Report and result structure

**Resolve report**

- Report on the right of the investigation: typically *What happened*, *Root cause*, *Key evidence*, *Recommendations*; structure adapts. (R: resolve-01-core-workflows.md §2.8)
- Report files exposed through the API: `/problem.md`, `/status_update.md`, theories; each with `versions[]` (`versionId`, `createdAt`, `content`). (R: resolve-02-governance-security-surfaces.md, get investigation details)
- Structured incident report (prompt-library): Root Cause Analysis, Causal Timeline, Impact Assessment; "Recommended resolution path" in some. (R: resolve-06-site-product-2.md §5)
- Resolve reports are "collaborative" and posted to the team's Slack or MS Teams alert channels. (R: resolve-01-core-workflows.md §2.4)
- Resolve agent summary message: sums up working theories and updates in place (pinned in Slack; MS Teams shows the headline and status only). (R: resolve-01-core-workflows.md §4.1, §4.3)
- Each report on the investigation page has a **⋯** menu with **Reinvestigate alert**. (R: resolve-01-core-workflows.md §2.8)
- Resolution timing (`mttrMetrics`): `firstHypothesis` (when the report first stated a candidate root cause), `convergedRca` (final root cause), `investigationEnd`; each with `at` and `elapsedSeconds` (excludes time waiting on a human); `measured` true when derived from report revision history. (R: resolve-02-governance-security-surfaces.md, mttrMetrics)

**Traversal report**

- Root-cause summary: summary statement with confidence level and supporting evidence. (T: traversal-01-using-traversal.md §2.1.4)
- RCA structure: Summary statement; Confidence level; Evidence citations; Relevant anomalies; Timeline context; Impact estimation. (T: traversal-01-using-traversal.md §2.2.1)
- Recommended next steps: diagnostic suggestions, remediation steps, runbook-style guidance, suggested team escalations. Recommendations are suggestions only. (T: traversal-01-using-traversal.md §2.1.4, §2.1.7)
- Full investigation report mockup sections: Symptoms Confirmed; Root Cause; Timeline; Customer-Facing Propagation; Hypotheses Investigated and Ruled Out; Blast Radius; Mitigation Strategy; Associated evidence; with a "High confidence" label. (T: traversal-05-site-product.md §3 mockup)
- Post-mortem (from an investigation or Worker): Summary (severity, duration, date, impact paragraph); Timeline; 5 Whys RCA; Traversal's initial analysis (where correct, off, or lacking visibility); Suggested alerts and tests. (T: traversal-01-using-traversal.md §2.5.3)
- Visuals inside reports (static): Health board; Trend card (worst moment called out); Comparison board; Timeline report; Topology map; Alert noise board. Green = good, orange = watch, red = act. Expandable in the web app; posted as images in Slack and Teams (SaaS only). (T: traversal-01-using-traversal.md §2.2.4)
- Traversal Teams output: report with citations, visuals as images, link to the UI; the Teams list does not include the feedback option or memory proposal card (listed for Slack). (T: traversal-01-using-traversal.md §9.5)
- Traversal Slack output: report with citations linked to observability sources, visuals as images, a link to open in the web app, a **feedback** option, and a memory proposal card. (T: traversal-01-using-traversal.md §8.6)
- Traversal Alert Worker output: reply in the alert thread with what was found and what is recommended; reaction carrying the verdict. (T: traversal-01-using-traversal.md §3.5.1)
- Traversal report-kind template reuse: "Traversal starts from a template when one fits, and designs from scratch when none does." (T: traversal-01-using-traversal.md §2.2.4)
- Resolve Apps: investigation output can be turned into a live page (dashboard or report) and published; data loads each time someone opens it. (R: resolve-01-core-workflows.md §8.1) — cross-reference to the apps spec area.

#### A3.9 Confidence

**Resolve**

- No Resolve-wide confidence level appears in the R1 pages. The product blog and the model-evaluation posts describe a "rank possible causes by confidence" capability and an example Slack output that "posts findings with confidence scores" (labelled illustrative). (R: resolve-08-blog-2.md / blog__how-to-evaluate-an-ai-sre.html.txt)
- The model evaluation criteria require **right confidence (calibration)**, for example "says 90% confident and is right 60% of the time" as a failure. (R: resolve-08-blog-2.md, Evals section)
- Resolve's pass criterion is a judged score of at least 0.8 on the causal chain; this is an evaluation threshold, not an end-user confidence label. (R: resolve-05-site-product-1.md §5.3)
- Resolve's stated principle: a confident wrong answer costs more than no answer, so accuracy and evidence come first. (R: resolve-07-blog-1.md §Limits)

**Traversal**

- Three levels, **High**, **Medium**, **Low**, shown on each root cause analysis and alert assessment; hover for an inline explanation. (T: traversal-01-using-traversal.md §2.1.5; T: traversal-01-using-traversal.md §2.2.1)
  - **High**: strong correlation patterns with consistent evidence across multiple signals.
  - **Medium**: theory is plausible and likely, but missing full visibility or traces.
  - **Low**: weak or partial signals; requires human confirmation.
- Confidence "reflects **data completeness**, not certainty". Low confidence often means missing logs or traces, or ambiguous symptoms. (T: traversal-01-using-traversal.md §2.1.5, understanding-results)
- Resolve's blog: low confidence "usually meant missing data, not reasoning errors" (AWS re:Invent 2025 recap). (R: resolve-07-blog-1.md §Lessons, blog__aws-reInvent-2025-recap.html.txt)
- Traversal's posts: "Where RCA is not found, Traversal narrows scope and identifies teams." (T: traversal-05-site-product.md §Fortune 100 customer story)
- **Traversal confidence-weighted scorecard** (buyer-evaluation table; not in-product): Bulls-Eye RCA 100% (High), Directional RCA 75% (Medium to high), Good Triage 50% (Low to medium), Partial Miss 25% (Uncertain to low), Misleading RCA 0% (Not relevant). "An answer earns full credit only when the AI is both correct and highly certain." (T: traversal-07-blog-2.md §19, blog__how-should-you-evaluate-an-ai-sre-product.html.txt; per-tier MTTR bands are Traversal's own estimates)
- Traversal's position: "An opaque confidence score doesn't meet that bar" for RCA explanation; the explanation must name scope, operational impact, evidence and remediation path, and say plainly when evidence is missing or contradictory. (T: traversal-06-blog-1.md §Alert routing)

#### A3.10 Recommended next steps, remediation and fix proposals

**Resolve**

- Resolve "can perform actions in integrations such as opening a pull request, governed by tool permissions". (R: resolve-01-core-workflows.md §2.8; tool-permission detail is outside this area)
- **Fix approval.** A proposal shows the action, the reason, risk level, duration and whether it can be reverted; it appears in the investigation canvas and the linked Slack thread. (R: resolve-07-blog-1.md §Delegate on-call)
- **Action targets.** AWS, GitHub, Temporal, LaunchDarkly and any connected MCP server. Examples: silence alerts, revert commits, open PRs, scale worker deployments, roll back a service to a build number, reset a Temporal workflow. Action policy depth is covered in the Actions spec area. (R: resolve-07-blog-1.md §Actions)
- **Remediation within approved scope.** "Carries context into remediation, including work delegated to coding agents, and confirms that the alerts the issue produced have stopped." (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)
- **Primary On-call remediation.** Within approved scope; fixes and verifies where policy permits (an evolution from the 2025 "remediation plans for human review and execution"). (R: resolve-08-blog-2.md §Autonomy in remediation)

**Traversal**

- Recommendations are suggestions. Changes happen only through write-scoped connections or write-capable MCP tools, and only if the organization's Actions policy allows (run, ask first, never). (T: traversal-01-using-traversal.md §2.1.7, §4.1–4.3)
- Approval request: Approve or Dismiss; expires after one hour; approved actions run "exactly as proposed"; anyone able to run investigations and use the connection can approve; service accounts cannot approve. (T: traversal-01-using-traversal.md §4.5)
- Code actions: Traversal can open a PR with a fix; off by default; needs PR opening enabled for the org and write access on GitHub or GitLab. (T: traversal-01-using-traversal.md §2.3)
- Worker proposals: an action proposed by a Worker tags the person who asked and posts the request in that thread. (T: traversal-01-using-traversal.md §4.5)
- Fix workflow (launch): Workers operate in GitHub and GitLab (open PRs; comment with production telemetry), update tickets in Linear, Jira, ServiceNow and PagerDuty; with Actions a Worker can write the code, deploy to staging and investigate to confirm before production. (T: traversal-09-blog-4.md §13.2)
- Deployment & Patch Workers: when a rollout goes wrong they (1) roll back the failed deployment, (2) identify the broken code and propose a fix, (3) verify recovery. Whether this is the default (versus human gate) is unresolved (Part C). (T: traversal-09-blog-4.md §13.2, §5 contradictions)
- Mitigation input: shows evidence behind a proposed action, including when it would make things worse; example: the Worker "stops a failover that would have extended the outage". (T: traversal-01-using-traversal.md §3.4.1)

#### A3.11 Visuals in investigations

- Traversal adds visuals when they help; users can ask for one. Visuals work in investigations, Workers, scratchpads and private chat. Static (no hover or click response). Six kinds listed in A3.8. (T: traversal-01-using-traversal.md §2.2.4)
- Resolve: dashboards and charts are generated in reports and apps; Resolve "interpret[s] Grafana dashboards" and reads dashboard images. Detail sits in the dashboards and apps areas. (R: resolve-08-blog-2.md / blog__the-role-of-logs-in-vibe-debugging.html.txt)
- Traversal chart prompts: "Chart p95 latency for the last day."; "Make a one-page report of this investigation." (T: traversal-01-using-traversal.md §2.3)

---

### A4. Follow-up, steering, stop and re-investigation

#### A4.1 Follow-up questions

- **Resolve.** Highlight text to ask a follow-up; @-mention a teammate to pull them in; reply in threads in Slack (no mention needed when Proactively share insights is on). (R: resolve-01-core-workflows.md §2.8, §4.2)
- **Resolve triage follow-up.** "Go deeper" in a Triage thread continues as chat; use Continue Investigation to escalate. (R: resolve-01-core-workflows.md §2.6)
- **Resolve MCP follow-up.** `ask` may continue an existing chat or start a new one depending on context; ask which chat you are in. (R: resolve-02-governance-security-surfaces.md, MCP usage)
- **Traversal.** Follow-ups in the web app or the Slack thread (`@Traversal` with more context). Examples: "Can you focus on the database layer specifically?"; "What happened in the 15 minutes before the spike?"; "What's the blast radius?" Teams: mention `@Traversal` in the same thread. (T: traversal-01-using-traversal.md §1.1.4, §2.3, §9.5)
- **Traversal follow-up scope.** Follow-ups drill into a symptom, slice the timeline to a narrower window, request more detail on a signal. A follow-up on another person's or a failed investigation runs in **your own copy**; click **Send in new session**. (T: traversal-01-using-traversal.md §2.1.6)
- **Traversal follow-ups are not metered again.** (T: traversal-01-using-traversal.md §7.3, §7.14)
- **Traversal follow-up vs new investigation.** Use a follow-up for more detail on an existing RCA, exploring evidence, validating or disproving a hypothesis. Start a new investigation when the incident time changes, when switching alert or service, or when new information reframes the problem. (T: traversal-01-using-traversal.md §2.1.6)
- **Traversal post-mortem follow-ups.** Rewrite a section; explain reasoning ("why do you think the DB was the bottleneck"); go deeper; draft follow-ups (for example convert suggested alerts into Jira tickets). (T: traversal-01-using-traversal.md §2.5.4)
- **Traversal Worker follow-up.** A Worker replies in threads; mention it or reply in a thread for a deeper investigation, clarification or update; late joiners read the scratchpad or use private chat. (T: traversal-01-using-traversal.md §3.4.2)

#### A4.2 Steering (new context mid-run)

**Resolve**

- **Steer control.** A **Steer** control on the left redirects an investigation. (R: resolve-01-core-workflows.md §2.8)
- **Steer via MCP.** `steer_investigation` sends a finding, hypothesis or directive into an active investigation; "steer with local context; run parallel threads in shared context" for joins. Steering of an investigation not started from plugin or MCP requires joining first. (R: resolve-02-governance-security-surfaces.md, MCP tools table and usage)
- **Steer from Slack.** A local finding (for example a suspicious query) can steer the investigation; Resolve "updates its working theories that it posts back to the incident channel". (R: resolve-08-blog-2.md / blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt)
- **Workbench steering.** Users trace which hypotheses agents pursue and the evidence behind each; run their own investigation in parallel; steer agents with new evidence. (R: resolve-07-blog-1.md §Agents to run and fix)
- **Steering in incident channels (Resolve).** "Stop chiming in" or "only reply when mentioned" stops proactive replies for that incident; "Stop posting updates" or "go quiet" replies only when mentioned; "You can chime in again" undoes either. Lasts for that incident. (R: resolve-01-core-workflows.md §4.5)
- **Steering in chat.** Resolve can take instructions such as "rolling back to the last deployment or restarting a pod" from chat. (R: resolve-08-blog-2.md / blog__product-deep-dive.html.txt)

**Traversal**

- **Two commands only.** Steering (new context) and stopping are the two commands that can be sent into a running investigation. Sent as Temporal Updates: "typed requests into a running workflow that return a result synchronously". The caller learns at once whether a command was accepted or whether the run was already stopping or writing its conclusion. (T: traversal-09-blog-4.md §1.5)
- **Three callers.** (1) A Traversal Worker steers an investigation when humans learn something new, forwarding it into the run in flight instead of starting a second run. (2) A person steers directly from the UI or Slack, against the session they are watching. (3) A parent agent steers its sub-agents; can narrow a sub-agent's question. (T: traversal-09-blog-4.md §1.5)
- **New context timing.** Additive; waits for the next step boundary, where state is written and nothing is in flight. "A matter of seconds." (T: traversal-09-blog-4.md §1.5)
- **Steering in the MCP loop.** An agent sends local findings back with `follow_up_session_id`. (T: traversal-01-using-traversal.md §10.2)
- **Worker message handling.** `send_to_worker` does not return the answer; the Worker reads the message on its next turn and decides whether and where to reply; the message appears in the Worker's feed, not in its Slack or Teams channel. (T: traversal-01-using-traversal.md §10.5)
- **Worker feed.** For Slack or Teams Workers, a message from the feed is not posted to the channel; the Worker replies in the feed; threads started in the channel are read-only in the feed. (T: traversal-01-using-traversal.md §3.6.2)
- **Worker instruction changes.** Custom instructions can be changed from Edit Worker; they apply to that Worker from now on; instructions on an auto-deploy rule apply to every future Worker the rule creates. (T: traversal-01-using-traversal.md §3.6.5)

#### A4.3 Stop and cancel

**Traversal**

- **Stop (run-level).** Stop does the following: 1) cancels in-flight work; 2) propagates cancellation to sub-agents (child-workflow cancellation); 3) releases the sandbox; 4) closes out the transcript so the session can be picked up later; 5) tells everyone watching that the run ended and why; 6) finalizes with the findings already established. "A stopped investigation hands back what it learned." (T: traversal-09-blog-4.md §1.5)
- **Parent stop.** A parent that stops takes its children with it, so no orphaned work writes into a shared sandbox. (T: traversal-09-blog-4.md §1.5)
- **Stopped sessions.** A session a person stopped still accepts follow-ups (status `cancelled`). (T: traversal-02-api-and-changelog.md, session statuses)
- **Worker stop.** `/traversal worker stop` or `@Traversal worker-stop`: halts new proactive work and **clears active schedules**; activity and scratchpad remain readable; the Worker signs off naming who stopped it. Anyone in the channel can stop it. Stopping does not remove `@Traversal` access; the Worker still answers questions. (T: traversal-01-using-traversal.md §3.6.6, §8.4)
- **Worker stop restart.** Restart by turning Proactive mode back on in Edit Worker, or with the worker-start form (opens with previous type and instructions; submitting restarts it and names who restarted). (T: traversal-01-using-traversal.md §3.6.6)
- **Worker stop button.** The arrival message carries a one-click **Stop proactive mode** (or remove) control. (T: traversal-01-using-traversal.md §3.6.6; T: traversal-05-site-product.md §Worker controls)
- **Traversal stop-at-limit.** Reaching a usage limit stops **new** investigations; running ones are not stopped mid-run. (T: traversal-01-using-traversal.md §7.10)

**Resolve**

- **Resolve per-run pause.** A run that hits its spend limit "pauses for a person to approve more". (R: resolve-05-site-product-1.md §5.3 pricing)
- **Resolve incident quiet controls.** Not an investigation stop; see A4.2.
- **Resolve stop-run control.** No explicit stop action for an investigation appears in the R1 or R2 pages or the MCP tool table (Part C).
- **Resolve Primary On-call stop.** Taking Resolve off the pager (filter back to Investigate or Off). (R: resolve-01-core-workflows.md §3.9)

#### A4.4 Re-investigate and new investigation

- **Resolve Reinvestigate.** **⋯** > **Reinvestigate alert** (default option) re-runs the same alert with updated knowledge. Thumbs up to lock a win. Whether it creates a new billable investigation is not stated. (R: resolve-01-core-workflows.md §2.8, §15, §17.2)
- **Resolve feedback loop.** Thumbs up or down on any investigation; Analytics > Feedback shows all thumbs up and down; "track this investigation through iterations". (R: resolve-01-core-workflows.md §2.8, §15)
- **Traversal new investigation.** A new investigation (not a follow-up) is required to change the analysis time window. (T: traversal-01-using-traversal.md §1.1.3, §2.1.6)
- **Traversal sessions for a channel.** One Worker per channel; a Worker can start investigations under its own limits. (T: traversal-01-using-traversal.md §3.6.6, §7.8)

#### A4.5 Feedback on investigations (engine input)

- **Resolve.** Thumbs up or down; a thumbs-down prompts for a description; Analytics > Feedback lists them. In Primary On-call: Right call / Wrong call buttons; "Was Resolve's response correct?" (Looks right / Needs work); "Should Resolve have paged a human?" (Yes / No); a criteria-change proposal flow (Approve / Adjust / Reject) in Slack. (R: resolve-01-core-workflows.md §2.8, §3.8)
- **Resolve feedback and learning.** Corrections by engineers "become reusable knowledge"; "the next person picking up the rotation inherits the correction"; "corrections persist as shared knowledge". (R: resolve-08-blog-2.md; R: resolve-06-site-product-2.md)
- **Traversal.** Feedback option on each Slack investigation; "A lightweight feedback loop on each investigation" (DigitalOcean case). Memories are proposed by Traversal and approved by a person. (T: traversal-01-using-traversal.md §8.6, §6.6; T: traversal-05-site-product.md §customers)
- **Traversal Memories.** Traversal drafts a memory mid-investigation and asks before keeping it; approve or reject in the web app or Slack thread; "A person approves or rejects every proposal; Traversal doesn't apply one itself." (T: traversal-01-using-traversal.md §6.6)
- **Traversal Knowledge Bank learning.** "Traversal can propose durable knowledge from a live investigation: a note on an existing entity, or a new file. Human review and approval come before it takes effect." (T: traversal-08-blog-3.md / blog__introducing-knowledge-bank-tm-2-0.html.txt)

---

### A5. Runtime internals

#### A5.1 Traversal: Temporal-based agent runtime (two steps)

**Context.** Investigations ran originally inside the API server, focused on accuracy. Motivation: move from research effort to "a platform serving customers under our own SLAs". Investigation runs are time-critical. Investigations make "dozens of model calls and run many rounds of analysis" and sometimes "open a scoped shell against the customer's cluster". (T: traversal-09-blog-4.md §1.1)

**Step one: investigations on Temporal workers.**

- Each investigation ran as a Temporal workflow that called one activity containing the whole agent loop until a root cause was found; returned a report. (T: traversal-09-blog-4.md §1.2)
- Benefits: orchestration, scheduling, isolation and automatic retry "without touching the agent"; investigations came off the API's critical path. (T: traversal-09-blog-4.md §1.2)
- Limits that drove step two: (a) granular retry: a late failure retried the whole activity from the top; (b) resumption: all state lived in one process, so a new attempt restarted from the beginning; (c) elastic concurrency: one worker slot per whole investigation ("the underlying unit was still one investigation per slot"). (T: traversal-09-blog-4.md §1.2)

**Step two: harness rebuilt on Temporal primitives.**

- **The harness is a workflow.** The core loop is a durable workflow whose execution is recorded as an event history; another worker can replay the history and resume. (T: traversal-09-blog-4.md §1.3)
- **Each step is an activity.** Every model call and every tool call is an activity. A timed-out analysis step retries alone. Finished steps stay finished. Each kind of work has its own deadline ("a model call and a query sharing a week of history shouldn't share a timeout"). (T: traversal-09-blog-4.md §1.3)
- **Delegated work is a child workflow.** Own ID, budget and cancellation. (T: traversal-09-blog-4.md §1.3)
- **State lives in a durable ledger.** Activities cannot hand data directly to the next activity, so the message history, evidence, analysis results and sandbox assignment are stored so an activity can rebuild them. Workflow history has size limits; the investigation message history "exceeds them early and keeps growing". (T: traversal-09-blog-4.md §1.3)
- **Retry safety.** A step that dies partway has already written rows; a retry clears those rows before rebuilding, so the agent never has "half a turn duplicated in its own transcript". (T: traversal-09-blog-4.md §1.3)
- **Outcomes claimed.** Finished work is never lost; failures resume from the last completed step; capacity is no longer one investigation per slot; analysis dispatched in the same turn runs in parallel; latency can be read from a timeline. (T: traversal-09-blog-4.md §1.3)
- **Traversal Worker on Temporal.** A Worker is "a long-running agent that sits in an incident channel". Channel activity reaches it as **signals**; its workflow stays dormant while idle and wakes on signals or for proactive tasks; **schedules and timers** cover later work. Caption: "signals and schedules wake the workflow; activities, timers and child workflows do the work". (T: traversal-09-blog-4.md §1.4)
- **Temporal in the enterprise-controls description.** Every Worker runs sandboxed on durable execution workflows built on Temporal, with isolated credentials and prompt-injection protections. (T: traversal-09-blog-4.md §13.2)
- **Harness announced as Temporal in other posts.** Workers are built on Temporal with Traversal's own harness; Traversal controls how a Worker and an investigation communicate. (T: traversal-07-blog-2.md §Traversal MCP and Lightning Mode)
- **Not stated.** Temporal Cloud vs self-hosted, SDK language, versions, namespaces, worker pool sizing, timeout values, retry policies, budget sizes, sandbox technology, Update and signal names. (T: traversal-09-blog-4.md §1.6)
- **Traversal Agent Runtime on Temporal** post title, dated Oct 16, 2026 (title only in the index). (T: traversal-06-blog-1.md, index)

**Resolve runtime.**

- Resolve does not describe a Temporal runtime. Temporal appears in Resolve's catalogue only as an **action integration** (Temporal workflow reset, worker scaling) and as an integration type in the satellite schema. (R: resolve-07-blog-1.md §Actions; R: resolve-03-satellite-infra-code-integrations.md §14)
- **Background agents.** Durable tasks (one-off or scheduled) survive restarts; a sandboxed cloud filesystem persists; "a persistent cloud lifecycle that stands by when idle, a sandboxed filesystem so nothing in flight is lost, and memory that self-compacts over time". (R: resolve-07-blog-1.md §Background agents; R: resolve-09-blog-3-news-webinars.md §Background agents)
- **Durability wording.** "Tasks are stateful work items, one-off or scheduled, 'durable across restarts.'" (R: resolve-08-blog-2.md §Tasks)
- **Resolve architecture history** (see A3.2): DAG (early 2024) → single primary agent (mid 2025) → multi-agent (announced May 2026).
- **Resolve harness internals (2026).** "Our automated evals, harness and inference-time compute let Resolve stay at the frontier." Evals run on each change before shipping. (R: resolve-05-site-product-1.md / labs__agentic-system.html.txt)

#### A5.2 Persistence, sessions and state

**Traversal**

- Investigation session statuses: running (new investigation in progress); idle (complete, ready for follow-ups); follow_up_running (a follow-up is processing); failed (investigation or follow-up errored or timed out); cancelled (stopped by a person; still accepts follow-ups). (T: traversal-02-api-and-changelog.md, Sessions API)
- Follow-ups require the identity that owns the session; a different account cannot take over follow-ups; rotation means creating the replacement on the same account. (T: traversal-01-using-traversal.md §10.3)
- Sessions and reports are visible per investigation; "Investigations started from a private chat are still visible to the organization in the web app." (T: traversal-01-using-traversal.md §3.7.8)
- Resolve tasks: reports, files and links are attached to the task's run history; Slack and MS Teams posts show an abbreviated output and the full report is opened in Resolve. (R: resolve-01-core-workflows.md §6.3)
- Investigation **data** in Traversal: the "investigation's transcript" is closed out on stop so the session can be picked up later. (T: traversal-09-blog-4.md §1.5)

**Resolve**

- **Investigations as canvases.** Resolve MCP uses `canvasId` for investigations and chats; `resolve_start_investigation` returns a canvas URL and ID. (R: resolve-02-governance-security-surfaces.md, MCP tools table)
- **Chat ownership.** Chats are owned by a person (Me) or the organization (Organization); others see a chat only through a shared link or a pin. (R: resolve-01-core-workflows.md §5.4)
- **Resolve sessions for incidents.** Resolve pauses its subscription to an incident channel after 96 h of silence; resumes with @-mention. (R: resolve-01-core-workflows.md §4.6)
- **Resolve evidence persistence.** Raw data is not retained outside active investigations ("raw data never retained outside active investigations"; "telemetry ages out within weeks" in SRE-1 context). (R: resolve-05-site-product-1.md §13 table; labs__sre-1.html.txt)
- **Resolve statement on data storage.** "We don't store or persist your raw data." Hivemind stores learnings; scope of storage not described. (R: resolve-06-site-product-2.md / security.html.txt)

#### A5.3 Sandboxes and tool access

- **Traversal.** Investigations may open a scoped shell against the customer cluster; read-only by default; ephemeral sandbox for wider code search; sandboxed Workers with isolated credentials and prompt-injection protection; sandbox technology not stated. (T: traversal-09-blog-4.md §1.1, §13.2; T: traversal-03-architecture-setup-security.md)
- **Traversal read-only stance.** "Read-only access, always"; "Read-only where it can be, and it never touches your alerting, paging, or routing on its own" (Workers). (T: traversal-05-site-product.md §security, workers)
- **Resolve.** "Safe read-only access to live systems" in the harness; write tools are off until enabled; MCP write tools default to "Needs approval" ("New write tools start at Needs approval" for MCP tools). (R: resolve-05-site-product-1.md §Labs agentic-system and §13; R: resolve-02-governance-security-surfaces.md)
- **Resolve sandbox.** Background agents run in a sandboxed filesystem; the replay/evaluation sandbox is separate (Labs). (R: resolve-07-blog-1.md; R: resolve-09-blog-3-news-webinars.md)
- **Tool access breadth.** Resolve: "searches through hundreds of tools and integrations" (SRE-1 claim). Traversal: "connects to tools... 19 telemetry + 6 developer + 10 productivity integrations plus MCP servers". (R: resolve-05-site-product-1.md / labs__sre-1.html.txt; T: traversal-01-using-traversal.md §1.2.3)

#### A5.4 Tool and query behaviour (engine level)

- **Query at runtime, not ingest (Resolve).** "Resolve AI does not ingest the data. The agents craft queries in real time against the systems the customer already runs." Drawbacks of ingestion stated as staleness and vendor drift. Each integration is evaluated and instrumented so "you can tell whether a query strategy is returning useful evidence". (R: resolve-09-blog-3-news-webinars.md / resources__video__vendor-and-tool-agnosticism.html.txt)
- **Agentless capture (Traversal).** Reads production signals in place, read-only, schemaless, API-based, supports push and pull, requires no sidecars. The Causal Indexer distils data before any inference step. (T: traversal-09-blog-4.md §17; T: traversal-08-blog-3.md §Causal Indexer)
- **Tool-call volume.** "The tool call volume is high"; a capable large model "drives serving cost and response time up hard"; the reason for a domain model (Resolve). (R: resolve-09-blog-3-news-webinars.md / resources__video__why-resolveai-post-trains-its-own-models.html.txt)
- **Scale of a query set.** Traversal: "a 10-to-30-hop investigation across millions of tokens" (benchmark description). (T: traversal-09-blog-4.md §11.2)
- **Runbooks as partial truth.** Resolve: runbooks "always about 50 percent accurate" (the post's view); the system must tell which parts are out of date. (R: resolve-07-blog-1.md §Failures blog)

#### A5.5 Limits, budgets and timeouts (engine-relevant)

**Resolve**

| Budget | Hourly | Daily |
|---|---|---|
| Triage (lightweight, single agent) | 250 | 750 |
| Deep investigation | 30 | 100 |

- Triage and deep draw from two independent budgets. Adaptive starts every alert as a triage and charges the deep budget only when it escalates. Always deep draws the deep budget. Handle pages always draws the deep budget. Enterprise customers can run unlimited manual investigations. (R: resolve-01-core-workflows.md §13.2, §13.3)
- Daily reset timezone not stated. (R: resolve-01-core-workflows.md §17.2)
- Chat messages: user 1/second and 5/minute; bot 2/second and 30/minute; organization 500/minute. (R: resolve-01-core-workflows.md §13.1)
- Incident quiet period 96 h. (R: resolve-01-core-workflows.md §13.4)
- Escalation criteria 40,000 characters; Resolve.md about 10,000 characters guidance. (R: resolve-01-core-workflows.md §3.7, §10.5)
- Latency targets (Resolve blog): first insight "within a couple of minutes"; root cause "within a few minutes depending on complexity". "An answer within 30 minutes is better than no answer, but during a live incident, it is often insufficient." (R: resolve-07-blog-1.md §Failures blog)
- Resolve "answers in under a minute" for simple questions in the legacy `resolve_start_chat` path; deep investigations via `resolve_start_investigation` return the canvas URL quickly. (R: resolve-02-governance-security-surfaces.md, legacy notes)
- Spend limits: per-run limit; monthly cap per organization and per team; a run at limit pauses for approval. (R: resolve-05-site-product-1.md §5.3)
- Resolve Standard: up to 100 users and 5 integrations (limit). (R: resolve-05-site-product-1.md §5.3)

**Traversal**

- Usage: each new investigation is metered in credits; limits are checked before a new investigation starts, for the org-wide limit of that investigation type and the limit of the member, service account or Worker that it counts against; both must have usage available. Follow-ups, running investigations and reading past investigations are never blocked. (T: traversal-01-using-traversal.md §7.1, §7.10)
- Limit types: Human-triggered, Auto-triggered, Worker-triggered, per-member, per-service-account, group, per-Worker (daily and cycle). Default values not stated. Organization ceiling set by Traversal per contract; value not stated. (T: traversal-01-using-traversal.md §7.4, §7.8, §7.9)
- Worker limits: daily and cycle (monthly) limits per Worker mode (Incident, Alert, Custom); a Worker must have usage under both to start a new investigation. (T: traversal-01-using-traversal.md §7.8)
- Worker warnings at limit: stays in channel; answers from existing investigations; explains when a limit blocks a new investigation; picks up a limit increase while running. (T: traversal-01-using-traversal.md §7.11)
- MCP first pass: typically 30 seconds to 2 minutes; `wait_seconds` default not stated. (T: traversal-01-using-traversal.md §10.2, §10.5)
- Approval request expiry: 1 hour. (T: traversal-01-using-traversal.md §4.5)
- Schedule expiry: 12 h to 3 days for recurring schedules running more than once a day. (T: traversal-01-using-traversal.md §3.6.4)
- Worker instruction limit: 5,000 characters. (T: traversal-01-using-traversal.md §3.6.5)
- Skill file limit: Markdown, up to 10 MB each. (T: traversal-01-using-traversal.md §6.4)
- Investigation concurrency limits, per-run timeouts and retry budgets: not stated in the Traversal sources (only the Temporal step-level deadlines described in A5.1). (T: traversal-09-blog-4.md §1.6)

---

### A6. Engine internals: world model, indexer, search engine, shared memory

#### A6.1 Production World Model (Traversal) and Live Production Graph (Resolve)

**Traversal Production World Model (PWM)**

- Described as "Traversal's continuously updated, AI-readable, causal representation of your entire production system". (T: traversal-05-site-product.md §2.1, home.html.txt)
- "A live map of your entire production environment: 100M+ entities connected by 10B+ causal links" (vendor claim). (T: traversal-05-site-product.md §2.1)
- Contents: services, dependencies, topology, baselines, deploys, alerts, code, change history, error propagation paths, and tribal knowledge via the Knowledge Bank. "Not a hand-maintained CMDB. Not a static graph." (T: traversal-06-blog-1.md §PWM; T: traversal-10-blog-5.md §Production World Model; T: traversal-09-blog-4.md §6)
- Rebuilds itself from telemetry and code; "most accurate exactly when accuracy matters most: during an incident, after a recent change." (T: traversal-08-blog-3.md §PWM)
- Built before the incident, not assembled during it; "the causal model is built ahead of time" (rather than rebuilt during an incident). (T: traversal-06-blog-1.md §Requirements; T: traversal-07-blog-2.md §Best production debugging tools)
- Production World Model is "perception"; Causal Search Engine is "the decision engine that reasons over" it; Knowledge Bank is an input. (T: traversal-08-blog-3.md §CSE)
- Every investigation feeds back into the PWM, "the same model your code gets generated against" (MCP post). (T: traversal-08-blog-3.md §MCP)
- Introduced formally March 2026 after nearly two years of research and engineering (Series B post). (T: traversal-09-blog-4.md §15.2)
- Scale outcome (vendor claim, mockup/customer): "1,749,612 total nodes", "30 node types" shown on the home-page dashboard mockup; under 5 minutes to pinpoint multi-hop root cause; 7 days from deployment to actionable RCA. (T: traversal-05-site-product.md §2.1.4–2.1.5)
- Built and maintained inside the customer's cloud account in BYOC. (T: traversal-09-blog-4.md §19; T: traversal-03-architecture-setup-security.md)
- Query surface: "Every entity, dependency, baseline and change is queryable"; questions "that used to take days" are answered "from one place". (T: traversal-05-site-product.md §2.1)
- Causal Indexer is "the how" (extraction layer); PWM is "the what" (the resulting live model agents read). Neither works without the other. (T: traversal-07-blog-2.md §Causal Indexer)

**Resolve Live Production Graph and Hivemind**

- "Live Production Graph": "built live from traces, logs, metrics, deploys, and code". (R: resolve-05-site-product-1.md §4.2 / marketplaces__amazon-cloudwatch-omni.html.txt)
- Shared context layer named "One shared context, with Live Production Graph and Hivemind"; contents listed: Topology, Live state, Changes, Incident history, Team knowledge. (R: resolve-05-site-product-1.md §4.2 / enterprise.html.txt)
- "Unified Knowledge: continuously maps services, infrastructure, change history, and even tribal knowledge into a real-time temporal knowledge graph." (R: resolve-05-site-product-1.md / customers__global-nosql.html.txt)
- Storage and query mechanics of the Live Production Graph are not described ("named as platform components only"). (R: resolve-05-site-product-1.md §4.2)
- Resolve's "Live production graph" holds the context for each run: "Hivemind and the Production graph give each run the context a senior SRE would have." (R: resolve-06-site-product-2.md / product__operational-tasks.html.txt)

#### A6.2 Causal Indexer

- Distills raw production telemetry into causal structure: "continuously turns raw telemetry into the precise causal dependencies between entities: which services depend on which, and how strongly." (T: traversal-07-blog-2.md §Causal Indexer)
- Runs in place, against telemetry already held; "A petabyte becomes a terabyte that still carries every causal dependency". "Causal Indexer isn't a place your data goes." (T: traversal-07-blog-2.md §Causal Indexer)
- Reduction ratio: stated as "1:1000" (most pages), "1000x" and "up to 1,000x smaller", "roughly 1,000 to 1", "1/1000th", "1/100th" (one page: "distill petabytes of telemetry to 1/100th the size"). Ratio is a vendor claim. (T: traversal-06-blog-1.md §Causal Indexer; T: traversal-05-site-product.md §2.3; Part C)
- Mechanism example: a payment service emits 50,000 log lines an hour; 49,950 routine confirmations reduce to "a pattern, a count, and a baseline rate"; the 50 deviating lines are kept at full fidelity, showing what changed, by how much, and which upstream service moved first. (T: traversal-07-blog-2.md §Causal Indexer)
- Egress: "what leaves, if anything does, is that same fraction, not the raw volume." (T: traversal-07-blog-2.md §Causal Indexer)
- Sampling contrast: "lossy at the data-point level and blind at the relationship level"; at 1,000:1 sampling keeps 50 of 50,000 lines chosen without knowing which matter. (T: traversal-07-blog-2.md; T: traversal-08-blog-3.md §Causal Indexer)
- Cost claim: reasoning cost stays flat as volume grows; Causal Search Engine can run "thousands of parallel, multi-hop investigations" without token cost scaling with them. No cost figures given. (T: traversal-07-blog-2.md §Causal Indexer)
- Also named "AI-Native Compressor" (one page) and "AI-Native Indexing" (one table). Same role. (T: traversal-09-blog-4.md §18; T: traversal-06-blog-1.md §table)
- Pipeline position: Agentless Data Capture → Causal Indexer → Production World Model → Knowledge Bank → Causal Search Engine (order as stated in several posts). (T: traversal-07-blog-2.md §Pipeline; T: traversal-08-blog-3.md §Architecture)
- Named in launch post dated 2026-07-20 ("Introducing Causal Indexer: Agentic Incident RCA Without Tokenmaxxing"). (T: traversal-06-blog-1.md, index)
- Resolve has no named indexer. Resolve's counterpart is query-at-runtime (no ingestion). (R: resolve-09-blog-3-news-webinars.md)

#### A6.3 Causal Search Engine (CSE)

- Described as "an agentic system that investigates your production environment" by "evaluating thousands of hypotheses in parallel". (T: traversal-08-blog-3.md §CSE)
- Output: "a single, causally consistent diagnosis with evidence and a remediation path," not "a ranked list of anomalies". (T: traversal-08-blog-3.md §CSE)
- Hypothesis filter: each hypothesis tested "against your system's actual dependency structure, timing constraints, and propagation patterns"; explanations violating timing, dependencies, behavioural baselines are eliminated. (T: traversal-08-blog-3.md §CSE; T: traversal-10-blog-5.md §CSE)
- Coverage: "hundreds or thousands of plausible explanations". (T: traversal-08-blog-3.md §CSE)
- Engine type: "Agentic search plus causal machine learning". (T: traversal-10-blog-5.md §CSE)
- Hop depth: "10+ dependency hops" (also "10 or more"); "ten, fifteen, or twenty hops" (multi-hop post); "10, 15, or 20+" (FAQ). "10+ hops, from apps to services to infrastructure to networking." (T: traversal-06-blog-1.md; T: traversal-10-blog-5.md)
- Entity scale: "100M+ entities" (vendor). Fortune-500-scale example: "75,000+ services, dependencies, and infrastructure components"; "30+ sequential queries collapsed to one causal traversal". (T: traversal-10-blog-5.md §RCA at scale)
- Accuracy/false positive: "false positive rate under 1%" (vendor claim, architecture post). (T: traversal-08-blog-3.md §CSE)
- Parallel count: see A3.3 (counts differ by page). (T: traversal-08-blog-3.md)
- Alert Intelligence is the same reasoning applied "across your entire alert stream: triaging thousands of signals in real time, distinguishing symptoms from causes". (T: traversal-08-blog-3.md §CSE)
- "Self-driving production" = autonomous detection, investigation, diagnosis and remediation; the term used for the full capability. (T: traversal-08-blog-3.md §CSE)
- Surfaces: the same PWM and CSE serve web, Slack, Teams, MCP and API ("Nothing resets when you switch"). (T: traversal-05-site-product.md §1)
- Resolve analogue: "Massively parallel reasoning" + SRE-1 + Verifier (A3.3–A3.4). Resolve does not name a causal search engine; the "causal chain" is an output concept. (R: resolve-05-site-product-1.md §3.1.1, §6.2)

#### A6.4 Hivemind (Resolve shared memory)

- "A shared brain across thousands of SRE agents, so no investigation starts from zero." (R: resolve-05-site-product-1.md / marketplaces__amazon-cloudwatch-omni.html.txt)
- "Hivemind ties them to the same root problem" (alerts, incidents, tickets grouped into one issue). (R: resolve-06-site-product-2.md / product__issues.html.txt)
- Stores shared learnings; the page does not say what is persisted. Scope conflict with "We don't store or persist your raw data" (security page). (R: resolve-06-site-product-2.md §Contradictions)
- "Customer isolated: data stays scoped to your org" (home) vs "shared brain across thousands of SRE agents" (Omni): isolation scope unclear. (R: resolve-05-site-product-1.md §13)
- "Incident knowledge that feeds Hivemind" is a stored item. (R: resolve-05-site-product-1.md §Stored by Resolve)
- Resolve's "Hivemind and the Production graph carry the context" phrasing (Incidents page). (R: resolve-05-site-product-1.md / product__incidents.html.txt)
- Traversal equivalent: Knowledge Bank memories and the PWM; no shared-brain term is used in Traversal's sources. (T: traversal-01-using-traversal.md §6.6)

#### A6.5 Knowledge feeding the engine

- **Traversal Knowledge Bank.** Qualitative layer of the PWM; "mostly auto-discovered by Traversal after each investigation rather than hand-fed"; human input as last-mile refinement; includes runbooks, docs, past incidents. (T: traversal-08-blog-3.md; T: traversal-06-blog-1.md §Knowledge Bank; T: traversal-07-blog-2.md §Knowledge Bank)
- **Traversal Knowledge Bank 2.0.** "Traversal learns your systems automatically, no markdown files or runbooks required... Knowledge Bank 2.0 is the window into the Production World Model." (T: traversal-05-site-product.md §2.5)
- **Traversal Knowledge Bank sections.** Traversal Wiki (auto-generated), Memories, Uploaded docs, Skills. Detail in the Knowledge Bank spec area. (T: traversal-01-using-traversal.md §6.2)
- **Resolve knowledge.** Resolve.md (team and org system description), runbooks, dashboard guidance, docs, skills; engineer corrections become reusable skills any agent can retrieve. (R: resolve-01-core-workflows.md §10; R: resolve-07-blog-1.md §Agents to run and fix)
- **Resolve learning.** "Resolve AI sharpens its reasoning with each incident and interaction." (R: resolve-05-site-product-1.md / customers__global-nosql.html.txt)
- **Resolve continuous learning from user corrections.** "Engineers review every finding. When they correct the agent's reasoning, those corrections become reusable knowledge." (R: resolve-05-site-product-1.md §3.1.1 FAQ)

---

### A7. Models, routing and own models

#### A7.1 Resolve model tiers and pricing

| Tier | Input / Output per 1M tokens (list) | Cache write | Cache read | Use | Source |
|---|---|---|---|---|---|
| **Resolve Pro** | $4 / $20 (Standard table) | $5 | $0.20 | "everyday workloads" | R: resolve-05-site-product-1.md §5.2, §5.4 / pricing.html.txt |
| **Resolve Pro** (enterprise-labelled table) | $6 / $30 (inferred; see Part C) | $7.50 | $0.30 | same | R: resolve-05-site-product-1.md §5.4 |
| **Resolve Pro Fast** | $12 / $60 (Standard) or $18 / $90 (enterprise-labelled) | $15 or $22.50 | $0.60 or $0.90 | "incidents and paging alerts"; default for incidents | R: resolve-05-site-product-1.md §5.3, §5.4 |
| Resolve SRE-1 | "coming soon" per pricing page; no rate | — | — | own 27B model | R: resolve-05-site-product-1.md §5.1 |

- Competitor comparison rows (list prices as printed; not verified by the vendor): Claude Opus 5.5 $4/$20; Claude Fable 5.2 $8/$40; GPT-6.2 Astra $8/$40; Claude Fable 5.2 fast $16/$80; GPT-6.2 Astra fast $16/$80. (R: resolve-05-site-product-1.md §5.4)
- Price claims: "50% less than Claude Fable 5.2 and GPT-6.2 Astra" ($4/$20 vs $8/$40); "25% less than the fast modes" ($12/$60 vs $16/$80); "The same price as Claude Opus 5.5, with better quality" (vendor claims). (R: resolve-05-site-product-1.md §5.4)
- Billing unit: "One RU equals $1 of usage at the published token rates" (Resolve Unit). Standard pays as you go; Enterprise and Custom commit an annual amount. (R: resolve-05-site-product-1.md §5.1, §5.5)
- Pricing per run: "Typical costs are medians; your cost depends on the work, and every run shows its cost live." (R: resolve-05-site-product-1.md §5.3)
- Spend limits: per-run limit; monthly cap for the organization and for each team; a run that hits its limit pauses for a person to approve more. Background work is priced by the tokens used. (R: resolve-05-site-product-1.md §5.5)
- Model selection: "Resolve Pro for everyday workloads, and Resolve Pro Fast for incidents and paging alerts... You choose a model family for each alert rule, chat or task." (R: resolve-05-site-product-1.md §5.1)
- Model naming beyond SRE-1 not tied to a named base model on the site (Pro, Pro Fast). (R: resolve-05-site-product-1.md §13)
- "Per-alert model choice" conflicts with routing claims (A7.3). (R: resolve-05-site-product-1.md §6.4)

#### A7.2 SRE-1 (Resolve's own model)

- **Identity.** "Introducing ResolveAI SRE-1. SRE-1 is a 27B model trained with reinforcement learning to find the root cause for production alerts." (R: resolve-05-site-product-1.md §6.1, labs.html.txt)
- **Architecture.** "Our first model, a 27B dense model, post-trained with reinforcement learning on open weights." (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)
- **Base model.** Released weights of **Qwen3.8-27B**. (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)
- **Training run.** Final run **7.4 days on up to 512 GPUs**; "a team of 16 AI researchers" (launch press release). (R: resolve-09-blog-3-news-webinars.md / news__introduces-SRE-1-model-and-primary-on-call.html.txt; R: resolve-08-blog-2.md)
- **RL only.** Training used reinforcement learning alone (press release); single-investigation pass rate "from 6.9% to 38.8%" (6.9% base; RL is "more than fivefold"). (R: resolve-09-blog-3-news-webinars.md; R: resolve-09-blog-3-news-webinars.md / resources__ebook__sre-1-paper.html.txt)
- **Training environments.** "A smaller set of very high-quality environments". Every tool call runs a real query with realistic failures. Agent swarms build synthetic systems (fake vendors, simulated traffic). Every tool "sees only data from before the alert fired" / "was pinned to the moment the alert fired". A multi-agent system builds an answer key for each incident from raw evidence. Also: live incidents, incident replays, licensed vendor systems, offline synthesis from saved evidence. (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt; R: resolve-05-site-product-1.md §Training environments)
- **Training recipe.** Four changes to the standard recipe, each tested against a control. Early versions learned to game the grader; the fix is grading with **one of 13 judges, drawn at random across providers**. The model is corrected only at the steps where it made a mistake. Training uses randomised tools and budgets. (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)
- **Agent-built training.** One researcher oversaw **16,182 agents over 19 weeks**; **70% to 95%** of agents were started by other agents. (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)
- **Design partner.** Snowflake Cortex Training used to build SRE-1 (Snowflake SVP quote). (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)
- **Behaviour.** "SRE-1 investigates in your environment, working backwards from an alert or issue to find the root cause. It searches through hundreds of tools and integrations to produce a cited causal chain, explaining all steps from the root cause to what triggered the alert." (R: resolve-05-site-product-1.md / labs__sre-1.html.txt)
- **Used for.** "SRE-1 makes each run fast and cheap enough to run on every deploy" (operational tasks); "Decides within your window: SRE-1 makes the high-volume call on every page, fast and at low cost." (R: resolve-06-site-product-2.md §1.3.1, §On-call)
- **Availability.** "Generally available today" (launch post, Primary On-call). Pricing page (Nov 2026) still says "coming soon". Launch dated 18 Nov 2026. (R: resolve-08-blog-2.md; R: resolve-05-site-product-1.md §5.1; Part C)
- **Exclusivity.** "SRE-1 is available only through ResolveAI." (R: resolve-09-blog-3-news-webinars.md / news__introduces-SRE-1-model-and-primary-on-call.html.txt)
- **Further models.** "We will train more models." (R: resolve-08-blog-2.md)
- **Compute scaling.** "Accuracy keeps rising with more compute for SRE-1 (ensembles); general models flatten." (R: resolve-08-blog-2.md, Inference compute)
- **Public paper.** Gated "SRE-1: A 27B Model for Production Incident Investigation" (title differs by page; body is the abstract only; a technical report link exists; the body is not in the research folder). (R: resolve-09-blog-3-news-webinars.md §4.1; R: resolve-05-site-product-1.md §6.2)

#### A7.3 Model choice and routing

**Resolve**

- "Routes every step to the best fit for quality, latency, and cost" (pricing). (R: resolve-05-site-product-1.md §6.4)
- "Picks the best model for every task optimizing quality and cost. New models are incorporated immediately." (home). (R: resolve-05-site-product-1.md §6.4)
- "You choose a model family for each alert rule, chat or task" (pricing FAQ). Conflict with the two routing claims; not resolved on the site. (R: resolve-05-site-product-1.md §6.4, §13)
- Routing by step: cheap tasks to cheaper models; expensive reasoning held for steps that need it. (R: resolve-09-blog-3-news-webinars.md §Token efficiency)
- "Each subtask to the best model for the job": investigators "each on the model that fits its job". (R: resolve-06-site-product-2.md §1.3.2)
- "Match each step to the cheapest model that does it well; the mapping changes every few weeks" (6 Pillars post on model orchestration). (R: resolve-07-blog-1.md §6 Pillars)
- Model strategy: "managed frontier models plus domain-specialized, post-trained models; the best model is chosen per task; continuous evals when new frontier models ship". (R: resolve-07-blog-1.md §Agents to run and fix)
- Per-task matching example: "dashboard images vs logs vs routine triage vs novel Sev1". (R: resolve-08-blog-2.md / blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt)
- Eval-driven change: "Model migration becomes a measurement exercise", "the decision to adopt it or skip it taking a day or two". (R: resolve-09-blog-3-news-webinars.md §agent-evals)
- Four bars for a change to an agent on the critical path: "it cannot regress quality, it cannot cost materially more, it cannot get slower, and it cannot leave a better available model unused." (R: resolve-09-blog-3-news-webinars.md §agent-evals)
- Opus 4.6/Sonnet 4.6 adoption: tested Feb 2026; Opus 4.6 +5-10% (vendor claim) as drop-in with ~40% slower completion; Sonnet 4.6 medium effort with adaptive thinking "surprisingly close" to Opus 4.6 at a fraction of the cost. (R: resolve-07-blog-1.md §Opus 4.6 and Sonnet 4.6 posts)
- Frontier research pages name "Claude Opus 5.5", "Claude Fable 5.2", "GPT-6.2 Astra" as comparisons only. (R: resolve-05-site-product-1.md §6.4)

**Traversal**

- **Model pooling (benchmark post).** "Traversal routes each subtask to the strongest model available for it, across every frontier lab." (T: traversal-09-blog-4.md §11.2)
- **Model strategy in other posts.** Frontier LLMs power the AI SRE agent; calls routed through Traversal's managed default under zero-data-retention agreements with LLM providers. (T: traversal-03-architecture-setup-security.md, architecture__single-tenant-saas.md)
- **Choice on BYOC.** The customer chooses where inference runs: cloud-hosted LLM providers directly, a private gateway, or fully hosted in the customer's AWS account with **Amazon Bedrock**. Named endpoints if not using Bedrock: `api.anthropic.com` and/or `api.openai.com`. (T: traversal-03-architecture-setup-security.md, architecture__byoc.md)
- **Model routing settings.** Configure model routes and agent guardrails; enable Amazon Bedrock model access and quotas if used. (T: traversal-03-architecture-setup-security.md §BYOC setup)
- **Private LLM routing.** "Options for BYOK, LLM gateways, and private inference endpoints" (BYOK named only here). (T: traversal-03-architecture-setup-security.md, architecture__intro.md)
- **Post-trained open-weight models per customer.** "Traversal can post-train open-weight models on their own production environment, where they permit it." "Post-trained open-weight models reach frontier-grade accuracy at roughly 1/20th the inference cost of closed frontier models, and run faster." "Any model post-trained on a customer's data serves only that customer." (vendor claims) (T: traversal-09-blog-4.md §13.3)
- **Routing claim.** "Routes each subtask to the strongest model available" (see above). (T: traversal-09-blog-4.md §11.2)
- **Traversal default model not named.** "The default LLM is not named. The pages say BYOM is supported but do not state the default model." (T: traversal-07-blog-2.md §Models)
- **Context caching.** Traversal Workers use model providers' context caching. (T: traversal-06-blog-1.md §Workers)
- **Customer data and training.** "We do not use Slack data to train LLMs." / "We do not use Teams data to train LLMs." / "Customer data is never shared with or used to train models for anyone else." (T: traversal-01-using-traversal.md §8.11, §9.9; T: traversal-09-blog-4.md §13.2)
- **Model vendors may retain data for fine-tuning** (BYOC caution). (T: traversal-07-blog-2.md §BYOC)
- **Model names in Traversal's own posts.** GPT-5, GPT-5.1, Opus-4.5, Sonnet-4.5, GPT-5.2 (default, none, med, higher) in the 2025-2026 LLM benchmark post; GPT-6 Astra (xhigh) and GPT-6.1 Sol (low) in launch-era comparisons; Fable 5, Sol 5.6, Opus 4.8 in the traversal-bench comparison. (T: traversal-08-blog-3.md §LLM benchmarking; T: traversal-09-blog-4.md §11.1, §13.2)
- **Model selection by user.** Not described for Traversal. (T: traversal-09-blog-4.md §13.2)

#### A7.4 Deployment-time model choices (both products)

- **Resolve.** Not documented beyond "data stays scoped to your org" and "No external training: your data is not used to train models for others." (R: resolve-05-site-product-1.md §13)
- **Resolve BYOM/BYOK.** Not stated in R1–R5 pages.
- **Traversal BYOM** ("bring your own model"): "run Traversal with your preferred LLMs, including self-hosted or customer-managed models", so "that reasoning happens in your environment, not a third-party cloud." (T: traversal-09-blog-4.md §17.1; T: traversal-10-blog-5.md §deployment)
- **Traversal zero data retention.** LLM calls under zero-data-retention agreements (vendor claim); provider names not listed. (T: traversal-03-architecture-setup-security.md, architecture__intro.md and architecture__single-tenant-saas.md)
- **Traversal "BYOK vs BYOM"**: unclear whether they are the same option. (T: traversal-07-blog-2.md §Contradictions)

#### A7.5 Thinking and effort settings (engine)

- Traversal user-facing: depth `default` / `lightning`; API `thinking_mode` (A2.3).
- Resolve user-facing: per-alert mode (A2.1); per-agent `effort` and adaptive thinking (A2.2); max output tokens 16k minimum, default 32k.
- Traversal blog on Lightning: "thinking longer only when a problem earns it" (proactive Worker responds within seconds). (T: traversal-06-blog-1.md §Traversal Workers)
- Traversal Workers "respond within seconds when something breaks". (T: traversal-06-blog-1.md)

#### A7.6 Own models (Traversal)

- Traversal says its own model "post-trained open-weight models" are a capability, served per customer (vendor claim, A7.3). Model names and sizes are not stated in the sources. (T: traversal-09-blog-4.md §13.3)
- Traversal Labs / research: "Frontier research for a superintelligent SRE." Production systems need advances in "harness optimization, continual learning, and reinforcement learning". Research areas: Autonomous Agent Architecture and Optimization (causal reasoning, harness design, context engineering, ensembling); Evaluation and Benchmarking (benchmark design, task scoring, backtesting, task replay). (T: traversal-05-site-product.md §9)
- Traversal's own evaluation infrastructure: the ORCA-bench is "one part of its evaluation infrastructure for continuous regression testing, architectural evaluation, model comparisons, and post-training experiments". (T: traversal-08-blog-3.md §ORCA-bench)
- Traversal does not publish a model name for its production engine. (T: traversal-10-blog-5.md §Models: no LLM provider or model name is given)
- Autoresearch: continuous experiments on live production workloads to find what makes Workers faster and more accurate; improvements fed back into the agent. Vendor claim: after seven hours with no engineers, accuracy rose to 72% while cost dropped 20%. (T: traversal-09-blog-4.md §13.2)

#### A7.7 Resolve research programme (Labs)

- Labs: "ResolveAI Labs" brings researchers (post-training, RL, evaluation, agent systems), systems engineers (co-creators of OpenTelemetry), customers. (R: resolve-05-site-product-1.md §6.1)
- Labs focus areas: domain-specific models (causality, time, investigation, tool use, verification) improving quality, latency and inference efficiency together; evaluation and verification (verifier models, reward systems, loss analysis; "establishing performance benchmarks without clean ground truth"). (R: resolve-05-site-product-1.md §6.1)
- "Domain-specific models for causal reasoning"; "our own verifier models for evaluating the quality of open-ended investigations"; "orchestration frameworks". (R: resolve-08-blog-2.md / blog__introducing-resolve-ai-labs.html.txt)
- Simulation and replay infrastructure "that lets us train and evaluate durably, independent of which data still exists". (R: resolve-08-blog-2.md / blog__introducing-resolve-ai-labs.html.txt)
- Labs lead: Dhruv Mahajan, Chief AI Scientist, formerly at Meta (led post-training for Llama). (R: resolve-09-blog-3-news-webinars.md §Series A extension)
- Domain environments: "Production is dynamic and issues are ephemeral. Training models requires building the right environments." (R: resolve-09-blog-3-news-webinars.md §building SRE-1)

---

### A8. Evaluations, benchmarks and accuracy claims

#### A8.1 Resolve evals

- **Purpose.** "Answer one question before a release rather than after it, which is whether the change actually works." (R: resolve-09-blog-3-news-webinars.md / resources__video__agent-evals.html.txt)
- **Automated pipeline.** "Our automated evals pipeline continuously turns incidents from each environment into new eval cases, each scored against a reference built by multiple agents." (R: resolve-05-site-product-1.md / labs__agentic-system.html.txt)
- **Evals before shipping.** "Evals that score every change to the agents before it ships, with new models folded in within about a day." (R: resolve-05-site-product-1.md / marketplaces__amazon-cloudwatch-omni.html.txt)
- **Customer feedback.** A customer-reported bad investigation "gets converted into a representative evaluation case, and the case is checked for quality before it enters the set." (R: resolve-09-blog-3-news-webinars.md §agent-evals)
- **Scoring method.** Resolve "recently rebuilt how investigations are scored and validated the new method against what experienced engineers independently judged to be good and bad work." Alignment with expert opinion "considerably more" than the old method. (R: resolve-09-blog-3-news-webinars.md §agent-evals)
- **Review cycle.** "Every three or four months the team re-examines how it decides whether a change is a genuine improvement." (R: resolve-09-blog-3-news-webinars.md §agent-evals)
- **Ground truth.** Hard part: postmortems often lack a root cause; ground truth needs "people who understand the system well enough to reconstruct what happened". (R: resolve-09-blog-3-news-webinars.md §agent-evals)
- **Example catch.** A cost reduction that kept accuracy but made investigations "two to two and a half times longer to reach an answer" was caught by the eval set. (R: resolve-09-blog-3-news-webinars.md §agent-evals)
- **Four bars** for any change to an agent on the critical path: see A7.3. (R: resolve-09-blog-3-news-webinars.md §agent-evals)
- **Eval failure modes.** "An eval set can be wrong or too easy. Both are invisible from inside." (R: resolve-09-blog-3-news-webinars.md §why-diy-agents-plateau)
- **Decision rule.** "Resolve AI's model training and orchestration decisions are made against eval results rather than against impressions." (R: resolve-09-blog-3-news-webinars.md §why-diy-agents-plateau)
- **SRE-1 eval set.** 49 difficult live production cases, each run five times; pass rate defined as share of runs in which judged causal-chain score ≥ 0.8 against a reference chain; threshold calibrated with on-call engineers (SRE-1 page) or expert SREs (pricing and agentic-system pages). "LLM judges" score against a reference chain. (R: resolve-05-site-product-1.md §6.2, §5.4; R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)
- **Platform benchmark (SRE-1 launch).** 178 production alert investigations graded against verified root causes; "solved about twice as many incidents as the general-purpose coding agents run on the same alerts"; on the hardest third of alerts root-cause score "15 to 25% higher"; pass rate over three runs per system with 95% intervals; same alerts, sandbox and data as coding-agent harnesses. (R: resolve-09-blog-3-news-webinars.md §SRE-1 press; R: resolve-08-blog-2.md §B12)
- **SRE-1 synthesis task.** Pass rate 51.7% vs 44.5% (Opus 5.5) and 39.0% (Fable 5.2), both at xhigh effort. (R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)
- **SRE-1 investigation merge.** One investigation 38.8%; five merged 71.4% at 7.3x the cost of one; five merged Opus 5.5 investigations 65.3% at 33x that cost. Ensemble of five "matches Fable 5.2 ... at a 71% pass rate while costing 37% less" (paper). (R: resolve-08-blog-2.md; R: resolve-09-blog-3-news-webinars.md §4.1)
- **Accuracy per dollar.** One SRE-1 investigation matches the frontier model "at medium effort, for about a fifth of the cost"; an ensemble of five "ties that model at its highest effort for 37% less". (R: resolve-08-blog-2.md)
- **Evals as a platform component.** "A continually increasing set of evals" (2026). (R: resolve-08-blog-2.md / blog__introducing-AI-for-prod.html.txt)
- **Five eval properties (vendor view).** Right answer; abstention (says it does not know when evidence is missing); right steps not just right conclusion; right confidence (calibration); holds state of the art as models change. Positive, negative and calibration evals; regenerated cases. (R: resolve-08-blog-2.md / blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt)
- **Buyer PoC measures.** MTTR, RCA, alert triage, NL comprehension, accuracy, dependency awareness, scaling; test on historical and live incidents over one to two sprints. (R: resolve-08-blog-2.md / blog__how-to-evaluate-an-ai-sre.html.txt)

#### A8.2 Traversal evals and benchmarks

**ORCA-bench (public benchmark, Traversal-led, third-party style)**

- Published July 2026 per the research page, or Aug 5, 2026 per the blog index (Part C); co-authored by Traversal AI Research with Columbia University and Cornell Tech: "What SWE-bench did for software engineering, ORCA-bench does for on-call." (T: traversal-05-site-product.md §9.4; T: traversal-07-blog-2.md §ORCA-bench; T: traversal-08-blog-3.md)
- Environment: live OpenTelemetry-instrumented e-commerce application with **19 microservices in 13 programming languages**; over six days generates "more than 50GB of production telemetry". Interfaces: Prometheus, Jaeger, OpenSearch, Grafana; full source code. (T: traversal-08-blog-3.md §ORCA-bench)
- **1,079 production RCA tasks** with varied report specificity (precise to vague), detection delay (minutes to many hours), concurrent failures (isolated, cascading, overlapping), control tasks with no injected failure. Ground truth curated and validated by expert SREs; scoring "near-perfect agreement" with independent human annotation. (T: traversal-08-blog-3.md §ORCA-bench)
- Results: best model identified every root cause in **25.3%** of medium-difficulty incidents; vague reports, best model **10%** on hardest tasks; removing source-code access reduced accuracy by **9 to 16 points** for every model; weakest model proposed an implausible root cause in "roughly 40%" of investigations; agents often named the visible downstream symptom. (T: traversal-08-blog-3.md §ORCA-bench; T: traversal-05-site-product.md §9.4)
- Per-model table (research page; chart mapping uncertain): Claude Sonnet 4.6 25.3%/8.6%, implausible 14.8%, accuracy drop −10 pp; GPT-5.5 25.0%/8.6%, 25.0%, −16 pp; Claude Opus 4.7 24.7%/10.0%, 12.6%, −9 pp (medium/hard). (T: traversal-05-site-product.md §9.4)
- Limitations stated by Traversal: public codebase, one incident at a time, no organizational context, so real performance is likely lower. (T: traversal-08-blog-3.md §ORCA-bench)
- "Claimed prior-benchmark gap": most omit at least one of: live observability interface, telemetry from a running system, source code. (T: traversal-08-blog-3.md §ORCA-bench)

**Traversal-bench (internal, enterprise incidents; "The Model Isn't the Bottleneck")**

- Environment: a Fortune 100 financial services enterprise (4,000+ services; 500+ TB/day telemetry; 100K+ code repositories across 10+ systems; 150+ people in a major incident 2-4 hours). (T: traversal-09-blog-4.md §11.1; T: traversal-05-site-product.md §9.5)
- 25 real Sev 1–3 production incidents. Contenders: Traversal; frontier model via MCP; frontier model via raw API. Blinded pairwise judgement, five votes per pair (majority), ground truth from the raw human incident record, system-generated analyses excluded, Elo centred at 1500. (T: traversal-09-blog-4.md §11.1)
- **Budget asymmetry.** Direct-access baselines 30 minutes; Traversal 12 minutes ("to keep it sporting"). (T: traversal-09-blog-4.md §11.1, §11.3)
- Results (Elo, win rate vs setup, latency): Traversal 1696, n/a, **9.5 min**; Fable 5 + MCP 1441, 83%, 19.7 min; Sol 5.6 + raw API 1418, 84%, 33.5 min; Fable 5 + raw API 1409, 86%, 15.2 min; Opus 4.8 + MCP 1400, 86%, 21.3 min; Opus 4.8 + raw API 1375, 89%, 14.6 min; Sol 5.6 + MCP 1369, 90%, 36.3 min. (T: traversal-09-blog-4.md §11.2)
- Gap 255 Elo, which the page equates to "about 21 months of frontier model progress" (third-party Arena math leaderboard). (T: traversal-09-blog-4.md §11.2)
- Trend: +153 Elo over three months (1543 Apr 2026 → 1696 Jul 2026); swapping Opus 4.8 for Fable 5 in direct access gained +41. (T: traversal-09-blog-4.md §11.2; T: traversal-05-site-product.md §9.5)
- Headline: judged the better RCA 83% of the time against the strongest DIY setup; up to 90% against the weakest. (T: traversal-09-blog-4.md §11.2)
- Limitations stated in the page: budget asymmetry; ground truth from the human record; no independent verifier named; vendor-run on one enterprise. (T: traversal-09-blog-4.md §11.3)
- Setup descriptions differ across posts (for example "25 real Sev 1 to Sev 3" and "Sev-1 incidents" in one post; baseline names vary). (T: traversal-07-blog-2.md §Benchmark)

**Internal 32-incident benchmark (launch-era Ultra mode)**

- 32 incidents "from a real production environment". Traversal "8× more accurate than a frontier coding agent (GPT-6 Astra at its highest reasoning setting) ... at roughly half the cost". Ultra 82% vs default 72% vs GPT-6 Astra (xhigh) 9%. The 8× and ~9× figures are not reconciled. (T: traversal-09-blog-4.md §13.3)
- Lightning: about 40% more accurate at less than half the cost than a coding agent on "GPT-6.1 Sol (low)". (T: traversal-09-blog-4.md §13.2)

**Traversal LLM evaluation (2026 method post)**

- Stage evaluated: late-stage in-context RCA reasoning over a set of hundreds of candidate telemetry signals (a swarm narrows billions of signals to hundreds). (T: traversal-08-blog-3.md §LLM benchmarking)
- Grading: each diagnosis judged against "what senior SREs ultimately determined"; Traversal SRE researchers and customer SREs manually validated a random sample; then an LLM judge at scale. Four scored factors: accuracy, speed, token count, comprehensiveness. (T: traversal-08-blog-3.md §LLM benchmarking)
- Models: GPT-5, GPT-5.1, Opus-4.5, Sonnet-4.5, GPT-5.2 family (default, none, med, higher); Gemini excluded for rate limits. Winner: **GPT-5.2-default** ("combining higher diagnostic accuracy with practical latency"). Reasoning depth: "did not meaningfully improve the accuracy" but "consistently increased response time". GPT-5.2-none ~twice as fast as GPT-5.2-med at similar accuracy. No numeric results published. (T: traversal-08-blog-3.md §LLM benchmarking)
- Process: a dedicated evaluation team; "vibe eval" replaced by a multi-dimensional framework treating each new model release as a rerun of the same benchmark. (T: traversal-08-blog-3.md §LLM benchmarking)

**Other Traversal evaluation statements**

- "Evaluation is blind: engineers who handled the incident grade the output without seeing the answer." (T: traversal-07-blog-2.md §Evaluation method)
- Five-step RCA scoring ("Five-tier confidence-weighted RCA scoring, from Bulls-Eye RCA to Misleading RCA"; "A confident wrong answer scores zero"). (T: traversal-07-blog-2.md §Evaluation advice)
- Four-step evaluation method (pilot): start with one or two high-impact teams; about 10 historical significant incidents; success criteria up front; live incidents the vendor has not seen; staging only if production is not possible. Deployment target: initial version within a week of data access plus about a week to calibrate. (T: traversal-07-blog-2.md §19)
- Pilot results (crypto exchange; BYOC fit): four-day backtest on 25 incidents; "exact root cause ('bullseye') on roughly one third of the 25 incidents"; 75% RCA accuracy defined as "either bullseyed the root cause or substantially narrowed the investigation scope"; production-ready within 7 days; projected 40%+ MTTR reduction. (T: traversal-05-site-product.md §Crypto exchange; T: traversal-07-blog-2.md)
- Traversal says it shares scores with customers on a regular cadence. (T: traversal-07-blog-2.md §19)
- Traversal's accuracy definition: an output counts as accurate when it "directly produces the mitigation steps for an incident", not just pointing responders in the right direction. (T: traversal-07-blog-2.md §Evaluation; T: traversal-06-blog-1.md §Accuracy definition)

#### A8.3 Accuracy and results claims register (vendor-stated unless noted)

| Claim | Product | Definition given | Source |
|---|---|---|---|
| "2x accuracy: share of verified production incidents solved" — ResolveAI 63%, Codex 31%, Claude Code 29% | Resolve | "verified production incidents" (no count) | R: resolve-05-site-product-1.md §13, home.html.txt |
| Minutes to best pass rate — ResolveAI 4.9, Claude Code 10.6, Codex 13.5 | Resolve | not defined | R: resolve-05-site-product-1.md §13, home.html.txt |
| Relative cost — ResolveAI 50% vs frontier 100% | Resolve | not defined | R: resolve-05-site-product-1.md §13 |
| "95% RCA accuracy" / "up to 95% root-cause accuracy on investigations" | Resolve | undefined (no sample) | R: resolve-05-site-product-1.md §13; R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt |
| "10x or more" MTTR improvement; "up to 80% of pages closed without waking anyone" | Resolve | "up to" ceiling, not average | R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt |
| "solved about twice as many incidents" as coding agents (178 alerts) | Resolve | 178 production alert investigations, verified root causes | R: resolve-09-blog-3-news-webinars.md §SRE-1 press |
| "2x root cause accuracy on internal evaluation sets vs earlier versions" | Resolve | internal eval set | R: resolve-09-blog-3-news-webinars.md §always-on agents |
| "2x as accurate as coding agents" | Resolve | vendor claim | R: resolve-09-blog-3-news-webinars.md §building SRE-1 |
| "Up to 87%" faster root cause (DoorDash) | Resolve | customer | R: resolve-07-blog-1.md; R: resolve-09-blog-3-news-webinars.md |
| "Time to root cause: Up to 17x faster" (customer aggregate) | Resolve | customer | R: resolve-05-site-product-1.md §Customers |
| "82%+ root cause analysis accuracy on average, in under five minutes" | Traversal | "output that produces the steps to remediate an incident" (comparison pages); "directly produces the mitigation steps" | T: traversal-06-blog-1.md, T: traversal-07-blog-2.md |
| Fortune 100 financial services: "over 82% RCA accuracy", "32% MTTR reduction", "250 billion logs per day" | Traversal | "across in-scope applications" (no definition) | T: traversal-06-blog-1.md, T: traversal-08-blog-3.md |
| "85%+ improvement in MTTR and MTTD"; "$10M+ in first-year savings" | Traversal | Fortune 100 customers | T: traversal-06-blog-1.md §Instrument and filter MELT |
| ">90% accuracy on hundreds of high-impact incidents" (launch post, contradicts 82%+) | Traversal | "accuracy" not defined | T: traversal-08-blog-3.md §launch |
| "around 40% reduction in MTTR" (average across enterprise clients) | Traversal | portfolio average | T: traversal-06-blog-1.md §accuracy and speed |
| Judged better RCA 83% (vs strongest DIY), up to 90% (weakest) | Traversal | blinded pairwise, 25 incidents | T: traversal-09-blog-4.md §11 |
| Ultra 82% vs default 72% vs GPT-6 Astra (xhigh) 9% | Traversal | 32-incident internal | T: traversal-09-blog-4.md §13.3 |
| Crypto exchange: "75% RCA accuracy" (projected; "bullseye or substantially narrowed scope") and "40%+ MTTR reduction" (projected) | Traversal | customer, projected | T: traversal-05-site-product.md; T: traversal-07-blog-2.md |
| DigitalOcean: "38% MTTR"; "73% of in-scope incidents correctly identified the relevant logs, metrics or PRs over three months" | Traversal | customer | T: traversal-05-site-product.md §customers |
| Nubank: "92% of root causes were helpful (helpfulness, not accuracy)"; "10 min median time to final answer" | Traversal | helpfulness | T: traversal-05-site-product.md §customers |
| PepsiCo: "500,000+ alerts a month triaged"; "700+ high-severity alert backlog eliminated"; "80% RCA accuracy" | Traversal | customer | T: traversal-05-site-product.md, T: traversal-09-blog-4.md |
| Lightning "about 40% more accurate at less than half the cost" vs GPT-6.1 Sol (low) | Traversal | vendor | T: traversal-09-blog-4.md §13.2 |
| Autoresearch: 72% accuracy after seven hours; cost down 20% | Traversal | vendor | T: traversal-09-blog-4.md §13.2 |
| Post-trained open-weight models: frontier-grade accuracy at ~1/20th inference cost | Traversal | vendor | T: traversal-09-blog-4.md §13.3 |
| Time to value: "RCAs in less than two weeks"; "production-ready in seven days" | Traversal | vendor | T: traversal-09-blog-4.md §10 |
| Investigation "under 5 minutes" to root cause | Traversal | vendor | T: traversal-05-site-product.md §2.1.4 |
| SRE-1 synthesis pass rate 51.7% vs Opus 5.5 44.5% and Fable 5.2 39.0% (both xhigh) | Resolve | SRE-1 internal, synthesis task | R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt |

---

---

## Part B: Side-by-side comparison of main features

| Feature | Resolve | Traversal | Notes |
|---|---|---|---|
| Alert trigger control | Per-team alert filter: Off / Investigate / Handle pages; mode per filter (R: 01 §2.3–2.4) | Alert Workers in alert channels; channel-join and message triggers; auto-deploy rules (T: 01 §3.5, §3.7.6, §8.3) | Resolve gates per filter; Traversal gates per channel or Worker |
| Paging decision | Yes: Primary On-call, Closed / Escalated / Would close / Would escalate (R: 01 §3) | Not in sources; Workers do not touch paging or routing on their own (T: 08 blog) | Resolve only |
| Incident channels | Auto-join webhook or name pattern; quiet period 96 h (R: 01 §4) | Incident Worker, auto-deploy on name prefix, public channels only (T: 01 §3.4, §3.7.6) | Both; Resolve also supports MS Teams group-chat and thread models |
| Lightweight depth | Triage (runbook or impact read, pauses) (R: 01 §2.4) | Lightning (quick first pass; MCP default) (T: 01 §2.1.2) | Different semantics: Resolve Triage stops after the runbook; Traversal Lightning is a full but fast pass |
| Full depth | Always deep investigate; Deep Investigation or /rca from chat (R: 01 §2.4, §5.5) | Default (adjusts to scope) (T: 01 §2.1.2) | — |
| Automatic depth | Adaptive (default per filter) (R: 01 §2.5) | Auto is spec default; Workers choose per question (T: 02 ThinkingMode; 07 blog) | Both; Resolve chooses per alert, Traversal per request |
| Depth budget | Triage 250/h 750/day; deep 30/h 100/day; independent (R: 01 §13.2) | Credits per investigation; Human/Auto/Worker-triggered limits; per-member and per-Worker (T: 01 §7) | Not comparable units |
| Hypotheses | Many, run in parallel, shown as Theories (confirmed / ruled out / traced downstream) (R: 05 product__incidents; 01 §2.8) | Thousands of hypotheses in parallel (vendor range 1,000 to 10,000+ across pages) (T: 05 §2.2; 06; 08) | Counts differ by page |
| Verifier | Named role; verifies every hypothesis against production before reporting (R: 07 Failures blog; 05 Omni) | No named verifier; elimination against topology, timing and baselines (T: 08 §CSE) | Resolve-only term |
| Sub-agents | Investigators and Verifiers and Communicators; subagents for bounded tasks (R: 07) | Child workflows with own ID, budget, cancellation (T: 09 §1.3) | Architecture described in both |
| Runtime durability | Background tasks durable across restarts; sandboxed filesystem (R: 07, 09) | Temporal workflows, activities per model and tool call, durable ledger (T: 09 §1) | Traversal describes its runtime in detail; Resolve does not |
| Causal engine | Causal chain as output; SRE-1 produces "a cited causal chain" (R: 05 labs__sre-1) | Causal Search Engine plus Production World Model plus Causal Indexer (T: 05 §2; 08 §CSE) | Traversal names the engine; Resolve names the model |
| World model | Live Production Graph (traces, logs, metrics, deploys, code) and Hivemind (shared memory) (R: 05 §4.2) | Production World Model, 100M+ entities (vendor) (T: 05 §2.1) | Resolve's graph storage not described |
| Evidence | Citations on hover, evidence trail, editable queries (Workbench) (R: 01 §2.8; 07) | Clickable citations with source links; read_citation tool (T: 01 §2.2.2; §10.5) | — |
| Report sections | What happened; Root cause; Key evidence; Recommendations (R: 01 §2.8) | Summary; Confidence; Evidence; Anomalies; Timeline; Impact; Next steps (T: 01 §2.2.1) | Traversal mockup adds Hypotheses ruled out, Blast radius, Mitigation strategy |
| Confidence | No standard label in the R1 pages; "rank causes by confidence" in blog (R: 08 §evaluate) | High / Medium / Low, data-completeness semantics (T: 01 §2.1.5) | Traversal has a product label; Resolve does not |
| Follow-up | Highlight-to-ask; @-mention; in-thread replies (R: 01 §2.8, §4.2) | Thread @mention; web app; new session for others' investigations (T: 01 §2.1.6) | — |
| Steering | Steer control; steer_investigation MCP tool (R: 01 §2.8; 02 MCP) | Two commands via Temporal Updates: new context and stop (T: 09 §1.5) | Traversal documents the semantics |
| Stop | Not documented as a per-investigation stop (Part C) | Stop cancels, propagates to children, releases sandbox, hands back findings (T: 09 §1.5) | Gap on Resolve |
| Re-investigate | Reinvestigate alert (⋯ menu) (R: 01 §2.8) | New investigation for changed time window (T: 01 §2.1.6) | — |
| Feedback | Thumbs up/down; Right call / Wrong call; criteria proposals (R: 01 §3.8) | Feedback option (Slack); memory proposals (T: 01 §8.6, §6.6) | — |
| Model tiers | Pro, Pro Fast (default for incidents), SRE-1 "coming soon" on pricing page (R: 05 §5) | Not named; managed default, BYOM, Bedrock, customer keys (T: 03; 09 §11) | — |
| Own model | SRE-1, 27B dense, RL on open weights (base Qwen3.8-27B) (R: 08 introducing-sre-1) | Post-trained open-weight models per customer (vendor claim); no name (T: 09 §13.3) | Only Resolve names an own model |
| Benchmarks | SRE-1 pass rate on 49 live cases; 178-alert platform benchmark (R: 05 §6.2; 09 §SRE-1) | ORCA-bench 1,079 tasks; traversal-bench Elo 1696 (25 incidents) (T: 05 §9.4–9.5; 09 §11) | Each is vendor-run |
| Headline accuracy | "95%" root-cause accuracy (undefined) (R: 05 §13) | "82%+" RCA accuracy in under five minutes (vendor) (T: 06, 07) | Definitions differ |
| Headline speed | Triage in seconds; root cause in a few minutes (R: 07) | Lightning ~30 s to 2 min first pass; Ultra/default longer; 9.5 min mean on benchmark (T: 01 §10.2; 09 §11.2) | — |
| Usage and billing | Per-run cost, Resolve Units, spend limits, team caps (R: 05 §5, 01 §14) | Credits per investigation, limits by source and member (T: 01 §7) | — |

---

## Part C: Contradictions and unknowns

Items are numbered by area. Where the sources disagree, both are kept. "R:" and "T:" refer to the product.

### C1. Resolve modes and budgets

- **C-ENG-01: What Adaptive does first.** Docs say Adaptive "runs Triage first, then decides whether to escalate". Another FAQ entry says it "may skip Triage for alerts that appear consistently low-value". Billing and limits say Adaptive "starts every alert as a triage". (R: resolve-01-core-workflows.md §2.5, §17.1 C1; limits, billing)
- **C-ENG-02: Triage availability.** Blog (May 2026) says Triage is "currently in early access"; the July 2026 post describes it as a normal option with no early-access note. Current availability not stated. (R: resolve-07-blog-1.md §Resolve contradictions item 5)
- **C-ENG-03: Handle-pages cost.** Limits say handling pages "costs nothing extra" over the investigation, but each page draws from the deep budget (default 100/day) and is billed as an investigation. Reads as "no separate charge", not "no cost". (R: resolve-01-core-workflows.md §17.1 B1)
- **C-ENG-04: Triage naming across sources.** Docs use Triage / Adaptive / Always deep investigate; the blog uses Triage / Investigation / Adaptive. (R: resolve-07-blog-1.md §Alert intake; R: resolve-01 §2.4)
- **C-ENG-05: Deep-investigation budget reset time zone.** Not stated. (R: resolve-01-core-workflows.md §17.2)
- **C-ENG-06: Reinvestigate billing.** Whether Reinvestigate creates a new billable investigation is not stated. (R: resolve-01-core-workflows.md §17.2)

### C2. Resolve model and routing

- **C-ENG-07: User model choice vs automatic routing.** Home page: "picks the best model for every task"; pricing: "routes every step to the best fit"; pricing FAQ: "You choose a model family for each alert rule, chat or task." Not resolved on the site. (R: resolve-05-site-product-1.md §6.4, §13)
- **C-ENG-08: SRE-1 availability.** Pricing (Nov 2026) says SRE-1 "is coming soon" with no rate; the launch press release and post dated 18 Nov 2026 say "generally available today" and give results. Labs page also dated 18 Nov 2026. (R: resolve-05-site-product-1.md §5.1, §13; R: resolve-08-blog-2.md / blog__introducing-sre-1.html.txt)
- **C-ENG-09: SRE-1 naming and first-model claims.** "Our first model" (launch and index); "our new model" (Nov 29, 2026 Omni post); "we recently launched SRE-1" (AWS recap); "proprietary models" in Feb 2026 Series A roundtable; June 2026 Labs post says post-trained models are still being built. (R: resolve-07-blog-1.md §Resolve contradictions items 11–12)
- **C-ENG-10: Pro price table.** Standard table gives Pro $4 input / $20 output; an enterprise-labelled table gives $6 / $30 (inferred from the page, not stated as a price). Competitor list prices are as printed and not verified. (R: resolve-05-site-product-1.md §5.4)
- **C-ENG-11: Pass-rate calibration source.** Pricing and agentic-system pages: threshold 0.8 "calibrated with expert SREs" against a "verified reference". SRE-1 page: "LLM judges" score against a reference chain; threshold calibrated with "on-call engineers". (R: resolve-05-site-product-1.md §13 item 8)
- **C-ENG-12: Training on customer data.** 2024 post: "We never train any model on customer data." 2026 posts: post-trained models from RL in "our own production"; the DIY analysis lists "post-training models on your production data" as a DIY cost. Not reconciled. (R: resolve-08-blog-2.md §Resolve contradictions item 1)
- **C-ENG-13: Exclusive fine-tuning.** Security page: "Exclusive Fine-Tuning: Models are tailored specifically to your data." Overview: SRE-1 is "our own model". Whether SRE-1 is fine-tuned per customer is not stated. (R: resolve-06-site-product-2.md §Contradictions item 4)
- **C-ENG-14: Automation rate for pages.** "Up to 80% of paged alerts without escalating" (press, a ceiling); "more than 70%" (Salesforce dark launch); "can handle 80%" (AWS CTA). (R: resolve-09-blog-3-news-webinars.md §Contradictions)
- **C-ENG-15: Human role on critical path.** Vision (May 2026): "humans on the loop, not in the critical path"; Labs (Apr 2026): "Human-on-the-Loop"; Primary On-call (Nov 2026): "Resolve goes on the critical path." (R: resolve-08-blog-2.md §Contradictions item 3)
- **C-ENG-16: Autonomous remediation.** AWS (Nov 2025): remediation "for human review and execution"; Primary On-call (Nov 2026): fixes and verifies "where your policies permit". The policy model is not described. (R: resolve-08-blog-2.md §Contradictions item 8, 14)

### C3. Resolve architecture, latency and accuracy claims

- **C-ENG-17: Agent roles.** The product page lists Lead, Triager, Investigator, Verifier, Mitigator, +2. The May 2026 post names Investigators, Verifiers and Communicators, with no planner. The 6 Pillars post says "a lead frames the investigation". The 2025 description names a central planner. (R: resolve-07-blog-1.md §Resolve contradictions item 9)
- **C-ENG-18: Latency.** "Under a minute" for a theory (2024 post); "a couple of minutes" first insight and "a few minutes" root cause (June 2026 target); "within 90 seconds" (illustrative example); "root cause in 10 minutes" (AWS, Nov 2025); single case "three minutes". Different contexts; not a benchmark. (R: resolve-07-blog-1.md item 7; R: resolve-08-blog-2.md §item 7)
- **C-ENG-19: DoorDash 87%.** Attributed to the prior single-agent architecture in one post; to "the same engine" in another. (R: resolve-07-blog-1.md §item 6)
- **C-ENG-20: Accuracy denominators.** "95% RCA accuracy" (about page and Omni) has no definition or sample. "2x accuracy" on the home page is "share of verified production incidents solved" with no sample. The 0.8 pass-rate metric is a different measure. (R: resolve-05-site-product-1.md §13 item 17)
- **C-ENG-21: Baselines.** Three different baselines for "2x": earlier Resolve versions (internal sets); general-purpose coding agents on 178 alerts; the 15–25% root-cause score lift on the hardest third. (R: resolve-09-blog-3-news-webinars.md §Contradictions)
- **C-ENG-22: Time-to-root-cause claims.** "Up to 17x faster" (customer aggregate) and "10x" MTTR (press) with no method. (R: resolve-05-site-product-1.md §Customers; R: resolve-08-blog-2.md)
- **C-ENG-23: Model identities.** "Resolve Pro" and "Resolve Pro Fast" are not tied to a named base model on the site; the SRE-1 base is "27B" with no family on the site, but Qwen3.8-27B is named in the launch post. (R: resolve-05-site-product-1.md §13 item 19; R: resolve-08-blog-2.md)
- **C-ENG-24: Hivemind scope.** Hivemind is "a shared brain across thousands of SRE agents" (Omni) while home page says "Customer isolated: data stays scoped to your org". Not reconciled. (R: resolve-05-site-product-1.md §13 item 19; R: resolve-06-site-product-2.md §Contradictions item 3)
- **C-ENG-25: Raw-data persistence.** "We don't store or persist your raw data" (security) vs "Hivemind stores learnings" and stored team guidance and eval cases. (R: resolve-06-site-product-2.md §Contradictions item 3)
- **C-ENG-26: Action policy default.** "New write tools start at Needs approval" is stated for MCP tools; the default for AWS, GitHub, Temporal and LaunchDarkly actions is not listed. (R: resolve-05-site-product-1.md §13)

### C4. Traversal depth modes and API

- **C-ENG-27: Mode names in the product.** Docs: Default and Lightning. Mockups: "Fast" or "Auto" composer dropdown and "Now Auto". API note: organizations on Auto/Fast/Deep labels accept only auto, deep, fast. Launch post: Lightning, Ultra and default. (T: 01 §2.1.2; 05 §2.6; 02 ThinkingMode; 09 §13.2)
- **C-ENG-28: Ultra.** Named in the launch post with a vendor accuracy figure; not in the API enum or the docs page. (T: 09 §13.2; 02 ThinkingMode)
- **C-ENG-29: Omitted thinking_mode.** Sessions page: runs in `default`. Same page: for Auto/Fast/Deep orgs, omitted runs as `auto` (a deep investigation). Spec default `auto`. Which applies to which org is unclear. (T: 02 Contradictions 1)
- **C-ENG-30: Acceptance of default and lightning.** Changelog: the Sessions API "now accepts `default` and `lightning`" with no condition. Sessions page: organizations on the legacy labels get `400`. (T: 02 Contradictions 2)
- **C-ENG-31: Lightning history.** June 1 changelog introduces "Lightning mode"; July 20 changelog calls `fast` a "quick exploratory pass"; Nov 11 renames fast to lightning and deep to default. Whether lightning and fast were the same before Nov 11 is unclear. (T: 02 Contradictions 7)
- **C-ENG-32: Default depth wording.** "Traversal picks depth automatically when the user does not choose" (best-practices) vs "the user can pick" (investigations page). (T: 01 §2.1.2)
- **C-ENG-33: Lightning speed.** "Returns results in seconds" (launch blog) vs "30 seconds to 2 minutes" (MCP and changelog). Both vendor-stated. (T: 09 §13.2; 01 §10.2)

### C5. Traversal accuracy, benchmark and architecture claims

- **C-ENG-34: Accuracy headline.** Launch post: ">90% accuracy on hundreds of high-impact incidents"; later posts: "82%+" across customers; Ultra 82%; crypto exchange "75%" (projected). Different measures; "accuracy" not defined in the launch post. (T: 08 §Contradictions item 1; 09 §Contradictions item 4)
- **C-ENG-35: 8x vs 9x.** "8× more accurate" than GPT-6 Astra and 82% vs 9% (about 9x) in the same post. Not reconciled. (T: 09 §Contradictions item 6)
- **C-ENG-36: MTTR headline.** "About 40%" average reduction (several posts) vs "85%+" (instrument, proactive, comparison pages); Fortune 100 32%; DigitalOcean 38%. (T: 06 §accuracy; 08 §Contradictions item 2; 09 §Contradictions item 11)
- **C-ENG-37: Parallel hypothesis count.** "Over 1,000 hypotheses evaluated at once"; "1K+"; "thousands"; "10,000 analytical tests"; "roughly 10,000 parallel tests"; "10,000+ hypotheses in parallel"; "roughly 1,000 parallel tests across 10+ dependency hops". Not reconciled. (T: 06 §Engine; 08 §CSE; 10 §CSE)
- **C-ENG-38: Causal Indexer ratio.** "1/100th the size" (one post); "1:1000" (several); "1000x"; "roughly 1,000 to 1"; "1/1000th". (T: 05 §2.3; 06; 07)
- **C-ENG-39: Hop depth.** "10+" and "10 or more" (most); "ten, fifteen, or twenty" (multi-hop post); "5, 10, or 15" (AI SRE definition); "10, 15, or 20+" (FAQ). (T: 06; 10; 08)
- **C-ENG-40: Causal engine naming.** "AI-Native Compressor" (what-is-an-AI-SRE page) and "AI-Native Indexing" (table) name the same role as Causal Indexer. (T: 09 §18; 06 §table)
- **C-ENG-41: Benchmark baselines.** Baseline names vary: "frontier-model-plus-observability setup", "strongest frontier model with observability access", "frontier-model-plus-MCP setup". Setup described as "25 real Sev 1 to Sev 3" and "Sev-1 incidents" in one post. (T: 07 §Contradictions item 8)
- **C-ENG-42: Benchmark latency.** Headline "under five minutes" to root cause vs internal benchmark mean "9.5 minutes". The benchmark may measure a different scope; not stated. (T: 05 §Contradictions item 11; 07 §Contradictions item 2)
- **C-ENG-43: ORCA-bench date.** Research page: July 2026. Blog index: "ORCA-Bench" dated Aug 5, 2026. (T: 05 §9.4; 06 §index)
- **C-ENG-44: ORCA chart mapping.** The ORCA research page's charts interleave model names and values; the per-model table mapping is not confirmed. (T: 05 §9.4 note)
- **C-ENG-45: Rollback autonomy.** Safe-automation post: state-dependent remediation including rollback is behind a human gate. SDLC post: Deployment & Patch Workers roll back and fix on their own, "with human approval where teams configure it". Default not stated. (T: 09 §Contradictions item 3)
- **C-ENG-46: Autonomy level.** Self-driving post: "operates at L4 today" and later "runs at L5 on its own production environment today" and "the only AI SRE platform operating at L4". (T: 09 §Contradictions item 2; 08 proactive post)
- **C-ENG-47: Alert Worker maturity.** Workers GA post: Alert Workers in public beta. SDLC post: "Alert and Incident Workers, generally available since this summer." Alert-workers page: public beta. (T: 09 §Contradictions item 1; 01 §3.2)
- **C-ENG-48: Worker actions.** Slack post: Workers "never touch alerting, paging, or routing on their own". Actions post: Traversal can update PagerDuty and ServiceNow incidents and silence Grafana alerts under policy. Whether Workers can use Actions is not stated. (T: 08 §Contradictions item 6)
- **C-ENG-49: Worker posting posture.** "Errs toward silence" vs "post status, theories, and evidence as the incident unfolds." Posting rules not specified. (T: 08 §Contradictions item 7)
- **C-ENG-50: Traversal Triage vs Alert Intelligence.** Alert Workers "replace the earlier Alert Intelligence feature" (docs) while 2026 posts still use "Alert Intelligence" as the product family name. (T: 01 §3.5; 07 §Contradictions item 7)
- **C-ENG-51: Post-mortem location.** Docs: proactive and manual post-mortems "in the channel". Worker page: "in a thread with a summary, 5 Whys, and an account of what it got right and what it missed". (T: 01 §2.5.3, §11.1 C1)
- **C-ENG-52: Post-mortem sections.** Post-mortem page lists five sections; Worker page lists "cited summary, timeline, root cause analysis, and prevention recommendations". (T: 01 §2.5.3)
- **C-ENG-53: Consensus trigger.** How "consensus" that an incident is resolved is detected is not described. (T: 01 §11.2)
- **C-ENG-54: Read-only vs write.** "Read-only access, always" (security) vs "Read-only where it can be..." (Workers) vs a self-healing flow that opens and merges PRs, rolls back deploys and blocks IPs. (T: 05 §Contradictions item 2)
- **C-ENG-55: Output parity in Teams.** Slack output lists feedback and memory cards; Teams output list omits them. Unclear whether they exist in Teams. (T: 01 §9.5, §11.1 C9)
- **C-ENG-56: Trigger administration in Teams.** Slack: admin-only. Teams: restriction not stated. (T: 01 §9.3, §11.1 C7)
- **C-ENG-57: Read-only members and API.** Changelog: Read-only member cannot run investigations via web, Slack, Teams, API or MCP. Sessions API requires the member role. Whether read-only satisfies that is inferred, not stated. (T: 02 Contradictions 5)
- **C-ENG-58: Personal and service-account keys for MCP.** Changelog says service-account keys support MCP; auth page says MCP keys work only with MCP server and are separate; unclear whether one key serves both. (T: 02 Contradictions 3–4)
- **C-ENG-59: BYOK vs BYOM.** "BYOC or with your own LLM keys (BYOK)" vs "BYOM" in other posts. Unclear whether they are the same option. (T: 07 §Contradictions item 4; 03)
- **C-ENG-60: Customer lists.** Names differ by page (Capital One and Kraken only in a source note; American Express on some pages only). (T: 09 §Contradictions item 8)

### C6. Unknowns (not stated in any source)

- Resolve: an explicit **stop** control for a running investigation (none in the R1 or R2 pages or the MCP tool list).
- Resolve: a named confidence label set and its calibration method for end users.
- Resolve: weights for the "team's past engagement" signal in Adaptive.
- Resolve: how Resolve's deep investigation scales its agent team (number of agents, per-run timeout, retry budget).
- Resolve: how the Live Production Graph and Hivemind store and query data; retention; whether shared learnings leave the org.
- Resolve: what a "Resolve Pro" or "Resolve Pro Fast" base model is.
- Resolve: whether customer data is used to build SRE-1 (only "no training for others" is stated).
- Traversal: whether a named verifier role exists in the product; the verifier function is described only as elimination.
- Traversal: the default LLM, and whether Ultra is generally available.
- Traversal: `wait_seconds` default and the full `mode` enum for MCP.
- Traversal: per-run timeouts, concurrency limits, default Worker limits, organization ceiling value.
- Traversal: Temporal deployment (Cloud or self-hosted), SDK, namespaces, pool sizing, Update and signal names.
- Traversal: the exact IAM and trust-policy requirements (AWS integrations).
- Both: the evaluation harness internals (scorer implementation, judge prompts, dataset sizes beyond those quoted).
- Both: model context windows, token budgets per investigation, and latency SLOs in the contract.

---

## Part D: Functional requirements

Each requirement is atomic and testable. Tag: `[R]` Resolve has it, `[T]` Traversal has it, `[R,T]` both.

### D1. Triggers and entry points

- REQ-ENG-001 The system shall let an admin set each alert filter to Off, Investigate or Handle pages. [R]
- REQ-ENG-002 The system shall default an Investigate-level alert filter to Adaptive mode. [R]
- REQ-ENG-003 The system shall offer Triage, Adaptive and Always deep investigate as selectable modes for an Investigate-level filter. [R]
- REQ-ENG-004 The system shall run a deep investigation for every alert matched by a Handle pages filter, with no mode selection. [R]
- REQ-ENG-005 The system shall apply a change into or out of Handle pages only after an admin clicks Review and apply. [R]
- REQ-ENG-006 The system shall post an investigation reply in the thread of each matching alert in an alert-type Slack or Teams channel. [R]
- REQ-ENG-007 The system shall show a Continue Investigation control on every Triage result that escalates it to a deep investigation. [R]
- REQ-ENG-008 The system shall treat a reply saying "go deeper" in a Triage thread as a chat message and not start a deep investigation. [R]
- REQ-ENG-009 The system shall make a close-or-escalate decision for each paged alert before its deep investigation completes. [R]
- REQ-ENG-010 The system shall escalate a paged alert whenever it cannot support a close with cited evidence. [R]
- REQ-ENG-011 The system shall escalate a paged alert without investigating when the organization's credit limit has been reached. [R]
- REQ-ENG-012 The system shall leave the paging-tool escalation timeout in place as the fallback for any alert with no decision. [R]
- REQ-ENG-013 The system shall record Would close and Would escalate decisions without changing routing in the paging tool. [R]
- REQ-ENG-014 The system shall accept an incident-channel auto-join webhook carrying a channel ID, a channel type of incident, and a bearer token. [R]
- REQ-ENG-015 The system shall match incident channel names against a wildcard pattern in which `*` matches any characters and `?` matches one character. [R]
- REQ-ENG-016 The system shall start an investigation when the agent is invited to a channel whose name matches a configured pattern. [R]
- REQ-ENG-017 The system shall stop reading an incident channel after 96 hours without new messages and show a Resume channel updates control. [R]
- REQ-ENG-018 The system shall join and investigate a newly created channel that matches an auto-deploy rule's naming pattern. [T]
- REQ-ENG-019 The system shall allow at most one Worker per channel or conversation. [T]
- REQ-ENG-020 The system shall cap Worker custom instructions at 5,000 characters and require them for Custom-type Workers. [T]
- REQ-ENG-021 The system shall match Slack channel-join triggers on channel name, topic or description. [T]
- REQ-ENG-022 The system shall match Teams channel-join triggers on channel name or description only. [T]
- REQ-ENG-023 The system shall restrict Slack trigger registration, viewing and deletion to organization admins. [T]
- REQ-ENG-024 The system shall match Slack trigger keyword and sender conditions case-sensitively. [T]
- REQ-ENG-025 The system shall run an MCP investigate call at lightning depth unless the caller sets mode to default. [T]
- REQ-ENG-026 The system shall return the report from an MCP investigate call if it completes within wait_seconds, and otherwise return the session_id. [T]
- REQ-ENG-027 The system shall continue an existing investigation when a caller passes its session_id as follow_up_session_id. [T]
- REQ-ENG-028 The system shall accept thinking_mode values default, lightning, auto, deep and fast, mapping auto and deep to default and fast to lightning. [T]
- REQ-ENG-029 The system shall return the response header X-Traversal-Thinking-Mode stating the requested and resolved depth. [T]
- REQ-ENG-030 The system shall let a caller start an investigation from a problem description with a single tool call that returns a canvas or session identifier. [R]
- REQ-ENG-031 The system shall reply in an alert's thread with a verdict reaction of Address Now, Address Soon or Alert Needs Update. [T]
- REQ-ENG-032 The system shall base an alert verdict on current telemetry, prior investigations, linked tickets and earlier team discussion, not on alert firing frequency. [T]
- REQ-ENG-033 The system shall answer a repeated alert once in full and link each duplicate post to that answer. [T]
- REQ-ENG-034 The system shall let a user switch a session's thinking depth on a follow-up through the depth control or thinking_mode. [T]

### D2. Depth, triage and budgets

- REQ-ENG-035 The system shall run Triage against an attached runbook when one is present and build an impact estimate when none is attached. [R]
- REQ-ENG-036 The system shall produce a Triage outcome of silence, grouping with a similar alert, routing to another team, or continuing to a deeper investigation. [R]
- REQ-ENG-037 The system shall record past-engagement signals for an alert: report views, replies, reactions, mentions, button clicks and follow-up questions. [R]
- REQ-ENG-038 The system shall enforce separate triage and deep-investigation budgets of 250 per hour and 750 per day for triage, and 30 per hour and 100 per day for deep. [R]
- REQ-ENG-039 The system shall charge the deep budget under Adaptive only when Adaptive escalates an alert. [R]
- REQ-ENG-040 The system shall offer a deep-investigation escalation from chat through a Deep Investigation control and the /rca command. [R]
- REQ-ENG-041 The system shall offer the depth options default (scaled to the question's scope) and lightning (quick first pass). [T]
- REQ-ENG-042 The system shall choose depth automatically when the user does not choose one. [T]
- REQ-ENG-043 The system shall let a Worker choose depth per question, from a fast first pass to a full investigation. [T]
- REQ-ENG-044 The product may offer an Ultra depth for the hardest problems (launch post only; not in the API enum). [T]
- REQ-ENG-045 The system shall let an admin choose a model family for each alert rule, chat or task. [R]
- REQ-ENG-046 The system shall run incident investigations on the Pro Fast tier by default. [R]
- REQ-ENG-047 The system shall set a per-response output token budget of at least 16,000 tokens for each agent call. [R]
- REQ-ENG-048 The system shall avoid "be thorough" or "think carefully" instructions in prompts for 4.6-generation models. [R]
- REQ-ENG-049 The system shall let an organization cap spend per run, per team and per organization, and pause a run that hits its per-run limit until a person approves more. [R]

### D3. Hypotheses and parallel testing

- REQ-ENG-050 The system shall generate multiple candidate root-cause hypotheses per investigation. [R,T]
- REQ-ENG-051 The system shall test each hypothesis in parallel against metrics, logs, traces, deploys and code. [R,T]
- REQ-ENG-052 The system shall mark each hypothesis as confirmed, ruled out or traced downstream. [R]
- REQ-ENG-053 The system shall list each ruled-out hypothesis with the evidence that eliminated it. [R,T]
- REQ-ENG-054 The system shall eliminate any explanation that contradicts dependency structure, timing constraints or behavioural baselines. [T]
- REQ-ENG-055 The system shall spawn sub-agents as child tasks, each with its own identifier, budget and cancellation scope. [T]
- REQ-ENG-056 The system shall run analyses dispatched in the same turn in parallel. [T]
- REQ-ENG-057 The system shall collect child-task results at the parent's next decision point without blocking the parent. [T]
- REQ-ENG-058 The system shall organize its investigation team into investigator, verifier and communicator roles. [R]
- REQ-ENG-059 The system shall run a verifier that checks each hypothesis against production evidence before the result is reported. [R]
- REQ-ENG-060 The system shall discard any conclusion that fails verification and not report it as a finding. [R]
- REQ-ENG-061 The system shall allow a verifier to re-run the queries behind a conclusion to reproduce it before the conclusion is stood behind. [R]
- REQ-ENG-062 The system shall give a communicator role the job of posting stakeholder updates while the investigation runs. [R]
- REQ-ENG-063 The system shall let a lead or planner frame the investigation and assign hypotheses to specialised agents. [R]
- REQ-ENG-064 The system shall analyse a failure's upstream and downstream dependency graph in both directions from the symptom across at least ten hops. [T]
- REQ-ENG-065 The system shall distinguish an originating failure from its downstream symptoms. [R,T]
- REQ-ENG-066 The system shall use a shared evidence layer that outlives one session and is readable by agents and engineers. [R]

### D4. Causal chain, evidence and citations

- REQ-ENG-067 The system shall produce one causally consistent root cause with an evidence chain and a remediation path. [T]
- REQ-ENG-068 The system shall produce a causal chain from the root cause to the trigger in which each link cites evidence. [R]
- REQ-ENG-069 The system shall score an answer's causal chain against a reference chain and count a run as passing when the score is at least 0.8. [R]
- REQ-ENG-070 The system shall state the affected scope, operational impact, evidence chain, remediation path, and any missing or contradictory evidence in every explanation. [T]
- REQ-ENG-071 The system shall attach a citation to every finding that opens the underlying metric, log line, deploy, code diff, pull request or topology relationship. [R,T]
- REQ-ENG-072 The system shall show a citation's preview inline on hover and its full detail on click. [R,T]
- REQ-ENG-073 The system shall link each citation to the source platform's underlying data when a source link is available. [R,T]
- REQ-ENG-074 The system shall keep an evidence trail of every query and data point used in an investigation. [R]
- REQ-ENG-075 The system shall let a user pull and edit the source queries behind any finding. [R]
- REQ-ENG-076 The system shall cite file paths and line numbers for every code finding. [R]
- REQ-ENG-077 The system shall expose the evidence behind a report's citations through a read-citation operation. [T]
- REQ-ENG-078 The system shall tie multiple alerts and tickets that share one cause to a single issue record. [R,T]

### D5. Report and result structure

- REQ-ENG-079 The system shall produce a report containing a root-cause summary, a confidence level, supporting evidence, anomalies, a timeline, impact estimation and recommended next steps. [T]
- REQ-ENG-080 The system shall produce a report with sections What happened, Root cause, Key evidence and Recommendations, adapting section structure to the content. [R]
- REQ-ENG-081 The system shall produce a structured incident report containing Root Cause Analysis, Causal Timeline and Impact Assessment. [R]
- REQ-ENG-082 The system shall label each root-cause analysis and alert assessment with High, Medium or Low confidence. [T]
- REQ-ENG-083 The system shall show a hover explanation for the confidence label that states it reflects data completeness rather than certainty. [T]
- REQ-ENG-084 The system shall flag a Low-confidence result as requiring human confirmation. [T]
- REQ-ENG-085 The system shall present an investigation's hypotheses, including ruled-out ones, in the report. [T]
- REQ-ENG-086 The system shall store each report section as versioned content with a version identifier and creation time. [R]
- REQ-ENG-087 The system shall report resolution milestones: first hypothesis, converged root cause, and investigation end, each with elapsed seconds that exclude time waiting on a human. [R]
- REQ-ENG-088 The system shall mark resolution milestones as measured only when they are derived from report revision history. [R]
- REQ-ENG-089 The system shall label recommendations as suggestions and run no action unless the connection has write access and the action policy allows it. [T]
- REQ-ENG-090 The system shall draft a post-mortem containing a summary, a timeline, a five-whys root-cause analysis, a comparison of its initial analysis with the final root cause, and suggested alerts and tests. [T]
- REQ-ENG-091 The system shall post a post-mortem draft when the incident channel reaches agreement that the incident is resolved. [T]
- REQ-ENG-092 The system shall let a user request a post-mortem by mentioning the agent in the channel or from the web app. [T]
- REQ-ENG-093 The system shall render visuals of kind health board, trend card, comparison board, timeline report, topology map or alert noise board. [T]
- REQ-ENG-094 The system shall show visuals as static content that can be expanded in the web app and posted as images in chat. [T]
- REQ-ENG-095 The system shall colour visual status green for good, orange for watch and red for act. [T]
- REQ-ENG-096 The system shall post the investigation summary into the same thread as the triggering message. [R,T]
- REQ-ENG-097 The system shall keep an incident channel's agent summary current and pin it when the pins write scope is granted. [R]
- REQ-ENG-098 The system shall include a link to the full investigation in the web app in every chat-platform report. [T]
- REQ-ENG-099 The system shall include a feedback control on every chat-platform report. [T]
- REQ-ENG-100 The system shall include a memory proposal card in a chat thread when the agent proposes to remember something. [T]

### D6. Follow-up, steering, stop and re-investigation

- REQ-ENG-101 The system shall continue an investigation when a user asks a follow-up in its thread or web session. [R,T]
- REQ-ENG-102 The system shall run a follow-up on another person's investigation or a failed investigation in the requester's own copy. [T]
- REQ-ENG-103 The system shall start a new investigation, not a follow-up, when the analysis time window changes. [T]
- REQ-ENG-104 The system shall not meter a follow-up as a new investigation. [T]
- REQ-ENG-105 The system shall offer a steer control in the investigation view for sending new context into a running investigation. [R]
- REQ-ENG-106 The system shall accept new context from a human, a Worker, an MCP client or a parent agent while an investigation is running. [R,T]
- REQ-ENG-107 The system shall apply new context at the next step boundary, where no step is in flight. [T]
- REQ-ENG-108 The system shall return synchronously whether a steering or stop command was accepted, or whether the run was already stopping or writing its conclusion. [T]
- REQ-ENG-109 The system shall cancel all in-flight work, propagate cancellation to child tasks, release the sandbox, close the transcript, notify watchers, and finalize with the findings so far when a stop is issued. [T]
- REQ-ENG-110 The system shall keep a stopped investigation available for follow-ups. [T]
- REQ-ENG-111 The system shall not stop a running investigation when a usage limit is reached; it shall only block new investigations. [T]
- REQ-ENG-112 The system shall let a user re-run the same alert with current knowledge through a Reinvestigate action. [R]
- REQ-ENG-113 The system shall record thumbs-up and thumbs-down feedback against each investigation. [R,T]
- REQ-ENG-114 The system shall record, when feedback is thumbs-down, the user's description of what was wrong. [R]
- REQ-ENG-115 The system shall clear a Worker's active schedules when the Worker is stopped, and keep its activity feed and scratchpad readable. [T]
- REQ-ENG-116 The system shall keep a stopped Worker answering @mentions. [T]
- REQ-ENG-117 The system shall let a Worker be restarted with its previous type and instructions from the deploy form. [T]
- REQ-ENG-118 The system shall expire an action-approval request after one hour and require the proposal to be made again. [T]
- REQ-ENG-119 The system shall run an approved action exactly as proposed and shall not alter its parameters after approval. [T]
- REQ-ENG-120 The system shall prevent service accounts from approving action requests. [T]
- REQ-ENG-121 The system shall require an action-approval step for a PagerDuty action proposed by a Worker or service account even when its policy is Always allow. [T]
- REQ-ENG-122 The system shall reject a write to a code repository from the investigation engine by default and permit it only when explicitly granted. [T]
- REQ-ENG-123 The system shall show a proposed fix with its action, reason, risk level, duration and whether it can be reverted. [R]
- REQ-ENG-124 The system shall confirm recovery against live signals, and verify that the alerts the incident raised have stopped, before closing an incident. [R,T]
- REQ-ENG-125 The system shall verify a proposed code fix in staging, with an investigation, before production when the Actions feature is enabled. [T]
- REQ-ENG-126 The system shall order remediation so that a failed deployment is rolled back before any code fix is proposed. [T]
- REQ-ENG-127 The system shall keep an audit trail of every action with its reasoning, evidence and requester. [R,T]

### D7. Runtime, durability and state

- REQ-ENG-128 The system shall run each investigation loop as a durable workflow whose event history another worker can replay to resume. [T]
- REQ-ENG-129 The system shall run each model call and each tool call as a separately retryable unit with its own timeout. [T]
- REQ-ENG-130 The system shall clear a partially completed step's written rows before a retry rebuilds that step. [T]
- REQ-ENG-131 The system shall store message history, evidence, analysis results and sandbox assignment in a durable ledger that any worker can read to resume. [T]
- REQ-ENG-132 The system shall wake a dormant Worker workflow on a channel signal, a schedule or a timer. [T]
- REQ-ENG-133 The system shall run each Worker schedule with the Worker's full channel context. [T]
- REQ-ENG-134 The system shall expire a recurring schedule that runs more than once a day between 12 hours and 3 days after its first run, depending on frequency. [T]
- REQ-ENG-135 The system shall not expire daily, less frequent or one-time schedules. [T]
- REQ-ENG-136 The system shall keep a background task durable across restarts, with its sandboxed filesystem and memory, and resume it from standby. [R]
- REQ-ENG-137 The system shall manage context by deciding what to retrieve, what to compress and what to omit at each step. [R,T]
- REQ-ENG-138 The system shall persist each investigation session's status as one of running, idle, follow_up_running, failed or cancelled. [T]
- REQ-ENG-139 The system shall require the identity that owns a session to send its follow-ups. [T]
- REQ-ENG-140 The system shall give each chat an owner of either Me or Organization. [R]
- REQ-ENG-141 The system shall search organization and team knowledge together and prioritise team guidance when it is a closer match. [R]
- REQ-ENG-142 The system shall use a runbook linked to an alert rule in full and retrieve an unlinked runbook by relevance. [R]
- REQ-ENG-143 The system shall keep an investigation running on the version of knowledge it started with. [T]
- REQ-ENG-144 The system shall require a person to approve every memory or knowledge proposal before it takes effect. [R,T]
- REQ-ENG-145 The system shall turn an engineer's correction into a reusable skill or knowledge item that any agent can retrieve. [R,T]
- REQ-ENG-146 The system shall validate a knowledge change through the same eval pipeline used for the agent. [R]

### D8. World model, causal indexing and shared memory

- REQ-ENG-147 The system shall maintain a live model of services, dependencies, deploys, baselines and change history built from telemetry and code. [T]
- REQ-ENG-148 The system shall rebuild its live model as telemetry arrives and as changes are deployed. [T]
- REQ-ENG-149 The system shall keep the live model without a hand-maintained configuration database. [T]
- REQ-ENG-150 The system shall reduce routine log records to a pattern, a count and a baseline rate. [T]
- REQ-ENG-151 The system shall keep deviating records at full fidelity, with the change, its size and the first upstream service to move. [T]
- REQ-ENG-152 The system shall run telemetry reduction inside the customer's boundary before any reasoning step, and send only the reduced fraction outward. [T]
- REQ-ENG-153 The system shall query the customer's observability systems at runtime and not retain raw data beyond active investigations. [R]
- REQ-ENG-154 The system shall maintain a shared memory across agents that persists learnings from past investigations. [R]
- REQ-ENG-155 The system shall store, for each investigation, the hypotheses tested, the evidence considered and the reasoning chain as a reviewable record. [R,T]
- REQ-ENG-156 The system shall add each finished investigation's findings to the live model. [T]
- REQ-ENG-157 The system shall ingest code and change history from configured source repositories to inform the model. [R,T]
- REQ-ENG-158 The system shall use read-only access to every observability source by default. [R,T]
- REQ-ENG-159 The system shall support customer-managed or self-hosted models through a bring-your-own-model option. [T]
- REQ-ENG-160 The system shall let the customer choose inference provider: managed default, private gateway, or hosted in the customer's cloud account. [T]
- REQ-ENG-161 The system shall run LLM calls under zero-data-retention agreements with providers. [T]
- REQ-ENG-162 The system shall not use customer data to train models that serve other customers. [R,T]
- REQ-ENG-163 The system shall serve a model post-trained on one customer's data only to that customer. [T]

### D9. Models, routing and own model

- REQ-ENG-164 The system shall route each step of an investigation to a model chosen for quality, latency and cost. [R,T]
- REQ-ENG-165 The system shall route each subtask to the strongest available model for that subtask. [T]
- REQ-ENG-166 The system shall re-match tasks to models when a new frontier model is released, and run evals before adoption. [R,T]
- REQ-ENG-167 The system shall publish list prices per million input, output, cache-write and cache-read tokens for each tier. [R]
- REQ-ENG-168 The system shall bill a run by the tokens it uses and show its cost on the run. [R]
- REQ-ENG-169 The system shall express a billing unit (Resolve Unit) as one dollar of usage at published token rates. [R]
- REQ-ENG-170 The system shall train its own model SRE-1 as a 27-billion-parameter dense open-weights model with reinforcement learning. [R]
- REQ-ENG-171 The system shall train its own model's base from released open weights (Qwen3.8-27B in the launch post). [R]
- REQ-ENG-172 The system shall grade SRE-1 training outputs with a judge drawn at random from an ensemble of 13 judges across providers. [R]
- REQ-ENG-173 The system shall correct the model only at the steps where it made a mistake during training. [R]
- REQ-ENG-174 The system shall pin each training tool's data to the time before the alert fired. [R]
- REQ-ENG-175 The system shall build an answer key for each training incident from raw evidence using a multi-agent system. [R]
- REQ-ENG-176 The system shall randomise tools and budgets during training. [R]
- REQ-ENG-177 The system shall run several investigations per case and merge them, reporting pass rate and cost multiple. [R]
- REQ-ENG-178 The system shall let accuracy increase with added inference compute through ensembles. [R]
- REQ-ENG-179 The system shall, on a model-selection decision, evaluate the candidate on live production cases. [R,T]

### D10. Evaluation and accuracy measurement

- REQ-ENG-180 The system shall run an eval set against every change to an agent before the change ships. [R,T]
- REQ-ENG-181 The system shall reject a change to a critical-path agent that regresses quality, costs materially more, becomes slower, or ignores a better available model. [R]
- REQ-ENG-182 The system shall convert a customer-reported bad investigation into an evaluation case after a quality check. [R]
- REQ-ENG-183 The system shall score investigations against a verified root cause taken from a human incident record. [R,T]
- REQ-ENG-184 The system shall have a human grader score investigation output without seeing the system's answer. [T]
- REQ-ENG-185 The system shall recalibrate its scorer against experienced engineers' judgements on a regular cycle of three to four months. [R]
- REQ-ENG-186 The system shall report pass rate over repeated runs with a 95 percent confidence interval. [R]
- REQ-ENG-187 The system shall score root-cause quality in tiers from exact root cause to misleading, giving no credit to a confident wrong answer. [T]
- REQ-ENG-188 The system shall give full credit only when an answer is both correct and highly confident. [T]
- REQ-ENG-189 The system shall define accuracy as output that produces the steps to remediate the incident. [T]
- REQ-ENG-190 The system shall judge pairwise investigation quality blind, with five votes per pair and a majority deciding, and report Elo centred at 1500. [T]
- REQ-ENG-191 The system shall measure latency from alert to correct root cause as a separate eval dimension. [R,T]
- REQ-ENG-192 The system shall treat "able to say it does not know" as a passing behaviour when evidence is missing. [R]
- REQ-ENG-193 The system shall evaluate whether a stated confidence matches observed correctness (calibration). [R]
- REQ-ENG-194 The system shall run a new model through the eval set within about a day of its release. [R]

### D11. Latency and first-answer targets

- REQ-ENG-195 The system shall return a first insight within a couple of minutes of an alert. [R]
- REQ-ENG-196 The system shall return a root-cause answer within a few minutes for a typical investigation. [R]
- REQ-ENG-197 The system shall return a first-pass answer to an agent-to-agent MCP call within about 30 seconds to two minutes. [T]
- REQ-ENG-198 The system shall let an MCP client check status and fetch the report of a running investigation by session identifier. [T]

### D12. Governance hooks for the engine

- REQ-ENG-199 The system shall set each action to one of run, ask first or never run, for the whole organization. [T]
- REQ-ENG-200 The system shall let write-capable actions for new tools start in a needs-approval state. [R]
- REQ-ENG-201 The system shall allow an approved action only when the approver can run investigations and use the connection the action needs. [T]
- REQ-ENG-202 The system shall keep the Worker's visibility to chat members only in private group chats and private channels in hosted deployments. [T]
- REQ-ENG-203 The system shall match users to chat members by email address when checking Worker visibility. [T]
- REQ-ENG-204 The system shall not use a Worker's channel instructions to override the system's security guardrails or evidence and citation rules. [T]
- REQ-ENG-205 The system shall let an admin set a usage cap for each Worker mode, with daily and cycle limits, and block new investigations when either is reached. [T]
- REQ-ENG-206 The system shall check the organization-wide limit and the member's limit before starting an investigation, and start it only if both have usage available. [T]
- REQ-ENG-207 The system shall keep a Worker running and answering from existing investigations while it is at its limit. [T]
- REQ-ENG-208 The system shall warn a channel when a Worker is approaching its limit. [T]
- REQ-ENG-209 The system shall exclude a Traversal member's personal limit from auto-triggered and Worker-triggered investigations. [T]
- REQ-ENG-210 The system shall allow a limit to be set below current usage, with new investigations blocked until the limit is raised or the cycle resets. [T]
- REQ-ENG-211 The system shall treat a 0 limit as blocking all new usage covered by it and an Unlimited limit as removing it. [T]
- REQ-ENG-212 The system shall send a usage alert email at each configured threshold at most once per usage window. [T]

### D13. Output channels and integrations for the engine

- REQ-ENG-213 The system shall post a Slack or Teams report with citations linked to observability sources and a link to the web app. [T]
- REQ-ENG-214 The system shall post a Teams report without a feedback option or memory card unless those are enabled for Teams. [T]
- REQ-ENG-215 The system shall keep the agent's replies to incident channels limited to mentions when proactive posting is turned off. [R]
- REQ-ENG-216 The system shall honour a "stop posting updates" request in an incident channel for that incident only. [R]
- REQ-ENG-217 The system shall let "mute updates for everyone" silence all proactive posts in a channel while still answering mentions. [R]
- REQ-ENG-218 The system shall send each Primary On-call decision to the alert thread with the outcome, who was paged, reason, evidence and feedback buttons. [R]
- REQ-ENG-219 The system shall send a daily digest of closed and escalated pages to current on-call engineers at 09:00 Pacific by default. [R]
- REQ-ENG-220 The system shall export investigations with their decision as CSV from the On-call and Investigations page. [R]
