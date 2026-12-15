# Resolve AI (ResolveAI) - marketing site product spec, group SR1-2

Scope: 25 downloaded marketing-site text files from `/tmp/cinipal-research/groups/SR1-2`. Every file was read in full. Site navigation is stripped, so button labels appear only where the page text repeats them. Everything below is what the pages say. Items marked **[vendor claim]** are customer or vendor numbers that no independent source in this folder confirms. Items marked **[unclear]** are ambiguous on the page.

Naming: the pages use both `Resolve AI` (prompt library, page titles) and `ResolveAI` (product pages, try-for-free, calculator). The product is called "Resolve" in some FAQ answers. Treated here as one product.

## 0. Source index

| File | Page (title / H1) | Notes |
|---|---|---|
| product__overview.html.txt | Product overview: "Superhuman SREs for all your reliability work" | Platform-level claims, pillars, testimonials |
| product__issues.html.txt | Issue remediation: "Remediate underlying issues" | Issue-level workflow, outcome stats |
| product__on-call.html.txt | On-call agent: "Primary on-call on every rotation" | Page-handling timeline, FAQ |
| product__operational-tasks.html.txt | Operational tasks agent: "SREs for all your production work" | Custom SRE agents, always-on workflows |
| prompt-library.html.txt | Prompt Library index | Card list and category filters |
| prompt-library__gallery.html.txt | "Rightsizing EC2 Instances" (gallery entry) | Despite the file name, this is the Rightsizing page |
| prompt-library__Averted-a-Production-Incident-by-investigating-a-Memory-Spike.html.txt | Debugging a Memory Spike | Case study |
| prompt-library__Caught-a-performance-regression-before-it-became-an-incident.html.txt | Investigating a performance regression | Case study with Cursor PR |
| prompt-library__Designing-rate-limiter-with-production-context.html.txt | Build a rate limiter | Case study, design output |
| prompt-library__Fix-deployment-failure-and-image-regression.html.txt | Fix deployment failure | Case study |
| prompt-library__Improved-code-resiliency-to-avoid-recurring-issues.html.txt | Improving code resiliency | Case study, mentorship output |
| prompt-library__Investigating-Frontend-error-across-multiple-services.html.txt | Frontend error | Case study, incident timeline |
| prompt-library__Optimizing-metrics-cardinality-across-system-components.html.txt | Reduce metrics costs | Case study, adaptive metrics rules |
| prompt-library__Optimizing-performance-Debugging-API-Latency.html.txt | API latency improvement | Case study |
| prompt-library__Traced-deployment-failure-from-Logs-to-Dockerfile-in-minutes.html.txt | Traced deployment failure from Logs to Dockerfile | Case study |
| prompt-library__Turning-an-observation-into-an-improvement-plan.html.txt | Improving frontend performance | Case study, post-mortem style. The page title and heading differ from the file name |
| prompt-library__Understanding-k8s-cluster-infra-and-resources.html.txt | Kubernetes onboarding | Case study |
| prompt-library__Understanding-kafka-clusters-infra-health.html.txt | Kafka onboarding | Case study |
| prompt-library__kafka-consumer-lag.html.txt | Kafka Consumer Lag | Case study |
| security.html.txt | Secure agents for your enterprise | Data handling, deployment models, integrations |
| tools__build-vs-buy.html.txt | Build vs. Buy TCO Calculator (landing, gated) | Calculator summary numbers |
| tools__build-vs-buy__calculator.html.txt | Build vs. Buy TCO Calculator (interactive shell) | Only "Loading interactive calculator..." text |
| try-for-free.html.txt | Get $30K in ResolveAI tokens | Trial offer |

Not in this folder (referenced by links on the pages, content absent): "Get pricing" page, "See how it works", "AI SRE Buyers Guide", "See integrations", "Trust center", "Contact us", "Book a demo" form, the calculator's interactive results, and any product docs. Pricing is therefore not specified in this group. See section 12.

---

## 1. Product overview (platform)

Source: [product__overview.html.txt]

### 1.1 Positioning and hero

- Name on page: "ResolveAI"; tagline "Superhuman SREs for all your reliability work". [product__overview.html.txt]
- Hero sub-copy: "On the critical path for every page and ticket, with the fastest resolution". [product__overview.html.txt]
- Hero CTAs: "Book a demo", "AI SRE Buyers Guide" (nav). [product__overview.html.txt]
- Core claim: "Every SRE starts from the same Hivemind, decides with frontier production AI, and takes controlled actions inside enterprise foundations you control". [product__overview.html.txt]
- Closing CTA: "ResolveAI deploys in a day. Two weeks from shadow mode to taking live alerts." CTAs "Book a demo", "Get pricing". [product__overview.html.txt]
- Pricing link on page: "See pricing" (under "Most reliability per token"). [product__overview.html.txt]

### 1.2 Pillar 1 - "Knows what to do for every investigation and task"

Every SRE starts with a live production state and Hivemind. [product__overview.html.txt]

#### 1.2.1 Live Production Graph
- "Sees production in its most current state." [product__overview.html.txt]
- Built live from: traces, logs, metrics, deploys, and code. [product__overview.html.txt]
- Each investigation starts from "the part of production that matters". [product__overview.html.txt]
- Storage model is not stated on this page. "Live" suggests query-time construction. [unclear; product__overview.html.txt]

#### 1.2.2 Hivemind
- "A shared brain across 1000s of SRE agents" [vendor claim; product__overview.html.txt]
- Every SRE writes what it learns and recalls shared learnings when relevant. [product__overview.html.txt]
- Engineers can correct anything learned. [product__overview.html.txt]
- Operational FAQ: corrections "become reusable knowledge. The system gets more accurate over time." [product__on-call.html.txt]
- Issue page: "Hivemind ties them to the same root problem" (alerts, incidents, tickets grouped into one issue). [product__issues.html.txt]
- Operational tasks page: "Hivemind and the Production graph give each run the context a senior SRE would have." [product__operational-tasks.html.txt]
- Conflict with security page: "No Data Ingestion: We don't store or persist your raw data." Hivemind's shared learnings are stored, but the page does not say what is persisted. See section 12. [security.html.txt; product__overview.html.txt]

### 1.3 Pillar 2 - "Frontier AI built and measured for production"

SRE-1 runs in a harness built for agentic work, reasons across many hypotheses at once, and is scored by evals on every change. [product__overview.html.txt]

#### 1.3.1 ResolveAI SRE-1 (model)
- Described as "our own model" and "our frontier model for production". [product__overview.html.txt]
- "Frontier models have never trained on production. We trained SRE-1 in simulated production environments, so it matches them on hard cases at a fraction of the cost." [product__overview.html.txt]
- Also described as "a frontier domain model" that "makes the high-volume call on every page, fast and at low cost." [product__on-call.html.txt]
- Also described as "the first model specialized for managing production" and "the creator of SRE-1". [try-for-free.html.txt]
- Operational tasks: "SRE-1 makes each run fast and cheap enough to run on every deploy." [product__operational-tasks.html.txt]
- Evals: "scored by evals on every change". No eval names, metrics or harness details on these pages. [product__overview.html.txt]
- No parameter counts, context length, latency numbers or model versions on these pages.

#### 1.3.2 Massively parallel reasoning
- "Investigators chase hypotheses at once, each on the model that fits its job." [product__overview.html.txt]
- "A verifier checks every one against production evidence." [product__overview.html.txt]
- On-call page: "Hypotheses run at once, and a verifier checks each one against production before it acts." [product__on-call.html.txt]
- Issues page: "SRE-1 and Massively parallel reasoning test every hypothesis against production before a fix is proposed." (tagged "AI Lab"). [product__issues.html.txt]
- Operational tasks page: "Massively parallel reasoning verifies before it writes, rolls back, or replies." [product__operational-tasks.html.txt]
- Case studies describe parallel query fan-out. Examples: deployment, Grafana, Kubernetes APIs, and config repos queried at once in the memory-spike case. [prompt-library__Averted-a-Production-Incident-by-investigating-a-Memory-Spike.html.txt]

### 1.4 Pillar 3 - "Autonomously resolves within guardrails you set"

- "Define what it can act on, by alert type and team. Access is read-only until you widen it, and data is redacted before it leaves." [product__overview.html.txt]
- Scoping dimensions named on the page: alert type and team. [product__overview.html.txt]
- Security page says the same thing with "Granular control": limit access "to specific roles, environments, or namespaces", "query only the data you need", "customize metadata scraping frequency". [security.html.txt]

#### 1.4.1 Scoped autonomy
- "ResolveAI shadows your team first and shows its evidence on every call. Once you trust it, it handles them on its own." [product__overview.html.txt]
- Issue page: "Scoped autonomy and Platform guardrails: read-only by default, PRs for your review, every action with evidence." [product__issues.html.txt]
- Operational tasks page: "Each workflow runs with the access you grant, and nothing more. Read-only by default." [product__operational-tasks.html.txt]

#### 1.4.2 Platform security (overview summary)
- "Sensitive data is redacted, everything is encrypted in transit and at rest, and your data never trains models for anyone else." [product__overview.html.txt]
- Detailed controls are in section 7.

### 1.5 Efficiency claim
- Heading "Most reliability per token". "Every step is optimized for latency and ROI, never at the cost of the right answer." [product__overview.html.txt]

### 1.6 Customer quotes on overview page
Each quote appears more than once on the page (repetition in the source).

| Quote (abridged) | Person, title | Company | Claim type | Source |
|---|---|---|---|---|
| Moved "from hours to minutes for investigations in many incidents"; fewer engineers in war rooms; "billion-dollar ads business" | Shahrooz Ansari, Sr. Director of Engineering | DoorDash | Customer statement, no number | [product__overview.html.txt] |
| Identified dependencies; "surfaced accurate root causes 72% faster than our teams" | Angelo Marletta, Software Engineer | Coinbase | [vendor claim] 72% faster root cause | [product__overview.html.txt] |
| "Incident response at our scale isn't about collecting more signals..." | Chris Umbel, AI SRE Lead | Zscaler | Customer statement | [product__overview.html.txt] |

---

## 2. Issue remediation

Source: [product__issues.html.txt]

### 2.1 Hero and headline stats
- Title "Remediate underlying issues". Sub-line: "Finds and fixes the issues creating repeat alerts, incidents, and tickets." [product__issues.html.txt]
- CTAs: "Book a demo", "See how it works". [product__issues.html.txt]
- Headline: "Fixes root problems so they stop recurring". "ResolveAI owns the issue and drives it to a verified fix. Your team works on each problem only once." [product__issues.html.txt]
- Stat cards on hero:
  - "77%" - "fewer alerts over time as root problems get fixed" [vendor claim] [product__issues.html.txt]
  - "10x" - "faster MTTR for alerts, incidents, and tickets" [vendor claim] [product__issues.html.txt]
- Conflict: "10x faster MTTR" on this page vs "~60% decrease in MTTR across production incidents" in the "Fewer incidents, not just faster ones" section of the same page. See section 12.

### 2.2 Closing the loop (capability list)
Heading: "Closes the loop on its own within your guardrails". Sub-line: "Finds the cause, opens the fix PR, and watches the deploy until the alert stops."

| Step | Name | Page text |
|---|---|---|
| 1 | Finds one issue behind alerts and tickets | Groups alerts, incidents, and tickets into one issue. Hivemind ties them to the same root problem. |
| 2 | Proposes a fix that stops recurrence | Names the root problem and opens a fix PR. Evidence from production is attached to the diff. |
| 3 | Watches the fix after it ships | Monitors the deploy that carries the fix. Flags any degradation, then rolls back or escalates. |
| 4 | Runs custom workflows once the fix lands | Engineers set them per service, team, or issue. Hand off to coding agents, update the backlog, and more. |

Source for all four: [product__issues.html.txt]

### 2.3 Outcomes section
"Reliability outcomes beyond the issue":
- "Fixes the issue, not just the page" - each closed page is tied to its issue so the same page stops returning. Tag: "Primary on-call". [product__issues.html.txt]
- "Connects the dots during investigations" - known issues and tried mitigations in the investigation "from minute one". Tag: "Incident resolutions". [product__issues.html.txt]
- "Runs the follow-through after the fix" - workflows hand the fix to coding agents, update the backlog, close tickets. Tag: "Production automation". [product__issues.html.txt]

### 2.4 "Fewer incidents, not just faster ones"
- "80%" - "of pages closed autonomously without waking an engineer" [vendor claim] [product__issues.html.txt]
- "~60%" - "decrease in MTTR across production incidents" [vendor claim] [product__issues.html.txt]
- "77%" - "fewer alerts over time as root problems get fixed" [vendor claim] [product__issues.html.txt]

### 2.5 "Superhuman SRE for every issue"
- "Owns the issue, end to end" - from first repeat alert to verified fix; Hivemind and Production graph carry the context. [product__issues.html.txt]
- "Right about the cause, fast" (tag "AI Lab") - SRE-1 plus Massively parallel reasoning test each hypothesis before a fix is proposed. [product__issues.html.txt]
- "Within your guardrails" (tag "Security") - Scoped autonomy and Platform guardrails: read-only by default, PRs for your review, every action with evidence. [product__issues.html.txt]

### 2.6 "Built for your team"
- "Connects to your tools" - paging, observability, cloud, code tools, "with 60+ integrations". [product__issues.html.txt]
- "Works where you work" - "The fix PR and its evidence arrive in your repo, chat, terminal, or your own agents." [product__issues.html.txt]
- "Your review, your merge" - "Every fix lands as a PR with its evidence. Your team reviews and merges. Access is read-only by default, and every action carries an audit trail." [product__issues.html.txt]

### 2.7 Testimonials on this page
- DoorDash (Shahrooz Ansari), Coinbase (Angelo Marletta, "72% faster"), Zscaler (Chris Umbel). Same three quotes as the overview. [product__issues.html.txt]

---

## 3. On-call agent (Primary on-call)

Source: [product__on-call.html.txt]

### 3.1 Hero and CTAs
- Title "Primary on-call on every rotation". Sub-line: "Takes every page, closes most on its own, and escalates only when you are needed". [product__on-call.html.txt]
- CTAs: "Book a demo", "Try for free". Footer: "Two weeks to see ResolveAI hold your pager. Shadow first, then live per alert." with "Get pricing". [product__on-call.html.txt]

### 3.2 "Handles every page" - decision timeline (UI mockup)
Sub-heading: "Closes most, escalates only when needed with proposed fix". Rendered as a timeline:

| Time | Event label | Description |
|---|---|---|
| 0:00 | Page fires | ResolveAI takes it first |
| 0:50 | Decision made | Close, mitigate, or escalate |
| 5:00 | Your escalation window | No decision yet? Your engineer is paged as usual. |

- Implied rule: if no decision lands within 5:00, the engineer is paged the usual way. [product__on-call.html.txt]
- Stat tiles on this block:
  - "50s" - average time to a decision [vendor claim]
  - "80%" - of pages handled without paging [vendor claim]
  - "95%" - investigation accuracy [vendor claim]

### 3.3 "On the critical path" (capabilities)
- "Handles pages within escalation window" - works in the same window as the paging tool. If no decision lands, the engineer is paged. [product__on-call.html.txt]
- "Closes noise, benign, and known patterns" - checks each page against live production, mitigates within guardrails, closes it. [product__on-call.html.txt]
- "Escalates when needed, with a proposed fix" - pages the right engineer when urgent, with root cause, evidence, and a fix to approve. [product__on-call.html.txt]
- "Fixes issues by itself, when allowed" - applies the fix where allowed, with evidence and a full audit trail. [product__on-call.html.txt]

### 3.4 Outcomes
- "Cuts MTTR on incidents" - investigates live with every engineer, running parallel reasoning to the root cause. Tag "Incident resolution". [product__on-call.html.txt]
- "Discovers underlying issues" - finds patterns across alerts and production, proposes a fix. Tag "Issue remediation". [product__on-call.html.txt]
- "Automates operational tasks" - custom SRE agents write handoff reports and first-respond to questions and tickets. Tag "Task automation". [product__on-call.html.txt]

### 3.5 "Get peace of mind, not just RCA" (stats)
- "~60%" - decrease in MTTR across production incidents [vendor claim]
- "72%" - faster investigations on alerts and incidents [vendor claim]
- "77%" - fewer alerts over time as root problems get fixed [vendor claim]
- All three from [product__on-call.html.txt]

### 3.6 "Superhuman SRE for every alert"
- "Decides within your window" (tag "ResolveAI SRE-1"): SRE-1 makes the high-volume call on every page, fast and at low cost. [product__on-call.html.txt]
- "The right answer on almost every page" - hypotheses run at once; a verifier checks each against production before acting. [vendor claim, no number] [product__on-call.html.txt]
- "Connects the dots across alerts" (tag "Issues") - example: "It knows this is the 14th benign episode of ALT-0247 and ties repeat pages to one issue." [product__on-call.html.txt]

### 3.7 "Built for your team"
- "Connects to your tools" - paging, observability, cloud, code tools, "60+ integrations". [product__on-call.html.txt]
- "Works where you work" - "Decisions and evidence arrive in the alert thread, chat, terminal, or your own agents". [product__on-call.html.txt]
- "Shadow first, then live" - "See every call it would have made. Hand over the pager once you trust it". [product__on-call.html.txt]

### 3.8 FAQ "Before you hand over the pager"

| Question | Answer (page text) |
|---|---|
| How does Resolve get my alerts? | Resolve integrates with alerting or paging tools like PagerDuty. When an alert fires, Resolve picks it up automatically and begins investigating. |
| Does this replace my on-call rotation? | Resolve joins your rotation as your primary on-call. Engineers stay on the loop and make the final call on high-severity issues. Agents handle the investigation so engineers start with context. |
| What if the agent gets it wrong? | Engineers can review every finding. If they have to correct the agent's reasoning, those corrections become reusable knowledge. The system gets more accurate over time. |
| Can agents take action autonomously? | You define the boundary. Guardrails control what agents can do on their own versus what requires engineer approval. You set the rules. |
| What observability tools does it work with? | Datadog, Grafana, Prometheus, OpenTelemetry-based systems, and more. Resolve understands each tool's query language and data model. |
| How is this different from alert correlation tools? | Alert correlation groups related alerts. Resolve investigates them. It tells you why they're happening, with evidence from across your stack. |

Source: [product__on-call.html.txt]. Note: the FAQ says "Resolve" where the rest of the page says "ResolveAI". PagerDuty is also named on [try-for-free.html.txt].

### 3.9 Testimonials on this page
- Figma (Al Kemner, Head of Reliability & Forward Deployed Engineering): faster answers, shared context across on-call rotations. [product__on-call.html.txt]
- Salesforce (Bhupesh Patel, Software Engineering Principal Architect; CRM Analytics team): "In the first few weeks of our dark launch testing, ResolveAI has closed more than 70% of our paging alerts without waking an engineer, with high accuracy." Plan: "put ResolveAI Primary On-call in our paging path as our first responder." [vendor-quoted customer claim; product__on-call.html.txt]
- Snowflake (Manu Garg, Principal Engineer): plan to bring ResolveAI "into our on-call workflow as a primary on-caller". Future-tense goal. [product__on-call.html.txt]

---

## 4. Operational tasks agent (custom SRE agents)

Source: [product__operational-tasks.html.txt]. No separate custom-agent page in this folder.

### 4.1 Hero
- Title "SREs for all your production work". Sub-line: "Custom superhuman SRE agents with full production context run the automation around every service." [product__operational-tasks.html.txt]
- Headline: "Custom SRE agents for every task to run production". "Delegate the work across the lifecycle: monitors every deploy, answer questions, close alerts, write reports, and suggest what to fix next." [product__operational-tasks.html.txt]
- Headline: "Always-on SREs that get the job done for you". "Describe the work once and ResolveAI spins up agents to do the job continuously, without you building or hosting anything." [product__operational-tasks.html.txt]

### 4.2 Task types (agent templates named on the page)

| Task type | Page text | Behavior stated |
|---|---|---|
| First responder to support tickets | Answers each ticket with what production shows. Links the alert, the deploy, or the issue behind it. | Answers and links |
| Monitors changes and deployments | Watches each deploy on the signals and window you set. On drift it investigates, rolls back, or pages the owner. | Three actions on drift: investigate, roll back, page owner. Signals and window are user-set |
| Watches services for anomalies | Watches a service against its own baseline. Catches the anomaly early and mitigates it, or pages the owner. | Baseline-relative detection; mitigate or page |
| Writes the operational reports and handoffs | Writes handoffs, postmortem drafts and weekly reports from live production data, with the evidence linked. | Handoffs, postmortem drafts, weekly reports |

Source: [product__operational-tasks.html.txt]. Also: "Every deploy, every ticket, every Monday" as examples of routine work cadence. [product__operational-tasks.html.txt]

### 4.3 Capabilities
- "Runs the routine work, every time" - Hivemind and Production graph give each run senior-SRE context. [product__operational-tasks.html.txt]
- "Right before it acts" (tag "AI Lab") - SRE-1 makes each run fast and cheap enough for every deploy; massively parallel reasoning verifies before it writes, rolls back, or replies. [product__operational-tasks.html.txt]
- "Within your guardrails" (tag "Security") - each workflow runs with granted access; every run leaves an audit trail. [product__operational-tasks.html.txt]

### 4.4 Configuration model
- "Configure in plain language" - describe the work, the trigger, and the limits. ResolveAI sets it up and runs it. "Nothing to build or host." [product__operational-tasks.html.txt]
- "Scoped autonomy" - each workflow runs with the access granted and nothing more. Read-only by default. [product__operational-tasks.html.txt]
- "Every run leaves a trail" - what it read, what it did, and who approved it, "in one audit log you can open from the thread." [product__operational-tasks.html.txt]
- Settings named on the page: trigger (page examples: "every deploy, every ticket, every Monday"), signal and window (deploy watch), baseline (service anomaly watch), limits (guardrails). No UI field names or enum values given. [product__operational-tasks.html.txt]

### 4.5 Outcomes
- "Fewer pages to begin with" - deploy and service watches catch degradation before it pages. Tag "Primary on-call". [product__operational-tasks.html.txt]
- "Evidence ready when an incident starts" - watches and reports feed the investigation from minute one; cuts MTTR. Tag "Incident resolutions". [product__operational-tasks.html.txt]
- "Follow-through after every fix" - workflows hand the fix to coding agents, update the backlog, close tickets. Tag "Issue remediation". [product__operational-tasks.html.txt]

### 4.6 Testimonials
Same set as the other product pages (DoorDash, Coinbase, Zscaler). [product__operational-tasks.html.txt]

---

## 5. Prompt library

Sources: [prompt-library.html.txt] (index), [prompt-library__gallery.html.txt] (Rightsizing page), and the 17 case-study files named below.

### 5.1 Index and filters
- Page title: "Resolve AI prompt library". Sub-line: "Explore how Resolve AI helps with resolving incidents, optimizing costs, and building with production context". [prompt-library.html.txt]
- Filter tabs: All, Development, Incidents, Onboarding, Optimization. [prompt-library.html.txt]
- Index cards (title / category / case):

| Card title | Category | Case description | Case file |
|---|---|---|---|
| Fix deployment failure | Incidents | Debugging Deployment Failures and Image Regressions | prompt-library__Fix-deployment-failure-and-image-regression.html.txt |
| Frontend error | Incidents | Investigating Frontend error across multiple services | prompt-library__Investigating-Frontend-error-across-multiple-services.html.txt |
| API latency improvement | Optimization | Identifying API Slowdowns and Tracing to Code Changes | prompt-library__Optimizing-performance-Debugging-API-Latency.html.txt |
| Build a rate limiter | Development | Designing a multi tenant rate limiter with production context | prompt-library__Designing-rate-limiter-with-production-context.html.txt |
| Kafka onboarding | Onboarding | Onboarding into kafka clusters, their infra, and health used in production | prompt-library__Understanding-kafka-clusters-infra-health.html.txt |
| Kubernetes onboarding | Onboarding | Understanding k8s cluster infrastructure and resource allocation | prompt-library__Understanding-k8s-cluster-infra-and-resources.html.txt |
| Kafka Consumer Lag | Incidents | Diagnosing recurring consumer lag spikes and poll timeouts | prompt-library__kafka-consumer-lag.html.txt |
| Rightsizing EC2 Instances | Optimization | Analyze CPU utilization across EKS worker nodes for over-provisioning | prompt-library__gallery.html.txt |

- Other case files not shown as index cards on this index page: Memory Spike (Incidents), Caught a performance regression (no category shown), Improving code resiliency (Optimization), Reduce metrics costs (Optimization), Traced deployment failure (Incidents), Improving frontend performance (no category shown). The index page shows the 8 cards above and "Recommended" links on each case. [prompt-library.html.txt and the case files]
- Each case page has the same structure: title, category, one-paragraph prompt or problem, "What makes this hard?" (manual steps list), "How did Resolve AI help?" (findings), outcome, and "Recommended" links. Pages with a Slack-question framing use the phrase "Question in Slack triggered Resolve AI".

### 5.2 Case: Debugging a Memory Spike (Incidents)
Source: [prompt-library__Averted-a-Production-Incident-by-investigating-a-Memory-Spike.html.txt]

- Summary: a feature-flag rollout caused a memory increase in a critical service. Alert: `KubeDeploymentReplicasMismatch` for `svc-entity-graph`.
- Trigger: engineer Iain asked in Slack: "were there any changes to svc-entity-graph yesterday afternoon that might have increased memory usage or introduced a leak?"
- Parallel queries named: deployment systems (changes to svc-entity-graph); configuration repos (parse changes, identify new feature flags); Grafana (historical memory metrics of specific pods); Kubernetes APIs (confirm pod resource definitions unchanged).
- Finding: a code change enabling new ingestion pipelines via feature flag `ingestRawObjectsToEG` rolled out at 4:54 PM. Memory for new pods spiked around the same time.
- Follow-up question about the fix. Output: a step-by-step procedure to disable the flags, with "coordinate with your team", "use a low-traffic period", and a pre-planned rollback plan.
- Outcome (vendor): averted cascading failure; investigation from hours to minutes; fix deployed; "10-minute resolution" in summary.
- Author: Steven Karis, Chief Architect & Founding Engineer, "focused on building the agentic AI systems that powers Resolve's AI Production Engineer". Prior roles: Splunk, Uber. [same file]
- Customer quote: "This would have taken us half a day..." (attributed to the customer engineer context, no company named). [same file]

### 5.3 Case: Investigating a performance regression (Incidents-style, no category shown)
Source: [prompt-library__Caught-a-performance-regression-before-it-became-an-incident.html.txt]

- Problem: frontend `/api/data` response times rising over days, spikes at peak. No critical alert fired.
- Finding: a recently added database connectivity check, `select count(1) from product;`, in the AdService `getAds` method, executing on every ad request. Amplified because each frontend request triggers multiple ad fetches.
- Exact location given: `src/ad/src/main/java/oteldemo/AdService.java`, method `getAds`.
- Output: explanation plus alternatives for keeping a connectivity check off the request path.
- Integration: "@Cursor create a pr for this command" produced a PR with commit messages and code changes. Output "ready for deployment".
- Outcome: "5-minute resolution" (vendor). Author: Spiros Xanthos, Founder and CEO (bio: helped create OpenTelemetry; founded Log Insight, acquired by VMware; founded Omnition, acquired by Splunk; SVP and GM Observability at Splunk).

### 5.4 Case: Build a rate limiter (Development)
Source: [prompt-library__Designing-rate-limiter-with-production-context.html.txt]

- Prompt: design a new system component by analyzing codebase architecture, measuring production behavior from traces and metrics, identifying abuse patterns in logs, and generating implementation-ready specifications with evidence-based quotas.
- Data used: code (14 files), APM traces in Tempo, logs in Loki, metrics.
- Findings:
  - Code: checkout triggers 11 downstream services; Kafka message flows; JWT-based tenant identification.
  - Traces: 48-56 spans per checkout; 4-6s latency; Kafka introduces retry behavior.
  - Logs: 178 SSL failures from a single IP; database connection pool exhaustion; 1700% traffic spike on the metrics API.
  - Amplification: product-catalog called by multiple services in parallel during checkout.
  - Traffic distribution: 3,848 requests over 1 hour: 37% products, 25% recommendations, 12% checkout.
- Quotas proposed:
  - Free tier checkout: 5/min (vs observed 478/hr).
  - Products: 60/min ("matching measured 1,432/hr").
  - Per-IP limits after single-IP SSL failures.
  - Checkout requires idempotency keys with a 300 s deduplication window.
- Output: design doc with "implementation-ready LUA scripts", rollout phases with validation queries, cost-based quotas from fan-out patterns.
- Arithmetic note: 1,432/hr is about 24/min, not 60/min. The "matching" claim does not hold on the page's own numbers. See section 12.

### 5.5 Case: Fix deployment failure (Incidents)
Source: [prompt-library__Fix-deployment-failure-and-image-regression.html.txt]

- Prompt: investigate deployment alerts, check pod status, analyze container crash logs, review recent deployment changes, compare image versions, explain rollback path.
- Findings (ad service): 0 of 3 replicas available; all three in CrashLoopBackOff; OpenTelemetry Java agent initializes, then exit code 1 within seconds, then graceful gRPC server shutdown.
- Root cause: rolling deployment introduced an older image version that crashes on startup.
- Timeline: rolling deployment starts; pods scheduled; Java agent loads; first pod crashes ~4 s later; remaining pods crash; alert fires.
- Limitation stated: exit code 1 but no error messages or stack traces in logs.
- Recommended action: roll back to the previous working version, then investigate the older image.
- Output: "structured incident report" described as having "four critical components"; the page names Root Cause Analysis, Causal Timeline and Impact Assessment (three named). See section 12.

### 5.6 Case: Improving code resiliency (Optimization)
Source: [prompt-library__Improved-code-resiliency-to-avoid-recurring-issues.html.txt]

- Follows the perf-regression case. Output: PR via Cursor for the latency fix, then "engineering mentorship".
- Recommendations: avoid unnecessary blocking calls; timeouts and circuit breakers; dependency injection; interface-based design; separation of concerns.
- Named tools: Resilience4j, SonarQube, Error Prone. Stack named: Java / Spring Boot.
- Process items: static analysis rules, PR checklist, integration and load tests, production metrics and observability.
- Author: Spiros Xanthos (same bio as 5.3).

### 5.7 Case: Frontend error across multiple services (Incidents)
Source: [prompt-library__Investigating-Frontend-error-across-multiple-services.html.txt]

- Prompt: investigate a frontend-error alert across logs, traces, metrics, infra changes; build causal timeline; check cascading.
- Findings:
  - Cart service: 8,500-request traffic spike at 07:03:56; complete crash at 07:04:35; P95 latency 15,000 ms from 07:12:07.
  - Traces: 452 error spans; flagd service 100% error rate for `authSigningKey` feature flag; flagd pod restarts from 07:07:32.
  - Logs: 363 error logs, 100% failure, zero successful transactions; 327 connection-refused errors (90%) to cart at `172.20.117.2:8080`.
  - Blast radius: frontend HTTP 500 on `/api/checkout`; shipping quote failures; 31 PostgreSQL connection resets 07:21:49 to 07:40:47.
  - Timeline: cart outage 07:04:35; frontend errors start 07:21:22 (17 min later); alert fires 07:21:30; cart recovery 07:22:45; alert clears 07:40:30.
- Open item: source of the 8,500-request spike unknown (load test, bot, or surge).
- Output: "structured incident report" with "four critical components"; named: Root Cause Analysis, Impact Assessment.
- Impact claim: "36-minute outage"; all users got HTTP 500.

### 5.8 Case: API latency improvement (Optimization)
Source: [prompt-library__Optimizing-performance-Debugging-API-Latency.html.txt]

- Prompt: identify degraded endpoints, trace to slow dependencies, find responsible code change. Data: Tempo traces, week-over-week.
- Findings: ad service DB queries up 85% (117 ms to 216 ms average), worst case 17 s; SQL `select count(?) from product` affects 89.2% of queries.
- Location: `AdService.java` line 219, `getAds()`. Git commit `80dd1d5`, June 17, 2025.
- Recommendations: add connection pooling (HikariCP); cache the count; make it async; or remove it (count not used in ad selection logic).
- Note: the tools named as disconnected: APM, GitHub, git history, code search (5 tools).

### 5.9 Case: Kubernetes onboarding (Onboarding)
Source: [prompt-library__Understanding-k8s-cluster-infra-and-resources.html.txt]

- Output: full cluster map with namespaces, deployments, pods, resource allocations, node topology, networking controllers, AWS region and AZ placement.
- Namespaces: 6 total; `ecommerce-app` (21 deployments, 44 pods); `kube-system` (2 deployments, 7 pods); others: satellite, karpenter, infra-system, amazon-guardduty. Total 27 deployments, 57 pods.
- Resources: 9.2 Gi memory allocated across 21 ecommerce deployments; no CPU requests or limits anywhere. Largest: kafka and load-generator (1,500 Mi each); cart (2 replicas, 1 Gi each); fraud-detection (2 replicas, 750 Mi each).
- Topology: AWS us-east-2; 7 nodes over 3 AZs: us-east-2a (2 Fargate + 1 EC2 r7g.xlarge ARM64); us-east-2b (1 Fargate); us-east-2c (3 Fargate).
- Controllers: AWS VPC CNI (`aws-node`, `warm-ip-target=1`); AWS EBS CSI (`ebs-csi-controller`, 2 replicas; `ebs-csi-node` daemonset); kube-proxy.
- Finding: system daemonsets run only on the single EC2 node. Called a single point of failure for system networking and storage.
- Gap: node-level CPU metrics unavailable; metrics lack node hostname labels; EC2 node only ~7 hours old, so no 2-day history.
- Output includes a generated Mermaid diagram.

### 5.10 Case: Kafka onboarding (Onboarding)
Source: [prompt-library__Understanding-kafka-clusters-infra-health.html.txt]

- Prompt: map Kafka architecture from infra config, trace producers and consumers in code, visualize flows, check health in dashboards, identify security issues with prioritized remediation.
- Producer: checkout service publishes `OrderResult` protobuf to topic `orders` from `src/checkout/kafka/producer.go`.
- Consumers: accounting and fraud-detection consume `orders`; init containers wait for Kafka health.
- Languages named in code search: Go, C#, Kotlin.
- Infra: a single Kafka broker, plaintext protocol.
- Health: checkout P99 15,000 ms spikes with a daily pattern; 100% error spike at one timestamp; frontend outage from 08:15 UTC.
- Security findings: no SASL on any service; insecure gRPC; hardcoded JWT key; no security contexts on the three deployments.
- Gap: no Kafka-specific infra metrics; CPU, memory, network queries timing out.
- Output: file citations and line numbers on every finding.

### 5.11 Case: Kafka Consumer Lag (Incidents)
Source: [prompt-library__kafka-consumer-lag.html.txt]

- Alert: consumer lag on `fraud-detection` processing orders; lag above 7,000 records in business hours.
- Pattern: daily recurring spikes of 5,000-7,000 records every 24 h.
- Poll timeouts at exact 5-minute marks (10:15, 10:20, 10:25).
- Causal chain: processing delay causes missed `poll()` calls within the 45-second session timeout; consumer group ejections; rebalance cascades (generations 7, 8, 9).
- Root commit: April 30, 2024, which introduced intentional processing delays "to introduce a consumer side delay leading to a lag spike".
- Ruled out: infra failure (both pods stable, 0 restarts, no deployments during incident).
- Recovery: lag cleared by 10:34 am once processing resumed.
- Classification: "a demo scenario, not a production bug requiring immediate mitigation". This page is therefore a demo-scenario case, not an unplanned production incident.

### 5.12 Case: Reduce metrics costs (Optimization)
Source: [prompt-library__Optimizing-metrics-cardinality-across-system-components.html.txt]

- Start: 1.5M time series; cardinality costs and slow queries.
- Top 5 series counts: `traces_spanmetrics_latency_bucket` 238,845; `grpc_server_latency_bucket` 40,346; `http_server_duration_milliseconds_bucket` 37,665; `graph_ingestion_replay_queue_latency_ms_bucket` 36,585; `http_client_duration_milliseconds_bucket` 34,720. Top 5 total 388,161 (about 26%).
- Label analysis examples: `traces_spanmetrics_latency` has `span_name` (160 values), `__metrics_gen_instance` (96), `job` (23). `http_server_duration` has `net_host_name` (612), `satelliteGroupId` (404), `instance` (231). `grpc_server_latency` has `orgId` (164), `method` (86), `method2` (85).
- Source attribution: `__metrics_gen_instance` from the OpenTelemetry Collector spanmetrics connector in `otelcol-config.yml`; `net_host_name` from Kubernetes per-pod instrumentation; `method2` a Grafana dashboard duplicate of `method`.
- Existing rules: 54 adaptive metrics rules; none cover the top 5. Existing rules drop 11 labels from `rpc_server_duration_milliseconds_bucket` but miss 388,161 series.
- Proposed: drop `__metrics_gen_instance` and `instance` from `traces_spanmetrics_latency_bucket`: 238,845 to about 2,500 (95x). Drop `net_host_name` from `http_server_duration_milliseconds_bucket`.
- Five new rules with `drop_labels` and `sum:counter` aggregations; expected 1.5M to about 1.1M (26%).
- Arithmetic note: the page's "252,414 series" for `__metrics_gen_instance` exceeds the 238,845 total for the metric. See section 12.
- Text gap: the page's underscore prefix is missing from the source text in one sentence (shows as "()"). [prompt-library__Optimizing-metrics-cardinality-across-system-components.html.txt]

### 5.13 Case: Traced deployment failure from Logs to Dockerfile (Incidents)
Source: [prompt-library__Traced-deployment-failure-from-Logs-to-Dockerfile-in-minutes.html.txt]

- Service `svc-analysis`; pods in CrashLoopBackOff across multiple pods.
- Log pattern: repeated failures loading the `node-canvas` native module (`canvas@3.1.2`, `lib/bindings.js`).
- Root cause: missing system libraries for node-canvas.
- Code location: service uses base image `node-prod-base`, defined in `.github/src/base/node-prod/Dockerfile`.
- Fix proposed: `build-essential`, `libcairo2-dev`, `libpango1.0-dev`, `libjpeg-dev`, `libgif-dev`, `librsvg2-dev`; either service-level or base-image fix (base image recommended for all Node.js services).
- Author: Steven Karis (no author bio block; "## Resolve AI" heading).
- Quote: "From mysterious deployment failure to specific infrastructure fix in minutes." [same file]

### 5.14 Case: Improving frontend performance (no category shown; file "Turning an observation into an improvement plan")
Source: [prompt-library__Turning-an-observation-into-an-improvement-plan.html.txt]

- Start: an engineering hunch about ad-service performance patterns over recent weeks. Asked proactively, no alert.
- Finding: a June 17 code change added a blocking SQL query (`select count(1) from product;`) run on every ad service request, opening new JDBC connections each time. Degradation: higher latency, more frontend `/api/checkout` errors, stress under load.
- Output: a post-mortem-style analysis, plus recommendations: PR templates; code review database-impact checks; mandatory performance tests for query-heavy changes; service-level latency monitoring; developer training on N+1 and connection pooling.
- Remediation: integrated with Cursor.
- Author: Spiros Xanthos.

### 5.15 Case: Rightsizing EC2 Instances (Optimization)
Source: [prompt-library__gallery.html.txt]

- Prompt: analyze CPU utilization across EKS worker nodes for over-provisioning; recommend instance types.
- Data: Cost Explorer, CloudWatch metrics, EC2 configuration, in one query.
- Findings:
  - Fleet: 4 homogeneous instances across 3 subnets.
  - Cost: $103.93/month compute per instance; $416/month at current 4-instance steady state.
  - CPU: 4-9% average; peak 22-38% over 24 hours.
  - Pattern: low baseline with occasional spikes; suits burstable instances.
  - Architecture: Graviton already in use; migration low-risk.
- Recommendation: `t4g.medium`. Claimed saving: "$319/month annually". Unit is ambiguous. See section 12.

### 5.16 Case-study summary table

| Case | Category | Tools/data sources named | Output form | Source file |
|---|---|---|---|---|
| Memory spike | Incidents | Slack, deploy system, config repo, Grafana, Kubernetes API | Procedure with rollback plan | prompt-library__Averted-... |
| Perf regression | (none shown) | traces and deploy history (trace source not named), Cursor | PR via Cursor | prompt-library__Caught-... |
| Rate limiter | Development | code, Tempo, Loki, metrics | design doc with LUA | prompt-library__Designing-rate-limiter-... |
| Deployment failure | Incidents | alerts, kubectl, container logs, deploy history | incident report, rollback path | prompt-library__Fix-deployment-failure-... |
| Code resiliency | Optimization | code, Cursor | PR and mentoring plan | prompt-library__Improved-code-resiliency-... |
| Frontend error | Incidents | logs, traces, metrics, infra changes | incident report, timeline | prompt-library__Investigating-Frontend-error-... |
| Metrics cost | Optimization | metrics DB, code, adaptive-metrics config | five rule configs | prompt-library__Optimizing-metrics-cardinality-... |
| API latency | Optimization | Tempo traces, code, git | fix recommendations | prompt-library__Optimizing-performance-Debugging-API-Latency.html.txt |
| Trace deployment failure | Incidents | pod logs, codebase, Dockerfile | Dockerfile change | prompt-library__Traced-deployment-failure-... |
| Frontend performance (post-mortem) | (none shown) | code, deploy history, weeks of logs | improvement plan, PR | prompt-library__Turning-an-observation-... |
| K8s onboarding | Onboarding | kubectl-equivalent, AWS topology, metrics | Mermaid diagram, inventory | prompt-library__Understanding-k8s-... |
| Kafka onboarding | Onboarding | K8s, code (Go, C#, Kotlin), dashboards | architecture map, security findings | prompt-library__Understanding-kafka-... |
| Kafka consumer lag | Incidents | Grafana, K8s, Kafka metrics, logs, git | root cause and causal chain | prompt-library__kafka-consumer-lag.html.txt |
| Rightsizing EC2 | Optimization | Cost Explorer, CloudWatch, EC2 config | recommendation | prompt-library__gallery.html.txt |

### 5.17 Author bios on prompt-library pages
- Spiros Xanthos, Founder and CEO: "loves learning from customers and building"; helped create OpenTelemetry; started Log Insight (acquired by VMware) and Omnition (acquired by Splunk); most recently SVP and GM of Observability at Splunk. [Caught, Improved-code-resiliency, Turning files]
- Steven Karis, Chief Architect & Founding Engineer: founding engineer, building the agentic AI systems behind "Resolve's AI Production Engineer"; previously Splunk and Uber. [Averted, Traced files]

---

## 6. Security and trust

Source: [security.html.txt]

### 6.1 Headline and positioning
- "Secure agents for your enterprise". "Running in production at global scale in the most regulated and security conscious environments." [security.html.txt]

### 6.2 "Built to securely use your data without compromising privacy"

| Control | Page wording |
|---|---|
| No write access | "Your data remains unchanged." |
| Least privilege | "Access is limited to what's necessary for task execution." |
| No data ingestion | "We don't store or persist your raw data." |
| No data mixing | "Your data is never combined with other customers' data." |
| No cross-customer models | "Your data isn't used to train models for others." |
| Exclusive fine-tuning | "Models are tailored specifically to your data and needs." |

Source: [security.html.txt]. Also in overview: "data is redacted before it leaves"; "your data never trains models for anyone else". [product__overview.html.txt]

### 6.3 Trust and compliance
- "designed to meet stringent compliance standards, starting with SOC 2 Type II certification, GDPR, and HIPAA." [security.html.txt]
- Wording: "SOC 2 Type II certification" is the only item described as a certification. GDPR and HIPAA are described as design targets. [unclear; security.html.txt]
- Trust center: link "Go to trust center" (target not in folder).
- "We are committed to expanding our compliance framework by collaborating closely with customers."

### 6.4 Deployment models

| Model | Page description | Action |
|---|---|---|
| Shared | "Secure multi-tenant environment with satellite deployment for increased data access controls" | - |
| Dedicated | "Single tenant cloud deployment with bring your own keys for added security." | "Contact us" |

[security.html.txt]

### 6.5 Unified enterprise control (satellite gateway)
- "The Resolve AI satellite acts as a robust and secure gateway, providing flexible options for data access."
- Two configurations: (a) metadata access from Kubernetes environments only; (b) secure proxy that transmits data from developer and on-call tools.
- Granular control:
  - Query only the data needed for an investigation.
  - Customize metadata scraping frequency.
  - Limit access to specific roles, environments, or namespaces.
- Authentication: SSO and RBAC. Service accounts and secure tokens for cloud-to-cloud auth; "data access is restricted to authorized users and processes".
- Whether the satellite runs in the customer network is implied by "gateway" and "proxy", not stated. [unclear; security.html.txt]

### 6.6 Secure integrations
- Connectivity: MCP, APIs, Webhooks.
- Auth: "token or API keys for auth and encryption, and private connections". [security.html.txt]
- Integration categories shown as logos or tags: Logs, Traces, Metrics, Dashboards, Infrastructure, Code. [security.html.txt]
- Link "See integrations" (target not in folder).

### 6.7 Encryption and data handling claims (cross-page)
- Encryption in transit and at rest. [product__overview.html.txt]
- Data redaction before data leaves. [product__overview.html.txt]
- Audit trail on each action; "one audit log you can open from the thread". [product__operational-tasks.html.txt]
- Shadow mode before live actions. [product__overview.html.txt; try-for-free.html.txt]
- Access: "read-only by default". [product__issues.html.txt; product__operational-tasks.html.txt]

---

## 7. Integrations and interaction surfaces (cross-page)

- Paging / alerting: PagerDuty (named on on-call page and try-for-free); Grafana (alerting); Datadog; Rootly (try-for-free). [product__on-call.html.txt; try-for-free.html.txt]
- Observability: Datadog, Grafana, Prometheus, OpenTelemetry-based systems. Traces (Tempo), logs (Loki), and metrics (Grafana metrics; OpenTelemetry Collector spanmetrics). [product__on-call.html.txt; prompt-library case files]
- Cloud and infra: AWS (Cost Explorer, CloudWatch, EKS, Fargate, EC2, EBS CSI, VPC CNI, GuardDuty namespace seen). Kubernetes APIs. [prompt-library files]
- Code and deploy: GitHub (PRs, repos), Dockerfiles in repos, git history, config repos, feature-flag systems (`flagd` flag `authSigningKey`). [prompt-library files]
- Coding agents: Cursor (the command text `@Cursor create a pr for this command` is quoted; the page does not say how the command is invoked). [prompt-library__Caught-...; prompt-library__Turning-...]
- Chat: Slack ("Question in Slack triggered Resolve AI"). [prompt-library__Averted-...; prompt-library__Caught-...]
- Terminal and own agents: "your repo, chat, terminal, or your own agents". [product__issues.html.txt]
- Backlog and tickets: update backlog, close tickets. [product__issues.html.txt; product__operational-tasks.html.txt]
- Support tickets: first-responder to support tickets. [product__operational-tasks.html.txt]
- Integration count: "60+ integrations". [product__issues.html.txt; product__on-call.html.txt; product__operational-tasks.html.txt]
- Named but not detailed: MCP, APIs, Webhooks, SSO, RBAC. [security.html.txt]
- Unnamed: which integrations are in the "60+" set is not listed in this folder. [gap]

### 7.1 Where the output lands
- Fix PR with evidence attached, in the customer's repo. [product__issues.html.txt]
- Alert thread, chat, terminal, own agents. [product__on-call.html.txt; product__issues.html.txt]
- Mermaid diagrams. [prompt-library__Understanding-k8s-...]
- Structured incident reports (Root Cause Analysis, Causal Timeline, Impact Assessment, sometimes "Recommended resolution path"). [prompt-library files]

---

## 8. Workflows (as described on the pages)

### 8.1 Incident response (on-call path)
1. Alert fires in paging tool (PagerDuty or similar). The agent picks it up automatically. [product__on-call.html.txt]
2. Agent starts the decision timer (0:00). Investigates in parallel across hypotheses. [product__on-call.html.txt]
3. At about 0:50 the agent decides: close, mitigate, or escalate. [product__on-call.html.txt]
4. If it closes or mitigates within guardrails, the page closes. [product__on-call.html.txt]
5. If it escalates, the page goes to the right engineer with root cause, evidence, and a proposed fix to approve. [product__on-call.html.txt]
6. If no decision by 5:00, the engineer is paged as usual. [product__on-call.html.txt]
7. Shadow mode: the agent records the calls it would make without acting. Then live per alert. [product__on-call.html.txt; product__overview.html.txt]
8. If the agent is wrong, engineers review findings and correct reasoning; corrections persist as shared knowledge. [product__on-call.html.txt]

### 8.2 Issue remediation loop
1. Group related alerts, incidents, tickets into one issue (Hivemind). [product__issues.html.txt]
2. Name the root problem; open a fix PR with production evidence attached. [product__issues.html.txt]
3. Engineer reviews and merges. [product__issues.html.txt]
4. Watch the deploy carrying the fix. On degradation: roll back or escalate. [product__issues.html.txt]
5. Run follow-up workflows: coding agent handoff, backlog update, ticket close. [product__issues.html.txt]
6. Repeat alert volume tracked as "fewer alerts over time". [product__issues.html.txt]

### 8.3 Operational workflow setup (custom agent)
1. Describe the work, trigger, and limits in plain language. [product__operational-tasks.html.txt]
2. ResolveAI sets up and runs the agent continuously. Nothing to build or host. [product__operational-tasks.html.txt]
3. Each run: trigger, check against production, verify before acting, leave an audit trail. [product__operational-tasks.html.txt]

### 8.4 Interactive investigation (Slack question)
1. Engineer asks a question in Slack about a service or alert. [prompt-library__Averted-...; prompt-library__Caught-...]
2. Agent queries deploys, configs, metrics, logs, traces, Kubernetes in parallel. [prompt-library files]
3. Agent answers with the cause and evidence, then, on follow-up, a fix procedure. [prompt-library__Averted-...]
4. Engineer asks for a fix; agent opens a PR (via Cursor integration) or gives the file location. [prompt-library__Caught-...; prompt-library__Traced-...]

---

## 9. Pricing, offers and tools

### 9.1 Trial offer ("Get $30K in ResolveAI tokens")
Source: [try-for-free.html.txt]

- Offer: "$30K in ResolveAI tokens". Qualifying teams. "Our team sets it up with you."
- Set-up steps:
  1. Set up with the ResolveAI team: connect to paging tool (PagerDuty, Grafana, Datadog, or Rootly), observability, and code.
  2. Shadow first: runs alongside on-call; recommends actions before taking any.
  3. Go live on your terms: closes alerts or escalates with a proposed fix, within guardrails you set.
  4. No auto-renewal: when the $30K is used, the customer decides whether to continue on a paid plan.
- Form fields: First name (required), Last name (required), Work email (required), "I agree to the offer terms" (required). Button: "Get $30K in ResolveAI tokens".
- Testimonials: Salesforce (Bhupesh Patel) "closed more than 70%"; Figma (Al Kemner); Snowflake (Manu Garg) "investigate alerts, help drive the fix, confirm the fix holds, and escalate only when human judgment is needed". [try-for-free.html.txt]
- Logo wall: a block of customer logos with no names in the extracted text. Count not reliable. [try-for-free.html.txt; security.html.txt]

### 9.2 Pricing
- "Get pricing" and "See pricing" links on overview, on-call, issues, operational pages. [product__overview.html.txt; product__on-call.html.txt; product__issues.html.txt; product__operational-tasks.html.txt]
- No price list, tiers, seats, per-alert or per-token rates exist in this folder. The only pricing number on the vendor's own pages is the $30K trial token grant. [gap]

### 9.3 Build vs. Buy TCO calculator
Source: [tools__build-vs-buy.html.txt]; interactive shell at [tools__build-vs-buy__calculator.html.txt] (content: "Loading interactive calculator...").

- Purpose: model the Year 1 and steady-state cost of an in-house AI SRE agent. "defaults drawn from 800+ real account profiles" [vendor claim].
- Gated: "Full name (required)", "Work email (required)", "Open Calculator".
- Sample output on landing page (illustrative defaults, not ResolveAI price):

| Line | Value |
|---|---|
| Total Year 1 TCO | $1.56M |
| Annual steady-state | $1.27M |
| Time to production | 3 months |
| People | $801K |
| LLM tokens | $0K |
| Infrastructure | $582K |
| Ops tooling | $175K |

- Breakdown: Build phase (one-time) $289K; Ongoing maintenance team $512K; Infrastructure (cluster sizing + multiplier) $582K; Tooling, security and compliance $175K.
- Arithmetic check: 289 + 512 + 582 + 175 = 1,558 (matches $1.56M). Steady state 512 + 582 + 175 = 1,269 (matches $1.27M). People = 289 + 512 = 801 (matches).
- Categories described: "five cost categories ... people, LLM tokens, infrastructure, evals, and operational tooling". The displayed summary has no evals line. [unclear]
- Deliverable: "a PDF to take to finance". "Year 1 and steady-state number, broken down by category".
- Target: "Engineering leaders comparing in-house AI for production against a managed platform."
- Inputs described: team, region, alert volume, infrastructure.

---

## 10. Customers, metrics and testimonials (consolidated)

| Customer | Named person/title | Metric or claim | Type | Source |
|---|---|---|---|---|
| DoorDash | Shahrooz Ansari, Sr. Director of Engineering | "hours to minutes for investigations in many incidents"; fewer engineers in war rooms | customer statement | [product__overview.html.txt] |
| Coinbase | Angelo Marletta, Software Engineer | "surfaced accurate root causes 72% faster than our teams" | customer statement with number | [product__overview.html.txt] |
| Zscaler | Chris Umbel, AI SRE Lead | "understanding why something is failing ..." | customer statement | [product__overview.html.txt] |
| Figma | Al Kemner, Head of Reliability & Forward Deployed Engineering | faster answers; shared context across rotations; fewer recurring problems | customer statement, no number | [product__on-call.html.txt] |
| Salesforce | Bhupesh Patel, Software Engineering Principal Architect (CRM Analytics) | "closed more than 70% of our paging alerts without waking an engineer" in dark launch; planned as first responder | customer statement with number, dark-launch scope | [product__on-call.html.txt] |
| Snowflake | Manu Garg, Principal Engineer | plan to bring into on-call as primary on-caller | customer statement, future plan | [product__on-call.html.txt] |
| Unnamed engineer (Iain) | — | memory spike case | case study | [prompt-library__Averted-...] |

Product-wide vendor statistics (all [vendor claim]):

| Stat | Value | Page | Source |
|---|---|---|---|
| Pages closed without waking an engineer | 80% | issues | [product__issues.html.txt] |
| Pages handled without paging | 80% | on-call | [product__on-call.html.txt] |
| Decision time | 50 s average | on-call | [product__on-call.html.txt] |
| Investigation accuracy | 95% | on-call | [product__on-call.html.txt] |
| MTTR cut | ~60% (incidents) | issues, on-call, operational | [product__issues.html.txt; product__on-call.html.txt; product__operational-tasks.html.txt] |
| MTTR | 10x faster for alerts, incidents, tickets | issues | [product__issues.html.txt] |
| Faster investigations | 72% | on-call | [product__on-call.html.txt] |
| Fewer alerts over time | 77% | issues, on-call | [product__issues.html.txt; product__on-call.html.txt] |
| Platform scale | "1000s of SRE agents" in Hivemind | overview | [product__overview.html.txt] |
| Trial grant | $30K tokens | try-for-free | [try-for-free.html.txt] |
| Integrations | 60+ | issues, on-call, operational | same |
| Calculator defaults | 800+ account profiles | calculator | [tools__build-vs-buy.html.txt] |
| Customer logos | "Trusted to run production by world-class engineering teams" with an unnamed logo block (no count) | try-for-free | [try-for-free.html.txt] |
| Time to live | "Deploys in a day"; two weeks from shadow to live alerts | overview | [product__overview.html.txt] |

Case-study metrics (vendor-authored, per incident):
- Memory spike: 10-minute resolution; half a day of work avoided. [prompt-library__Averted-...]
- Perf regression: 5-minute resolution. [prompt-library__Caught-...]
- Rate limiter: 3,848 requests per hour; 48-56 spans per checkout; 4-6 s latency. [prompt-library__Designing-...]
- Frontend error: 36-minute outage; 363 error logs; 452 error spans. [prompt-library__Investigating-...]
- Metrics cost: 1.5M series to about 1.1M (26%) projected. [prompt-library__Optimizing-metrics-...]
- API latency: 85% increase (117 ms to 216 ms); 89.2% of queries. [prompt-library__Optimizing-performance-...]
- Rightsizing: $416/month current steady state; $319 savings figure (unit unclear, see section 12). [prompt-library__gallery.html.txt]

---

## 11. Architecture and technical internals (as described)

- Components named: Live Production Graph (built live from traces, logs, metrics, deploys, code); Hivemind (shared memory across SRE agents); SRE-1 (own model, trained in simulated production environments); investigators (parallel hypotheses, each on the model that fits its job); verifier (checks each hypothesis against production evidence); satellite (gateway/proxy). [product__overview.html.txt; security.html.txt]
- Data flow stated: alert arrives from paging tool; agent investigates across data sources; decision; escalation or action; fix PR; watch deploy; roll back or escalate. [product__on-call.html.txt; product__issues.html.txt]
- Stored vs. queried live: "Live" production graph, "We don't store or persist your raw data", Hivemind stores learnings. Exact store list not given. [unclear]
- Model choices: SRE-1 for high-volume decisions; "each on the model that fits its job" for investigators. No names or sizes beyond SRE-1. [product__overview.html.txt; product__on-call.html.txt]
- Evals: "scored by evals on every change". No eval names or metrics. [product__overview.html.txt]
- Access model: read-only by default; widen per alert type and team; write-scope via fix PRs; no write access to customer data. [product__overview.html.txt; security.html.txt]
- Tenancy: shared multi-tenant with satellite, or dedicated single tenant with BYOK. [security.html.txt]
- Deployment: "deploys in a day"; satellite gateway. [product__overview.html.txt; security.html.txt]
- Query languages: understands each observability tool's query language and data model. [product__on-call.html.txt]
- Infra and code ingestion in case studies: Tempo traces, Loki logs, Prometheus-style metrics, Cost Explorer, CloudWatch, Kubernetes APIs, GitHub code, Dockerfiles. [prompt-library files]
- Hypothesis verification pattern: test each against production evidence before proposing a fix. [product__issues.html.txt]

---

## 12. Contradictions, inconsistencies and unclear points

1. **MTTR claim conflicts on one page.** Issues page hero: "10x faster MTTR for alerts, incidents, and tickets". Same page: "~60% decrease in MTTR across production incidents". [product__issues.html.txt]
2. **"Read-only" vs fix actions.** Security: "No write access: Your data remains unchanged." Issues and on-call pages: the agent opens fix PRs and "applies the fix itself where you allow it", and rolls back deploys. Writes to customer systems are implied but not described as an explicit scope. [security.html.txt; product__issues.html.txt; product__on-call.html.txt]
3. **"No data ingestion" vs live graph and Hivemind.** Security: "We don't store or persist your raw data." Overview: Hivemind stores learned knowledge that persists across agents. Scope of what is persisted is not described. [security.html.txt; product__overview.html.txt]
4. **Exclusive fine-tuning vs shared SRE-1.** Security: "Exclusive Fine-Tuning: Models are tailored specifically to your data." Overview: SRE-1 is "our own model", trained in simulated environments. Not stated whether SRE-1 is fine-tuned per customer. [security.html.txt; product__overview.html.txt]
5. **Compliance wording.** "Designed to meet ... SOC 2 Type II certification, GDPR, and HIPAA." Only SOC 2 Type II is called a certification. [security.html.txt]
6. **Rate-limiter arithmetic.** "Products 60/min (matching measured 1,432/hr)". 1,432 per hour is about 24 per minute. [prompt-library__Designing-rate-limiter-...]
7. **Metrics arithmetic.** `__metrics_gen_instance` contributes 252,414 series, but the metric `traces_spanmetrics_latency_bucket` totals 238,845. The label count cannot exceed the metric total. [prompt-library__Optimizing-metrics-cardinality-...]
8. **Rightsizing savings unit.** "reduce spend by $319/month annually" mixes monthly and annual units. Possible reading: $319/year. [prompt-library__gallery.html.txt]
9. **Calculator categories.** "Five cost categories ... evals" described, but the summary shows four lines and LLM tokens is $0K. [tools__build-vs-buy.html.txt]
10. **Incident report components.** Two case pages say "four critical components", but only three are named in each. [prompt-library__Fix-deployment-failure-... ; prompt-library__Investigating-Frontend-error-...]
11. **Endpoint named differently.** Perf-regression case: frontend `/api/data`. Frontend-improvement case: frontend `/api/checkout`. Different cases; no conflict in the facts, but the same ad-service regression is described with different symptoms. [prompt-library__Caught-...; prompt-library__Turning-...]
12. **Same SQL, different query form.** `select count(1) from product;` (Caught, Turning) vs `select count(?) from product` (API latency, parameterized in the trace). [prompt-library files]
13. **Ad service attribution.** API latency case says "no connection pooling, synchronous blocking"; Turning case says "opening new JDBC database connections each time". Both fit the same root cause; wording differs. [prompt-library files]
14. **Quote wording varies.** Snowflake (Manu Garg) quote: the on-call page reads "The goal is for it to investigate alerts, help drive the fix, and confirm the fix holds. As we expand..."; the try-for-free and security pages read "...investigate alerts, help drive the fix, confirm the fix holds, and escalate only when human judgment is needed". Two versions of one quote. [product__on-call.html.txt; try-for-free.html.txt; security.html.txt]
15. **Salesforce quote scope.** The quote on the on-call page says "closed more than 70% of our paging alerts without waking an engineer" in dark-launch testing. Stated scope is dark launch, not general availability. [product__on-call.html.txt; try-for-free.html.txt]
16. **"Primary on-call" status.** On-call page FAQ: "Resolve joins your rotation as your primary on-call". Salesforce and Snowflake quotes describe it as a plan or dark launch. Whether any customer runs it live is not stated. [product__on-call.html.txt]
17. **Brand spelling.** "ResolveAI" (product pages), "Resolve AI" (prompt library, security page prose), "Resolve" (on-call FAQ). [several files]
18. **Shadow-first duration.** "Two weeks from shadow mode to taking live alerts" (overview, on-call). Trial page: "Shadow first ... Go live on your terms" with no duration. The pages do not say whether two weeks is a fixed term or a typical figure. [product__overview.html.txt; try-for-free.html.txt]
19. **Live graph freshness.** "Sees production in its most current state." No latency for graph freshness stated. [product__overview.html.txt]
20. **Rightsizing file name.** The gallery file is `prompt-library__gallery.html.txt` but contains the Rightsizing EC2 page. Not a content conflict.
21. **"Improving frontend performance" page.** Its file is named `prompt-library__Turning-an-observation-...` and it is the post-mortem-style case; the index does not list it. Not a conflict in content.

## 13. Gaps and not in folder

- Pricing: no tiers, seat or per-alert rates, token pricing beyond the $30K trial grant. [gap]
- Integration list: "60+ integrations" not enumerated. [gap]
- MCP, webhook, API: no endpoint names, auth headers, or event types. Named only: "token or API keys", "private connections". [gap]
- Roles and RBAC: "role" and "namespace" limits are named but no role names or permission matrix. [gap]
- Guardrail configuration UI: no field names, defaults, or limits for "alert type and team" scoping. [gap]
- Audit log format: "one audit log you can open from the thread" with no schema. [gap]
- SOC 2 report date, scope, GDPR and HIPAA artifacts: not in folder. [gap]
- Dedicated deployment: cloud provider, region, BYOK details. [gap]
- Satellite: packaging, install method, network requirements, resource footprint. [gap]
- Escalation: paging policy (who gets paged, how urgency maps to severity). [gap]
- Customer claims: no independent case study, dates, or verification. [gap]
- Product timeline / launch dates: none on these pages. [gap]
- Roadmap, "coming soon" or limitations: none on these pages, other than the "Limitation" note in case 5.5 (no startup error logs) and the open item in case 5.7 (unknown spike source). [gap]
- Troubleshooting: no troubleshooting entries. FAQ on on-call page only. [gap]
- Evals: no eval names, datasets, or scores. [gap]
- Model names beyond SRE-1: none. [gap]
- Operational task templates: only four named (ticket responder, deploy monitor, anomaly watch, report writer). No custom-agent creation UI. [gap]

Reading order used: product overview, issues, on-call, operational tasks, prompt library index, all 17 case files, security, calculator and try-for-free. All 25 files read in full.
