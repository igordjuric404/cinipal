# End-user workflows and use cases

Scope: how an engineer, on-call responder, incident commander, or service owner uses Resolve AI and Traversal day to day. Covers alert triage and Primary On-Call (Alert Workers), incident co-pilots (Incident Workers and incident channels), postmortems, remediation and Actions/self-healing, Tasks/background agents/schedules, Issues, change and release risk (PR review, deploy watch), production Q&A, Apps and visuals, Custom Workers and custom agents, and the Worker feature set.
Sources are the 19 synthesis inputs in `docs/product/research/` (9 Resolve, 10 Traversal). Both products are vendor-documented; most numbers are vendor claims and are labelled where the source labels them. Where the two products or two pages of one product disagree, both versions are kept and flagged in Part C.
Each workflow is written as numbered steps with what the user sees. Items marked **[vendor claim]** are not independently verified in the inputs.

**Citation key.** R01 = resolve-01-core-workflows.md; R02 = resolve-02-governance-security-surfaces.md; R03 = resolve-03-satellite-infra-code-integrations.md; R04 = resolve-04-observability-paging-knowledge-integrations.md; R05 = resolve-05-site-product-1.md; R06 = resolve-06-site-product-2.md; R07 = resolve-07-blog-1.md; R08 = resolve-08-blog-2.md; R09 = resolve-09-blog-3-news-webinars.md; T01 = traversal-01-using-traversal.md; T02 = traversal-02-api-and-changelog.md; T03 = traversal-03-architecture-setup-security.md; T04 = traversal-04-integrations.md; T05 = traversal-05-site-product.md; T06 = traversal-06-blog-1.md; T07 = traversal-07-blog-2.md; T08 = traversal-08-blog-3.md; T09 = traversal-09-blog-4.md. Section numbers refer to the section headings in each input file.

---

## Part A — Capability tree

### A1. Alert triage and on-call (Primary On-Call / Alert Workers)

#### A1.1 Routing alerts to the agent: alert filters and levels

**Resolve: alert filters with three levels** (R01 §2.2–2.3, §3.4; R04 §0.3)
- Setting location: Team > **Settings** > **On-call and Investigations** > **Alerts** > **Add filter**. Existing filters are listed.
- A filter is a set of conditions on a team's alerts (example condition: `severity is critical`; the preview counts matches, e.g. "41 in last 24 h").
- Levels:

| Level | What Resolve does | Investigation mode | Paged engineer |
|---|---|---|---|
| **Off** | Ignores the alerts. | None | Paged as usual |
| **Investigate** | Investigates each alert. | Adaptive (default), Triage, or Always deep investigate (chosen per filter) | Still paged as usual (trust-building) |
| **Handle pages** | Pages go to Resolve first; engineer paged only if Resolve escalates. | Always deep investigation (no mode choice) | Paged only on escalation or timeout |

- Moving a filter into or out of **Handle pages** is a *pending* change until someone clicks **Review and apply**. Resolve shows the changes it will make in the paging tool, or the changes to make by hand (R01 §2.3, §3.4 step 4).
- Deleting a Handle-pages filter first moves it to Off as a pending change; it can be deleted once applied (R01 §3.9).
- Attaching runbooks to the alerts a filter matches is done through the Knowledge Setup Guide (R01 §2.2).
- Alerts can be segmented by team and filtered on the Alerts tab; the example in the guide is 188 alerts in 24 h versus 39 investigations (R01 §2.1).

**Resolve: routing pages from a paging tool** (R01 §3.5; R04 §0.3, §3.1)
- Connected paging tools with Primary On-Call: Datadog On-Call, incident.io, PagerDuty, Rootly, Splunk On-Call (R01 §3.3; R04 §0.3). Grafana IRM paging exists as an integration (R04 §3.2); PagerDuty and Splunk On-Call are "read access only" under the R04 §3.3 heading (see Part C).
- Per-vendor routing: Resolve is inserted as the first step of the escalation policy/path, followed by a copy of the existing steps. Examples: Datadog "escalation policy has Resolve as its first step" (R04 §3.1.1); PagerDuty uses an escalation level with a fallback delay (R04 §3.1, per-vendor block); Rootly adds "a path in front of each path of the policy, for the filter's conditions" (R04 §3.1, per-vendor block); incident.io creates an escalation path named `Resolve first` (R04 §3.1, per-vendor block).
- The routing change is applied with **Review and apply** and confirmed with a button named for the choice, for example **Confirm and enable Handle pages** on Datadog and Rootly (R04 §0.3).
- A filter can route pages only when the paging tool sends every label the filter names (R01 §3.5).

**Resolve: auto-investigation from a Slack/Teams alert channel** (R01 §2.7)
1. Connect App for Slack or App for MS Teams.
2. Open **Slack channels** and add the channel the alerts land in.
3. Set the channel type to **Alert**.
- Any alert in that channel matching a filter with auto-investigation gets an automatic reply in the alert thread (R01 §2.7; R01 §3.10).

**Traversal: Alert Workers (public beta)** (T01 §3.5; T02 [83], [76], [82]; T05 §3.1.1)
1. Deploy an Alert Worker onto an alert channel (console, `/traversal worker start` → **Alerts**, or auto-deploy). Alert Workers are "Public beta. Contact a representative for access" (T01 §3.2).
2. The Worker "triages every alert" in the channel. Its Slack/Teams output is a reply in each alert's own thread plus a reaction carrying the verdict (T01 §3.5.1).
3. Scope/policy is set in plain English via custom instructions; no regex or rules file. Example instruction: "Only escalate Sev1 and Sev2 alerts. Ignore staging unless it affects a customer test. Always run a fresh investigation for payments-api, and tag the payments on-call when an alert affects checkout." (T01 §3.5.4; T06 post 16 gives the other examples "only page me on Sev1 and Sev2", "ignore anything from staging", "always tag the payments on-call if it mentions payments-api").
- Channel-level toggle: Settings > Channel management > per-channel **Alert Intelligence** on/off and custom instructions (T02 [65], [70]).

**Traversal: Alert Intelligence (earlier feature, same lineage)** (T02 [83], [82]; T07 §1; T06 post 16)
- Replies to every alert in the watched Slack channels with an assessment: urgency and why, and for noisy alerts how to tune them. No tagging needed (T02 [83]).
- Caches: if a new alert shares a root cause with an already-investigated one, the finding is reused (T02 [83]).
- Alert Workers "replace the earlier Alert Intelligence feature" (T01 §3.2).

#### A1.2 Investigation depth per alert

**Resolve: modes** (R01 §2.4–2.6; R07 "How to delegate your on-call workload")
| Mode | Behaviour (as stated) | Use for |
|---|---|---|
| **Triage** | Single-agent impact read. Follows the team's runbook or builds one on the fly to determine impact. Summarises and pauses. Anyone can escalate at any time. | High-volume low/medium alerts |
| **Adaptive** (default) | Weighs impact, runbook findings, and past engagement; decides effort. Starts as Triage, escalates to deep investigation when signals justify. | "Not sure where to start?" |
| **Always deep investigate** | Thorough multi-agent investigation, multiple theories in parallel; can use write tools based on findings. | Critical or P0 alerts, complex migrations |

- Triage output decisions (blog): silence, group with a similar alert, route to a different team, or continue with an exploratory investigation; includes impact assessment and blast radius; "Low-severity alerts are dismissed" (vendor claim) (R07 "How to delegate", R08 B5).
- Adaptive "past engagement" signals: viewing the report in the UI, reacting, replying in-thread, @-mentioning Resolve, clicking buttons such as **Continue Investigation**, asking follow-ups (R01 §2.5).
- Example: a silenced disk-space warning that fires nightly during backups may be learned as not needing deeper investigation (R01 §2.5).
- Shaping Adaptive: attach a runbook; put decision criteria in the runbook, with the keywords "deep investigation", "RCA", "/rca" named as directing action; or set the filter to Always deep investigate (R01 §2.5).
- Escalating a Triage: click **Continue Investigation**. Replying "go deeper" in the Triage thread continues as a chat, not a deep investigation (R01 §2.6; R01 §5.5).
- Escalation works regardless of the alert's configured mode (R01 §2.6).
- Customer impact: Triage tries to determine impact and blast radius; best with a runbook that names SLOs, critical user journeys, or dashboards (R01 §2.6).

**Traversal: verdicts and depth** (T01 §3.5.2, §2.1.2)
- Alert Worker verdicts (shown as reactions and in-thread replies):

| Verdict | Meaning |
|---|---|
| **Address Now** | Active impact on users or product now. On-call should act, route to owning team, or escalate. |
| **Address Soon** | Real problem without user-facing impact yet (tech debt, resource pressure, internal issue). |
| **Alert Needs Update** | System healthy and alert at fault; where data supports it, names the specific tuning fix. |

- A verdict is based on current telemetry, prior investigations, linked tickets, and earlier team discussion. It is **not** based on how often the alert fires (T01 §3.5.2).
- Repeat alerts: if an alert repeats already-worked-out material, the Worker says so and links to the earlier work (T01 §3.5.2).
- Duplicate monitor fires: the Worker responds once in full and links the duplicates to it (T01 §3.5.5).
- Depth labels: `default` (thorough) vs `lightning` (quick first pass; suits Workers and agent-to-agent MCP) (T01 §2.1.2). Web composer labels appear as **Default** / **Lightning**; older mockups use "Fast Mode" / "Deep Mode" and "Fast"/"Auto" dropdowns (T05 §2.6).

#### A1.3 Escalation decisions (Primary On-Call)

**Workflow WF-A1-01: a page arrives and Resolve decides** (R01 §3.1, §3.6; R05 §3.2; R06 §8.1)
1. The alert pages through the paging tool. Resolve is paged first, ahead of the rotation (R01 §3.1).
2. Resolve starts a deep investigation and makes an escalation decision right away. The decision does not wait for the investigation to finish (R01 §3.1).
3. Decision outcomes the user sees:

| Outcome | What happens | Paged engineer |
|---|---|---|
| **Closed** | Resolve closes the page. | No one |
| **Escalated** | Engineer paged immediately with reason and evidence. | On-call engineer |
| **Would close** | Trust-building equivalent of Closed. Nothing changes in the paging tool. | Engineer paged as usual |
| **Would escalate** | Trust-building equivalent of Escalated. Nothing changes in the paging tool. | Engineer paged as usual |
| No decision | Policy timeout moves the page to the rotation. | Engineer |

4. The deep investigation continues in full whichever way the decision went; its root cause is tracked as an Issue (R01 §3.1).
5. The decision record shows **Why it closed** / **Why it escalated** in plain language, the evidence (each with a citation), and timing (when Resolve decided and how long after the alert fired) (R01 §3.6).
6. Vendor timeline mockup: 0:00 page fires, Resolve takes it first; 0:50 decision made ("Close, mitigate, or escalate"); 5:00 "Your escalation window. No decision yet? Your engineer is paged as usual." (R05 §3.2; R06 §3.2). Stat tiles: 50s average time to decision, 80% of pages handled without paging, 95% investigation accuracy, all [vendor claim].
7. Escalation package on escalate: root cause, evidence, current assessment and a proposed fix or next step to approve (R05 §3.3; R09 "Primary On-call (product)").

**Workflow WF-A1-02: trust building (shadow) before handing over the pager** (R01 §3.4 steps 2–3, §3.9; R05 §4.5; R06 §3.7)
1. Connect the paging tool and send a test event where supported; check the connection health checks on the **Integrations** page (R01 §3.4 step 1).
2. Turn on auto-investigations for paging alerts: filter set to **Investigate**. The engineer is still paged as usual.
3. Review decisions in the alert thread, the daily digest, or the On-call & Investigations page. Start with every **Would close** (a wrong close is the most important error to catch). Expect many **Would escalate** at first, because default criteria are general and escalation is the safe default (R01 §3.4 step 3, §3.8).
4. Leave feedback and tune criteria (see A1.5).
5. Switch the filter from **Investigate** to **Handle pages**, then **Review and apply** (R01 §3.4 step 4).
6. Warning in the source: do not set a filter to Handle pages before reviewing its decisions (R01 §3.4).
- Vendor pitch: "Two weeks from shadow mode to taking live alerts" [vendor claim] (R05 §0/§3.7; R06 §1.1); "Shadow first, then live per alert" (R06 §3.7).
- Shadow mode as a vendor product statement: "ResolveAI shows what it would do on every alert. Production stays untouched." Stated as coming first in the adoption model (R05 §4.5).
- Trust-building duration is not stated (R01 §17.2).

**Workflow WF-A1-03: no decision in time / Resolve does not act** (R01 §3.9)
1. If Resolve does not decide in time, the escalation policy timeout moves the page to the next level (the engineer).
2. If investigation fails or cannot start, Resolve writes nothing to the page and the timeout moves it on.
3. If Resolve cannot reach the paging tool to escalate, the timeout still runs.
4. If a close fails in the paging tool, Resolve escalates instead.
5. An acknowledged, resolved, or reassigned page is left alone; Resolve does not override a person.
- Timeout length is not stated in Resolve docs. Per-vendor fallback: Datadog "moves to the next step", PagerDuty "delay on Resolve's escalation level", Splunk On-Call hand-off to existing policy after fallback timeout, incident.io acknowledgement timeout on Resolve's level (R04 §3.1 lines on Fallback).

**Workflow WF-A1-04: how a close is done** (R01 §3.9)
- Team > **Settings** > **On-call and Investigations** > **Integration & Notifications** > **How Resolve responds**:

| Option | Effect | Default |
|---|---|---|
| **Resolve alert group** | Resolve closes the page | Yes |
| **Acknowledge only** | Resolve acknowledges; the rotation resolves it | No |

- Also in that page: **Post decisions to your paging system** (off by default; writes a note stating decision and reason in the paging tool) (R01 §3.10).
- Vendor FAQ (R05 §3.8): "Does this replace my on-call rotation?" — Resolve joins the rotation as primary on-call; engineers make the final call on high-severity issues.

**Traversal: paging and on-call** (T05 §3.1.1; T01 §3.5.5)
- Traversal does not page people or change routing unless write access is given and action policies allow. Silencing a Grafana alert is **Always allow** by default (T01 §3.5.5; T01 §4.4 table).
- PagerDuty actions need a person behind them: when a Worker or service account asks, Traversal proposes it for approval even under Always allow (T01 §4.4 notes).
- Traversal's marketing says Workers "never touch your alerting, paging, or routing on its own" (T05 §4.3, T08 "Managing Production Incidents in Slack").

#### A1.4 Feedback and tuning on decisions

**Resolve: feedback surfaces** (R01 §3.8)
| Surface | What the user sees |
|---|---|
| Resolve UI | Thumbs up/down on the decision. Then: **Was Resolve's response correct?** (**Looks right** / **Needs work**); **Should Resolve have paged a human?** (**Yes** / **No**); optional comment. |
| Slack | **Right call** / **Wrong call** buttons in the alert thread (same two questions as the UI form). |
| Slack criteria proposal | Select **Propose a decision-criteria change**; Resolve replies in a separate thread with the change. **Approve** saves a new revision; **Adjust** asks for a different change; **Reject** leaves criteria unchanged. Approval needs the same role as editing criteria. |
| MS Teams | Feedback form on the thread with the two questions. No criteria-proposal flow described for Teams. |

- Feedback alone does not change criteria (R01 §3.8).
- Tuning procedure: review Would closes first; review Would escalates the team disagrees with; give feedback (say why a person was needed for a wrong Would close; say what made the page safe to close for an unneeded Would escalate); add repeated patterns to criteria; check the next few days (R01 §3.8).
- Analytics > Feedback shows all thumbs up and down across investigations (R01 §2.8).
- Reinvestigate: the **⋯** menu on a report has **Reinvestigate alert** (default option), re-running the same alert with updated knowledge (R01 §2.8, §15).

**Resolve: tuning accuracy loop** (R01 §15)
1. Start from an investigation with a known root cause (ideally an older auto-investigated alert, e.g. CPU Utilization High).
2. Give feedback: thumbs up if the root cause matches; thumbs down with a description otherwise. "Track this investigation" follows it through iterations.
3. Find the gap: missing integration, mis-scoped query (e.g. wrong log index), or missing guidance.
4. Update knowledge or integrations (sample query, dashboard guidance, docs, skill, or connect a source).
5. **⋯** > **Reinvestigate alert**; thumbs up to lock a win, otherwise repeat. Vendor claim: accuracy "climbs steadily over time".

**Traversal: correcting a verdict** (T01 §3.5.5, §2.1.6)
- Reply `@Traversal` in the alert thread with a correction; the Worker re-investigates when the new context changes the picture (T01 §3.5.5).
- Investigation feedback option exists in Slack (thumbs/feedback) (T01 §8.6); feedback "so Traversal can learn over time". Teams output does not list a feedback option; "unclear whether those exist in Teams" (T01 §9.5).

#### A1.5 Dedupe, grouping, and alert noise

**Resolve** (R01 §7.2; R07 "How to delegate"; R09 "Primary On-call (product)")
- Alerts and investigations that share a cause are linked to one **Issue**. Duplicates collapse: "The alert that fires every Tuesday ... becomes one piece of work" (R09 §2.2).
- Example: "It knows this is the 14th benign episode of ALT-0247 and ties repeat pages to one issue" (R05 §3.6).
- On-call summary groups alerts by Issue when that summary is enabled (R01 §7.4).
- Alert correlation vs investigation: "Alert correlation groups related alerts. Resolve investigates them" (R05 §3.8).

**Traversal** (T01 §3.5.2, §3.5.5; T05 §3.1.2; T06 post 16; T07 §1)
- Noise filters count how often an alert fires; Alert Workers investigate why it fired (T01 §3.5.5).
- Alert channels run at high volume: the Worker reuses prior work instead of investigating again (T01 §3.5.2).
- Example grouping: "Grouped into one thread; not paging anyone" for a weekday warm-up spike that fired at the same time on 31 of the last 31 weekdays (T05 §3.1.2).
- Alert Intelligence design: "Alerts are analyzed independently and concurrently"; each evaluated alert visible with why it was or was not escalated (T07 §1).
- The Workers console shows fleet status rows; a channel with "214 fires today, all node-pressure flaps during autoscale... grouped into one thread" is the mockup example (T05 §3.1.1).

#### A1.6 Alert tuning (fixing noisy definitions)

**Traversal: Tune Alert Definition** (T02 [76]; T05 §3.1.3)
1. An alert flagged as noise by Alert Intelligence shows a **Tune Alert Definition** button in its response.
2. Clicking it drafts an updated alert definition that stops the alert firing on non-issues; it is ready for review and apply (T02 [76]).
3. Mockup: `#alerts-checkout`, 14 fires, 11 from `checkout-latency` flapping around 750 ms. Draft change `> 750ms for 1m -> > 900ms for 10m`. Claim: "Backtested on 90 days: still catches all 3 real incidents this quarter." Buttons **Review** and **Approve**. Approved by a named person; worker then says "Applied" and expects ~11 fires/day to drop to about one a week (vendor mockup).
4. Applying the drafted definition happens in the monitoring tool after review; the inputs do not say which Actions policy governs it.
- Alert summary report: `/traversal alert-summary` in any alert channel generates an insights report over a chosen period (what fired, how often, what is worth attention), classifying fires as **Address Now**, **Address Soon**, **Improve the Alert** (T02 [82]).

**Resolve** (R07 "How to delegate" Knowledge updates; R09 §3.3)
- Alert tuning is a roadmap item: "alert tuning" listed for future background-agent tasks (R07 "Background agents"/"Roadmap stated").
- Knowledge updates after an investigation are proposed as reviewable diffs; every change passes a human review gate (propose, review, merge) (R07 "Knowledge updates").
- Background-agent tuning: "corrections, false-positive pushback and threshold changes apply on the next run" (R07 "Creation and tuning").

#### A1.7 Alert ingestion and modes for Resolve

- Alert webhook pattern (generic): Resolve receives alerts through alert webhooks; Alertmanager and Splunk alert webhooks; vendor-specific summary (R04 §2.1–2.4).
- Grafana alert webhook (Grafana to Resolve) is documented in R03 §12.4.
- Choose per-service/severity scope of alerts the agent watches; choose channels (Slack, MS Teams, own agents) (R07 "Alert intake and modes").
- Surfaces for triggering and reading: Slack, MS Teams, Resolve UI, CLI, and own agents over MCP (R07 "Alert intake and modes").


### A2. Incident co-pilot (incident channels, Incident Workers)

#### A2.1 Getting into the incident

**Resolve: how Resolve finds incident channels** (R01 §4.2; R01 §4.3 MS Teams)
- Prerequisites: App for Slack installed; the user is admin in Resolve (R01 §4.2).
- Set-up page: Incident channels (`agent.resolve.ai/admin/incidents`) > **Set up**. Turn on one or both methods:
  - **Auto-join webhook** (recommended when the incident tool creates the channel: PagerDuty, incident.io, Rootly, custom Slack bot). Public channels.
    1. Click **Create webhook**; copy URL and token. **The token is shown only once.**
    2. In the incident tool, add a step after channel creation: `POST <webhook URL>` with `Authorization: Bearer <webhook token>`, `Content-Type: application/json`, body `{"channelId": "C1234567890", "channelType": "incident"}`. `channelId` is the Slack channel ID, not the name. Store the token in the incident tool's secrets.
    - A 409 response means the Slack workspace declined the `channels:join` scope; the incident tool must invite `@Resolve` before calling the webhook (R01 §4.6).
  - **Channel name pattern** (channels people create and invite `@Resolve` to, including private channels). Inviting Resolve to a matching channel starts an investigation. `*` = any characters, `?` = one character.

| Pattern | Matches (example) |
|---|---|
| `inc-*` | `inc-2291-checkout-errors` |
| `*-sev?` | `payments-latency-sev1` |
| `inc-*-sev-*` | `inc-0412-sev-2-login` |

- Private Slack channels: apps cannot add themselves; invite `@Resolve`, and a matching name starts an investigation (R01 §4.2 FAQ).

**Resolve: MS Teams incident models** (R01 §4.3)
- One model chosen for the whole organization (changeable later), in the **Microsoft Teams** tab of Incident channels:

| Model | Setup | Start trigger |
|---|---|---|
| **Group chat per incident** | Add `@ResolveAI` to the chat (**Add agents and bots** > **ResolveAI**). | Mention `@ResolveAI /incident`, or the **Incident mode webhook** (**Create webhook token**) with `channelId` (group chat ID) or `chatUrl`. |
| **Channel per incident** | Under **Channel name patterns** add `incident-*` or `*-sev?`; add `@ResolveAI` to the channel. | First mention in a matching channel starts an investigation. |
| **Thread per incident** | Under **Selected channels**, browse Teams channels or paste a **Get link to channel**. | Each new top-level post starts an investigation; Resolve stays in that thread. |

- Limits: name patterns and thread-per-incident work only in standard channels; in private or shared channels, mention `@ResolveAI` and choose **Configure channel**. Catch-up, auto-pin, and in-thread follow-ups without mention are Slack-only (R01 §4.3).

**Traversal: starting a Worker in an incident channel** (T01 §3.7.3, §3.4.6, §3.7.6, §8.4, §9.4)
- Slack: `/traversal worker start` opens a form: **Worker type** (**Incident** default, **Alerts**, **Custom**); **Custom instructions** (optional for Incident/Alerts, required for Custom, up to 5,000 characters); **Start Worker**. Confirmation is private; the Worker posts an arrival message noting a Slack deployment.
- Teams: `@Traversal worker-start` sends a private card (may arrive in the user's direct chat with Traversal). Click **Open Worker form**, choose type, add instructions, **Start Worker**. Teams cannot redisplay a form with entries after a validation failure; re-run the command.
- Web: **Workers** > **Deploy new Worker** > location **Slack**, **Microsoft Teams**, or **Traversal** (shared web Worker) > channel and **Worker name** (max 80 characters for web) > **Continue** > type (**Incident worker** default, **Alert worker** if enabled, **Custom worker**) > instructions > **Deploy Worker** (T01 §3.7.3).
- Rules: requires **Org member** role or higher; one Worker per channel or conversation; DMs/direct chats not supported; Traversal must be able to join (invite `@Traversal` into private channels first) (T01 §3.6.6).
- Auto-deploy (admin only): Incident Workers deploy automatically into channels whose name matches a pattern, e.g. names starting `inci-`, `sev-`, `incident-`. Prefix, suffix, contains, exact match, each with negation. **Public channels only**; a new rule deploys to matching open channels and future matches, not old closed ones (T01 §3.4.6, §3.7.6).
- Workspace scan (admin only): **Scan workspace** > review recommendations (Alert Worker channels listed individually; Incident Workers come with naming conventions such as `inci-`, `retro-`) > adjust selection > deploy. Nothing deploys until approved. Private channels need an invite first (T01 §3.7.2).
- Teams channel-join triggers: when someone creates a channel in a team where Traversal is installed and the name or description matches, Traversal deploys a Worker and the user picks the type (T01 §9.3). Scope differences with auto-deploy are unclear (Part C).
- Late joiners: a Worker joins when the incident opens and "the first round of investigation is often done by the time responders arrive" (T01 §3.4.1).

**Traversal: Incident Worker arrival and channel behaviour** (T01 §3.4; T06 post 10; T08 "Managing Production Incidents in Slack")
- Joins the channel when it opens; ingests the whole channel including threads, live-call transcripts (where configured), reactions (T01 §3.4.2; T06 post 10 "continuous context delivery").
- "Errs toward silence": speaks only when it has something worth the room's attention. Stays quiet rather than react to chatter (T01 §3.4.2; T06 post 10).
- Arrival message has a one-click button to remove the Worker from the channel (T05 §4.3 principle 2; T08 "Traversal Incident Workers").

#### A2.2 Summaries, the agent summary message, scratchpad

**Resolve: agent summary message** (R01 §4.1–4.2)
- Resolve keeps a summary current: the **agent summary message** sums up working theories and updates in place; in Slack it is pinned (R01 §4.1).
- Option **Auto-pin agent summary message** pins the summary (needs `pins:write` scope; Slack only) (R01 §4.2 table).
- In MS Teams the agent summary shows the incident headline and status only, without current theories (R01 §4.3).

**Resolve: how Resolve posts** (R01 §4.2, §4.5)
| Setting (applies to every incident channel in the org) | What Resolve does | Note |
|---|---|---|
| **Proactively share insights** | Posts findings in the channel and answers follow-ups in its threads without mention. | Without it: only its agent summary, and replies when mentioned. |
| **Catch up new participants** | Sends each joiner a private summary. | Slack only. |
| **Auto-pin agent summary message** | Pins the summary. | Slack only. |

- Resolve always replies when mentioned (R01 §4.2).
- Findings are posted with evidence links, e.g. "18% of EU checkouts are failing since 14:02, right after the payments-api deploy" (R01 §4.1).

**Traversal: scratchpad** (T01 §3.6.1; T05 §3.1.2; T06 post 16; T09 §16)
- The Worker's up-to-date synthesis of its channel. Every item carries citations; highlighting any line lets the user ask about it in private chat. It can include visuals.
- Incident Worker scratchpad: current impact, conclusions so far, mitigation status, remaining risk, and evidence behind each. "It keeps evolving until it becomes the post-mortem."
- Alert Worker scratchpad: what needs action now; what is recurring and why; known causes and prior fixes; where alerts are worth improving. Sections in mockup: "Current State", "Latest Updates", "Worth Fixing"; tagged `WORKER-MAINTAINED`.
- The Worker tells the user when there is an update; click **Refresh** to pull it in.
- Scratchpad written for the engineer who just came on call (Alert Workers).
- Late joiners: read the scratchpad to catch up, or follow up in private chat without posting (T01 §3.4.2).

**Traversal: Slack status and streamed progress** (T05 §5.2; T05 §2.6)
- Replies show "Investigating...", progress ticks ("Checked cart-api error logs in us-east", "Correlated the spike with recent deploys"), then the result. Chain-of-thought is streamed live in the Slack window (T05 §5.2).
- Status strings: "Investigating · 4 data sources" (T05 §2.6).

#### A2.3 Catch-up, private chat, and follow-ups

**Resolve** (R01 §4.1, §4.4)
- Ask Resolve in the incident thread (`@Resolve` in Slack, `@ResolveAI` in Teams). Example prompts: "What changed around checkout-api in the last 2 hours? Check deploys, config, feature flags, and infrastructure."; "Is this one service or several? Check error rates downstream of payments."; "Did the 14:00 deploy cause this?"; "What are the options to mitigate this, and the risks of each?"; "We rolled back at 14:31. Is the error rate recovering?"; "Write a three-line status update for #eng-announcements." (R01 §4.4).
- Joining engineers receive a private summary when Catch up new participants is on (Slack only) (R01 §4.2).
- Resolve posts findings in threads when Proactively share insights is on; otherwise it replies when mentioned (R01 §4.2).

**Traversal: private chat** (T01 §3.6.3; T05 §3.1.2; T09 §16.4)
- Personal conversation with the Worker using the same channel context and evidence; never appears in the shared channel.
- Uses: catch up after joining late; test a theory; work through alerts on call; ask for a role-specific summary.
- Select text in the scratchpad and pull it into private chat as context.
- Example private-chat questions for alerts: "why did this fire, is it getting more frequent, did other alerts share the same cause, how should we update this definition" (T01 §3.5.3).
- Activity feed for Slack/Teams Workers: each channel message plus the Worker's tool calls. A message typed in the feed is **not posted to the channel**; the Worker replies in the feed. Threads that started in the channel are read-only in the feed; use **View in Slack** / **View in Teams** to reply at source (T01 §3.6.2). Messaging Slack/Teams Workers from the web app is SaaS-only (T01 §3.6.2).
- Shared web Worker: no channel; talk to it in its activity feed (**Message this worker**), visible to everyone in the org (T01 §3.7.4).
- Follow-up in Slack: tag `@Traversal` in the investigation's thread; examples "what services were impacted?", "re-run this with the last 6 hours of data" (T01 §8.7).
- Mentioning Traversal in a group or meeting chat: each mention follows up on earlier ones; in a direct chat each message starts a new investigation (T01 §9.6).

#### A2.4 Quiet, proactive, and mute controls

**Resolve** (R01 §4.5, §4.6)
| Say in the incident channel | Effect |
|---|---|
| "Stop chiming in" or "only reply when mentioned" | Stops replying in threads on its own. Still posts its own findings and replies when mentioned. |
| "Stop posting updates" or "go quiet" | Replies only when mentioned. |
| "You can chime in again" | Undoes either of the above. |
- The change lasts for that incident (R01 §4.5).
- **Mute updates for everyone**: select on any proactive post; Resolve stops all proactive posts in that channel; it still replies when mentioned (R01 §4.5, §17.3).
- Quiet channels: after 4 days (96 hours) with no new messages Resolve stops reading the channel and posts a **Resume channel updates** button; @-mention Resolve to resume and catch up on messages sent during the pause. While paused, work can still be requested from the UI or by mention (R01 §4.6; R01 §13.4).

**Traversal** (T01 §3.4.5; T01 §3.6.6; T05 §5.2)
- Stop proactive mode: halts new proactive work and **clears active schedules**; activity and scratchpad stay readable; the Worker signs off and names who stopped it. Anyone in the channel can stop it (`/traversal worker stop`, the **Stop proactive mode** control on the arrival message, or **Edit Worker** for Org member or higher). Stopping does not remove `@Traversal` answers (T01 §3.6.6).
- Restart: turn **Proactive mode** back on in **Edit Worker**, or re-run the start form, which restores the previous type and instructions (T01 §3.6.6; T02 [23] "Restarting a stopped Worker brings back its previous type and instructions").
- Customisation of cadence: custom instructions can say when to engage and when to escalate (T01 §3.4.5); channel instruction layers are described in A11.

#### A2.5 Scheduled rechecks and check-ins during an incident

**Traversal: schedules** (T01 §3.4.3, §3.6.4; T05 §5.6.3; T09 §1.4)
- Example from source: "recheck the error rate in 15 minutes and post only if recovery stalls." The Worker comes back on its own.
- Created in plain English, in the channel or in private chat. Examples:
  - `Recheck the error rate in 15 minutes. Post only if recovery stalls.`
  - `Every weekday at 9:00 AM America/New_York, post an on-call handoff with unresolved alerts and owners.`
- The Worker can create, list, update and delete **its own** schedules when asked. If a time or timezone is ambiguous, it asks.
- Worker detail **Schedules** view: queued and run schedules; edit or delete active ones; create without chat as either a **one-time** date/time or **recurring in hours or days**. Each shows who created it.
- **Expiry**: a recurring schedule that runs more than once a day expires between 12 hours and 3 days after its first run, depending on frequency. Daily, less frequent and one-time schedules do not expire. The Worker gives notice in the last few runs. Any edit restarts the lifetime.
- Usage: a Worker "turns down a schedule its usage can't support, and suggests a lower frequency" (T01 §7.11).
- Scheduling a recheck in an existing investigation: "Set a recurring check, like revisiting an incident every 12 hours" (T05 §5.6.3).
- Schedules run with the Worker's full channel context and wake it even when otherwise dormant (T01 §3.6.4); technically, schedules and timers are Temporal timers (T09 §1.4).

**Resolve** (R01 §6.2; R07 "Background agents")
- Scheduled background tasks in Resolve : schedule as interval or cron in the user's time zone; hourly deploy checks, daily digests, weekly reports (R01 §6.2).

#### A2.6 Mitigation, recovery verification, and the mitigation gate

**Resolve** (R01 §4.1; R05 §3.2; R06 §3.3; R08 B6; R07 "Co-work with agents")
- Helps mitigate: works with the team and can make changes such as a rollback within tool permissions; then watches impact and reports whether service is recovering (R01 §4.1).
- Incidents agent steps (vendor): (1) pins the incident to one service and pulls in only its owning team; (2) tests every hypothesis across production (metrics, logs, traces, deploys, code), each confirmed, ruled out, or traced downstream; (3) investigates alongside every engineer in Slack, folding each question or check into the investigation; (4) weighs mitigations "by time to recover, blast radius, and what it leaves unfixed" and recommends one; (5) confirms the recovery, watches the service after every action and reports back, then ties the incident to its root problem and follows the fix until it ships (R05 §3.1.2).
- Incident-phase summary: during the incident "Only the owning team joins"; at recovery "One recommended mitigation, ready to approve"; after: "The root problem is tracked until the permanent fix ships" (R05 §3.1.2).
- Every mitigation waits for an engineer approval on the incidents page (R05 §3.1.2 "Your call, your approval"). Resolve's Primary On-call page says "where your policies permit" the fix is made and recovery verified before closing (R09 §2.2; R05 §3.3 "Fixes issues by itself, when allowed").
- Vendor example scenario: a responder asks whether to roll back, then asks it to roll back; Resolve runs the approved rollback, then posts a chart showing recovery (R01 §4.1).

**Traversal** (T01 §3.4.1, §3.4.5; T05 §3.1.2; T08 "Traversal Incident Workers"; T06 post 10)
- Mitigation input: shows evidence behind a proposed action, including when it would make things worse. Example: the Worker "stops a failover that would have extended the outage" (T01 §3.4.1).
- Recovery verification: against live signals, not just "a fix shipped" (T01 §3.4.1 step 6, §3.4.4).
- Worked example in the Actions post: after the fix, Traversal checks that checkout error rates are back to normal, then asks for approval in the incident thread to resolve the incident (T08 "Introducing Actions", worked example steps 5–6).
- Incident resolution gated on approval in the incident thread is possible (T08 "Approval surfaces").
- Stated principle: "Traversal proposes the fix, or applies it. You choose." (T05 §3.2 page text from the RCA mockup).

#### A2.7 Incident close: detection of resolution

- Traversal: after the room reaches **consensus** that the incident is resolved, posts a draft post-mortem; the detection logic for "consensus" is not described (T01 §2.5.1, §11.2).
- Resolve: no equivalent "consensus" description in the inputs. Postmortem generation is on request or from a skill (A3).


### A3. Postmortems

**Traversal: three generation paths** (T01 §2.5.1; T02 [87]; T05 §3.2; T08 'Managing Production Incidents in Slack')
| Path | Where | Trigger and user sees |
|---|---|---|
| **Proactive** | Slack incident channel | An Incident Worker is active. When the room reaches consensus the incident is resolved, Traversal generates and posts the post-mortem. No mention needed. |
| **Manual (Slack)** | Slack or Teams | Tag `@Traversal` after resolution, e.g. `@Traversal can you write a post-mortem for this incident?`. Steering allowed: `@Traversal write a post-mortem focusing on the database layer; the root cause was connection pool exhaustion`. |
| **Web app** | Traversal web app | Provide a description, a link to the Slack channel, or both. Example: "Write a post-mortem for the checkout service outage on April 14 starting at 14:32 UTC. Here's the thread: [link]". |
| **Report action** | Web report | **Create postmortem** button on an RCA report (T05 §3.2 report actions). |

- Traversal reads the full channel in either path (T01 §2.5.1).
- Format changes for a Worker's post-mortems are made with Worker instructions (T01 §2.5.1, §5.2).

**Traversal: proactive assembly** (T01 §2.5.2)
1. Sources in order: (a) the initial investigation's timeline, evidence and hypothesised root cause produced at incident start; (b) the channel conversation (what was said, shared, concluded, decisions, handoffs, fixes applied, final resolution).
2. Traversal reconciles the two and calls out where the initial analysis was correct, where it diverged from what the team found, and where it lacked visibility.
3. The Worker says why it is posting (T01 §3.4.4).

**Traversal: sections the user sees** (T01 §2.5.3; T01 §3.4.1 step 7; T06 post 10; T08 proactive vs reactive)
| Section | Contents |
|---|---|
| Summary | Severity, duration, date, paragraph on customer and system impact |
| Timeline | Chronological alerts firing, log patterns, user actions, remediation steps, from investigation and channel |
| 5 Whys root cause analysis | Layered walk from symptom to underlying cause |
| Traversal's initial analysis | Initial analysis compared with the final root cause: where correct, off, or lacking visibility |
| Suggested alerts and tests | Alert conditions, log queries, or tests that would have caught the incident earlier, with rationale tied to data |
| Self-evaluation | "a candid self-evaluation of how Traversal performed" (T06 post 10); "what it got right, where it was slow or wrong" (T01 §3.4.4) |

- Section names differ between the Worker page ("cited summary, timeline, root cause analysis, and prevention recommendations") and the post-mortem page (five named sections) (T01 §2.5.3).
- Placement contradiction (Part C): post-mortem page says "in the channel"; Worker page says "in a thread with a summary, 5 Whys..."
- The scratchpad "becomes a draft postmortem with a summary, timeline, root cause, and suggested alerts" when the incident closes (T08 "Managing Production Incidents in Slack").
- Post-mortem template and Worker output format can be set through custom instructions, e.g. "post-mortem format" (T01 §5.3).

**Traversal: following up** (T01 §2.5.4)
- Same Slack thread or web app. Examples: "make the summary more concise", "expand the timeline with anything that happened before 10:15 UTC", "why do you think the DB was the bottleneck...", "run a new investigation on the database connection pool during this window", "turn the suggested alerts into a list of Jira tickets".
- Note from source: "Traversal's post-mortem is a draft, not a replacement for your post-incident review process."

**Traversal: Worker self-assessment after each incident** (T06 post 10)
- Posts a self-assessment: whether it got the root cause right, what data it may have been missing, where it could have moved faster. Traversal's internal version feeds its tuning pipeline.

**Resolve: postmortems** (R01 §4.1; R01 §10.11; R07 "Documentation and backlog"; R08 B4; R05 §4.4)
- Follow-up after an incident: "postmortem in the team's format" is generated; the root cause is tracked as an Issue until fixed (R01 §4.1).
- Postmortem prompt structure (vendor example): title and summary; impact (who, how long, how badly); root cause; timeline of findings and actions with timestamps; what went well and what did not; action items with suggested owners. If the team uses the same template every time, save it as a skill (R01 §4.4).
- Handoff notes and post-mortems are generated from the investigation canvas in chat and can be refined there; report and post-mortem templates can be encoded as skills (R07 "Documentation and backlog").
- Post-incident review generated automatically after resolution (2024 product deep dive) (R08 B4).
- Background agent writes "handoffs, postmortems, and runbooks written while the investigation is still fresh" (R05 §3.1.5); postmortem drafts and weekly reports from live data with evidence linked (R05 §4.2).
- Skill examples: `incident-postmortem` (authored by a named engineer, mockup); templates "Post-mortem generation" in the skills template library (R01 §9.4 template list).
- Vendor line: "Resolve … Follow-up: postmortem in the team's format" (R01 §4.1).

**Workflow WF-A3-01 (Traversal, proactive)**: an incident runs in a channel with an Incident Worker; responders chat; the room decides the incident is over; the Worker posts a draft postmortem in the channel (or thread, per the Worker page); the user reviews and edits the draft through follow-ups (A3 above).

### A4. Remediation, Actions, and self-healing as a user flow

#### A4.1 Actions policy (what the admin sets)

**Resolve: permission per tool** (R02 §1.1–1.5; R07 "Building agents you can trust"; R05 §3.3)
- Each tool has one permission: **Blocked** (never runs), **Needs approval** (waits for a person), **Always allow** (runs on its own) (R05 §3.3; R07).
- Levels: Organization (default for all teams); Team (overrides organization; "Team overrides apply to investigations of the team's alerts, and chats and Tasks started by the team's members"); Task (overrides team and organization) (R02 §1.4–1.6; R07).
- Lookup order: task, then team, then organization, then the tool's built-in default; the first setting found is used (R07 Primitive 1).
- Only an organization admin can make a task less strict than the levels above it (R05 §3.3; R07). R02 §1.6 flags that the source is internally unclear about who can make a task less permissive (Part C).
- Defaults: every new tool starts at **Needs approval**; Resolve **blocks** tools it does not recognise; a team moves a tool to **Always allow** once its approval history supports it; an admin can move it back at any time (R07 Primitive 1; R05 §3.3 "Rollout").
- MCP tools: Resolve classifies each MCP tool read or write by annotation (`readOnlyHint`, `destructiveHint`) and by name, description and input parameters; "when in doubt it treats the tool as a write tool". New write tools start at Needs approval (R02 §1.7; R05 §3.3).
- Enforcement: "Enforced in code. The agent can request an action. It cannot approve one, change the policy or skip review." (R05 §3.3.)
- Teams' rollout pattern: "Each action starts at Needs approval. Teams move an action to Always allow once its record holds up, and back if it causes a problem." (R05 §3.3.)
- Turning on write tools: integrations are read-only until write access is granted (credentials with write access, sometimes a connection setting); then each write tool's permission is set on the integration's page (R02 §1.9).

**Traversal: Actions policy** (T01 §4.1–4.4; T08 "Introducing Actions")
- Page: profile at the bottom of the left navigation > **Settings → Actions**. Tabs **Policies** and **Activity**. Org admins only (T01 §4.2).
- Three policies per action, one for the whole organization: **Blocked**, **Ask first**, **Always allow**. Choosing Always allow prompts a confirmation (T01 §4.3).
- The launch post names the values as **Automatic**, **Approval required**, **Blocked** (T08 "Introducing Actions"; Part C).
- Default policy table (verbatim from T01 §4.4; defaults shown in bold where the source gives them):

| Category | Action | Integrations | Default | Can be set to |
|---|---|---|---|---|
| Incident management | Declare an incident | PagerDuty, ServiceNow | **Ask first** | Blocked, Ask first, Always allow |
| Incident management | Resolve an incident | PagerDuty | **Ask first** | Blocked, Ask first, Always allow |
| Incident management | Update an incident | ServiceNow | **Ask first** | Blocked, Ask first, Always allow |
| Incident management | Silence or snooze an alert | Grafana, PagerDuty | **Always allow** | Blocked, Always allow |
| Tickets | Create an issue | Linear | **Ask first** | Blocked, Ask first, Always allow |
| Tickets | Update an issue | Linear | **Ask first** | Blocked, Ask first, Always allow |
| Dashboards | Create a dashboard | Grafana | **Ask first** | Blocked, Ask first, Always allow |
| Dashboards | Update a dashboard | Grafana | **Ask first** | Blocked, Ask first, Always allow |
| Code and pull requests | Comment on a PR | GitHub | **Ask first** | Blocked, Ask first, Always allow |
| Code and pull requests | Comment on a line of a PR | GitHub | **Ask first** | Blocked, Ask first, Always allow |
| Code and pull requests | Flag a PR as blocking | GitHub | **Ask first** | Blocked, Ask first, Always allow |
| Code and pull requests | Merge a PR | GitHub | **Ask first** | Blocked, Ask first (no Always allow) |
| Code and pull requests | Close a pull request | GitHub | **Always allow** | Blocked, Always allow |
| Code and pull requests | Comment on an issue | GitHub | **Always allow** | Blocked, Always allow |
| Code and pull requests | Open or draft a PR | GitHub | **Always allow** | Blocked, Always allow |
| Code and pull requests | Edit a PR's title, description or base | GitHub | **Always allow** | Blocked, Always allow |
| Code and pull requests | Open or draft an MR | GitLab | **Always allow** | Blocked, Always allow |
| Code and pull requests | Edit an MR's title, description or target | GitLab | **Always allow** | Blocked, Always allow |
| Code and pull requests | Push commits to a branch | GitHub, GitLab | **Always allow** | Blocked, Always allow |

- Notes: some rows cover one action in several integrations; expand a row for per-integration policy. PagerDuty actions need a person behind them and are proposed for approval even under Always allow when a Worker or service account asks. Opening a PR also needs write access on the connection. The docs give no rationale for the mixed defaults (T01 §4.4).
- Connection of a needed integration: if an integration is not connected, its row offers to connect it (T01 §4.3).

#### A4.2 Approval flow (what the approver sees)

**Resolve** (R02 §1.8; R05 §3.3; R07 Primitive 2; R07 "Fix approval")
1. Resolve decides an action would help and requests it, with reason and exact change. It never requests a Blocked tool (R02 §1.8).
2. The request waits on an approval card in the web app, Slack, or Microsoft Teams. The card shows the exact change, the reason and the evidence; risk level, duration and whether it can be reverted (R07 "Fix approval"). One click runs it (R05 §3.3).
3. Approve runs the action; Reject leaves everything unchanged and the request is recorded as rejected (R02 §1.8).
4. The tool and its arguments are fixed when the action is filed, so what runs is what was approved. Example of exact arguments: "roll back checkout-service in prod to build 4182", not "roll back the latest build" (R07 Primitive 2).
5. Each approval covers only the one change shown (R02 §1.8).
6. Resolve checks permissions again at approval and again just before execution (R02 §1.8; R07 "Design choices").
7. Approvals go to someone authorised for that action and that team (R07 Primitive 2).

**Traversal** (T01 §4.5)
1. An approval request appears where the investigation runs: web app, or a card in Slack or Teams. It shows the action and the details Traversal will send.
2. Buttons: **Approve** (run) or **Dismiss** (drop). Several can be approved or dismissed at once. If one cannot be approved, dismiss it to approve the others.
3. Who can approve: anyone in the organization who can run investigations and can use the connection the action needs, including the requester. Service accounts cannot approve.
4. When a Worker proposes an action, it tags the person who asked and posts the request in that thread.
5. **Expiry: one hour.** To run an expired action, ask Traversal to propose it again.
6. In Slack/Teams, Traversal must confirm the chat account belongs to the user; if it cannot, it replies with a link to approve in the web app.
7. Traversal runs an approved action **exactly as proposed**.
- Blocked actions are not run; Traversal says the organization's policy blocks it; an Org admin can change the policy (T01 §4.6).

#### A4.3 Identity ("Runs as") and credentials

**Resolve** (R02 §1.10; R07 Primitive 3; R05 §3.3)
- Default: the action runs with the integration's shared credentials.
- Exception (documented for **App for GitHub** only): an action that needs approval can run **as the approver**. The action can do only what both the GitHub App and the approver can do; the approver signs in via GitHub OAuth the first time they approve (from Slack/Teams this opens the browser). The user token is stored encrypted for **at most 8 hours**; no refresh tokens.
- If the approver has not connected GitHub, the action does not run; Resolve **never falls back to shared credentials**. If GitHub refuses the approver, nothing changes and the request is recorded as denied.
- An action whose tool is Always allow always uses shared credentials. Per-user credentials work on github.com only (R02 §1.10).
- If an approver's sign-in has expired, the action stops and does not fall back to a broader identity (R07 Primitive 3).
- Credentials are never passed to the agent (R05 §3.3).

**Traversal** (T01 §4.1; T03 §9.3; T01 §10.3)
- Read-only by default. Write happens through a connection with write access (token with write scope, or a write-capable MCP tool) (T01 §4.1).
- Investigation actions use the asker's Traversal access (T01 §8.9); service accounts can run investigations (T01 §10.3).
- Some actions require a person: PagerDuty (A4.1 note).

#### A4.4 Activity, audit, and record

**Resolve** (R02 §1.12; R02 §2.3; R07 Primitive 4; R05 §3.3)
- **Action History** page: `agent.resolve.ai/admin/actions` (Admin only). Lists every action requested: what and why, who approved or rejected, the result, and the investigation or Task it came from. Proposal ID equals `action_id` in audit events (R02 §1.12).
- Audit logs record who, which tool, how it ended, and tool-permission changes. They leave out what was sent to the tool, the reason, and the result; those appear only in Action History (R02 §1.12).
- Record per action is append-only: actor, time, permission that applied; plus the alert or chat that started it, why Resolve proposed it, expected outcome, who approved, and what happened including failures (R07 Primitive 4).
- Timeouts: outcome marked **Unknown** and a person is asked to check, so a blind retry cannot repeat a change that already went through (R07 Primitive 4; R05 §3.3 failure handling).
- Teams use the record to decide which tools have earned Always allow (R07 Primitive 4).
- Audit: "one audit log you can open from the thread" (R05 §3.3 / operational tasks page).

**Traversal** (T01 §4.7; T08 "Introducing Actions")
- **Activity** tab columns: **Time**, **Integration**, **Action**, **Investigation**, **Requested by**, **Status**. Status values: **Needs approval**, **Running**, **Executed**, **Failed**, **Blocked**, **Dismissed**, **Expired**.
- Actions proposed together are grouped under one expandable row. Filter by Status or Requested by; search; date range up to 90 days; **Export CSV** (T01 §4.7).
- Audit: who requested, who approved, what happened; reviewable alongside access and policy changes; exportable (T08 "Introducing Actions").

#### A4.5 Action plans and approval of multi-step fixes

**Resolve** (R07 "Action plans"; R07 roadmap)
- Multi-step fixes combine into a plan that Resolve prepares; owners approve; the platform runs it as one unit. Each owner sees the steps they control with evidence. Nothing runs until every access grant the plan needs is in place. Steps run in order under the identities and permissions approved at plan approval.
- Example (vendor): a workflow stuck because its workers are saturated. Step 1 (platform team): add capacity to the worker pool. Step 2 (application team): reset the stuck Temporal workflow. "Order matters."
- Worked trust example (vendor): a Temporal task-queue backlog of 43,500 items after worker replicas were scaled back from 4 to 2; the team had set scaling to Always allow; Resolve scaled back to 4 "within about 90 seconds" of the alert, watched the backlog fall below threshold, then closed the page.
- Roadmap (stated, not shipped): **approve once, ahead of time** for a repeatable plan with conditions (services, environment, alert); matching incidents run immediately and are recorded against the original approval; **confirm the fix held** (keep watching after a change and bring an engineer in if it returns); customer internal CLIs as Actions; approver sign-in beyond GitHub; Actions beyond incidents (a PR that tunes an alert that fires too often, through the same approval path) (R07 Roadmap).

**Traversal** (T01 §4.4; T08 "Introducing Actions" worked example)
- Worked sequence: team sets "prepare fixes" and "update incident records" to automatic and "resolve incidents" to approval-required; a Worker traces a checkout failure; per policy it updates the ServiceNow incident and opens a GitHub PR with evidence; the on-call engineer approves and merges through the normal workflow; Traversal confirms error rates return to normal, asks for approval in the incident thread to resolve, then resolves the ServiceNow incident; files a Linear follow-up (T08 "Introducing Actions", steps 1–7).

#### A4.6 Self-healing, fix proposals and automatic fixes

**Traversal: self-healing** (T05 §3.3; T05 §4.3 "Self-healing"; T05 §3.2 RCA steps)
- Activation: "When you enable self-healing, Traversal goes past diagnosis: it applies an evidence-backed fix, checks it against production, and confirms the problem is gone." Each fix arrives with its evidence from first symptom to the causing change (T05 §3.3).
- Remediation sequence shown in the mockup: (1) prepare remediation plan; (2) create remediation branch; (3) open draft pull request; (4) run validation checks; (5) apply and verify in production. Validation checks (staging), production verification checks, result statement such as "checkout conversion within 1% of its 7-day baseline; all 48 storefronts completed their last price refresh" (vendor mockup, T05 §3.3.1).
- **Autonomy control in chat**: the user grants autonomy conversationally: "Apply region and validation fallback fixes in cart-svc on your own from now on. Anything in pricing-service still comes to me as a PR." Traversal confirms the scope; a further grant extends it ("Add pricing-service config rollbacks too"). Page heading: "You decide what runs on its own. Start with the fixes you trust, and expand as your confidence grows." (T05 §3.3.2)
- Mechanism difference: the chat grant is described in the mockup; the docs' Actions policy is the admin-level control (A4.1). Which of the two governs is not stated (Part C).
- Self-healing customer proof: 70% MTTR reduction; 96,000 engineering hours per year (Cloudways) [vendor claim] (T05 §10.4).
- **Remediation output**: Traversal "proposes the fix, or applies it. You choose." (T05 §3.2).
- Alternative interface: Traversal Workers "open pull requests, commenting ... and responding when engineers reply" in GitHub/GitLab; "Actions: a Worker can write the code, deploy it to a staging environment, and run an investigation to confirm it works before it ever reaches production" (T09 §13.2 Fix & Actions).

**Resolve: fix and remediation flows** (R05 §3.3; R01 §4.1; R07 "Fix approval"; R09 §2.2; R09 §12.8)
- Automatic close-or-fix policy: "Where your policies permit, makes the fix and verifies recovery before closing the issue" (R09 §2.2).
- Verified recovery before close: confirm alerts stopped and deploy landed on the right commit (R09 B6).
- Customer example (Blueground, vendor): bot traffic up to 50% at peak; Resolve monitors daily, investigates networks, and pushes the Terraform change that puts a Cloudflare managed challenge in front of them (R05 §3.3; R07 "Other").
- Rollback: Resolve can roll back a deployment or service (R08 B6 list: "rollback to last deployment; restart a pod; throttle requests; roll back a service; certificate reissue (workflow); page on-callers; scale; config changes") (vendor, named as possible, not all shipped).
- Pre-approved workflows (certificate reissue, canary rollback) are examples of what the system may run (R08 B6).
- Vendor claim of proactive fix: "stops a bad build before it reaches prod" (R05 §3.3 "Deploys").
- Background agents propose changes; "Anything an agent proposes to change goes through a human review gate before it touches production" (R07 "Run your daily engineering tasks", Governance and placement).

#### A4.7 Rollback and deploy-caused remediation

**Traversal**
- Deployment & Patch Workers: check every deploy and patch before rollout; keep watching after rollout by comparing system behaviour before and after the deploy. When a rollout goes wrong, act in order: (1) roll back the failed deployment; (2) identify the broken code and propose a fix; (3) verify recovery (T09 §13.2).
- Safety ordering stated: rollback before any fix; fixes tested in staging before production; a Worker confirms recovery before closing the job (T09 §13.2 Enterprise Controls).
- Conflict: the gate table in the "Safest Way" post puts state-dependent remediation, including rollback, behind a human; the SDLC post says Deployment & Patch Workers roll back failed deployments on their own. Which is the default is not stated (T09 §5 conflict note).
- Roll back failed deploy is an example skill: "Detects a deploy correlated with an error spike and proposes reverting it" (T05 §2.5.4).
- Cloudways customers: IP blocking, service restarts, one-click resolution "under 5 minutes" (T05 §10.2 Cloudways story). Write actions beyond Traversal itself appear in mockups only (T05 §8.3).

**Resolve**
- Deploys: "Stops a bad build before it reaches prod" (R05 §3.3).
- Rollback example from a case study: "roll back to the previous working version, then investigate the older image" as recommended action; the output has a rollback path (R06 §5.5).
- Rollback in the deployment-caused incident flow (vendor): "Resolve runs the approved rollback, then posts a chart showing recovery" (R01 §4.1).


### A5. Tasks, automations, and background agents

#### A5.1 Resolve Tasks: create, trigger, run

**Resolve: creating a task** (R01 §6.1–6.2; R07 "Run your daily engineering tasks"; R05 §3.1.3–3.1.4)
1. Describe the task in plain language from a chat, a Slack or MS Teams thread, or the Resolve UI. Example: "watch #deploys for rollbacks, check the SLO dashboard, and DM me if things are trending poorly" (R01 §6.2).
2. For a background agent created by conversation, the agent asks follow-up questions, confirms the post channel and schedule, then creates the task. The same flow works in the web UI and in Slack (R07 "Creation and tuning").
3. Mockup chat: the user types "Set up an agent to watch checkout-router latency after every deploy going forward. Alert me if drift >25% within 2h." The reply: "Done. I'll watch every deploy that touches checkout-router..." and a card "Background agent created: checkout-router latency watch · Triggers on deploy event · Alerts if p99 drift > 25% within 2h" (R05 §3.1.4 vendor mockup).
4. The task's **destination** is one of: a Slack channel or thread, a DM, an MS Teams conversation, or its task page in Resolve (R01 §6.3). Personal agents deliver privately (DM) by default and post publicly only when explicitly allowed (R01 §6.3).
5. Tasks are durable and persist across restarts; they run in a sandboxed cloud filesystem that persists when idle (R07 "What a background agent is").

**Resolve: triggers** (R01 §6.2; R07 "What a background agent is"; R09 B10; R05 §3.1.3)
| Trigger | Behaviour | Example |
|---|---|---|
| **Schedule** | Interval or cron, in the user's time zone | Hourly deploy checks, daily digests, weekly reports; "Daily at 7:00 AM", "Weekly · Fridays" |
| **Event** | Watches a Slack or MS Teams channel for topics; wakes on a matching message | "watch #deploys for rollbacks..."; deploy or rollback in the event stream starts the agent; "On alert event" |
| **On demand / message** | One-off, runs now or at a due time; a Slack DM or channel mention is the signal "with no polling delay" | "tomorrow at noon, check whether checkout error rates recovered" |
- Running tasks can file their own follow-up tasks when they discover new work (R01 §6.2).
- Tasks are "the same investigation abilities as a live incident but unattended" (R01 §6.1).
- Vendor guidance: do not use tasks for root-cause analysis; RCA-style task prompts "render poorly and typically perform worse"; use a deep investigation or auto-investigation instead (R01 §6.1).

**Resolve: what a task can read and do** (R01 §6.4–6.5)
- Reads: integrations scoped to teams the agent belongs to; MCP tools; past and in-flight investigations; team runbooks, docs and the agent's memory.
- Integration actions: any action in configured integrations, subject to their permissions. Send messages (Slack/Teams posts, threads, DMs, reactions).
- Internal actions (visible in the activity feed): create and update tasks (one-shot, recurring, projects); lifecycle states **active**, **paused** (waiting on the user), **done**, **canceled**; only an explicit status change stops a recurring task, and a single run finishing does not end the schedule. Watch channels (each ask creates an independent watch rule; a channel can have several). Recommend knowledge updates. Create reports and files (Markdown, rich HTML with charts and buttons, images); files attached to task outputs and shareable from the task page. Run skills (the agent matches tasks against its skill listing and loads the matching skill first).

**Resolve: run history and report surfaces** (R01 §6.3; R07 "Background agents")
- Reports, files and links are attached to the task's run history. Slack and Teams posts show an abbreviated output; open the run in Resolve and select the report artifact in the right-hand panel for the full report (R01 §6.3).
- Users start the day with a prioritized list of already-investigated findings and recommended next steps; execution happens in the background; the user reviews, debugs or approves (R07 "Run operational tasks").
- Users can see the full prompt the agent runs with and all its work per task (R07 "Creation and tuning").

**Resolve: example tasks and use cases** (R01 §6.2; R07 "Use cases the post names"; R05 §4.2; R05 §3.1.3)
1. Post-deploy watch: wakes on a deploy event; reads the changeset; builds a health plan; runs checks at 5 and 15 minutes after deploy; posts findings to the channel (R07).
2. Scheduled health and anomaly checks against baselines and the right datastore; "drift health checks" hold trend across runs and open an investigation when the trend crosses a line (R07; R05 §4.2).
3. Reports and handoffs: morning digest (deploy and incident digest at 7 AM PT in the mockup), shift handoff, weekly status; posts to Slack; templates supplied as skills (R07; R05 §3.1.3).
4. First responder for engineering questions: answers in Slack from production context; stays silent when it cannot; escalates to a named person (R07).
5. Watches services for anomalies against baseline; mitigates or pages the owner (R05 §4.2).
6. Monitors changes and deployments: on drift, investigates, rolls back, or pages the owner (R05 §4.2 "three actions on drift").
7. Resolve's internal uses: deploy monitoring on every push; daily summaries (alert volume, open action items); an issue-tracker agent that correlates bug reports with tickets, makes an initial severity call and attaches the Slack thread; PR watchers that DM the engineer when a PR reaches production (R07).
8. Alert triage at scale: "Alert triager (watch an alert channel; classify and route to the right team)" template (R05 §3.1.3).

**Resolve: templates named on the product page** (R05 §3.1.3)
- Deploy health monitor; Daily digest; Alert triager; Resource report. No custom-agent creation UI beyond conversation and the custom-agents primitives (A10).

**Resolve: billing and limits for Tasks** (R01 §6.6; R01 §14.4; R01 §13.2)
- Task runs are metered as Chats unless the contract lists Tasks separately (R01 §6.6; Part C B2).
- Credit caps pause scheduled task runs when reached; manual **Run now** continues unless **Block manual work** is set (R01 §6.6, §14.4).
- No quota on the number of tasks, schedules, watch rules or run frequency is stated (R01 §13.5).

#### A5.2 Traversal schedules and automations (Slack-based)

**Traversal: Slack automations** (T05 §5.6; T01 §8.2–8.3; T02 [23])
1. **Channel joins**: "Traversal joins the moment a new channel forms, no invite required, and gets to work immediately." Example: channel `#inc-4821-checkout-latency` created with topic "Sev-2: checkout-svc p99 latency above 2s". Traversal's first reply: "Pulling logs, metrics, traces, and recent deploys for checkout-svc." (T05 §5.6.1)
2. **Message triggers**: fire when a message in a configured channel matches conditions (keyword, sender filter). Created by org admin with `/traversal register-trigger`; inputs are the channel ID, conditions, and the type of context to pull in (T01 §8.3).
3. **Channel join triggers**: fire when Traversal is added to a matching channel. Pattern matches name, topic or description in Slack. Context sources: channel topic, channel description, message content, thread content (T01 §8.3).
4. Managing: `/traversal show-triggers` (org-wide, admin), `/traversal show-channel-triggers` (current channel). Trigger conditions are case-sensitive; if they do not fire, check the channel trigger is enabled and message content matches exactly (T01 §8.3).
5. **Custom instructions** as automation: "Tell Traversal what to do in plain English... and it follows through on its own from then on." Example in `#platform-reviews`: "@Traversal from now on, respond to every PR review posted here with a production risk check." Confirmation: "Got it. I'll check every PR review posted in #platform-reviews against production and reply in the thread." Status "Custom instruction saved." (T05 §5.6.2)
6. **Scheduling**: "Set a recurring check, like revisiting an incident every 12 hours, and Traversal follows up without anyone having to remember." Example: "@Traversal every hour, scan #payments-prod-alerts and tell me if card authorization errors go above 2%. Ignore the nightly batch job retries." Schedule card shows "Every hour - #payments-prod-alerts", "Alert: card auth error rate > 2%", "Ignore: nightly batch retries", "Next check 3:00 PM". Output: routine "All clear" messages; "Skipped 3 batch retry alerts"; escalation at 5:00 PM with "investigation opened" (T05 §5.6.3).
7. Slack-to-Worker commands: `/traversal worker start` and `/traversal worker stop` (T01 §8.2).

**Traversal: Teams triggers** (T01 §9.3)
- `@Traversal register-trigger` opens a pop-up: **A new channel is created**, **A new meeting is created**, **A message is posted**.
- Channel-create triggers deploy a Worker into the new channel (user picks type and instructions). Meeting triggers: **Deploy a worker** or **Just join, so attendees can @mention Traversal**. Auto-join of new meetings requires a Microsoft 365 admin to grant application permissions; until then the option reads "Traversal is added to a meeting" (T01 §9.3).
- Admin-only management in Teams is unclear (Part C).

**Traversal: the Teams "Code Review" PR automation example** (T05 §4.4)
- "Code Review" app posts PR review requests; Traversal replies in-thread with a risk verdict (T05 §4.4 automation example).

**Traversal: scheduled and proactive background work in Workers** (T01 §3.6.4; T09 §1.4)
- Workers wake on signals from the channel and on schedules and timers; "a Worker's workflow can stay dormant while idle and wake on signals or for proactive tasks" (T09 §1.4).
- Shift handoffs: "Schedules cover shift handoffs and alert-health reviews. A handoff covers what happened and what is still open." (T01 §3.5.4)

#### A5.3 Custom Workers as background work

- Custom Worker: work that is neither an incident nor an alert feed; given a mission in plain language at deploy time. Examples: watch a rollout in a deployment channel; surface the recurring problem behind customer reports in a support channel; keep a running picture of ongoing work in a project channel (T01 §3.2; T02 [44]).
- Custom Worker deployment: pick **Custom** as the use case and write the mission. It appears as "Traversal Custom Worker" and can be filtered on the Workers page (T02 [44]).
- Custom Worker types requiring instructions: instructions **required** for Custom (up to 5,000 characters) (T01 §3.6.6).
- Custom Worker beta status unclear (Part C).

#### A5.4 Lifecycle and control of background work

**Resolve** (R01 §6.5 lifecycle; R07 "Creation and tuning")
- Lifecycle: active, paused, done, canceled. Pausing and resuming are explicit status changes.
- Tuning: corrections, false-positive pushback and threshold changes apply on the next run (R07).
- Background-agent connections have scoped permissions "per agent" (R07 "What a background agent is").

**Traversal** (T01 §3.6.6; T01 §3.7.9; T01 §7.11)
- A Worker reaching its **daily** limit stops until the daily limit resets, even with cycle usage left (T01 §7.11).
- Workers "pick up a limit increase while running" (T01 §7.11).
- A Worker may turn down a schedule its usage cannot support (T01 §7.11).

#### A5.5 Scheduled work in Traversal investigations (non-Worker)

- Traversal "Scheduled or automated trigger" investigations are metered as **Auto-triggered** (T01 §7.3). Scheduled investigations therefore draw from the org-wide auto-triggered limit, not from a person's limit (T01 §7.5).


### A6. Issues (recurring-problem tracking)

**Resolve: Issues** (R01 §7; R05 §3.4; R06 §2; R09 §2.2; R01 §10.11)
- An Issue is a record of one underlying problem. It groups investigations that share a cause and shows what happened, what is known, and where the fix stands (R01 §7.1).
- Creation: issues build up from auto-investigations. When evidence points to the same cause Resolve links the investigation to an existing Issue; when it finds a worthy problem it can create a new Issue (R01 §7.2).
- Resolve checks open Issues daily and updates status and next steps. It can merge duplicates and reopen a resolved Issue when a new investigation shows the problem returned (R01 §7.2).
- Primary On-Call: the root cause from the deep investigation is tracked as an Issue, including for pages Resolve closes (R01 §7.2; R01 §3.1).
- Incident channels: root cause tracked as an Issue until fixed (R01 §7.2).

**Workflow WF-A6-01: working an Issue (Resolve)** (R01 §7.3)
1. Open the Issue: from the alert report in Slack or MS Teams, from the investigation in Resolve, or via **Issues** in the sidebar filtered by team.
2. Review evidence: read **Current Status**; use the **Issue Timeline** to open earlier investigations. If an investigation is linked to the wrong Issue, unlink it from the investigation in Resolve.
3. Check the fix: update fix progress. After deploying, return to the Issue to see whether related alerts still fire. Ask in the Issue chat, e.g. "What evidence do we have that this stayed fixed after the deploy?"
- Example Issue page shows a fix awaiting validation, a linked pull request, and an investigation selected on the timeline (R01 §7.4).
- Example prompt: "create me a tracker for fixes related to this issue" (uses the Issue's context) (R01 §8.4).

**Resolve: Issue actions** (R01 §7.4)
- **Track as issue**: select on an investigation to track it yourself.
- Ask about Issues in Resolve chat or through the Resolve MCP Server.
- **Issue Workflow Tasks**: from the Issues page, schedule a task for open Issues (example: updating a linked ticket).
- On-call summary groups alerts by Issue when that summary is enabled.
- Vendor: "ResolveAI owns the issue and drives it to a verified fix. Your team works on each problem only once." (R06 §2.1.)

**Resolve: Issue remediation loop** (R06 §8.2; R06 §2.2)
1. Group related alerts, incidents and tickets into one Issue (Hivemind).
2. Name the root problem; open a fix PR with production evidence attached.
3. Engineer reviews and merges.
4. Watch the deploy carrying the fix; on degradation roll back or escalate.
5. Run follow-up workflows: coding-agent handoff, backlog update, ticket close.
6. Track repeat alert volume ("fewer alerts over time") (vendor 77% claim).
- Follow-through workflows: "Runs the follow-through after the fix" (hand fix to coding agents, update backlog, close tickets) (R06 §2.3).
- Named Linear example: action items tracked in Linear (R07 "Documentation and backlog").

**Traversal: issues equivalent** (T05 §2.1.5; "Active incident"; T01 §2.3; T08 "Introducing Actions")
- Traversal has no Issue object in the inputs. Equivalents: Worker "Attention/Urgent" status rows; "Suggested alerts and tests" in postmortems; Linear issue creation via Actions ("Create an issue" with Ask first default); "Turn the suggested alerts into a list of Jira tickets" as a follow-up (T01 §2.5.4).
- Incident and alert grouping: alerts that repeat an earlier finding link to the earlier work; duplicates are linked to the first response (T01 §3.5.5).
- Production-level "Active incident" view: "three related issues" in one mockup (T05 §2.1.5 active incident mockup, T05 §2.1.5).
- **Gap:** the inputs do not describe a Traversal Issue record, Issue timeline, or fix-tracking page (Part C).

### A7. Change and release risk (PR review, deploy watch, Deploy Workers)

#### A7.1 PR review

**Traversal: PR risk review** (T05 §3.4; T05 §5.6.2; T05 §2.1.6; T05 §4.4; T09 §13.2)
1. Setup: a custom instruction in a PR channel (`@Traversal from now on, respond to every PR review posted here with a production risk check.`) or a Custom Worker that "reviews every PR and patch against the PWM before it merges" (T05 §5.6.2; T05 §4.4).
2. For each PR posted, Traversal replies in-thread with a risk verdict. Example outputs in the source: PR #2092 (checkout-svc: reduce users-svc timeout to 200 ms) answered "Risky. users-svc responds in up to 1.4s at peak..." and "A similar cut caused INC-482. Keep 5000ms or add a fallback."; PR #2101 (search-indexer batch size to 500) answered "Low risk... Safe to merge." (T05 §5.6.2)
3. GitHub PR-check mockup: a comment "Don't merge — this will cause an incident." with "Estimated impact: 0 pods affected, ~0 req/min" (see Part C), "Affected services" (checkout-api, subscription-billing, refund-service, "+5 more"), "Why this breaks" ("3000ms is below the P99 latency of features.example.com (3.4s)"), "Historical precedent" ("Same change pattern caused incident #2697 on Mar 14 - 47 min outage"), "Suggested fix" (keep timeout at 5000ms; add a circuit breaker), and buttons **See impact →**, **Merge anyway**, **Deployment impact preview**, **Open PR #2093 →**, **Dismiss** (T05 §2.1.6, vendor mockup).
4. Code-Resilience flow in a coding agent: a developer asks the agent whether a change is safe to merge; the agent calls `traversal - investigate`, `traversal - get_findings`, `traversal - recommend`; verdict labels **CAUTION**, **SAFE TO MERGE**, **Risky**; recommended plan with **Fix first**, **Watch after deploy**, **Safe to ship** (T05 §3.4.1–3.4.2).
5. Re-check: `traversal - investigate` with "Re-check the updated diff" and the same `session_id` (T05 §3.4.1).
- Traversal's PR-review workflow is Ask-first or Always allow for its own comments: "Comment on a PR" defaults to Ask first; "Comment on an issue" and "Open or draft a PR" default to Always allow (T01 §4.4).

**Resolve: PR review and code** (R03 §6.3; R07 "Code"; R05 §3.7; R06 §5.4)
- App for GitHub write tools include: run a GitHub Actions workflow; retry; cancel; create branch; open a PR or push to a PR branch; revert a commit; update PR title and description; reply to, resolve, or reopen PR review threads. Write-tool enablement: **Read and write** on Contents, Pull requests, Actions; Satellite-run connections need v1.1.56 or later (R03 §6.3).
- "Your review, your merge": every fix lands as a PR with evidence; team reviews and merges; access read-only by default (R06 §2.6).
- "Fix PR with evidence attached, in the customer's repo" (R06 §7.1).
- Coding agents: Resolve supplies recommendations; the coding agent implements and opens a PR; write actions stay human-reviewed (R09 B6).
- Engineers invoke PR fixes from chat: "@Cursor create a pr for this command" (quoted case-study text; invocation method not stated) (R06 §5.3, §7).
- Blueground-style remediation of a Terraform change (vendor) (R05 §3.3).
- Resolve's GitHub-specific default permissions are not stated in the inputs; new tools default to Needs approval (R02 §1.8; R05 §3.3).

#### A7.2 Deploy watch and post-deploy checks

**Resolve** (R05 §4.2; R07 "Use cases"; R05 §3.1.3; R08 B5)
1. A background agent wakes on a deploy event (reads the changeset, builds a health plan, runs checks at 5 and 15 minutes after the deploy) and posts findings to the deploy channel (R07 "Use cases the post names").
2. A "Deploy health monitor" template watches a channel for deploys and runs post-deploy checks (R05 §3.1.3).
3. Deploy watches "catch degradation before it pages" (vendor, tag "Primary on-call") (R05 §4.5).
4. Deploy-change correlation: "Deployment checks ... Stops a bad build before it reaches prod" (R05 §3.3).
5. Pipeline gate example (skill): verify the prod deploy pipeline completed successfully for this deploy tag; deploy tag format `{github_run_id}.{attempt}-{7_char_sha}` (R05 §3.1.5 mockup).

**Traversal** (T05 §4.4; T09 §13.2)
1. Deployment & Patch Worker: watches every rollout; separates a bad deploy from everyday noise; rolls back; proposes a fix; verifies recovery (T05 §4.4; T09 §13.2).
2. Compare system behaviour before and after the deploy (T09 §13.2).
3. The Worker identifies a deploy correlated with an error spike and proposes reverting it (skill "Roll back failed deploy", T05 §2.5.4).
4. Example: "Did it cause the error spike we're seeing in checkout-service?" with a deploy SHA (T01 §2.3 prompt library); "Is the spike on the error rate dashboard related to the deployment that went out at 15:45?" (T01 §2.3 dashboards).

#### A7.3 Change-risk questions

- Traversal: "Which commit introduced this regression?" and "Look at recent changes to checkout-service and tell me if any of them could have caused this" (T01 §2.3 Code and PRs).
- Resolve: "What changed around checkout-api in the last 2 hours? Check deploys, config, feature flags, and infrastructure." (R01 §4.4).
- Resolve: the LaunchDarkly feature-flag changes are part of change investigation (R04 §4.1).
- Resolve: "Stops a bad build before it reaches prod" (vendor) (R05 §3.3).

### A8. Production Q&A and chats

#### A8.1 Resolve chats

**Resolve: what a chat is** (R01 §5.1–5.4)
- Chats are the interface to everything in Resolve: telemetry, investigations, tasks, and team knowledge in one conversation (R01 §5.1).
- Capabilities: vibe-debug systems (telemetry questions, debugging an issue or ticket, poking at a recent deploy); run a deep investigation via **Deep Investigation** or `/rca`; create a task from a one-off question; update team knowledge (Resolve.md, a runbook, or doc) (R01 §5.2).
- Every chat has skills loaded; type `/` to see them (R01 §5.2).
- Ad-hoc examples: "What services are running?", "Show me error logs from the payment service in the last hour" (R01 §5.2).
- Chat summaries: "How many pages did Resolve close and escalate for the payments team in the last 7 days?" (R01 §3.10).
- Surfaces: Resolve UI (sidebar or inside any investigation); Slack and MS Teams (@-mention in a connected channel or DM); AI assistant (ResolveAI plugin and MCP `ask` tool) (R01 §5.3).
- Plugin surfaces supported: Claude Code, Codex, Cursor (R01 §5.3).
- Deep investigation from chat: **Deep Investigation** button or `/rca`; behaves like an alert deep investigation; applies to standalone chats only (in an alert Triage thread replying continues as a chat; to escalate click **Continue Investigation**) (R01 §5.5).

**Resolve: ownership and sharing** (R01 §5.4)
- Owner **Me** (editable only by owner; exploration) or **Organization** (shareable; multiple members can contribute).
- Others do not see a chat unless the link is shared or the chat is pinned.
- Share: copy URL, or **Pin the chat to a team**.
- Auto-named from the first message; rename with the pencil in the sidebar or on Home under **Activity**. **Star** a chat for a personal bookmark list.

**Resolve: rate limits for chat** (R01 §13.1)
- User: 1 message per second, 5 per minute. Bot: 2 per second, 30 per minute. Organization total: 500 per minute.

**Resolve: MCP and API Q&A surfaces** (R02 §12.1; R05 §3.6)
- Resolve MCP server and REST API are programmatic surfaces. Named MCP tools seen: `resolve_query_telemetry`, `resolve_get_investigation` (R05 §3.6).
- Call from Slack, your CLI, your IDE, or another agent (R05 §3.6).
- MCP server beta (May 2026): "Call Resolve AI from any MCP-compatible client." Public API (April 2026) (R05 §3.6).

#### A8.2 Traversal production Q&A

**Traversal: investigations as Q&A** (T01 §1.1, §2.1, §2.3; T05 §3.5)
- Entry: the **Investigations** page (web app) or Slack/Teams mention; the user describes an incident or question in plain language. Output: "a triage with root cause candidates, timelines, and cited evidence" (T01 §1.1).
- Investigations return a root-cause summary with confidence (High/Medium/Low), citations, anomalies, timeline, and recommended next steps (T01 §2.1.4–2.1.5).
- Follow-ups in the web app or Slack thread drill into a symptom, slice the timeline, or request more detail on a signal (T01 §2.1.6).
- Changing the analysis time window requires a **new investigation** (T01 §2.1.6).
- Follow-ups to someone else's investigation run in **your own copy**; click **Send in new session** (T01 §2.1.6).
- Production Support: "One interface. Every answer." A single natural-language interface across metrics, logs, deploys, Kubernetes events, runbooks and GitHub PRs. Example: "Why did checkout latency spike around 3 PM yesterday?" cites metrics, GitHub, Kubernetes, logs, runbook (T05 §3.5).
- Onboarding Q: "I'm new on payments. What does payments-api depend on, who owns it, and what broke last time?" Answer table: dependency / owner / last incident (T05 §3.5).
- Follow-up chain example: "Errors this week" → "Is the search-api spike tied to Tuesday's deploy?" → "Has this happened before?" (T05 §3.5).
- Stated behaviour: "Follow the question, not a fixed view" (T05 §3.5).
- Prompt library categories and examples (verbatim in T01 §2.3): Active incident; Follow-ups; Service health; Dashboards; Visuals; System exploration/onboarding; Code and PRs; Alert trends; Post-mortems.
- Recommended depth: pick **Default** or **Lightning** next to the send button; pass `thinking_mode` on the API (T01 §2.1.2).

**Traversal: Slack and Teams Q&A** (T01 §8.1, §8.7–8.9; T01 §9.1, §9.6)
- Mention `@Traversal` in any channel the app was added to, or DM the app (T01 §8.1). Each DM message starts an investigation (T01 §8.5).
- Cross-channel: `@Traversal please summarize the alerts in #alerts-prod and #alerts-staging over the last 24 hours`; `@Traversal check #incidents-payments for related issues`. Traversal can only read channels it has been added to (T01 §8.8).
- Investigation output in Slack: report with citations, visuals as images, link to the web app, feedback option, memory proposal card (T01 §8.6). Teams output list omits feedback and memory card (Part C).
- Teams: receive reports in the thread where the investigation started (T01 §9.1–9.2). Example: `@Traversal checkout latency spiked around 14:05 UTC. What happened?`

**Traversal: MCP Q&A** (T01 §10.2, §10.5; T05 §5.4)
1. The agent calls `investigate` with the problem, what it can access locally, and how focused to be; default depth is `lightning` with a first pass typically returned in 30 seconds to 2 minutes (vendor-stated typical time).
2. Traversal returns findings plus next steps; the local agent runs them and feeds results back; calls repeat with `follow_up_session_id`.
3. Tools: `investigate`, `read_investigation`, `read_citation`, `list_investigations`, `product_feedback`, `list_knowledge`, `read_knowledge`, `list_workers`, `read_worker`, `read_worker_feed`, `send_to_worker`.
4. MCP calls cannot change systems except through write-capable MCP tools or write-scoped connections (T01 §10.7).
5. Demo: a developer asks Claude Code to restore cart-api's DB pool to 50 and check production before committing; Traversal returns "Safe to merge"; the agent commits "Restore cart-api DB pool to 50 (reverts #2291 change)" (T05 §5.4).

**Traversal: visuals in answers** (T01 §2.2.4; T05 §2.2.4)
- Visuals: Health board; Trend card; Comparison board; Timeline report; Topology map; Alert noise board. Colours: green good, orange watch, red act. Visuals are static; to dig into a number ask a follow-up. In Slack/Teams visuals are images; to expand, open the investigation in the web app (T01 §2.2.4).
- Prompts: "Show the health of checkout-api as a board."; "Chart p95 latency for the last day."; "Make a one-page report of this investigation." (T01 §2.3).

**Traversal: system exploration answers** (T05 §3.5; T01 §2.3 system exploration)
- "What does payments-api depend on, and has anything changed recently?"; "What should I know about this service before going on-call?" (T01 §2.3).
- Topology map: what a service depends on and blast radius (T01 §2.2.4).


### A9. Apps, dashboards, and shared outputs

#### A9.1 Resolve Apps (live pages built from a chat)

**Workflow WF-A9-01: building and publishing an app** (R01 §8.1–8.2)
1. Build in any chat, including an investigation's chat. Or click **New** on the **Published Apps** page to start from a template or an existing Grafana or Datadog dashboard.
2. Publish: Resolve confirms the title and owners before going live. Owners can be people or teams.
3. Share the link, or **highlight** the app to pin it to the top of the team's **Published Apps** page.
4. Ask and iterate: each update creates a new version; owners can roll back to any earlier version.
- An app turns a report or dashboard built in a chat into a live page the org can open, search, and return to. Data loads from integrations each time someone opens it. Users can ask about the app or ask it to change (R01 §8.1).

**Permissions** (R01 §8.2)

| Action | Anyone in the org | Owners |
|---|---|---|
| Open, search, ask about, highlight | Yes | Yes |
| Add to saved data (comments, notes) | Yes | Yes |
| Publish an update or roll back | No | Yes |
| Rename, relabel, change owners, delete | No | Yes |
- Every member of an owning team counts as an owner. Live data loads with the viewer's own access. Data captured into an app at build time is visible to everyone in the org; review before publishing; retention period not stated (R01 §8.2, §17.2).
- Billing: users pay only for the chats used to build and interact with the app (R01 §8.3, §14.7).

**Example apps (vendor-built)** (R01 §8.4)
- Feature rollout: headline tiles (DAU, orgs using the feature, page views, publishes, errors); daily adoption chart; environment and user filters; health tabs.
- Issue fix tracking: current state summary; key numbers (linked alerts, affected customer orgs, alerts since fix merged, PRs by status); timeline tree of cause, code, flags, PRs; time ranges (full, since fix merged, last 7 days).
- Analysis tool: run picker (first run is baseline); summary sentence vs baseline; tabs for quality, cost, latency with confidence intervals; export as Markdown, CSV, or link.

#### A9.2 Resolve dashboards and widgets

- Dashboard guidance is team knowledge: Resolve auto-generates guidance for dashboards added from Datadog, Grafana or New Relic; users can edit it (R01 §10.7).
- Generated dashboards built on the fly for a task (2024 UI concept) (R08 B4).
- Shared investigation surface (Workbench): engineers trace which hypotheses agents pursue, run their own investigation in parallel, steer agents with new evidence; evidence embedded in the report; users can pull and edit source queries and run actions from Workbench (R07 "Co-work with agents"). Availability: "Available today" per R07; Gametime notes investigation agent teams with no release date (R08 §1, Part C).

#### A9.3 Traversal visuals, Worker scratchpad visuals, and Analytics

- Visuals appear in answers, Workers, and the scratchpad and private chat; images in Slack/Teams are SaaS-only (T01 §2.2.4).
- **Analytics** page for admins: date ranges 7d/30d/90d; tabs **At a glance**, **Usage**, **Trend**, **Heatmap**; metric cards Sessions, Active users, Sessions per user, New users; session list with **Investigation name**, **User**, **Timestamp (UTC)**; **Export** to CSV or PNG; filters and date ranges in the URL; "Analytics API" for scorecards (T05 §7.1–7.2).
- Analytics is product usage, not production analytics; no retention period or role restriction is stated (T05 §14 gaps).
- Worker Impact panel (this month vs last month): engineering hours saved and downtime averted (see A11.7).

#### A9.4 Traversal Knowledge artifacts from a session

- **Skill proposal**: "Traversal proposed a skill, From live investigation INC-2187 - checkout latency spike", with **Dismiss** and **Add skill** (T05 §2.5.4).
- **Memory proposal**: when something durable comes up mid-investigation, Traversal drafts a memory and asks before keeping it; approve/reject in session, in Slack's review card, or in Knowledge Bank (T01 §6.6; T01 §8.6).
- Reports can be shared: **Share** and **Copy link** buttons; "Create postmortem", "Apply fix", "View pull request" on RCA reports (T05 §3.2).

### A10. Custom agents and Custom Workers

#### A10.1 Resolve custom agents

**Three composable primitives** (R05 §3.6)
1. **MCP**: Resolve exposed as an MCP server. Mockup: a Claude Code prompt "I noticed checkout-service has been slow today. Is the CPU utilization high?" calls `resolve_query_telemetry` ("2 anomalies found") and `resolve_get_investigation` (status concluded, 8 evidence items); result includes recommendations (terminate blocking query, add `statement_timeout`, rewrite an aggregation) with link "View in Resolve". Vendor mockup.
2. **API**: `POST /v1/investigations` (Go client mockup) with fields `Trigger`, `Title`, `Services`, `Context` (ticket_count, common_symptom, sample_ids, first_seen_at), `Runbook`. Mockup result "Triaged · 8s".
3. **Skills**: skills synced from a repo (e.g. `pg-replication-lag`, `kafka-consumer-lag`, `deploy-health-check`, `rds-cpu-investigation`, `oncall-handoff`, `incident-postmortem`); "Resolve consumes the runbooks, internal tools, and tribal knowledge your team has already built." (R05 §3.6).
- Workflow: "Call Resolve from Slack, your CLI, your IDE, or another agent." Most teams start with MCP.
- Recent: MCP server beta (May 2026); Public API (April 2026) (R05 §3.6).
- Access: "Through your existing auth and permissions." Security: read-only by default, scoped action permissions, audit log on every call. Self-hosted "talk to us" (R05 §3.6 FAQ).
- Custom agents for the user: "Describe the work once and ResolveAI spins up agents to do the job continuously, without you building or hosting anything." Configure in plain language: describe the work, the trigger, and the limits (R05 §4.1, §4.4).

#### A10.2 Traversal Custom Workers

- Given a mission in plain language at deploy time. Example missions and channels: deployment channel (watch a rollout and flag a regression-causing change), support channel (surface recurring problem behind customer reports), team or project channel (keep a running picture) (T02 [44]; T01 §3.2).
- Custom instructions are required for Custom and up to 5,000 characters (T01 §3.6.6; T01 §3.7.3).
- Custom Worker for PR review: "review every PR and patch against the PWM before it merges" (T05 §4.4; T09 §13.2).
- Custom Worker: "configure for any reliability workflow" (T09 §13.2).
- Beta status not stated (Part C).

#### A10.3 Customizing a Worker or agent's behaviour

- Three layers of instructions: Personalization (every investigation you run, Slack and web); Channel custom instructions (every investigation in that Slack channel from anyone, including auto-triggered); Worker custom instructions (one Worker, or future Workers from an auto-deploy rule). Channel instructions win on conflict; in a DM or web app only personal instructions apply. No layer can override security guardrails or evidence and citation rules (T01 §5.1).
- Types: investigation steps; known failure modes; runbooks and references; response format; priorities (T01 §5.2).
- Worker instructions are the only layer that shapes **when** a Worker acts (T01 §5.3).
- Edit in chat: a user states the change in Slack, Teams, or a web Worker and the Worker updates its own instructions; "The direction persists days later" (T02 [43]).
- Distinction (vendor changelog): a **memory** is a fact about the systems, held until a person approves; a **schedule** sets when a Worker checks in; a **standing instruction** governs how one Worker handles one channel (T02 [43]).

### A11. Worker feature set (every Worker)

#### A11.1 Worker kinds and deploy-time choice

| Kind | Purpose | Status (source) |
|---|---|---|
| **Incident Worker** | High-severity incidents; joins at declaration, helps to resolution; writes the post-mortem at the end | Generally available (Sep 2, 2026) (T09 §16; T02 [45]) |
| **Alert Worker** | Alert channels worked on an ongoing basis; triages alerts and catches incidents sooner; replaces earlier Alert Intelligence | **Public beta** (T01 §3.5; T02 [45]) |
| **Custom Worker** | Neither incident nor alert feed; mission in plain language | Status not stated |

- The launch post says Incident and Alert Workers "now work as a team, passing full context from triage to investigation to full remediation" (T05 §4.4; T09 §13.2: "everything an Alert Worker has learned passes straight to the Incident Worker").
- Worker deployment can be via the web console, Slack/Teams commands, or auto-deploy rules (A2.1).

#### A11.2 Scratchpad, activity feed, private chat, schedules, custom instructions

Covered in detail in A2.2–A2.5 and A10.3. Summary of each feature's user-visible behaviour (T01 §3.6):
- Scratchpad: current synthesis, updated and flagged to user; citations on every item; Refresh button.
- Activity feed: searchable mirror of what the Worker sees and does; message the Worker from it; read-only Slack threads.
- Private chat: personal conversation; never appears in the channel.
- Schedules: as A2.5.
- Custom instructions: as A10.3.

#### A11.3 Starting, stopping, deleting

- Start: see A2.1 (Slack command, Teams command, web deploy form). Type-specific start forms show the previous type and instructions after a stop (T01 §3.6.6).
- Stop: see A2.4. Anyone in the channel can stop; Edit Worker for Org member or higher (T01 §3.6.6).
- Delete: in **Edit Worker**, click **Delete Worker** and type the Worker's name to confirm. Deleting stops it and removes it from the web app; a new Worker can be deployed to the same channel. Auto-deploy rules and triggers do not bring it back (T01 §3.6.6).
- Rename, change type, delete: Edit Worker (T01 §3.7.4).
- Pin a Worker: the **Workers** page pin appears in the left sidebar with a live status beacon and a platform badge; hovering shows what the Worker is working on; **Unpin** action (T02 [37]).

#### A11.4 Fleet view (Workers console)

- Open at `app.traversal.com/workers` (T01 §3.7).
- Each row: the Worker and where it lives; when it last updated; status (**Urgent**, **Attention**, **Stable**); one-line summary. The Worker sets and re-evaluates its own status.
- Newly deployed Workers show a rotating state **Working… / Deploying… / Configuring… / Traversing…** (T01 §3.7.7).
- Filters: Worker type, status, last update; Stopped Workers hidden unless requested. Search; pin; see recent investigations and participants.
- Alert Worker console columns: Name (channel name), Updated, Status, Summary; filters "Worker type: Alert", "Updated: Last 48h", "Severity: All", "Sort: Updated"; count "All Workers 8 / 12"; buttons **Deploy new Worker**; search (T05 §3.1.1).
- Status examples (mockup): `#alerts-payments` Urgent; `#alerts-database` Attention; `#alerts-k8s-prod` Stable (T05 §3.1.1).

#### A11.5 Channel and visibility rules

- Most Workers are visible to everyone in the Traversal organization (T01 §3.7.8).
- Hosted orgs only: a Worker in a Teams group chat, meeting chat or private channel is visible only to members of that chat; leaving removes access; BYOC does not restrict these yet (T01 §3.7.8; T02 [9]).
- Matching is by email; the Traversal and Teams accounts need the same email (T01 §3.7.8).
- Teams standard and shared channels stay visible to the whole org (T01 §3.7.8).
- Private channels need the Teams app package **1.6.0** or later; updating an existing installation does not grant the required permission; an older package leaves private-channel Workers hidden from everyone; fix by emailing support; preapproved apps also need `ChannelMember.Read.Group` (T01 §3.7.8).
- Read-only Slack channels block Workers; an org admin can change the channel **Mode** in **Settings → Channel management** (T01 §3.7.5).
- Troubleshooting table for "can't deploy": Deploy controls disabled ("Available once…") → finish connecting integrations or wait for indexing; Slack/Teams can't be selected → integration not connected; channel listed but not selectable → already has a Worker, even if stopped; **Read only** → channel mode; **Scan workspace** or auto-deploy disabled → "Limited to admins only" (T01 §3.7.5).

#### A11.6 Worker limits and usage

- Worker limits are configured per mode (Incident, Alert, Custom): **Daily limit** (resets at start of day) and **Cycle limit** (resets at start of month). A Worker needs usage under **both** to start an investigation. A single Worker can have its own limit from the **Workers** view (T01 §7.8).
- A Worker warns the channel when approaching a limit; explains when a limit blocks a new investigation and when it resets; keeps answering from the channel and existing investigations; can follow up on existing investigations (T01 §7.11).
- Per-worker admin caps: "how many investigations each Worker starts, per day and per cycle" (T01 §3.7.9).
- Defaults not stated (Part C).
- Full limit model: see the billing and limits area (not in this file).

#### A11.7 Worker Impact (value panel)

- Panel in the console header, **Worker Impact**: what Workers did this month vs last month. Two measures: **Engineering hours saved** (by Incident and Alert Workers) and **Downtime averted** (reported separately).
- Method: incidents credit each **responder** (a person who posted shortly after the Worker joined) with the share of their time Traversal removed; alerts credit each Worker response with the time a person didn't spend reading, deciding, and finding the cause.
- Assumptions (fixed for every org): incident length 4 h; share of an incident a responder is hands-on 30%; share of that effort removed 10%; responders never pulled in at all 10%; time saved per alert response 10 min. Downtime averted applies the same 10% to incident length. Both figures are "high-level estimates" [vendor estimate].
- Month-over-month compares equal elapsed days (T01 §3.7.10).

#### A11.8 Custom instruction layers and channel controls (Slack/Teams)

- **Settings → Channel management**: lists every Slack channel Traversal is active in; per channel turn on **Alert Intelligence** and set **Custom instructions** (T02 [65]).
- **Settings → Personalization**: **Instructions for Traversal** (T01 §5.1).
- Channel-level instructions can affect whether a Worker's timing changes is not stated (Part C).

#### A11.9 Worker product claims (for context)

- Five behaviour principles (vendor): works wherever the incident is (Slack, Teams, or web "even when no channel exists yet"); always in control (one-click remove); never loses the thread (no degradation as the conversation grows); reads the room (knows when to open a thread, when a one-line ack is enough, and when to stay quiet, "errs toward silence"); closes its own loop (knows when an incident is remediated and writes the postmortem) (T05 §4.3).
- Autonomy phases: invoked, background, proactive (T05 §4.1; T06 post 10).
- Workers "run on the same foundation" as investigations; "Autoresearch" continuously experiments across live workloads and feeds improvements back (T09 §13.2) [vendor claim].
- Workers' context: "Context that compounds" — sharper as context accumulates across hours or days; cost "stays flat over a long incident" [vendor claim] (T06 post 10).


### A12. Knowledge that shapes workflows (summary; full model is in the knowledge area)

- **Resolve**: Resolve.md (team instructions, ~10,000 characters advisory); alert runbooks (full content when linked to an alert rule); dashboard guidance; docs; skills (Agent Skills format, `name` 1–64 characters, `description` up to 1024 characters; bundled scripts not executed). Skills are invoked by description match in investigations and tasks, or by slash command in chats (R01 §9–10).
- **Resolve**: the escalation criteria free text (up to 40,000 characters) apply to every alert the team's filters cover; alert-specific guidance belongs in runbooks (R01 §3.7).
- **Traversal**: Knowledge Bank with four sections: **Traversal Wiki** (auto-created, read-only, comments allowed), **Memories** (auto-created; approved by a person), **Uploaded docs** (Markdown, text, CSV, TSV, JSON, YAML, PDF), **Skills** (Markdown up to 10 MB each; `skill-name/SKILL.md`) (T01 §6.2–6.6).
- **Traversal**: write the skill description for the trigger ("When the payments service alerts" beats "payments runbook") (T01 §6.4).
- **Traversal**: skill use in an investigation: **+** → **Add skills**, or type the skill name and press **Tab** (T01 §6.4).
- **Traversal**: skills take effect on next investigation; uploaded docs and approved memories take effect after publishing; running investigations keep the version they started with (T01 §6.9).
- **Traversal**: memories cannot be added by hand; tell Traversal to remember something in a session (T01 §6.6).
- **Resolve**: "Engineer corrections become reusable skills" (vendor) (R07 "Platform powering the agents").

### A13. Where each workflow runs (surface matrix)

| Workflow | Resolve surface | Traversal surface |
|---|---|---|
| Alert triage / paging | Paging tool (Datadog On-Call, PagerDuty, incident.io, Rootly, Splunk On-Call); alert thread in Slack/Teams; daily digest DM; On-call & Investigations page | Alert channel (Slack/Teams); alert thread reply and reaction; Workers console |
| Incident co-pilot | Incident channel (Slack/Teams; auto-join webhook or name pattern); agent summary message; Issue | Incident channel; Worker scratchpad; activity feed; private chat |
| Postmortem | Chat or skill; investigation canvas | Proactive (Worker, in channel/thread); `@Traversal` in Slack/Teams; web app |
| Remediation | Approval card in web app, Slack, Teams; Action History | Approval request in web app, Slack, Teams; Actions activity tab |
| Tasks/automations | Chat, Slack/Teams DM, Resolve UI; task page | Slack automations (channel join, message, scheduled); Worker schedules; web app |
| Issues | Issues page; chat; MCP; Issue Workflow Tasks | Not documented as an object in the inputs |
| PR / change risk | GitHub/GitLab (App for GitHub); deploy event tasks | PR comment in-thread; Custom Worker; MCP in coding agent |
| Production Q&A | Resolve chat (UI, Slack, Teams, plugins for Claude Code/Codex/Cursor, MCP) | Web app Investigations page; Slack/Teams mention; MCP (Claude Code, Cursor, ChatGPT, others) |
| Apps / visuals | Published Apps page | Visuals in answers; Analytics page; Worker impact panel |
| Custom agents | MCP, API, Skills; custom background agents | Custom Workers; Custom instructions; auto-deploy rules |
| Worker features | n/a (Resolve has no Worker object in the inputs; equivalent is a background agent) | Scratchpad, activity feed, private chat, schedules, custom instructions, Workers console |


---

## Part B — Side-by-side comparison table

| # | Feature | Resolve AI | Traversal | Sources |
|---|---|---|---|---|
| B1 | Page entry point | Paged first via the paging tool (Primary On-Call); alerts pick up automatically | Alert channel reply, or Alert Worker console | R01 §3.1; T01 §3.5.1 |
| B2 | Routing control | Per-filter level Off / Investigate / Handle pages; pending change applied with **Review and apply** | Not a routing control; Worker never changes paging/routing unless write access and action policy allow | R01 §2.3; T05 §4.3; T01 §3.5.5 |
| B3 | Decision vocabulary | Closed / Escalated / Would close / Would escalate / no decision | Verdicts: Address Now / Address Soon / Alert Needs Update | R01 §3.6; T01 §3.5.2 |
| B4 | Decision clock | Deep investigation runs; decision "right away"; site: 0:50 decision, 5:00 window | Reply within seconds; no documented decision clock | R01 §3.1; R05 §3.2; T05 §4.1 |
| B5 | Trust-building | Filter on Investigate records Would close/Would escalate | Shadow not named; Alert Worker reacts and replies; corrections by thread reply | R01 §3.4; T01 §3.5.5 |
| B6 | Fallback when agent does not decide | Policy timeout moves page to rotation (value not stated) | Not documented (Workers do not page) | R01 §3.9 |
| B7 | Dedupe / grouping | Alerts and investigations tied to one Issue; repeats collapse | Repeat alerts reuse prior work; duplicate fires linked to one response; grouped into one thread | R01 §7.2; T01 §3.5.2, §3.5.5; T05 §3.1.2 |
| B8 | Noisy alert tuning | Roadmap (alert tuning as background-agent task); Knowledge updates as reviewable diffs | Tune Alert Definition draft; Review/Approve; Alert Worker proposes threshold changes | R07; T02 [76]; T05 §3.1.3 |
| B9 | Incident entry | Auto-join webhook (channel created by incident tool) or name pattern; invite `@Resolve` | Auto-deploy rule on name prefix (public channels); workspace scan; `/traversal worker start`; channel join trigger | R01 §4.2; T01 §3.4.6, §3.7 |
| B10 | Incident output | Agent summary message (pinned in Slack); findings with evidence links | Scratchpad with citations; threaded findings; activity feed | R01 §4.1; T01 §3.6.1 |
| B11 | Quiet controls | "Stop chiming in", "stop posting updates", "go quiet"; Mute updates for everyone; auto-resume after 96 h | Errs toward silence; stop proactive mode clears schedules; Stop command | R01 §4.5–4.6; T01 §3.6.6 |
| B12 | Late joiners | Catch up new participants (private summary, Slack only) | Read scratchpad, or private chat | R01 §4.2; T01 §3.4.2 |
| B13 | Recheck / schedule | Scheduled tasks (cron/interval, user time zone) | Schedules inside a Worker: one-time or recurring, auto-expiry for >1/day recurring | R01 §6.2; T01 §3.6.4 |
| B14 | Post-mortem | Postmortem in team format (skill-driven); generated after resolution | Proactive on consensus, manual, or web; sections Summary / Timeline / 5 Whys / initial analysis / suggested alerts | R01 §4.4; T01 §2.5 |
| B15 | Remediation | Actions with Blocked / Needs approval / Always allow; approval card; GitHub "Runs as" approver | Actions policies Blocked / Ask first / Always allow; approval card; one-hour expiry; self-healing via fixes | R02 §1; T01 §4 |
| B16 | Approval expiry | Not stated | One hour | T01 §4.5 |
| B17 | Audit of actions | Action History (admin page) and audit log export | Activity tab with 90-day range and CSV export | R02 §1.12; T01 §4.7 |
| B18 | Background work | Background agents: schedule, event, or message triggers; durable tasks | Schedules, Slack automations, Workers' timers and signals | R07; T01 §8.3, §3.6.4 |
| B19 | Background work limits | Credit caps pause scheduled tasks; Run now unless Block manual work | Per-member, per-service-account, per-Worker, daily and cycle limits | R01 §6.6, §14; T01 §7 |
| B20 | Issues | First-class Issue record; daily status update; merge and reopen; Issue Workflow Tasks | Not documented as a record; Linear/Jira follow-up via Actions | R01 §7; T01 §4.4 |
| B21 | PR review | App for GitHub; fix PRs with evidence; reply to review threads | Risk verdict per PR in-thread; PR-check comment; Code Resilience via MCP | R03 §6.3; T05 §5.6.2, §3.4 |
| B22 | Deploy watch | Post-deploy checks at 5 and 15 min; deploy-event triggers | Deployment & Patch Workers; roll back, propose fix, verify | R07; T09 §13.2 |
| B23 | Chat Q&A | Chat UI, Slack, Teams, plugins, MCP; Deep Investigation or `/rca` | Web app, Slack/Teams mention, MCP; Lightning/Default depth | R01 §5; T01 §2.1.2, §10 |
| B24 | Live pages | Apps: publish from chat; owners; version rollback | Visuals in answers and reports; Analytics page; no app object | R01 §8; T01 §2.2.4 |
| B25 | Custom agents | MCP, API, Skills primitives; custom SRE agents | Custom Workers; Custom instructions | R05 §3.6; T02 [44] |
| B26 | Tasks/Workers placement | Slack/Teams channel or DM; task page | Slack/Teams channel; web shared Worker (no channel) | R01 §6.3; T01 §3.7.4 |
| B27 | Visibility of agent work | Org-scoped by default; Personal agents private by default | Most Workers org-visible; Teams group/meeting/private-channel Workers visible to members only (hosted orgs) | R01 §6.3; T01 §3.7.8 |
| B28 | Investigation budget | Triage 250/h, 750/day; Deep 30/h, 100/day (per org, default) | Per-member, service-account, Worker limits; org ceiling | R01 §13.2; T01 §7 |
| B29 | Integrations for workflows | 60+ integrations (vendor) | 35 native plus MCP; read-only by default | R06 §2.6; T01 §1.2 |
| B30 | Surfaces | Resolve UI, Slack, Teams, CLI, IDE plugins (Claude Code, Codex, Cursor), MCP, API | Web app, Slack, Teams, MCP, REST API | R01 §5.3; T01 §0.1, §10 |

---

## Part C — Contradictions and unknowns

### C.1 Contradictions (both sides kept)

1. **Adaptive triage.** Adaptive "runs Triage first, then decides" (R01 §2.5) vs "may skip Triage for alerts that appear consistently low-value" (R01 §17.1 C1, alert-modes FAQ). Limits and billing say Adaptive "starts every alert as a triage" (R01 §13.2; R01 §14.2).
2. **Handle-pages cost.** Limits: handling pages "costs nothing extra" over the investigation (R01 §13.3); each page draws from the deep budget (default 100/day) and is billed as an investigation (R01 §13.2–13.3). Reads as "no separate charge", not "no cost" (R01 §17.1 B1).
3. **Tasks billing.** Tasks are one of five billable actions and also "metered as Chats" unless the contract lists them separately (R01 §14.2, §6.6). Default not stated (R01 §17.1 B2).
4. **Escalation window.** Site: decision at 0:50, "your escalation window" 5:00, then the engineer is paged (R05 §3.2; R06 §8.1). Docs: fallback timeout is set on the escalation policy in the paging tool; value not stated (R01 §3.9; R04 §0.3). The 5:00 figure is a mockup value.
5. **Primary On-Call availability.** The SRE-1 launch post says Primary On-call "is generally available" (R09 §2.2; R08 §9). The site says "Two weeks from shadow mode to taking live alerts" and that Salesforce is a dark-launch result (R06 §3.9; R06 §10); R06 §12 item 16 flags that whether any customer runs it live is not stated.
6. **Triage mode status.** The May 2026 launch post lists Triage mode as "early access" (R07 "Delegate on-call to agents"); the docs and the July how-to present Triage as a standard mode (R01 §2.4; R07 "How to delegate").
7. **Actions launch date.** Governed actions named in the May 21, 2026 launch post (R07 "Agents that run your software"); the dedicated "Building agents you can trust to act in production" post is dated Dec 14, 2026 and calls itself the launch of Resolve Actions (R07). Both are kept; the Dec post is the Actions launch.
8. **Read-only vs write.** "No write access: Your data remains unchanged" (R06 §6.2) vs fix PRs, rollbacks and applied fixes (R06 §12.2; R05 §3.3). Writes are per-integration, not default.
9. **Who can make a task less strict.** The Actions page says only an org admin can make a task less strict (R05 §3.3; R07 Primitive 1). The tool-permissions page says a non-admin can make a task less permissive but not more; "Admins can set any permission on a Task". Statements are consistent only if "your" means a non-admin (R02 §1.6).
10. **Incident close: "Closed" vs "Resolve alert group".** Decision text says "Closed"; the setting is labelled **Resolve alert group**, not explained (R01 §17.1 P1).
11. **Postmortem placement (Traversal).** Post-mortem page: proactive and manual post-mortems posted "in the channel" (T01 §2.5.3 note; T02 [87]). Worker page: "in a thread with a summary, 5 Whys..." (T01 §3.4.4). Both kept.
12. **Post-mortem sections.** Worker page: "cited summary, timeline, root cause analysis, prevention recommendations" vs post-mortem page's five sections (T01 §2.5.3).
13. **Worker availability.** Workers "generally available" (T01 §3.2; T09 §16) vs Alert Workers "public beta" (T01 §3.5; T02 [45]). Custom Workers' status not stated.
14. **Worker type labels.** "Alerts" (chat forms, T01 §8.4, §9.4) vs "Alert worker" (web deploy form, T01 §3.7.3).
15. **Auto-deploy scope.** Auto-deploy covers public channels only (T01 §3.7.6) vs Teams channel-join triggers deploy a Worker on channel creation in any team where Traversal is installed (T01 §9.3). Whether the public-only rule applies to Teams is not stated.
16. **Trigger management admin-only.** Slack: only org admins can register, view or delete triggers (T01 §8.3). Teams page does not state it (T01 §9.3).
17. **Channel-join trigger matching.** Slack: name, topic, or description (T01 §8.3). Teams: name or description only (T01 §9.3).
18. **Teams feedback and memory cards.** Slack output includes feedback and memory-proposal card (T01 §8.6); Teams list omits both (T01 §9.5).
19. **Channel instructions vs Worker timing.** Channel instructions apply to "every investigation in a Slack channel" including auto-triggered ones; Worker instructions are "the only layer that can shape when a Worker acts". Whether channel instructions affect timing is not stated (T01 §5.1, §5.5, §11.1 C11).
20. **Approval mechanism for autonomy.** Actions policy (admin, per action) vs the chat-granted autonomy in the self-healing mockup ("Apply ... on your own from now on"). Which governs is not stated (T05 §3.3.2; T01 §4.3).
21. **Rollback default.** The Safest Way post puts state-dependent remediation (including rollback) behind a human; the SDLC post says Deployment & Patch Workers roll back failed deployments on their own (T09 §5 note; T09 §13.2). Default not stated.
22. **Traversal policy vocabulary.** Docs: Blocked / Ask first / Always allow (T01 §4.3). Launch post: Automatic / Approval required / Blocked (T08 "Introducing Actions"). Both sets are the same three ideas.
23. **Resolve policy vocabulary.** Blocked / Needs approval / Always allow (R02 §1.2; R05 §3.3); Resolve's "Runs as" for GitHub is the only identity exception (R02 §1.10).
24. **Traversal Actions "Merge a PR".** Max policy Ask first (T01 §4.4). Launch post: "merging a pull request is the engineer's job" (T08). Consistent; kept for completeness.
25. **Lightning / Ultra.** The SDLC post names an **Ultra** mode and "Lightning/Ultra modes" (T09 §13.2); the docs name only `default` and `lightning` (T01 §2.1.2); the web composer and mockups use "Fast"/"Deep"/"Auto" (T05 §2.6). Names differ by generation.
26. **Traversal Worker start date.** Public beta June 30, 2026 (T02 [60]; T06 post 10) and GA Sep 2, 2026 (T02 [45]; T09 §16). Both kept as a timeline.
27. **Alert Worker GA vs beta.** SDLC post says Alert and Incident Workers "generally available since this summer" (T09 §13.2) while the GA post and changelog say Alert Workers are public beta (T09 §16; T02 [45]).
28. **Traversal Worker types: live transcripts.** Changelog: live transcripts in private beta (T02 [55]); the Worker post says Workers ingest "live-call transcripts" as a standard input (T06 post 10).
29. **Traversal "Read-only by default" vs writes.** "Read-only, always" (T05 §8.1) vs self-healing creates branches, opens and merges PRs, rolls back deploys, blocks IP addresses (T05 §13 item 2; T05 §8.3).
30. **Traversal Worker "never touches alerting" vs Alert Worker threshold changes.** Workers "never touch your alerting, paging, or routing on their own" (T05 §4.3; T08) vs Alert Worker threshold change applied after approval (T05 §3.1.3; T02 [76]). The approval gate reconciles them; not stated explicitly.
32. **Resolve: Triage outcomes.** Site lists close, mitigate, or escalate (R05 §3.2); docs' Primary On-Call decisions are Closed or Escalated only (R01 §3.6); the July how-to lists silence, group, route to another team, or continue investigating (R07 "Triage"). Kept as three vocabularies.
33. **Resolve: mitigation approval.** Incidents page: "every mitigation waits for an engineer" (R05 §3.1.2). Primary On-call: "Where your policies permit, makes the fix and verifies recovery before closing" (R09 §2.2). Policy-dependent.
34. **Resolve skills bundles.** Skills page: bundled scripts, references and assets are not executed or fetched (R01 §9.3). Repo-synced skill folders are shown in the custom-agents mockup (R05 §3.6) and background agents "use the customer's internal skills" (R07). Bundled-file support is therefore unclear.
35. **Resolve: tuning and reinvestigation cost.** Whether Reinvestigate creates a new billable investigation is not stated (R01 §15; R01 §14).
36. **Resolve SRE-1 and "Exclusive fine-tuning".** Security: models "tailored specifically to your data" (R06 §6.2) vs SRE-1 is "our own model", trained in simulated environments (R06 §1.3). Not stated whether SRE-1 is fine-tuned per customer.
37. **Resolve MTTR claim.** "10x faster MTTR" vs "~60% decrease in MTTR" on the same page (R06 §2.1, §2.4).
38. **Resolve "closes 80% of pages".** Vendor 80% (R06 §3.2); Salesforce ">70%" in dark launch (R06 §3.9); "closes up to 80%" (R09 §2.2). Scope differs; kept as vendor claims.
39. **Traversal Worker log claim.** Workers "run across hundreds of real incidents" (T09 §16) vs "more than 2,200 Workers handled over 100,000 alerts" (T09 §13.1). Not contradictory; vendor claims.

### C.2 Unknowns and gaps (what the inputs do not say)

- **Resolve**: trust-building duration (only "before putting Resolve on the pager") (R01 §17.2).
- **Resolve**: fallback timeout length on the escalation policy (R01 §17.2; R04 §0.3).
- **Resolve**: how the "team's past engagement" is weighted in Adaptive (R01 §17.2).
- **Resolve**: deep-investigation duration and per-run cost (R01 §17.2).
- **Resolve**: daily digest recipient list maintenance (R01 §17.2; R01 §3.10).
- **Resolve**: Daily digest "Daily digest channels" default and "End-of-workday digest" default (R01 §3.10 table says Not stated / Optional).
- **Resolve**: retention of app data (R01 §17.2).
- **Resolve**: the Issue record data model, Issue states, and fix-tracking fields beyond the pages (R01 §7; R06 §2).
- **Resolve**: which of the "60+ integrations" are used for workflows (R06 §7 gap).
- **Resolve**: who can change an Organization-owned chat beyond "multiple users can contribute" (R01 §17.2).
- **Resolve**: the on-call "Sev" mapping and how urgency maps to pages (R06 §13 gap "Escalation: paging policy").
- **Traversal**: Custom Worker beta status (T01 §11.2; T01 §3.2).
- **Traversal**: default values for limits (per-member, per-service-account, group, per-Worker) and the organization ceiling (T01 §7.5–7.9; T01 §11.2).
- **Traversal**: model used for investigations; evaluator details (T01 §11.2).
- **Traversal**: how the "consensus" for proactive post-mortems is detected (T01 §11.2).
- **Traversal**: whether Teams supports feedback and memory cards (T01 §9.5).
- **Traversal**: whether channel-level Slack instructions affect a Worker's timing (T01 §11.2).
- **Traversal**: Issue object and Issue workflow (not in inputs).
- **Traversal**: interval of the Alert Worker "scheduled alert-health reviews" and handoff schedule defaults (T01 §3.5.4).
- **Both**: how many Workers or tasks one org can run (no quota stated for Resolve tasks; Traversal per-Worker limits only) (R01 §13.5; T01 §7).
- **Both**: exact approval-card fields beyond the ones listed (R07; T01 §4.5).
- **Both**: session expiry for approval cards on Resolve (not stated; Traversal is one hour).
- **Both**: export formats for audit logs (Resolve audit: SIEM export procedure in R02 §2.5; Traversal CSV) — schema details not in inputs.

---

## Part D — Functional requirements

IDs are `REQ-WF-nnn`, numbered in order. Tag: [R] Resolve, [T] Traversal, [R,T] both. Each line is one testable statement.

### D.1 Alert triage and Primary On-Call


- **REQ-WF-001**: Alert filter creation from a condition set with a live match count for the last 24 hours. [R]
- **REQ-WF-002**: Three alert-filter levels: Off, Investigate, Handle pages. [R]
- **REQ-WF-003**: A filter change into or out of Handle pages stays pending until an admin clicks Review and apply. [R]
- **REQ-WF-004**: Review and apply shows the paging-tool changes it will make, or the manual steps to make them. [R]
- **REQ-WF-005**: A Handle-pages filter always runs a deep investigation and offers no mode choice. [R]
- **REQ-WF-006**: An Investigate filter offers Adaptive (default), Triage, and Always deep investigate. [R]
- **REQ-WF-007**: Pages route to Resolve first; the engineer is paged only on escalation or timeout. [R]
- **REQ-WF-008**: Each paging alert records exactly one decision: Closed, Escalated, Would close, Would escalate, or no decision. [R]
- **REQ-WF-009**: A decision record shows the plain-language reason, cited evidence, and time-to-decision from alert firing. [R]
- **REQ-WF-010**: A close is allowed only with cited evidence; an unconfirmed close becomes an escalation. [R]
- **REQ-WF-011**: Resolve escalates immediately without investigating when the credit limit has been reached. [R]
- **REQ-WF-012**: A page acknowledged, resolved, or reassigned by a person is left unchanged. [R]
- **REQ-WF-013**: Trust-building (Investigate) records Would close and Would escalate without changing the paging tool. [R]
- **REQ-WF-014**: A team admin chooses how a close is done: Resolve alert group (default) or Acknowledge only. [R]
- **REQ-WF-015**: Escalation criteria are free text up to 40,000 characters, saved as revisions with author and a Restore action. [R]
- **REQ-WF-016**: A criteria change applies to the next page and is not used to close a page investigated under earlier criteria. [R]
- **REQ-WF-017**: Feedback on a decision captures looks-right or needs-work, should-have-paged yes or no, and an optional comment, linked to the decision and criteria revision. [R]
- **REQ-WF-018**: Slack alert threads show Right call and Wrong call buttons on each decision. [R]
- **REQ-WF-019**: A Slack criteria proposal offers Approve (new revision), Adjust, and Reject; approval requires the criteria-editing role. [R]
- **REQ-WF-020**: The daily digest is sent by default at 09:00 Pacific to current primary on-call engineers and covers the previous 24 hours. [R]
- **REQ-WF-021**: The digest can also post to up to 10 additional channels. [R]
- **REQ-WF-022**: The On-call & Investigations page filters by escalation decision and exports CSV that includes decisions. [R]
- **REQ-WF-023**: An optional note stating decision and reason can be posted to the paging tool; it is off by default. [R]
- **REQ-WF-024**: If Resolve cannot close a page in the paging tool, it escalates instead. [R]
- **REQ-WF-025**: Alert Workers reply in each alert's own thread and react with one verdict: Address Now, Address Soon, or Alert Needs Update. [T]
- **REQ-WF-026**: A verdict is derived from telemetry, prior investigations, linked tickets and team discussion, not from alert frequency. [T]
- **REQ-WF-027**: A duplicate fire of an already-investigated alert gets one full response, and duplicates link to it. [T]
- **REQ-WF-028**: A user corrects a verdict by replying @Traversal in the thread, and the Worker re-investigates when the new context changes the picture. [T]
- **REQ-WF-029**: Alert-handling policy is accepted as plain-language custom instructions with no regex or rules file. [T]
- **REQ-WF-030**: Alert Intelligence is switchable per channel and takes per-channel custom instructions. [T]
- **REQ-WF-031**: The /traversal alert-summary command produces a period report that classifies fires as Address Now, Address Soon, or Improve the Alert. [T]
- **REQ-WF-032**: Tune Alert Definition drafts an updated alert definition for a noisy alert, ready for review and apply. [T]
- **REQ-WF-033**: An alert that shares a root cause with an already-investigated alert reuses that finding instead of re-deriving it. [T]
- **REQ-WF-034**: Alert channels connected to a team are typed Alert, Change event, or General; only Alert channels auto-investigate. [R]
- **REQ-WF-035**: Alert investigations read every knowledge item tied to the alert and its owning teams, including linked runbooks. [R]
- **REQ-WF-036**: A runbook linked to an alert rule is used in full whenever that alert fires. [R]
- **REQ-WF-037**: Resolve replies in the alert thread for every investigated alert. [R]
- **REQ-WF-038**: Adaptive mode weighs impact, runbook findings, and past engagement (views, reactions, replies, mentions, button clicks, follow-ups) when choosing effort. [R]
- **REQ-WF-039**: Escalating a Triage to a deep investigation is available via Continue Investigation regardless of the alert's configured mode. [R]
- **REQ-WF-040**: Replying "go deeper" in a Triage thread continues it as a chat and does not start a deep investigation. [R]
- **REQ-WF-041**: Traversal does not page people or change routing unless write access is granted and the action policy allows it. [T]
- **REQ-WF-042**: A Traversal Worker that lacks write access gives a verdict and recommendation only. [T]

### D.2 Incident co-pilot

- **REQ-WF-043**: Resolve joins an incident channel when an incident tool posts channelId and channelType to an authenticated webhook, and the webhook token is shown once. [R]
- **REQ-WF-044**: Resolve starts an investigation when it is invited to a channel whose name matches a configured wildcard pattern. [R]
- **REQ-WF-045**: A Traversal Incident Worker auto-deploys only into public channels whose name matches an auto-deploy rule. [T]
- **REQ-WF-046**: Resolve and Traversal answer every @mention in an incident channel, regardless of quiet settings. [R,T]
- **REQ-WF-047**: Proactive posting is a switch: when off, Resolve posts only its agent summary and mention replies. [R]
- **REQ-WF-048**: Each incident has one agent summary message, updated in place, and pinned in Slack when the pin setting is on. [R]
- **REQ-WF-049**: Each new joiner to a Slack incident channel can receive a private catch-up summary when the setting is on. [R]
- **REQ-WF-050**: Resolve stops reading an incident channel after 96 hours without messages and shows a Resume channel updates button. [R]
- **REQ-WF-051**: An @mention resumes Resolve in a paused incident channel and catches it up on messages sent while paused. [R]
- **REQ-WF-052**: A channel member can mute proactive updates for everyone; mentions still get replies. [R]
- **REQ-WF-053**: Natural-language quiet commands ("stop chiming in", "stop posting updates") last for that incident and are undone by "you can chime in again". [R]
- **REQ-WF-054**: An Incident Worker speaks only when it has something worth the room's attention and stays quiet on chatter. [T]
- **REQ-WF-055**: The Worker's scratchpad holds current impact, conclusions, mitigation status, remaining risk, and evidence, and every item carries citations. [T]
- **REQ-WF-056**: A user can pull a highlighted scratchpad line into private chat as context. [T]
- **REQ-WF-057**: Private chat messages never appear in the shared channel. [T]
- **REQ-WF-058**: A message typed in a Slack or Teams Worker's web activity feed is not posted to the channel. [T]
- **REQ-WF-059**: A user can create, list, edit, and delete the Worker's own schedules, and the Worker asks when a time or timezone is ambiguous. [T]
- **REQ-WF-060**: A recurring schedule running more than once a day expires 12 hours to 3 days after its first run; daily, less-frequent, and one-time schedules do not expire. [T]
- **REQ-WF-061**: The Worker warns before a schedule expires and restarts its lifetime on any edit. [T]
- **REQ-WF-062**: Stopping a Worker halts proactive work, clears active schedules, keeps the scratchpad and feed readable, and keeps @Traversal answers working. [T]
- **REQ-WF-063**: Anyone in the channel can stop the Worker, and the stop message names who stopped it. [T]
- **REQ-WF-064**: Restarting a stopped Worker restores its previous type and instructions in the start form. [T]
- **REQ-WF-065**: An Incident Worker or Resolve verifies recovery against live telemetry and reports whether service is recovering. [R,T]
- **REQ-WF-066**: An Incident Worker does not treat a deployed fix as recovery. [T]
- **REQ-WF-067**: When the root cause is known at arrival, the Worker spends its effort on impact and verification. [T]
- **REQ-WF-068**: A write-type mitigation proposed in an incident waits for approval; incident write actions use only write tools that are enabled. [R]
- **REQ-WF-069**: The Worker posts a draft postmortem once the room reaches consensus that the incident is resolved, and states why it is posting. [T]

### D.3 Postmortems

- **REQ-WF-070**: A user can request a postmortem by mention after resolution, with optional steering text. [T]
- **REQ-WF-071**: A user can request a postmortem in the web app from a description, a channel link, or both. [T]
- **REQ-WF-072**: The postmortem reconciles the initial investigation with the channel record and marks where the initial analysis was correct, off, or lacking visibility. [T]
- **REQ-WF-073**: The Traversal postmortem contains Summary, Timeline, 5 Whys root cause, Traversal's initial analysis, and Suggested alerts and tests. [T]
- **REQ-WF-074**: The Traversal postmortem includes a candid self-evaluation of how the Worker performed. [T]
- **REQ-WF-075**: A user edits a postmortem by follow-up requests in the same thread or web app, and the result is a draft. [T]
- **REQ-WF-076**: Resolve postmortems follow the team's template, which can be stored as a skill. [R]
- **REQ-WF-077**: Resolve postmortems include impact, a timeline with timestamps, root cause, what went well and did not, and action items with suggested owners when the template asks for them. [R]
- **REQ-WF-078**: Resolve can attach a postmortem draft to a chat or task output as a shareable artifact. [R]

### D.4 Remediation, Actions, and self-healing

- **REQ-WF-079**: Each write action has one organization-level policy of Blocked, Needs approval (Ask first), or Always allow. [R,T]
- **REQ-WF-080**: A team-level or task-level policy overrides the organization policy, and the most specific setting applies (task, team, organization, tool default). [R]
- **REQ-WF-081**: Only an organization admin can make a task less strict than the levels above it. [R,T]
- **REQ-WF-082**: A new Resolve tool starts at Needs approval; a tool the system does not recognise is blocked. [R]
- **REQ-WF-083**: An MCP tool is treated as a write tool unless the system can confirm it only reads. [R]
- **REQ-WF-084**: An approval request shows the exact tool and arguments fixed at filing, the reason, and the evidence. [R,T]
- **REQ-WF-085**: An approved action runs exactly as proposed, and permission is re-checked at approval and again just before execution. [R,T]
- **REQ-WF-086**: An approval request expires after one hour, and an expired action must be proposed again. [T]
- **REQ-WF-087**: Service accounts cannot approve actions. [T]
- **REQ-WF-088**: The requester can approve their own request when they can use the connection it needs. [T]
- **REQ-WF-089**: Several pending approval requests can be approved or dismissed at once, each with its own outcome. [T]
- **REQ-WF-090**: A GitHub action can run as the approver's own identity, and never falls back to shared credentials when that identity is not connected. [R]
- **REQ-WF-091**: An approver's GitHub user token is stored encrypted for at most 8 hours and is not refreshed. [R]
- **REQ-WF-092**: Every action is recorded with requester, approver, policy applied, outcome, and originating alert or investigation. [R,T]
- **REQ-WF-093**: The Traversal Activity tab shows Time, Integration, Action, Investigation, Requested by, and Status, with seven statuses, a 90-day range, and CSV export. [T]
- **REQ-WF-094**: Resolve Action History is visible to admins only and links each proposal ID to its audit events. [R]
- **REQ-WF-095**: An action whose outcome is unknown after a timeout is marked Unknown and a person is asked to check; it is not retried. [R]
- **REQ-WF-096**: A PagerDuty action requested by a Worker or service account is proposed for approval even when the policy is Always allow. [T]
- **REQ-WF-097**: Traversal runs a write only through a connection with write access and an enabled policy. [T]
- **REQ-WF-098**: A Traversal self-healing fix is applied only after evidence supports it, validated, applied, and verified against production. [T]
- **REQ-WF-099**: Traversal self-healing follows the sequence: plan, branch, draft PR, validation checks, apply and verify. [T]
- **REQ-WF-100**: A user can grant scoped autonomy in chat for named fix types and services; the system confirms the scope back before acting on it. [T]
- **REQ-WF-101**: Resolve Action Plans run only after every owner approves and every required access grant is in place. [R]
- **REQ-WF-102**: Resolve verifies recovery and that the change landed on the expected version before closing the related issue, where the policy permits. [R]
- **REQ-WF-103**: Resolve's roll-back is a policy-permitted action and is recorded like any other action. [R]
- **REQ-WF-104**: A Traversal Deployment Worker rolls back a failed deployment before it proposes a fix, and it verifies recovery before closing. [T]
- **REQ-WF-105**: An agent cannot approve its own proposed action or change its own policy. [R,T]
- **REQ-WF-106**: A Resolve action in a Needs-approval state waits in the approval card until a person approves or rejects it. [R]

### D.5 Tasks, automations, and background agents

- **REQ-WF-107**: A background task can be created in plain language from chat, a Slack or Teams thread, or the Resolve UI. [R]
- **REQ-WF-108**: Task creation confirms the post channel and schedule before the task is created. [R]
- **REQ-WF-109**: A task supports schedule (interval or cron in the user's time zone), event (channel watch or deploy event), and on-demand triggers. [R]
- **REQ-WF-110**: A task has exactly one reporting destination: channel or thread, DM, Teams conversation, or task page. [R]
- **REQ-WF-111**: Personal agents deliver privately by default and post publicly only when the owner explicitly allows it. [R]
- **REQ-WF-112**: A task has lifecycle states active, paused, done, and canceled; a single run finishing does not end a recurring task. [R]
- **REQ-WF-113**: A running task can file its own follow-up tasks. [R]
- **REQ-WF-114**: Credit caps pause scheduled task runs; manual Run now continues unless Block manual work is set. [R]
- **REQ-WF-115**: Traversal scheduled investigations are metered as Auto-triggered. [T]
- **REQ-WF-116**: A Traversal channel-join trigger matches the channel name, topic, or description in Slack, and the name or description in Teams. [T]
- **REQ-WF-117**: Only organization admins register, view, or delete Slack triggers. [T]
- **REQ-WF-118**: Traversal trigger conditions are case-sensitive, and the channel's active triggers are inspectable with show-channel-triggers. [T]
- **REQ-WF-119**: A channel's custom instruction applies to every future investigation in that channel until it is changed. [T]
- **REQ-WF-120**: A Worker's schedule runs with the Worker's full channel context. [T]
- **REQ-WF-121**: A Worker wakes on channel signals and on its timers and schedules even when otherwise dormant. [T]

### D.6 Issues

- **REQ-WF-122**: Resolve links an investigation to an existing Issue when evidence points to the same cause, and creates an Issue when it finds a new worthy problem. [R]
- **REQ-WF-123**: Resolve merges duplicate Issues and reopens a resolved Issue when a new investigation shows the problem returned. [R]
- **REQ-WF-124**: Resolve re-checks open Issues daily and updates their status and next steps. [R]
- **REQ-WF-125**: A user can track any investigation as an Issue and unlink an investigation from a wrong Issue. [R]
- **REQ-WF-126**: An Issue shows current status, an Issue timeline of linked investigations, and the fix progress. [R]
- **REQ-WF-127**: An Issue Workflow Task runs on a schedule across open Issues. [R]
- **REQ-WF-128**: Root causes from closed pages are tracked as Issues so Resolve can drive them to remediation. [R]

### D.7 Change and release risk

- **REQ-WF-129**: A PR-review Worker replies in the PR thread with a risk verdict and cited production evidence for each PR posted in its channel. [T]
- **REQ-WF-130**: Traversal verdicts use the labels Risky, Caution, and Safe to merge. [T]
- **REQ-WF-131**: A PR-check comment shows affected services, why the change breaks, historical precedent, and a suggested fix. [T]
- **REQ-WF-132**: Resolve opens fix PRs in the customer's repository with evidence attached; the customer reviews and merges them. [R]
- **REQ-WF-133**: Resolve's App for GitHub write tools require Read and write on Contents, Pull requests, and Actions. [R]
- **REQ-WF-134**: A deploy watch runs post-deploy checks at 5 and 15 minutes after the deploy and posts findings to the channel. [R]
- **REQ-WF-135**: A deploy watch compares system behaviour before and after each deploy. [T]
- **REQ-WF-136**: A bad-deploy alert on a Deployment Worker triggers rollback before any code fix is proposed. [T]

### D.8 Production Q&A and chat

- **REQ-WF-137**: Resolve chats are owned by Me or by the Organization, and an Organization chat is shareable by link or by pinning to a team. [R]
- **REQ-WF-138**: Resolve escalates a standalone chat to a deep investigation via Deep Investigation or /rca. [R]
- **REQ-WF-139**: Resolve chat rate limits are 1 message per second and 5 per minute per user, 2 per second and 30 per minute per bot, and 500 per minute per organization. [R]
- **REQ-WF-140**: A Traversal investigation returns a root-cause summary with a High, Medium, or Low confidence label, citations, anomalies, a timeline, and next steps. [T]
- **REQ-WF-141**: A Traversal follow-up reuses the same session; changing the analysis time window requires a new investigation. [T]
- **REQ-WF-142**: A follow-up to another person's investigation runs in the asker's own copy through Send in new session. [T]
- **REQ-WF-143**: A Slack or Teams investigation runs under the asker's access and posts its result where the investigation started. [T]
- **REQ-WF-144**: Read-only Traversal members cannot start investigations from Slack or Teams. [T]
- **REQ-WF-145**: A Traversal MCP investigate call defaults to lightning depth and returns a first pass; mode default runs full depth. [T]
- **REQ-WF-146**: The Traversal MCP server exposes investigate, read_investigation, read_citation, list_investigations, product_feedback, list_knowledge, read_knowledge, list_workers, read_worker, read_worker_feed, and send_to_worker. [T]
- **REQ-WF-147**: send_to_worker writes to the Worker's web activity feed and not to its Slack or Teams channel. [T]
- **REQ-WF-148**: Traversal visuals are static and are expanded in the web app; Escape or the close control returns to the answer. [T]
- **REQ-WF-149**: Traversal visual types are health board, trend card, comparison board, timeline report, topology map, and alert noise board. [T]
- **REQ-WF-150**: Traversal images in Slack and Teams are available on SaaS only; other deployments need a representative. [T]
- **REQ-WF-151**: Resolve MCP and API expose investigation creation, telemetry queries, and investigation retrieval to any MCP-compatible client. [R]
- **REQ-WF-152**: Resolve's custom agents authenticate with the caller's existing auth and permissions. [R]

### D.9 Apps, dashboards, and outputs

- **REQ-WF-153**: A Resolve app is published from any chat after the title and owners are confirmed. [R]
- **REQ-WF-154**: Each app update creates a new version, and owners can roll back to any earlier version. [R]
- **REQ-WF-155**: Only app owners publish updates, roll back, rename, relabel, change owners, or delete an app; other org members can open, search, comment, and highlight. [R]
- **REQ-WF-156**: Live app data loads with the viewer's own access, and data captured at build time is visible to everyone in the org. [R]
- **REQ-WF-157**: Users pay only for chats used to build and interact with an app. [R]
- **REQ-WF-158**: Traversal Analytics exports each chart as CSV or PNG and keeps filters and date ranges in the URL. [T]
- **REQ-WF-159**: Traversal Analytics shows sessions, active users, sessions per user, and new users over 7, 30, or 90 days. [T]

### D.10 Custom Workers and custom agents

- **REQ-WF-160**: A Custom Worker takes a plain-language mission at deploy time, required, up to 5,000 characters. [T]
- **REQ-WF-161**: A Traversal Worker's type is one of Incident, Alerts, or Custom, and the default is Incident. [T]
- **REQ-WF-162**: A Resolve skill loads its SKILL.md body only; bundled scripts and assets are not executed. [R]
- **REQ-WF-163**: A Resolve skill name is 1 to 64 characters of lowercase letters, numbers, and hyphens with no leading, trailing, or doubled hyphen. [R]
- **REQ-WF-164**: A Resolve skill description is up to 1,024 characters and is used for discovery. [R]
- **REQ-WF-165**: A skill is usable as a slash command in chats and tasks, and the command name equals the skill name. [R]
- **REQ-WF-166**: A skill can be imported from a GitHub source per team, filtered by folder, with the latest version fetched at activation. [R]
- **REQ-WF-167**: Documents imported from an external source are read-only in Resolve and are overwritten at the next sync. [R]
- **REQ-WF-168**: A Traversal skill is Markdown up to 10 MB and is stored as skill-name/SKILL.md; it takes effect on the next investigation. [T]
- **REQ-WF-169**: A Traversal memory is proposed by the system and kept only after a person approves it. [T]
- **REQ-WF-170**: A Traversal Worker's instructions are editable on the Edit Worker page and in chat. [T]

### D.11 Worker features, visibility, and limits

- **REQ-WF-171**: Every Traversal Worker in the web app has scratchpad, activity feed, private chat, schedules, and custom instructions. [T]
- **REQ-WF-172**: Only one Worker runs per channel or conversation; a second start attempt shows the existing type. [T]
- **REQ-WF-173**: A Worker is deleted only after the user types its name to confirm; deletion leaves auto-deploy rules intact. [T]
- **REQ-WF-174**: A Worker can be pinned to the sidebar with a live status beacon and a platform badge. [T]
- **REQ-WF-175**: A Worker's status is Urgent, Attention, or Stable, set by the Worker and re-evaluated. [T]
- **REQ-WF-176**: Stopped Workers are hidden from the fleet list unless requested. [T]
- **REQ-WF-177**: Workers in Teams group, meeting, or private channels are visible only to chat members in hosted orgs, matched by email. [T]
- **REQ-WF-178**: A Worker runs only while its daily and cycle limits both have usage available. [T]
- **REQ-WF-179**: Investigation limits are checked before a new investigation against the organization limit for that type and the limit for the member, service account, or Worker. [T]
- **REQ-WF-180**: Reaching the auto-triggered limit does not stop a person whose human-triggered limit still has usage. [T]
- **REQ-WF-181**: A per-member limit counts only investigations with that person behind them, not alert or Worker investigations. [T]
- **REQ-WF-182**: Worker Impact shows engineering hours saved and downtime averted, month over month over equal elapsed days, using the fixed assumptions. [T]
- **REQ-WF-183**: Changing a limit does not reset current usage. [T]

