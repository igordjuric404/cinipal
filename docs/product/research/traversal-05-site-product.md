# Traversal: marketing-site product specification (group ST1-1)

Source folder: `/tmp/cinipal-research/groups/ST1-1` (50 files, all read in full).
Product: Traversal, "the AI SRE for the enterprise" (site title "Traversal - The AI SRE for complex systems").

## How to read this file

- Every fact carries the source file name in brackets, e.g. `[home.html.txt]`.
- Almost every figure, customer result, benchmark and comparison claim is a **vendor claim** made by Traversal's own marketing site. Where a claim is a third-party or customer statement, that is said explicitly.
- UI details come from marketing **mockups and demo screens**, not from a shipped product spec. They are marked "mockup". Names inside mockups (customers, channels, PR numbers, incident IDs) are illustrative unless a case study says otherwise.
- Marketing pages were scraped with site navigation stripped. Some labels cannot be matched to their values with certainty; those spots are flagged in section 13.
- The folder holds no pricing numbers, no API endpoint reference beyond one call, no role or permission matrix, no rate limits, no version requirements and no troubleshooting content. Section 14 lists these gaps.

---

## 1. Positioning and company

### 1.1 Core product claims

- Traversal is described as "the AI SRE (site reliability engineering) platform built to keep the world's most complex production environments running reliably" that "autonomously diagnoses and fixes production incidents, continuously triages alerts, and helps teams understand how changes will affect production before they ship" [home.html.txt].
- "An AI SRE is an autonomous agent that performs the core work of a site reliability engineer, investigating and remediating incidents" [home.html.txt].
- Core thesis: "This is a causality problem. Not an observability problem." Traversal argues that until cause and effect across production is mapped, failures cannot be explained fast enough to reduce downtime [why-traversal.html.txt].
- Traversal "reasons causally": it builds a live model of how systems behave, then "investigates thousands of hypotheses in parallel" [home.html.txt].
- Positioning against observability: "Observability surfaces signals for a human to interpret... An AI SRE reasons over those signals causally to explain why an incident happened and how to fix it" [comparison__traversal-vs-datadog.html.txt].
- Traversal deploys "read-only by default, without agents, schemas, or sidecars, on top of the observability tools you already use" [home.html.txt]. A similar statement appears in the Integrations page [platform__integrations.html.txt].
- Five agentic capabilities are named as one system: Alert Intelligence, Incident RCA, Self-healing, Code Resilience, Production Support [home.html.txt]. "One system powers every one of our agentic capabilities" [home.html.txt].
- Surfaces named: Slack, Microsoft Teams, web app, MCP (Claude Code, Cursor and other MCP clients), API. "Nothing resets when you switch": the same Production World Model and Causal Search Engine serve every surface [surfaces__web.html.txt, surfaces__slack.html.txt, surfaces__teams.html.txt, surfaces__mcp.html.txt].
- The Slack/Teams/web/MCP pages all repeat: "Start with a single Slack channel. Add Teams, the API, or MCP whenever your team is ready" [surfaces__slack.html.txt, surfaces__teams.html.txt, surfaces__web.html.txt, surfaces__mcp.html.txt].
- The product's stated direction is "self-driving production": systems that "monitor production, identify what broke and why, and fix it end to end" [videos__self-driving-production-ai-wrote-your-code-ai-should-fix-it-too.html.txt].
- Stated direction for the outer loop of the SDLC: "Test, Deploy, and Maintain", with "a Traversal Worker for every step" [videos__traversal-closes-the-outer-loop-of-the-sdlc-powering-reliability-end-to-end.html.txt].
- Maturity framing: an ebook describes an "L0-L5 maturity ladder" for AI SRE and says "a frontier model pointed at your observability stack is not an AI SRE" [ebooks__the-ai-sre-handbook-operating-production-systems-in-the-age-of-ai.html.txt].

### 1.2 Problem statistics used on the Why page (unsourced on the page)

| Statistic | Value | Source file |
|---|---|---|
| Lost annually to downtime across the Global 2000 | $600B | why-traversal.html.txt |
| Executives who say customers detect outages first | 41% | why-traversal.html.txt |
| Developers who spend 10+ hours weekly on incidents | 50% | why-traversal.html.txt |

The page gives no source for these three figures. Treat them as unattributed marketing context.

### 1.3 Company, founders and team

- Founders listed on the About page [about.html.txt]:
  - Anish Agarwal: Professor of Operations Research and Computer Science at Columbia University; PhD in Computer Science at MIT; formerly at Boston Consulting Group, Amazon Core AI and Microsoft Research.
  - Raaz Dwivedi: Professor of Operations Research and Computer Science at Cornell Tech; PhD in Computer Science at UC Berkeley; postdoc at Harvard and MIT; formerly at Microsoft Research and WorldQuant. Research focus: causal machine learning and reinforcement learning.
  - Raj Agrawal: PhD in Computer Science at MIT; formerly at Basis and Arbilex. Works on graphical models and large-scale ML.
  - Ahmed Lone: bachelor's in Computer Science and Finance at the University of Pennsylvania; formerly at Citadel Securities; previously a high-frequency quant trader.
- Team composition, stated as hiring categories: AI Researchers (PhDs and professors in causal ML, scalable data systems, AI explainability), AI Engineers, High-Stakes Operators (from mission-critical environments such as high-frequency trading), Enterprise Infra Builders (PMs and designers from observability, DevOps and infrastructure platforms) [about.html.txt].
- The research page says three cofounders hold ML PhDs and two are professors [research.html.txt].
- Named executives in videos and press: Anish Agarwal as CEO [videos__inside-the-agent-engine-a-deep-dive-with-traversal-and-langchain.html.txt, podcasts__what-is-self-driving-production-the-future-of-ai-sre-explained.html.txt]; Raj Agrawal as cofounder [videos__inside-the-agent-engine-a-deep-dive-with-traversal-and-langchain.html.txt]; Raaz Dwivedi as cofounder [videos__from-invoked-to-proactive-what-changes-when-your-incident-response-agent-goes-fully-autonomous.html.txt].
- Testimonials on the About page (backers and partners): Shay Banon, Founder and CTO, Elastic: Traversal uses Elasticsearch with AI agents. Harrison Chase, CEO and Cofounder, LangChain: "a swarm of expert engineers" and an "ambient agent system" [about.html.txt].

### 1.4 Funding and corporate milestones (from press and video pages)

| Date | Event | Source |
|---|---|---|
| Jun 17, 2025 | "Traversal emerges from stealth with $48 million from Sequoia and Kleiner Perkins" | press.html.txt |
| Jun 19, 2025 | Seed and Series A announced, from Sequoia and Kleiner Perkins | press.html.txt |
| Mar 3, 2026 | American Express partners with and invests in Traversal (press headline) | press.html.txt |
| Sep 2, 2026 | Traversal Workers generally available | resources.html.txt, videos__traversal-workers-are-now-generally-available.html.txt |
| Sep 15, 2026 | Knowledge Bank 2.0 announced | resources.html.txt, videos__introducing-knowledge-bank-tm-2-0.html.txt |
| Oct 26, 2026 | "Seven Launches That Put Platform Teams in Control" (headline only) | resources.html.txt |
| Oct 28, 2026 | "Introducing CloudWatch and AWS Account Integrations" (headline only) | resources.html.txt |
| Nov 3, 2026 | $120M Series B at $1B valuation | videos__traversal-raised-a-120m-series-b-with-a-1b-valuation.html.txt, resources.html.txt |

- Series B: co-led by Kleiner Perkins, Redpoint and Khosla Ventures; participation from Sequoia Capital, Battery Ventures and Amex Ventures [videos__traversal-raised-a-120m-series-b-with-a-1b-valuation.html.txt].
- Growth claim tied to the Series B: "ARR increasing more than 9x and usage growing 100x" over the past year (vendor claim) [same file].
- Redpoint describes its investment thesis as a "pioneering a fundamentally new approach to operating production" [videos__why-redpoint-invested-in-traversal.html.txt].

### 1.5 Awards and recognition (listed on the site, no detail)

- Best in Business 2026 (Inc.); Next Big Things in Tech 2026 (Fast Company); Best Workplaces for Innovators 2026 (Fast Company); The InfraRed Report (Redpoint); Talent Density Index (Paraform); AI64 (Redpoint); 60 AI Disruptors (Greenfield + Disrupt); Hot 25 Startups (Harmonic); 2026: This is AGI (Sequoia); Autonomous IT Platforms (Constellation ShortList) [about.html.txt, why-traversal.html.txt].

### 1.6 Newsroom and resource hub (titles only; no body text in folder)

- Newsroom headlines, newest first [press.html.txt]: Nov 3, 2026 "The Billion-Dollar Business Of Fixing What AI Builds"; Jul 30, 2026 "How AI can improve site reliability engineering"; Jul 29, 2026 "Site Reliability Engineer (SRE) Interviews Measure a Depreciating Skill"; Jul 10, 2026 "Pulling out the AI stops at RAISE Summit Paris"; Jun 25, 2026 "Code isn't the only thing causing your production failures"; Apr 30, 2026 "How Traversal Prevents Million-Dollar Outages"; Apr 27, 2026 "Welcome to the 'find out' stage of AI"; Apr 14, 2026 "AI Is Getting Smarter. Catching Its Mistakes Is Getting Harder."; Mar 3, 2026 "American Express Taps Traversal to Transform Site Reliability Engineering with AI"; Mar 3, 2026 "American Express Partners with and Invests in AI Operations Startup Traversal"; Mar 2, 2026 "Why Research Scientists Are Taking Over AI Startups"; Oct 22, 2025 "The Breakneck Future of Codegen: Why AI SWE Must Be Matched with AI SRE"; Sep 7, 2025; Jun 19, 2025 (two items); Jun 17, 2025.
- Resource hub filters: Blogs, Solution Briefs, Videos, Ebooks, Podcasts, Case Studies. Resource hub lists the "Deployment & Evaluation" and "Company News" tags [resources.html.txt].
- Resource hub blog titles visible (no body text): "Have Your Agents Call My Agents" (Nov 25, 2026, tag Agentic Architecture); "The Safest Way to Automate Incident Response" (Nov 23, 2026); "The 5 Best Escalation Management Tools in 2026"; "What Are the Best AI Tools for Incident Management?"; "The 5 Best Tools for Reducing MTTR in 2026"; "What Are the Best AI SRE Tools for Financial Services?" (Nov 6, 2026); "We've Raised $120M to Close the Outer Loop of the SDLC with a Superintelligent AI SRE" (Nov 3, 2026) [resources.html.txt].
- The resource hub references "Traversal vs Datadog", "Traversal vs Resolve AI", "Traversal vs Rootly" as comparison pages [resources.html.txt].

---

## 2. Platform architecture

### 2.1 Production World Model (PWM)

Source for the whole section: [platform__production-world-model.html.txt] unless noted.

#### 2.1.1 Definition and scale claims

- "A live map of your entire production environment: 100M+ entities connected by 10B+ causal links" (vendor claim).
- Described as "Traversal's continuously updated, AI-readable, causal representation of your entire production system" [home.html.txt].
- Entity coverage: "Apps, services, infrastructure, and APIs, mapped as one topology" (entity scope named as App, Service, Infrastructure, API) [platform__production-world-model.html.txt].
- Claims of one structure "across teams, tools, and application boundaries" and "No silos" [platform__production-world-model.html.txt].
- "Unlike a CMDB, nobody has to keep it up to date" [same file].
- "Most accurate when it matters": sharpest during incidents, after recent changes and when a new failure mode first appears [same file].

#### 2.1.2 Content categories (the six panels)

| # | Category | Stated meaning | Example shown |
|---|---|---|---|
| 01 | Every entity | Apps, services, infrastructure and APIs as one topology | ENTITY checkout-svc, tags App / Service / Infrastructure / API |
| 02 | Live dependencies | What production depends on "right now, not what's documented"; traced from real traffic | LIVE DEPENDENCIES checkout-svc |
| 03 | Behavioral baselines | Normal behavior per entity, recalculated continuously | checkout-svc p99 "Normal right now: 120-180 ms", "recalculated 2 min ago", states "Expected range / Observed / Within normal" |
| 04 | Code | Source linked to how it runs in production | services/checkout/handler.ts; "Line 43 - 38% of p99 time"; "2.1k calls/min in prod" |
| 05 | Change context | Every deploy and config change, connected to its impact | "payments path" |
| 06 | Tribal knowledge | Knowledge learned from investigations, never written down | Card-auth rule: "Retries on card-auth are only safe up to 3 attempts"; "Applied in 4 investigations since"; "Confirmed by Priya Nair"; learned from INC-4821 |

#### 2.1.3 Getting started (three steps)

1. Connect your stack. "Read-only, agentless. No sidecars, nothing installed on your hosts, nothing your security team needs to review from scratch."
2. The model builds itself. "Traversal maps entities, dependencies, and baselines the moment it connects. No manual configuration or runbooks required."
3. It keeps itself current. "Every deploy, dependency change, and investigation: the model updates itself autonomously."

#### 2.1.4 Usage and outcome claims

- Every entity, dependency, baseline and change is queryable; questions "that used to take days" are answered "from one place as the Causal Search Engine searches over the Production World Model".
- Outcome numbers on the page: 100M+ entities modeled; 10B+ causal links; under 5 minutes to pinpoint multi-hop root cause; 7 days from deployment to actionable RCA [platform__production-world-model.html.txt].

#### 2.1.5 Mockup: Production World Model dashboard (home page)

Source [home.html.txt]. Labelled as a mockup.

- Header: "Production World Model™", "1,749,612 total nodes", "30 node types", a "Causal Search Engine™" button, "Details panel", "Select all", "Drag to rotate · Click a node to explore".
- Node-type counts shown (as displayed). The list has 31 entries, not 30, see section 13.

| Node type | Count shown | Node type | Count shown |
|---|---|---|---|
| Pod | 356,745 | Hypervisors | 2,432 |
| Operation | 14,832 | StatefulSet | 2,335 |
| Storage | 8,654 | DOKS Clusters | 2,064 |
| Host | 2,888 | CronJob | 1,438 |
| Service | 1,245 | Database | 720 |
| Container | 382,487 | RabbitMQ Queues | 390 |
| vCPUs | 353,241 | MySQL | 329 |
| Droplets | 209,629 | K8s Clusters | 297 |
| Deployment | 196,723 | Internal Pub/Sub | 291 |
| Spaces | 88,765 | Redis | 212 |
| Ingress | 46,782 | Consul Agents | 134 |
| Load Balancer | 44,329 | API Gateway | 86 |
| Secret | 43,222 | Internal Streaming | 83 |
| etcd Instances | 6,214 | Regions | 20 |
| Functions | 4,020 | RabbitMQ Nodes | 19 |
| Message Queue | 2,441 | | |

- Request analysis mockup: client traffic to `api-gateway` ("47% requests dropped - pool exhausted"), P99 4.2s to `auth-service` (baseline 45ms, "slow · originating"). `auth-service` fans out to five calls: `validateJWT.v2` (healthy, 12ms), `readSessionCache.v1` (healthy, 4ms), `readPermissions.v3` (healthy, 18ms), `resolveIdentity.v2` (slow, P99 4.1s), `auditLog.v1` (healthy, 6ms). `resolveIdentity.v2` depends on `identity-provider.internal:8443` ("timeout suspected"). Legend: "Healthy call", "Failing path", "Originating slow service".
- Root-cause text (mockup): "api-gateway is dropping 47% of requests because its connection pool to auth-service is exhausted. ... Whether this is auth-service itself or its dependencies needs a check on the identity-provider call chain."
- Top alerts panel (mockup, "Payments team"): counts "5 alerts · 1 critical · 1 high · 1 medium · 1 low · 1 noisy". Dispositions shown: Critical "checkout-api down" (rolled back to v4.2.0; 21 of 64 pods recovered); High "Latency spike on payment-processor" (circuit breaker engaged, rerouted to fallback); Medium "High response time on subscription-billing" (merged into payment-processor alert); Low "Memory pressure on refund-service" (suppressed page, re-alert if growth > 5%/hr); Noisy "Threshold misconfig on /api/payments/charge" (threshold 99% to 95%, false positives down 94% in 3 hours).
- Active incident mockup: three related issues, including "Production TimescaleDB destroyed" (PR #2092, ArgoCD reconciliation auto-pruned eight resources, CNPG cluster lost), "SaaS staging crash-looping", "Missing DB column in prod" (asyncpg UndefinedColumnError on `lc.attribute_values`).
- Dependency analysis mockup for "Distributed Auth Engine" (ACC 471302): five upstream callers and five downstream dependencies, plus "+ 11 more" and "+ 8 more".
- Entity detail panels (mockup): service `checkout-api` (owner Payments team, 7 up and 12 down dependencies, P50 142ms, P99 891ms vs 340ms baseline, timeout changed 5000 to 3000ms in v4.2.1); operation `POST /api/orders/submit` (2,847 req/min, error rate 0.04% vs 0.02%); pod `recommendation-engine-7f4b2` (memory 1.2/2.0 GB, "Memory leak in v3.14.2 · OOM in ~6h"); host `ip-10-0-42-187` (EC2 m6i.4xlarge, us-east-1c, 18 pods); storage `users-db-primary` (PostgreSQL 15.4, connections 847/1000, replication lag 12ms, "Queried by 23 services").
- Health roll-ups per type in the mockup: Pod "14 active alerts · 99.7% healthy"; Operation "9 active alerts · 99.4% within SLO"; Host "6 active alerts · 89.8% healthy"; Storage "6 active alerts · 99.9% healthy"; Service "4 active alerts · 98.7% healthy".

#### 2.1.6 Mockup: PR deployment-impact check (home page)

Source [home.html.txt]. Labelled as a mockup.

- GitHub pull request view, `github.com / payments-api / pull / 2092`, title "Reduce payments-api timeout to 3000ms".
- Traversal comment: "Don't merge — this will cause an incident." Stated impact: "Estimated impact: 0 pods affected, ~0 req/min" (see section 13).
- Buttons and panels: "See impact →", "Merge anyway", "Deployment impact preview", "Affected services" (checkout-api, subscription-billing, refund-service, "+5 more"), "Why this breaks", "Historical precedent", "Suggested fix", "Open PR #2093 →", "Dismiss".
- Why it breaks: "3000ms is below the P99 latency of features.example.com (3.4s)."
- Precedent: "Same change pattern caused incident #2697 on Mar 14 - 47 min outage."
- Suggested fix: keep the timeout at 5000ms and add a circuit breaker for features.example.com.

#### 2.1.7 Mockup: service and dependency context in the Production World Model (home page)

- Service table columns (mockup): Owner, Dependencies, Last deploy, Last incident. Example: checkout-api last incident "2 days ago - TLS cert expiry".
- Operation table: Request rate, Error rate, P99 latency, Recent change, Deploy time.

### 2.2 Causal Search Engine (CSE)

- Named as the reasoning engine "that searches over the Production World Model" [platform__production-world-model.html.txt].
- Claims (vendor): searches "1K+ hypotheses in parallel", "10+ hops", "100M+ entities", "<1% false positive rate" [why-traversal.html.txt, comparison__traversal-vs-datadog.html.txt, comparison__traversal-vs-resolve-ai.html.txt, comparison__traversal-vs-incident-io.html.txt].
- Apps-to-infrastructure-to-networking scope: "Identify root cause across 10+ hops, from apps to services to infrastructure to networking" [comparison pages, Why Traversal section].
- Customer description: "testing thousands of hypotheses in parallel to arrive at a causally consistent diagnosis of likely root cause, affected services, and business impact" [customer-stories__pepsico.html.txt].
- Podcast description: causal analysis "separates real upstream and downstream anomalies from noise, even when many alarms fire at once" and "Converging evidence builds confidence: when several independent paths point to the same cause, that's the root cause" [podcasts__what-is-self-driving-production-the-future-of-ai-sre-explained.html.txt].
- Competitive framing: the CSE "searches that live model for the one root cause consistent with your system, not a shortlist correlated at alert time" [comparison__traversal-vs-rootly.html.txt].
- Output form (per comparisons): "a single, correct answer validated after testing various hypotheses" [comparison__traversal-vs-datadog.html.txt].

### 2.3 Causal Indexer

- Distills telemetry so it is "tractable to reason over". Claimed reduction ratios differ between pages (see section 13): "1:1000 scale, without losing any causal signals" [comparison__traversal-vs-datadog.html.txt, comparison__traversal-vs-incident-io.html.txt, comparison__traversal-vs-neubird.html.txt, comparison__traversal-vs-resolve-ai.html.txt, comparison__traversal-vs-rootly.html.txt]; "1000x with zero signal loss" [customer-stories__leading-global-crypto-exchange.html.txt]; "1/100th the size" [why-traversal.html.txt].
- Named as "Causal Indexer™" in why-traversal.html.txt and in the crypto exchange story. Research page lists "Compression" and "Indexing" under Data Processing & Production Modeling [research.html.txt].

### 2.4 Agentless Data Capture

- Claims: "Schemaless, read-only, and no sidecars required: API-based capture with push and pull" [why-traversal.html.txt].
- Input data types named in the Why diagram: MELT telemetry, source code, deploys, runbooks, historical incidents, Jira [why-traversal.html.txt].
- Push and pull: "Most tools query on demand and wait their turn behind rate limits. Traversal stays continuously updated" [platform__integrations.html.txt].
- "Reads each source natively, in whatever format it already speaks. Nothing to map before it's usable" [platform__integrations.html.txt].
- "Query limits you control: Which query types are permitted and what rate limits apply are configured by you" [platform__integrations.html.txt].

### 2.5 Knowledge Bank

Source: [platform__knowledge-bank.html.txt] unless noted.

#### 2.5.1 Overview

- "Reads your production environment and builds its own understanding, no setup or markdown files required. Now you can see, correct, and shape Traversal" [same file].
- Knowledge Bank is "the qualitative-knowledge layer of the Production World Model" [same file].
- "The last-mile refinement layer": "Traversal works fully without you touching Knowledge Bank, and it learns continuously on its own" [same file].
- Knowledge Bank 2.0 video: "Traversal learns your systems automatically, no markdown files or runbooks required... Knowledge Bank 2.0 is the window into the Production World Model" [videos__introducing-knowledge-bank-tm-2-0.html.txt].

#### 2.5.2 Four content sources (and counts)

| Source | Size shown | Created by | Description on the page |
|---|---|---|---|
| Traversal wiki | 103.5 KB | Auto-created | Traversal's own wiki of the environment, continuously refreshed. Read-only; comments allowed |
| Memories | 99.8 KB | Auto-created | Context Traversal picked up from past investigations |
| Uploaded docs | 10.2 KB | Team | Docs, runbooks and context files added by the team |
| Skills | 7 | Traversal or team | Reusable, structured procedures |

The page shows sizes with "K" suffixes (103.5K, 99.8K, 10.2K); the unit is not stated.

#### 2.5.3 Traversal Wiki

- Wiki pages are generated from "production telemetry, code, and deploys"; the page header shows "Refreshed 2h ago" and a "Refreshing from production..." then "Refreshed just now" state.
- Wiki page list (mockup): `services`, `checkout-svc`, `payments-svc`, `auth-svc`, `session-cache`, `infrastructure`, `data-pipelines`, each with a "last refreshed" time.
- Example page `checkout-svc` (mockup): "Handles cart validation, payment authorization, and order confirmation. Requests authenticate through the legacy auth gateway auth-svc before reaching payments-svc." Dependencies section lists `notifications-worker` (async consumer, detected 3m ago), `payments-svc` (sync call, p99 180ms), `session-cache` (redis-cluster-04), `ledger-worker` (async consumer).
- Comments: "File details" and "Comments 0" tabs. A user comment flags a stale statement. Traversal replies "Confirmed in live traffic... Page updated." with a "Remediated" marker [platform__knowledge-bank.html.txt].
- Read-only for people: "Read-only. Leave a comment if something's out of date" [same file]. The page header label is "Auto-created - Read-only".

#### 2.5.4 Skills

- Definition: "Reusable, structured procedures, proposed by Traversal or written by your team" [same file].
- Skill list columns: Skill, Source, Last used. Search box "Search skills" and "+ Add skill" button.
- Example skills shown (mockup):

| Skill | Description | Source | Last used |
|---|---|---|---|
| Drain stale Kafka consumers | Detects consumer groups stuck on a stale offset and rebalances them | New | Just now |
| Production log optimization | Finds expensive, low-signal logs and rewrites them into cheaper telemetry | You | Just now |
| Restart stuck worker pool | Detects workers stuck in a non-responsive state and restarts them without dropping in-flight jobs | Jamie Chen | 1m ago |
| Flag junk logs wasting storage | Finds log sources burning storage without adding investigative value | Jamie Chen | 3m ago |
| Roll back failed deploy | Detects a deploy correlated with an error spike and proposes reverting it | Alex Rivera | 1m ago |
| Find retention candidates | Lists indexes whose retention exceeds how far back investigations actually look | Alex Rivera | 6m ago |

- "Add skill" dialog: fields Skill name, Description, Instructions; actions "Upload" and "Create new", "Cancel" and "Add skill" [same file].
- Proposed skill flow: "Traversal proposed a skill, From live investigation INC-2187 - checkout latency spike", with "Drain stale Kafka consumers", a "Dismiss" button and an "Add skill" button [same file].

#### 2.5.5 Uploaded docs

- Actions: "+ Add" menu with "Upload files" and "Add a URL" (URL needs a parent folder and a URL field) [same file].
- Table columns: Name, Source, Last modified. Drag-and-drop zone "Drag and drop files here to upload"; "Uploading 2 files" state.
- Sample rows (mockup): "Payments DB Failover Runbook" (source notion.so, Company knowledge / Runbooks); `q3-incident-postmortems.docx` (Company knowledge / Postmortems); `escalation-policy.md`; `README.md`; `slack_wiki`; `dbaas-alerts_wiki.md` (2 comments); `dbaas-alerts_extension.md`; `storage-retention-runbook.md`.
- Stated input types in the docs: "Docs, runbooks, and context files manually added by the team" [same file]. The page lists `.docx` and `.md` examples and Notion as a URL source.

#### 2.5.6 Memories

- "Context Traversal captures automatically from past investigations" [same file].
- Mockup: investigation "INC004821" with memory count 99,812 and a note: checkout-svc latency caused by redis-cluster-04 rejecting connections after a deploy 14 minutes before the alert; rejection rate 0% to 38%.
- States: "Saving to Memories..." then "Memory saved", "Captured automatically from this investigation" and a linked "Payments service dependency map" item.

#### 2.5.7 Knowledge Bank 2.0 (Sep 15, 2026)

- Positioned as a way "to see and interact with everything Traversal knows about your environment, review what it's learned from investigations, and add the context that only exists in your team's heads" [videos__introducing-knowledge-bank-tm-2-0.html.txt].

### 2.6 Investigation modes and reasoning depth

Observed in mockups:

- Mode labels: "Fast Mode" (6 to 12 seconds in examples), "Deep Mode" (3 minutes in examples), and a composer dropdown labelled "Fast" or "Auto" [surfaces__web.html.txt, agentic-capabilities__incident-rca.html.txt, agentic-capabilities__production-support.html.txt, agentic-capabilities__self-healing.html.txt].
- Status strings: "Traversing in Deep Mode...", "Traversed in Deep Mode for 3 minutes", "Traversing in Fast Mode...", "Traversed in Fast Mode for 6 seconds", "Thought for 4 minutes", "Thought for 6 seconds", "Query details →" [agentic-capabilities__incident-rca.html.txt, agentic-capabilities__production-support.html.txt, agentic-capabilities__self-healing.html.txt].
- Composer dropdown "Now Auto" appears in the web app [surfaces__web.html.txt].
- Slack status strings: "Investigating · 4 data sources" and a streamed checklist "Checked cart-api error logs in us-east", "Correlated the spike with recent deploys", "Compared cart-db connections to baseline" [platform__automations and surfaces__slack.html.txt].
- Teams status: "I'm starting a deep investigation now | P1 | cart-db." and "Traversed for 1m 12s" [surfaces__teams.html.txt].

---

## 3. Agentic capabilities

### 3.1 Alert Intelligence

Source: [agentic-capabilities__alert-intelligence.html.txt].

- Headline: "Eliminate alert noise. Catch issues before they escalate."
- Behavior: "continuously analyzes every alert, using historical behavior and cross-system relationships to prioritize by business impact and severity, surfacing only what actually warrants action."
- Ranking is by "business impact, not just noise or frequency."
- Learns baselines: "Historical behavior and cross-system relationships separate real signals from noise automatically."

#### 3.1.1 Worker list (mockup, Alert Workers)

- Console columns: Name (channel name), Updated, Status (Urgent, Attention, Stable), Summary.
- Filters: "Worker type: Alert", "Updated: Last 48h", "Severity: All", "Sort: Updated"; count "All Workers 8 / 12"; buttons "Deploy new Worker" and search "Search workers, alerts, and more...".
- Example rows:

| Worker channel | Status | Summary shown |
|---|---|---|
| #alerts-payments | Urgent | Only 3 fires, but checkout authorizations failing for customers in 2 regions. Investigation running. |
| #alerts-k8s-prod | Stable | 214 fires today, all node-pressure flaps during autoscale. No customer impact; grouped into one thread. |
| #alerts-database | Attention | Replica lag on orders-db climbing, 22 minutes without an owner. Watching it. |
| #alerts-api-gateway | Stable | 96 fires from two partner integrations over quota. Not customer traffic. |
| #alerts-risk-engine | Attention | Three new fires hit the same scoring queue; "a pattern, not noise". |
| #alerts-network | Stable | BGP flaps match Thursday's planned peering upgrade. |
| #alerts-observability | Stable | Heartbeat checks healthy; 12 duplicate fires grouped. |
| #alerts-cards | Stable | Decline monitor quiet, but its threshold predates a 3x traffic increase. |

#### 3.1.2 Worker scratchpad and private chat (mockup)

- Each Alert Worker has an "Alert Worker's Scratchpad" tagged `WORKER-MAINTAINED`, with sections "Current State", "Latest Updates" and "Worth Fixing".
- Activity feed is labelled "Private chat" with a "This Slack feed is read-only" notice and a "View in Slack ↗" link.
- Example grouping: the weekday warm-up spike "has fired at this time on 31 of the last 31 weekdays and clears by 9:20. Grouped into one thread; not paging anyone."
- Example escalation: card-auth timeouts at 0.9% (threshold 0.5%) rising with ledger-db write latency, "two systems have never moved together before". The worker says it is investigating and "flagging the payments team".
- Example of a scheduled note: "Nightly settlement raised queue depth, as it does every night."

#### 3.1.3 Fixing noisy alerts at the source (mockup)

- "When an alert keeps firing with nothing actually wrong, Alert Workers draft a fix for it."
- Example: `#alerts-checkout`, 14 fires, 11 from the `checkout-latency` monitor flapping around 750ms.
- Draft change: `checkout-latency: > 750ms for 1m -> > 900ms for 10m`. Backtest claim: "Backtested on 90 days: still catches all 3 real incidents this quarter."
- Approval: buttons "Review" and "Approve". Approved by Priya Nair, 11:06 AM. The worker then says "Applied" and expects the monitor to drop "from ~11 fires a day to about one a week".
- Second example: `cart-abandon` monitor threshold unchanged since 2023 while traffic roughly tripled.
- "Schedule" and "Edit worker" buttons on each worker card.

#### 3.1.4 Alert Intelligence customer proof

- 500K+ alerts triaged autonomously every month; $10M projected annual savings "from this capability alone"; PepsiCo cited for both. Source: [agentic-capabilities__alert-intelligence.html.txt]. The PepsiCo case study itself does not contain the $10M figure (section 13).
- Home page card: "700+ high-severity alerts eliminated", attributed to PepsiCo [home.html.txt].

### 3.2 Incident RCA

Source: [agentic-capabilities__incident-rca.html.txt].

- Headline: "Traces incidents across services, dependencies, and changes to isolate the true root cause and remediation path in minutes."
- Stats on the page: ">85% MTTR reduction", ">82% accurate remediation", "<5 min multi-hop root cause".
- Investigation process shown (mockup):
  1. Gathers incident details "from the Jira ticket, recent alerts, and runbooks".
  2. Lists hypotheses to test: a recent deploy, connection pool exhaustion, a credential rotation, or a database event.
  3. Tests each hypothesis with a source tag: Deploys, Metric, Logs, Trace.
  4. Uses "Using Production World Model™" as a step label.
  5. Narrows to a leading hypothesis tagged Logs.
- Ruled-out table (columns "Hypothesis", "Result"): a deploy to orders-api or checkout-svc in the prior 12 hours (none, ruled out); orders-db pool exhaustion (34% of max, flat latency); credential rotation at 14:12 UTC (keys belong to the analytics cluster).
- Output sections (mockup "Full investigation report"): Symptoms Confirmed; Root Cause; Timeline; Customer-Facing Propagation; Hypotheses Investigated and Ruled Out; Blast Radius; Mitigation Strategy; Associated evidence. Confidence label "High confidence".
- Evidence panel: "Filter by keyword", "All evidence (7)", "Page Size: 10", pagination "1 to 3 of 3, Page 1 of 1". Evidence types seen: Metric, Logs, Trace, Deploys, Doc, Event, Runbook.
- Report actions: "Feedback", "Copy link", "Share", "Create postmortem" (see self-healing example), "Apply fix", "View pull request".
- Background status strings: "Background task complete", "Pull request ready", "PR #3141 - Point PgBouncer's orders pool back to orders-db-01".
- Mitigation steps (mockup): verify the orders schema is missing on orders-db-02 and present on orders-db-01 and capture the `\dn` output before any remediation; audit the 14:30 failover and snapshot restores; point PgBouncer's orders pool back to orders-db-01 or restore the schema from the latest backup; confirm recovery by watching checkout success return above 99.5% and orders-db write errors return to about 0.02/s.
- Blast radius (mockup): all four serving regions (us-east-1, us-west-2, eu-west-1, ap-south-1); services orders-api, checkout-svc, cart-svc, fulfillment-worker, billing-events; first HTTP 500 at 14:31:04 UTC.
- Stated principle: "Traversal proposes the fix, or applies it. You choose."
- Example error text: `ERROR: relation "orders.line_items" does not exist (SQLSTATE 42P01)`.
- Customer proof on the page: ">32% reduction in MTTR", ">82% root cause analysis accuracy", and a quote about "250 billion logs of interest every day" (the Fortune 100 company).
- Home page card: "32% MTTR reduction - At Amex, evidence-backed RCA cut resolution time dramatically" [home.html.txt, agentic-capabilities__incident-rca.html.txt]. See section 10 for the Amex link.

Sample investigations on the web surface (mockup) use the same structure: [surfaces__web.html.txt].

### 3.3 Self-healing

Source: [agentic-capabilities__self-healing.html.txt].

- Headline: "From root cause to verified fix." Activation: "When you enable self-healing, Traversal goes past diagnosis: it applies an evidence-backed fix, checks it against production, and confirms the problem is gone."
- Each fix arrives with its evidence from first symptom to the change that caused it.

#### 3.3.1 Example workflow (mockup: conversion drop, cart-svc)

- Root cause text: "Region Validation Added in pricing-service #2318"; PR #2318 deployed at 09:35 UTC; cart-svc refreshes prices in one batch; outlet storefront sends empty region; cached prices expired at 09:42.
- Symptoms: checkout conversion fell 23% across web storefronts at 09:42 UTC; error text "region must not be empty".
- Remediation steps shown with status:
  1. Prepare remediation plan
  2. Create remediation branch
  3. Open draft pull request
  4. Run validation checks
  5. Apply and verify in production
- Pull request: "fix(INC-3307): fall back to home region in cart price refresh", "#5163 drafted, +22 -3, Repo: commerce/cart-svc"; buttons "Ready", "Review on GitHub".
- Validation checks (all "Passed" in the mockup):
  - Run unit tests for price refresh with an empty region
  - Confirm outlet storefront carts load current prices
  - Confirm cart error rate returns to baseline in staging
- Production verification (all "Passed" in the mockup):
  - Merge #5163 and roll out cart-svc
  - Compare checkout conversion against its 7-day baseline
  - Confirm every storefront completes its price refresh
  - Check pricing-service for new region rejections
- Result statement: checkout conversion within 1% of its 7-day baseline; all 48 storefronts completed their last price refresh.
- Mode/status tags: "Background task complete", "Auto" dropdown, "Ask a follow-up...".

#### 3.3.2 Autonomy control (conversational, mockup)

- The user grants autonomy in chat: "Apply region and validation fallback fixes in cart-svc on your own from now on. Anything in pricing-service still comes to me as a PR."
- Traversal confirms the scope: region and validation fallback fixes in cart-svc run on their own "after staging checks pass and verified against the production baseline"; "Opens a PR for your review: pricing-service changes and everything else".
- Further grant: "Add pricing-service config rollbacks too" -> "pricing-service config rollbacks now run on their own, with the same staging checks and production verification. Code changes in pricing-service still come to you as PRs."
- Page heading: "You decide what runs on its own. Start with the fixes you trust, and expand as your confidence grows."

#### 3.3.3 Self-healing customer proof

- 70% MTTR reduction; 96,000 engineering hours on track to be saved per year (Cloudways). See section 10.

### 3.4 Code Resilience

Source: [agentic-capabilities__code-resilience.html.txt]. Surface: the Traversal MCP server in a coding agent (Claude Code shown).

- Headline: "Every incident should make your code more resilient." Brings the PWM into development so "engineers and coding agents build with full production context, and risky changes get caught before they ship."
- "Any coding agent connected through the Traversal MCP server can ask whether a change is safe to merge, and get an answer grounded in live production."

#### 3.4.1 MCP tools used in the demo transcript

| MCP tool | Parameters shown | Purpose |
|---|---|---|
| `traversal - investigate` | `question`, `diff`, optional `session_id`, optional `window` (e.g. "24h") | Starts or continues an investigation; returns a `session_id` |
| `traversal - get_findings` | `session_id` | Returns "failure paths that only exist in production" |
| `traversal - recommend` | `session_id` | Returns a plan: "Fix first", "Watch after deploy", "Safe to ship" |

- Session ID format shown: `sess_7f19c2`; status "complete"; "elapsed_seconds: 41".
- Verdict labels shown: "CAUTION" (similar change caused an incident), "SAFE TO MERGE" (after the fix), "Risky".
- Investigation progress lines: "Mapped cart-api -> cart-db-primary, cart-db-replica-2", "Checked connection headroom and 6 weeks of pool history", "Found 2 other services sharing cart-db".
- Counts shown in one example: "Checked against 48 past incidents, 212 investigations, and 36 change reviews".
- Re-check: `traversal - investigate` with `question: "Re-check the updated diff"` and the same `session_id`.

#### 3.4.2 Demo findings (mockup, checkout-svc)

- Diff: `paymentsClient` retries changed from 2 to 5 in `src/payments/client.ts`.
- Failure paths found: legacy callers (mobile-bff v1, partner-api, batch-reconciler) retry 3x on 5xx, so one failed order can hit payments-db 15 times; change CHG-5120 lowers payments-db max connections from 400 to 300 across every region the same week; prior incident INC-3874 (Aug 22) where a retry bump exhausted the payments-db pool for 34 minutes.
- Recommended plan: Fix first: cap retries at 3 with exponential backoff and jitter; send a retry budget header so legacy callers stop multiplying attempts. Watch after deploy: payments-db active connections (alert at 80% of the new 300 limit) and checkout p99. Safe to ship: after CHG-5120 completes Thursday, behind feature flag `checkout.retry_v2` at 10%.
- Applied code (mockup): `retries: 3`, `backoff: { type: "exponential", baseMs: 200, jitter: true }`, `retryBudget: { header: "x-retry-budget", max: 3 }`.

#### 3.4.3 Demo: cross-repo learning (mockup, inventory-sync)

- Change: `warehouse.ts` retries 1 to 4. Traversal reports the same retry-amplification pattern "learned from last week's checkout-svc review", with `warehouse-api` called by 2 legacy services that retry on their own. Recommended cap of 3 with backoff and a retry budget header.

#### 3.4.4 Code Resilience customer proof

- 21% fewer incidents across the organization, attributed to DigitalOcean [agentic-capabilities__code-resilience.html.txt]. This figure is not on the DigitalOcean case study (section 13).

### 3.5 Production Support

Source: [agentic-capabilities__production-support.html.txt].

- Headline: "One interface. Every answer." A single natural-language interface "across all their data sources".
- Sources it searches (mockup): "metrics, logs, deploys, Kubernetes events, and runbooks"; GitHub PRs are also cited.
- Example Q&A shown:
  - "Why did checkout latency spike around 3 PM yesterday?" Answer cites metrics (p99 180ms to 2.1s), GitHub (PR #3120 made fraud checks synchronous), Kubernetes (fraud-scoring hit its 12-replica max), logs (4,800 timeouts in the next hour), runbook (raise max replicas before enabling synchronous checks).
  - Onboarding: "I'm new on payments. What does payments-api depend on, who owns it, and what broke last time?" Answer table: Dependency / Owner / Last incident (card-auth, Risk Platform, INC-4380 timeouts Sep 28; ledger-db, Data Infrastructure, INC-4211 failover Aug 14; fraud-scoring, Risk Platform, INC-4402 replica cap Oct 5; notifications, Growth Engineering, none in 90 days).
  - Follow-up chain: "Errors this week" (search-api 41% of 5xx; cart-svc 22%; notifications 9%), "Is the search-api spike tied to Tuesday's deploy?", "Has this happened before?" (INC-3902 in March, INC-4120 in July, both fixed by rebuilding the index before shifting traffic).
- Stated behavior: "Follow the question, not a fixed view" (follow-up questions across services and history).
- Other UI strings: "Ask Traversal something...", "Fast" mode, "Feedback", "Copy link", and the disclaimer "AI-generated content may be inaccurate, sensitive, or executable. Review before downloading, running, or sharing."
- Customer proof: 92% faster production queries and about 34 hours saved per week per team at a Fortune 100 financial services company [agentic-capabilities__production-support.html.txt]. Home-page card: 2,000+ senior engineer hours per month at a top global crypto exchange, projected [home.html.txt].

---

## 4. Traversal Workers (proactive agents)

Sources: [workers.html.txt] unless noted. Product GA: Sep 2, 2026 [videos__traversal-workers-are-now-generally-available.html.txt].

### 4.1 Positioning

- "Proactive, superintelligent AI SREs that watch continuously, decide for themselves when to get involved, and stay until the fix is nailed."
- Autonomy phases (video): "invoked" (agents waiting to be opened), "background" (jobs and alert rules on predicted conditions), "proactive" (agents deciding for themselves when to engage) [videos__from-invoked-to-proactive-what-changes-when-your-incident-response-agent-goes-fully-autonomous.html.txt]. Traversal Workers are called "the third phase of agent autonomy" [videos__introducing-traversal-workers.html.txt].
- A Worker "lives in your Slack or Teams incident channel and goes to work the moment an alert fires" [videos__introducing-traversal-workers.html.txt].

### 4.2 Five console capabilities

| # | Capability | Description |
|---|---|---|
| 01 | Deploys where it's needed | Traversal scans the workspace and puts Workers in the channels that need them |
| 02 | Live scratchpad | The Worker's working synthesis; for incidents it doubles as the postmortem |
| 03 | Ready when the incident closes | Summary, timeline, root cause and suggested alerts, written from the channel |
| 04 | Private chat | Ask a Worker anything without adding noise to the channel |
| 05 | See the impact | Engineering hours saved and downtime averted, month over month, by incidents and alerts |

### 4.3 Five behavior principles

1. **Works wherever the incident is**: Slack, Microsoft Teams or the web, "for multiplayer debugging even when no channel exists yet".
2. **You're always in control**: every Worker's arrival message has a one-click button to remove it. "Read-only where it can be, and it never touches your alerting, paging, or routing on its own."
3. **Never loses the thread**: severe incidents run for hours or days; "A Worker doesn't degrade as the conversation grows".
4. **Reads the room, not just the data**: knows when to open a thread, when a one-line ack is enough, and when to stay quiet. "It errs toward silence."
5. **Closes its own loop**: knows when an incident is remediated and writes the postmortem without being prompted.

### 4.4 Worker types

| Worker | Trigger / scope | Source |
|---|---|---|
| Alert Worker | Triages alert volume continuously; surfaces only what needs a human; closes out the rest; drafts fixes for noisy monitors | workers.html.txt, agentic-capabilities__alert-intelligence.html.txt |
| Incident Worker | Joins an incident channel (or web, with no channel) and returns one evidence-backed root cause | workers.html.txt, surfaces__slack.html.txt |
| Custom Workers (PR review) | Review every PR and patch against the PWM before it merges, checking the services and dependencies a change touches and how similar changes have behaved | videos__traversal-closes-the-outer-loop-of-the-sdlc-powering-reliability-end-to-end.html.txt |
| Deployment and Patch Workers | Watch every rollout, separate a bad deploy from everyday noise, roll back, propose a fix, verify recovery | videos__traversal-closes-the-outer-loop-of-the-sdlc-powering-reliability-end-to-end.html.txt |

- The outer-loop video says Alert and Incident Workers "now work as a team, passing full context from triage to investigation to full remediation" [same file].
- Automation example of a PR Worker: "Code Review" app posts PR review requests; Traversal replies in-thread with a risk verdict [automations].

### 4.5 Console (mockup, alert and incident Workers)

- Header "Workers" with count "12"; "Deploy new Worker" button.
- Filters and sort as in section 3.1.1.
- Worker detail shows "Schedule" and "Edit worker" buttons and a status line "Stable - Updated today at 9:05 AM".
- Scratchpad and Private chat as in section 3.1.2.

### 4.6 Incident Worker (mockup)

- Example incident channel `#inc-388-search-latency`, severity "Sev-2". Post: "Search p99 is 4x baseline since 2:10. Likely cause: cache stampede on shard 7 after config push cfg-1182."
- Joins "Traversal, Lin Zhao, and 2 others". Web-only variant labelled "Traversal - web - search-latency - no channel needed".
- Channel history indicator: "412 messages - 19 hours".
- "One click removes Traversal from this channel."
- Sidebar channels include `#search-team-chat`, `#inc-388-search-latency`, `#alerts-search`, `#deploys`, `#eng-general` (mockup).

### 4.7 Postmortem and closure

- When an incident closes: "Summary, timeline, root cause and suggested alerts, already written from what happened in the channel" [workers.html.txt].
- Worker "writes the postmortem without being prompted" [same file].
- Quote from a DigitalOcean SRE on the Workers page: "Buttery smooth process, we should do away with PIRs and just use Traversal and Slackbot." [workers.html.txt].

### 4.8 Impact measurement

- Console card "See the impact": engineering hours saved and downtime averted, month over month, by incidents and alerts [workers.html.txt].

### 4.9 Pricing relation

- Workers are the product named on the Get Pricing page: "Traversal Workers - your superintelligent, proactive AI SRE teammates" [get-pricing.html.txt].

---

## 5. Surfaces and integration points

### 5.1 Web app

Source: [surfaces__web.html.txt] unless noted. URL shown: `app.traversal.com`.

- Purpose: "Every investigation, in one place. No install, no channel to join."
- Navigation (mockup): "New investigation", "Manage", "Investigations". Workspace switcher shows "Acme Corp". User avatar "AR Alex Rivera".
- Composer: "What should Traversal investigate?"; mode dropdown "Now Auto"; "12 Integrations: + Add More" chip; "Recent Escalations" and "Suggested Prompts" tabs.
- Recent escalations shown: "INC 2290 - Elevated latency on search" (fired 1:14 PM New York), "INC 2287 - Payment webhook retries failing" (11:42 AM), "INC 2284 - Inventory sync lagging in eu-west" (9:05 AM).
- "and more": "Access Traversal directly in your tools. Configure anytime within settings. Connect".
- Investigation panel: title, "Share" button; status line "Gathered alerts, recent deploys, and cart-api logs for us-east"; "Using Production World Model"; "Traversing in Deep Mode..."; "Summary"; "Root Cause:"; a "PR / Title / Merged / Key changes" table row for `#2291` (max_pool_size 50 to 10, merged 13:47 UTC).
- Input: "Ask Traversal something..." with "Fast" dropdown and send. Disclaimer "AI-generated content may be inaccurate, sensitive, or executable. Review before downloading, running, or sharing."
- Three surface features described:
  1. Explore the PWM service by service, "the same causal map every investigation runs against".
  2. "Start from a blank slate or a paste": type a question or paste an alert or ticket, and Traversal "pulls out the entities and time window automatically".
  3. "Run as many investigations as you need": open a new tab for each; "No queue, no waiting on one to finish before the next begins".
- Investigation sample (mockup): "cart-api 502 rate rose from 0.1% to 7.2% starting 13:58 UTC, concentrated on requests that read from cart-db". Deploy #2291 at 13:52 UTC. Hypothesis: connection pool cut in deploy #2291 starving cart-api; cart-db-replica-2 connections pinned at 10 with queue time rising from 4ms to 1.9s. Root cause: pool max cut from 50 to 10.
- Web-app-only claims: "Every chart", "every configuration", "every node in your Production World Model" are visible in the browser [surfaces__web.html.txt].

### 5.2 Slack

Source: [surfaces__slack.html.txt] unless noted.

- Headline: "@Traversal meets you where you are." Traversal "starts or joins the incident channel the moment something breaks, or investigates the moment you mention it."
- Findings land in the thread as they are ready, "with Traversal's chain-of-thought streamed live, directly in the Slack window".
- Mention pattern: `@Traversal why are cart 502s spiking in us-east?` in a thread. Replies show "Investigating...", progress ticks ("Checked cart-api error logs in us-east", etc.), then the result with "Suggested fix: restore the pool to 50. PR #2297 is ready for review." and a "Reply..." box.
- Channel context: "Traversal can pull context from any channel it's been added to. Reference other channels to enrich an investigation, or ask it to summarize activity across channels, in a channel or in a DM."
- Follow-up: "Tag @Traversal in the same thread to ask a follow-up or trigger more analysis."
- Proactive posture: "It speaks up only when it has something worth saying."
- Channel joins: see section 5.6.
- Pinned runbooks on the sample channel: "Runbooks" and "cart dashboards" bookmarks (mockup).

### 5.3 Microsoft Teams

Source: [surfaces__teams.html.txt] unless noted.

- Headline: "@Traversal meets you where you are." "Mention it in a channel and get the full agent, not a lighter version of it."
- Mockup of a Teams incident chat `Incident-2291`: Traversal posts "I found an issue in cart-service: connection pool exhaustion on the cart DB replica, triggered by the 1:52 PM deploy. 112 failed checkouts so far."
- Deep-investigation status: "I'm starting a deep investigation now | P1 | cart-db."; "Traversed for 1m 12s"; "Mapping the cart-service issue with recent deploys"; "Findings so far" bullets (error rate 7% at 13:58 UTC; deploy 6 minutes before the spike; p99 on /api/cart from 140ms to 2.1s); "+2 more"; button "View in Traversal".
- Follow-up example: "Is this isolated to the replica or is the primary cart DB seeing pressure too?" Answer: primary at 31% of connection limit with flat latency; replica pool at 10 of 10 since the deploy.
- Send control: "Send to: thread only" dropdown.
- Feature list: root cause where you investigate; follow-up by tagging; "Same agent, no lighter version for Teams".

### 5.4 MCP

Source: [surfaces__mcp.html.txt] and [developers.html.txt].

- Supported clients: "Claude Code, Cursor, and other MCP-compatible interfaces."
- MCP server URL: `https://api.traversal.com/mcp` [developers.html.txt].
- Client configuration JSON shown: `"mcpServers": { "traversal": { "url": "https://api.traversal.com/mcp" } }`.
- Server card: `api.traversal.com/.well-known/mcp/server-card.json` ("Name, endpoint and authentication for the Traversal MCP server") [developers.html.txt].
- Docs MCP server: `docs.traversal.com/mcp` ("Search the Traversal docs from your AI client") [developers.html.txt].
- MCP docs page path: `docs.traversal.com/using-traversal/mcp` ("Investigate from Claude, Cursor and other AI clients, read reports and work with Workers") [developers.html.txt].
- Demo in the MCP page: Claude Code session in `~/acme/cart-api` with "MCP: traversal connected"; user asks to restore cart-api's DB pool to 50 and check production before committing; Traversal returns "Safe to merge", the agent commits `Restore cart-api DB pool to 50 (reverts #2291 change)`. Plus a 24h investigation window.
- Claims: "Traversal processes production data continuously in the background. Invoke it through MCP and there's already a diagnosis waiting." and "What it learns feeds back into the Production World Model" [surfaces__mcp.html.txt].
- Also see section 3.4 for the code-resilience MCP flow.

### 5.5 API and developer resources

Source: [developers.html.txt].

- Headline: "Start investigations from your own tools, follow them as they run, and use Traversal from Claude, Cursor and other AI clients over MCP."
- Example call (verbatim):
  `curl https://api.traversal.com/v1/sessions -H "Authorization: Bearer $TRAVERSAL_API_KEY"` labelled "REST API - list your sessions", "Authenticate with an API key".
- Documented resources (URLs as listed):

| Resource | Location | Stated content |
|---|---|---|
| Documentation | docs.traversal.com | Set-up, integrations, deployment options, day-to-day use |
| API overview | docs.traversal.com/api/overview | Base URL, versioning, authentication, error handling |
| Authentication | docs.traversal.com/api/authentication | "Create and manage API keys, and use service accounts for API and MCP clients" |
| OpenAPI spec | docs.traversal.com/api/openapi.yaml | Full API description |
| OpenAPI JSON | docs.traversal.com/api-reference/openapi.json | API spec as JSON |
| Streaming | "Sessions API - stream session status" | "Follow an investigation live with Server-Sent Events instead of polling" |
| llms.txt | traversal.com/llms.txt and docs.traversal.com/llms.txt | Plain-text site and docs indexes |

- Only one endpoint is shown in the folder: `GET https://api.traversal.com/v1/sessions`. Other endpoints, request and response fields, error codes and rate limits are not in the folder.
- The page states that service accounts exist for API and MCP clients. No roles or scopes are listed.

### 5.6 Automations (Slack-based)

Source: [platform__automations.html.txt] unless noted. Four automation types are shown on the page.

#### 5.6.1 Channel joins

- "Traversal joins the moment a new channel forms, no invite required, and gets to work immediately."
- Example: channel `#inc-4821-checkout-latency`, created by Jamie Chen with topic "Sev-2: checkout-svc p99 latency above 2s". Message "Traversal joined #inc-4821-checkout-latency automatically". Traversal's first reply: "Pulling logs, metrics, traces, and recent deploys for checkout-svc."
- Example output: "Likely root cause: redis-cluster-04 started rejecting connections after deploy 7f3c2a, 14 minutes before the alert." Impact: "Session-cache starved -> checkout falls back to auth-svc; rejection rate 0% -> 38%." Suggested next step: "Roll back 7f3c2a or raise the redis connection limit."
- Channel naming pattern in mockups: `inc-<number>-<slug>`.

#### 5.6.2 Custom instructions

- "Tell Traversal what to do in plain English... and it follows through on its own from then on."
- Example instruction in `#platform-reviews`: "@Traversal from now on, respond to every PR review posted here with a production risk check."
- Confirmation: "Got it. I'll check every PR review posted in #platform-reviews against production and reply in the thread." and the status "Custom instruction saved".
- Example outputs: PR #2092 (checkout-svc: reduce users-svc timeout to 200ms) answered "Risky. users-svc responds in up to 1.4s at peak..." and "A similar cut caused INC-482. Keep 5000ms or add a fallback." PR #2101 (search-indexer batch size to 500) answered "Low risk... Safe to merge."

#### 5.6.3 Scheduling

- "Set a recurring check, like revisiting an incident every 12 hours, and Traversal follows up without anyone having to remember."
- Example: "@Traversal every hour, scan #payments-prod-alerts and tell me if card authorization errors go above 2%. Ignore the nightly batch job retries."
- Schedule card: "Every hour - #payments-prod-alerts", "Alert: card auth error rate > 2%", "Ignore: nightly batch retries", "Next check 3:00 PM".
- Behavior: routine "All clear" messages with the rate; "Skipped 3 batch retry alerts"; escalation at 5:00 PM "card authorization errors are at 3.4% and climbing", linked to rewards-api timeouts to card-auth from 4:41 PM, with "investigation opened".

### 5.7 Surfaces claims summary

- Same PWM and Causal Search Engine on every surface [surfaces__*].
- "Slack and Teams to investigate with your colleagues. Web to browse and review. API and MCP to build it into your own stack." [surfaces__*].

---

## 6. Integrations

Source: [platform__integrations.html.txt] unless noted.

### 6.1 Category counts shown on the page

| Filter | Count shown |
|---|---|
| All | 32 |
| Telemetry | 18 |
| Developer Tools | 4 |
| Productivity | 9 |
| Custom Integrations | 1 |
| Available via MCP | 1 |
| Coming Soon | 1 |

The counts do not reconcile with the listed cards (section 13).

### 6.2 Native integrations listed

| Category | Integrations (as listed) |
|---|---|
| Telemetry (18 in the count) | Datadog, Grafana, Prometheus, Sentry, Elasticsearch, OpenSearch, Alertmanager, AppDynamics, CloudWatch, Coralogix, Dynatrace, Loki, Mimir, Splunk, Tempo, ThousandEyes, VictoriaMetrics, Kubernetes |
| Developer Tools (4) | GitHub, GitLab, MotherDuck, AWS Account |
| Productivity | Confluence, Jira, Linear, Notion, FireHydrant, incident.io, Microsoft Teams, ServiceNow |
| Custom Integrations | MCP Servers |

- Source-type coverage stated in the Why page: MELT telemetry, source code, deploys, runbooks, historical incidents, Jira [why-traversal.html.txt].
- Customer deployments name these sources: DigitalOcean (Grafana, Elastic, VictoriaMetrics, GitHub, Alertmanager, Confluence, Slack); PepsiCo (Elastic, AppDynamics, ServiceNow, Azure Data Lake (ADLS), ThousandEyes, Grafana); crypto exchange (Splunk, VictoriaMetrics, Sentry, among 7+ tools) [customer-stories files].

### 6.3 Available via MCP (listed as "VIA MCP")

New Relic, Rootly, Wiz, Glean, Databricks, LaunchDarkly, Jenkins, Zoom, WebEx, Google Chat, Zabbix, Forward Networks, Akamai, F5 (the F5 label is ambiguous, see section 13).

### 6.4 Coming soon

- Azure Monitor, ClickHouse, Google Cloud (labelled "Coming soon").

### 6.5 Connection and security statements

- "Nothing to install. No agents, no sidecars, nothing added to what you already run. Connects over read-only APIs to telemetry you've already approved." [platform__integrations.html.txt]
- "Read-only by default. Traversal is a consumer of telemetry you already trust, operating inside limits your security team already set." [same file]
- "No topology to define. Traversal builds a map of your environment from the telemetry itself." [same file]
- Connection security per the Security page: "Connections use encrypted channels, tokens or API key authentication, and support private network connectivity." [security.html.txt]
- Note the Integrations page has a search box and filter chips and an empty-state message "We couldn't find any matches to your search." [platform__integrations.html.txt]

### 6.6 Integration-specific claims elsewhere

- "Traversal Now Sees Your AWS Stack: Introducing CloudWatch and AWS Account Integrations" (Oct 28, 2026, headline only) [resources.html.txt].
- The Integrations page is the only file with the full catalog; no per-integration scopes, fields, or setup steps are in the folder.

---

## 7. Analytics (product usage analytics for admins)

Source: [platform__analytics.html.txt] unless noted. Page title "Understand how your team uses Traversal."

### 7.1 Views and tabs

- Date ranges: 7d, 30d, 90d (example range "Sep 30 - Oct 6, 2026").
- Tabs: "At a glance", "Usage", "Trend", "Heatmap".
- Metric cards: Sessions, Active users, Sessions per user, New users.

### 7.2 Features (six, as listed)

| # | Feature | Detail |
|---|---|---|
| 01 | Usage over time | Sessions and active users day by day, from the last week to the last quarter |
| 02 | Adoption at a glance | Sessions, active users, sessions per user, new users; update with date range |
| 03 | Every session, traceable | Click a number to see the sessions behind it: investigation name, user, start time (UTC) |
| 04 | Top users and channels | Top users, top channels by number of sessions |
| 05 | Your investigators | Everyone using Traversal; new adopters and active streaks called out |
| 06 | Activity over time | Daily heatmap of sessions showing weekly rhythm |

- Charts named: "Sessions over time" (daily, total sessions, last 7 days), "Team adoption", "Top users (# of sessions)", "Top channels (# of sessions)", "Top investigators".
- Session list table columns: "Investigation name", "User", "Timestamp (UTC)" (sortable descending). Sample total "12,408" sessions this period.
- Investigator summary sample: "1,148 investigators this period, 64 new, 402 on a streak".
- Export: "Export" button; "Every chart downloads as CSV or PNG, labeled and ready for a slide."
- "Shareable views: Filters and date ranges live in the URL."
- "Every metric defined: Hover any number to see exactly what it counts."
- "Analytics API: Pull the same metrics into your own dashboards and scorecards."

---

## 8. Security, deployment and data handling

### 8.1 Security and compliance

Source: [security.html.txt] unless noted.

- "Traversal maintains a SOC 2 Type II attestation, aligns with GDPR and HIPAA requirements, and undergoes regular third-party penetration testing." Link: "Visit Trust Center".
- Security-first architecture: "Read-only access, always. No sidecars or pod injections." (Compare the read-only exceptions in section 13.)
- Fast time to insight: "Scales from a single team to the whole company with minimal setup, continuous self-learning, and no additional security overhead as you grow."
- Vulnerability reporting: "Please report it responsibly by contacting security@traversal.com." Address shown on the page.

### 8.2 Deployment models

| Model | Statement | Source |
|---|---|---|
| SaaS | Vendor-hosted; PepsiCo deployed "via a SaaS deployment model" | customer-stories__pepsico.html.txt |
| Private, on-premises | "Private, on-premises deployments" listed; DigitalOcean deployed "on-prem with read-only access to its full observability stack"; Fortune 100 company uses an on-premise deployment "to maintain complete control over sensitive financial data" | security.html.txt, customer-stories__digitalocean.html.txt, customer-stories__fortune-100-financial-services-company.html.txt |
| BYOC (Bring Your Own Cloud) | "Complete data residency in your cloud account, maintaining full ownership of networking and security controls." Crypto exchange ran "inside the customer's environment via read-only access" | security.html.txt, customer-stories__leading-global-crypto-exchange.html.txt |
| BYOM (Bring Your Own Model) | "Run Traversal with your preferred LLMs, including self-hosted or customer-managed models, to meet performance, cost, and data-control requirements." | security.html.txt |
| Cloudways custom path | Machine-level logs and metrics accessed directly "rather than reading from a centralized observability stack", via "a custom proxy" to customer endpoints (Sensu, Ansible) | customer-stories__cloudways.html.txt |

- FAQ on the home page: "supports BYOC/BYOM (bring your own cloud/model), so your telemetry and source code stay inside your own environment and infrastructure boundaries" [home.html.txt].
- Comparison FAQ: "Traversal is agentless, sidecarless, and read-only. It can run SaaS, or entirely in the customer's own environment (both BYOC/BYOM)." [comparison__traversal-vs-datadog.html.txt, comparison__traversal-vs-resolve-ai.html.txt]
- Traversal's "Private, on-premises deployments" is listed under the security headline area [security.html.txt].
- Deployment-time statements: Fortune 100 "integrated into frontline operations in under 6 months, given the on-premise deployment and senior executive sponsorship" [customer-stories__fortune-100-financial-services-company.html.txt]. Crypto exchange: "Within 7 days ... production-ready" [customer-stories__leading-global-crypto-exchange.html.txt]. Nubank/others not stated. Also "7 days from deployment to actionable RCA" [platform__production-world-model.html.txt].

### 8.3 Access model

- "Traversal deploys read-only by default" [home.html.txt, comparison__traversal-vs-rootly.html.txt].
- Customer evaluation checklist from the Rootly comparison: "Confirm data residency and training policy, access levels (Traversal is read-only by default), BYOC/BYOM options if required, and how each product shows its reasoning" [comparison__traversal-vs-rootly.html.txt].
- Rights of the connected sources: "Query limits you control: Which query types are permitted and what rate limits apply are configured by you." [platform__integrations.html.txt]
- Write actions shown in other pages (not reconciled with read-only, section 13): pull requests opened (self-healing, Incident RCA "Apply fix"), "Merge anyway" and "Dismiss" buttons, Alert Worker threshold change applied after approval, rollbacks, IP blocking and service restarts for Cloudways customers.

### 8.4 Data handling

- Telemetry stays inside the customer's environment under BYOC or on-prem; "No data leaving the VPC" was a stated requirement at the crypto exchange [customer-stories__leading-global-crypto-exchange.html.txt].
- "Traversal's Causal Indexer distills telemetry by 1000x with zero signal loss, so the exchange's full production telemetry becomes tractable to reason over without ever leaving the VPC" [same file].
- Training policy: the Rootly comparison asks customers to "Confirm data residency and training policy" but the folder says nothing about whether Traversal trains on customer data [comparison__traversal-vs-rootly.html.txt].
- Knowledge: "Traversal learns context on its own" (no statement of retention period in the folder).
- Trust Center link exists; its contents are not in the folder [security.html.txt].

### 8.5 Commercial model

- The Get Pricing page gives no prices, tiers or unit definitions. Pricing is discussed in a walkthrough that covers: investment volume (alert and incident volume by severity, stack, telemetry footprint), deployment and rollout (team size, on-call structure, coding agents and MCPs), and "Which of our agentic capabilities, from Incident RCA to Production Support, will have the most impact". Output: "clear pricing for your use case and a path to a pilot or production deployment" [get-pricing.html.txt].
- Rollout shape: "Start narrow with one team, broad across the org, or somewhere in between" [get-pricing.html.txt].
- Named product: "Traversal Workers" [get-pricing.html.txt].
- Customer proof in the pricing page: same aggregate metrics as the home page (see section 10) [get-pricing.html.txt].

---

## 9. Research and benchmarks

Source: [research.html.txt] unless noted.

### 9.1 Research framing

- "Frontier research for a superintelligent SRE." Production systems need advances in "harness optimization, continual learning, and reinforcement learning".
- Six challenges named: scale and complexity; causation vs correlation; constant change ("reason without hindsight"); latency ("seconds or minutes, not hours"); heterogeneity and ambiguous ground truth; high-stakes decisions.

### 9.2 Research areas

| Area | Sub-topics listed |
|---|---|
| Data Processing and Production Modeling | Compression, indexing, RL environments. Goal: "agent-native data indices and RL training environments" |
| Autonomous Agent Architecture and Optimization | Causal reasoning; harness design and optimization; context engineering; "ensembling" |
| Evaluation and Benchmarking | Benchmark design; task scoring; backtesting; task replay |
| Continual Learning | Auto-research; reinforcement learning; continual learning; distillation |

### 9.3 Publications (listed)

| Date | Title | Authors (as listed, includes Traversal founders) |
|---|---|---|
| Oct 2026 | MatrixFormer: A Foundation Model for Matrix Completion | Feitelberg, Choi, Dwivedi, Agarwal, Saha |
| Jul 2026 | ORCA-bench: How Ready Are Language Model Agents for Oncall? | Gong, Choi, Agarwal, Schechner, Huang, Agrawal, Agarwal, Dwivedi |
| Jun 2026 | Express Language Modeling | Gong, Dwivedi, Carrell, Mackey |
| Feb 2026 | Gopo: Policy optimization using ranked rewards | Choi, Agarwal, Dwivedi, Saha, Kim |
| Oct 2025 | One Pipeline, Many Transformers: Pattern-Specific Imputation Specialists for Tabular Missing Data | Feitelberg, Choi, Agarwal, Dwivedi, Saha, Ahmad |
| Jun 2025 | N2: A Unified Python Package and Test Bench for Nearest Neighbor-Based Matrix Completion | Choi and others |

- Papers in the list are not described beyond titles.

### 9.4 ORCA-bench (vendor-run benchmark, third-party-style claims)

- "What SWE-bench did for software engineering, ORCA-bench does for on-call": evaluates frontier models on production root-cause analysis.
- Developed with researchers at Columbia University and Cornell Tech.
- Scale: 19 microservices in 13 languages; 1,079 expert-validated RCA tasks; 50+ GB of telemetry; five frontier models as baselines; ground truth validated by expert SREs.
- Links: arXiv report and dataset.
- Results (data as of Jul 2026):
  - Best frontier-model RCA accuracy on medium tasks: 25.3%.
  - Implausible root-cause predictions across tested models: 7% to 40%.
  - Accuracy drop when models lack source-code access: 9 to 16 percentage points.
- Per-model table (values as laid out in the scrape, see section 13 on label order):

| Model | RCA accuracy (medium / hard) | Implausible RCA (lower is better) | Accuracy drop without source code |
|---|---|---|---|
| Claude Sonnet 4.6 | 25.3% / 8.6% | 14.8% | -10 pp |
| GPT-5.5 | 25.0% / 8.6% | 25.0% | -16 pp |
| Claude Opus 4.7 | 24.7% / 10.0% | 12.6% | -9 pp |
| GLM-5 | 16.8% / 1.1% | 40.2% | -11 pp |
| DeepSeek-V4-Pro | 14.9% / 5.4% | 7.2% | -10 pp |

- The research page labels the first column "Medium" and the second "Hard" [research.html.txt].
- The research page presents "Confident but implausible root causes" as the metric for the implausible column [same file].

### 9.5 Traversal-bench (internal benchmark)

- "An internal benchmark comparing Traversal against frontier models with direct tool access on real, high-severity enterprise production incidents."
- Environment: a Fortune 100 financial services enterprise with 4,000+ services. Tasks: 25 real Sev 1-3 production incidents. Scale: 500+ TB/day of telemetry; 100K+ code repositories. Baseline: frontier models with direct MCP or API access. Evaluation: blinded, pairwise RCA assessments against human incident records.
- Data as of Jul 2026.
- Incident RCA Elo scores (single Traversal configuration against every direct-access baseline; axis starts at 1300; 1500 is centred; +100 Elo is about 64% win probability):

| Entry | Elo |
|---|---|
| Traversal (Jul 2026) | 1696 |
| Fable 5 + MCP | 1441 |
| Sol 5.6 + raw API | 1418 |
| Fable 5 + raw API | 1409 |
| Opus 4.8 + MCP | 1400 |
| Opus 4.8 + raw API | 1375 |
| Sol 5.6 + MCP | 1369 |

- Traversal lead: +255 Elo over the best direct-access entry.
- Upgrade paths shown: a direct-access model swap "Opus 4.8 + MCP to Fable 5 + MCP" gave +41 over 3 months; "Traversal (Apr 2026) 1543 to Traversal (Jul 2026) 1696" gave +153 from April to July.
- Speed: "Minutes per incident (lower is better)": Traversal (Jul 2026) 9.5 min; Fable 5 with MCP (best direct-access by Elo) 19.7 min (2.1x slower); Sol 5.6 with API (second best) 33.5 min (3.5x slower).
- Headline stats: 83% "Traversal's RCA win rate against the strongest direct-access baseline"; "2-3x faster investigations than the top two direct-access baselines"; "+153 Elo ... vs +41 from a frontier-model upgrade".

### 9.6 Research culture

- "Academic rigor. Production-scale challenges. Startup speed." Research has been foundational; "Three of our cofounders hold PhDs in machine learning, and two are professors."
- AI researchers work with distributed-systems engineers, infrastructure specialists and SREs.
- Open roles link: "See open roles" [research.html.txt].

---

## 10. Customers and evidence

### 10.1 Aggregate claims

Sources: [customers.html.txt], [home.html.txt], [why-traversal.html.txt], [get-pricing.html.txt], [about.html.txt].

- "AI site reliability trusted by Fortune 100 enterprises" [customers.html.txt].
- Averages across customers: 43% MTTR reduction; 4,510 engineering hours saved ("average per customer") [customers.html.txt].
- Scale claims: 5000+ microservices; more than 1 PB logs per day; 140 million customers [home.html.txt, customers.html.txt].
- Story-level table (customers.html.txt, Customers page): see 10.2.
- Other proof points on the home page: "92% of root causes were helpful; 0 misleading responses; 10 min median time to final answer" (Nubank). "80% RCA accuracy across incidents; 6,000 engineering hours saved per year" (PepsiCo). "38% MTTR; 3,600 engineering hours saved annually" (DigitalOcean). "70% MTTR; 96k support engineering hours saved per year; 845k+ customer applications; 125k+ annual investigations" (Cloudways).

### 10.2 Customer stories

Each entry: metrics as stated, then key facts. Source is the case-study file named.

#### Nubank (quote only; no case-study file in the folder)

- Quote from David Velez, Founder and Global CEO: "Five weeks into our Traversal rollout... We're expanding it wave by wave."
- Metrics: 92% of root causes were helpful; 0 misleading responses; 10 min median time to final answer. [home.html.txt, customers.html.txt]
- Nubank is named as a Series B-era engineering customer in [videos__traversal-raised-a-120m-series-b-with-a-1b-valuation.html.txt].

#### Harvey (no case-study data in the folder beyond the quote and title)

- Quote from Siva Gurumurthy, CTO of Harvey: "...an AI-native development lifecycle all the way to production as Harvey scales."
- Case study title: "How One of AI's Fastest-Growing Companies Pairs Its Own AI SRE with Traversal Workers for Faster Remediation" (Oct 28, 2026, tagged Harvey) [resources.html.txt, customers.html.txt].
- The metrics "80% RCA accuracy" and "6,000 engineering hours saved per year" sit next to the Harvey quote on the home page, but the PepsiCo story carries the same figures (see section 13).

#### PepsiCo (customer-stories__pepsico.html.txt; case study dated Mar 10, 2026)

- Scope: over 3,000 applications; One PepsiCo Operations Centre (OnePOC), the first line of defense for production incidents. Over 80% of major incidents were first detected by employees on the warehouse floor or frontline staff.
- Volume: over 500,000 alerts per month; "tens of thousands of unresolved alerts and hundreds flagged as high priority".
- Pilot: 4-week pilot on 4 business-critical applications; six read-only data sources: Elastic, AppDynamics, ServiceNow, Azure Data Lake (ADLS), ThousandEyes and Grafana; SaaS deployment.
- Pilot results: over 80% RCA accuracy; 500+ engineering hours saved per month; backlog of 700+ high-severity alerts eliminated.
- Expansion: planned rollout to 66 applications.
- Results: more than 200% increase in alert processing capacity; "over 500 engineering hours saved per month"; investigation time reduced by 70%; "~10 minutes saved per high-priority alert and over 100 high-priority alerts each day".
- Incident example (Oct 31, 2025, 4:06 AM): warehouse pallet-movement application failed; AppDynamics alert; investigation launched; within 3 minutes identified CPU saturation on a shared middleware node, correlated with a critical application deployment 21 minutes earlier; contained within 30 minutes.
- Note: the PepsiCo story reuses "500 engineering hours saved monthly" for both alert triage and RCA (section 13).

#### DigitalOcean (customer-stories__digitalocean.html.txt; case study dated Oct 8, 2025)

- Scope: DO serves over 600,000 customers across more than a dozen data centers.
- Deployment: proof of concept, then on-prem deployment with read-only access to nine systems; the page names Grafana, Elastic, VictoriaMetrics, GitHub, Alertmanager, Confluence, and Slack. Between 30 million and 300 million logs per incident.
- GA across the engineering organization; used by 50+ engineers per month.
- Two entry points: investigation in the UI, or automatic triggers in Slack. Traversal auto-triggers in new incident channels "within seconds". Runs continuously in key alert channels, either investigating or deferring to DO's automated runbook.
- UI features cited by DO: blast radius, response timeline, alternate hypotheses, system maps, and the evidence behind each conclusion. Lightweight feedback loop on each investigation.
- Accuracy: over three months, correctly identified the relevant logs, metrics or PRs in 73% of in-scope incidents.
- Incident example: customers could not select a data center region when creating Droplets (4:54 PM); incident channel created 5:52 PM with Slackbot joining; 6:03 PM root cause (a recent change in a deeply nested, non-obvious service); PR rolled back; resolved 6:20 PM. "Traced in 11 minutes and fixed in 28 minutes."
- Quote: "Traversal's agents were identifying root causes in under a minute" (Bratin Saha, Ex. CTO and CPO).

#### Cloudways (customer-stories__cloudways.html.txt; case study dated Oct 13, 2025)

- Product: "Cloudways Copilot", the first instance of self-serve site reliability as a service, GA August 2025, rolled out to all 845k+ customer applications.
- Volume: over 1,000 investigations per day, expected to grow to as many as 4,000 per day as the rollout completes.
- Pilot began with 500 Cloudways WordPress customers. Monitors the web stack, disk, inodes and host health; detects issues "within seconds" (bot crawling, DDoS, disk full, inodes full, service failures).
- Self-healing: "SmartFix" lets users run recommended remediations from the support flow "with the click of a button".
- Integration: custom Cloudways endpoints (Sensu for alerts, Ansible for workflows) via a custom proxy for machine-level data.
- Page text says Copilot is "powered by DigitalOcean's proprietary Gradient AI platform" (see section 13).
- Incident example: at 2:07 PM a WordPress site slowed (502 and 524 errors); 2:08 Traversal began; 2:10 abusive IPs identified; 2:12 proposed blocking the IPs and restarting services; 2:13 one-click resolution, "under 5 minutes".
- Customer quotes: Suhaid Zaheer (SVP and GM Managed Hosting) "over 95% accuracy"; David Pisarek (WOW Digital) monitoring 47 applications; Blake Whittle (ClikIT); Jonathan Sokol (Mint Media) 180+ sites and "15 hours in just the last month".
- Stats: 70% MTTR reduction; 96k support engineering hours saved per year; 845k+ customer applications; 125k+ annual investigations.

#### Fortune 100 financial services company (customer-stories__fortune-100-financial-services-company.html.txt; dated Mar 3, 2026)

- Unnamed in the story. Pilot with a clear set of evaluation criteria at each stage, security-first.
- Deployment: on-premise; integrated into frontline operations in under 6 months; senior executive sponsorship.
- Results (within the defined scope where observability integrations exist): 32% reduction in potential MTTR; 82% RCA accuracy across in-scope applications; root cause "in minutes" for multi-team incidents. Where RCA is not found, Traversal narrows scope and identifies teams.
- Scale: thousands of applications; billions of transactions daily; 250 billion logs of interest ingested every day; Kubernetes, Lambda, mainframe and on-premises estates.
- Outcome language: "a potential shift toward agentic incident response".
- Customer quote: "Instead of the company's engineers responding to incidents across their infrastructure manually, Traversal completes comprehensive RCA in minutes, ingesting 250 billion logs of interest every day."

#### Leading global crypto exchange (customer-stories__leading-global-crypto-exchange.html.txt; dated Jun 2, 2026)

- Scale: nearly 1,500 services across 7+ observability and incident tools; dozens of customer-facing products; over 1,800 production incidents per year across P0-P4; 100+ incidents per month.
- Stack: self-managed inside the exchange's VPC; Splunk, VictoriaMetrics and Sentry named.
- Selection criteria (four): root-cause accuracy, lower investigation latency, BYOC deployment compatible with data residency, and no "extensive manual configuration, markdown files, or constant coaching".
- Evaluation: two senior engineers ran a four-day backtest on 25 real production incidents against production-scale data, scoring accuracy and latency against baseline manual MTTR. Separate Production Support evaluation: 20 historical investigations replayed from shared support channels, 30 engineering questions run side-by-side in the UI, graded by the users who would use it.
- Results: exact root cause ("bullseye") on roughly one third of the 25 incidents; most others partially diagnosed; projected 40%+ MTTR reduction; 75% RCA accuracy, defined as "either bullseyed the root cause or substantially narrowed the investigation scope"; production-ready within 7 days; Production Support projected at 2,000+ senior engineering hours reclaimed per month (about 12 senior FTEs; about 24,000 hours per year on platform Q&A).
- Pain: MTTR from 30+ minutes to 8+ hours; 95% of time spent locating signals and 5% deploying a fix; over 1,100 engineering hours every month in war rooms.
- Quote from the Head of SRE: "...because you have the BYOC product... we don't need to maintain extra context on our end."

#### American Express (mention only)

- Press headlines (Mar 3, 2026): "American Express Taps Traversal to Transform Site Reliability Engineering with AI" and "American Express Partners with and Invests in AI Operations Startup Traversal" [press.html.txt].
- The Incident RCA card quotes "At Amex, evidence-backed RCA cut resolution time dramatically" next to "32% MTTR reduction" [agentic-capabilities__incident-rca.html.txt].
- No Amex case study is in the folder. Whether Amex is the Fortune 100 company is not stated (section 13).

### 10.3 Metric definitions used in proof points

| Metric as shown | Definition on the page | Source |
|---|---|---|
| "RCA accuracy" (general) | "output that produces mitigation steps" (82%+ in comparisons) | comparison pages |
| "RCA accuracy" (crypto) | root cause bullseye or substantially narrowed investigation scope | customer-stories__leading-global-crypto-exchange.html.txt |
| "Helpful root causes" (Nubank) | 92% of root causes were helpful (helpfulness, not accuracy) | customers.html.txt |
| "Logs identified correctly" (DO) | 73% of in-scope incidents where the right logs, metrics or PRs were found | customer-stories__digitalocean.html.txt |
| "MTTR reduction" | varies by customer: 32% (F100), 38% (DO), 40%+ projected (crypto), 70% (Cloudways), 43% average | multiple |
| "Engineering hours saved" | per year (DO 3,600; PepsiCo 6,000), per month (PepsiCo 500; crypto 2,000 via Production Support) | multiple |

### 10.4 Customer-proof strings on the product pages

- Alert Intelligence: 500K+ alerts triaged autonomously each month; $10M projected annual savings (PepsiCo) [agentic-capabilities__alert-intelligence.html.txt].
- Incident RCA: >32% MTTR reduction; >82% RCA accuracy; "ingesting 250 billion logs" (Fortune 100) [agentic-capabilities__incident-rca.html.txt].
- Self-healing: 70% MTTR reduction; 96,000 hours on track per year (Cloudways) [agentic-capabilities__self-healing.html.txt].
- Code Resilience: 21% fewer incidents across the organization (DigitalOcean) [agentic-capabilities__code-resilience.html.txt].
- Production Support: 2,000+ senior engineer hours per month (crypto exchange, projected) [agentic-capabilities__production-support.html.txt]; 92% faster production queries, 34 hours per week per team (Fortune 100) [same file].
- Home page: 700+ high-severity alerts eliminated at PepsiCo [home.html.txt].

### 10.5 Customer-quote library

- Nubank, David Velez, Founder and Global CEO: "Five weeks into our Traversal rollout..."
- Harvey, Siva Gurumurthy, CTO: "...help[s] our engineers extend an AI-native development lifecycle all the way to production as Harvey scales."
- PepsiCo, Vinod Chilakalapudi, Director of IT Operations: "...automatically triaging alerts and surfacing root causes in minutes rather than hours."
- DigitalOcean, Bratin Saha, Ex. CTO and CPO: "...root causes in under a minute."
- DigitalOcean, senior technology executive (quote on the DO page); SRE at DigitalOcean (Workers page): "Buttery smooth process..."
- Cloudways, Suhaid Zaheer, SVP and GM Managed Hosting: "With over 95% accuracy..."
- Cloudways customers: David Pisarek (WOW Digital), Blake Whittle (ClikIT), Jonathan Sokol (Mint Media).
- Fortune 100 executive: "Instead of the company's engineers responding... manually..."
- Crypto exchange, Head of SRE: BYOC and "we don't need to maintain extra context".
- PepsiCo quote on the PepsiCo story: "...What previously required coordinating 20+ engineers across time zones now happens autonomously."
- Shay Banon (Elastic, Founder and CTO) and Harrison Chase (LangChain, CEO) testimonials on the About page.

---

## 11. Competitive positioning

Sources: comparison pages named per row.

### 11.1 Shared differentiation claims (all five comparison pages)

- Causal reasoning vs correlation. "Built for causal reasoning. Not bolted onto it." [comparison__traversal-vs-datadog.html.txt]
- "Tests thousands of hypotheses in parallel across multi-hop dependencies, rules out each one with evidence" [comparison__traversal-vs-incident-io.html.txt]
- "Nothing to teach it. Nothing to maintain." "Knowledge Bank is mostly auto-discovered after each investigation" [comparison__traversal-vs-neubird, -resolve-ai, -rootly, -incident-io].
- Accuracy and speed: "82%+ accurate remediation" (comparison pages' stat bar, all five), "<5 min from alert to root cause", "85%+ MTTR reduction", "3,600 engineering hours saved a year" [all five comparison pages].
- Enterprise scope: "Purpose-built for enterprise scale" [comparison pages].

### 11.2 Per-competitor claims

| Competitor | Claim about the competitor (as made by Traversal) | Traversal's stated counter-position | Source |
|---|---|---|---|
| Datadog | Watchdog RCA is scoped to APM and four supported cause types; Bits AI is powered primarily by Datadog-native data | Traversal reasons over multi-vendor telemetry and "does not replace your observability stack"; "most enterprises" run both | comparison__traversal-vs-datadog.html.txt |
| incident.io | Incident management platform with on-call, status pages and an AI Investigations product that starts only when an incident is declared; Nexus is "a production intelligence model built from your incidents, deployments, and infrastructure" | Traversal works before, during and after incidents; Alert Workers, Incident Workers, Production Support and Code Resilience; does not replace on-call or status pages | comparison__traversal-vs-incident-io.html.txt |
| NeuBird | Queries telemetry when the investigation starts; memory grows only from conclusions engineers approve; relies on instructions and runbooks; documentation describes tools to test changes against past sessions | Traversal's PWM is continuously updated; Knowledge Bank learns on its own; works for novel failures | comparison__traversal-vs-neubird.html.txt |
| Resolve AI | Lives in markdown; skills maintained manually and "decay with every deploy if untouched"; a "reasonable entry point" only for routine incidents in small environments | Traversal's PWM is self-maintaining; Knowledge Bank auto-learns workflows | comparison__traversal-vs-resolve-ai.html.txt |
| Rootly | Rootly AI SRE is an investigation layer on an incident management platform; per Rootly's own description, it "surface[s] probable root causes with confidence scores" | Traversal targets "one evidence-backed causal diagnosis and a remediation path"; Rootly leaves a ranked shortlist | comparison__traversal-vs-rootly.html.txt |

- Each competitor page also carries the same metrics bar and customer quotes as the home page.

### 11.3 Competitor claims that are unverifiable here

- All competitor descriptions are Traversal's characterization. No competitor source is in the folder.

---

## 12. Other content (one line each)

- Videos (titles and one-line descriptions):
  - Introducing Traversal, the AI SRE for the enterprise: the Production World Model and Causal Search Engine give AI "a continuously updated understanding of your systems" [videos__introducing-traversal-the-ai-sre-for-the-enterprise.html.txt].
  - Production software keeps breaking... (fixing-production-software): causal ML, semantic reasoning and distributed agents; DigitalOcean MTTR case [videos__fixing-production-software-ai-sre.html.txt].
  - Self-Driving Production: AI for Incident Resolution (co-produced with DZone) [videos__ai-root-cause-analysis-self-driving-production.html.txt].
  - Traversal at HumanX 2026: Self-Driving Production [videos__self-driving-production-ai-wrote-your-code-ai-should-fix-it-too.html.txt].
  - Traversal Closes the Outer Loop of the SDLC (Custom, Deployment and Patch, Alert and Incident Workers) [videos__traversal-closes-the-outer-loop-of-the-sdlc-powering-reliability-end-to-end.html.txt].
  - Inside the Agent Engine: deep dive with LangChain (agent evaluation without labeled data, online vs offline retrieval, memory architectures, model selection) [videos__inside-the-agent-engine-a-deep-dive-with-traversal-and-langchain.html.txt].
  - Why Redpoint Invested in Traversal (Anish Agarwal and Sai Senthilkumar) [videos__why-redpoint-invested-in-traversal.html.txt].
  - Traversal raised a $120M Series B (also states usage 100x and ARR 9x) [videos__traversal-raised-a-120m-series-b-with-a-1b-valuation.html.txt].
  - Traversal Workers Are Now GA [videos__traversal-workers-are-now-generally-available.html.txt].
  - Introducing Traversal Workers (Jul 30, 2026 per resource hub) [videos__introducing-traversal-workers.html.txt].
  - From Invoked to Proactive (three phases of agent autonomy; Raaz Dwivedi) [videos__from-invoked-to-proactive-what-changes-when-your-incident-response-agent-goes-fully-autonomous.html.txt].
  - Knowledge Bank 2.0 [videos__introducing-knowledge-bank-tm-2-0.html.txt].
  - Self-Driving Production: AI Wrote Your Code (Anish Agarwal, Jun 12, 2026 per resource hub) [videos__self-driving-production-ai-wrote-your-code-ai-should-fix-it-too.html.txt].
- Podcast: "What Is Self-Driving Production? The Future of AI SRE Explained" with EMA's Dan Twing; example of a bank with a 50-customer login outage, 60-100 people in a war room for two hours, root cause "a slow SQL query ten hops down the stack" [podcasts__what-is-self-driving-production-the-future-of-ai-sre-explained.html.txt].
- Ebook: "The AI SRE Handbook: Operating Production Systems in the Age of AI" (Nov 3, 2026). Cites a Gartner forecast that 85% of enterprises will use an AI SRE platform by 2029, up from under 5% in 2025; includes five evaluation questions and Sev1-3 benchmark data [ebooks__the-ai-sre-handbook-operating-production-systems-in-the-age-of-ai.html.txt].
- Solution brief: "AI SRE for the Enterprise" (Apr 27, 2026). Claims "the first and only AI SRE to be validated in the Fortune 100"; covers alert triage, RCA, self-healing and code resilience [resources__solution-briefs__the-ai-sre-for-the-enterprise.html.txt].
- Resource hub list items with titles only: see section 1.6.
- Developers page: links to docs, API reference, OpenAPI spec, MCP server, streaming, llms.txt [developers.html.txt].
- "Careers": Research page "See open roles" link [research.html.txt].

---

## 13. Contradictions, inconsistencies and unclear points

These are the items the team should not copy into a spec without a check.

### 13.1 Contradictions between pages

1. **Causal Indexer ratio.** "Distill petabytes of telemetry to 1/100th the size" [why-traversal.html.txt] versus "Distills petabytes of telemetry by 1:1000 scale" [comparison__traversal-vs-datadog.html.txt and the other four comparison pages] versus "distills telemetry by 1000x" [customer-stories__leading-global-crypto-exchange.html.txt]. 1/100th and 1:1000 are different by a factor of ten.
2. **Read-only claim vs write actions.** "Read-only access, always" [security.html.txt] and "Read-only where it can be, and it never touches your alerting, paging, or routing on its own" [workers.html.txt] versus the self-healing flow that creates branches, opens and merges PRs, rolls back deploys and blocks IP addresses [agentic-capabilities__self-healing.html.txt, customer-stories__cloudways.html.txt]. The Alert Worker threshold change is applied after a human approves it [agentic-capabilities__alert-intelligence.html.txt]. "Read-only by default" [home.html.txt] is the only phrasing that allows exceptions. The folder does not say which write actions exist by default.
3. **MTTR reduction headline.** The Incident RCA page and three comparison pages state ">85%" or "85%+" MTTR reduction [agentic-capabilities__incident-rca.html.txt, comparison pages]. The Customers page gives 43% as the average. The Incident RCA customer proof says ">32%". Per-customer results are 32%, 38%, 40%+ (projected), and 70%.
4. **RCA accuracy definitions.** The comparison pages define "82%+ accurate" as "output that produces mitigation steps". The crypto story defines its 75% as bullseye or substantially narrowed scope. The Fortune 100 story gives 82% "RCA accuracy across in-scope applications" with no definition. The Incident RCA page writes "82% accurate remediation" in its stat bar and "Root cause analysis accuracy" in its proof. The Nubank figure is "helpful root causes", not accuracy.
5. **DigitalOcean MTTR.** The DO case study gives 38% [customer-stories__digitalocean.html.txt], as do the home page and customers page. The DO video description says "cut MTTR 38%" but its body says "reduced mean time to resolution by 40%" [videos__fixing-production-software-ai-sre.html.txt].
6. **Harvey vs PepsiCo metrics on the home page.** The home page shows "80% RCA accuracy" and "6,000 engineering hours" beside the Harvey quote, and PepsiCo's own story and the customers page use the same numbers for PepsiCo. The Harvey metric pairing is unclear in the scrape. The Harvey page is not in the folder.
7. **500 hours used twice for PepsiCo.** The PepsiCo story attributes "over 500 engineering hours saved per month" to alert triage and also to Agentic RCA "an average of 500 engineering hours saved monthly" [customer-stories__pepsico.html.txt]. This may be double counting.
8. **Cloudways ownership.** The case study headline says "Powered by Traversal", but the body says Copilot is "powered by DigitalOcean's proprietary Gradient AI platform" [customer-stories__cloudways.html.txt]. The relationship is not explained.
9. **Amex vs Fortune 100.** The Incident RCA card says "At Amex, evidence-backed RCA cut resolution time dramatically" next to "32% MTTR reduction". The Fortune 100 story gives 32% MTTR and 82% RCA accuracy with an unnamed customer. The solution brief says Traversal is in production "at American Express, Pepsi, DigitalOcean". The folder does not confirm that Amex is the Fortune 100 company.
10. **Production Support metric.** "92% faster production queries, 34 hours per week per team" is attributed to a Fortune 100 financial services company [agentic-capabilities__production-support.html.txt]. The Fortune 100 story does not contain this figure.
11. **Traversal-bench latency vs headline latency.** The headline is "<5 min" to root cause [home.html.txt, comparison pages]. The internal benchmark reports "9.5 min" median per incident for Traversal (Jul 2026) [research.html.txt]. The benchmark may measure a different scope; the folder does not say.
12. **"2-3x faster" vs the chart.** The research stat says "2-3x faster investigations than the top two direct-access baselines". The chart shows 2.1x and 3.5x [research.html.txt].
13. **Node-type count.** "30 node types" [home.html.txt] versus 31 node types listed in the same mockup.
14. **Integration filter counts.** The filter says Productivity 9, Custom Integrations 1, Available via MCP 1, Coming Soon 1, while the cards list 8 Productivity items and 14 MCP-listed items, with 3 "Coming soon" items. The count of "All" is 32 [platform__integrations.html.txt].
15. **Mockup inconsistency.** The PR-check mockup says "Estimated impact: 0 pods affected, ~0 req/min" but lists checkout-api, subscription-billing and refund-service among "Affected services" [home.html.txt].
16. **PR #2092 reused.** PR #2092 is a timeout change in the PR-check mockup and a Production TimescaleDB deletion in the home page incident mockup [home.html.txt].
17. **Incident ID formats.** "INC004821" [platform__knowledge-bank.html.txt], "INC-4821" [platform__automations.html.txt, platform__knowledge-bank.html.txt], "INC 2290" [surfaces__web.html.txt]. Format is not standard across mockups.
18. **Self-healing time claim.** "Resolved in under 5 minutes" for Cloudways: the timeline runs from 2:08 PM to 2:13 PM, which is exactly five minutes; the story header says "end to end, in under 5 minutes" [customer-stories__cloudways.html.txt].
19. **DigitalOcean "nine systems".** The DO story says "nine distinct systems" and then lists seven [customer-stories__digitalocean.html.txt].
20. **Video date labels.** Resource hub lists "Self-Driving Production: AI Wrote Your Code. AI Can Fix It Too." on Jun 12, 2026 and "Traversal at HumanX 2026" on May 6, 2026. The page at the URL `videos__self-driving-production-ai-wrote-your-code-ai-should-fix-it-too` is headed "Traversal at HumanX 2026" [resources.html.txt, videos__self-driving-production-ai-wrote-your-code-ai-should-fix-it-too.html.txt].
21. **Traversal Workers, GA date vs launch video.** Launch video dated Jul 30, 2026 "Introducing Traversal Workers" [resources.html.txt] and GA video dated Sep 2, 2026 [same].
22. **Accuracy phrasing on Alert Intelligence and RCA.** "Accuracy" is used for both alert triage and RCA on different pages without definitions for alerts.
23. **Team size.** Careers blurb on the research page says a "broader team of accomplished PhD researchers" without numbers.

### 13.2 Unclear points in scraped layout

- Research page, ORCA-bench charts: model names and values are interleaved. In the accuracy chart the value pairs appear before the name; in the "implausible" and "accuracy drop" charts the name appears before the value. The table in section 9.4 maps pairs to names by the first pattern, which is not confirmed.
- Home page customer grid: quotes and metric blocks are interleaved. Pairing of metrics to customers is inferred from the customer pages (PepsiCo, DigitalOcean, Cloudways) and is not confirmed for Harvey.
- Integrations page: F5 appears as "Available via MCP" with a "Coming Soon" label next to it. Its status is unclear.
- Integrations page: "Productivity" appears after ServiceNow as a stray label; the item count may be off by one.
- "Customer proof" card on the Alert Intelligence page: the $10M figure is described as "projected annual savings from this capability alone".

### 13.3 Unsourced statements

- Problem statistics: $600B, 41% and 50% on the Why page are not attributed [why-traversal.html.txt].
- "Battle-tested" metrics (5000+ microservices, >1PB logs per day, 140 million customers) are not attributed to customers by name.
- Awards list has no criteria.
- The ebook's Gartner forecast is attributed to Gartner but the source document is not in the folder [ebooks__the-ai-sre-handbook-operating-production-systems-in-the-age-of-ai.html.txt].

---

## 14. Gaps: what the folder does not contain

- Pricing: no prices, tiers, unit definitions, minimums or trial terms [get-pricing.html.txt].
- Roles and permissions: no role model, approval roles beyond "an approver" in the alert example, no statement of who can approve fixes. Any non-bot user can click approve is not stated for Traversal.
- API: only `GET /v1/sessions` is shown. No request or response schemas, pagination, error codes, webhook events, rate limits or versions.
- MCP: three tool names are shown in the transcripts (`investigate`, `get_findings`, `recommend`). Their full parameter list, auth flow and server-card contents are not in the folder.
- Integrations: no per-integration scopes, required permissions, setup steps, query types, or rate limits. Only the general "configured by you" statement.
- Deployment: no version requirements, sizing, network requirements, supported regions or cloud providers, or install steps for BYOC or on-prem beyond the statements above.
- Security: no trust-center contents, no encryption-at-rest or in-transit algorithms, no retention periods, no data-training policy, no SSO or MFA statements.
- Limits: no concurrency limit, session limit, or investigation timeout beyond the timing examples.
- Troubleshooting, FAQs beyond the home page FAQ, release notes, roadmap, known limitations and "coming soon" beyond the integrations list.
- Workers: no setup steps, no channel-selection rules, no list of permission scopes for the Slack or Teams app.
- Knowledge Bank: no export or deletion steps, no size limits, no description of how a wiki comment becomes an edit beyond the one example.
- Analytics: no retention period, no role restriction on who can see usage.
- Sample data in mockups (customer names, incident IDs, PR numbers, host names) are illustrative. They should not be used as facts about real customers unless a case study says so.
