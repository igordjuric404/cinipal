# Resolve AI blog, part 1 (group SR2-1): product research

Product: Resolve AI (the posts also write "ResolveAI"). Input: 26 blog-post files plus the blog index page, all read in full from `/tmp/cinipal-research/groups/SR2-1`. Dates are as printed on each page. Vendor and customer figures are marked "(vendor claim)". Nothing here comes from outside the folder. Where a fact is only implied, the text says so.

Source file names in brackets are the exact file names in the folder, with the `.html.txt` suffix.

## Coverage notes

- The folder holds 27 files: 26 posts and the blog index [blog.html.txt].
- The index lists 59 articles and shows 14. Titles in the index that are not in this folder, so not read here: "6 reasons DIY agents fail at investigating alerts and incidents" (July 14, 2026, ebook), "GitHub Universe 2026 Recap" (Nov 2, 2026), "What engineering leaders are learning at the AI frontier" (Oct 6, 2026), "Your human-in-the-loop is exhausted" (Sep 15, 2026), "Resolve AI Extends Production Context to Coding Agents" (Sep 1, 2026), "Why Resolve AI: Token Efficiency at Scale" (July 29, 2026), "AI Tripled Our Code Velocity. Here's What It Did to On-Call." (June 18, 2026, customer post) [blog.html.txt].
- The index describes an article "Agents on the critical path is the only viable way forward..." (Nov 18, 2026) as the source of the claim that SRE-1 is "our first model" and "dominates the Pareto frontier of accuracy against cost on root cause analysis". That article's body is not in this folder; the claim is recorded here only as the index describes it [blog.html.txt].
- Several "Keep reading" lists link to posts not in this folder. Only titles were read for those.
- Posts that name a result but give no number: the DataStax quote in the AWS Marketplace post says "engineering teams at customers like DataStax ... Blueground, Uni and Tubi are already reporting:" and then gives no figures [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt].

## Post index (chronological)

Depth: **Deep** = full detail below. **Medium** = key facts listed. **Line** = one-line entry only.

| Date | Post (file) | Type | Depth |
|---|---|---|---|
| Jan 20, 2025 | Efficiency On-Call at Meta [blog__efficiency-on-call-at-meta.html.txt] | Industry, not Resolve | Line |
| Feb 7, 2025 | The Top 5 Benefits of Agentic AI in On-call Engineering [blog__Top-5-Benefits.html.txt] | Technology | Medium |
| Feb 21, 2025 | An Engineer's perspective on: Why I joined Resolve AI [blog__connor.html.txt] | Company | Line |
| Mar 19, 2025 | How Blueground is Transforming Software Operations with Resolve AI [blog__case-study-blueground.html.txt] | Customer | Deep |
| May 22, 2025 | How can we use Agentic AI to solve the hard problems in software engineering? [blog__agentic-ai-to-solve-software-engineering-problems.html.txt] | Technology | Medium |
| May 28, 2025 | An engineer's journey from the frontlines of o11y to the forefront with Agentic AI [blog__first-two-weeks.html.txt] | Company | Line |
| Jun 13, 2025 | Beyond the Build: Accelerating Engineering Velocity with Agentic AI [blog__Beyond-the-Build-Accelerating-Engineering-Velocity-with-Agentic-AI.html.txt] | Company / event | Medium |
| Jul 16, 2025 | Resolve AI is now available on AWS Marketplace [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt] | Launch | Deep |
| Aug 13, 2025 | You Can Try to Build an AI SRE. But Should You? [blog__Build-vs-Buy-You-Can-Try-to-Build-an-AI-SRE-But-Should-You.html.txt] | Technology | Medium |
| Sep 24, 2025 | When Resolve AI traced an app error through k8s to a hardware problem in just 3 minutes [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt] | Product example | Deep |
| Nov 26, 2025 | Announcing Atlassian MCP support for Resolve AI [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt] | Integration launch | Deep |
| Dec 13, 2025 | Resolve AI at AWS re:Invent 2025: The Dawn of AI for Prod [blog__aws-reInvent-2025-recap.html.txt] | Event recap | Deep |
| Jan 27, 2026 | 5 insights on AI from Davos [blog__5-insights-on-AI-from-Davos.html.txt] | Thought leadership | Line |
| Feb 5, 2026 | Our early impressions of Claude Opus 4.6 [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt] | Model evaluation | Deep |
| Feb 11, 2026 | Inside Resolve AI's $125M Series A [blog__Series-A-Roundtable.html.txt] | Company | Medium |
| Feb 17, 2026 | Claude Sonnet 4.6: Testing adaptive thinking on AI agents for prod [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt] | Model evaluation | Deep |
| May 21, 2026 | Agents that run your software [blog__agents-to-run-and-fix-your-software.html.txt] | Product launch | Deep |
| Jun 16, 2026 | Bag More 9s at AWS Summit [blog__aws-summit-nyc-2026-recap.html.txt] | Event / pricing | Medium |
| Jun 23, 2026 | Run your daily engineering tasks in prod with agents [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt] | Product feature | Deep |
| Jun 26, 2026 | The Failures That Led to 2x Agent Accuracy Improvement [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt] | Architecture / evals | Deep |
| Jul 1, 2026 | 6 Pillars of an Agentic Harness needed to run and fix software [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt] | Architecture | Deep |
| Jul 2, 2026 | How to delegate your on-call workload to AI agents [blog__delegate-oncall-workload-to-agents.html.txt] | Product how-to | Deep |
| Nov 29, 2026 | Run ResolveAI inside Amazon CloudWatch Omni [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] | Integration launch | Deep |
| Dec 7, 2026 | AWS re:Invent 2026 Recap [blog__aws-reinvent-2026-recap.html.txt] | Event recap | Deep |
| Dec 14, 2026 | Building agents you can trust to act in production [blog__building-agents-you-can-trust-to-act-in-production.html.txt] | Product launch (Actions) | Deep |
| (no date) | Blog index [blog.html.txt] | Index | See coverage notes |

---

## Posts, in date order

## Efficiency On-Call at Meta
- Date: January 20, 2025 [blog__efficiency-on-call-at-meta.html.txt]
- Summary: Article by a Meta engineer on "efficiency on-call" role (capacity regressions, quotas at 95% SEV4 and 100% SEV3, the Instagram notifications incident). It is about Meta, not Resolve AI.
- Product relevance: only the closing paragraph says agentic AI could triage efficiency on-call (anomaly detection, ranked root causes). No Resolve product facts.

## The Top 5 Benefits of Agentic AI in On-call Engineering
- Date: February 7, 2025 [blog__Top-5-Benefits.html.txt]
- Summary: Five benefits of agentic AI on-call (alert fatigue, dynamic knowledge, consistent investigations, evidence in Slack, proactive resolution).
- Product facts:
  - Agents investigate an alert, "dynamically generate and execute real-time runbooks" over metrics, dashboards, code changes, deployments and logs; "in under a minute" identifies a likely root cause (vendor claim) [blog__Top-5-Benefits.html.txt].
  - Integrates with Slack and documents each action and its evidence in real time [blog__Top-5-Benefits.html.txt].
  - Multi-agent: each agent has a function (root cause analysis, resolution, observability data understanding) [blog__Top-5-Benefits.html.txt].
  - Proactive resolution is described as a goal ("can then either automatically resolve the issue or provide actionable recommendations"); the post does not say which actions were live in Feb 2025 [blog__Top-5-Benefits.html.txt].

## How Blueground is Transforming Software Operations with Resolve AI
- Date: March 19, 2025 [blog__case-study-blueground.html.txt]
- Summary: Customer case study. Blueground (proptech; over 15,000 properties in 46 cities; 5,000+ property partners) uses Resolve for alerts, RCA and on-call relief.
- Product facts:
  - Stack integration: AWS and Kubernetes, with Datadog and Slack. Resolve analyzes incidents "automatically within minutes" and posts insights to Slack channels [blog__case-study-blueground.html.txt].
  - Pre-Resolve pain: fragmented data sources, manual log digging during on-call, off-hours pages [blog__case-study-blueground.html.txt].
  - Resolve "can reason about novel tasks and incidents by generating dynamic runbooks"; the post says this reduced the need for senior DevOps on-call [blog__case-study-blueground.html.txt].
  - Customer-reported saving: 10-15 minutes per alert on average, more outside business hours (customer quote; not a measured Resolve figure) [blog__case-study-blueground.html.txt].
  - Blueground CTO lesson: good telemetry (metrics, properly configured dashboards) is required for good Resolve results [blog__case-study-blueground.html.txt].
  - Customer architecture cited, not Resolve features: multi-region replication, edge databases, 100ms response for over 1,000 daily queries [blog__case-study-blueground.html.txt].
  - Future plan stated: deeper integration into mission-critical systems and newer teams [blog__case-study-blueground.html.txt].
- Later state (Dec 2026): Blueground handles bot traffic end to end with Resolve. It monitors traffic daily, investigates the networks, and pushes a Terraform change that puts a Cloudflare managed challenge in front of them (customer quote) [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

## How can we use Agentic AI to solve the hard problems in software engineering?
- Date: May 22, 2025 [blog__agentic-ai-to-solve-software-engineering-problems.html.txt]
- Summary: Positioning piece. "Passive AI" (chat) versus "agentic AI" that picks up an issue from a signal and investigates on its own.
- Product facts:
  - Agentic AI "builds a deep understanding" of systems, "when paired with approaches like a knowledge graph" [blog__agentic-ai-to-solve-software-engineering-problems.html.txt].
  - Each investigation, feedback or change is a signal that improves the system's understanding [blog__agentic-ai-to-solve-software-engineering-problems.html.txt].
  - Company description in 2025: "agentic AI company for software engineering founded by the co-creators of OpenTelemetry" [blog__agentic-ai-to-solve-software-engineering-problems.html.txt].

## An engineer's journey from the frontlines of o11y to the forefront with Agentic AI
- Date: May 28, 2025 [blog__first-two-weeks.html.txt]
- Summary: Interview with a new hire about joining. No product facts beyond the claim that Resolve "dogfoods" its own product during incidents and runs a single-command local system start [blog__first-two-weeks.html.txt].

## Beyond the Build: Accelerating Engineering Velocity with Agentic AI
- Date: June 13, 2025 [blog__Beyond-the-Build-Accelerating-Engineering-Velocity-with-Agentic-AI.html.txt]
- Summary: Recap of a Resolve event with leaders from Salesforce, DoorDash, Replit, DataStax.
- Product and customer facts:
  - DataStax (customer, scale stated by the customer): over 50 regions on three clouds, thousands of servers, hundreds of microservices, 3-5 million requests per second [blog__Beyond-the-Build-Accelerating-Engineering-Velocity-with-Agentic-AI.html.txt].
  - DataStax integrated Resolve ("your always on AI SRE") with incident.io, which embedded agentic AI into its incident workflow; the post cites improvements in MTTD and MTTR without figures [blog__Beyond-the-Build-Accelerating-Engineering-Velocity-with-Agentic-AI.html.txt].
  - DoorDash (quoted in the post): teams should buy rather than build operational tooling [blog__Beyond-the-Build-Accelerating-Engineering-Velocity-with-Agentic-AI.html.txt].

## Resolve AI is now available on AWS Marketplace
- Date: July 16, 2025 [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt]
- Summary: Launch of the agentic AI SRE in the AWS Marketplace "AI Agents and Tools" category. Describes the "cognitive blueprint".
- Launch facts:
  - Buyers discover, procure and deploy with an existing AWS account; the post says this removes procurement friction [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt].
  - Announced at the AWS Summit in New York [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt].
- "Cognitive blueprint" (three capability claims):
  - Understands production systems: a "living, real-time knowledge graph" covering containerized environments on Kubernetes and Amazon EKS. It integrates source code, infrastructure resources, deployment configuration, telemetry streams and change history. It also captures tribal knowledge [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt].
  - Reasons like a seasoned engineer: builds a troubleshooting plan from live telemetry and symptoms, executes targeted actions across the toolchain, and gathers evidence at each step. It works from an alert or a Slack chat, "with local language support" [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt].
  - Learns with every interaction: explicit feedback, behavioral signals and corrections; the learning "propagates across your team's entire operational environment" [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt].
- Customers named: DataStax (an IBM company; quote from its Head of Engineering), Blueground, Uni, Tubi. Results are not given in the text [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt].

## You Can Try to Build an AI SRE. But Should You?
- Date: August 13, 2025 [blog__Build-vs-Buy-You-Can-Try-to-Build-an-AI-SRE-But-Should-You.html.txt]
- Summary: Build-vs-buy argument. Names three typical in-house patterns and lists what a production multi-agent system needs.
- Product-relevant content:
  - In-house patterns named: incident RAG bots; single-model MCP setups; hybrid retrieval-plus-orchestration [blog__Build-vs-Buy-You-Can-Try-to-Build-an-AI-SRE-But-Should-You.html.txt].
  - Four capabilities a multi-agent system must coordinate: Knowledge (infra, telemetry, observability, code, docs), Reasoning (plans, tests hypotheses, root cause with evidence and explanation), Action (fetch evidence, propose or execute changes such as GitHub PRs or service config changes), Learning (memories from interactions, decisions, outcomes, feedback) [blog__Build-vs-Buy-You-Can-Try-to-Build-an-AI-SRE-But-Should-You.html.txt].
  - Three foundation areas: Foundation layer (knowledge grounding over docs, telemetry, dependencies, runbooks; agent CI/CD with regression tests, golden datasets, episodic evaluation); Intelligence layer (post-training loops, memory modules, multi-agent routing, fallback policies for degraded context); Trust and safety layer (surface uncertainty, missing data, unexplainable steps; ongoing supervision) [blog__Build-vs-Buy-You-Can-Try-to-Build-an-AI-SRE-But-Should-You.html.txt].
  - Use-case examples (illustrative): explains a latency regression traced to a misconfigured rate limit; a deployment failure traced to a Dockerfile change through logs and build metadata [blog__Build-vs-Buy-You-Can-Try-to-Build-an-AI-SRE-But-Should-You.html.txt].
  - Market figures cited (external sources, not Resolve data): MLQ 2025 (5% of custom enterprise AI tools reach production, and in another place 95% fail to reach production, the same finding); Gartner (40% of agentic AI initiatives abandoned or re-architected by 2027); on-call engineers take 6-9 months to become productive [blog__Build-vs-Buy-You-Can-Try-to-Build-an-AI-SRE-But-Should-You.html.txt].

## How Resolve AI traced an app error through k8s to a hardware problem in 3 minutes
- Date: September 24, 2025 [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt]
- Summary: Worked example from a customer onboarding. A service timeout is traced through application, service, pods, Linux nodes, a UCS blade and a NetApp storage array to a firmware and memory problem.
- Product facts:
  - Manual path in the post: about 4 teams, several tools, hours. Resolve path: "3 minutes, 1 engineer and an expert for approval" [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt].
  - Resolve maps: application to service to pods to UCS blade to storage cluster, and lists dependencies (12 pods across 6 namespaces; 18 chassis and 22 blades; specific blade chassis-7/blade-7; NetApp cluster correlation) [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt].
  - Root cause in the example: memory errors on UCS Chassis 7 / Blade 7 causing storage I/O delay, plus an outdated array firmware missing an I/O latency patch [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt].
  - Fix recommendations given: migrate workloads, replace memory modules; apply the storage firmware patch [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt].
  - Use cases named: automatic investigation before the on-call is paged; blast radius before maintenance (example output: "30+ server nodes, services (100+ instances), Bridge applications (90+ instances)" for a storage upgrade) [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt].
  - Can generate kubectl commands and "procedures that work with your specific setup" [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt].
  - Tools named as the customer's own team tools (not stated as Resolve integrations here): Datadog, Rancher, UCS Manager, NetApp System Manager, ServiceNow [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt].
  - The post says the knowledge graph connects "applications to services, services to pods, pods to nodes, nodes to hardware, and hardware to storage arrays" [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt].

## Announcing Atlassian MCP support for Resolve AI
- Date: November 26, 2025 [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt]
- Summary: Resolve connects to Atlassian through MCP (Jira and Confluence) and uses those docs together with its code, infrastructure and telemetry context.
- Integration facts:
  - Supported: Model Context Protocol for Atlassian, Jira and Confluence [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt].
  - Stated difference from a generic MCP client: Resolve "already understands your code, infrastructure, and telemetry", so it knows when a runbook applies to an alert or which ADR explains a code pattern [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt].
  - Workflow 1, incident resolution: Resolve fetches the matching PostgreSQL runbook from Confluence (memory thresholds 85% warning, 95% critical) and follows it while gathering metrics, logs and code evidence [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt].
  - Workflow 2, brownfield build help: answers from Confluence design docs, ADRs and closed Jira tickets (one example cites a "Payment Resilience Strategy" doc and a Jira ticket on retry behaviour) [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt].
  - Workflow 3, cost: links a namespace to a closed Jira ticket and proposes deletion, asking "Shall I proceed?" [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt].
  - All three examples are illustrative scenarios written by the vendor, not measured customer results [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt].
  - Named customers: Coinbase, ZScaler, Gametime [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt].

## Resolve AI at AWS re:Invent 2025: The Dawn of AI for Prod
- Date: December 13, 2025 [blog__aws-reInvent-2025-recap.html.txt]
- Summary: Event recap with two technical sessions. Covers the architecture (knowledge graph, central planner, parallel specialist agents), a live Postgres deadlock demo, and customer results.
- Architecture facts:
  - Integrates with AWS, Kubernetes, Datadog, Grafana, Git, ticketing systems and wikis. It builds a "continuously updated knowledge graph" of services, data flows, infrastructure and how failures and changes propagate [blog__aws-reInvent-2025-recap.html.txt].
  - Specialist agents work in parallel under a central planner: metrics agents (dashboards), log agents (iterate on queries), infra agents (topology and capacity), code agents (diffs and blame), knowledge agents (runbooks, past incidents, human interactions) [blog__aws-reInvent-2025-recap.html.txt].
  - The planner decides the next step "based on evidence, not hard-coded playbooks" [blog__aws-reInvent-2025-recap.html.txt].
  - Cross-check use: impact checks before shipping or changing a setting (blast radius, capacity headroom, historical behaviour) [blog__aws-reInvent-2025-recap.html.txt].
  - Demo (Resolve's own production): a Postgres deadlock traced to a batch update path with non-deterministic lock ordering in code; the RCA was ready before the on-call acknowledged the alert (claim) [blog__aws-reInvent-2025-recap.html.txt].
  - Learning: Resolve learns which dashboards get used, how queries are refined, and feedback when humans confirm or correct findings [blog__aws-reInvent-2025-recap.html.txt].
  - Engineering lessons stated: tool use is hard (each tool has its own query language); starting narrow beats large context windows; evals must run on the customer's own incidents; least privilege and no exfiltration [blog__aws-reInvent-2025-recap.html.txt].
- Customer facts (vendor claims):
  - Zscaler: about 150,000 alerts and about 120 incidents a month; incidents often pull 30+ engineers onto a bridge. Goals: cut mid-severity time-to-resolve from about 1 hour to about 15 minutes, cut pages by at least 30%. Now using Resolve in production for autonomous alert investigation and on-demand debugging [blog__aws-reInvent-2025-recap.html.txt].
  - Coinbase (more than 120 million users, thousands of services): trained on past incidents with Kubernetes and Datadog data; Resolve was "the only solution that exceeded its strict baseline accuracy requirement" for root cause; when confidence was low the blocker was missing data. Sidecar out-of-memory cascade found in about 12 minutes, 73% faster time to root cause than their traditional method [blog__aws-reInvent-2025-recap.html.txt].
- Offer: free preview of the self-service product with a ready-to-use sandbox and the ability to connect your own tools [blog__aws-reInvent-2025-recap.html.txt].

## 5 insights on AI from Davos
- Date: January 27, 2026 [blog__5-insights-on-AI-from-Davos.html.txt]
- Summary: CEO essay on the post-code bottleneck (who operates code), CIO role, agent-friendly systems of record, build versus buy, and AI spend moving to revenue.
- Product-relevant position: "Operating that code is" the constraint; agents must be built for operating production (understanding, reasoning, action under high stakes) [blog__5-insights-on-AI-from-Davos.html.txt]. Context quality, not raw API access, is the moat for systems of record [blog__5-insights-on-AI-from-Davos.html.txt].

## Our early impressions of Claude Opus 4.6
- Date: February 5, 2026 [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt]
- Summary: Evaluation of Anthropic's Opus 4.6 on Resolve's hardest production investigations.
- Model facts:
  - Drop-in replacement for Opus 4.5 gave a 5-10% lift across all Resolve benchmarks (vendor claim) [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt].
  - Async tools and subagents: "systematically executed and tracked parallel work" and kept dependencies; it "knows what it delegated, why" and synthesizes results [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt].
  - Thoroughness cost: about 40% longer task completion as a drop-in, so prompts had to be retuned to meet latency targets [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt].
  - Long context: outputs stayed aligned with prompt and tool specs even when those details were 200k+ tokens back. Resolve calls the weakness "recency bias" [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt].
  - Open research directions: async subagent orchestration with nudging and early stopping; human-agent collaboration (asking for clarification, e.g. when outdated runbooks mislead); adaptive thinking calibration [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt].

## Inside Resolve AI's $125M Series A with Lightspeed & Greylock
- Date: February 11, 2026 [blog__Series-A-Roundtable.html.txt]
- Summary: Company funding conversation between the CEO and partners from Lightspeed and Greylock. Describes a $125M Series A at a $1B valuation (the post does not say who led the round).
- Company facts: "full-stack company with proprietary models to solve problems that frontier models can't handle out of the box" [blog__Series-A-Roundtable.html.txt]. Named customers: Coinbase, DoorDash, Salesforce, MongoDB [blog__Series-A-Roundtable.html.txt].

## Claude Sonnet 4.6: Testing adaptive thinking on AI agents for prod
- Date: February 17, 2026 [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt]
- Summary: Sonnet 4.6 with adaptive thinking and the effort parameter, benchmarked on curated production incidents.
- Benchmark method: a curated set of real production incidents (subtle misconfigurations to cascading failures), scored on root cause accuracy and investigation completeness [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
- Results (vendor claims, investigation eval suite):
  - Sonnet 4.6 at medium effort with adaptive thinking came "surprisingly close" to Opus 4.6 on the hardest investigations at a fraction of the cost [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
  - About 10% better than Opus 4.5 with thinking disabled; about 20% better with high thinking [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
  - Latency: without thinking, about 20% slower than Opus 4.5 and 3-4 more tool calls per investigation on average; with high thinking, about 40% slower and about 5 more tool calls [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
- Settings guidance Resolve gives (its own practice):
  - Set max output tokens high, at least 16k, because thinking and output share the budget; Resolve defaults to 32k and lowers it for simpler subagent tasks [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
  - Set `effort` explicitly. Sonnet 4.6 defaults to high effort. Start at medium [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
  - Adaptive thinking: the model decides how much to reason. Light on early evidence gathering; heavier when correlating timestamps, checking hypotheses and reasoning about causal chains between services [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
  - Write precise tool names and parameter descriptions; the 4.6 models choose tools by their descriptions [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
  - Avoid "be thorough" or "think carefully" prompts on 4.6; they cause overthinking loops [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
  - Previous generation (Sonnet 4.5, Opus 4.5) had binary extended thinking: off, or on with a fixed budget [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].

## Agents that run your software
- Date: May 21, 2026 [blog__agents-to-run-and-fix-your-software.html.txt]
- Summary: Major launch. Background agents, a new agent architecture (2x investigation quality), governed actions, and new surfaces (UI, terminal). Resolve is positioned as the platform where teams "run and fix production software with AI agents".

### Delegate on-call to agents
- On-call agent participates in every rotation. Triage mode (early access) runs an initial assessment on every alert as it fires. Outputs: silence the alert, execute a predefined action, route to the right team, or keep investigating [blog__agents-to-run-and-fix-your-software.html.txt].
- Engineers see this work in Slack, MS Teams and their existing tools [blog__agents-to-run-and-fix-your-software.html.txt].
- Customer scale (Zscaler): more than 150,000 alerts a month [blog__agents-to-run-and-fix-your-software.html.txt].

### Co-work with agents to resolve incidents
- Incidents agent: a team of domain-specialized agents pursues several hypotheses from different starting points and converges on root cause through evidence [blog__agents-to-run-and-fix-your-software.html.txt].
- Accuracy claim: more than 2x root cause quality versus the prior model in internal evaluations; the post links that prior model to DoorDash cutting time to root cause by up to 87% (vendor claim) [blog__agents-to-run-and-fix-your-software.html.txt].
- Resolve AI Workbench: a shared investigation surface. Engineers can trace which hypotheses agents pursue and the evidence behind each finding; run their own investigation in parallel, alone or with a team; steer agents with new evidence. Evidence is embedded in the report; users can pull and edit source queries and run actions from Workbench [blog__agents-to-run-and-fix-your-software.html.txt].

### Run operational tasks with always-on background agents
- Background agents run on a schedule, on event triggers such as deployments or alerts, or on demand [blog__agents-to-run-and-fix-your-software.html.txt].
- Chat experience: spin up a background agent the same way as any agent, then follow up in the same conversation to debug or run ad hoc workflows [blog__agents-to-run-and-fix-your-software.html.txt].
- Users start the day with a prioritized list of already-investigated findings and recommended next steps; execution happens in the background and the user reviews, debugs or approves [blog__agents-to-run-and-fix-your-software.html.txt].

### Bring Resolve AI capabilities to your agents
- Surfaces: MCP server, public API, and composable Skills. Resolve agents also consume the customer's internal skills and knowledge [blog__agents-to-run-and-fix-your-software.html.txt].

### Platform powering the agents (five layers)
- Models: managed frontier models plus domain-specialized models post-trained on production data; the best model is chosen per task; continuous evals; orchestration changes with each frontier release [blog__agents-to-run-and-fix-your-software.html.txt].
- Context: a queryable graph of services, dependencies, deploys and team knowledge, updated continuously. Engineer corrections become reusable skills [blog__agents-to-run-and-fix-your-software.html.txt].
- Governed actions: silence alerts, revert commits, open PRs, run GitHub workflows, within guardrails the user defines [blog__agents-to-run-and-fix-your-software.html.txt].
- Integrations: "60+ pre-built integrations" across code, infrastructure, observability, incident management and CI/CD [blog__agents-to-run-and-fix-your-software.html.txt].
- Security: users define what runs autonomously and what needs approval; permissions "scoped across org, team, and individual levels"; the post says "SOC 2, GDPR, and HIPAA aligned" [blog__agents-to-run-and-fix-your-software.html.txt].

### Customers quoted (May 2026)
- DoorDash Ads platform (Engineering Manager, Alex Danilychev Jr) [blog__agents-to-run-and-fix-your-software.html.txt].
- Gametime uses background agents for proactive operational work (Principal Software Engineer quote) [blog__agents-to-run-and-fix-your-software.html.txt].
- Zscaler builds its own investigation agents on top of Resolve; the customer wrote the classifier, error-code mapping and probe logic, and Resolve runs the investigation [blog__agents-to-run-and-fix-your-software.html.txt].

### Access
- "Available today. Request a demo at resolve.ai or contact your account team" [blog__agents-to-run-and-fix-your-software.html.txt].

## Bag More 9s at AWS Summit
- Date: June 16, 2026 [blog__aws-summit-nyc-2026-recap.html.txt]
- Summary: Event recap. Attendee questions moved to "how can agents run your software", guardrails, and pricing.
- Product facts:
  - Harness described as: model selection per step, a context graph of how production works, actions inside defined guardrails, a learning system, and evals [blog__aws-summit-nyc-2026-recap.html.txt].
  - Exposed as an MCP server, an API and Skills. Example: Claude Code can query Resolve for the root cause and a suggested fix for a slow service [blog__aws-summit-nyc-2026-recap.html.txt].
  - Pricing: "We price on credits, not tokens." Credits are tied to completed work; token billing is described as unpredictable [blog__aws-summit-nyc-2026-recap.html.txt]. No credit price or unit definition is given.

## Run your daily engineering tasks in prod with agents
- Date: June 23, 2026 [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt]
- Summary: Design post for background agents: what they are, how they run, and where production context cost shows up.

### What a background agent is (three properties)
- When it runs: a predefined schedule, a trigger, or a direct message (Slack or Teams DM). The agent records why it woke and runs the matching task list [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- How it works: each agent has defined tasks, skills and integrations. Tasks are durable (one-off or scheduled) and persist across restarts. Skills encode how to use a capability (query a datastore, read a trace, correlate a deploy with a latency spike); users can bring their own skills from a Git repository. Integrations are connected with permissions scoped per agent [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- How it stays alive: runs in the cloud in a sandboxed filesystem that persists across restarts. Tasks, memory and intermediate files persist when idle; the agent goes to standby and resumes [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].

### Use cases the post names
- Deployment monitoring: wakes on a deploy event, reads the changeset, builds a health plan, runs checks at 5 and 15 minutes after deploy, posts findings to the channel [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Scheduled health and anomaly checks against baselines and the right datastore [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Operational reports and handoffs (morning digest, on-call handoff) [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- First responder in an engineering Slack or Teams channel: answers what it can, stays silent when it cannot, escalates to a named person [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].

### Creation and tuning
- Created by conversation: the agent asks follow-up questions, confirms the post channel and schedule, then creates the task. The same flow works in the web UI and in Slack [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Tuning works the same way: corrections, false-positive pushback and threshold changes apply on the next run. Users can see the full prompt the agent runs with and all its work per task [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].

### Internal uses (Resolve's own)
- Deployment monitoring on every push (5 and 15 minute checks); daily team summaries (alert volume, open action items); an issue-tracker agent that correlates bug reports with tickets, makes an initial severity call and attaches the Slack thread; PR watchers that DM the engineer when a PR reaches production [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].

### Roadmap stated
- More background-agent tasks: capacity management, cost analysis, some security control meetings, alert tuning [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].

## The Failures That Led to 2x Agent Accuracy Improvement
- Date: June 26, 2026 [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt]
- Summary: Architecture history from the Chief Architect. Three architectures: scripted workflow DAG (early 2024), single primary agent (mid 2025), multi-agent (announced May 2026). Explains the failure modes and the eval process.

### Metric
- Internal evaluation on production-representative incidents. "Accuracy" means the agents identified the correct root cause, not a coherent narrative [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- New architecture: more than 2x root cause quality versus the prior single-agent architecture [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

### Architecture 1: workflow DAG (early 2024)
- Fixed stages, each a narrow prompt: classify the alert, gather evidence from logs and metrics, generate a query, extract insights, rank hypotheses. JSON repair ran between stages [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Failure: tail incidents that fell outside the scripted path produced complete-looking reports that missed the cause [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

### Architecture 2: single primary agent (mid 2025)
- One agent receives the alert, consults the knowledge graph (services, dependencies, deployments, runbooks) and chooses data sources and order. Task-specific subagents handle bounded tasks [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Failure modes: context saturation (degradation in long multi-service incidents: contradicting itself, re-requesting data); single-process confirmation (one hypothesis, confirmed by the same reasoning that produced it); organizational learning gaps (no persistent learnings across sessions or handoffs) [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

### Architecture 3: multi-agent (announced May 2026)
- Investigators: pursue specific hypotheses in parallel, each with only its relevant evidence [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Verifiers: adversarial checks that the evidence supports each claim; the post calls this the main driver of the accuracy gain [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Communicators: stakeholder updates while the investigation runs [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Shared evidence layer: any agent or engineer can access it; it outlives a session and accumulates knowledge across investigations [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

### Latency target
- Initial insights within a couple of minutes; deeper root cause within a few minutes depending on complexity. "An answer within 30 minutes is better than no answer, but during a live incident, it is often insufficient" [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

### Evals
- Simulated environments built from production-like issues; each architecture change shipped only when eval data showed the new approach better on incident types that matter, including latency [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

### Models
- The shipped multi-agent approach runs on a mix of post-trained and frontier models [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Resolve AI Labs (launched "a couple of months" before June 2026) is working on: domain-specific post-trained models for causal reasoning, verifier models for open-ended RCA conclusions, and simulation and replay infrastructure to create training data for rare incidents [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Stated gap: frontier models are weak at multi-hop causal reasoning, for example a change in one service causing latency three hops away [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

### Other facts
- Output is interrogable: the on-call can ask follow-ups or ask for the IDs behind an aggregated finding; evidence is embedded in the report [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- "More than 80 engineers focused exclusively on AI for prod" [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Runbooks: "always about 50 percent accurate" (the post's view) [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

## 6 Pillars of an Agentic Harness needed to run and fix software
- Date: July 1, 2026 [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt]
- Summary: Architecture framing by the CEO. A model alone cannot close the enterprise gap; six architecture layers do, and an "agentic harness" is the name used for them.
- Six layers as the post defines them:
  - Model orchestration: decompose the task and route each piece to the best model; match each step to the cheapest model that does it well; the mapping changes every few weeks [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt].
  - Context engineering: decide what to retrieve, compress and leave out of the model's context against a changing production system [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt].
  - Causal reasoning: a lead frames the investigation; specialized agents pursue competing hypotheses in parallel; a verifier checks each finding against production evidence [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt].
  - Governed actions: reading and acting are different risk classes (silencing an alert, reverting a commit, opening a PR, running a workflow); the architecture decides what runs autonomously, what waits for a human, and what is never allowed, enforced as a system property [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt].
  - Continual learning: an engineer's correction becomes a skill any agent can retrieve; the risk is learning a wrong lesson from a one-off [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt].
  - Domain evals: an eval framework that mirrors how the customer's own engineers investigate, so every model or architecture change is proven better for that customer [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt].
- Delivery layer beyond the six: integrations, security on every action, cost controls, audit, and deployment that clears procurement [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt].

## How to delegate your on-call workload to AI agents
- Date: July 2, 2026 [blog__delegate-oncall-workload-to-agents.html.txt]
- Summary: Product how-to for the on-call, investigation, approval, documentation and backlog workflows.

### Alert intake and modes
- Scope which alerts the agent watches by service or severity. Choose channels (Slack, MS Teams, or your own agents) [blog__delegate-oncall-workload-to-agents.html.txt].
- Per-alert mode: Triage (known alert, execute an existing runbook, or infer impact without one); Investigation (deep root-cause analysis); Adaptive (Resolve weighs the alert and the team's past engagement with similar alerts and picks the effort level) [blog__delegate-oncall-workload-to-agents.html.txt].
- Surfaces: Slack, MS Teams, Resolve UI, CLI, and inside your own agents over MCP [blog__delegate-oncall-workload-to-agents.html.txt].

### Triage
- Output decision: silence, group with a similar alert, route to a different team, or continue with an exploratory investigation. Output includes impact assessment and blast radius [blog__delegate-oncall-workload-to-agents.html.txt].
- Low-severity alerts are dismissed (claim) [blog__delegate-oncall-workload-to-agents.html.txt].

### Investigation
- A team of specialized agents runs in parallel and pursues several hypotheses. The same engine is credited with DoorDash cutting time to root cause by up to 87%, and with catching a DNS resolution issue at Zscaler more than two hours before a human bridge was opened (vendor claims) [blog__delegate-oncall-workload-to-agents.html.txt].
- Users can ask questions and steer the investigation. An investigation can be private or shared with the whole team on a shared surface [blog__delegate-oncall-workload-to-agents.html.txt].

### Fix approval
- A proposal appears in the investigation canvas and in the linked Slack thread. It shows the action, the reason, risk level, duration and whether it can be reverted [blog__delegate-oncall-workload-to-agents.html.txt].
- Write credentials are stored encrypted and used only by the execution engine, and only after approval [blog__delegate-oncall-workload-to-agents.html.txt].
- Every proposal is recorded: who suggested it, who approved or rejected it, and what it touched [blog__delegate-oncall-workload-to-agents.html.txt].
- Approved alert silences can be revoked at any time and are removed from the monitoring platform immediately [blog__delegate-oncall-workload-to-agents.html.txt].
- Write access for the customer's own MCP agents: the root cause and recommended fix become available to those agents [blog__delegate-oncall-workload-to-agents.html.txt].

### Documentation and backlog
- The investigation canvas is a running record (timeline, evidence, actions). Handoff notes and post-mortems are generated from it in chat and can be refined there [blog__delegate-oncall-workload-to-agents.html.txt].
- Report and post-mortem templates can be encoded as skills [blog__delegate-oncall-workload-to-agents.html.txt].
- Backlog work runs in multi-turn chat: fixes proposed as a pull request grounded in the customer's code; action items tracked in Linear; recurring sweeps scheduled as background agents [blog__delegate-oncall-workload-to-agents.html.txt].

### Knowledge updates
- After an investigation, knowledge and runbook updates are proposed as reviewable diffs. Every change passes a human review gate (propose, review, merge) [blog__delegate-oncall-workload-to-agents.html.txt].

## Run ResolveAI inside Amazon CloudWatch Omni
- Date: November 29, 2026 [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt]
- Summary: Launch of Resolve inside CloudWatch Omni (AWS's AI-powered observability experience for applications and AI agents). Read-only integration; four ways to start an investigation.

### Launch and setup
- Add Resolve to an Omni space "in a few clicks". Path: space administrator goes to settings > integrations within the Omni space, chooses ResolveAI, reviews the read-only permissions, and connects [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- AWS creates the role inside the customer account automatically; no manual IAM policies are needed [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Existing Resolve users log in with their Resolve account. New Omni customers can sign up through AWS Marketplace [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Trial offers stated:
  - Omni customers new to Resolve: 14-day trial with up to $1,000 in Resolve token usage (AWS Marketplace) [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
  - Organizations new to both platforms: $1,000 in Resolve tokens over 2 weeks plus $1,000 in AWS credits valid 30 days [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

### Four ways to start an investigation
| Start point | What Resolve receives |
|---|---|
| Alert (threshold the team set in Omni) | The alert, its time window, affected services from the application map, recent changes [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] |
| Observation (Omni baselines logs, metrics and traces over a rolling window, ranks anomalies, groups related ones) | The observation as curated context (the post says this reaches root cause faster and uses fewer tokens); "Investigate" button on the observation [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] |
| Dashboard spike ("Investigate this signal" in the chart menu) | The chart's service or query [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] |
| Chat with the Omni agent | The conversation becomes the investigation's starting context [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] |

- Resolve can also auto-trigger investigations from Omni observations; the post calls this a new proactive capability [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

### What an investigation reads
- Logs, traces, alerts and the application map in the Omni space, plus other connected sources: the latest deploy, the manifest it changed, the service code, configuration, runbooks, and past investigations against that service [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- "More than 60 integrations inside and outside AWS" [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Massively Parallel Reasoning: many investigators pursue different explanations at once; a verifier checks each conclusion against production evidence and discards those that fail [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

### Security and audit (Omni integration)
- The integration is read-only [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Each query runs in a session named after the investigation that started it, with a source identity that names the Omni connection, so each call can be attributed in AWS CloudTrail [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Revoking the integration stops new sessions immediately [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

### Rollout guidance
- Start with the problems Omni flags for well-known services, compare Resolve's conclusions with what engineers would have found, then widen [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Primary On-call in shadow form: it "works every page and records the decision it would have made while your existing rotation runs untouched"; autonomy is then granted one set of alerts at a time [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

### Product modes named in this post
| Mode | Described behaviour | Source |
|---|---|---|
| Primary On-call | Acknowledges the page, investigates against live production, closes noise, mitigates within the team's guardrails; escalates with root cause and proposed fix when an engineer is needed. Teams "close up to 80% of pages without waking anyone" | [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] |
| Incident Resolutions | Works alongside responders in the incident channel from the first minute | [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] |
| Issue Remediation | Links recurring alerts to the underlying problem; applies changes within an approved scope (including work handed to coding agents); after the change, compares telemetry to the production baseline, watches until recovery holds, reopens the issue if it returns. "64% fewer incidents" (vendor claim) | [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] |
| Production Automation | Custom SREs for recurring work on a schedule or trigger (deployment baseline checks, database headroom, support tickets, postmortem drafts, Monday handoff). Described in plain language; "nothing to build or host" | [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] |

### Model and claims
- SRE-1: "our new model trained for production work", plus the evaluations, harness and inference-time research behind it [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- "10x faster mean time to resolution and up to 95% root-cause accuracy on investigations" (vendor claim) [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Named AWS-based customers: Coinbase, DoorDash, Nasdaq, Salesforce, SAP, Zscaler [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Extension surfaces: Slack, Microsoft Teams, coding agents, or Resolve directly [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

## Resolve AI at AWS re:Invent 2026 Recap
- Date: December 7, 2026 [blog__aws-reinvent-2026-recap.html.txt]
- Summary: Event recap. Themes were autonomous operation, governance, pricing predictability and build-versus-buy. Describes the launches shown at the booth.

### Product statements
- Primary on-call "closes the loop on the page": takes the alert, investigates, closes what it can within the scope the team sets, and escalates with the investigation attached. "Today it closes 80% of pages without waking anyone" (vendor claim) [blog__aws-reinvent-2026-recap.html.txt].
- SRE-1 is described as "the most capable model built for production work" (vendor claim). The post says SRE-1 was built to make investigations "at a speed and cost that hold up at alert volume" [blog__aws-reinvent-2026-recap.html.txt].
- Mitigation actions "launched the day the expo opened". They let Resolve take actions such as a rollback, "within the limits your team sets", and check that the fix worked [blog__aws-reinvent-2026-recap.html.txt].
- Governance: "In ResolveAI, access starts read-only, and the agent only does what your team allows" [blog__aws-reinvent-2026-recap.html.txt].
- Teams asked about guardrails, not whether the agent should stay read-only [blog__aws-reinvent-2026-recap.html.txt].
- A session on "4 primitives for an AI SRE that runs on-call and improves reliability" was given with Figma and Autodesk customers; recordings to follow [blog__aws-reinvent-2026-recap.html.txt].

### Customer-team and buyer themes (market signal, not product features)
- Buyers ask about pricing unit (per investigation, per alert, per seat or per token), spend during alert spikes, and budget a year out [blog__aws-reinvent-2026-recap.html.txt].
- A customer team of five engineers built its own AI SRE; the post says they hit limits on keeping context current and on being right on every alert [blog__aws-reinvent-2026-recap.html.txt].

### Offer
- $30K in free tokens for teams to run Resolve on their own production; requested through a form linked from the post [blog__aws-reinvent-2026-recap.html.txt].

## Building agents you can trust to act in production
- Date: December 14, 2026 [blog__building-agents-you-can-trust-to-act-in-production.html.txt]
- Summary: Launch of Resolve Actions: the agent can change live systems (AWS, GitHub, Temporal, LaunchDarkly, and any connected MCP server) under guardrails the team sets. The post explains the four primitives that govern every action.

### Launch scope
- "Today we are launching the ability for ResolveAI to take Actions in your production environment." Starting tools: AWS, GitHub, Temporal, LaunchDarkly, and any MCP server the team connects [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- "Actions are available to every ResolveAI customer today" [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Primary on-call (the post's words): closes over 80% of the company's own pages without paging an engineer; within its first week at Figma, Resolve handled 25% of pages (vendor claims) [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### Six capabilities required for an action (the post's model)
| Capability | Question it answers |
|---|---|
| Permissions | Can the action run without an engineer? |
| Access control | If it needs an engineer, which engineer? |
| Accountability | What exact change is being approved? |
| Identity | Whose access does the action use? |
| Auditability | Is there a record of what happened? |
| Coordination | What if the fix takes several changes? |

[blog__building-agents-you-can-trust-to-act-in-production.html.txt]

### Design choices
- "Models propose Actions and code decides whether they run." A tool call that changes an external system becomes an Action; a deterministic check of the admin's settings decides whether it runs, waits for approval, or is blocked [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- The same call under the same settings gets the same result. The check runs again at approval and just before execution [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- The agent cannot approve an action, change its own permissions, or skip an approval the settings require [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- The checks live in one shared Action platform, not in each integration; a new tool gets them when added [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### Primitive 1: Permissions
- Modes per tool: Blocked, Needs approval, Always allow [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Levels: Organization (default for all teams), Team (overrides organization), Task (overrides team and organization) [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Lookup order: task, then team, then organization, then the tool's built-in default; the first setting found is used [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Only an organization admin can make a task less strict than the levels above it, as of the post [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Defaults: every new tool starts at Needs approval; Resolve blocks any tool it does not recognize; a team moves a tool to Always allow once its approval history supports it; an admin can move it back at any time [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### Primitive 2: Approval
- Each request goes to someone authorized for that Action and that team. Channels: Slack, Microsoft Teams, the web app [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- The approval card shows the exact change and the evidence. Tool and arguments are fixed when the action is filed, so what runs is what was approved [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Example of exact arguments: "roll back checkout-service in prod to build 4182", not "roll back the latest build" [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### Primitive 3: Identity
- Identity options: the organization's shared integration; a team's own integration scoped to its services; or the approver's own sign-in, available for GitHub today [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- With the approver's sign-in, GitHub enforces that person's permissions and records the change under their name [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Credentials are never passed to the agent. If an approver's sign-in has expired, the action stops and does not fall back to a broader identity [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### Primitive 4: Record
- Append-only record per action: actor, time, permission that applied [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Also records: the alert or chat that started the action, why Resolve proposed it, the expected outcome, who approved it, and what happened, including failures [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Timeouts: the outcome is marked "Unknown" and a person is asked to check, so a blind retry cannot repeat a change that already went through [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Teams use the record to decide which tools have earned Always allow [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### Action plans
- Multi-step fixes are combined into a plan that Resolve prepares, owners approve, and the platform runs as one unit [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Owners each see the steps they control with evidence. Nothing runs until every access grant the plan needs is in place. Steps then run in order, under the identities and permissions approved at plan approval [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Example: a workflow stuck because its workers are saturated. Step 1 (platform team): add capacity to the worker pool. Step 2 (application team): reset the stuck Temporal workflow. Order matters [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### Worked example (customer-team trust in practice)
- Alert: backlog on a Temporal task queue for customer notifications, 43,500 items waiting. Cause: the worker deployment had been scaled back from 4 replicas to 2 before a traffic peak. The team had set scaling for those workers to Always allow. Resolve scaled them back to 4 "within about 90 seconds" of the alert, watched the backlog fall below threshold, then closed the page [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### Roadmap (stated as "what's next", not shipped)
- Approve once, ahead of time: an owner approves a repeatable plan with conditions (services, environment, alert). Matching incidents run immediately and are recorded against the original approval [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Confirm the fix held: keep watching after a change and bring an engineer in if the problem returns or the fix breaks something else [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Customer's own internal CLIs and tools as Actions; approver sign-in beyond GitHub [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Actions beyond incidents: propose changes such as a pull request that tunes an alert that fires too often, through the same approval path [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### Other
- Blueground example (Dec 2026): Resolve handles bot traffic end to end, including the Terraform change for a Cloudflare managed challenge [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Limited-time offer: $30K in tokens for select customers who sign up this year [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- The post cites an external Google SRE finding that roughly 70% of outages come from changes to a live system [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

---

## Blog index page
- Source: [blog.html.txt]. Lists the article titles, categories (Product, Company, Industry, Customer, Technology) and dates visible at crawl time. It shows 14 of 59 articles.
- Facts from the index:
  - Headline of the latest post: SRE-1 "dominates the Pareto frontier of accuracy against cost on root cause analysis, and Resolve now takes the pager with Primary On-call" (Nov 18, 2026) [blog.html.txt].
  - "Most popular" block lists "Run ResolveAI inside Amazon CloudWatch Omni" (Nov 29, 2026) and an ebook, "6 reasons DIY agents fail at investigating alerts and incidents" (July 14, 2026), offered as the "AI SRE buyers guide" [blog.html.txt].
  - Index page text: "Practical insights on AI agents, on-call engineering, incident response, and running production software from ResolveAI" [blog.html.txt].

---

## Contradictions, conflicts and open questions

Each item names the files that disagree or leave a gap.

1. **When Actions shipped.** [blog__agents-to-run-and-fix-your-software.html.txt] (May 21, 2026) lists "governed actions" among the capabilities shipped that day, and [blog__delegate-oncall-workload-to-agents.html.txt] (July 2, 2026) describes approving fixes and revocable silences as current. [blog__aws-reinvent-2026-recap.html.txt] (Dec 7, 2026) says mitigation actions "launched the day the expo opened". [blog__building-agents-you-can-trust-to-act-in-production.html.txt] (Dec 14, 2026) says "Today we are launching the ability for ResolveAI to take Actions". The folder does not show which launch is the first general availability of Actions.
2. **Read-only versus write.** [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] says the Omni integration is read-only. [blog__aws-reinvent-2026-recap.html.txt] says "access starts read-only". [blog__building-agents-you-can-trust-to-act-in-production.html.txt] says Actions change production. Not stated: whether Actions can run from inside an Omni space, or whether they need a separate write connection.
3. **Permission level names.** [blog__agents-to-run-and-fix-your-software.html.txt] says permissions are "scoped across org, team, and individual levels". [blog__building-agents-you-can-trust-to-act-in-production.html.txt] names the levels Organization, Team and Task. Likely the same three levels with different names; the post does not say so.
4. **Pricing unit.** [blog__aws-summit-nyc-2026-recap.html.txt] says "We price on credits, not tokens" and that token billing is what buyers should avoid. [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] and [blog__building-agents-you-can-trust-to-act-in-production.html.txt] give trial value in "Resolve tokens" or "tokens". No credit price, conversion rate or unit definition is given anywhere in the folder.
5. **Triage status.** [blog__agents-to-run-and-fix-your-software.html.txt] says Triage mode is "currently in early access". [blog__delegate-oncall-workload-to-agents.html.txt] (July 2026) describes Triage as a normal option with no early-access note. Current availability is not stated.
6. **Which architecture produced the DoorDash 87%.** [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt] and [blog__agents-to-run-and-fix-your-software.html.txt] attribute it to the prior (single-agent) model. [blog__delegate-oncall-workload-to-agents.html.txt] calls it "the same engine". Read as the prior architecture; the July post's wording is ambiguous.
7. **Latency figures.** [blog__Top-5-Benefits.html.txt] says "in under a minute" (Feb 2025). [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt] sets the target as "a couple of minutes" for first insights and "a few minutes" for root cause. Single-case figures: three minutes [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt], about 90 seconds [blog__building-agents-you-can-trust-to-act-in-production.html.txt], about 12 minutes for a Coinbase case [blog__aws-reInvent-2025-recap.html.txt]. These are different scopes, not one SLA.
8. **Primary On-call close rate wording.** "Over 80%" [blog__building-agents-you-can-trust-to-act-in-production.html.txt]; "Today it closes 80%" [blog__aws-reinvent-2026-recap.html.txt]; "up to 80%" [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt]. Same vendor claim, different qualifiers. No baseline or sample is given.
9. **Name of the investigation roles.** [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt] names Investigators, Verifiers and Communicators, with no planner. [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt] says "a lead frames the investigation". [blog__aws-reInvent-2025-recap.html.txt] says a "central planner" coordinates. Probably the same orchestration with different names; the folder does not map them.
10. **Product names.** [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] lists Primary On-call, Incident Resolutions, Issue Remediation and Production Automation. [blog__agents-to-run-and-fix-your-software.html.txt] lists on-call agent, incidents agent, background agents and Workbench. The mapping between the two lists is not given.
11. **SRE-1 timeline.** [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] (Nov 29, 2026) calls SRE-1 "our new model". [blog__aws-reinvent-2026-recap.html.txt] says "we recently launched SRE-1". [blog.html.txt] describes SRE-1 as "our first model". [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt] (June 2026) describes the Labs models as research still in progress, and the shipped system as post-trained plus frontier models. The launch date and model details of SRE-1 are not in the folder.
12. **"Proprietary models" in February 2026.** [blog__Series-A-Roundtable.html.txt] says Resolve is building "proprietary models" (Feb 2026). [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt] (June 2026) says the Labs post-trained models are still being built. The February wording may be aspirational.
13. **Direction of MCP.** [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt] (Nov 2025): Resolve is an MCP client (reads Jira and Confluence). [blog__agents-to-run-and-fix-your-software.html.txt] and [blog__aws-summit-nyc-2026-recap.html.txt] (2026): Resolve is also an MCP server. Both are true per the folder; the posts do not say how the two relate.
14. **Mitigation actions versus Actions.** [blog__aws-reinvent-2026-recap.html.txt] calls them "mitigation actions" and [blog__building-agents-you-can-trust-to-act-in-production.html.txt] calls them "Actions". The folder does not say whether they are the same feature.
15. **Market statistic repeated.** [blog__Build-vs-Buy-You-Can-Try-to-Build-an-AI-SRE-But-Should-You.html.txt] cites "only 5%" of custom enterprise AI tools reaching production and also "95% ... fail to reach production" for the same MLQ report. Same finding stated two ways.

### Gaps (not answered by any file in this folder)
- Hosting and deployment model: cloud only, or an in-network option. Not stated.
- Data residency, retention periods, and whether telemetry is copied into Resolve. Not stated. [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] says telemetry "often expires within weeks" in the industry, not for Resolve.
- Named roles and permission strings for SSO, RBAC or API keys. Not stated.
- The MCP server's tool names, API endpoints and auth method. Not stated.
- The list of 60+ integrations; only a few are named (see Integrations below).
- Pricing: list price, credit value, minimums, and what a credit covers. Not stated.
- SOC 2, GDPR and HIPAA are described as "aligned", not as certified [blog__agents-to-run-and-fix-your-software.html.txt].
- Results: the Blueground, DataStax and Figma numbers are either qualitative or vendor claims. No methodology is given for the "2x" or "95% accuracy" claims beyond the internal eval description.

---

## Product facts learned

Grouped by product area. Each fact lists its source file. "(vendor claim)" marks figures the vendor reports without method.

### Company and positioning

#### Company
- Founded by the co-creators of OpenTelemetry; described as "the agentic AI company for software engineering" (2025) and later as "AI for prod" / "AI for Production Systems" [blog__agentic-ai-to-solve-software-engineering-problems.html.txt; blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt].
- Self-described as "an AI lab building models and SRE agents that run production" with the goal of "self-healing production" [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Funding: $125M Series A at a $1B valuation, February 2026 [blog__Series-A-Roundtable.html.txt].
- More than 80 engineers focused on AI for prod (June 2026) [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Resolve AI Labs: research arm, launched "a couple of months" before June 2026 (so about spring 2026, inferred from that wording) [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Resolve runs its own engineering on the product ("dogfooding"), including its own production incidents [blog__first-two-weeks.html.txt; blog__aws-reInvent-2025-recap.html.txt].
- Positioning vs coding agents: coding agents create code; Resolve operates production and gives coding agents production context [blog__5-insights-on-AI-from-Davos.html.txt; blog__aws-reInvent-2025-recap.html.txt; blog__aws-summit-nyc-2026-recap.html.txt].

### Investigation engine

#### Current architecture (multi-agent, announced May 2026)
- Three agent roles: Investigators (parallel hypotheses, each with only its own evidence), Verifiers (adversarial check of each claim against evidence), Communicators (stakeholder updates) [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Planner or lead frames the investigation; the 2025 description names a central planner over metrics, log, infra, code and knowledge agents [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt; blog__aws-reInvent-2025-recap.html.txt].
- Massively Parallel Reasoning: many investigators at once, each on a different explanation; a verifier discards conclusions that fail [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Shared evidence layer outlives a session and accumulates knowledge across investigations [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Accuracy: 2x root cause quality versus the prior single-agent architecture, on an internal benchmark of production-representative incidents; "accuracy" means the correct root cause (vendor claim) [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

#### Earlier architectures
- Early 2024: fixed workflow DAG (classify, gather evidence, generate query, extract insights, rank hypotheses), with JSON repair between stages [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Mid 2025: single primary agent with a knowledge graph and subagents for bounded tasks; failure modes were context saturation, self-confirmation and no cross-investigation learning [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

#### Mechanics
- Investigations start from alerts, observations, dashboard charts, a chat with the Omni agent, or a Slack chat prompt [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt; blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt].
- Triage decisions: silence, group with a similar alert, route to a team, or continue to a deeper investigation [blog__delegate-oncall-workload-to-agents.html.txt].
- Outputs: root cause, evidence embedded in the report, recommended fix with risk level, duration and reversibility; follow-up questions and requests for the underlying IDs are supported [blog__delegate-oncall-workload-to-agents.html.txt; blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Latency targets: first insight within a couple of minutes; root cause within a few minutes [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Context work: decide what to retrieve, compress and omit; avoid context saturation on long incidents [blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt; blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Evals: simulated environments built from real production issues; architecture changes ship only when evals show improvement, including on latency [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Per-customer evals: a customer's own messy incidents must be used to evaluate the system before trust [blog__aws-reInvent-2025-recap.html.txt; blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt].

#### Knowledge and learning
- Knowledge graph: services, dependencies, deployments, runbooks, data flows, infrastructure, and how failures and changes propagate; updated continuously [blog__agents-to-run-and-fix-your-software.html.txt; blog__aws-reInvent-2025-recap.html.txt; blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Graph covers app, service, pod, node, hardware and storage links (the 3-minute example) [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt].
- Tribal knowledge capture: "which dashboards get used, how queries are refined", feedback from confirm or correct [blog__aws-reInvent-2025-recap.html.txt].
- Engineer corrections become reusable skills any agent can retrieve [blog__agents-to-run-and-fix-your-software.html.txt; blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt].
- Knowledge updates (runbooks, skills) are proposed as reviewable diffs with a human review gate [blog__delegate-oncall-workload-to-agents.html.txt].
- Runbooks are treated as partly out of date ("about 50 percent accurate") and the system must tell which parts are which [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

### Models

#### Resolve's own models
- SRE-1: "our first model", described as dominating the Pareto frontier of accuracy against cost for root cause analysis (per the index description) [blog.html.txt]. Described as "trained for production work" [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] and as the most capable model for production work (vendor claim) [blog__aws-reinvent-2026-recap.html.txt].
- Model strategy: managed frontier models plus domain-specialized, post-trained models; the best model is chosen per task; continuous evals when new frontier models ship [blog__agents-to-run-and-fix-your-software.html.txt; blog__6-pillars-of-agentic-harness-needed-for-investigations.html.txt].
- Labs research (2026): causal-reasoning models for production systems, verifier models for open-ended RCA conclusions, simulation and replay for rare incidents [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Stated reason for own models: frontier models are general-purpose and weak at multi-hop causal reasoning in distributed systems [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].

#### Third-party models named
- Claude Opus 4.6 (tested Feb 2026): 5-10% lift over Opus 4.5 as a drop-in (vendor claim); about 40% longer completion time [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt].
- Claude Sonnet 4.6 (tested Feb 2026): medium effort with adaptive thinking close to Opus 4.6 on the hardest investigations; about 10% over Opus 4.5 without thinking and about 20% with high thinking; slower (about 20% without thinking, 40% with high thinking) and more tool calls [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
- Resolve's documented settings for Claude 4.6 models:

| Setting | Value or guidance | Source |
|---|---|---|
| Max output tokens | At least 16k; Resolve default 32k; lower for simple subagent tasks | [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt] |
| Effort | Set explicitly; Sonnet 4.6 default is high; start at medium | [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt] |
| Thinking | Adaptive (model-chosen depth); earlier models had off or fixed budget | [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt] |
| Prompts | Avoid "be thorough" / "think carefully" on 4.6 | [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt] |
| Tool descriptions | Precise names and parameter descriptions; drive tool choice | [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt] |

- Opus 4.6 handled async tools and subagent delegation well; held focus with the instructions 200k+ tokens back [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt].
- Eval suite: curated real production incidents, scored on root cause accuracy and investigation completeness [blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].

### Products and modes

#### Primary On-call
- Resolve acknowledges and investigates each page, closes noise, mitigates within guardrails, and escalates with a root cause and proposed fix when an engineer is needed [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Shadow mode: works every page and records the decision it would have made while the existing rotation runs [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Figma: 25% of pages handled in the first week (vendor claim) [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Close rate: about 80% of pages without waking an engineer (vendor claim) [blog__aws-reinvent-2026-recap.html.txt; blog__building-agents-you-can-trust-to-act-in-production.html.txt].

#### Alert modes (per alert)
- Triage, Investigation, Adaptive [blog__delegate-oncall-workload-to-agents.html.txt].
- Triage (early access in May 2026) runs an assessment on every alert when it fires and returns: silence, execute a predefined action, route, or continue [blog__agents-to-run-and-fix-your-software.html.txt].

#### Incidents and collaboration
- Incident Resolutions or the "incidents agent": works alongside responders in the incident channel from the first minute [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt; blog__agents-to-run-and-fix-your-software.html.txt].
- Resolve AI Workbench: shared investigation surface (hypotheses, evidence, own investigations, steering, editing source queries, running actions) [blog__agents-to-run-and-fix-your-software.html.txt].
- Investigations can be private or shared with a team [blog__delegate-oncall-workload-to-agents.html.txt].

#### Issue Remediation
- Links recurring alerts to the underlying problem; applies approved changes (including through coding agents); after the change, compares with production baseline, watches until recovery, reopens if it returns; "64% fewer incidents" (vendor claim) [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

#### Background agents
- Triggers: schedule, event (deployments, alerts), direct message, on demand [blog__agents-to-run-and-fix-your-software.html.txt; blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Durable tasks (one-off or scheduled) survive restarts; sandboxed cloud filesystem persists; standby and resume [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Skills: reusable how-to units; can be loaded from a customer's Git repository [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Integrations scoped per agent [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Creation and tuning by conversation, in the web UI or Slack; full prompt and per-task work are visible [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Deployment check timing: 5 and 15 minutes after deploy [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Chat experience: start an agent from chat and follow up in the same conversation [blog__agents-to-run-and-fix-your-software.html.txt].
- Planned tasks: capacity management, cost analysis, some security control meetings, alert tuning [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].

#### Production Automation (Omni)
- Custom SREs for recurring work: deployment baseline checks, database headroom, support tickets, postmortem drafts, Monday handoffs; described in plain language; no build or hosting [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

#### Documentation outputs
- Investigation canvas as a running record (timeline, evidence, actions); handoffs and postmortems generated from it; templates encoded as skills [blog__delegate-oncall-workload-to-agents.html.txt].

#### Backlog
- Multi-turn chat; fixes proposed as PRs against the customer's code; tracked in Linear [blog__delegate-oncall-workload-to-agents.html.txt].

### Actions and governance

#### Scope
- Actions run on AWS, GitHub, Temporal, LaunchDarkly, and any MCP server a team connects [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Examples: silence alerts, revert commits, open PRs, run GitHub workflows [blog__agents-to-run-and-fix-your-software.html.txt]; scale worker deployments; roll back a service to a build number; reset a Temporal workflow; Terraform change for a Cloudflare managed challenge (customer example) [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Approved silences are revocable immediately [blog__delegate-oncall-workload-to-agents.html.txt].

#### Core model
- Models propose; code decides. Same inputs give the same decision; checks run again at approval and before execution [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Four primitives: Permissions, Approval, Identity, Record [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

#### Permission modes and levels
| Item | Values | Source |
|---|---|---|
| Mode per tool | Blocked; Needs approval; Always allow | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Level | Organization (default); Team (overrides org); Task (overrides team and org) | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Lookup order | Task, then team, then organization, then tool built-in default; first match wins | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Who can loosen a task | Organization admin only (as of Dec 2026) | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Default for a new tool | Needs approval | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Unrecognized tool | Blocked | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Move to Always allow | Team moves it after approval history supports it; admin can revert | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |

#### Approval
- Routed to someone authorized for that Action and team; Slack, Microsoft Teams or the web app [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Approval card shows the exact change and the evidence; tool and arguments fixed at filing; approval covers only that change [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Proposal fields shown to the approver: action, reason, risk level, duration, reversibility [blog__delegate-oncall-workload-to-agents.html.txt].
- Recorded: who suggested, who approved or rejected, what it touched [blog__delegate-oncall-workload-to-agents.html.txt].

#### Identity
- Three options: organization shared integration, team integration scoped to its services, approver's own sign-in (GitHub only today) [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Approver sign-in: GitHub enforces the approver's own permissions and logs the change under their name [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Expired approver sign-in: action stops; no fallback [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Credentials: encrypted; used only by the execution engine after approval; never passed to the agent [blog__delegate-oncall-workload-to-agents.html.txt; blog__building-agents-you-can-trust-to-act-in-production.html.txt].

#### Record and audit
- Append-only; fields: actor, time, permission applied, triggering alert or chat, reason, expected outcome, approver, result [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Failures recorded; timeout produces outcome "Unknown" and asks a person to check; no automatic retry of a change [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Customer's CloudTrail attribution for Omni sessions: session name and source identity [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

#### Action plans
- Multi-step plans prepared up front; each owner approves the steps they control; no step runs until all access grants exist; steps then run in order under the approved identities [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

#### Roadmap for governance
- Approve once ahead of time with conditions; auto-run on matching incidents [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Post-change watch and escalation [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Customer internal CLIs as Actions; approver sign-in beyond GitHub [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Alert-tuning PRs through approval [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### Integrations

| Integration | What it is used for (as stated) | Source |
|---|---|---|
| AWS | Infrastructure reads; Actions target; Omni integration | [blog__aws-reInvent-2025-recap.html.txt; blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Kubernetes and Amazon EKS | Pod, deployment and workload context | [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt; blog__aws-reInvent-2025-recap.html.txt] |
| Datadog | Logs, metrics, dashboards | [blog__aws-reInvent-2025-recap.html.txt; blog__case-study-blueground.html.txt] |
| Grafana | Observability source | [blog__aws-reInvent-2025-recap.html.txt] |
| Git and GitHub | Code and diffs; PRs; GitHub workflows; approver sign-in | [blog__aws-reInvent-2025-recap.html.txt; blog__agents-to-run-and-fix-your-software.html.txt; blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Jira and Confluence (Atlassian MCP) | Runbooks, design docs, ADRs, tickets | [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt] |
| Linear | Action items and backlog tracking | [blog__delegate-oncall-workload-to-agents.html.txt] |
| Slack | Alerts in, investigations out, approvals, background agents | [blog__Top-5-Benefits.html.txt; blog__delegate-oncall-workload-to-agents.html.txt; blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt] |
| Microsoft Teams | Same as Slack; approvals | [blog__delegate-oncall-workload-to-agents.html.txt; blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| incident.io | DataStax embedded Resolve in its incident workflow | [blog__Beyond-the-Build-Accelerating-Engineering-Velocity-with-Agentic-AI.html.txt] |
| Temporal | Workflow reset, worker scaling (Action target) | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| LaunchDarkly | Flag changes (Action target) | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Any MCP server | Customer-connected tools as Actions | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Amazon CloudWatch Omni | Read-only integration; investigations from Omni signals | [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] |
| Cloudflare | Customer used Terraform to apply a managed challenge; not a listed Resolve integration | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |

- Total: "60+ pre-built integrations across code, infrastructure, observability, incident management, and CI/CD" [blog__agents-to-run-and-fix-your-software.html.txt]; "more than 60 integrations inside and outside AWS" [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Schema changes, auth rotations and rate-limit handling are the vendor's responsibility [blog__agents-to-run-and-fix-your-software.html.txt].
- Generic MCP: any tool with MCP can read Confluence; Resolve's stated difference is that it also holds code, infrastructure and telemetry context [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt].
- Tools the customer's teams use that are named but not listed as Resolve integrations: Rancher, UCS Manager, NetApp System Manager, ServiceNow [blog__Investigating-an-app-error-to-a-hardware-problem.html.txt].

### Interfaces and surfaces
- Slack and Microsoft Teams (alerts, investigations, approvals, chat with background agents) [blog__delegate-oncall-workload-to-agents.html.txt; blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Resolve web app and UI (investigation canvas, Workbench, approvals) [blog__delegate-oncall-workload-to-agents.html.txt; blog__agents-to-run-and-fix-your-software.html.txt].
- CLI: listed as a surface in the 2026 posts; no commands or syntax given [blog__delegate-oncall-workload-to-agents.html.txt].
- MCP server: other agents (for example Claude Code) can query root cause and fixes [blog__aws-summit-nyc-2026-recap.html.txt].
- Public API and composable Skills [blog__agents-to-run-and-fix-your-software.html.txt].
- Amazon CloudWatch Omni: dashboard "Investigate this signal", observation "Investigate", alert, and Omni agent chat [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Customers can build their own investigation agents on Resolve (Zscaler) [blog__agents-to-run-and-fix-your-software.html.txt].

### Security and compliance
- Actions are gated by the four primitives; the model cannot widen its permissions or approve its own action [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Access starts read-only; the agent does what the team allows [blog__aws-reinvent-2026-recap.html.txt].
- Least privilege, no exfiltration of sensitive data, sits next to the customer's telemetry [blog__aws-reInvent-2025-recap.html.txt].
- "SOC 2, GDPR, and HIPAA aligned", with controls at every layer [blog__agents-to-run-and-fix-your-software.html.txt].
- Encrypted write credentials; used only after approval [blog__delegate-oncall-workload-to-agents.html.txt].
- Omni: read-only, per-session attribution in CloudTrail; revocation stops new sessions [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Permissions can be scoped at organization, team and task levels [blog__building-agents-you-can-trust-to-act-in-production.html.txt].

### AWS and CloudWatch Omni
- Listed in AWS Marketplace in the "AI Agents and Tools" category since July 2025 [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt].
- Available inside Amazon CloudWatch Omni since November 2026 [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Setup: Omni space > settings > integrations > ResolveAI > review read-only permissions > connect; the IAM role is created automatically [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Omni space: a space is a group of services and team access [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Trials: 14-day trial with up to $1,000 in Resolve token usage for Omni customers; $1,000 Resolve tokens over 2 weeks plus $1,000 AWS credits (30 days) for organizations new to both [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

### Pricing and commercial
- Pricing is by credits, which "tie cost to the work the agent completes". The post contrasts this with tools that pass raw token usage straight through [blog__aws-summit-nyc-2026-recap.html.txt]. Unit, value and conversion are not stated.
- Buyers asked about pricing units: per investigation, per alert, per seat, per token [blog__aws-reinvent-2026-recap.html.txt].
- Free preview of the self-service product with a sandbox and bring-your-own tools (Dec 2025) [blog__aws-reInvent-2025-recap.html.txt].
- Free token offers: $30K in free tokens (2026 event) for teams to run Resolve on their own production [blog__aws-reinvent-2026-recap.html.txt]; limited-time $30K offer for select customers who sign up this year [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Request a demo at resolve.ai or contact the account team [blog__agents-to-run-and-fix-your-software.html.txt].
- Marketplace purchase through AWS accounts [blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt].

### Customers and results (all vendor claims unless noted)

| Customer | Use case stated | Result stated | Source |
|---|---|---|---|
| DoorDash (Ads platform, Engineering Manager quoted) | Alert and incident investigation; incidents agent; Workbench | Time to root cause cut by up to 87% | [blog__agents-to-run-and-fix-your-software.html.txt; blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt] |
| Zscaler | Alert investigation (150,000 alerts a month); on-demand debugging; built its own agents on Resolve | Target: mid-severity time to resolve from about 1 hour to about 15 min; at least 30% fewer pages; DNS issue caught more than 2 hours before a bridge | [blog__aws-reInvent-2025-recap.html.txt; blog__delegate-oncall-workload-to-agents.html.txt; blog__agents-to-run-and-fix-your-software.html.txt] |
| Coinbase | Incident root cause with Kubernetes and Datadog data; OOM sidecar case | Only solution above baseline accuracy in its test; sidecar cascade found in about 12 min; 73% faster time to root cause | [blog__aws-reInvent-2025-recap.html.txt; blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt] |
| Blueground | Alerts, RCA, on-call relief; later bot-traffic handling end to end | 10-15 min saved per alert (customer quote); fix pushed via Terraform | [blog__case-study-blueground.html.txt; blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| DataStax (IBM) | Always-on AI SRE with incident.io | MTTD and MTTR improved (no figures) | [blog__Beyond-the-Build-Accelerating-Engineering-Velocity-with-Agentic-AI.html.txt; blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt] |
| Gametime | Background agents for proactive operations | Alerts pre-investigated, deployment summaries pre-written (customer quote) | [blog__agents-to-run-and-fix-your-software.html.txt] |
| Figma | Primary on-call | 25% of pages handled in the first week | [blog__building-agents-you-can-trust-to-act-in-production.html.txt] |
| Salesforce, MongoDB, Nasdaq, SAP, Cisco, Autodesk, Tubi, Uni, Rappi | Named as users or session guests; no results given in these files | None given | [blog__Series-A-Roundtable.html.txt; blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt; blog__aws-reinvent-2026-recap.html.txt; blog__Agentic-AI-SRE-AWS-AI-Agents-and-Tools-Marketplace.html.txt; blog__agentic-ai-to-solve-software-engineering-problems.html.txt] |
| Customer team (five engineers) | Built its own AI SRE, reached limits | Not a Resolve customer result | [blog__aws-reinvent-2026-recap.html.txt] |

- Resolve's own results: 80%+ of its own pages closed without an engineer; more than 2x root cause quality (internal eval) [blog__building-agents-you-can-trust-to-act-in-production.html.txt; blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Aggregate claims: "10x faster mean time to resolution and up to 95% root-cause accuracy" [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt]; "64% fewer incidents" with Issue Remediation [blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].

### Known limitations and caveats (stated in the posts)
- A confident wrong answer costs more than no answer, so accuracy and evidence are the priority [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt; blog__aws-reInvent-2025-recap.html.txt].
- Low confidence usually meant missing data, not reasoning errors [blog__aws-reInvent-2025-recap.html.txt].
- Telemetry is a prerequisite: no good metrics and dashboards means poor results [blog__case-study-blueground.html.txt].
- Telemetry from incidents rotates out within weeks, so training on real incidents is limited [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt; blog__ResolveAI-now-in-Amazon-CloudWatch-Omni.html.txt].
- Frontier models lack multi-hop causal reasoning in distributed systems [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Tuning cost: the stronger Claude 4.6 models are slower; the post says this needed prompt retuning [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt; blog__Our-early-impressions-of-Claude-Sonnet-4.6.html.txt].
- Approve-once plans, post-change watch and internal-CLI Actions are not yet shipped [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Approver sign-in works for GitHub only [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Triage was early access in May 2026 [blog__agents-to-run-and-fix-your-software.html.txt].
- Background agents: the post says more task types will follow [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].

### Roadmap and research directions
- Self-healing production: find, fix, confirm, keep fixed; engineers only for judgment calls [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Domain causal-reasoning models, verifier models, simulation and replay for rare incidents [blog__Failures-That-Led-to-2x-Agent-Accuracy-Improvement.html.txt].
- Async subagent orchestration with early stopping; human-agent collaboration (asking for help when runbooks are wrong); adaptive thinking calibration [blog__Our-early-impressions-of-Claude-Opus-4.6.html.txt].
- Background agents for capacity, cost, security control meetings, alert tuning [blog__background-agents-to-run-daily-engineering-tasks-in-prod.html.txt].
- Approve-once plans, fix-held monitoring, own CLIs as Actions, approver sign-in beyond GitHub, alert-tuning PRs [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Cost analysis from intent (Jira and Confluence context), as an example workflow [blog__Announcing-Atlassian-MCP-support-for-Resolve-AI.html.txt].

### Market and category claims (vendor view; not product features)
- AI for prod is a new category; AI coding is "table stakes" [blog__aws-reInvent-2025-recap.html.txt].
- Industry stats cited: 65%+ of developer time on non-coding work; 6-9 months to ramp an on-call engineer; Gartner 40% of agentic projects abandoned by 2027 [blog__Build-vs-Buy-You-Can-Try-to-Build-an-AI-SRE-But-Should-You.html.txt].
- Google SRE finding that about 70% of outages come from changes [blog__building-agents-you-can-trust-to-act-in-production.html.txt].
- Engineering-velocity thesis: production work, not code writing, is the bottleneck [blog__5-insights-on-AI-from-Davos.html.txt; blog__Beyond-the-Build-Accelerating-Engineering-Velocity-with-Agentic-AI.html.txt].
