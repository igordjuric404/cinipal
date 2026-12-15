# Resolve AI marketing site: product specification extract (group SR1-1)

Product: Resolve AI (written also as ResolveAI, Resolve.ai, and "Resolve"). Category: AI SRE platform / "AI for prod".

Input: `/tmp/cinipal-research/groups/SR1-1`, 44 files, all read in full. Every fact carries the source file name in brackets. Figures printed by the vendor are marked **vendor claim**. Customer quotes and metrics are marketing statements about named or anonymised customers, not independently verified.

## 0. Source notes and reading caveats

- Pages are marketing pages with site navigation stripped. Logo grids are empty bullets in every page, so the customer and integration logos are not captured; only text names are.
- Many pages repeat the same block two to four times (for example `heroes-of-prod.html.txt`, `labs__sre-1.html.txt`, `customers__doordash.html.txt`). Repeats are merged here.
- `labs__sre-1__paper.html.txt` is a 87-byte stub: only the title "SRE-1: A 27B Model for Production Investigations | ResolveAI Labs" and empty bullets. The technical report body is not in the folder.
- `integrations__datadog.html.txt` (FAQ on multiple accounts) contains `[redacted]` tokens where a field name, config key or domain was. Those values are unknown.
- `pricing.html.txt` has two sets of token-rate tables. A "Standard | Enterprise" tab label appears once, before the first set. The second set has no label. Attribution of the second set to **Enterprise** is an inference from order and from the Enterprise table layout; it is flagged in section 5.
- `product__ai-sre.html.txt` and `product__incidents.html.txt` show UI mockups with sample data (investigation counts, incident titles, customer-like names). The page does not say whether that data is real or illustrative, so it is recorded as "mockup".
- Publication dates on the customer pages run from 17 Jun 2026 to 14 Oct 2026. `labs__sre-1.html.txt` is dated 18 Nov 2026. `pricing.html.txt` says rates are "November 2026".
- Naming: the site uses "Resolve AI", "ResolveAI", "Resolve" and "Resolve.ai" interchangeably. This document uses "Resolve".
- Citation convention: a sub-bullet without its own bracket takes the source file named in the nearest heading or the parent bullet. Table rows take the source printed under the table.

## 1. Company

### 1.1 Positioning and messaging

- Home hero: "AI Lab building models and SRE agents". Sub-line: "A complete SRE platform delivering the highest quality per token." [home.html.txt]
- Mission: "Advancing how AI runs software" and "Our mission is to help every engineer run software effortlessly." [about-us.html.txt]
- Labs mission: "Enable AI systems to safely and reliably operate the world's production software." [labs.html.txt]
- Mission-level pitch on the home page: "Resolve shields humans from noise and makes production more reliable every day." [home.html.txt]
- Product vocabulary used across the site: "AI SRE", "AI for prod", "AI for building on prod", "Superhuman SREs", "Digital SREs for all production work", "Machines on call for humans." [home.html.txt, enterprise.html.txt, primary-on-call.html.txt, product__code-with-production-context.html.txt]
- Thesis from Spiros Xanthos (quoted on the community page): "Systems of Record ... Systems of Knowledge." Resolve calls itself "the System of Knowledge that drives the business". [community.html.txt]
- Positioning against tools: "Connect, don't consolidate. Consolidating tools never finishes, so work with the ones you run today." [enterprise.html.txt]
- Positioning against alert correlation: "Alert correlation groups related alerts. Resolve investigates them." [product__ai-sre.html.txt]
- Positioning against DIY: "Agents that can fix your production issues need research-grade architecture around the model, and a platform that scales with your teams and investigations." [build-vs-buy.html.txt]
- Claim: "Resolve earns the right to act." [home.html.txt, enterprise.html.txt]

### 1.2 Company facts

| Item | Value | Source |
|---|---|---|
| Founded | October 2024 | [about-us.html.txt] |
| Valuation | $1.5B | [about-us.html.txt] |
| Funding | "more than $190M" | [about-us.html.txt] |
| Founders | Mayank Agarwal (Founder and CTO); Spiros Xanthos (Founder and CEO) | [about-us.html.txt] |
| Founder background | Met about 20 years ago at University of Illinois Urbana-Champaign; working together since 2012; co-creators of OpenTelemetry; two exits, to Splunk and VMware; led Splunk Observability (Xanthos as GM, Agarwal as Chief Architect) | [about-us.html.txt] |
| Leadership hire | Jason Forget appointed President and founding Chief Revenue Officer, press release 17 Aug 2026 | [about-us.html.txt] |
| Team composition | "Researchers from leading AI labs" plus systems engineers, including OpenTelemetry co-creators; page says team includes researchers behind frontier work at Meta super-intelligence and Google DeepMind | [about-us.html.txt, labs.html.txt] |
| Labs | "ResolveAI Labs" brings researchers (post-training, RL, evaluation, agent systems), systems engineers, and customers | [labs.html.txt] |
| Company stage hint | Emilios Nicolaou "joined when ResolveAI had zero funding, zero customers, and not even an office" | [heroes-of-prod__emilios-nicolaou.html.txt] |
| Culture claim | CTO says in-office work gives faster feedback and shared mental model | [community.html.txt] |

Named people listed on the About page under headings (the page does not state which of them invested and which advise):

- "AI Visionaries": Jeff Dean (Chief Scientist at Google, creator of TensorFlow); Fei-Fei Li (Prof., Stanford University; Co-Director, Stanford Human-Centered AI Institute); Reid Hoffman (Founder, LinkedIn); Amjad Masad (CEO and Co-founder, Replit); Srinivas Narayanan (VP of Engineering, OpenAI). [about-us.html.txt]
- "Founders & CEOs": Thomas Dohmke (Former CEO, GitHub); Matt Garman (CEO, AWS); Jeff Lawson (Founder, Twilio); Sridhar Ramaswamy (CEO, Snowflake); Eric Glyman (Founder & CEO, Ramp). [about-us.html.txt]
- "Investors": Rahul Mehta (DST Global); Sebastian Duesterhoeft (Lightspeed); Saam Motamedi (Greylock); John Vrionis (Unusual Ventures). [about-us.html.txt]

Named companies on the About page: "Engineering teams like Coinbase, DoorDash, Zscaler, Snowflake, and Robinhood run Resolve in production". Trust line on the same page: "Coinbase, Zscaler, Toast, and others use Resolve daily". [about-us.html.txt]

### 1.3 Press and media (as listed)

- Press release, 18 Nov 2026: "ResolveAI Introduces SRE-1, the Most Accurate Model for Production at Every Budget." [about-us.html.txt]
- Press release, 17 Aug 2026: Jason Forget appointment. [about-us.html.txt]
- McKinsey & Company, 25 Jun 2026: "ResolveAI CEO Spiros Xanthos: AI's impact on software production systems." [about-us.html.txt]
- SiliconANGLE, 2 Jun 2026: "Custom model training is bringing enterprise AI from experimentation to production." [about-us.html.txt]

### 1.4 Thought-leadership pages (one line each)

- `community.html.txt` ("Industry Insights", "Agentic AI for Software Engineering"): quotes from Amjad Masad (copilots are glorified autocomplete, agents transform software), Kent Willis (Yelp), Benjamin Chang (Guidewire), Angelo Marletta (Coinbase), Mandar Rahurkar (developer quality of life), Josh Grose (demo skepticism), Spiros Xanthos (systems of record to systems of knowledge), Mayank Agarwal (in-office culture).
- `build-vs-buy.html.txt`: see section 10.1.
- `bag-more-9s.html.txt`: see section 10.2.

## 2. Home page (`home.html.txt`)

### 2.1 Calls to action

- "Book a demo", "See how it works", "Get pricing", "Get a quote", "Explore ResolveAI Labs", "Read about security", "Estimate costs", "Download ebook", "Try Resolve AI". [home.html.txt]

### 2.2 Headline metrics (vendor claims)

Accuracy block, "2x accuracy: Share of verified production incidents solved":

| Solver | Share |
|---|---|
| ResolveAI | 63% |
| Codex | 31% |
| Claude Code | 29% |

[home.html.txt]

Latency block, "2x faster RCA: Minutes to reach the coding agents' best pass rate":

| Solver | Minutes |
|---|---|
| ResolveAI | 4.9 |
| Claude Code | 10.6 |
| Codex | 13.5 |

[home.html.txt]

Cost block, "Highest value token: Projected cost per investigation":

| Solver | Relative cost |
|---|---|
| ResolveAI | 50% |
| Frontier model | 100% |

[home.html.txt]

Outcome block ("Fast, autonomous resolution and prevention"):

- 80% of pages closed on its own. [home.html.txt]
- 10x faster MTTR for alerts, incidents, and tickets. [home.html.txt]
- 64% fewer incidents as root problems get fixed. [home.html.txt]

Note: the cost and latency figures do not name the time window, sample size or task set. The accuracy block names "verified production incidents" without a count. See section 13 for related inconsistencies.

### 2.3 Three "frontier" claims

- "Frontier research": "Evals and training help ResolveAI SRE-1 to be at the frontier." [home.html.txt]
- "Reflective learning in every environment": "Every simulated case is scored and is used by Resolve to learn and improve." [home.html.txt]
- "Every model advancement incorporated day 1": "Picks the best model for every task optimizing quality and cost. New models are incorporated immediately." [home.html.txt]

### 2.4 Product modules on the home page

| No. | Module | Headline | Body |
|---|---|---|---|
| 01 | ON-CALL | Primary on-call | "Holds the pager. Triages and mitigates alerts, escalating only when you are needed." |
| 02 | Incidents | Incident resolutions | "Identifies the root cause quickly, mitigates and restores service in minutes, not hours." |
| 03 | Issues | Fix underlying issues | "Fixes recurring issues by finding root problems and giving the production context to coding agents." |
| 04 | Operational tasks | Digital SREs for all production work | "Build custom SRE agents for any automation you need, fully managed for you." |

[home.html.txt]

### 2.5 Signal handling flow ("Fixes issues autonomously within your guardrails")

Signals: Alerts, Incidents, Tickets, Tasks. [home.html.txt]

1. **Investigates production**: "Knows your live system." Sub-points: Health, right now; Every recent change; Every past investigation. [home.html.txt]
2. **Makes the call on every signal**. [home.html.txt]
3. **Branch 03a, Closes**: noise, known issues, benign patterns. [home.html.txt]
4. **Branch 03b, Escalates**: "New or urgent, with the proposed fix for the quickest resolution." [home.html.txt]
5. **Acts and watches**: "Within your limits, until it clears." [home.html.txt]
6. **Fixes underlying issues**: "Finds the root problems creating alerts, incidents, and tickets." [home.html.txt]
7. End state: "Resolved, fewer signals next time." [home.html.txt]

### 2.6 Home-page customer strip

- DoorDash: "Investigations went from hours to minutes..." (story link). [home.html.txt]
- Coinbase: "72% faster investigation time." [home.html.txt]
- Zscaler: "30% fewer engineers in war rooms." [home.html.txt]

Note: the home page labels Zscaler's "30%" as "fewer engineers in war rooms"; the Zscaler story says "more than 30 percent fewer engineers involved per incident". See section 8.

### 2.7 Security and trust bullets (home, repeated on every customer story)

- "Auditable: activity and support access logged." [home.html.txt, customers__*.html.txt]
- "No external training: your data is not used to train models for others." [same]
- "Approved access only: SAML SSO, RBAC, and admin controls." [same]
- "Data protected: redaction, encryption, and retention controls." [same]
- "Customer isolated: data stays scoped to your org." [same]

### 2.8 Build-vs-buy CTA on the home page

- Title: "Building your own agents for on-call and incidents?" with "Estimate costs" and "Download ebook". Detail is in section 10.1. [home.html.txt]

## 3. Product pages

### 3.1 AI SRE (`product__ai-sre.html.txt`)

Page title: "AI SRE - Autonomous Incident Investigation". Tagline: "Agents that investigate your production systems during on-call, incidents, and daily production tasks." CTAs: "Book a demo", "Download ebook". [product__ai-sre.html.txt]

#### 3.1.1 On-call: triage of every alert

- "Resolve joins every on-call rotation and starts investigating the moment an alert fires." [product__ai-sre.html.txt]
- Integration with paging: "Resolve integrates with PagerDuty and other alerting tools. When an alert fires, Resolve picks it up automatically and begins investigating." [product__ai-sre.html.txt]
- Mockup, "Investigations" dashboard (sample data):
  - Header counts: "Investigations 108", "Alerts 1658"; filter "All teams", window "Last 3 days"; x-axis 05/10 to 05/13.
  - Caption: "108 investigations · all triaged by on-rotation agents in the last 3 days".
  - Status labels seen: **Triaged**, **Investigating**, **Concluded**, **Auto-resolved**.
  - Row fields shown: title, status with duration (for example "Triaged · 12s", "Investigating · 4m", "Concluded · 23m"), origin ("Chat origin" or "On: monitoring-alerts-platform-prod"), team tag ("Platform", none), rotation tag ("rotation:platform-oncall", "rotation:db-oncall", "rotation:support-oncall"), cluster tag ("cluster:app0-cluster").
  - Sample rows: "Scrape Error Rate High: errors > 2% across 2 orgs on same integration" (Triaged); "Demo Org not Replying in Slack" (Investigating, chat origin); "High Alert Reception Latency (p90 > 10 mins over 20 min window)" (Concluded); "RDS High Read IOPS: Instance is experiencing high read IOPS" (Auto-resolved).
  [product__ai-sre.html.txt]
- FAQ: "Engineers review every finding. When they correct the agent's reasoning, those corrections become reusable knowledge. The system gets more accurate over time." [product__ai-sre.html.txt]
- FAQ: "Engineers stay on the loop and make the final call on high-severity issues." Resolve "joins your rotation". [product__ai-sre.html.txt]
- FAQ: "You define the boundary. Guardrails control what agents can do on their own versus what requires engineer approval." [product__ai-sre.html.txt]
- FAQ observability list: "Datadog, Grafana, Prometheus, OpenTelemetry-based systems, and more. Resolve understands each tool's query language and data model." [product__ai-sre.html.txt]

#### 3.1.2 Incidents: investigation alongside engineers (`product__incidents.html.txt`)

Page title: "Incidents agent". Headline: "Resolve incidents in minutes, not hours." Sub: "Finds the cause, weighs the mitigations, and recommends the fastest path to recovery." CTAs: "Book a demo", "See how it works". [product__incidents.html.txt]

Stated behaviour:

1. "In the first minutes, ResolveAI pins the incident to one service, pulls in only its owning team, and hands them the evidence to fix it." [product__incidents.html.txt]
2. **Tests every hypothesis across your production**: "Massively parallel reasoning runs each hypothesis against metrics, logs, traces, deploys, and code. Each one is confirmed, ruled out, or traced downstream." [product__incidents.html.txt]
3. **Investigates alongside every engineer**: "Works the incident in Slack with everyone on it. Takes each question or check, runs it against production, and folds the answer into the investigation." [product__incidents.html.txt]
4. **Weighs the mitigations**: compares every way to restore service "by time to recover, blast radius, and what it leaves unfixed. Recommends one." [product__incidents.html.txt]
5. **Confirms the recovery, tracks the permanent fix**: "Watches the service after every action and reports back to the channel. Then ties the incident to its root problem and follows the fix until it ships." [product__incidents.html.txt]

Incident-phase summary on the page:

- During the incident: "Fewer people on the bridge. The scope is narrowed before anyone is pulled in. Only the owning team joins." [product__incidents.html.txt]
- At recovery: "Service back in minutes. One recommended mitigation, ready to approve. No debate over which fix to try first." [product__incidents.html.txt]
- After the incident: "The same incident does not come back. The root problem is tracked until the permanent fix ships." [product__incidents.html.txt]

Incident page details:

- "In the channel from minute one. Joins when the incident opens and stays until service is restored. Hivemind and the Production graph carry the context." [product__incidents.html.txt]
- "Right about the cause, fast. SRE-1 and Massively parallel reasoning test every hypothesis against production before a cause is named." [product__incidents.html.txt]
- Security card: "Within your guardrails. Scoped autonomy and Platform guardrails: read-only by default, mitigations on your approval, every action logged." [product__incidents.html.txt]
- "Connects to your tools: your paging, observability, cloud, and code tools, with 60+ integrations." [product__incidents.html.txt]
- "Works where you work: the cause and the recommended mitigation arrive in your incident channel, terminal, or your own agents." [product__incidents.html.txt]
- "Your call, your approval: every mitigation waits for an engineer. Access is read-only by default, and every action carries an audit trail." [product__incidents.html.txt]

Incident-page metrics (vendor claims):

- "10x faster MTTR and fewer engineers per incident." [product__incidents.html.txt]
- 72%: "faster investigations, with time to root cause under 10 minutes." [product__incidents.html.txt]
- ~60%: "reduction in MTTR across production incidents." [product__incidents.html.txt]
- 30%: "fewer engineers pulled into each incident." [product__incidents.html.txt]

Mockup, "Council" and "Evidence Trail" (illustrative):

- Agent roles shown: **Lead, Triager, Investigator, Verifier, Mitigator, +2 more**. [product__incidents.html.txt]
- Example evidence-trail text: "Root cause: schema drift on pgdb-orders-instance-3 — migrations 0335 and 0337 were silently skipped weeks ago." Sub-steps: "Migration 0335 (event_outcome column) was merged 2026-04-24, but Drizzle's migrator skipped it due to timestamp ordering (PR #27504)." And "Confirmed via traces and logs showing column "event_outcome" does not exist and relation "order_doc_state" does not exist errors across 5 services." Timestamps 07:30 and 07:31. [product__incidents.html.txt]

#### 3.1.3 Deployments: background agents (`product__ai-sre.html.txt`, "Deployments" section)

- "Background agents continuously check deployments and existing services to spot anomalies." [product__ai-sre.html.txt]
- Mockup, "Your agents · 4 active":
  - "Engineering Deploy's Agent": watches #engineering for deploys; runs post-deploy health checks; trigger "On deploy event".
  - "Daily Pulse": posts daily deploy + incident digest at 7 AM PT; trigger "Daily at 7:00 AM".
  - "PostgreSQL Watch": monitors orders-db-cluster for query regressions and lock contention; trigger "On alert event".
  - "Capacity Review": weekly resource-utilization report across clusters and services; trigger "Weekly · Fridays".
  [product__ai-sre.html.txt]
- Templates: "Deploy health monitor" (watch a channel for deploys; run post-deploy checks), "Daily digest" (roll up daily activity from N channels into a morning summary), "Alert triager" (watch an alert channel; classify and route to the right team), "Resource report" (periodic utilization summary across clusters or services). [product__ai-sre.html.txt]

#### 3.1.4 Telemetry: chat questions and natural-language agent creation

- Chat example in Slack-style UI: user asks "What's going on with checkout-router p99 today? Is it the deploy at 10:14 PT?" The agent replies that drift starts about 2 h after the deploy, p99 steady at about 142 ms through 12:00 PT then about 387 ms; likely candidate "new code path in order-fulfillment.ts hits a slow query at p99 only under load"; error rate and throughput normal. [product__ai-sre.html.txt]
- The user then types "Set up an agent to watch checkout-router latency after every deploy going forward. Alert me if drift >25% within 2h." The reply: "Done. I'll watch every deploy that touches checkout-router ..." and a card "Background agent created: checkout-router latency watch · Triggers on deploy event · Alerts if p99 drift > 25% within 2h". [product__ai-sre.html.txt]
- Claim: "Tells you how your code actually behaves in production directly from Slack, a terminal, or your coding agent." [product__ai-sre.html.txt]

#### 3.1.5 Reporting: operational reports and skills

- Claim: "Handoffs, postmortems, and runbooks written while the investigation is still fresh." [product__ai-sre.html.txt]
- Mockup of a skill editor: Title "deploy-health"; Type "Skill"; Status "Active"; Scope "Reads #engineering, #engineering-log-prod, GitHub Actions"; "Posts to deploy thread"; "Last updated by Maya Lin · 5 days ago". [product__ai-sre.html.txt]
- Skill trigger text (as shown): "Triggered by a deploy notification in #engineering (compare URL, smoke test link, "deploy kicked off"). Post all updates in the deploy thread." [product__ai-sre.html.txt]
- Environment table in that mockup:

| Environment | Type | Log channel | Cluster |
|---|---|---|---|
| dev0 | Pre-prod (staging) | #engineering-log-dev | dev0-cluster |
| app0 | Production | #engineering-log-prod | app0-cluster |
| rocket | Production (dogfood) | #engineering-log-prod | app0-cluster |

  Progression stated: "dev0 → app0 → rocket. Each gates the next." [product__ai-sre.html.txt]
- Conventions shown: deploy tag format `{github_run_id}.{attempt}-{7_char_sha}` (example `24893095514.1-dac7506`); the github_run_id is the dev0 build run, not the prod deploy run. Tone: "Operational. Lead with what broke, what's at risk, what's next." [product__ai-sre.html.txt]
- Pipeline gate: "verify the prod deploy pipeline completed successfully for this deploy tag (Deploy to Cells workflow for app0, Deploy to Rocket from Cells for rocket)." [product__ai-sre.html.txt]
- Unclear: the page does not state whether this skill and environment table is a ResolveAI-internal example or a customer's configuration.

#### 3.1.6 AI SRE page metrics and quotes

- Quote (Angelo Marletta, Coinbase): "...surfaced accurate root causes 73% faster than our teams..." (note 73%, see section 13). [product__ai-sre.html.txt]
- Quote (A.D., Sr. Director of Engineering, Financial Services Company): "Resolve AI makes our junior on-call engineers as effective as our seniors..." and "2x productivity lift". [product__ai-sre.html.txt]
- Quote (D.R., Production Engineering, NoSQL Database): "Literally everybody said Resolve AI is a 'game changer'..." [product__ai-sre.html.txt]
- Quote (anon., Public Consumer Finance Company): correctly identified that errors came from "a single transaction being retried"; gives "the exact method from code that the transactions failed in." [product__ai-sre.html.txt]
- Quote (P.V., Sr. Software Engineer, Mobile Ticketing Marketplace): pinpointed the PR that introduced the bug, event IDs, categories, and how many listings were over a defined rate limit. [product__ai-sre.html.txt]
- Quote (D.W., Engineering Leader, Cloud Security Provider): same root cause as humans "4-5 hours before an incident actually happened." [product__ai-sre.html.txt]

### 3.2 Primary on-call (`primary-on-call.html.txt`)

- Offer page title: "AI On-Call Engineer: $30K in Tokens". Label "Primary On-call · Launch offer". Headline: "Get $30K in ResolveAI tokens. Let ResolveAI hold the pager. Our team handles setup." Bullets: "Shadow first", "Go live on your terms", "No auto-renewal". Line: "Open to qualifying teams. Offer terms apply." [primary-on-call.html.txt]
- Mockup alert card: "ALT-0247 · API P90 latency · orders-db", status "Closed without paging", latency "412ms", "Closed", note "Single internal caller, no customer impact." [primary-on-call.html.txt]
- Operating model, "Closes alerts autonomously and only pages you when needed":
  1. **Handles pages within escalation window**: "Works in the same window as your paging tool. If no decision lands, your engineer is paged." [primary-on-call.html.txt]
  2. **Closes noise, benign, and known patterns**: "Checks each page against live production, mitigates within your guardrails, and closes it." [primary-on-call.html.txt]
  3. **Escalates with proposed fix**: "Pages the right engineer when it is urgent, with the root cause, evidence, and a fix to approve." [primary-on-call.html.txt]
  4. **Fixes issues itself when it's allowed**: "Applies the fix itself where you allow it, with evidence and a full audit trail." [primary-on-call.html.txt]
- Reliability outcomes beyond the page: Cut MTTR on incidents (links to Incident resolution); Discovers underlying issues (Issue remediation); Automates operational tasks ("Custom SRE agents write handoff reports and first-respond to questions and tickets", Task automation). [primary-on-call.html.txt]
- Mockup timeline: "Investigation by ResolveAI · 02:08 · Root cause found · checkout-api"; "ResolveAI is taking your page..."; "ResolveAI in #checkout-oncall · 07:02 · Handled overnight, nothing needed from you"; "Saturday · 1:20 PM Paging". [primary-on-call.html.txt]
- Form, "Get $30K in ResolveAI tokens": fields First name, Last name, Work email (required). Bullets: "Hands-on setup and configuration with our team", "Works with PagerDuty, Grafana, Slack and your stack", "No auto-renewal". [primary-on-call.html.txt]
- Customer quotes on the page:
  - Al Kemner, Head of Reliability & Forward Deployed Engineering: "helps us get to answers faster, share context across on-call rotations..."
  - Bhupesh Patel, Software Engineering Principal Architect: "...closed more than 70% of our paging alerts without waking an engineer, with high accuracy." The company is not named in the quote; it refers to "our CRM Analytics team". [primary-on-call.html.txt]
  - Manu Garg, Principal Engineer: goal is "investigate alerts, help drive the fix, confirm the fix holds, and escalate only when human judgment is needed." [primary-on-call.html.txt]
- Video vignettes (titles only; videos not in folder): "Giving Resolve my 3am pages" (Swarit, MTS, ResolveAI); "I gave Resolve my night shift" (Murali, MTS, ResolveAI); "Now I only get paged when it's real" (Vamsi, MTS, ResolveAI). [primary-on-call.html.txt]
- Offer conditions: see section 10.4 (Terms and Conditions page).

### 3.3 Actions and governance (`product__actions.html.txt`)

- Headline: "ResolveAI takes action to close the loop on production tasks. It finds the right fix, asks for approval where you require it, and records every action." [product__actions.html.txt]
- Where it acts:
  - On-call: "Closes alerts where it can without needing to page every time."
  - Incidents: "Restores services by applying the quickest mitigation path."
  - Deploys: "Stops a bad build before it reaches prod."
  - Day-to-day requests: "Runs what you asked for, and only what policy allows."
  [product__actions.html.txt]
- Tools in scope: "AWS, GitHub, Temporal and LaunchDarkly, and in any MCP server you connect." [product__actions.html.txt]
- Action lifecycle: "Requests an action: the tool and its arguments are fixed when the action is filed." [product__actions.html.txt]
- Policy outcomes: "Blocked never runs. Needs approval waits for a person. Always allow runs on its own." [product__actions.html.txt]
- Enforcement: "Enforced in code. The agent can request an action. It cannot approve one, change the policy or skip review." Rules are "enforced in code before every execution, not through instructions in the prompt." [product__actions.html.txt]
- Approval card: "The card in Slack, Teams or the web app shows the exact change and why. One click runs it." [product__actions.html.txt]
- Credentials: "Use your shared integration, or for GitHub, the approver's own sign-in." "Credentials are never passed to the agent." [product__actions.html.txt]
- Policy hierarchy: each team sets every tool to Blocked, Needs approval or Always allow. "The most specific level applies, in the order task, team, organization and the tool's default. Only an organization admin can make a task less strict than the levels above it." [product__actions.html.txt]
- Unknown tools: "It blocks tools it does not recognize. It treats an MCP tool as a write tool unless it can confirm the tool only reads, and new write tools start at Needs approval." [product__actions.html.txt]
- Failure handling: "ResolveAI records the outcome and retries only an action that was not applied. If the result is partial or unknown, it asks a person to check the target system rather than risk repeating the change." [product__actions.html.txt]
- Audit: "Action History records every action, from the alert or chat that started it to its result, with who approved it and which policy applied." [product__actions.html.txt]
- Rollout: "Each action starts at Needs approval. Teams move an action to Always allow once its record holds up, and back if it causes a problem." [product__actions.html.txt]
- GitHub: "an admin can require the approver's own sign-in, and GitHub records the run under that person's name." [product__actions.html.txt]
- Customer example (Blueground, VP of Engineering as titled on this page): bot traffic up to 50% at peak; Resolve monitors daily, investigates networks, and "pushing the Terraform change that puts a Cloudflare managed challenge in front of them." [product__actions.html.txt]
- Closing claim: "ResolveAI stops at nothing short of the fix." [product__actions.html.txt]

### 3.4 Issues (fix underlying issues)

- Home page: "Fixes recurring issues by finding root problems and giving the production context to coding agents." [home.html.txt]
- Enterprise page: "Recurring problems fixed at the source. ResolveAI maps every alert to an issue. Repeats collapse into one, and the cause gets fixed once." Link "See issue remediation". [enterprise.html.txt]
- Ticket framing: "The same cause returns. Alerts repeat with no problem record." and "ResolveAI works every one. Maps each one to the underlying problem." [enterprise.html.txt]
- Primary on-call page: "Finds patterns across alerts and production, and proposes a fix so they stop recurring." [primary-on-call.html.txt]
- No dedicated Issues page is in the folder. How issues are stored, tracked or closed is not described beyond the statements above. Unclear.

### 3.5 Operational tasks and custom agents

- Home page: "Build custom SRE agents for any automation you need, fully managed for you." [home.html.txt]
- Primary on-call page: "Custom SRE agents write handoff reports and first-respond to questions and tickets." [primary-on-call.html.txt]
- Enterprise page: "Operational tasks" and "ticket work": "ResolveAI takes the first pass on every alert and ticket, and every escalation arrives with the evidence." [enterprise.html.txt]
- "Templates" and "Background agents" are described in section 3.1.3.

### 3.6 Build custom agents (`product__custom-agents.html.txt`)

Headline: "Build custom agents on Resolve AI. Compose Resolve AI primitives into your own agents and existing workflows. Use context, investigation, and remediation without rebuilding them." CTAs: "Get a demo", "See how it works". [product__custom-agents.html.txt]

Three primitives: "Resolve is exposed as MCP, API, and Skills." [product__custom-agents.html.txt]

**Primitive 1, MCP.** Mockup in Claude Code (`~/orders-platform · Claude Code · 110x47`, "Claude Code v2.1.141"):
- User prompt: "I noticed checkout-service has been slow today. Is the CPU utilization high?"
- Tool call shown: `resolve-prod · resolve_query_telemetry (MCP)(service: "checkout-service", window: "today")` → "2 anomalies found".
- Tool call shown: `resolve-prod · resolve_get_investigation (MCP)(canvasId: "01KQHYG…ZQ4F")` → "Status: concluded · 8 evidence items".
- Result (illustrative): root cause "Connection pool exhaustion, not CPU. RDS CPU is ~10% (baseline). All 80 connections on the primary are held by one long-running reporting query (running 8m), blocking new checkout transactions since 14:18 UTC."
- Recommendations: terminate blocking query pid 18472; add `statement_timeout = '30s'` to the reporting-service DB role at `db/roles/reporting.tf:42`; rewrite the aggregation in `report_engine.go:142`.
- Link: "View in Resolve: app.resolve.ai/chat/01KRKY…XQ4F".
[product__custom-agents.html.txt]

Named MCP tools seen on this page: `resolve_query_telemetry`, `resolve_get_investigation`. Other tools are not named in the folder.

**Primitive 2, API.** Mockup Go snippet calling `resolve.Investigations.Create(&resolve.NewInvestigation{...})` for `POST /v1/investigations`. Fields used in the example: `Trigger` ("support-cluster"), `Title`, `Services`, `Context` (map with `ticket_count`, `common_symptom`, `sample_ids`, `first_seen_at`), `Runbook` ("customer-symptom-investigation"). Mockup result: "Triaged · 8s", title "12 customer tickets in 15m: 'can't complete checkout'", tags "support-cluster", "from:support-monitor", "service:checkout-service". [product__custom-agents.html.txt]

**Primitive 3, Skills.** Skills sync from a repo; mockup list:
- `pg-replication-lag` (source `acme-platform/sre-skills · postgres/pg-replication-lag/SKILL.md`; last synced about 18 hours ago).
- `kafka-consumer-lag` (`kafka/kafka-consumer-lag/SKILL.md`).
- `deploy-health-check` (`deploy/deploy-health-check/SKILL.md`).
- `rds-cpu-investigation` (`infra/rds-cpu-investigation/SKILL.md`).
- `oncall-handoff` (authored by Daniel Park, edited 3 days ago).
- `incident-postmortem` (authored by Maya Lin, edited 9 days ago).
[product__custom-agents.html.txt]
- Claim: "Resolve consumes the runbooks, internal tools, and tribal knowledge your team has already built." [product__custom-agents.html.txt]
- The repo names (`acme-platform`) look like placeholders; the page does not say so.

Workflow section: "Call Resolve from Slack, your CLI, your IDE, or another agent." [product__custom-agents.html.txt]

Recent updates on this page:
- May 2026: "MCP server beta. Call Resolve AI from any MCP-compatible client."
- April 2026: "Public API. Programmatic access to Resolve AI primitives."
[product__custom-agents.html.txt]

FAQ (custom agents):
- "Resolve exposes three composable primitives: MCP, API, and Skills... Most teams begin with MCP." [product__custom-agents.html.txt]
- "How do agents access internal tools? Through your existing auth and permissions." [product__custom-agents.html.txt]
- "Is this only for technical teams? The custom agent layer is for engineers. The agents you build with it work for everyone you support." [product__custom-agents.html.txt]
- Security model: "The same as the rest of Resolve: read-only by default, scoped action permissions, and an audit log on every call." [product__custom-agents.html.txt]
- "Can I run Resolve fully self-hosted? Talk to us. We support several deployment models depending on your environment." [product__custom-agents.html.txt]

### 3.7 Code with production context (`product__code-with-production-context.html.txt`)

Headline: "Debug across your entire production stack." Sub: "Understand what's happening across code, infrastructure, telemetry, and knowledge when you're shipping features, resolving incidents, or planning changes." [product__code-with-production-context.html.txt]

Three usage claims:
- "Build with confidence: understand how your changes will interact with traffic, infrastructure constraints, and dependencies before they reach production."
- "Investigate anomalies: trace problems to root cause through conversation. AI agents investigate on your behalf, whether it's an active incident or a hunch worth following."
- "Make informed decisions: get production context during planning, cost optimization, security analyses, or architectural reviews."
[product__code-with-production-context.html.txt]

"AI for building on prod" 5-step flow:
1. Understand how the system actually works: "Maps architecture, request flows, and traffic patterns across your services." Sub-bullets: traces current system design and dependencies; maps service dependencies and runtime behavior; identifies existing patterns and conventions.
2. Identify technical realities and limitations: evaluates performance constraints; analyzes scaling considerations; identifies potential failure modes.
3. Make architectural choices grounded in your context: provides multiple implementation options; explains tradeoffs; recommends based on your constraints.
4. Get step-by-step implementation guidance: generates code snippets and creates PRs; recommends configuration changes; identifies libraries and tools.
5. Ensure safe deployment to production: highlights what could break; recommends monitoring to add; suggests rollout strategy.
[product__code-with-production-context.html.txt]

Pre-built examples: "Kafka onboarding" (onboarding into kafka clusters, their infra, and health used in production); "Build a rate limiter" (designing a multi-tenant rate limiter with production context); "Kubernetes onboarding" (understanding k8s cluster infrastructure and resource allocation). [product__code-with-production-context.html.txt]

### 3.8 Infra cost optimization (`product__ai-for-cost-optimization.html.txt`)

- Headline: "Infra cost optimization. Use production context to discover hidden opportunities to right-size your infrastructure and cut costs." [product__ai-for-cost-optimization.html.txt]
- Capability list: Discovery (searches and inventories resources); Utilization analysis (metrics vs allocated capacity); Pattern identification (logs, metrics, traces for bottlenecks and waste); Code context (reviews infrastructure-as-code and configuration); Trend analysis (usage over time for right-sizing). [product__ai-for-cost-optimization.html.txt]
- "A single prompt to discover savings": compare actual usage against configured resources. [product__ai-for-cost-optimization.html.txt]
- Kubernetes resource optimization: compare actual CPU and memory against requests and limits; find over-provisioned pods; find pods with missing limits or frequent OOMKills and restarts; analyse node utilisation for consolidation. [product__ai-for-cost-optimization.html.txt]
- AWS resource intelligence: inventory EC2 instances, RDS databases, S3 buckets, Lambda functions "and more"; detect idle or stopped resources, unattached volumes, old snapshots; identify over-provisioned instance types, sizes, storage; review CloudTrail events "to understand who created resources and how long they have been running". [product__ai-for-cost-optimization.html.txt]
- Storage optimization: audit Kubernetes Persistent Volume Claims and sizes; review S3 bucket inventory and sizes for lifecycle policies or storage class changes; identify storage hotspots. [product__ai-for-cost-optimization.html.txt]
- No prices, savings percentages or customer cost numbers appear on this page.

### 3.9 Industry page: AI for Financial Systems (`industries__financial-services.html.txt`)

- Headline: "AI for Financial Systems. Resolve incidents, optimize costs, and code with production context." [industries__financial-services.html.txt]
- Three use areas:
  - **AI SRE** ("Maintain resilient systems"): investigates alerts across code, infrastructure, telemetry; "Returns root cause with evidence and remediation for payment, trading, and transaction flows with an audit ready timeline." [industries__financial-services.html.txt]
  - **Cost optimization** ("Reduce waste, increase margins"): analyse usage, spend, and telemetry volume across Kubernetes, cloud, and observability tools. [industries__financial-services.html.txt]
  - **Code with prod context** ("Ship faster with lower change risk"): "Link changes to live traffic, errors, and dependencies so that fixes are grounded in production and high-risk releases are caught before they ship." [industries__financial-services.html.txt]
- Quote (Angelo Marletta, Staff Software Engineer, here titled "Staff Software Engineer"): "...surfaced accurate root causes 72% faster..." [industries__financial-services.html.txt]
- Resources: "AI for prod" strategy guide; "AI SRE Buyers Guide" ("practical framework for evaluating AI SRE platforms... in regulated environments"). [industries__financial-services.html.txt]
- Events: "How Coinbase Delivers 10x Engineering using AI for Prod" (online, "Watch now"); "Fireside Chat: How FinServ Companies Optimize Cost with AI for Prod" (online, January 22, 2026, register). [industries__financial-services.html.txt]
- Callout: "Tired of dashboard hopping? Get to root cause in 6 minutes, not 60." [industries__financial-services.html.txt]

## 4. Enterprise page and deployment (`enterprise.html.txt`)

### 4.1 Enterprise positioning

- Headline: "10x faster resolutions on every alert and ticket." Sub: "Superhuman SREs take the first pass on every L1 alert and ticket, resolving routine work at frontier quality, latency, and cost." CTAs: "Talk to us", "Build your business case". [enterprise.html.txt]
- Headline quote (Sandeep Contractor, titled "Managing Director, Hybrid Infrastructure Engineering" on this page, MSCI): "ResolveAI has fundamentally reversed on-call for MSCI from human-led, AI-assisted to AI-led, human-assisted." [enterprise.html.txt]
- Stat: "4 hrs to 14 min average time to root cause, 17x faster." (The MSCI story presents 14 minutes as one incident; see section 13.) [enterprise.html.txt]

### 4.2 Shared context model (Live Production Graph and Hivemind)

- "ResolveAI sits on top of the tools you already run and joins observability, code, and infrastructure into one live picture of production." [enterprise.html.txt]
- Consumers of the shared context: On-call engineers, SREs, Developers, Support, ResolveAI agents. [enterprise.html.txt]
- Context layer named "One shared context, with Live Production Graph and Hivemind." Contents listed: Topology; Live state; Changes; Incident history; Team knowledge. [enterprise.html.txt]
- Connected stack: Observability, Code, Infrastructure, Coding agents. Framing: "Connected, never replaced." [enterprise.html.txt]
- Other pages describe the same two components: Live Production Graph "built live from traces, logs, metrics, deploys, and code"; Hivemind "a shared brain across thousands of SRE agents, so no investigation starts from zero." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Incidents page: "Hivemind and the Production graph carry the context." [product__incidents.html.txt]
- The folder does not describe how the Live Production Graph or Hivemind store or query data. They are named as platform components only.

### 4.3 Ticket-queue and hand-off framing

- "Today": most tickets need no action; the same cause returns with no problem record; real problems miss the queue and customers find them first. [enterprise.html.txt]
- "With ResolveAI": "Every alert and ticket, as it arrives. ResolveAI works every one. Maps each one to the underlying problem." Outcomes: routine work resolved ("Closed with a written reason"); repeats fixed at the source ("Linked to one problem"); "The rest to the right team (sent with the evidence attached)." [enterprise.html.txt]
- Current hand-off chain described as: alert fires in a tool → event management routes it → a ticket opens → L1 triages the queue → L2 investigates → SRE and app team fix it. Stated as "Five hand-offs." [enterprise.html.txt]
- With ResolveAI: "One owner. Every alert and ticket uses every tool directly. Paged only when needed, with the evidence and a fix." "Resolution takes minutes." [enterprise.html.txt]
- Three product claims on the page: "Connect, don't consolidate", "Every source at once" (metrics, logs, tickets and code worked in parallel), "One view for each problem". [enterprise.html.txt]

### 4.4 Team role changes claimed

- On-call: "ResolveAI clears after-hours alerts without waking an engineer. On-call stops being a pager, and engineers are paged only when judgment is needed." [enterprise.html.txt]
- SRE: "Investigations and repeat toil shrink... SREs own SLOs and reliability architecture." [enterprise.html.txt]
- L1 and L2: "ResolveAI takes the first pass on every alert and ticket, and every escalation arrives with the evidence. L1 and L2 move from the queue to owning fixes." [enterprise.html.txt]

### 4.5 Four-step adoption model

1. **Connect**: "ResolveAI reads alerts, tickets, and telemetry. Credentials stay in your environment." [enterprise.html.txt]
2. **Shadow mode**: "ResolveAI shows what it would do on every alert. Production stays untouched." Stated as coming first. [enterprise.html.txt]
3. **Approve**: "Your teams approve each action. Every decision carries its evidence." [enterprise.html.txt]
4. **Delegate**: "You choose which routine work ResolveAI handles on its own, team by team." [enterprise.html.txt]

### 4.6 Enterprise security and governance list

- Every call audited. Personal data redacted. Access scoped by team and repository. SAML SSO, RBAC, admin controls. Data isolated to your organization. Customer-managed keys. Data residency and retention controls. Your data never trains models for others. [enterprise.html.txt]
- Note: the pricing plan matrix shows customer-managed encryption keys and data residency as absent from Standard and Enterprise (section 5.6). See section 13.

### 4.7 Deployment options (enterprise page)

| Option | Description (as printed) | Source |
|---|---|---|
| Your cloud, customer managed | "no standing ResolveAI access" | [enterprise.html.txt] |
| Multi-tenant | "ResolveAI's cloud, logically isolated, content encrypted at rest" | [enterprise.html.txt] |
| Single tenant | "a dedicated AWS account run by ResolveAI, with your KMS keys" | [enterprise.html.txt] |
| Your cloud, ResolveAI managed | "content stays in your VPC" | [enterprise.html.txt] |

Also listed as generic claims: "No external training: your data never trains models for others." Page says "Read about security" and "Talk to us" for other models. [enterprise.html.txt]

### 4.8 Value claims on the enterprise page

- "Best value per token: the highest quality tokens for production work, at the best price." [enterprise.html.txt]
- "Predictable pricing, known upfront: One rate card for your entire stack. No charge per seat, service, or volume of data." [enterprise.html.txt]
- "Spend you can see and cap: live cost on every run, with a limit per run and a monthly cap per team." [enterprise.html.txt]

### 4.9 Other security and deployment statements (vendor)

- Security page link: "Read about security" (home, customer pages). The security page itself is not in the folder.
- Rollout claim: "Shadow mode comes first, so your teams see every call before ResolveAI makes one." [enterprise.html.txt]

## 5. Pricing and plans (`pricing.html.txt`)

### 5.1 Pricing headline and rate-card basics

- "Highest quality token for the lowest price." Sub: "ResolveAI routes every step to the best fit for quality, latency, and cost." [pricing.html.txt]
- Prices are US dollars per million tokens, list, excluding tax, "November 2026". "When our published rates fall, you get the lower rate." [pricing.html.txt]
- Two model families are listed: **Resolve Pro** and **Resolve Pro Fast**. [pricing.html.txt]

### 5.2 Token rate tables

Set 1 (labelled "Standard" by the tab order; see caveat in section 0):

| Model | Input | Output | Prompt caching write | Prompt caching read |
|---|---|---|---|---|
| Resolve Pro | $4 | $20 | $5 | $0.20 |
| Resolve Pro Fast | $12 | $60 | $15 | $0.60 |

Descriptions: Resolve Pro, "Frontier quality, priced for everyday workloads." Resolve Pro Fast, "For incidents and paging alerts, when every minute to a root cause counts." [pricing.html.txt]

Set 2 (second table; attributed to "Enterprise" by order and by the Enterprise tab label, inferred):

| Model | Input | Output | Prompt caching write | Prompt caching read |
|---|---|---|---|---|
| Resolve Pro | $6 | $30 | $7.50 | $0.30 |
| Resolve Pro Fast | $18 | $90 | $22.50 | $0.90 |

[pricing.html.txt]

### 5.3 Typical cost per run (median, at Standard rates)

| Run type | Resolve Pro | Resolve Pro Fast |
|---|---|---|
| Interactive session | $1.85 | $4.72 |
| Page | $6.90 | $20.63 |
| Task | $0.95 | $2.84 |
| Incident | not shown ("—") | $193.64 |

Footnote: "By default, incidents run on Resolve Pro Fast. Typical costs are medians; your cost depends on the work, and every run shows its cost live." [pricing.html.txt]

### 5.4 Comparison with other models (per million tokens)

Standard table:

| Model | Input | Output | Cache write | Cache read |
|---|---|---|---|---|
| Pro | $4 | $20 | $5 | $0.20 |
| Pro Fast | $12 | $60 | $15 | $0.60 |
| Claude Opus 5.5 | $4 | $20 | $5 | $0.20 |
| Claude Fable 5.2 | $8 | $40 | $10 | $0.20 |
| GPT-6.2 Astra | $8 | $40 | $10 | $0.40 |
| Claude Fable 5.2 fast | $16 | $80 | $20 | $0.40 |
| GPT-6.2 Astra fast | $16 | $80 | $20 | $0.80 |

Enterprise-labelled table (inferred, see above):

| Model | Input | Output | Cache write | Cache read |
|---|---|---|---|---|
| Pro | $6 | $30 | $7.50 | $0.30 |
| Pro Fast | $18 | $90 | $22.50 | $0.90 |
| Claude Opus 5.5 | $4 | $20 | $5 | $0.20 |
| Claude Fable 5.2 | $8 | $40 | $10 | $0.20 |
| GPT-6.2 Astra | $8 | $40 | $10 | $0.40 |
| Claude Fable 5.2 fast | $16 | $80 | $20 | $0.40 |
| GPT-6.2 Astra fast | $16 | $80 | $20 | $0.80 |

Competitor prices are list prices as printed; the page does not say how they were verified. Footnote: "Cache write is the shortest retention each provider offers." [pricing.html.txt]

Headline comparison claims (vendor):

- "50% less than Claude Fable 5.2 and GPT-6.2 Astra: $4 input and $20 output, against $8 and $40. The same price as Claude Opus 5.5, with better quality." [pricing.html.txt]
- "25% less than the fast modes: $12 input and $60 output, against $16 and $80." [pricing.html.txt]
- "2× faster to the coding agents' best pass rate. Answers in minutes, updates as the investigation continues." Pass-rate definition: "share of runs whose RCA scores at least 0.8 against a verified reference, a threshold we calibrated with expert SREs." Link "Inside the Resolve agentic system". [pricing.html.txt]
- Headline: "Lower price per token, and more incidents solved." [pricing.html.txt]

### 5.5 Plans

**Standard**: "Pay-as-you-go, for teams getting started." [pricing.html.txt]
- Access to all products: On-call, Issues, Incidents, scheduled tasks and live dashboards.
- Usage at the published rates.
- Up to 100 users and 5 integrations.
- Spend limits and live cost per investigation.
- Monthly credit card billing without a commit.

**Enterprise**: "For many teams that need more control and governance." Everything in Standard, plus:
- SAML/OIDC SSO, SCIM provisioning and audit logs.
- Team spend limits, chargeback and usage analytics.
- Alert hygiene and team reliability reports.
- Priority support and custom data retention.
- Early access to new products and models.
[pricing.html.txt]

**Custom**: "Run ResolveAI in your own environment, deployed to your requirements." Everything in Enterprise, plus:
- Single-tenant deployment.
- Use your own encryption keys.
- Deploy in your VPC.
- Data residency.
- Forward-deployed engineers.
[pricing.html.txt]

### 5.6 Feature matrix (`pricing.html.txt`, "Compare features across plans")

Table columns are Standard, Enterprise, Custom. The source is flat text, so the cell values are inferred as follows: a single dash after a row label means "not in Standard"; two dashes mean "not in Standard or Enterprise"; a row with no dash has an icon in the source (not captured), and Standard and Enterprise are not separated in that case.

| Row | Standard | Enterprise | Custom |
|---|---|---|---|
| Products: Alert investigations, Issues, Incidents, Chat, Scheduled tasks, Live dashboards, Shareable reports | included (icons, per plan text) | included | included |
| Users | up to 100 | unlimited | unlimited |
| Integrations | up to 5 | unlimited | unlimited |
| Live cost per investigation and spend limits | included (no dash) | included | included |
| Early access to new products and models | not included | included | included |
| SAML/OIDC SSO | not included | included | included |
| SCIM provisioning | not included | included | included |
| Role-based access control | not included | included | included |
| Audit logs | not included | included | included |
| Custom data retention, PII redaction | not included | included | included |
| Team spend limits | not included | included | included |
| Chargeback by team | not included | included | included |
| Usage analytics | not included | included | included |
| Alert hygiene report | not included | included | included |
| Team reliability reports | not included | included | included |
| Priority support | not included | included | included |
| Forward-deployed engineers | not included | not included | included (inferred) |
| Customer-managed encryption keys | not included | not included | included (inferred) |
| Data residency | not included | not included | included (inferred) |
| Hosted in | ResolveAI's cloud | ResolveAI's cloud | Single-tenant or your VPC |
| Resolve Units (1 RU = $1) | Pay as you go | Annual commitment | Annual commitment |
| Payment | Credit card | Invoice | Invoice |

Source: [pricing.html.txt]

### 5.7 Billing model

- Step 1, "Buy Resolve Units: 1 RU = $1 of usage, prepaid." [pricing.html.txt]
- Step 2, "ResolveAI does the work: investigates an alert or incident, answers a chat or runs a task." [pricing.html.txt]
- Step 3, "Priced by tokens: everything the AI reads and writes, at your model's rate. You see each investigation's cost live." [pricing.html.txt]
- Step 4, "Units drawn down: only usage draws from your balance." [pricing.html.txt]
- Conflict: the same page says Standard is "pay-as-you-go" with "monthly credit card billing without a commit", while the billing steps say units are "prepaid". See section 13.

### 5.8 Pricing FAQ

- What is a token? "About three quarters of a word." [pricing.html.txt]
- What is a Resolve Unit? "One RU equals $1 of usage at the published token rates." Buy up front; work draws them down. [pricing.html.txt]
- How do drawdowns work? "On Standard you pay as you go. On Enterprise and Custom you commit to an annual amount of Resolve Units." [pricing.html.txt]
- Can I control spend? "Set a spend limit on every run, and a monthly cap for your whole organization and for each team. A run that hits its limit pauses for a person to approve more." [pricing.html.txt]
- Limits: "Standard includes up to 100 users and 5 integrations. Enterprise and Custom have no limit on users or integrations." [pricing.html.txt]
- Which models: "Resolve Pro for everyday workloads, and Resolve Pro Fast for incidents and paging alerts... Resolve SRE-1, trained by ResolveAI Labs for production work, is coming soon. You choose a model family for each alert rule, chat or task." [pricing.html.txt]
- Background work: "Background work such as alert investigations and scheduled tasks is usage like any other, priced by the tokens it uses. Your spend limits and team caps apply to it, and every run shows its cost." [pricing.html.txt]
- Payment: "Standard is billed monthly by credit card, with no commitment. Enterprise and Custom are invoiced against an annual commitment. You can also buy through AWS Marketplace with your existing AWS agreement." [pricing.html.txt]
- Footer: "Prices in US dollars, excluding tax. Rates are list prices per million tokens. When our published rates fall, you get the lower rate." [pricing.html.txt]

### 5.9 Marketplaces

- AWS Marketplace: "Use your existing AWS agreement." [pricing.html.txt]
- Also available as plugins for Slack, Cursor, Anthropic and OpenAI. [pricing.html.txt]

## 6. Labs, models and agentic system

### 6.1 ResolveAI Labs (`labs.html.txt`)

- Mission: "Enable AI systems to safely and reliably operate the world's production software." [labs.html.txt]
- "Introducing ResolveAI SRE-1. SRE-1 is a 27B model trained with reinforcement learning to find the root cause for production alerts. On 49 difficult live production cases, our configurations dominate the Pareto frontier of pass rate against cost." [labs.html.txt]
- Staffing: Researchers ("advancing reasoning, post-training, reinforcement learning, evaluation, and agent systems"); systems engineers ("including the co-creators of OpenTelemetry"); customers. [labs.html.txt]
- Research focus areas:
  - **Domain-specific models**: causality, time, investigation, tool use, verification; improving quality, latency and inference efficiency together.
  - **Learning environments**: simulated, synthetic and replayable production environments, "including failures that are too rare, sensitive, or ephemeral to reproduce from real-world data."
  - **Taking actions safely**: "We cover not only read-only investigations, but also potentially risky actions such as mitigating incidents and performing operational tasks."
  - **Evaluation and verification**: verifier models, reward systems, loss analysis; "establishing performance benchmarks without clean ground truth."
  [labs.html.txt]
- Autonomy ladder (as printed):
  - **AI-assisted**: AI supports investigations; engineers direct the workflow.
  - **Human-in-the-loop**: "AI takes greater ownership... proposing actions while humans approve consequential decisions. This can become fully automatic as we earn trust."
  - **Human-on-the-loop**: "AI systems that operate continuously within defined policies and guardrails, while humans set objectives, govern boundaries, and step in for exceptions." This is stated as a goal ("We're working toward").
  [labs.html.txt]
- CTAs: "Read the announcement", "Join the lab". [labs.html.txt]

### 6.2 SRE-1 model (`labs__sre-1.html.txt`)

- Title: "SRE-1: Frontier Incident Investigation from a 27B Model." Dated "ResolveAI Labs · 18 November 2026." Technical report link present; body not in folder. [labs__sre-1.html.txt]
- "SRE-1 is a 27B model trained with reinforcement learning to find the root cause of production incidents." [labs__sre-1.html.txt]
- Pass rate definition here: "the share of runs in which LLM judges score the causal chain at least 0.8 against a reference chain, a threshold we calibrated with on-call engineers." [labs__sre-1.html.txt]
- Behaviour: "SRE-1 investigates in your environment, working backwards from an alert or issue to find the root cause. It searches through hundreds of tools and integrations to produce a cited causal chain, explaining all steps from the root cause to what triggered the alert." [labs__sre-1.html.txt]
- Why production is hard for agents (page's four points):
  - "Incidents have a huge search space: thousands of codebases, petabytes of telemetry, hundreds of tool calls per investigation."
  - "Cannot easily verify with tests: most alerts get no postmortem, and some incidents have several root causes, or none known."
  - "Evidence expires in weeks: telemetry ages out within weeks, so incidents worth evaluating are rare and short-lived."
  - "Environments leak answers: by evaluation time, the fix is recorded in commits, tickets and chat that the model could read."
  [labs__sre-1.html.txt]
- Training environments:
  - Live incidents: "From our own production, labeled for re-investigation."
  - Incident replays: "Telemetry from our own production, recorded while an incident is live, then replayed so new queries still get answers."
  - Synthetic environments: "Built by agent teams, with services, simulated traffic and fake vendors."
  - Licensed environments: "Systems from external vendors."
  - Offline synthesis: "Reaching the root cause from only the saved evidence of an earlier investigation."
  [labs__sre-1.html.txt]
- Quotes (vendor-chosen endorsements):
  - Vivek Raghunathan, SVP of Engineering, Snowflake: "We are proud to have supported ResolveAI as the first design partner for Snowflake Cortex Training, which they used to build SRE-1."
  - Misha Kuperman, Chief Reliability Officer and GM, Zscaler: "...we see significant opportunity to work with ResolveAI to improve reliability for our customers." Zscaler is described as protecting "more than 50% of the Fortune 500". [labs__sre-1.html.txt]
- Claimed headline: "SRE-1 dominates the Pareto frontier." [labs__sre-1.html.txt]
- Explore-the-run links (titles only): "SRE-1: A 27B Model for Production Investigations | ResolveAI Labs" (paper stub), "SRE-1: A 27B Model..." pages. [labs__sre-1.html.txt, labs__sre-1__paper.html.txt]

### 6.3 Inside the Resolve agentic system (`labs__agentic-system.html.txt`)

- Headline: "Our automated evals, harness and inference-time compute let Resolve stay at the frontier." [labs__agentic-system.html.txt]
- "Resolve vs. DIY agents" with the same pass-rate definition ("RCA scores at least 0.8 against a verified reference, a threshold we calibrated with expert SREs"). [labs__agentic-system.html.txt]
- Scaling evals: "Resolve returns a causal chain from alert to root cause, with evidence at every step. Our automated evals pipeline continuously turns incidents from each environment into new eval cases, each scored against a reference built by multiple agents." [labs__agentic-system.html.txt]
- Inference-time optimisations: "Our evals-driven research in agentic orchestration lets Resolve get more from the same model through inference-time optimizations." [labs__agentic-system.html.txt]
- Harness: "Resolve's harness adds the organization's context, safe read-only access to live systems, and an agent team that keeps users informed." [labs__agentic-system.html.txt]
- Autonomous remediation: "Resolve will recommend, apply, verify and monitor fixes in production." Tense is future; no status given. [labs__agentic-system.html.txt]
- Verifier: "A verifier that checks every hypothesis against production evidence before anything is reported." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Evals before shipping: "Evals that score every change to the agents before it ships, with new models folded in within about a day." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Model-level claim: "SRE-1, our own model, trained in simulated production environments and matching frontier models on hard cases at a fraction of the cost." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Parallelism: "Massively parallel reasoning, many investigators chasing hypotheses at once, each on the model that fits its job." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Gametime customer describes a new "coordinated team" design: agents pursue independent threads across logs, metrics, traces and code at once, and "another agent that independently re-runs the same queries to reproduce the team's conclusions before standing behind them", plus a "workbench" where users co-work with agents in real time and steer hypotheses. Vendor-described feature, not on a product page. [customers__gametime.html.txt]
- Reflective learning: "Every simulated case is scored and is used by Resolve to learn and improve." [home.html.txt]
- Knowledge and guidance: "Guidance files: structured operational knowledge that you load into Resolve AI about your specific environment." Used for noise rules, degraded-but-acceptable services, and revenue-critical users and transactions. [customers__gametime.html.txt]
- Continuous learning claim: "Resolve AI sharpens its reasoning with each incident and interaction." Also "Unified Knowledge: continuously maps services, infrastructure, change history, and even tribal knowledge into a real-time temporal knowledge graph." [customers__global-nosql.html.txt]
- Pricing link: "Inside the Resolve agentic system" link used from pricing. [pricing.html.txt]

### 6.4 Model choice and routing

- "Resolve Pro" and "Resolve Pro Fast" are the two family names on the pricing page. [pricing.html.txt]
- Routing claim A: "ResolveAI routes every step to the best fit for quality, latency, and cost." [pricing.html.txt]
- Routing claim B: "Picks the best model for every task optimizing quality and cost. New models are incorporated immediately." [home.html.txt]
- User choice claim: "You choose a model family for each alert rule, chat or task." [pricing.html.txt]
- Incidents and paging default: "By default, incidents run on Resolve Pro Fast." [pricing.html.txt]
- Conflict between routing claim A/B and the user-choice statement. See section 13.
- SRE-1 status: "Resolve SRE-1, trained by ResolveAI Labs for production work, is coming soon." [pricing.html.txt]. Meanwhile [about-us.html.txt] lists the SRE-1 press release dated 18 Nov 2026, and [labs__sre-1.html.txt] is also dated 18 Nov 2026. See section 13.
- Models named as comparison, not as Resolve options: Claude Opus 5.5, Claude Fable 5.2, Claude Fable 5.2 fast, GPT-6.2 Astra, GPT-6.2 Astra fast. [pricing.html.txt]
- Mentioned as coding agents in comparison: Codex and Claude Code. [home.html.txt, integrations__claude.html.txt, integrations__codex.html.txt]

## 7. Integrations

### 7.1 Integration library and model (`integrations.html.txt`)

- Headline: "AI agents that work with your prod. Easily connect Resolve AI with your observability, infra, code, and custom tools using MCP, APIs, and webhooks." [integrations.html.txt]
- Library filter categories: All, Code, Chat, Project Management, Security, Knowledge, Search. [integrations.html.txt]
- Names shown in the library (as printed, 62 entries including "custom-tool"; a "View more" control is present so the list may be partial): Grafana, Kubernetes, Datadog, Github, Splunk, Amazon Web Services, custom-tool, Prometheus, Kloudfuse, Slack, Amazon Cloudwatch Omni, Chronosphere, Claude, Codex, Cursor, Notion, Elastic, Dynatrace, Google Cloud, OpenSearch, Victoria Metrics, Scalyr, Honeycomb.io, Sumo Logic, Atlassian, Logz.io, Sentry, new relic, Linear, PagerDuty, ServiceNow, DNS, snowflake, Confluence, GitLab, Microsoft Teams, bitbucket, Okta, Microsoft Entra, Rippling, argo, Argus, Backstage, Clickhouse, Grafana Pyroscope, Humio, Solarwinds, Upwind, Wavefront, Logzilla, Webex, temporal, Microsoft Azure, Azure DevOps, Buildkite, glean, Jenkins, Opsgenie, launchdarkly, zendesk, cloudflare, rapid7, terraform, satsig. [integrations.html.txt]
- Incident page says "60+ integrations". [product__incidents.html.txt]
- Feature cards:
  - Connect your way: "Flexible options with MCP, APIs, and Webhooks to add tooling."
  - BYO custom tooling: "Plug into custom tools, feature flags, or bespoke systems for change events."
  - Only data that matters: "Logs, traces, metrics, events, infra, and code. That's it."
  - Tightly scoped permissions: "Read-only access to the minimum data needed to understand, reason, and act with confidence."
  - Advanced control: "Token or API keys for auth and encrypted and private connections."
  - Data redaction: "No PII, PHI, or sensitive data. Minimal data required to deliver value - redaction is quick and easy."
  [integrations.html.txt]
- Marketplace entries: AWS Marketplace ("Use your existing AWS commit to start, including right inside of Amazon Cloudwatch Omni") and Slack Marketplace ("Add Resolve AI to your Slack experience in a few clicks"). [integrations.html.txt]
- Request form: "Need another integration to get started? Share your integration requirements here." [integrations.html.txt]

### 7.2 Resolve Satellite (in-network component; described in the Kubernetes and AWS pages)

- Installs via Helm. Chart reference: `oci://registry-1.docker.io/resolveaihq/satellite-chart`. Values file: `resolve-values.yaml`. CDK8s is also supported. [integrations__kubernetes.html.txt]
- Connects to a cluster "through a secure, encrypted channel. Your credentials stay inside your infrastructure at all times." [integrations__kubernetes.html.txt]
- Needed for: on-premises observability tools and Kubernetes cluster monitoring. Not needed for Datadog (API-key connection). [integrations__datadog.html.txt]
- Needed for AWS environments behind a private VPC: "the Resolve Satellite proxies CloudWatch queries securely from within your infrastructure." It "must be installed before configuring the AWS integration via this method." [integrations__aws.html.txt]
- Operation: "read-only mode", "zero impact on your API servers"; "supports both vertical and horizontal scaling"; "load balancing managed automatically by Resolve AI's backend." [integrations__kubernetes.html.txt]
- Upgrades: rolling upgrades with `helm upgrade`; "rolling back to the previous version takes a single command." [integrations__kubernetes.html.txt]
- Redaction at the Satellite: "Sensitive values are redacted at the Satellite before transmission." [integrations__kubernetes.html.txt]
- Multiple clusters: one Satellite can connect to multiple clusters "as long as the kubeconfig is supplied within the secret value"; the Kubernetes secret's `stringData` field accepts plain text which is base64-encoded automatically. [integrations__kubernetes.html.txt]
- Ingest tokens: created in the Resolve UI under "Ingest Tokens"; "For production, store the token in a Kubernetes secret or an external secrets manager such as AWS Secrets Manager, Azure Key Vault, or HashiCorp Vault." [integrations__kubernetes.html.txt]
- Verification: "Check the Kubernetes Integrations page in the Resolve AI UI to confirm the Satellite is connected." [integrations__kubernetes.html.txt]
- Gametime connected Kubernetes via Satellite and wired Argo for event sourcing, Grafana Loki for logs, Slack, and Datadog. [customers__gametime.html.txt]

### 7.3 Kubernetes (`integrations__kubernetes.html.txt`)

- Headline: "Resolve AI continuously monitors your Kubernetes clusters through the API server, building a comprehensive, up-to-date model of your infrastructure by tracking pods, services, deployments, jobs, and more across targeted namespaces with zero impact on your API servers." [integrations__kubernetes.html.txt]
- Investigation patterns:
  - Pod failure: "Every CrashLoopBackOff, OOMKill, or failed readiness probe carries a signal."
  - Deployment change correlation: correlates rollouts with error or latency spikes.
  - Node and resource pressure: monitors node conditions and "which workloads are affected downstream".
  - Automatic service dependency mapping: "DNS-level visibility to map how your services interact in real time, without requiring instrumentation or manual configuration."
  - Workload health: replica counts, HPA events, restarts, job failures "treated as context".
  [integrations__kubernetes.html.txt]
- Data read: pod status, deployment events, node conditions, ConfigMaps, jobs, custom resources, namespace config, service topology. "Raw cluster data is never stored or retained by Resolve AI." [integrations__kubernetes.html.txt]
- Access: "fully read-only mode, with get, list, and watch scoped to the resource types and namespaces you allow." [integrations__kubernetes.html.txt]
- ClusterRole resource types (from the FAQ): Core: ConfigMaps, Events, Namespaces, Nodes, Pods, Services. Workload controllers: DaemonSets, Deployments, ReplicaSets, StatefulSets. Storage: PersistentVolumes, PersistentVolumeClaims, StorageClasses. Batch: Jobs, CronJobs. Custom resources: ArgoRollout, Istio VirtualService, Istio Gateway. "No exec, create, delete, or patch permissions are required. A sample RBAC manifest is included in the setup guide." [integrations__kubernetes.html.txt]
- Namespace scoping: `namespaceIncludeList` in the Satellite values file, for example production, staging, monitoring. [integrations__kubernetes.html.txt]
- Setup steps (4): 01 Generate an ingest token in the Resolve UI (Ingest Tokens). 02 Create `resolve-values.yaml` with ingest token, cluster name, environment. 03 `helm install resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart --values resolve-values.yaml`. 04 Verify on the Kubernetes Integrations page. [integrations__kubernetes.html.txt]
- Stated limits: none on cluster count in the FAQ beyond the multi-cluster kubeconfig rule.

### 7.4 Datadog (`integrations__datadog.html.txt`)

- Headline: "Resolve AI connects directly to your Datadog environment to reason over that data during investigations." [integrations__datadog.html.txt]
- Investigation capabilities: alert triage and noise reduction; root cause correlation (metrics, APM traces, logs to infrastructure events); deployment impact detection via custom deployment events; SLO and service health; load test and scheduled event awareness (checks dashboards for load tests before treating a spike as an incident); cross-stack investigation. [integrations__datadog.html.txt]
- Data scope: Metrics, Logs, APM traces, Alerts, Dashboard data, Host tags. [integrations__datadog.html.txt]
- Storage claim: "Resolve AI does not store raw Datadog data. Queries run during active investigations, and API credentials are stored securely within your infrastructure and never transmitted to Resolve AI's cloud." [integrations__datadog.html.txt]
- Capability list (vendor): metrics ingestion; log querying; APM trace correlation; alert webhook ingestion; custom event ingestion ("queries your Datadog event stream for deployment and infrastructure events in the incident window"); dashboard awareness; sensitive data redaction ("Configurable JSON path redaction masks PII and sensitive field values before data is used in investigations."). [integrations__datadog.html.txt]
- Connection: "Datadog connects via API key with read-only access. You can set up the integration through the Resolve AI UI, through the Satellite configuration, or both." [integrations__datadog.html.txt]
- Setup steps:
  1. Create an API key and an App key in Datadog. "For each one, click + New Key, name it resolve, click Create Key, and copy the value."
  2. In Resolve, open the Datadog integration, click Add Connection, enter a name (example "Datadog-Main"). Leave Environments blank for all environments, or list specific ones. Paste API key and App key, enter site domain (example `datadoghq.com` or `datadoghq.eu`), optionally enable Sensitive Data Redaction, turn on "Service Map Enabled", click Save.
  3. Optional: supply credentials in the Satellite configuration file.
  4. Alert webhooks: open the Datadog integration in Resolve, click Edit, under Webhooks click + to create a token named `Monitors`, save. In Datadog open the Webhooks Integration, click + New, copy fields from the Resolve config page. Open each monitor, Edit, add `@webhook-resolveai` to notifications. For Terraform-managed monitors, add `@webhook-resolveai` to each monitor's Message field.
  [integrations__datadog.html.txt]
- FAQ: multiple accounts or sites: "Each Datadog connection holds a single site and its own API key + App key." Environment mapping per connection. The FAQ text contains `[redacted]` tokens. [integrations__datadog.html.txt]
- FAQ: products supported: "Infrastructure Monitoring, APM, Log Management, Monitors and Alerts, dashboards, SLOs, and custom event streams." [integrations__datadog.html.txt]
- FAQ: permissions: "a Datadog API key and Application key with read-only access to metrics, logs, APM traces, monitors, events, dashboards, SLOs, and more." [integrations__datadog.html.txt]
- FAQ: alert noise: "filtering transient spikes and auto-resolved conditions." [integrations__datadog.html.txt]

### 7.5 AWS (`integrations__aws.html.txt`)

- Headline: "ResolveAI connects CloudWatch telemetry with infrastructure state, code changes, and deployment history to find root causes across AWS." Two entry paths: secure IAM role, or investigate in Amazon CloudWatch Omni. [integrations__aws.html.txt]
- Capabilities:
  - CloudWatch log analysis: queries log groups; traces failures through Lambda, ECS tasks, other services.
  - Metric correlation across services: CPU, memory, request rates, error counts across configured regions.
  - Infrastructure event awareness: "reconstruct Auto Scaling actions, RDS state, and EC2/ELB status at the moment an incident begins."
  - Multi-region investigation: "A single IAM role covers all your configured AWS regions."
  - Private VPC support via Satellite.
  - Cross-stack correlation with Kubernetes state, code changes, alerts.
  [integrations__aws.html.txt]
- Data scope: CloudWatch logs; CloudWatch metrics; EC2/RDS/ELB state; Auto Scaling actions; Lambda logs; Region config. [integrations__aws.html.txt]
- Credentials: "temporary, assumed-role credentials scoped to read-only access. No long-lived credentials are stored by Resolve AI's cloud, and raw AWS data is never retained outside of active investigations." [integrations__aws.html.txt]
- Optional extension: Athena SQL queries on S3 data (separate setup guide). [integrations__aws.html.txt]
- Access control: "CloudWatch Log Group Allow List lets you restrict exactly which log groups Resolve AI can query; anything outside the list is inaccessible." [integrations__aws.html.txt]
- Setup steps:
  1. (Omni path) Open the Omni space, Settings, Integrations, choose ResolveAI and connect or subscribe through AWS Marketplace. "AWS creates the read-only role automatically."
  2. Open the AWS integration in Resolve, click Add Connection, click View Instructions for the account details.
  3. In AWS create IAM role named `resolve-access-role`. Trust relationship uses the target account shown in the Resolve UI and an External ID you choose. Attach managed policies: SecurityAudit, CloudWatchReadOnlyAccess, AmazonRDSReadOnlyAccess, IAMReadOnlyAccess. Copy the Role ARN.
  4. In Resolve, name the connection (example "Production AWS"), specify regions, paste Role ARN and External ID, optionally define a Log Group Allow List.
  5. Resolve starts correlating immediately. Private VPC needs Satellite first.
  6. Private VPC (Satellite): create a Kubernetes secret with AWS credentials, add the CloudWatch integration to `resolve-values.yaml`, run `helm upgrade`.
  [integrations__aws.html.txt]
- FAQ: required permissions: "four read-only managed policies... No write permissions are required." [integrations__aws.html.txt]
- FAQ: multiple accounts: "each account requires its own IAM role and integration connection in Resolve AI." [integrations__aws.html.txt]
- FAQ: standard setup uses no long-lived access keys; the page does not describe any non-standard key-based setup. [integrations__aws.html.txt]
- Note: the AWS page's FAQ has a generic "What is AWS Cloud?" entry ("39 regions worldwide"); it is marketing text about AWS, not about Resolve. [integrations__aws.html.txt]

### 7.6 Amazon CloudWatch Omni (`marketplaces__amazon-cloudwatch-omni.html.txt`)

- Headline: "ResolveAI SRE agents investigate inside Amazon CloudWatch Omni." Sub: "Run faster, more accurate, and lower cost investigations that return the root cause, evidence, and the fix." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Metrics on the page: "10x faster MTTR", "95% root-cause accuracy", "1 click investigations within Omni". [marketplaces__amazon-cloudwatch-omni.html.txt]
- Investigation starts: Alerts (time window, services, recent changes in context); Observations (anomalies across baselined logs, metrics, traces, even without a configured alarm); Spike in a dashboard ("Investigate this signal"); Omni agent chats. [marketplaces__amazon-cloudwatch-omni.html.txt]
- Setup: a space administrator selects ResolveAI in Omni settings. Existing ResolveAI and CloudWatch Omni customers sign in with their ResolveAI login through the CloudWatch Omni admin portal; new teams subscribe through Omni. Choose Integrations, select ResolveAI, review read-only access, connect. "CloudWatch provisions the role, so there is no IAM policy to write." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Trigger mode: "Make ResolveAI the space's default investigation agent and it picks problems up as Omni raises them. Leave it off and an engineer starts an investigation in one click." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Access: "The space's logs, traces, and service dependency map, read-only." Cannot change the environment: "ResolveAI proposes the fix with the evidence behind it, and your team decides whether to apply it." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Transparency: "Every investigation shows the queries it ran and the evidence behind each finding." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Scope: "Through Omni, it sees only the space's AWS telemetry. Connect other tools in ResolveAI, such as your code, deploys, and chat, to widen what an investigation can use." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Observation definition: "An observation groups related anomalies across logs, metrics, and traces. Omni continuously compares telemetry against a rolling baseline." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Trial: two weeks with up to $1,000 in Resolve Pro tokens (Omni customers only). Eligible AWS accounts may also receive $1,000 CloudWatch credits for OpenTelemetry ingestion, valid 30 days; both offers can be used together, subject to eligibility. [marketplaces__amazon-cloudwatch-omni.html.txt]
- Purchasing: "Use your existing AWS agreement. Pay-as-you-go or through a private offer, drawn down against your AWS commit." [marketplaces__amazon-cloudwatch-omni.html.txt]
- Launch: "ResolveAI worked closely with the CloudWatch team and was CloudWatch Omni's exclusive SRE agent partner at launch." Quote from Mukul Karnik, VP of AWS Observability. [marketplaces__amazon-cloudwatch-omni.html.txt]
- Step-up: "Unlock additional usecases directly in ResolveAI: Primary on-call, Incident resolutions, Issue remediation, Production automation" (in Slack or Microsoft Teams). [marketplaces__amazon-cloudwatch-omni.html.txt]

### 7.7 Google Cloud (`integrations__google-cloud.html.txt`)

- Headline: "Resolve AI connects to your Google Cloud environment to ingest logs from Google Cloud Observability, correlating them against infrastructure state, code changes, and signals from your other integrated tools." [integrations__google-cloud.html.txt]
- Only log source named: Google Cloud Observability (Cloud Logging). Sources listed: GKE, Cloud Run, Cloud Functions, Compute Engine and "others" that write to Cloud Logging. [integrations__google-cloud.html.txt]
- Capabilities: cloud log analysis across configured projects and organisations; cross-project investigation; deployment and change correlation (GKE failures tied to preceding change); credential-flexible access; cross-stack correlation. [integrations__google-cloud.html.txt]
- Authentication: (a) **Service Account Key**: "Connects using a GCP service account private key JSON. The simplest path." (b) **Workload Identity Federation**: "Authenticates to GCP using Resolve AI's AWS identity, so no long-lived private key is stored." [integrations__google-cloud.html.txt]
- Permission: `roles/logging.viewer` on the GCP project. "No write permissions are required." [integrations__google-cloud.html.txt]
- Scope identifiers: `projects/PROJECT_ID`, `folders/FOLDER_ID`, `organizations/ORG_ID`; a single integration can hold several. [integrations__google-cloud.html.txt]
- Storage: "With Service Account Key, the private key JSON is stored securely within your Resolve AI integration configuration." [integrations__google-cloud.html.txt]
- Note: this conflicts with the Enterprise page's "Credentials stay in your environment" claim (see section 13).
- Recommendation: "Service Account Key is the simpler option for most teams, while Workload Identity Federation is recommended when your security policy discourages storing static long-lived credentials." [integrations__google-cloud.html.txt]

### 7.8 Claude Code plugin (`integrations__claude.html.txt`)

- Headline: "Give Claude Code Production Context." Plugin packages a ResolveAI MCP connection with skills. [integrations__claude.html.txt]
- Install:
  - `/plugin marketplace add anthropics/claude-plugins-community`
  - `/plugin install resolve-ai@claude-community`
  - Restart Claude Code, run `/mcp` to check the `resolve-ai` connection, authenticate with the ResolveAI organisation.
  - Tour: `/resolve-ai:demo`.
  [integrations__claude.html.txt]
- Skills and their stated purposes:
  - `overview`: compact snapshot of recent alerts, investigations and chats.
  - `alerts`: narrow by team, severity, time range, investigation status.
  - `ask`: question Resolve in a new chat or continue an existing one.
  - `investigate`: join an existing investigation or start a root-cause analysis from a problem description.
  - `steer`: send a code-level finding, hypothesis or instruction into the active investigation.
  - `apply-fix`: translate findings into local code changes and a pull request for review.
  - `prod-context`: check the service's current state before implementing.
  [integrations__claude.html.txt]
- Slash command format: namespaced, e.g. `/resolve-ai:investigate`. Claude Code can also choose a skill from intent. [integrations__claude.html.txt]
- Auth: "The MCP connection uses OAuth and prompts you to sign in to your ResolveAI organization." "No API key is needed for normal plugin use." [integrations__claude.html.txt]
- Code: "ResolveAI supplies the production findings and remediation plan. Claude Code uses that context to propose and implement changes in the local repository." [integrations__claude.html.txt]
- MCP tools can also be used directly by other clients. [integrations__claude.html.txt]

### 7.9 Codex plugin (`integrations__codex.html.txt`)

- Headline: "Give Codex Production Context." "ResolveAI finds the production root cause and gives Codex the fix." [integrations__codex.html.txt]
- Install (Codex CLI):
  - `codex plugin marketplace add resolve-ai-oss/resolve-ai-plugins`
  - `codex plugin add resolve-ai@resolve-ai-plugins`
  - `codex mcp login resolve` (starts OAuth)
  - Restart Codex; `/mcp` shows `resolve` connected. Tour: `demo`.
  [integrations__codex.html.txt]
- Skills named: `investigations` (find completed or active investigations by team, run type, use case, time range), `chats`, `ask` (clarification before changes), `apply-fix`, `demo`. [integrations__codex.html.txt]
- After apply-fix: "Codex applies it to the relevant files, runs the project's available validation tools, and prepares a pull request for review." [integrations__codex.html.txt]
- Review: "Use /review to inspect the change and surface issues before committing or pushing it." [integrations__codex.html.txt]
- Limits: "subject to the permissions configured for the session." [integrations__codex.html.txt]
- Note: the page says "The installation flow above is for Codex CLI." [integrations__codex.html.txt]

### 7.10 Cursor plugin (`integrations__cursor.html.txt`)

- Headline: "Bring Production Context Into Cursor." [integrations__cursor.html.txt]
- Install: `/add-plugin resolve-ai`; enable; authenticate via OAuth. Tour: `demo`. [integrations__cursor.html.txt]
- Use cases and skills: `prod-context` (traffic, telemetry coverage, baseline error rates, recent deploys, open alerts before changing application code, infrastructure, configuration or migrations); `overview`; `alerts` (filter firing alerts by team, severity, time range, status); `investigate` (open or start an investigation); `steer` (add a query, configuration or recent change to an investigation); `apply-fix` (remediation into local changes and a pull request); `investigations` and `chats` (return to recent work); `ask`. [integrations__cursor.html.txt]
- Claim: "Cursor can implement the remediation and prepare a pull request. The developer reviews and merges it through the team's normal workflow." [integrations__cursor.html.txt]
- FAQ: "ResolveAI supplies the production findings and remediation plan. Cursor uses that context to propose changes in the local repository." [integrations__cursor.html.txt]
- FAQ: "ResolveAI investigates across the production systems and data sources connected to your environment." [integrations__cursor.html.txt]

### 7.11 Other integrations named on pages (text only)

- PagerDuty: "When an alert fires, Resolve picks it up automatically and begins investigating." [product__ai-sre.html.txt]
- PagerDuty and Grafana: named as supported paging tools in the offer terms, with Datadog and Rootly. [on-call-offer-terms.html.txt]
- Microsoft Teams: incident channel integration at MSCI. [customers__msci.html.txt]
- Slack: investigation output and approval cards; "Add Resolve AI to your Slack experience in a few clicks." [integrations.html.txt, product__actions.html.txt]
- Grafana Loki (log ingestion) and Argo (event sourcing) at Gametime. [customers__gametime.html.txt]
- Grafana: "Grafana Service Account Sidecar" open-sourced with the NoSQL company, to provision a service account per new Grafana pod and store tokens as Kubernetes secrets. [customers__global-nosql.html.txt]
- Temporal: named as an action target in the actions page; a Temporal database migration to Aurora is described in a hero story (not a Resolve integration). [product__actions.html.txt, heroes-of-prod__emilios-nicolaou.html.txt]
- Cloudflare: Blueground used a Terraform change to add a Cloudflare managed challenge via a Resolve action. [product__actions.html.txt]
- ServiceNow: MSCI plans to evaluate planned ServiceNow changes. [customers__msci.html.txt]
- Splunk: Toast's team previously did log work in Splunk. [heroes-of-prod__pedro-sardela.html.txt]
- Argo, Temporal, LaunchDarkly, GitHub: named as action tools. [product__actions.html.txt]

## 8. Customers and case studies

All figures below are vendor claims in marketing case studies, unless a person is quoted as the source. Customers are listed in the order of the customers index page. Dates are the page dates.

### 8.1 Index (`customers.html.txt`)

Stories linked: "AI-Led On-Call for the Indexes Behind $21 Trillion in Assets" (MSCI); "Powering Uninterrupted Ads for DoorDash Advertisers" (DoorDash); "From Hours to Minutes for the World's Leading CRM" (Salesforce); "Making the Global Crypto Backbone More Resilient" (Coinbase); "Accelerating Zero-Trust Network Incident Response" (Zscaler); "Keeping Last-Minute Ticketing Reliable for Fans Worldwide" (Gametime). Blueground "Luxury Housing Meets Engineering Excellence"; NoSQL "Global Uptime Unlocked". [customers.html.txt, about-us.html.txt, customers__*.html.txt]

Quote grid on the index: Sandeep Contractor (MSCI); Angelo Marletta (Coinbase); Shahrooz Ansari (DoorDash); Meir Amiel (Chief Trust and Infrastructure Officer, Salesforce). [customers.html.txt]

### 8.2 MSCI (`customers__msci.html.txt`, 14 Oct 2026)

- Headline metrics: "Time to root cause: Up to 17x faster." "Reported incidents: Decreased 77%." "Critical incident triage: 80%+ done by Resolve."
- Company claims: "MSCI calculates hundreds of thousands of equity indexes daily, with $21 trillion in assets benchmarked to its indexes and $2.8 trillion in ETF assets linked to them." [customers__msci.html.txt]
- Problem: more than 12 observability tools; alerts sent teams to their own tools with "Not us."; "it took three to four hours just to identify the true system at fault"; major incidents "could pull more than 60 engineers onto a single bridge call for four hours or more." [customers__msci.html.txt]
- Selection: MSCI chose Resolve as "the AI layer for incident management across its 12+ observability tools" over consolidating tools. Criteria: cut MTTR; extensibility ("fit into the systems its teams already use"); partnership (built integrations for systems that "had never sent logs"). [customers__msci.html.txt]
- Results: infra team reported incidents down 77% while active users grew more than 10x; critical client-facing L1 team down 76%; client cases down 46% from peak by June 2026. [customers__msci.html.txt]
- Case: P3 incident, failed index calculations. Five signals: more than 200 network MAC moves; a 39-minute Kubernetes networking stall; failed retransmits on a compute node; traffic hitting a retired server; a control-plane hiccup. Resolve correlated them and found "a hardcoded IP address still pointing at a server that had been retired months earlier". Time to root cause 14 minutes. [customers__msci.html.txt]
- Flow change: "an alert lands in PagerDuty, ResolveAI joins the incident channel via Microsoft Teams, and the investigation starts automatically." "more than 80% of MSCI's critical incidents are triaged by ResolveAI first." [customers__msci.html.txt]
- Next: ServiceNow change-risk evaluation; service capacity management; checkout health checks. Stated next step: "letting ResolveAI take on more of the resolution itself, with engineers stepping in where judgment or approval is needed." [customers__msci.html.txt]
- Quotes: Sandeep Contractor, Managing Director, Engineering, MSCI: "ResolveAI has reversed on-call from human-led and AI-assisted to AI-led and human-assisted." [customers__msci.html.txt]

### 8.3 DoorDash Ads (`customers__doordash.html.txt`, 20 Sep 2026)

- Headline metrics: Time to root cause "Up to 87% faster"; Investigation time "40 min → 1 min"; Revenue at stake "$1B+ ads platform". [customers__doordash.html.txt]
- Company: DoorDash ads crossed "an annualized advertising revenue run rate of over $1 billion" in 2024; "over 150,000 advertisers". [customers__doordash.html.txt]
- Problem: feedback loops across the Ads system; engineers "jumping between graphs, dashboards, logs, traces, and code"; incidents crossing team boundaries; burnout. [customers__doordash.html.txt]
- Build vs buy: DoorDash Ads evaluated an internal platform, "technically feasible but economically impractical", needing "tens of dedicated engineers and continuous fine-tuning". [customers__doordash.html.txt]
- Access granted: "After passing comprehensive security reviews, DoorDash Ads granted Resolve AI production access to the Ads platform codebase, infrastructure, and telemetry, with selective access to engineering systems across DoorDash." [customers__doordash.html.txt]
- Usage: "Over fifty engineers across the Ads organization now engage with Resolve AI during active incidents." "Pocket tool": investigate across the stack; surface recent deployments; locate unfamiliar metrics. [customers__doordash.html.txt]
- Evaluation: "During evaluation against an alternative solution, Resolve AI demonstrated a 2x higher accuracy in root cause identification." [customers__doordash.html.txt]
- Deployed mid-2025. Documented incident: Resolve identified root cause within 15 minutes; on-call pursued another path; returned two hours later; "this 105-minute difference could represent up to $200,000 in potential revenue preservation" (vendor estimate for complete outages). [customers__doordash.html.txt]
- Four incidents: (1) runtime config change silently disabled a data publishing flow, Resolve caught it "in one alerts channel", others reached the conclusion hours later; (2) circuit-breaker alerts traced to a configuration deployment by a separate team; routed "in minutes"; (3) Redis connection failures masked by caching, found while engineers chased symptoms; (4) 40 minutes to 1 minute: "correlating error patterns to the specific campaign ID". [customers__doordash.html.txt]
- Quotes: Alex Danilychev (Engineering Manager, Ads team): "The goal is not a 'hole-in-one' every time. It's about consistently getting engineers to 'par'." Shahrooz Ansari (Senior Director of Engineering): "...move from hours to minutes for investigations." [customers__doordash.html.txt, home.html.txt]

### 8.4 Coinbase (`customers__coinbase.html.txt`, 30 Sep 2026)

- Headline: "Coding with production context: 250+ sessions per week"; "Investigation time: 72% faster"; "Time to root cause: under 10 minutes". [customers__coinbase.html.txt]
- Company facts: over 120 million users; trades more than 40,000 crypto assets; more than $500 billion in assets (late 2025); close to $300 billion quarterly trading volume; more than 4,700 employees; microservices on Kubernetes. [customers__coinbase.html.txt]
- Pre-Resolve: engineers stitched context from deploy pipelines, Terraform events, Datadog and custom dashboards. [customers__coinbase.html.txt]
- Incident side: auto-joins incident channels; runs structured investigations across Datadog; "correlates Coinbase specific custom events"; sees recent Terraform applies and code deployments via custom Datadog events; "answer 'what changed' without direct access to source code or runbooks"; checks a dedicated load-testing dashboard to flag scheduled load tests. [customers__coinbase.html.txt]
- Everyday use: "Every day, engineers chat with Resolve AI to inquire about SLO health, generate daily 'what breached' reports, and understand recent changes." Slack is the interface. [customers__coinbase.html.txt]
- Access posture: "All of this is currently done without exposing source code or proprietary runbooks... As code access comes online, Coinbase expects to expand what it automates." [customers__coinbase.html.txt]
- Impact: "median first response measured in seconds"; "likely root cause in minutes for critical incidents"; more than 100 engineers in over 250 weekly sessions; fewer noisy alerts. [customers__coinbase.html.txt]
- Event: "How Coinbase Delivers 10x Engineering using AI for Prod." [industries__financial-services.html.txt]

### 8.5 Zscaler (`customers__zscaler.html.txt`, 20 Sep 2026)

- Headline: "Investigation time: 75% faster root cause"; "Engineering productivity: 30% fewer engineers per incident". [customers__zscaler.html.txt]
- Company: "world's largest zero-trust security cloud"; over 50 million users; more than 9,400 customers; 30% of Forbes Global 2000; more than 500 billion transactions per day; over 160 global data centers; hybrid bare-metal and cloud. [customers__zscaler.html.txt]
- Volume: "more than 150,000 alerts per month, with roughly 120 escalating into full incidents"; incidents pull "20 to 30 engineers into live incident bridges"; mid-severity incidents can take more than an hour. [customers__zscaler.html.txt]
- Deployment: "Resolve AI as its AI for production, to autonomously investigate alerts and support engineers during live incidents." Connects to logs, metrics, dashboards, alerts, change events, collaboration tools, internal knowledge sources. "crafts and refines log queries... evaluates multiple root-cause hypotheses in parallel." [customers__zscaler.html.txt]
- Evaluation result: DNS resolution issue identified "more than two hours before a human incident bridge was created." [customers__zscaler.html.txt]
- Impact: 75% reduction in investigation time; more than 30% fewer engineers per incident; "thousands of engineering hours saved annually"; resolves can be invoked on demand during other incidents. [customers__zscaler.html.txt]
- Roadmap (customer statement): capacity planning and "supervised remediation"; long-term goal "to reduce mean time to resolution for many incidents to 15 minutes". [customers__zscaler.html.txt]
- Quotes: Chris Umbel (AIOps Lead & SRE, Zscaler): "I don't need more numbers or more data. What I need is a root cause." [build-vs-buy.html.txt, product__custom-agents.html.txt]; Misha Kuperman (Chief Reliability Officer & GM, Zscaler) on SRE-1 [labs__sre-1.html.txt].

### 8.6 Salesforce (`customers__salesforce.html.txt`, 20 Sep 2026)

- Headline: "MTTR reduction: ~60%"; "Alert triage: ~70% faster"; "Investigation time: ~30% reduction". [customers__salesforce.html.txt]
- Company claim: "hundreds of thousands of customers"; "more than 150,000 customers worldwide depend on that promise". [customers__salesforce.html.txt]
- Method: "After a rigorous evaluation against competing vendors, a team at Salesforce deployed Resolve AI." [customers__salesforce.html.txt]
- One incident: "Resolve AI autonomously diagnosed a complex production issue in 10 minutes." [customers__salesforce.html.txt]
- Quote: Meir Amiel, Chief Trust and Infrastructure Officer: "...what used to take hours... now gets resolved in a fraction of the time." [customers__salesforce.html.txt]

### 8.7 Blueground (`customers__blueground.html.txt`, 20 Sep 2026)

- Headline: "Faster time to root cause: 4x improvement"; "Autonomous RCA: 100% of alerts investigated"; also "Increased developer productivity" and "Accelerated feature development" (no numbers). [customers__blueground.html.txt]
- Company: over 20,000 premium units across 52 cities; connects renters to homes from more than 5,000 property partners; 18,000 additional properties; 4,000 corporate customers; "over 1,000 daily queries with sub-100 ms response times" (platform description). [customers__blueground.html.txt]
- Problem: dense Kubernetes clusters, AWS services, monitoring tools, multi-region replication; "incidents don't respect business hours". [customers__blueground.html.txt]
- Behaviour described: "When an incident happens now, Resolve AI immediately gets to work. It analyzes what's wrong, determines the severity, and posts a clear summary directly in Slack." Non-critical alerts "clearly flagged". Runbooks: "generates dynamic, context-aware runbooks by reasoning over telemetry, cloud infrastructure, and service dependencies." [customers__blueground.html.txt]
- Results: "incidents that previously took more than 20 minutes now take less than 5"; "Fewer war rooms and escalations"; "100% enhanced triage support: dynamic RCA replaces manual runbooks." [customers__blueground.html.txt]
- Future (customer plan): business-aware automation (usage and booking trends alongside infra metrics); "Agentic gates for production" (pre-deployment checks); standardised AI-driven workflows across squads. [customers__blueground.html.txt]
- Quote from Andreas Gounaris (titled "Director of Engineering, Blueground" on `product__ai-sre.html.txt`, "VP of Engineering" on `product__actions.html.txt`): "Resolve AI feels like a teammate who's already done half the work." [product__ai-sre.html.txt]
- The story names Stratos Pavlakis and Andreas Gounaris as featured people; no quote from Pavlakis appears in the text. [customers__blueground.html.txt]

### 8.8 Gametime (`customers__gametime.html.txt`, 20 Sep 2026; author Jeff Aronhalt, Principal Backend Engineer)

- Company: last-minute live event ticketing; "a degraded purchase flow during a sold-out game is lost revenue with no recovery window". [customers__gametime.html.txt]
- Organisation change: one backend rotation of 12–14 engineers, one week per shift, moved to cross-functional product squads; "on call once every 14 weeks" and "four of the five domains you're being paged for - you're not even involved in". [customers__gametime.html.txt]
- Scale: "60-plus services, multiple databases, Lambda processes, Kubernetes workloads, and a web of external supplier integrations". [customers__gametime.html.txt]
- Pilot: "We ran it against real production incidents retroactively... Datadog APM only, no logs, no Satellite." Then full integration. [customers__gametime.html.txt]
- Guidance files: "structured operational knowledge that you load into Resolve AI about your specific environment"; must cover "which alerts are noise, which services have known degraded-but-acceptable behavior, which users and transactions actually matter to revenue." Claim: "where a new human engineer might take months... Resolve AI gets there in days." [customers__gametime.html.txt]
- Case: supplier order failures through a ticketing partner integration. Team's working hypothesis was partner-side. Resolve found "a code change made three days prior in an upstream internal service". [customers__gametime.html.txt]
- Usage: "I've woken up in the middle of the night, seen an alert, and asked Resolve AI whether it's actually critical... Before, that question cost 30-45 minutes... Now I get the answer in seconds." [customers__gametime.html.txt]
- Engineering context: "roughly 200 PRs a week, seventy to eighty percent of which are AI-generated, and code volume has tripled since January (2026)." [customers__gametime.html.txt]
- New features described by the customer (vendor-described, not on a product page): teams of investigation agents across logs, metrics, traces and code; a verification agent that re-runs queries; a workbench for real-time co-working and steering; background agents with a priority feed of pre-investigated alerts, deployment summaries and operational reports. [customers__gametime.html.txt]

### 8.9 Global NoSQL database company (`customers__global-nosql.html.txt`, 17 Jun 2026; company is anonymised as "a Global NoSQL Database company")

- Headline: "Expected reductions: 60% in MTTR"; "Engineering productivity: 100s of eng hrs saved per month". Page says "expected", i.e. not measured. [customers__global-nosql.html.txt]
- Company: Apache Cassandra-based database-as-a-service; tens of regions across three major clouds; "millions of database requests per second with multiple 9's of availability"; hundreds of microservices; tens of thousands of database workloads. [customers__global-nosql.html.txt]
- Pillars: Unified Knowledge ("real-time temporal knowledge graph"); Autonomous Investigation; Continuous Learning. [customers__global-nosql.html.txt]
- Observability: stateless Kubernetes Grafana redeploys broke API tokens. The two companies "develop[ed] and open-source[d]" a Grafana Service Account Sidecar: provisions a dedicated service account per new Grafana pod; stores tokens as Kubernetes secrets. [customers__global-nosql.html.txt]
- Dev and staging use: engineers use Resolve for debugging, pre-prod triage and early detection. [customers__global-nosql.html.txt]
- Quote: "D.R., Production Engineering, NoSQL Database": "Literally everybody said Resolve AI is a 'game changer'..." [product__ai-sre.html.txt]
- Note: the story describes "expected" outcomes, not results.

### 8.10 Other named or anonymised customer mentions

- Toast: "more than 180,000 restaurant locations run on our POS and roughly $240 billion in payments flows through it every year"; the Red Flag team handles about 500 tickets per month. [heroes-of-prod__pedro-sardela.html.txt]
- Toast is named as a company that "use[s] Resolve daily" on the About page. [about-us.html.txt]
- Financial Services Company (anonymised; title "Sr. Director of Engineering"): "junior on-call engineers as effective as our seniors"; "2x productivity lift". [product__ai-sre.html.txt, product__custom-agents.html.txt]
- Public Consumer Finance Company (anonymised): errors came from "a single transaction being retried rather than a widespread issue." [product__ai-sre.html.txt]
- Mobile Ticketing Marketplace (anonymised, Sr. Software Engineer): identified the exact PR. [product__ai-sre.html.txt]
- Cloud Security Provider (anonymised, Engineering Leader): same root cause as humans, "4-5 hours before an incident actually happened." [product__ai-sre.html.txt]
- Snowflake: design partner for Snowflake Cortex Training used to build SRE-1 (quote from Snowflake SVP). [labs__sre-1.html.txt]
- AWS: "exclusive SRE agent partner at launch" for CloudWatch Omni. [marketplaces__amazon-cloudwatch-omni.html.txt]
- Robinhood: listed as running Resolve in production on the About page (no story). [about-us.html.txt]
- Yelp: Kent Willis, Senior Director of Engineering, appears only in an insights quote. [community.html.txt]
- Guidewire Software: Benjamin Chang, VP of Engineering, appears only in an insights quote. [community.html.txt]
- Wayfair: named only in a fumbled-9s anonymous story, not as a Resolve customer. [bag-more-9s.html.txt]

### 8.11 Aggregated claimed metrics by customer

| Customer | Metric | Value as printed | Basis | Source |
|---|---|---|---|---|
| MSCI | Time to root cause | up to 17x faster; "4 hrs to 14 min average" (enterprise page) | one P3 incident for 14 min; 3–4 hours historical to identify the system | [customers__msci.html.txt, enterprise.html.txt] |
| MSCI | Reported incidents | -77% (infra team); -76% (L1 team) | team-level | [customers__msci.html.txt] |
| MSCI | Client cases | -46% from peak by June 2026 | company-level | [customers__msci.html.txt] |
| MSCI | Critical incident triage | 80%+ by Resolve | company | [customers__msci.html.txt] |
| DoorDash Ads | Time to root cause | up to 87% faster | vendor | [customers__doordash.html.txt] |
| DoorDash Ads | Investigation time | 40 min → 1 min (one example) | example | [customers__doordash.html.txt] |
| DoorDash Ads | RCA accuracy | 2x higher than alternative | evaluation | [customers__doordash.html.txt] |
| Coinbase | Investigation time | 72% faster / reduction | vendor | [customers__coinbase.html.txt] |
| Coinbase | Root cause | under 10 minutes | vendor | [customers__coinbase.html.txt] |
| Coinbase | Engineers / sessions | 100+ engineers, 250+ weekly sessions | usage | [customers__coinbase.html.txt] |
| Zscaler | Investigation time | 75% reduction | vendor | [customers__zscaler.html.txt] |
| Zscaler | Engineers per incident | 30%+ fewer | vendor | [customers__zscaler.html.txt] |
| Zscaler | Early diagnosis | 2+ hours before a bridge (DNS example) | one evaluation case | [customers__zscaler.html.txt] |
| Salesforce | MTTR | ~60% reduction | vendor | [customers__salesforce.html.txt] |
| Salesforce | Alert triage | ~70% faster | vendor | [customers__salesforce.html.txt] |
| Salesforce | Investigation time | ~30% reduction | vendor | [customers__salesforce.html.txt] |
| Salesforce | Root cause | 10 minutes (one incident) | one case | [customers__salesforce.html.txt] |
| Blueground | Root cause | 4x faster; >20 min to <5 min | vendor | [customers__blueground.html.txt] |
| Blueground | Alerts investigated | 100% | vendor | [customers__blueground.html.txt] |
| Gametime | Ask-whether-critical time | 30–45 min to seconds | one engineer's account | [customers__gametime.html.txt] |
| Global NoSQL | MTTR | up to 60% expected reduction | expected, not measured | [customers__global-nosql.html.txt] |
| Financial Services (anon.) | Productivity | 2x | anonymous | [product__ai-sre.html.txt] |
| Cloud Security (anon.) | Lead time | 4–5 hours before incident | anonymous | [product__ai-sre.html.txt] |

### 8.12 Testimonial quotes that recur across pages

- Angelo Marletta, Software Engineer (or Staff Software Engineer), Coinbase: "Resolve AI proved it could deliver real results in a constrained environment. It identified dependencies, surfaced accurate root causes 72% faster than our teams..." Appears with 72% on most pages and 73% on `product__ai-sre.html.txt` and `product__custom-agents.html.txt`.
- Shahrooz Ansari, Senior Director of Engineering, DoorDash: "We pull fewer engineers into war rooms, on-call is materially better, and that translates directly to advertiser trust and revenue protection." [customers__doordash.html.txt, home.html.txt, product__incidents.html.txt]
- Chris Umbel: "I don't need more numbers or more data. What I need is a root cause." [build-vs-buy.html.txt]
- Meir Amiel, Chief Trust and Infrastructure Officer, Salesforce. [customers.html.txt, customers__salesforce.html.txt]

## 9. Heroes of Prod program

- Index page "Heroesofprod": "Engineers who answered the late-night page and kept prod running." Five stories are listed: Pedro Sardela (Toast), Duncan Winn (no company named on the story), Rita Chiou (Blueground), Sean Skiver (Gametime), Emilios Nicolaou (ResolveAI). [heroes-of-prod.html.txt]
- Nomination: "Anyone who's done something 'heroic' to keep production running... You'll receive a limited edition Hero of Prod shirt and your nominee will also have an opportunity to claim theirs. Simply enter your information, share their story on LinkedIn or X, and tag ResolveAI." [heroes-of-prod.html.txt]
- Nomination form fields: Full name (required), Work email (required), LinkedIn / X post URL (required), T-shirt size (required), Shipping address (required), City (required), State (required), Zip code (required), Apt. (optional), and a checkbox: a shirt ships "once I've posted on LinkedIn or X and properly tagged ResolveAI, and have a shipping address in the Lower 48 (required)". [heroes-of-prod.html.txt]
- Form buttons: "Submit", "Share a story". [heroes-of-prod.html.txt]

Stories:

- **Pedro Sardela, Toast ("Red Flag Engineers")**. Role: the escalation team. "We do not own a single product end to end. We own the escalation process itself." Volume: about 500 tickets per month. First agent attempt "over 18 months ago" was "bad enough that it turned me off for a month". Uses Resolve for complex-ticket one-shot overviews, backlog kick-starts, and Red Flag investigations started upstream by customer response. Old work: Splunk, forensic log and browser reproduction analysis. Shift stated: "80% doing the work and 20% steering" becoming "80% steering and 20% handling edge cases." Fully autonomous production "not close", for technical and compliance reasons. Analogy: "It's a bit like Excel." [heroes-of-prod__pedro-sardela.html.txt]
- **Duncan Winn, Head of SRE** (company not named on the page). Thesis: "SRE isn't only about the pager." Four parts of a large incident: verify impact; verify trigger; establish mitigation or fix; roll out (rolling forward a schema fix is "expensive"). AI "will not build [resilience] for you". "At least 50% of an SRE's focus should be spent on engineering projects." Quote: "It's not about who's on-call... It's about how you inject reliability from the outset." [heroes-of-prod__duncan-winn.html.txt]
- **Rita Chiou, Platform team, Blueground.** Platform team is first responder after hours; on-call rotations run multiple days each month. Early value: Resolve "painted a picture of what had happened before I touched a single system." Connects recent releases and changes for unfamiliar services. Later: "a peer I can pressure-test"; "a rubber duck that talks back". Security: "Fine-grained permissions, scoped integrations, and security steps built into planning". Future: MLOps as its own discipline. [heroes-of-prod__rita-chiou.html.txt]
- **Sean Skiver, Gametime.** Ticket ingestion (supplier inventory via API; stale data causes rejected purchases). Pre-AI incident: ingestion slowed, Postgres deadlocks, WAL grew, a rogue data-sync job ran an expensive query on a read replica; about an hour of trial and error; cancelling the job recovered storage. Post-AI: Resolve checks metrics, correlations, deploy alignment. Future: "paving the road for agents" (platform-style infrastructure for agents). [heroes-of-prod__sean-skiver.html.txt]
- **Emilios Nicolaou, ResolveAI** (internal). Joined "when ResolveAI had zero funding, zero customers, and not even an office". Responded to a spike in database load, stabilised the system, then used Resolve to find and clean up problematic Postgres queries and verify the effect. Migrated the Temporal database to Aurora; redesigned the alert pipeline. Page states: "Resolve is now the primary on-caller for our entire company." [heroes-of-prod__emilios-nicolaou.html.txt]

Program metadata: "Give your heroes of prod a head start. See how ResolveAI investigates incidents and alerts alongside your on-call engineers." CTA "Book a demo". Each story carries "The AI ROI Playbook" download and the same date, 30 Sep 2026. [heroes-of-prod__*.html.txt]

## 10. Marketing content, offers and terms

### 10.1 Build vs buy (`build-vs-buy.html.txt`)

- Title: "Building your own agents for on-call and incidents?" Sub: "Agents that can fix your production issues need research-grade architecture around the model, and a platform that scales with your teams and investigations." CTAs: "Estimate costs", "Download ebook". [build-vs-buy.html.txt]
- DIY failure modes (four): **Context**, **Hallucinations**, **Guardrails**, **Memory**. [build-vs-buy.html.txt]
- Context claim: "Ten million log lines don't fit in any context window, and more data makes the agent wander... Getting to root cause takes precise retrieval: knowing what to query and what to ignore." [build-vs-buy.html.txt]
- Cost categories: Engineering ("People cost": AI and systems engineers, dedicated investment); Systems ("Compute cost": model and compute costs "climb with every investigation"; "subsidized token costs turn into seven digit invoices"); Maintenance ("Operating cost": rework for every model release, team expansion or use case). [build-vs-buy.html.txt]
- Results quoted: 87% faster time to root cause, 2x accuracy versus the alternative they evaluated (Shahrooz Ansari); 75% faster incident investigation at 150K alerts a month (Chris Umbel, AIOps Lead & SRE); 72% faster to accurate root cause, root cause in under 10 minutes (Angelo Marletta, Staff Software Engineer). [build-vs-buy.html.txt]
- Resources: "Build cost calculator" ("Put in your own numbers"); ebook "Engineering AI agents for on-call and incidents"; ebook "6 Pillars of an Agentic Harness needed to run and fix software" (model orchestration, context engineering, causal reasoning, and more); webinar "Build vs buy webinar" with Dave Lawson and Ed Li ("the five pieces you need"). [build-vs-buy.html.txt]
- The "Where in-house AI for production breaks down" section names the same four failure modes. [build-vs-buy.html.txt]
- Five pieces named in the webinar blurb are not listed on the page. Unclear.

### 10.2 Bag More 9s campaign (`bag-more-9s.html.txt`)

- Title: "Bag More 9s | Resolve AI x AWS Summit". Campaign: "Everyone wants five nines: 99.999% uptime." "Share your story to qualify for a Bag More 9s tote, plus other special Resolve AI swag." [bag-more-9s.html.txt]
- Two-step form: Step 1 of 2 (First name, Last name, Title, Email, "Is your address in the U.S.?" Yes/No); Step 2 (Tell us a time when you fumbled a 9, max 400 characters, shown as "0/400"; "Keep this story anonymous"). [bag-more-9s.html.txt]
- Example stories listed (anonymous): first PR broke prod; SEV2 during a trip; first on-call with payments returning 500s; two pages missed with "you up?" saving the day; DNS typo taking down a region; Wayfair order-processing change delayed orders. [bag-more-9s.html.txt]
- Customer stories linked on the same page: Salesforce ("From hours to minutes"), DoorDash ("87% reduction in root cause analysis time"), Coinbase ("72% MTTR reduction"). [bag-more-9s.html.txt]
- Note the Coinbase blurb here says "72% MTTR reduction", while the Coinbase story says "72% reduction in investigation time". Minor.

### 10.3 Community and insights (`community.html.txt`)

- Page title: "Agentic AI for Software Engineering" under "Industry Insights". Featured: Amjad Masad (CEO and co-founder, Replit): copilots are "glorified auto-complete", agents are what transforms software. More insights from Kent Willis (Yelp), Benjamin Chang (Guidewire), Angelo Marletta (Coinbase) "From AI skeptic to an advocate", and Mandar Rahurkar (Director of ML). [community.html.txt]
- Insider posts: Josh Grose (on demo quality and "do I REALLY think this product works?"); Spiros Xanthos (systems of record to systems of knowledge); Mayank Agarwal (in-office culture). [community.html.txt]

### 10.4 Primary on-call offer terms (`on-call-offer-terms.html.txt`)

- Title: "Terms & Conditions: Resolve AI 3-Month Offer for Primary On-Call". Entity: "Resolve AI, Inc." [on-call-offer-terms.html.txt]
- Eligibility: only organisations Resolve approves "at its sole discretion"; factors include company size, technical environment and fit. Submitting the form "does not guarantee acceptance". Spots limited. [on-call-offer-terms.html.txt]
- Not eligible: existing Resolve AI customers and organisations in a paid proof of concept; organisations that do not use a supported paging tool ("currently PagerDuty, Grafana, Datadog or Rootly"); competitors, resellers and partners. [on-call-offer-terms.html.txt]
- Benefit: 3 months at no cost from the date Resolve activates the account. Access includes "on-call, alert investigation, incident, task and chat workflows". [on-call-offer-terms.html.txt]
- Usage limit: "a monthly usage limit set by Resolve AI. If an organization reaches the limit, Resolve AI may restrict further use for the rest of that month unless both parties agree otherwise in writing." [on-call-offer-terms.html.txt]
- Obligation: participating organisations "agree to deploy Resolve AI in their production environment and add it to their paging path during the offer period." [on-call-offer-terms.html.txt]
- End: access stops at 3 months unless a paid agreement is signed. "The offer does not renew or convert to a paid subscription automatically." One use per organisation; not transferable, not combinable, no cash value. [on-call-offer-terms.html.txt]
- Deadline: accepted and activated "by December 31, 2026". Resolve may change, suspend or end the offer at any time. [on-call-offer-terms.html.txt]
- Governing terms: standard Terms of Service, Product Terms and Privacy Policy, plus terms given at acceptance, unless a separate written agreement overrides. Resolve may revoke access for misuse. [on-call-offer-terms.html.txt]
- The landing page states "$30K in tokens" and the T&C do not state a dollar amount. See section 13.

### 10.5 Other trial and credit offers

- CloudWatch Omni trial: two weeks with up to $1,000 in Resolve Pro tokens, Omni customers only, started from Omni's admin portal integrations setting. [marketplaces__amazon-cloudwatch-omni.html.txt]
- CloudWatch credits: eligible AWS accounts may receive $1,000 in CloudWatch credits for OpenTelemetry ingestion, valid 30 days, usable with the Resolve trial subject to eligibility. [marketplaces__amazon-cloudwatch-omni.html.txt]
- Primary on-call landing: "Get $30K in tokens", "Open to qualifying teams. Offer terms apply." [primary-on-call.html.txt]

### 10.6 Ebooks, guides, events (CTA content)

- "The AI ROI Playbook": "Learn how to measure AI value across the full SLDC." Download link on each customer story. [customers__*.html.txt, heroes-of-prod__*.html.txt]
- "AI SRE Buyer's Guide": "Learn how to evaluate and adopt AI SRE in production." Also "A practical framework for evaluating AI SRE platforms, comparing approaches, and building a business case in regulated environments." [customers__*.html.txt, industries__financial-services.html.txt]
- "AI for prod" strategy guide: "The third wave of AI in software engineering. This isn't about making engineers 2x faster. It's about changing what problems are worth engineers' time." [industries__financial-services.html.txt]
- Events: "How Coinbase Delivers 10x Engineering using AI for Prod" (online, watch now); "Fireside Chat: How FinServ Companies Optimize Cost with AI for Prod" (online, 22 Jan 2026). [industries__financial-services.html.txt]

## 11. Numeric index of product and pricing claims

| Area | Item | Value | Source |
|---|---|---|---|
| Models | SRE-1 size | 27B parameters, trained with RL | [labs.html.txt, labs__sre-1.html.txt] |
| Models | SRE-1 evaluation set | 49 difficult live production cases | [labs.html.txt] |
| Eval | Pass threshold | RCA or causal chain score at least 0.8 | [pricing.html.txt, labs__agentic-system.html.txt, labs__sre-1.html.txt] |
| Eval | Share of incidents solved (home) | ResolveAI 63%; Codex 31%; Claude Code 29% | [home.html.txt] |
| Eval | Minutes to best pass rate | ResolveAI 4.9; Claude Code 10.6; Codex 13.5 | [home.html.txt] |
| Eval | Relative cost | ResolveAI 50% vs frontier model 100% | [home.html.txt] |
| Outcomes | Pages closed on own | 80% | [home.html.txt] |
| Outcomes | MTTR | 10x faster; ~60% reduction (incidents page) | [home.html.txt, product__incidents.html.txt] |
| Outcomes | Fewer incidents | 64% | [home.html.txt] |
| Outcomes | Accuracy (about, Omni) | 95% RCA accuracy, no definition | [about-us.html.txt, marketplaces__amazon-cloudwatch-omni.html.txt] |
| Outcomes | Time to root cause | "under 10 minutes" | [product__incidents.html.txt, customers__coinbase.html.txt] |
| Pricing | Resolve Pro (Standard) | $4 input, $20 output, $5 cache write, $0.20 cache read per million | [pricing.html.txt] |
| Pricing | Resolve Pro Fast (Standard) | $12, $60, $15, $0.60 | [pricing.html.txt] |
| Pricing | Resolve Pro (second table) | $6, $30, $7.50, $0.30 | [pricing.html.txt] |
| Pricing | Resolve Pro Fast (second table) | $18, $90, $22.50, $0.90 | [pricing.html.txt] |
| Pricing | Cost per run (Pro / Pro Fast) | Interactive $1.85 / $4.72; Page $6.90 / $20.63; Task $0.95 / $2.84; Incident — / $193.64 | [pricing.html.txt] |
| Pricing | Competitor list prices | Claude Opus 5.5 $4/$20; Claude Fable 5.2 $8/$40; GPT-6.2 Astra $8/$40; fast variants $16/$80 | [pricing.html.txt] |
| Pricing | Unit | 1 RU = $1 | [pricing.html.txt] |
| Plans | Standard limits | up to 100 users; up to 5 integrations | [pricing.html.txt] |
| Plans | Offer | 3 months free; $30K tokens (landing) | [on-call-offer-terms.html.txt, primary-on-call.html.txt] |
| Trials | Omni trial | 2 weeks, up to $1,000 Resolve Pro tokens; $1,000 CloudWatch credits, 30 days | [marketplaces__amazon-cloudwatch-omni.html.txt] |
| Company | Valuation / funding | $1.5B / more than $190M | [about-us.html.txt] |
| Company | Founded | October 2024 | [about-us.html.txt] |
| Company | Customer scale quoted | Coinbase 120M+ users; Zscaler 500B transactions/day; Blueground 20,000+ units; MSCI $21T benchmarked | [customers__coinbase.html.txt, customers__zscaler.html.txt, customers__blueground.html.txt, customers__msci.html.txt] |
| Ops | Alert volumes | Zscaler 150,000+ alerts/month, ~120 incidents; Toast 500 tickets/month; Coinbase 250+ weekly sessions | [customers__zscaler.html.txt, heroes-of-prod__pedro-sardela.html.txt, customers__coinbase.html.txt] |
| Ops | Engineer counts | Zscaler 20–30 per bridge; MSCI 60+ on a major incident bridge; Gametime rotation 12–14 | [customers__zscaler.html.txt, customers__msci.html.txt, customers__gametime.html.txt] |
| Ops | Background digest time | 7:00 AM PT daily; weekly Fridays for capacity review (mockup) | [product__ai-sre.html.txt] |
| Alerts | Drift threshold (mockup) | p99 drift over 25% within 2h | [product__ai-sre.html.txt] |
| Telemetry | AWS credential | temporary assumed-role credentials | [integrations__aws.html.txt] |
| Telemetry | Data retention on the page | "Telemetry ages out within weeks" (SRE-1 context); "raw data never retained outside active investigations" | [labs__sre-1.html.txt, integrations__aws.html.txt] |
| Limits | Namespace/cluster | multi-cluster via kubeconfig secret; namespace include list | [integrations__kubernetes.html.txt] |
| Limits | Sensitive data | JSON-path redaction (Datadog, Kubernetes) | [integrations__datadog.html.txt, integrations__kubernetes.html.txt] |
| Limits | Bag More 9s form (marketing, not product) | 400 characters | [bag-more-9s.html.txt] |
| Limits | Monthly usage limit (offer) | set by Resolve; not stated as a number | [on-call-offer-terms.html.txt] |
| Versions | Claude Code | v2.1.141 (mockup) | [product__custom-agents.html.txt] |
| Versions | Helm chart | `oci://registry-1.docker.io/resolveaihq/satellite-chart` | [integrations__kubernetes.html.txt] |
| Versions | MCP server | beta, May 2026; Public API, April 2026 | [product__custom-agents.html.txt] |
| Dates | Customer publish dates | 17 Jun 2026 to 14 Oct 2026 | [customers__*.html.txt] |
| Dates | SRE-1 release | 18 Nov 2026 | [about-us.html.txt, labs__sre-1.html.txt] |
| Dates | Offer deadline | 31 Dec 2026 | [on-call-offer-terms.html.txt] |

## 12. Architecture and internals (as stated; no internal design documents in the folder)

- **Two tiers**: Resolve cloud (investigations, models, guardrails) plus an in-network component, the Satellite, for on-premises tools and Kubernetes. Satellite is "read-only" and streams data over "encrypted channels". [integrations__kubernetes.html.txt, enterprise.html.txt]
- **Shared context**: Live Production Graph ("built live from traces, logs, metrics, deploys, and code") and Hivemind ("a shared brain across thousands of SRE agents"). Enterprise page context: topology, live state, changes, incident history, team knowledge. [marketplaces__amazon-cloudwatch-omni.html.txt, enterprise.html.txt]
- **Temporal knowledge graph**: the NoSQL story says Resolve "continuously maps services, infrastructure, change history, and even tribal knowledge into a real-time temporal knowledge graph." [customers__global-nosql.html.txt]
- **Agent team**: Council roles Lead, Triager, Investigator, Verifier, Mitigator, +2. Massively parallel reasoning; each hypothesis confirmed, ruled out or traced downstream. [product__incidents.html.txt]
- **Verifier**: "checks every hypothesis against production evidence before anything is reported." [marketplaces__amazon-cloudwatch-omni.html.txt]
- **Harness**: "adds the organization's context, safe read-only access to live systems, and an agent team that keeps users informed." [labs__agentic-system.html.txt]
- **Evals pipeline**: "automated evals pipeline continuously turns incidents from each environment into new eval cases, each scored against a reference built by multiple agents." Evals score each agent change before shipping. [labs__agentic-system.html.txt, marketplaces__amazon-cloudwatch-omni.html.txt]
- **Training environments**: live incidents, incident replays, synthetic environments (agent teams, simulated traffic, fake vendors), licensed vendor systems, offline synthesis from saved evidence. [labs__sre-1.html.txt]
- **Reasoning and tools**: SRE-1 "searches through hundreds of tools and integrations to produce a cited causal chain". Evidence shown for each query. [labs__sre-1.html.txt, marketplaces__amazon-cloudwatch-omni.html.txt]
- **Model routing**: "routes every step to the best fit for quality, latency, and cost" (pricing); "many investigators chasing hypotheses at once, each on the model that fits its job" (Omni page). See section 13 for the user-choice conflict.
- **Action layer**: policy engine enforced in code outside the agent; tool arguments fixed when the action is filed; Action History; approval card in Slack, Teams or web app; retries only for unapplied actions. [product__actions.html.txt]
- **Skills and MCP**: skills synced from a Git repository path (`SKILL.md`), MCP server beta, public API, and "Call Resolve from Slack, your CLI, your IDE, or another agent." [product__custom-agents.html.txt]
- **Auth**: OAuth for the Claude Code, Codex and Cursor plugins; API keys for Datadog; IAM role with external ID and temporary credentials for AWS; service account key or Workload Identity Federation for GCP; Kubernetes ingest token for the Satellite; Kubernetes RBAC ClusterRole with get/list/watch. [integrations__claude.html.txt, integrations__codex.html.txt, integrations__cursor.html.txt, integrations__datadog.html.txt, integrations__aws.html.txt, integrations__google-cloud.html.txt, integrations__kubernetes.html.txt]
- **Encryption**: "everything encrypted in transit and at rest" (Omni page); "content encrypted at rest" (multi-tenant); "your KMS keys" (single tenant); customer-managed keys in the Custom plan. [marketplaces__amazon-cloudwatch-omni.html.txt, enterprise.html.txt, pricing.html.txt]
- **Redaction**: Satellite redacts sensitive values before transmission; Datadog JSON-path redaction; "Personal data redacted" as an enterprise control. [integrations__kubernetes.html.txt, integrations__datadog.html.txt, enterprise.html.txt]
- **Data not retained**: "Raw cluster data is never stored or retained by Resolve AI" (Kubernetes); Datadog "does not store raw Datadog data"; AWS "raw AWS data is never retained outside of active investigations"; GCP "raw log data is never retained outside of active investigations". [integrations__kubernetes.html.txt, integrations__datadog.html.txt, integrations__aws.html.txt, integrations__google-cloud.html.txt]
- **Stored by Resolve**: Datadog credentials (statement conflicts, see section 13); GCP service account key (stored in integration configuration); Action History; team guidance files and skills; eval cases; incident knowledge that feeds Hivemind. [integrations__google-cloud.html.txt, product__actions.html.txt, customers__gametime.html.txt, labs__agentic-system.html.txt]
- **Training data**: "No external training: your data is not used to train models for others." Customer data used for Resolve's own SRE-1 training is not explicitly described; the training environments listed above in this section are simulated, replayed or licensed. [home.html.txt, labs__sre-1.html.txt]
- **Latency and cost**: "Frontier SRE quality at the best price/performance" (home); per-run median cost and live cost display (pricing); latency comparison in minutes (home). No latency SLA is stated.
- **Availability**: "Satellite supports rolling upgrades with zero downtime" (Kubernetes FAQ). No platform SLA is stated on the pages. [integrations__kubernetes.html.txt]
- **Deployment options**: multi-tenant cloud; single tenant (dedicated AWS account run by Resolve with KMS keys); "your cloud, ResolveAI managed" (content in your VPC); "your cloud, customer managed" (no standing access); self-hosted on request. [enterprise.html.txt, product__custom-agents.html.txt]
- **Autonomy state of the product**: read-only by default; mitigations need approval unless policy says Always allow; Omni integration read-only. Autonomous remediation is described in the labs page in future tense. [product__incidents.html.txt, marketplaces__amazon-cloudwatch-omni.html.txt, labs__agentic-system.html.txt]

## 13. Contradictions and inconsistencies between pages

1. **Model choice.** `home.html.txt` says Resolve "picks the best model for every task", and `pricing.html.txt` says "ResolveAI routes every step to the best fit". The same pricing page FAQ says "You choose a model family for each alert rule, chat or task." The two statements describe automatic routing versus user selection. Not resolved on the site.
2. **SRE-1 availability.** `about-us.html.txt` and `labs__sre-1.html.txt` present SRE-1 as introduced on 18 Nov 2026 with results. `pricing.html.txt` (dated November 2026) says Resolve SRE-1 "is coming soon" and gives no SRE-1 rate.
3. **Billing model.** `pricing.html.txt` describes Standard as pay-as-you-go with "monthly credit card billing without a commit". The "How billing works" steps and FAQ say users "buy Resolve Units up front" / "prepaid", and that all usage draws down a balance. Whether Standard is prepaid or postpaid is not clear.
4. **Team spend caps.** The FAQ says "a monthly cap for your whole organization and for each team" in general. The feature matrix puts "Team spend limits" only in Enterprise and Custom. [pricing.html.txt]
5. **Customer-managed keys and data residency.** `enterprise.html.txt` lists "Customer-managed keys" and "Data residency and retention controls" among its enterprise security features. The `pricing.html.txt` matrix marks both as absent from Standard and Enterprise, present only in Custom. The single-tenant option on `enterprise.html.txt` mentions "your KMS keys" but pricing puts single tenant only in Custom.
6. **Deployment options by plan.** `enterprise.html.txt` lists four deployment models, including "Your cloud, customer managed" and "Your cloud, ResolveAI managed". `pricing.html.txt` says Standard and Enterprise are "Hosted in ResolveAI's cloud" and only Custom is "Single-tenant or your VPC".
7. **Where credentials are stored.** `enterprise.html.txt` says "Credentials stay in your environment." `integrations__datadog.html.txt` says API credentials "are stored securely within your infrastructure and never transmitted to Resolve AI's cloud", yet its setup has the user paste the API and App keys into the Resolve UI. `integrations__google-cloud.html.txt` says a Service Account Key "is stored securely within your Resolve AI integration configuration". These cannot all hold.
8. **Pass-rate calibration.** `pricing.html.txt` and `labs__agentic-system.html.txt` say the 0.8 threshold was calibrated with "expert SREs" against a "verified reference". `labs__sre-1.html.txt` says "LLM judges" score against a "reference chain" and the threshold was calibrated with "on-call engineers". The judge and calibration groups differ.
9. **MSCI time to root cause.** `enterprise.html.txt` says "4 hrs to 14 min average time to root cause, 17x faster". `customers__msci.html.txt` gives 14 minutes for one P3 incident and "three to four hours" as the historical time just to identify the responsible system. "Average" is not supported by the story.
10. **MTTR headline versus case studies.** `home.html.txt`, `enterprise.html.txt`, `product__incidents.html.txt` and the Omni page claim "10x faster MTTR". `product__incidents.html.txt` also claims "~60% reduction in MTTR"; `customers__salesforce.html.txt` says "~60%". A 60% reduction is about 2.5x, not 10x. Case studies show 4x (Blueground), 75% (Zscaler), 72% (Coinbase), 87% (DoorDash), 17x on one incident (MSCI).
11. **Coinbase percentage.** The same Coinbase quote reads "72% faster" on `home.html.txt`, `industries__financial-services.html.txt`, `build-vs-buy.html.txt` and `product__incidents.html.txt`, and "73% faster" on `product__ai-sre.html.txt` and `product__custom-agents.html.txt`. The Coinbase story says 72%.
12. **Coinbase quote title.** The same person is "Software Engineer, Coinbase" on `customers.html.txt`, `product__ai-sre.html.txt` and `product__incidents.html.txt`, and "Staff Software Engineer, Coinbase" on `community.html.txt`, `product__custom-agents.html.txt` and `industries__financial-services.html.txt`.
13. **Andreas Gounaris title.** "Director of Engineering, Blueground" on `product__ai-sre.html.txt`; "VP of Engineering" on `product__actions.html.txt`.
14. **Chris Umbel title.** "AIOps Lead & SRE" on `build-vs-buy.html.txt` and `product__custom-agents.html.txt`; "AI SRE Lead" on `product__incidents.html.txt`. Company is Zscaler in all three.
15. **Sandeep Contractor title.** "Managing Director, Engineering, MSCI" on `customers.html.txt` and `customers__msci.html.txt`; "Managing Director, Hybrid Infrastructure Engineering" on `enterprise.html.txt`.
16. **Zscaler engineer metric wording.** `home.html.txt` says "30% fewer engineers in war rooms"; `customers__zscaler.html.txt` says "more than 30 percent fewer engineers involved per incident."
17. **Undefined accuracy claim.** "95% RCA accuracy" on `about-us.html.txt` and "95% root-cause accuracy" on the Omni page have no definition or sample. The pass-rate metric elsewhere (score 0.8 or higher) is a different measure. "2x accuracy" on the home page is "share of verified production incidents solved" with no sample size.
18. **Integration limit.** Standard plan allows "up to 5 integrations" (pricing); the site lists "60+ integrations" (incidents page). The counting unit for an integration is not defined.
19. **Hivemind scope versus tenant isolation.** `marketplaces__amazon-cloudwatch-omni.html.txt` says Hivemind is "a shared brain across thousands of SRE agents, so no investigation starts from zero." `home.html.txt` says "Customer isolated: data stays scoped to your org", and `enterprise.html.txt` says "Data isolated to your organization." The pages do not say whether Hivemind knowledge is pooled across customers.
20. **Offer size.** `primary-on-call.html.txt` says "Get $30K in tokens". `on-call-offer-terms.html.txt` gives 3 months at no cost with a monthly usage limit set by Resolve and no dollar amount.
21. **Enterprise rate table versus competitors.** The second rate table (inferred Enterprise) prices Pro Fast input at $18, above the competitor fast models at $16. The headline "25% less than the fast modes" uses the Standard table only.

## 14. Unclear items, gaps and not captured

- **Not in folder**: logo grids (empty on all pages); the SRE-1 technical report body (`labs__sre-1__paper.html.txt` is a stub); the three video vignettes; the "Read the setup guide" pages for each integration; the "Read about security" page; "Read the docs" pages for actions; the "AI ROI Playbook", buyer's guide and other ebooks; and "Explore the full platform" pages.
- **Product surfaces not described**: the Issues module has no product page (section 3.4). The "workbench" and "priority feed" are mentioned only in a customer story (section 8.8).
- **Plan matrix**: cell values for Products, Early access and the Enterprise/Custom columns of some rows are icons, not captured; section 5.6 gives inferred values.
- **Limits not stated**: API rate limits, MCP quotas, timeouts, retention periods in days, incident concurrency, maximum users above 100 on Standard, and spend limit defaults. The site states none of these numbers.
- **Versions**: no minimum version is stated for Claude Code, Codex or Cursor. The Claude Code mockup shows v2.1.141 only as a screenshot.
- **Scopes and roles**: Datadog read scopes are described as a list without naming each scope. AWS managed policies are named; no custom policy is given. Roles inside Resolve (RBAC roles, approver roles) are not listed; only "RBAC" and "admin" are named.
- **SSO and identity**: SAML and OIDC are named on the pricing page; SCIM is named; Okta and Microsoft Entra appear only in the integrations library. Which IdP is supported in which mode is not stated.
- **Webhooks**: the Datadog webhook flow is described; the webhook payload format and any Resolve-side endpoint are not described. The Resolve side of "webhook-resolveai" is the handle name only.
- **Hivemind and training data**: unclear whether customer data is used to build SRE-1 or only to evaluate it. The site says no training on customer data for "others".
- **Action policy defaults**: "New write tools start at Needs approval" is stated for MCP tools; the default for AWS, GitHub, Temporal and LaunchDarkly actions is not listed.
- **Primary on-call**: which paging tools are supported (PagerDuty, Grafana, Datadog, Rootly per the offer; "PagerDuty, Grafana, Slack" per the landing page). The escalation-window length is not stated.
- **Model identities**: "Resolve Pro" and "Resolve Pro Fast" are not tied to a named base model on the site, except that comparison models are named. The SRE-1 base is "27B" with no named family.
- **Customer-facing dates**: the Coinbase event "How Coinbase Delivers 10x Engineering using AI for Prod" shows "Watch now" with no date.
- **Duncan Winn**: company not stated on the hero story.
- **Anonymised customers**: the NoSQL company, the Financial Services Company, the Public Consumer Finance Company, the Mobile Ticketing Marketplace and the Cloud Security Provider are not named. The Mobile Ticketing Marketplace is not identified as Gametime even though Gametime is a ticketing company; do not treat them as the same.
- **Pricing tabs**: the Standard and Enterprise labels for the two token-rate sets are inferred from order (section 0).
- **Placeholder text**: `[redacted]` tokens in the Datadog FAQ and "Acme" repository paths in the Skills mockup are not real values.
- **Naming**: "Resolve", "ResolveAI" and "Resolve AI" used interchangeably; the product name is not fixed on the site.
