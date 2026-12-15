# Resolve AI: core workflows (research group R1)

Product: Resolve AI ("Resolve", "ResolveAI"; also `agent.resolve.ai`). Vendor documentation at docs.resolve.ai.
Input folder: `/tmp/cinipal-research/groups/R1` (32 files, all read in full).
Scope of this file: alert investigations, Primary On-Call, incident channels, chats, tasks, issues, apps, skills, team knowledge, knowledge setup, satellite reference schema, limits, billing, tuning, and workplace-tool channel types.

Conventions:
- Every fact carries its source file in brackets, e.g. `[limits.md]`.
- "Vendor claim" marks marketing or self-reported numbers.
- "Not stated" means the source pages are silent. Nothing here is filled in from general knowledge.
- Pages referenced by links but not in the input folder are listed in section 18 and were not read.

---

## 1. Product overview

### 1.1 Positioning

- Resolve is "AI for prod". It works across code, infrastructure, telemetry, and team knowledge [about-resolve-ai.md] [resolve-overview.md].
- Vendor claim: engineering teams spend up to 70% of their time running production [about-resolve-ai.md].
- Three headline use cases: delegate on-call to agents (Primary On-Call), co-work on incidents, automate production workflows [about-resolve-ai.md].
- Five use cases in the Get Started page: debug with chat, alert triage, incident remediation, accelerate onboarding, code with production context [get-started.md].

### 1.2 Main ways to interact (the five entry points)

| # | Entry point | Where | Notes | Source |
|---|---|---|---|---|
| 1 | Alert investigations | Sidebar **Investigations**, tabs **Investigations** and **Alerts** | Manual or automatic (auto-investigate) | [resolve-overview.md] |
| 2 | Chat | Resolve UI, Slack, MS Teams, AI assistant plugin/MCP `ask` tool | `/rca` or **Deep Investigation** escalates to deep investigation | [resolve-overview.md] [chats.md] |
| 3 | Incident channels | Slack or MS Teams incident channels | Resolve reads channel and investigates in the background | [incident-channels.md] |
| 4 | Tasks | Chat, Slack/MS Teams thread, or Resolve UI | Scheduled, event-driven, or on demand | [tasks.md] |
| 5 | MCP server and REST API | Programmatic; AI Assistant Plugins for Claude Code, Codex, Cursor | Trigger and query investigations from scripts | [resolve-overview.md] |

### 1.3 Core concepts (glossary as used in the sources)

| Term | Meaning | Source |
|---|---|---|
| Team | Logical group (e.g. Infra, Payments). Holds knowledge, alert configuration, workplace channels, resources, dashboards, members. | [team-knowledge.md] |
| Default Org | Org-level container for company-wide defaults and guidance. | [team-knowledge.md] |
| Alert filter | Condition set on a team's alerts, with one level (Off, Investigate, Handle pages). | [auto-investigations.md] |
| Investigation | Root-cause analysis with a multi-agent team, theories, evidence trail, and report. | [resolve-overview.md] |
| Triage | Lightweight, single-agent impact read. | [alert-investigation-modes.md] |
| Deep investigation | Multi-agent, multi-theory root-cause analysis. | [alert-investigation-modes.md] |
| Escalation decision | Closed / Escalated (or Would close / Would escalate in trust building) for a paging alert. | [escalation-decisions-and-criteria.md] |
| Issue | Record of one underlying problem; groups investigations that share a cause. | [issues.md] |
| Chat | Conversation with Resolve; owned by a person or the organization. | [chats.md] |
| Task | Scheduled, event-driven, or on-demand unattended work item. | [tasks.md] |
| Skill | Packaged procedure in SKILL.md (Agent Skills format). | [skills.md] |
| App | Published live page built from a chat (dashboard or report). | [apps.md] |
| Runbook | Alert-specific guidance; full content used when linked to an alert rule. | [knowledge-setup-guide.md] |
| Resolve.md | Freeform team/org system description used in all chats and investigations. | [knowledge-setup-guide.md] |
| Satellite | In-network component that carries integration configuration (Helm/YAML). Named "Resolve Satellite" in the reference schema. | [reference-schema.md] [infer-applications.md] |

---

## 2. Alert investigations (auto-investigations)

### 2.1 Where alerts live and how to find them

- Open **Investigations** from the sidebar. Two tabs: **Investigations** (completed and in-progress RCAs) and **Alerts** (incoming alerts from monitoring tools) [resolve-overview.md] [auto-investigations.md].
- From the Alerts tab you can start an investigation manually, or set alerts to auto-investigate [resolve-overview.md].
- Alerts can be segmented by team and filtered [auto-investigations.md].
- Example volume from the guide: 188 alerts in 24 hours versus 39 investigations; some alerts already show a triage [auto-investigations.md].

### 2.2 Creating an alert filter (auto-investigation setup)

Numbered workflow [auto-investigations.md]:

1. Open the team. Go to **Settings** > **On-call and Investigations** > **Alerts**. Existing filters are listed.
2. Click **Add filter**. The same alert view opens.
3. Add a condition (example: **severity is critical**). The view updates to matching alerts (example: 41 in last 24 h).
4. **Save** the filter.

Attaching runbooks to the alerts a filter matches is done through the Knowledge Setup Guide [auto-investigations.md].

### 2.3 Filter levels

| Level | What Resolve does | Investigation mode | Source |
|---|---|---|---|
| **Off** | Ignores these alerts. | None | [auto-investigations.md] [alert-investigation-modes.md] |
| **Investigate** | Investigates each alert. The on-call engineer is still paged as usual. | Adaptive (default), Triage, or Always deep investigate, chosen per filter | [auto-investigations.md] |
| **Handle pages** | Pages go to Resolve first. Paged engineer only if Resolve escalates. | Always a deep investigation (no mode choice) | [auto-investigations.md] [alert-investigation-modes.md] |

- The mode is set per alert filter, so different alerts can get different levels of scrutiny [auto-investigations.md].
- Moving a filter into or out of **Handle pages** is a pending change until someone clicks **Review and apply** [auto-investigations.md] [primary-on-call-safety-and-control.md].

### 2.4 Investigation modes

| Mode | Behaviour | Use for | Source |
|---|---|---|---|
| **Triage** | Follows the team's runbooks (via knowledge) or builds one on the fly to determine impact when none is attached. Summarises and pauses. Anyone can escalate to deep investigation at any time from Slack, MS Teams, or the UI. | High-volume, low and medium severity alerts where a quick read is enough | [alert-investigation-modes.md] |
| **Adaptive** (default) | Weighs each alert's impact, runbook findings, and the team's past engagement with similar alerts. Decides how much effort to spend. Shaped by runbooks. | Default when unsure: "Resolve on every alert and let it decide how deep to go" | [alert-investigation-modes.md] |
| **Always deep investigate** | Thorough multi-agent deep investigation exploring multiple theories in parallel. Can use write tools based on findings. Triage and Adaptive alerts can still be escalated to it. | Critical or P0 alerts, complex migrations | [alert-investigation-modes.md] |

Notes:
- Note on the default: "Not sure where to start? Use Adaptive" [alert-investigation-modes.md].
- Other investigation types (chat-driven, incident) follow their own flows and are not affected by the mode [alert-investigation-modes.md].
- Each mode produces a collaborative report in the Resolve UI, and Resolve posts findings to the team's Slack or MS Teams alert channels [alert-investigation-modes.md].

### 2.5 Adaptive mode detail

- Adaptive "runs Triage first, then decides whether to escalate to a deep Investigation based on those signals" [alert-investigation-modes.md] (FAQ).
- It stops "based on the runbook and the team's past engagement with similar alerts, typically for no-ops, known transient issues, or alerts that have routinely been ignored" [alert-investigation-modes.md].
- "Past engagement" signals [alert-investigation-modes.md]:
  - Viewing the report in the Resolve UI.
  - Reacting, replying in-thread, or @-mentioning Resolve on the alert in Slack or MS Teams.
  - Clicking buttons on the alert (e.g. Continue Investigation).
  - Asking follow-up questions.
- Example given: a silenced disk-space warning that fires nightly during backups and self-resolves may be learned as not needing deeper investigation [alert-investigation-modes.md].
- To shape Adaptive's decision [alert-investigation-modes.md]:
  - Create a runbook attached to the alert, or add guidance to team docs.
  - Put decision criteria in the runbook. Keywords "deep investigation", "RCA", or "/rca" are named as directing action.
  - To always run deep analysis, set the filter to **Always deep investigate** instead.
- Contradiction on Adaptive triage: see section 17, item C1.

### 2.6 Triage detail

- Triage always stops after running the runbook. To go deeper, click **Continue Investigation** on the Triage result [alert-investigation-modes.md] (FAQ).
- Adaptive may also stop early, and you can still escalate with **Continue Investigation** [alert-investigation-modes.md] (FAQ).
- Replying to a Triage in the alert thread with "go deeper" continues the conversation as a chat. It does not start a deep investigation. Use the **Continue Investigation** button to escalate [alert-investigation-modes.md] (FAQ). Same rule in [chats.md].
- Escalating works regardless of the alert's configured mode [alert-investigation-modes.md] (FAQ).
- Customer impact: Triage attempts to determine impact and blast radius. It works best with a runbook that names SLOs, critical user journeys, or dashboards. Without a runbook it makes a quick attempt [alert-investigation-modes.md] (FAQ).
- Triage and deep investigations draw from two independent rate-limit budgets (see section 13) [alert-investigation-modes.md] [limits.md].

### 2.7 Triggering auto-investigation in Slack or MS Teams

Numbered [auto-investigations.md]:

1. Connect the App for Slack or App for MS Teams.
2. Open **Slack channels** and add the channel the alerts land in.
3. Set the **channel type** to **Alert**.

- Any alert arriving in that channel that matches a filter with auto-investigation enabled gets an automatic reply with the investigation [auto-investigations.md].
- Channel types are described in section 16 [workplace-collaboration-tools-for-team-knowledge.md].
- Resolve replies in the alert's thread [where-escalation-decisions-appear.md].

### 2.8 Investigation UI (what a user sees)

- Team of dynamic agents collaborate. The team scales up and down during the investigation [resolve-overview.md].
- **Theories**: hypotheses explored, converged on, and ruled out [resolve-overview.md].
- **Evidence trail**: every query and data point used [resolve-overview.md].
- **Report** (on the right): typically sections *What happened*, *Root cause*, *Key evidence*, *Recommendations*; structure adapts [resolve-overview.md].
- Hover a claim to see citations. Open a citation in a new tab to see the underlying metrics or logs [resolve-overview.md].
- Highlight text to ask follow-up questions. @-mention a teammate to pull them in. **Steer** control on the left redirects an investigation [resolve-overview.md].
- Reinvestigate: the **⋯** menu on the report has **Reinvestigate alert** (default option), which re-runs the same alert with updated knowledge [tuning-accuracy.md].
- Feedback: thumbs up / thumbs down on any investigation [team-knowledge.md] [tuning-accuracy.md].
- Analytics > Feedback shows all thumbs up and down across investigations [tuning-accuracy.md].
- Resolve can perform actions in integrations such as opening a pull request, governed by tool permissions [resolve-overview.md] [alert-investigation-modes.md]. The tool permissions page is not in the input folder (section 18).

### 2.9 Past engagement and the On-call & Investigations page

See section 3.4 for the escalation-decision columns and filters.

---

## 3. Primary On-Call

### 3.1 Concept and flow

- Resolve sits ahead of the on-call engineer on the team's escalation policy. Resolve is paged first [primary-on-call.md].
- It starts a deep investigation and makes an escalation decision right away: close the page or escalate it [primary-on-call.md].
- The decision does not wait for the deep investigation to finish, so escalations reach the engineer as fast as possible [primary-on-call.md].
- The on-call engineer is paged only when a person is needed [primary-on-call.md] [about-resolve-ai.md].
- Resolve follows the team's escalation criteria and records the reason and evidence [primary-on-call.md].
- The deep investigation runs in full whichever way the decision goes, whatever the mode the alert had before. Its root cause is tracked as an Issue [primary-on-call.md].
- If Resolve does not decide in time, the timeout on the escalation policy moves the page to the on-call engineer [primary-on-call.md].
- Diagram text (flow): alert pages through paging tool, Resolve paged first, escalation decision (close, escalate, or no decision in time) and deep investigation in parallel; closed page pages no one; escalation or no decision pages the engineer; root cause tracked as Issue [primary-on-call.md] (image alt text).

### 3.2 What Primary On-Call does not do

Stated as bullets [primary-on-call.md]:
- Does not replace the escalation policy. The rotation stays on the policy, behind Resolve.
- Does not close a page when unsure. Material uncertainty about impact or action is an escalation.
- Does not override a person. A page already acknowledged, resolved, or reassigned is left alone.
- Does not bypass tool permissions. Write tools follow the same tool permissions as any investigation.
- Does not handle alerts that do not page. Escalation decisions apply only to alerts paging through a connected paging tool.

### 3.3 Supported paging tools

- Datadog On-Call, incident.io, PagerDuty, Rootly, Splunk On-Call [primary-on-call.md] [primary-on-call-get-started.md] [about-resolve-ai.md].
- Each integration page has a Primary On-Call section and a labels-for-alert-filters section [primary-on-call-get-started.md]. These pages are not in the input folder (section 18).

### 3.4 Setup workflow (Get Started with Primary On-Call)

Prerequisites [primary-on-call-get-started.md]:
- A Resolve role that can change team settings: org admin, or team admin for the team.
- A supported paging tool, and a paging-tool admin who can create the API key, user, and webhook Resolve needs.
- Alerts that page through that tool.
- An alert channel in Slack or MS Teams (recommended), so decisions show in the alert thread.

Steps:

1. **Connect the paging tool.** Follow the team's paging tool section. Finish by sending a test event where the tool supports one. Check that the connection's health checks pass on the **Integrations** page.
2. **Turn on auto-investigations for paging alerts.** Team > **Settings** > **On-call and Investigations** > **Alerts** > **Add filter**. Add conditions that match paging alerts. Set the filter to **Investigate**.
3. **Review escalation decisions during trust building.** Leave the filter on **Investigate**. Engineer still paged as usual. Resolve records **Would close** or **Would escalate**. Review in alert thread, daily digest, or On-call & Investigations page. Leave feedback. Tune criteria. Expect a high share of **Would escalate** at first, because default criteria are general and escalation is the safe default.
4. **Put Resolve on the pager.** Change the filter from **Investigate** to **Handle pages**. The change is pending. Click **Review and apply**. Resolve shows the changes it will make in the paging tool, or changes to make by hand. After applying, pages for that filter go to Resolve first.
5. **Keep reviewing decisions.** Watch the first days of Closed and Escalated decisions. Review each other filter the same way before setting it to Handle pages.

Warning [primary-on-call-get-started.md]: do not set a filter to **Handle pages** before reviewing its decisions.

Tip [primary-on-call-get-started.md]: a filter handling pages shows that every matched page goes to Resolve first. Its activity line counts pages handled, closed, and escalated in the last 30 days.

### 3.5 Why decisions may be missing for an alert

Three checks, in order [primary-on-call-get-started.md]:
1. The alert pages through a connected paging tool. A monitoring-only alert has no decision.
2. An alert filter set to **Investigate** or **Handle pages** covers it.
3. The filter uses labels the paging tool sends. A filter can route pages only when the paging tool sends every label the filter names. Filter on labels the paging tool sends directly, not labels that exist only in the monitoring tool.

- Per-tool label lists are on each integration page [primary-on-call-get-started.md].
- When a filter cannot route pages, Resolve says why on the filter. Common reasons: no matching alerts from the paging tool in the last 30 days, or a missing label [primary-on-call-get-started.md].

### 3.6 Escalation decisions

| Outcome | What happens | Source |
|---|---|---|
| **Closed** | Resolve closes the page. Engineer not paged. | [escalation-decisions-and-criteria.md] |
| **Escalated** | Engineer paged immediately, with reason and evidence. | [escalation-decisions-and-criteria.md] |
| **Would close** | Trust-building equivalent of Closed. Nothing changes in the paging tool. | [escalation-decisions-and-criteria.md] |
| **Would escalate** | Trust-building equivalent of Escalated. Nothing changes in the paging tool. | [escalation-decisions-and-criteria.md] |
| No decision | Timeout moves the page to the rotation (see 3.9). | [primary-on-call-safety-and-control.md] |

What a decision shows (open from alert thread or On-call & Investigations page) [escalation-decisions-and-criteria.md]:
- The reason, in plain language, under **Why it closed** or **Why it escalated**.
- Evidence: the observations the decision rests on, each with a citation.
- Timing: when Resolve decided, and how long after the alert fired.

### 3.7 Escalation criteria

Find them [escalation-decisions-and-criteria.md]:
1. Team > **Settings** > **On-call and Investigations**.
2. Select the **Escalation decision criteria** tab.
- Tab appears once the team has a paging tool connected [escalation-decisions-and-criteria.md].
- Org admins can edit criteria for any team. Team admins for their teams [escalation-decisions-and-criteria.md].

Editing [escalation-decisions-and-criteria.md]:
- Criteria are free text, up to **40,000 characters**.
- Each team starts with generic default criteria.
- Click **Save rotation criteria** the first time, **Save new version** after that.
- Resolve uses new criteria on the next page. Every save creates a revision. **History** shows earlier revisions with who saved each. **Restore** any of them.

Writing guidance [escalation-decisions-and-criteria.md]:
- Keep criteria high-level. They apply to every alert the team's filters cover.
- Put alert-specific guidance in runbooks. Resolve reads the runbook attached to an alert when deciding.
- Name the impact that matters (example: "Escalate any alert that shows failed customer requests on checkout or login.").
- Name what can wait (example: "Close alerts that recovered on their own with no customer impact.").
- Say what to do when evidence is missing (for example, whether an unavailable dashboard or log source alone is a reason to escalate).
- Keep it short.

### 3.8 Feedback on decisions

Recorded against the exact decision and the criteria revision it used [escalation-decisions-and-criteria.md].

| Surface | Mechanism | Source |
|---|---|---|
| Resolve UI | Thumbs up or down on the decision. Then: **Was Resolve's response correct?** (**Looks right** / **Needs work**); **Should Resolve have paged a human?** (**Yes** / **No**); optional comment. | [escalation-decisions-and-criteria.md] |
| Slack | **Right call** / **Wrong call** buttons in the alert thread. Same questions as the UI form. | [escalation-decisions-and-criteria.md] [where-escalation-decisions-appear.md] |
| Slack criteria proposal | Select **Propose a decision-criteria change** in the form. Resolve replies in a separate thread with the change. **Approve** saves a new revision; **Adjust** asks for a different change; **Reject** leaves criteria unchanged. Approval needs the same role as editing criteria. | [escalation-decisions-and-criteria.md] |
| MS Teams | Feedback form on the alert thread: the two questions above. No criteria-proposal flow is described for MS Teams. | [escalation-decisions-and-criteria.md] |

- Feedback alone does not change criteria. Criteria change only when someone edits them or approves a proposal [escalation-decisions-and-criteria.md].

Tuning procedure [escalation-decisions-and-criteria.md]:
1. Review decisions during trust building, starting with every **Would close**. A wrong close is the most important error to catch.
2. Review the **Would escalate** decisions the team disagrees with.
3. Leave feedback on each reviewed decision. For a wrong Would close, say why a person was needed. For an unneeded Would escalate, say what made the page safe to close.
4. Add repeated patterns to the criteria.
5. Check the next few days and repeat.

### 3.9 Safety, fallbacks, and control

Always escalates when [primary-on-call-safety-and-control.md]:
- **It is unsure.** Material uncertainty about impact, blast radius, or action needed.
- **It cannot support a close with evidence.** Every close must cite evidence. An unconfirmed close becomes an escalation.
- **A close fails in the paging tool.** Resolve escalates instead.
- **Criteria changed during the investigation.** Resolve does not close on criteria no longer current.
- **A credit limit has been reached.** Resolve escalates immediately, without investigating. See section 14.

Fallbacks [primary-on-call-safety-and-control.md]:
- Resolve does not decide in time: the policy timeout expires and the page moves to the next level.
- Investigation fails or cannot start: Resolve writes nothing to the page, and the timeout moves it on.
- Resolve cannot reach the paging tool to escalate: the timeout still runs and moves the page on.
- Keep the timeout on the escalation policy. It is the fallback for everything Resolve cannot do.
- Resolve does not override a person (acknowledged, resolved, or reassigned pages are left as they are).

Approvals [primary-on-call-safety-and-control.md]:
- Escalation decisions are automatic. Closing, acknowledging, and escalating happen without approval.
- Write tools follow tool permissions. A write tool set to **Needs approval** waits for a person.

How a close works. Team > **Settings** > **On-call and Investigations** > **Integration & Notifications** > **How Resolve responds** [primary-on-call-safety-and-control.md]:

| Option | Effect | Default |
|---|---|---|
| **Resolve alert group** | Resolve closes the page | Yes |
| **Acknowledge only** | Resolve acknowledges and leaves open for rotation to resolve | No |

Taking Resolve off the pager [primary-on-call-safety-and-control.md]:
1. Team > **Settings** > **On-call and Investigations** > **Alerts**.
2. Change the filter from **Handle pages** to **Investigate** (keep investigations) or **Off** (stop them). Change is pending.
3. Click **Review and apply**. Pages go straight to the rotation again.
- Deleting a Handle-pages filter: Resolve moves it to **Off** as a pending change first. It can be deleted once applied [primary-on-call-safety-and-control.md].

Who can change Primary On-Call settings [primary-on-call-safety-and-control.md]:
- Org admins: every team.
- Team admins: teams they administer.
- Covers alert filters, escalation criteria, fallback timeout, how a close is done, and notifications.

Other statements:
- Primary On-Call is built so a page is never lost. Resolve closes a page only when evidence shows no one needs to respond [primary-on-call-safety-and-control.md].
- The fallback timeout is set on the escalation policy in the paging tool. Its value is not stated in these pages.

### 3.10 Where escalation decisions appear

[where-escalation-decisions-appear.md]

- **Slack and MS Teams alert threads.** Reply includes: outcome (Closed / Escalated, or would-have in trust building), who was paged (no one or the on-call engineer), reason and evidence, and feedback buttons (Right call / Wrong call in Slack).
- Show trust-building decisions in threads: Team > **Settings** > **On-call and Investigations** > **Integration & Notifications**, switch for showing decisions in alert threads.
- **Daily digest.** Sent as a DM in Slack or MS Teams to current primary on-call engineers. Covers previous 24 h:
  - Short summary.
  - Pages Resolve handled: closed and escalated counts.
  - Pages a person handled: how many Resolve would have closed and escalated.
  - Next steps: issues most worth following up.
  - Reply in the digest thread and mention Resolve to ask questions.
- Digest settings (Integration & Notifications):

| Setting | Behaviour | Default |
|---|---|---|
| Send time | When digest is sent | 09:00 Pacific Time |
| End-of-workday digest | Optional second summary covering activity since the daily digest | Optional |
| Daily digest channels | Post the same digest to up to 10 channels as well | Not stated |

- **On-call & Investigations page** (sidebar):
  - **Escalation decision** column: Closed, Escalated, Would close, Would escalate. Non-paging investigations have no decision.
  - **Escalation decision** filter narrows to one outcome.
  - Summary chart: investigations per day by decision. Click a group to filter.
  - **Export investigations as CSV** includes decisions.
- **Notes in the paging tool.** Optional note stating the decision and reason. Off by default. Turn on **Post decisions to your paging system** under **How Resolve responds** in Integration & Notifications [where-escalation-decisions-appear.md].
- **Chat summaries.** Ask in Chat, in the UI or via the MCP server, for example "How many pages did Resolve close and escalate for the payments team in the last 7 days?" [where-escalation-decisions-appear.md].

---

## 4. Incident channels

### 4.1 Concept

- Add Resolve to incident channels. It investigates each incident with the team, checks telemetry, code, deploys, and feature flags, replies with findings, weighs theories and mitigations, and works until service recovers [incident-channels.md].
- Resolve treats designated channels as live investigations. It captures context from the conversation, links, and logs, then runs an autonomous investigation in the background and keeps it updated [resolve-overview.md].

What changes in the channel [incident-channels.md]:
- Captures channel context: reads what responders already posted, then starts.
- Investigates alongside engineers: tests several causes at once. Checks any finding or hunch someone posts against data.
- Posts new findings, each with evidence links. Example: "18% of EU checkouts are failing since 14:02, right after the payments-api deploy."
- Keeps a summary current: the **agent summary message** sums up working theories and updates in place. In Slack it is pinned.
- Helps mitigate: works with the team and can make changes such as a rollback within tool permissions. Then watches impact and reports whether service is recovering.
- Follows up: postmortem in the team's format. Root cause tracked as an Issue until fixed.

Vendor example scenario: a responder asks in a thread whether to roll back, then asks it to roll back. Resolve runs the approved rollback, then posts a chart showing recovery [incident-channels.md] (video alt text).

### 4.2 Slack setup

Prerequisites: App for Slack installed; user is admin in Resolve [incident-channels.md].

1. **Choose how Resolve finds incident channels.** Open **Incident channels** in Resolve (`agent.resolve.ai/admin/incidents`). Under **Set up**, turn on one or both:
   - **Auto-join webhook** (recommended, when the incident tool creates the channel, e.g. PagerDuty, incident.io, Rootly, or a custom Slack bot). Public channels. Steps:
     1. Click **Create webhook**. Copy URL and token. **The token is shown only once.**
     2. In the incident tool, add a step after channel creation that sends:
        `POST <webhook URL>` with `Authorization: Bearer <webhook token>`, `Content-Type: application/json`, body `{"channelId": "C1234567890", "channelType": "incident"}`.
     - `channelId` is the Slack channel ID, not the name.
     - Store the token in the incident tool's secrets, not in plaintext config or source control [incident-channels.md].
   - **Channel name pattern** (for channels people create and invite `@Resolve` to, including private channels). Inviting Resolve to a channel whose name matches starts an investigation. `*` matches any characters, `?` matches one.

| Pattern | Matches (example) |
|---|---|
| `inc-*` | `inc-2291-checkout-errors` |
| `*-sev?` | `payments-latency-sev1` |
| `inc-*-sev-*` | `inc-0412-sev-2-login` |

2. **Decide how Resolve acts** (applies to every incident channel in the organization). Resolve always replies when mentioned.

| Setting | What Resolve does | Note |
|---|---|---|
| **Proactively share insights** | Posts findings in the channel and answers follow-ups in its threads without a mention. | Without it, Resolve posts only its agent summary and replies when mentioned. |
| **Catch up new participants** | Sends each joiner a private summary. | Slack only (MS Teams: not available) |
| **Auto-pin agent summary message** | Pins the summary. | Requires the `pins:write` scope. Slack only. |

3. **Test.** Open a test incident, or create a channel matching the pattern such as `inc-test-sev3`, invite `@Resolve`, and post a symptom. Resolve posts its agent summary message and starts investigating [incident-channels.md].

Private channels in Slack: Slack does not let apps add themselves to private channels. Invite `@Resolve`. A matching name starts an investigation [incident-channels.md] (FAQ).

### 4.3 MS Teams setup

Prerequisite: App for MS Teams installed in the organization; user is admin in Resolve [incident-channels.md].

Step 1, choose one model for the whole organization (changeable later), in the **Microsoft Teams** tab of Incident channels [incident-channels.md]:

| Model | Setup | Start trigger |
|---|---|---|
| **Group chat per incident** | Add `@ResolveAI` to the chat (**Add agents and bots** > **ResolveAI**). Mention `@ResolveAI /incident`. | Mention `/incident`, or the **Incident mode webhook** (**Create webhook token**) with `channelId` (group chat ID) or `chatUrl`. Webhook body is `{"channelId": "<group chat ID>", "channelType": "incident"}`. |
| **Channel per incident** | Under **Channel name patterns** add patterns such as `incident-*` or `*-sev?`. Add `@ResolveAI` to the incident channel. | First mention in a matching channel starts an investigation. |
| **Thread per incident** | Under **Selected channels**, click **Browse Teams channels** or paste a **Get link to channel** link. | Each new top-level post in that channel starts an investigation; Resolve stays in that thread. |

- Step 2: turn on **Proactively share insights** under **Decide how Resolve acts**. Resolve always replies when mentioned [incident-channels.md].
- Step 3: start an incident in the chosen model, mention `@ResolveAI` with a symptom [incident-channels.md].
- MS Teams limits [incident-channels.md] (FAQ):
  - Name patterns and thread-per-incident work only in standard channels. In a private or shared channel, mention `@ResolveAI` and choose **Configure channel**.
  - MS Teams apps cannot send private messages in a channel or pin messages. So **Catch up new participants**, **Auto-pin agent summary message**, and answering follow-ups in threads without a new mention are Slack only.
  - In MS Teams the agent summary shows the incident headline and status only, without current theories.

### 4.4 Example prompts

Mention Resolve with a lead, in its own thread (`@Resolve` in Slack, `@ResolveAI` in MS Teams) [incident-channels.md]:

| Goal | Example |
|---|---|
| Find what changed | "What changed around checkout-api in the last 2 hours? Check deploys, config, feature flags, and infrastructure." |
| Scope impact | "Is this one service or several? Check error rates downstream of payments." |
| Test a theory | "Did the 14:00 deploy cause this?" |
| Choose mitigation | "What are the options to mitigate this, and the risks of each?" |
| Confirm recovery | "We rolled back at 14:31. Is the error rate recovering?" |
| Update stakeholders | "Write a three-line status update for #eng-announcements." |

Postmortem prompt structure (vendor example) [incident-channels.md]: title and summary; impact (who, how long, how badly); root cause; timeline of findings and actions with timestamps; what went well and what did not; action items with suggested owners. If the team uses the same template every time, save it as a skill [incident-channels.md].

### 4.5 Controlling how often Resolve posts

[incident-channels.md] (FAQ):

| Say in the incident channel | Effect |
|---|---|
| "Stop chiming in" or "only reply when mentioned" | Stops replying in threads on its own. Still posts its own findings and replies when mentioned. |
| "Stop posting updates" or "go quiet" | Replies only when mentioned. |
| "You can chime in again" | Undoes either of the above. |

- The change lasts for that incident [incident-channels.md].
- To stop all proactive posts in a channel for certain, select **Mute updates for everyone** on any proactive post. Resolve still replies when mentioned [incident-channels.md].

### 4.6 Data access and quiet channels

- Resolve reads every message, thread reply, and edit in the channel, plus images such as dashboard screenshots in Slack. It reads linked conversations and other channels it is in when asked. It does not read channels it is not in [incident-channels.md] (FAQ).
- After four days (96 hours) with no new messages Resolve stops reading the channel and posts a **Resume channel updates** button. Selecting it resumes [incident-channels.md] [limits.md].
- To resume a subscription, @-mention Resolve in the channel. Resolve then catches up on messages sent during the pause. While paused, work can still be requested from the UI or by mention [limits.md].
- Write actions in incidents: Resolve can use only write tools that are turned on, with the permissions set [incident-channels.md] (FAQ). See tool permissions (not in input).
- An auto-join webhook that returns 409 means the Slack workspace declined the `channels:join` scope. Have the incident tool invite `@Resolve` before calling the webhook [incident-channels.md] (FAQ).

---

## 5. Chats

### 5.1 Concept

- Chats are the interface to everything in Resolve: telemetry, investigations, tasks, and team knowledge in one conversation. They are "a foundational building block", not a standalone feature [chats.md].
- Examples of linkage [chats.md]: a chat question can become a task; a task can be steered by picking up the chat it spawned from; a chat can escalate to a deep investigation.

### 5.2 Capabilities

- Vibe-debug systems: ask about telemetry, debug an issue or ticket, poke at a recent deploy [chats.md].
- Run a deep investigation: escalate with **Deep Investigation** or `/rca` [chats.md].
- Create a task from a one-off question (example: "watch #deploys and DM me if error rates spike") [chats.md].
- Update team knowledge: add or update Resolve.md, a runbook, or a doc from the chat [chats.md].
- Every chat has skills loaded. Type `/` to see them [chats.md].
- Ad-hoc questions example: "What services are running?", "Show me error logs from the payment service in the last hour" [resolve-overview.md].

### 5.3 Where chats happen

| Surface | Detail | Source |
|---|---|---|
| Resolve UI | Sidebar, or inside any investigation | [chats.md] |
| Slack / MS Teams | @-mention Resolve in a connected channel or DM (App for Slack / App for MS Teams) | [chats.md] |
| AI assistant | ResolveAI Plugin and MCP, via the `ask` tool | [chats.md] |

Supported AI assistants in the plugin: Claude Code, Codex, Cursor [resolve-overview.md]. Plugin and MCP pages are not in the input folder.

### 5.4 Ownership and sharing

- Every chat has an owner [chats.md]:
  - **Me**: editable only by the owner. For exploration or one-off questions.
  - **Organization**: shareable; multiple org members can contribute.
- Others do not see a chat by default unless the link is shared or the chat is pinned [chats.md].
- Share: copy the URL and post it, or **Pin the chat to a team** so team members can see it [chats.md].
- Naming: chats are auto-named from the first message. Rename with the pencil icon in the sidebar or on Home under **Activity** [chats.md].
- Home > **Activity**: pinned chats appear in a separate list for the teams they are pinned to. **Star** a chat for a personal bookmark list [chats.md].

### 5.5 Escalating a chat to a deep investigation

- Click **Deep Investigation** in the chat window, or type `/rca` [chats.md].
- Behaves like an alert deep investigation (multi-agent, exploratory, multi-step telemetry) [chats.md].
- Applies to standalone chats only. In an alert Triage thread, replying continues as a chat. To escalate a Triage, click **Continue Investigation** [chats.md].

### 5.6 Rate limits for chat messages

See section 13.1.

---

## 6. Tasks

### 6.1 Concept

- Tasks tell Resolve what to do, when to run, and where to report, using the same investigation abilities as a live incident but unattended [tasks.md].
- Created in plain language from a chat, a Slack or MS Teams thread, or the Resolve UI [tasks.md].
- "Everything a task can do, your agent can also do when you ask in chat" [tasks.md].
- Vendor guidance: do not use tasks for root-cause analysis. RCA-style task prompts "render poorly and typically perform worse". Use a deep investigation or auto-investigation instead [tasks.md].

### 6.2 Triggers

| Trigger | Behaviour | Example | Source |
|---|---|---|---|
| **Schedule** | Interval or cron, in the user's time zone | Hourly deploy checks, daily alert digests, weekly reports | [tasks.md] [resolve-overview.md] |
| **Event** | Watches a Slack or MS Teams channel for topics; wakes on a matching message | "watch #deploys for rollbacks, check the SLO dashboard, and DM me if things are trending poorly" | [tasks.md] |
| **On demand** | One-off, runs now or at a due time | "tomorrow at noon, check whether checkout error rates recovered" | [tasks.md] |

- Running tasks can file their own follow-up tasks when they discover new work [tasks.md].

### 6.3 Reporting destinations

- Each task has one destination [tasks.md]: a Slack channel or thread, a DM, an MS Teams conversation, or its task page in Resolve.
- Reports, files, and links are attached to the task's run history [tasks.md].
- Slack and MS Teams posts show an abbreviated output. Open the run in Resolve and select the report artifact in the right-hand panel for the full report [tasks.md].
- Personal agents deliver privately (DM) by default and post publicly in a channel only when explicitly allowed [tasks.md].

### 6.4 What tasks can read

[tasks.md]
- Integrations: anything configured (metrics, logs, traces, dashboards, code, deploys, tickets), scoped to the teams the agent belongs to.
- MCP integrations: tools exposed by connected MCP servers.
- Investigations: search and read past and in-flight investigations, findings, and evidence.
- Knowledge base and the agent's memory: team runbooks and docs, plus learnings the agent has accumulated.

### 6.5 What tasks can do

[tasks.md]
- **Integration actions**: any action in configured integrations (query a dashboard, fetch logs, look up a deploy, comment on a ticket). Subject to the integration's permissions.
- **Send messages**: post Slack or MS Teams messages, reply in threads, send DMs, add reactions.
- **MCP actions**: any action exposed by connected MCP servers.
- **Internal actions** (named tool calls, visible in the agent's activity feed, scoped to the agent's team or, for personal agents, to the user):
  - Create and update tasks: one-shot, recurring (interval or cron, time-zone aware), or projects (groupings with no body of their own; edit the grouped tasks instead).
  - Lifecycle states: active, paused (waiting on the user), done, canceled. Only an explicit status change stops a recurring task. A single run finishing does not end the schedule.
  - Watch channels: each ask creates an independent watch rule (a channel can have several), storing the user's interest in their own words and an instruction for when it fires. Rules can be grouped under a project.
  - Recommend knowledge updates: propose new runbooks and doc edits from a conversation, or by reviewing completed investigations.
  - Create reports and files: Markdown reports, rich HTML (charts, visualisations, buttons), images (diagrams). Files written to the workspace are attached to task outputs and shareable from the task page.
  - Run skills: the agent matches tasks against its skill listing and loads the matching skill first.

### 6.6 Tasks and billing

- Task runs are metered as Chats, unless the contract lists Tasks separately [billing-and-credit-controls.md].
- Credit caps pause scheduled task runs when reached. **Run now** on a task is manual and continues unless **Block manual work** is set [billing-and-credit-controls.md].

---

## 7. Issues

### 7.1 Concept

- An Issue is a record of one underlying problem. It groups investigations that share a cause, shows what happened, what is known, and where the fix stands [issues.md].

### 7.2 How Issues are created and maintained

- Issues build up from auto-investigations. When evidence points to the same cause, Resolve links the investigation to an existing Issue. When it finds a worthy problem, it can create a new Issue [issues.md].
- Resolve checks open Issues daily and updates their status and next steps [issues.md].
- It can merge duplicate Issues and reopen a resolved Issue when a new investigation shows the problem has returned [issues.md].
- Primary On-Call: root causes from the deep investigation are tracked as Issues, including for pages Resolve closes, so Resolve can drive them to remediation [primary-on-call.md] [alert-investigation-modes.md].
- Incident channels: the root cause is tracked as an Issue until fixed [incident-channels.md].

### 7.3 Using an Issue

Workflow [issues.md]:
1. **Open the Issue.** From the alert report in Slack or MS Teams, from the investigation in Resolve, or via **Issues** in the sidebar filtered by team.
2. **Review evidence.** Read **Current Status**. Use the **Issue Timeline** to open earlier investigations. If an investigation is linked to the wrong Issue, unlink it from the investigation in Resolve.
3. **Check the fix.** Update fix progress. After deploying, return to the Issue to see whether related alerts still fire. Ask in the Issue chat, e.g. "What evidence do we have that this stayed fixed after the deploy?"

Example in the source: a Kafka rebalance causes replay and connection-pool exhaustion; consumer-lag and slow-DB investigations link to one Issue [issues.md].

### 7.4 Other Issue actions

- **Track as issue**: select on an investigation to start tracking it yourself [issues.md].
- **Ask about Issues** in Resolve chat, or through the Resolve MCP Server [issues.md].
- **Issue Workflow Tasks**: from the Issues page, schedule a task for open Issues (example: updating a linked ticket) [issues.md].
- On-call summary groups alerts by Issue when that summary is enabled [issues.md].
- Example Issue page shows a fix awaiting validation, a linked pull request, and an investigation selected on the timeline [issues.md] (image alt text).

---

## 8. Apps

### 8.1 Concept and creation

- An app turns a report or dashboard built in a chat into a live page the organization can open, search, and return to. Data loads from integrations each time someone opens it [apps.md].
- Users can ask about the app or ask it to change [apps.md].

Workflow [apps.md]:
1. **Build** in any chat, including an investigation's chat. Or click **New** on the **Published Apps** page to start from a template or an existing Grafana or Datadog dashboard.
2. **Publish.** Resolve confirms the title and owners before going live. Owners can be people or teams.
3. **Share** the link, or **highlight** the app to pin it to the top of the team's **Published Apps** page.
4. **Ask and iterate.** Each update creates a new version. Owners can roll back to any earlier version.

### 8.2 Permissions

| Action | Anyone in the org | Owners | Source |
|---|---|---|---|
| Open, search, ask about, highlight | Yes | Yes | [apps.md] |
| Add to saved data (comments, notes) | Yes | Yes | [apps.md] |
| Publish an update or roll back | No | Yes | [apps.md] |
| Rename, relabel, change owners, delete | No | Yes | [apps.md] |

- Every member of an owning team counts as an owner [apps.md].
- Live data loads with the viewer's own access. People only see integration data they can already reach [apps.md].
- Data captured into an app when it was built is visible to everyone in the org. Review before publishing [apps.md].

### 8.3 Billing

- Users pay only for the chats used to build and interact with the app [apps.md].

### 8.4 Example apps (vendor-built)

| Example | What it shows | Source |
|---|---|---|
| Feature rollout | Headline tiles (daily active users, orgs using the feature, page views, publishes, errors); daily adoption chart; environment and user filters (internal vs external); health tabs for errors and caching | [apps-feature-rollout.md] |
| Issue fix tracking | Current state summary; key numbers (linked alerts, affected customer orgs, alerts since fix merged, PRs by status); timeline tree of cause, code, feature flags, PRs; time ranges (full, since fix merged, last 7 days) | [apps-issue-tracking.md] |
| Analysis tool | Run picker (first run is baseline); summary sentence vs baseline; tabs for quality, cost, latency with confidence intervals; cost and latency by agent type; export as Markdown, CSV, or link | [apps-analysis-tool.md] |

- Example prompts are in each file: one-line rollout dashboard request and follow-ups; "create me a tracker for fixes related to this issue" (uses the Issue's context) [apps-issue-tracking.md]; eval comparison prompt with an attached screenshot [apps-analysis-tool.md].
- Vendor example data: the rollout example tracks Resolve's own Apps feature [apps-feature-rollout.md]. The analysis example compares AI eval runs [apps-analysis-tool.md].

---

## 9. Skills

### 9.1 Concept

- Skills teach Resolve a specific procedure (triage flow, rollback, postmortem template, standard report) [skills.md].
- They follow the open Agent Skills standard (agentskills.io). Skills from other agents work, and skills written in Resolve are portable [skills.md].
- Prose knowledge is interpreted and drifts. Skills run the procedure directly [skills.md].
- Useful when a task is frequent, steps are well defined, output should be consistent, or the action depends on team tooling [skills.md].

### 9.2 Progressive disclosure

[skills.md]
1. **Discovery.** At task start, only each skill's `name` and `description` load.
2. **Activation.** When a task matches a description, the full instructions load.
3. **Execution.** The agent follows the body.

Used in: alert investigations (auto-picked by description match), the Assistant in chats and tasks (description match), and slash commands (direct invocation by name) [skills.md].

### 9.3 Format

- A Markdown file with YAML frontmatter. Minimum fields are `name` and `description` [skills.md].

| Field | Required | Constraints | Source |
|---|---|---|---|
| `name` | Yes | 1 to 64 characters. Lowercase letters, numbers, hyphens. No leading, trailing, or consecutive hyphens. | [skills.md] |
| `description` | Yes | Up to 1024 characters. Should say what it does and when to use it. | [skills.md] |
| `license`, `compatibility`, `metadata` | Optional | Supported per the Agent Skills spec | [skills.md] |

- **Bundled files not supported yet.** Resolve loads only the `SKILL.md` body. Scripts, reference files, and assets in adjacent directories are not executed or fetched. Keep content inline. Support is on the roadmap (no date given) [skills.md].

### 9.4 Creating skills

Team page, **Skills** section (Teams > YourTeam) [skills.md]:
1. **+ Add > Import from template**: Resolve templates such as deployment monitoring, common triage flows, postmortem generation.
2. **+ Add > Import from GitHub**: connect a Git source. Resolve auto-detects folders following the Agent Skills format and lets you filter which to import. The latest version is fetched at activation time.
3. **+ Add > New Skill**: write SKILL.md in the in-app editor.

- Once added, a skill is immediately available to alert investigations, team chats, and as a slash command. No further configuration [skills.md].

### 9.5 Slash commands

- In any Assistant input (chat or task), type `/` to see an autocomplete list of skills [skills.md].
- Command name = skill `name`. Text after the command is passed through as input [skills.md].
- Used for deterministic invocation: standard reports, opinionated triage flows, templates, focused lookups [skills.md].

### 9.6 Scope and visibility

- Skills can be defined at org, team, or personal level [tasks.md] [team-knowledge.md] [D5xH-team-knowledge.md].
- A skill heatmap on the Skills page shows how often each skill was invoked and for which alerts, to tune descriptions [skills.md].

### 9.7 Import rules (GitHub source)

See section 10.4.

---

## 10. Team knowledge

### 10.1 Structure

- Teams hold knowledge, configuration, and membership [team-knowledge.md].
- Two-tier model: every knowledge type exists at org level and team level. Team takes priority when both exist [team-knowledge.md] [knowledge-setup-guide.md] [D5xH-team-knowledge.md].
- Individual tier: a person can package their own procedures as skills [D5xH-team-knowledge.md].

| Knowledge type | Org level | Team level | Source |
|---|---|---|---|
| Resolve.md | Company-wide defaults | Team overrides and context | [team-knowledge.md] |
| Alert runbooks | Org-wide runbook guidance | Runbooks for this team's alerts | [team-knowledge.md] |
| Dashboard guidance | Default guidance for shared dashboards | Guidance for dashboards the team owns | [team-knowledge.md] |
| Docs | Company-wide reference docs | Team service and system docs | [team-knowledge.md] |
| Skills | Org-wide procedures | Team procedures | [team-knowledge.md] |

- Alert investigations: examine all knowledge tied to the alert and its owning team(s), including mapped runbooks and team and org knowledge [team-knowledge.md].
- Alerts owned by several teams: knowledge is fetched from all owning teams [team-knowledge.md].
- Chats: pull skills and relevant knowledge sections [team-knowledge.md].
- Priority: org and team knowledge are searched together. Team guidance is prioritised when it is a closer match [team-knowledge.md].

### 10.2 Team configuration sections

[team-knowledge.md]
- **Knowledge**: Resolve.md, runbooks, dashboard guidance, docs, skills.
- **Configuration**:
  - **Alerts**: filter alerts, enable auto-investigation, attach runbooks.
  - **Workplace Collaboration Tools**: connect Slack or MS Teams channels for alerts, change events, or general chat.
  - **Resources**: ownership by applications, services, or clusters.
  - **Dashboards**: dashboard guidance.
  - **Members**: add by hand, or link a group so membership stays in sync (Team Membership page, not in input).

### 10.3 Roles

[knowledge-setup-guide.md]
- **Team Admin**: full access to edit team content and configuration, and manage members.
- **Team Member**: can view team content, configuration, and members. Cannot make changes.

### 10.4 Five types of team knowledge

All are Markdown files [knowledge-setup-guide.md].

| Type | Purpose | Loaded | Max size guidance | Source |
|---|---|---|---|---|
| **Resolve.md** | Team agent instructions used in all chats and investigations | Always referenced | About 10,000 characters | [knowledge-setup-guide.md] |
| **Alert runbooks** | Alert-specific steps | Full content when linked to an alert rule; otherwise retrieved by relevance | Not stated | [knowledge-setup-guide.md] |
| **Dashboard guidance** | How to read a dashboard: variables, filters, chart sections | Read by the dashboard agent | Not stated | [knowledge-setup-guide.md] |
| **Docs** | Guidance for issue scenarios, pulled by relevance | Relevance | Not stated | [knowledge-setup-guide.md] |
| **Skills** | Procedures invoked on demand or as slash commands | On activation | Description up to 1024 chars | [knowledge-setup-guide.md] [skills.md] |

Note: the investigation agent team reads knowledge by role. Dashboard guidance goes to the agent reading dashboards. Runbooks anchor the investigation lead's first move. Resolve.md and docs inform the whole team [knowledge-setup-guide.md].

### 10.5 Resolve.md

- Tips in source: Markdown with clear headers; short system overview and glossary; separate sections per observability type (e.g. Metrics vs Logs); include when the guidance applies [knowledge-setup-guide.md].
- Resolve can draft proposed updates to Resolve.md when a new integration is connected (label conventions, query patterns). These land as pending suggestions to accept or reject. "Most useful today for logs integrations" [knowledge-setup-guide.md].
- Example content in source: cluster list, a rule to always apply a cluster filter on logs, and an example logs query with indexed labels [knowledge-setup-guide.md].
- Starter baseline sections [D5xH-team-knowledge.md]: system architecture; team dictionary; logs and traces guidance; deployment guidance (where to find deploys, feature flags, config changes, especially without direct CI/CD access).

### 10.6 Alert runbooks

- Alert-specific guidance always examined during mapped alert investigations. Full content is used rather than relevance excerpts [knowledge-setup-guide.md].
- Tips [knowledge-setup-guide.md]: sequential, actionable steps; templated queries with clear placeholders; add dashboard guidance for referenced dashboards; include unique query syntax notes; title the runbook to match the alert name, or link it to the alert rule on the Alerts page.
- Example: a numbered RDS triage sequence (traces to find instances, dashboard checks, `pgstats` via awscli) [knowledge-setup-guide.md].
- Runbook vs Doc is decided by linkage, not file type. Linked to an alert rule: full content used whenever that alert fires. Unlinked: retrieved by relevance, like Docs [knowledge-setup-guide.md].

### 10.7 Dashboard guidance

- Resolve auto-generates guidance for dashboards you add, summarising them and generating pointers. You can edit [team-knowledge.md] [D5xH-team-knowledge.md].
- Dashboards come from connected tools: Datadog, Grafana, New Relic [D5xH-team-knowledge.md].
- Tips: be specific about filters and variables; call out the charts most useful for each issue type [knowledge-setup-guide.md].
- Example text: "this is a load-testing dashboard; a load test is running when this metric spikes" [D5xH-team-knowledge.md].

### 10.8 Docs

- General reference and scenario guidance, retrieved by relevance: post-mortems, architecture notes, general guidance [D5xH-team-knowledge.md].
- Tips: state when the guidance applies; describe services and their criticality; name attributes for filtering; describe when to use custom tools [knowledge-setup-guide.md].

### 10.9 Skills (knowledge setup view)

- Tips: description is the only thing seen at discovery; keep each skill focused; be prescriptive for fragile operations; skill name is the slash command [knowledge-setup-guide.md].
- Example skill `service-owner` [knowledge-setup-guide.md].

### 10.10 Importing from external sources

[knowledge-setup-guide.md]
- Import runbooks, docs, and skills from GitHub or Confluence. Resolve fetches the latest version at investigation time.
- Set up under **External Docs** on the team's Team Knowledge page. Sources are configured **per team**.
- Prerequisite: the source system must be connected as an integration first.
- Initial sync runs on add. Then a recurring schedule. Manual sync is available from the External Docs page.
- Sync status and last successful refresh are shown per source. Failed syncs show there too. If "last synced" stops advancing, check there first.
- Syncs reconcile: a file moved or deleted at the source is removed from Resolve.
- **Edits flow one way.** Imported documents are owned by the source. Edits in Resolve are overwritten at the next sync. Edit in GitHub or Confluence instead.

GitHub source rules:

| Rule | Behaviour | Source |
|---|---|---|
| Directory depth | Any depth. `docs/ops/runbooks/checkout` works like `runbooks`. `..` is rejected. | [knowledge-setup-guide.md] |
| Recursion | All `.md` files under the watched directory, at any depth | [knowledge-setup-guide.md] |
| File pattern | Only `.md` by default. `.mdx`, JSON, images, YAML, and scripts are skipped without failing. A source can set its own pattern. | [knowledge-setup-guide.md] |
| `SKILL.md` | Imports as a Skill. Other files in that folder are part of the bundle and skipped by the markdown import. | [knowledge-setup-guide.md] |
| Other `.md` | Import as Runbook artifacts. There is no separate Doc type on import. | [knowledge-setup-guide.md] |

- Runbook vs Doc is decided by alert linkage (section 10.6). Workflow for generated runbook folders: sync first, then link each file to its alert rule on the Alerts page [knowledge-setup-guide.md].
- Scope filters to a specific directory or page tree, not a whole repo or space. Broad filters dilute retrieval [knowledge-setup-guide.md].
- Confluence is reached through the Atlassian integration; GitHub through the App for GitHub [D5xH-team-knowledge.md] [knowledge-setup-guide.md].
- Glean is queried live as evidence, not imported as team knowledge [D5xH-team-knowledge.md].

### 10.11 Knowledge setup order (recommended)

[knowledge-setup-guide.md]
1. Create the team with a description. Mirror on-call rotations.
2. Write Resolve.md with system overview, glossary, and key query guidance.
3. Add dashboard guidance for the most-used dashboards. Review the auto-generated starting point.
4. Attach alert runbooks for the highest-volume or most critical alerts. Import or write in Resolve.
5. Include general documents for specialised scenarios.
6. Add skills: postmortem templates, on-call handoff reports. Start from a template or import from GitHub.
7. Iterate as gaps appear.

### 10.12 Getting started and feedback

- Start small: "You don't need an exhaustive document on day one" [D5xH-team-knowledge.md].
- Thumbs up: note what helped. Thumbs down: note what needs improvement. Feedback feeds future investigations [D5xH-team-knowledge.md].

---

## 11. Infer applications (Kubernetes)

- `inferApplications` extracts application names from Kubernetes resources (Deployments, Pods, Services, etc.) so Resolve can create Application entities in its entity graph without manual configuration [infer-applications.md].
- Configured on the Kubernetes integration in the satellite YAML [infer-applications.md].

| Field | Meaning | Source |
|---|---|---|
| `enabled` | `true` enables inference | [infer-applications.md] |
| `applicationNameJsonPaths` | Ordered JSON paths tried until one matches | [infer-applications.md] |

- JSON path syntax supported: standard paths (`$.metadata.labels.app`), bracket notation for special characters (`$.metadata.labels['app.kubernetes.io/name']`), and `+` concatenation (`$.metadata.name + "/" + $.metadata.namespace`) [infer-applications.md].
- Example: try `app.kubernetes.io/name`, then `app`, then `metadata.name` [infer-applications.md].
- Example has a different top-level shape (named integration with `contextName` and `environment`). The page does not say whether the two shapes are interchangeable [infer-applications.md].

---

## 12. Satellite reference schema (integrations)

Source: [reference-schema.md]. The page documents "the Resolve Satellite" integration configuration. It is a Helm/YAML schema under `integrations:`. Each integration has `type`, `create`, `secretName` (a Kubernetes secret), and `connection`.

Security recommendation [reference-schema.md]: store tokens and credentials in a Kubernetes secret manager or a vault (AWS Secrets Manager, HashiCorp Vault), so they can be rotated without changing Helm charts. Link to a Secret Management page (not in input).

### 12.1 Integration types

| Key | `type` | Notes on connection fields | Source |
|---|---|---|---|
| `alertManagerOnPrem` | `alertManager` | `labelFilters` (name, operation, values), `datasourceUid`, `multiTenantScopes`, `alertRulesApiHost`, `requestHeadersOverrides`, `url` | [reference-schema.md] |
| `awsOnPrem` | `aws` | `region` (enum), `accessKeyId`, `secretAccessKey`, `logGroupName` | [reference-schema.md] |
| `chronosphereOnPrem` | `chronosphere` | `url`, `alertScrapingFilters`, `dashboardAllowList` (slugs; all allowed if unset) | [reference-schema.md] |
| `datadogOnPrem` | `datadog` | `apiKey`, `appKey`, `site`, `serviceMapEnabled`, `attachServiceMapNodesToEnvironment`, `alertScrapingEnabled`, `alertFilters` (operation, tags, notificationPolicies), `redactionConfig` | [reference-schema.md] |
| `dnstap` | (no type) | `ignoreExternalIPs` (default false: skip external service entities) | [reference-schema.md] |
| `elasticsearchOnPrem` | `elasticsearch` | `url`, `indexAllowList` (all allowed if unset) | [reference-schema.md] |
| `gcp` | `gcp` | `resourceNames`, `projectId`, `workloadIdentityConfigJson` (Workload Identity Federation JSON as a string; not a raw secret file) | [reference-schema.md] |
| `grafanaOnPrem` | `grafana` | `alertScrapingEnabled`, `alertScrapingFilters`, `alertScrapingApi` (default `provisioning-api`), `includeDatasources` / `excludeDatasources` (not both), `datasourceOverrides`, `linksDomainOverride`, `requestHeadersOverrides`, `url`, `useGrafanaProxy` | [reference-schema.md] |
| `gitOnSatellite` | `git` | `remoteURLs` | [reference-schema.md] |
| `kubernetesOnPrem` | `kubernetes` | `namespaceIncludeList` (comma-separated; all if empty) | [reference-schema.md] |
| `lokiOnPrem` | `loki` | `datasourceUid`, `multiTenantScopes`, `alertRulesApiHost`, `requestHeadersOverrides`, `url` | [reference-schema.md] |
| `prometheusOnPrem` | `prometheus` | `alertRulesApiHost`, `serviceMapEnabled`, `serviceMapFilters`, `datasourceUid`, `multiTenantScopes`, `requestHeadersOverrides`, `url` | [reference-schema.md] |
| `scalyrOnPrem` | `scalyr` | `url`, `redactionConfig` | [reference-schema.md] |
| `splunkOnPrem` | `splunk` | `url`, `redactionConfig` | [reference-schema.md] |
| `sumologicOnPrem` | `sumologic` | `accessId`, `accessKey`, `url` (enum) | [reference-schema.md] |
| `tempoOnPrem` | `tempo` | `datasourceUid`, `multiTenantScopes`, `alertRulesApiHost`, `requestHeadersOverrides`, `url` | [reference-schema.md] |
| `toolCallOnPrem` | `toolCall` | `toolCallType` (enum), `requestConfig` (method enum, url, responseFormat enum, filters), `transformSchema` | [reference-schema.md] |

### 12.2 Notable settings

- Datadog `appKey` scopes required: `apm_service_catalog_read`, `apm_api_catalog_read`, `apm_pipelines_read`, `apm_read`, `dashboards_read`, `metrics_read`, `monitors_read`, `timeseries_query`, `logs_read_data`, `events_read` [reference-schema.md].
- Datadog `site`: domain only, e.g. `datadoghq.com`, not the full URL [reference-schema.md].
- Datadog `alertFilters.tags` empty matches all; `notificationPolicies` empty matches all; regex is allowed [reference-schema.md].
- Redaction (Datadog, Scalyr, Splunk): `redactionConfig.enabled` plus `targetJsonPaths` [reference-schema.md].
- Grafana `alertScrapingApi` default `provisioning-api` [reference-schema.md].
- `requestAdditionalHeaders` is deprecated across types; use `requestHeadersOverrides` [reference-schema.md].
- `multiTenantScopes`: `requestHeaderKey` and `requestHeaderValues` [reference-schema.md].
- GCP `projectId` is required when using `workloadIdentityConfigJson`, or when `resourceNames` has no `projects/PROJECT_ID` entry. A folder or org entry covers all child projects with one IAM grant at that level [reference-schema.md].
- Prometheus `serviceMapFilters` example: `client_service_namespace` = `default,demo` [reference-schema.md].
- Kubernetes namespace list example: `application,monitoring` [reference-schema.md].

Field-level gaps: most enum values are shown as `<enum>` with no values listed. `toolCallType`, `requestConfig.method`, `responseFormat`, and `sumologic.url` are unspecified [reference-schema.md].

---

## 13. Limits

Source: [limits.md]. Default per-organization limits. Contact help@resolve.ai to change them.

### 13.1 Chat messages

| Actor | Limit |
|---|---|
| User | 1 message per second, 5 per minute |
| Bot | 2 per second, 30 per minute |
| Organization total | 500 per minute |

- Mention syntax: `@Resolve` in Slack, `@ResolveAI` in MS Teams [limits.md].

### 13.2 Auto-investigation budgets

- Triage and deep investigations use **two independent budgets**, so cheap triages cannot exhaust deep-investigation capacity [limits.md].

| Investigation type | Hourly | Daily |
|---|---|---|
| Triage (lightweight, single-agent read) | 250 | 750 |
| Deep investigation (full multi-agent RCA) | 30 | 100 |

- Budget by mode [limits.md]:
  - Triage mode: triage budget.
  - Always deep investigate: deep budget.
  - Adaptive: starts every alert as a triage (triage budget). Charges the deep budget only when it escalates.
- Enterprise customers can run unlimited manual investigations even when auto-investigations are rate limited [limits.md].
- Rate limits are separate from credit caps (section 14) [billing-and-credit-controls.md].

### 13.3 Pages handled by Resolve

- Handling pages with Primary On-Call "costs nothing extra. Only the underlying investigation is billed" [limits.md].
- Every investigated paging alert counts toward usage like any auto-investigation [limits.md].
- A **Handle pages** filter always runs a deep investigation, so each handled page draws from the deep budget [limits.md].
- To control usage, scope Handle-pages filters to alerts worth a deep investigation [limits.md].
- Contradiction on cost wording: see section 17, item B1.

### 13.4 Incidents

- Resolve subscribes to an incident channel and follows every update while activity continues [limits.md].
- After 4 days (96 hours) with no activity Resolve pauses its subscription. Resume with an @-mention in the channel. It then catches up on messages sent during the pause. While paused, it still works from the UI or on mention [limits.md].

### 13.5 Items with no stated limit

- Task run frequency, task count, skill count, Resolve.md size (only the guidance of about 10,000 characters), external sync interval (described as "recurring", not specified), watch-rule count (multiple rules per channel allowed, no number), knowledge document size (not stated).
- Primary On-Call criteria: 40,000 characters [escalation-decisions-and-criteria.md].
- Daily digest channels: up to 10 [where-escalation-decisions-appear.md].
- Digest pages: the default send time is 09:00 Pacific [where-escalation-decisions-appear.md].

---

## 14. Billing and credit controls

Source: [billing-and-credit-controls.md].

### 14.1 Location and access

- **Settings > Organization settings > Billing**. Tabs: **Usage** and **Credit controls** [billing-and-credit-controls.md].
- Billing is for organization administrators. Others must ask an admin [billing-and-credit-controls.md].

### 14.2 Billable actions (five)

| Action | Definition | Source |
|---|---|---|
| Chats | Conversations in the app or Slack | [billing-and-credit-controls.md] |
| Tasks | Task runs, scheduled or on demand. Grouped with Chats unless the contract lists Tasks separately. | [billing-and-credit-controls.md] |
| Investigations | Deep root-cause analysis | [billing-and-credit-controls.md] |
| Incidents | Incidents Resolve works | [billing-and-credit-controls.md] |
| Triages | Lightweight impact analysis | [billing-and-credit-controls.md] |

- Investigations and triages follow the alert's mode. Adaptive starts as a triage and meters an investigation only if it escalates [billing-and-credit-controls.md].
- How each action is metered and how many credits it costs is defined in the customer's contract [billing-and-credit-controls.md].

### 14.3 Usage page

- Shows credits billed against the contract allowance, broken down by billable action [billing-and-credit-controls.md].

### 14.4 Credit controls (caps)

- A cap is a monthly ceiling on **automated work**. Reaching it pauses automated work until the month ends or the cap is raised [billing-and-credit-controls.md].
- By default it never blocks manual work started by a person [billing-and-credit-controls.md].
- It is not a hard spend stop. Usage can pass a cap because manual work is not blocked. It does genuinely pause automation (not notify-only) [billing-and-credit-controls.md].
- Monthly window: usage resets each calendar month [billing-and-credit-controls.md].

When a cap is reached, these automated items pause [billing-and-credit-controls.md]:
- Auto-investigations, including triage and adaptive mode.
- Scheduled task runs.
- Work triggered by external bots.
- API and MCP usage from an organization-scoped token.

These keep running unless **Block manual work** is set [billing-and-credit-controls.md]:
- Chats, investigations, tasks, incidents started by a person.
- Manual **Run now** on tasks.
- API and MCP usage from a personal token or OAuth.
- On-call paging (always continues).
- Anything already running.

**On-call paging always continues.** Resolve still pages a human and hands over the alert. It skips only the analysis it would have run first [billing-and-credit-controls.md].

**Block manual work** option [billing-and-credit-controls.md]:
- Makes the cap apply to all usage, automated and manual.
- Also pauses: manual chats, investigations, tasks, incidents; manual Run now; personal-token or OAuth API and MCP usage.
- Incidents are always attributed to the organization team. With Block manual work, incidents can be blocked by the org-wide cap or the org team cap, but never by another team's cap.
- Work already running finishes. On-call paging continues. Manual work resumes at month end or when the cap is raised.

### 14.5 Organization and team caps

- Two cap kinds, independent [billing-and-credit-controls.md]:
  - **Organization cap**: one cap for the whole org. When reached, new automatic work pauses everywhere.
  - **Team caps**: each team uses the org default team cap, a custom amount, or no cap. A team without a custom amount follows the default, and default changes carry over.
- Usage not attributable to a team is attributed to the **organization team**, which has its own team cap [billing-and-credit-controls.md].
- Automatic work runs only while both the org cap and the team cap are under their limits. A team cap pauses only that team's automation [billing-and-credit-controls.md].

### 14.6 Notifications

- One notification policy covers the org cap and every team cap [billing-and-credit-controls.md].
- Warning levels: percentages of a cap. Plus a 100% notice when reached [billing-and-credit-controls.md].
- Delivered to a Slack channel chosen in the Notifications section. No channel, no notifications [billing-and-credit-controls.md].

### 14.7 Apps and billing

- App users pay only for chats used to build and interact with the app [apps.md].

---

## 15. Tuning accuracy (feedback loop)

Source: [tuning-accuracy.md] (Guided Tour Part 5 of 5).

1. **Start with a known root cause.** Choose an investigation where the true root cause is certain, ideally an older auto-investigated alert already diagnosed (example: a CPU Utilization High alert). Without a known answer, tuning cannot be measured [tuning-accuracy.md].
2. **Give feedback.** Thumbs up if the root cause matches; thumbs down with a description otherwise. Feedback records the outcome and lets the user **track this investigation** through iterations [tuning-accuracy.md].
3. **Find the gap.** Usually one of: a missing integration; a bad or mis-scoped query (e.g. the wrong log index); missing guidance [tuning-accuracy.md].
4. **Update knowledge or integrations.** Add a sample log query or the correct index; add or refine dashboard guidance, docs, or a skill; connect a missing data source via Setup & Integrations [tuning-accuracy.md].
5. **Re-investigate and compare.** **⋯** menu > **Reinvestigate alert** (default option). Re-runs the same alert with updated knowledge. Thumbs up to lock a win; otherwise refine and repeat [tuning-accuracy.md].

- Loop: feedback, find the gap, update, re-investigate. Vendor claim: accuracy "climbs steadily over time" [tuning-accuracy.md].

---

## 16. Workplace collaboration tools (channel types)

Source: [workplace-collaboration-tools-for-team-knowledge.md]. Slack and MS Teams.

### 16.1 Supported features

- **Chat**: @-mention Resolve in any connected channel or group chat to ask questions or query observability data.
- **Alert investigations**: Resolve auto-investigates and responds to alerts in connected alert channels.
- **Evidence**: the channel is a source of change events (feature flags, deploys) for investigation.

### 16.2 Channel types (assigned when adding a channel to a team)

| Type | Use for | Resolve behaviour | Source |
|---|---|---|---|
| **Alert** | Monitoring or incident alert channels | Auto-investigates alerts from the channel. Team can @-mention Resolve for follow-ups. | [workplace-collaboration-tools-for-team-knowledge.md] |
| **Change event** | Deploy, release, infrastructure change notifications | Treated as a source of change events. Guidance can say which bots or message patterns mean a real deploy. | [workplace-collaboration-tools-for-team-knowledge.md] |
| **General** | Normal discussion | Not treated as an alert or change feed. Mentions still work. | [workplace-collaboration-tools-for-team-knowledge.md] |

- Resolve joins the channel if needed when it is added to a team [workplace-collaboration-tools-for-team-knowledge.md].
- Benefits listed: faster investigations, better change correlation, team-specific context, cleaner workflows [workplace-collaboration-tools-for-team-knowledge.md].
- Setup detail is in App for Slack and App for MS Teams (not in input).

---

## 17. Contradictions, ambiguities, and gaps

Flagged per the brief. Nothing below is resolved from general knowledge.

### 17.1 Contradictions and tensions

| ID | Topic | Conflict | Sources |
|---|---|---|---|
| C1 | Adaptive and Triage | One place says Adaptive "runs Triage first". Another says Adaptive "may skip Triage for alerts that appear consistently low-value". Limits and billing say Adaptive "starts every alert as a triage". | [alert-investigation-modes.md] (FAQ, two entries) [limits.md] [billing-and-credit-controls.md] |
| B1 | Cost of Handle pages | Limits says handling pages "costs nothing extra" over the investigation, but each page draws from the deep budget (default 100/day) and is billed as an investigation. Reads as "no separate charge", not "no cost". Not stated outright. | [limits.md] [primary-on-call-get-started.md] |
| B2 | Tasks in billing | Tasks are listed as one of five billable actions, and also said to be "metered as Chats" unless the contract lists them separately. The sources do not say which applies by default. | [billing-and-credit-controls.md] |
| S1 | Skills bundles | Skills page: bundled scripts, references, and assets are "not executed or fetched yet". Knowledge-setup page: other files in a `SKILL.md` folder are "treated as part of that skill's bundle and skipped". Both agree content is not used, but only the second describes import behaviour. | [skills.md] [knowledge-setup-guide.md] |
| T1 | Two team-knowledge pages | `D5xH-team-knowledge.md` (Guided Tour Part 3) and `team-knowledge.md` (Teams and Knowledge) cover overlapping ground with different wording. Example: the D5xH page puts Skills at an "individual" tier; team-knowledge.md lists Skills at org and team levels. Not a hard conflict. | [D5xH-team-knowledge.md] [team-knowledge.md] |
| P1 | Close button label | Primary On-Call says Resolve "closes the page" by default. The Slack and UI decision text uses "Closed". Setting label is **Resolve alert group**, which is not explained. | [primary-on-call-safety-and-control.md] [where-escalation-decisions-appear.md] |
| P2 | Auto-cap wording | Billing says a cap pauses automation and on-call still pages a human, skipping only the analysis. Safety says Resolve "escalates the page immediately, without investigating". These match in substance. | [billing-and-credit-controls.md] [primary-on-call-safety-and-control.md] |

Checked and consistent (listed so they are not re-checked):
- Incident quiet period: 4 days in both incident-channels and limits (96 hours).
- Triage and deep budgets: 250/750 and 30/100 in limits, matching the mode rules in billing.
- Handle pages always deep: stated the same way in auto-investigations, alert modes, and primary-on-call pages.
- Trust-building labels "Would close" and "Would escalate" match across pages.

### 17.2 Ambiguities and gaps the sources leave open

- **Fallback timeout length**: the escalation policy timeout is referenced but no default or range is given [primary-on-call-safety-and-control.md].
- **Trust-building duration**: no length given. Only "before putting Resolve on the pager" [primary-on-call.md].
- **Adaptive decision rules**: how the "team's past engagement" is weighted is not stated. Only the signals are listed [alert-investigation-modes.md].
- **Deep investigation duration and cost per run**: not stated. Vendor says to contact help@resolve.ai for mode costs [alert-investigation-modes.md].
- **Credit price and contract terms**: defined in the customer contract, not in docs [billing-and-credit-controls.md].
- **Unlimited manual investigations**: only for Enterprise customers. The plan tiers and their differences are not described [limits.md].
- **Limits on tasks**: no quota on the number of tasks, schedules, watch rules, or run frequency is stated [tasks.md] [limits.md].
- **Watch-rule count per channel**: "a channel can have several", no number [tasks.md].
- **Incident channel webhook**: no rate limit or retry behaviour stated [incident-channels.md].
- **Pinned summary permissions**: `pins:write` scope is required; the full Slack scope list is on the Slack app page, not in input [incident-channels.md].
- **Skill heatmap and skill invocation logging**: described, not specified [skills.md].
- **External sync interval**: "recurring schedule" only, no interval [knowledge-setup-guide.md].
- **Skill size limit**: `description` is capped at 1024 characters. No body size cap is given [skills.md].
- **Resolve.md size**: about 10,000 characters is advisory. No hard cap is stated [knowledge-setup-guide.md].
- **Escalation criteria cap**: 40,000 characters, a different limit from Resolve.md [escalation-decisions-and-criteria.md].
- **Daily digest recipients**: DMs go to "current primary on-call engineers". How the list is maintained is not stated [where-escalation-decisions-appear.md].
- **Apps data**: data captured at build time is visible to everyone. The retention period is not stated [apps.md].
- **Reinvestigate**: whether it creates a new billable investigation is not stated [tuning-accuracy.md] [billing-and-credit-controls.md].
- **Investigation budget reset**: the hourly and daily windows are stated, but the timezone for "daily" is not stated [limits.md].
- **Satellite deployment**: whether the schema's "OnPrem" suffix means the integration runs in-network is implied by the name, not stated [reference-schema.md].
- **Chat ownership**: who can change an Organization-owned chat beyond "multiple users can contribute" is not stated [chats.md].

### 17.3 Other facts from the R1 folder not placed in sections 1 to 16

- Security and compliance (vendor claims): Resolve does not train on customer data. Data is encrypted in transit and at rest. Controls "support SOC 2, GDPR, and HIPAA requirements". Detail on the Security page, not in input [about-resolve-ai.md].
- Human control: Resolve escalates when unsure, uses write tools only as tool permissions allow, and can be taken off the pager at any time [about-resolve-ai.md].
- Interaction feature list on the Features page: Alert Investigations, Apps, Chats, Incidents, Issues, Tool permissions, Primary On-Call, Tasks [features.md].
- Onboarding walkthrough: sign up at agent.resolve.ai, use a playground org, then **Switch to my org** and connect integrations [get-started.md].
- Team membership can be linked to a group for sync (Team Membership page, not in input) [team-knowledge.md].
- Investigation list filtering by team, and per-team Settings navigation: Settings > On-call and Investigations [resolve-overview.md] [auto-investigations.md].
- Primary On-Call trust building is available on any filter set to Investigate; the activity line on a Handle-pages filter counts 30 days of handled, closed, and escalated pages [primary-on-call-get-started.md].
- Incident channels: "Mute updates for everyone" applies to all proactive posts in a channel [incident-channels.md].

---

## 18. Referenced by the R1 pages but not in the input folder (not read, not summarised)

These pages are linked from the R1 pages. They were not in `/tmp/cinipal-research/groups/R1`, so no facts are taken from them.

- Integration setup: connect-an-integration, datadog (including its Primary On-Call and labels sections), grafana, new-relic, pagerduty (Primary On-Call and labels sections), incident-io, rootly, splunk-on-call (Primary On-Call and labels sections), atlassian, glean, app-for-github, setup-and-integrations, integrations.
- Chat surfaces: app-for-slack, app-for-ms-teams.
- Permissions: tool-permissions (write tools, "Needs approval" setting, and what Resolve cannot do; referenced in many sections).
- Programmatic: resolve-mcp-server, resolve-rest-api, ai-assistant-plugins, mcp-integrations, developers.
- Knowledge and administration: team-group-mapping, secret-management, security-and-administration, resolve-satellite (the schema's parent page). The Teams and Knowledge page is in the input folder as team-knowledge.md.
- Other: the Guided Tour Part 2 page (connect-an-integration) is referenced. Only the Guided Tour index (guided-tour.md) is in the input.

Also unread: the external agentskills.io standard and its specification pages (linked from skills.md).

---

## 19. Notes for the next research pass

- Highest priority missing pages: tool-permissions, resolve-satellite, the datadog, pagerduty, and splunk-on-call Primary On-Call sections, and resolve-mcp-server. Together they define write-action approval, the deployment model, and the paging integrations.
- The triage and deep budgets, and the Adaptive triage behaviour (C1), should be confirmed against a second source or the vendor before any build decision.
