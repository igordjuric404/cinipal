# Traversal: blog posts, part 3 (group ST2-3)

Product: Traversal (AI SRE). Input folder: `/tmp/cinipal-research/groups/ST2-3`. All 24 files were read in full.

Conventions used below:
- Every fact ends with the source file name in brackets. Filenames are given in full, including the `.html.txt` suffix.
- Figures are vendor claims unless a source says otherwise. Each is marked "(vendor claim)" in the detail sections.
- "Date" is the date printed in the source. Only three posts print one (`Nov 25, 2026`). The others print none.
- Where the pages disagree, the disagreement is flagged in the "Contradictions" subsection of "Product facts learned".

Post count: 24. Detail sections for 19 posts on features, launches, architecture, evals, customers or models. Short entries for 5 general or thought-leadership posts: monitoring, alert prioritization, AI SRE and incident management, incident-management platforms, and the MELT explainer.

---

# Posts (one section per post, in source file order)

## How Can You Effectively and Efficiently Monitor Distributed Systems?

- Source: `blog__how-to-monitor-distributed-systems.html.txt`
- Date: not given
- Summary: General guidance on symptom-based alerting, purposeful metrics and data freshness. It positions Traversal as the causal investigation layer on top of existing monitoring.
- Product facts (short):
  - Traversal "keeps your monitoring in place" and adds the investigation step. It reads existing telemetry with read-only access and returns one evidence-backed root cause and a remediation path. [blog__how-to-monitor-distributed-systems.html.txt]
  - Stages named: Agentless Data Capture, Causal Indexer, Production World Model, Knowledge Bank, Causal Search Engine, described as "four stages and a delivery layer." [blog__how-to-monitor-distributed-systems.html.txt]
  - Traversal "investigates, diagnoses, and recommends." The customer decides on and executes the remediation. [blog__how-to-monitor-distributed-systems.html.txt]
  - Deployment: "on-premises or BYOC options that keep data inside your environment." [blog__how-to-monitor-distributed-systems.html.txt]
  - A leading global crypto exchange tested Traversal on its own incidents. Across the evaluated incidents Traversal "projected a 40%+ reduction in mean time to recovery" (vendor claim, projection). The post says 95% of that exchange's incident time went to locating signals before a fix could be deployed. [blog__how-to-monitor-distributed-systems.html.txt]
  - Uptime Institute 2026 is cited: 57% of IT and data center respondents said their last major outage (2025 survey) cost over $100,000. [blog__how-to-monitor-distributed-systems.html.txt]

## How Do You Prioritize Which Alerts Are Actually Important?

- Source: `blog__how-to-prioritize-alerts.html.txt`
- Date: not given
- Summary: Thought leadership on alert prioritization: a seven-step framework and outcome metrics. Traversal is mentioned only through a closing call-to-action for "Alert Intelligence."
- Product facts (short):
  - "Alert Intelligence" appears only in the closing call-to-action ("see how Alert Intelligence cuts the false-page tax"). The post does not describe its features. [blog__how-to-prioritize-alerts.html.txt]
  - The post's own framework does not name Traversal features. It says prioritization should be judged on impact, actionability and cause. [blog__how-to-prioritize-alerts.html.txt]
  - Stated costs (cited from ITIC 2024): average hourly downtime exceeds $300,000 for over 90% of mid-size and large firms; 41% put it between $1M and over $5M. [blog__how-to-prioritize-alerts.html.txt]

## Incident Management in the Age of AI: How AI SRE Changes the Equation

- Source: `blog__incident-management-how-ai-sre-changes-equation.html.txt`
- Date: not given
- Summary: Thought leadership arguing that AI SRE shifts incident management from reactive response to continuous investigation and prevention.
- Product facts (short):
  - Claims of what an AI SRE does: investigates continuously, finds conditions that cause failures, and "increasingly, remediate[s] continuously" (described as the direction, not a stated feature). [blog__incident-management-how-ai-sre-changes-equation.html.txt]
  - Requirements listed for an AI SRE: "a durable understanding of how systems are structured and behave over time" and "the ability to run thousands of investigations in parallel." [blog__incident-management-how-ai-sre-changes-equation.html.txt]

## What Do Incident Management Platforms Look Like in the Age of AI?

- Source: `blog__incident-management-platforms-in-the-age-of-ai.html.txt`
- Date: not given
- Summary: Separates incident management platforms (coordination) from AI SRE (causal diagnosis). It states Traversal is an AI SRE and "is not an incident management platform vendor in the coordination-tool sense."
- Product facts (short):
  - Positioning: Traversal "is an AI SRE." It is meant to sit alongside an incident management platform and "feeds conclusions into that room." [blog__incident-management-platforms-in-the-age-of-ai.html.txt]
  - Comparison table of "Incident management platform" vs "AI SRE" on primary job, core questions, typical AI features, success signal and evaluation lens. Purely positioning; no product detail beyond that. [blog__incident-management-platforms-in-the-age-of-ai.html.txt]
  - Named AI features of incident platforms (not Traversal features): correlation-based alert grouping, suggested severity and responders, auto-created channels, drafted stakeholder updates, draft postmortems. [blog__incident-management-platforms-in-the-age-of-ai.html.txt]

## Inside Traversal's Architecture: What It Takes to Find Root Cause at Scale

- Source: `blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt`
- Date: not given
- Summary: The main architecture post. It describes five layers: Agentless Data Capture, Causal Indexer, Knowledge Bank, Production World Model and Causal Search Engine.

### Architecture overview

- Five layers, named in this order in the post: Agentless Data Capture™, Causal Indexer™, Knowledge Bank™, Production World Model™, Causal Search Engine™. The page's closing tag is "Agentic Architecture." [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- The post's design rule: each layer removes a constraint that would otherwise limit the layer above it. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]

#### Agentless Data Capture™

- Connects first over read-only APIs. It captures: tribal knowledge and incident history; time-series metadata and error/warning logs; the telemetry pipeline (MELT); code, infrastructure and deploys. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Nothing installed on hosts: no sidecars or agents. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Sources named as examples: Datadog, Splunk, an internal data lake. Each source is parsed in its native schema. Topology is inferred from the telemetry. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Two capture modes: continuous, event-driven push, plus on-demand pull. A deploy "lands in the model within seconds of shipping." Push keeps live query volume low during incidents, when rate limits are contended. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]

#### Causal Indexer™

- Continuously extracts causal dependency structure between entities from raw MELT data, "at the source, before anything reaches an inference step." [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Routine in-baseline activity collapses to a pattern, a count or a statistical baseline. Deviating activity is kept at full fidelity together with the dependency edges to upstream changes. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Footprint: "as much as 1,000x smaller" (vendor claim). Example given: a petabyte distilled to a terabyte, still answering "how many errors between 2:47 and 2:53, and what upstream change correlates" as a queryable fact. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Contrasted with sampling, which the post calls "lossy at the data-point level and blind at the relationship level" (for example 1,000:1 sampling). The post does not say how the Causal Indexer decides what is routine. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]

#### Knowledge Bank™

- Four surfaces in one workspace: Skills (shape investigation steps), Documentation (retrieved mid-investigation), Memories (from prior incidents), and the auto-generated Traversal Wiki. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- A correction is "reconciled against existing evidence and prior notes, and propagates across the Production World Model." Traversal can propose durable knowledge from a live investigation. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Example given: an engineer leaves a note on an entity saying a nightly batch job explains an elevated error rate. The note is shown to the team and used in later investigations. The post says Knowledge Bank is optional: "Skip it and Traversal still reasons from telemetry and code alone." [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]

#### Production World Model™

- A single, continuously updated representation of the whole production environment. No "application-boundary silos": a chain from frontend to microservices to third-party API to database is one connected structure. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Rebuilds itself from telemetry and code, so it is "most accurate exactly when accuracy matters most: during an incident, after a recent change." [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]

#### Causal Search Engine™

- Searches the Production World Model in parallel. Each hypothesis is tested against dependency structure, timing constraints and propagation patterns. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Claims (vendor claims): "Over 1,000 hypotheses are evaluated at once"; root cause pinpointed "across 10+ hops and 100M+ entities"; "false positive rate under 1%." [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Output: "a single diagnosis with an evidentiary chain and a proposed remediation path, delivered in minutes." [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]

### Other claims in this post

- This post gives the "1,000 hypotheses at once" and "under 1% false positive" numbers only. It does not give the 82% accuracy figure that other posts attribute to Traversal. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]

## How to Instrument Systems and Filter MELT Data for AI SRE

- Source: `blog__instrument-and-filter-melt-for-ai-sre.html.txt`
- Date: not given
- Summary: Mostly generic guidance on MELT (metrics, events, logs, traces), sampling and correlation. It ends with the Traversal architecture as the answer to the "completeness vs cost" paradox and with customer claims.
- Product facts:
  - Traversal is "agentless, sidecarless, read-only, and runs entirely in the customer's environment." [blog__instrument-and-filter-melt-for-ai-sre.html.txt]
  - "No extensive tuning required and no forward-deployed engineering army needed." Customers "typically see results in under two weeks." (vendor claim) [blog__instrument-and-filter-melt-for-ai-sre.html.txt]
  - Accuracy claim: "Across customers operating at petabyte scale, Traversal delivers 82%+ accurate root causes in under 5 minutes on average." (vendor claim) [blog__instrument-and-filter-melt-for-ai-sre.html.txt]
  - American Express: Traversal "ingests 250 billion+ logs per day and delivers 85%+ improvement in MTTR (mean time to resolve) and MTTD (mean time to detect)." (vendor claim) [blog__instrument-and-filter-melt-for-ai-sre.html.txt]
  - Company claim: "the first and only AI SRE validated within the Fortune 100." Founders from MIT, Columbia, Berkeley and Cornell (AI researchers and professors). [blog__instrument-and-filter-melt-for-ai-sre.html.txt]
  - Product components restated: Agentless Data Capture (no agents or sidecars), Causal Indexer ("distills production data up to 1,000:1 without causal signal loss"), Production World Model, Knowledge Bank, Causal Search Engine ("reasons across 10+ hops"). [blog__instrument-and-filter-melt-for-ai-sre.html.txt]
  - Generic advice the post gives for sampling (not Traversal features): keep 100% of errors and slow requests; keep traces whole or drop them whole; tail-based sampling; retention tiers 7 days full, 30 days hourly, 1 year daily aggregates. [blog__instrument-and-filter-melt-for-ai-sre.html.txt]
  - Grafana 2025 Observability Survey: 95% of teams use metrics, 87% logs, 57% distributed traces. Grafana 2026 survey: top concerns are complexity and overhead (38%), signal-to-noise (34%), cost (31%). [blog__instrument-and-filter-melt-for-ai-sre.html.txt]

## Introducing Actions: Putting Traversal's Findings to Work

- Source: `blog__introducing-actions-putting-traversals-findings-to-work.html.txt`
- Date: Nov 25, 2026
- Authors shown: Diane Yang (Founding Product Designer), Thomas Hlebowicz.
- Summary: Launch of Actions. Traversal can carry findings into engineering tools, with a per-action policy of automatic, approval required or blocked. It is part of "Enterprise Controls."

### Launch details

- Named "Actions," "part of our new Enterprise Controls." [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
- Launch statement: "Traversal can now carry its findings into the tools where engineering work gets done, with your organization deciding what runs autonomously, what requires human approval, and what stays off-limits." [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]

### Action types named in the post

| Tool | Action named | Notes | Source |
|---|---|---|---|
| GitHub or GitLab | Prepare a fix: open a pull request with evidence and reasoning | Merge stays with an engineer | [blog__introducing-actions-putting-traversals-findings-to-work.html.txt] |
| PagerDuty, ServiceNow | Keep incident records up to date as the investigation progresses | Example: ServiceNow incident updated automatically | [blog__introducing-actions-putting-traversals-findings-to-work.html.txt] |
| Linear | Drive follow-up work: file issues with context | Example: a regression-test issue filed with evidence | [blog__introducing-actions-putting-traversals-findings-to-work.html.txt] |
| Grafana | Improve observability: silence a noisy alert, or create a dashboard | Triggered when an incident reveals a visibility gap | [blog__introducing-actions-putting-traversals-findings-to-work.html.txt] |

### Policy per action

- Three policy values: **Automatic** (Traversal runs without human intervention), **Approval required** (Traversal proposes, waits for a person), **Blocked** (not permitted). [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
- Set "for each action." Preparing a fix is treated as different from deploying one. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
- Some decisions "always stay with people": merging a pull request is the engineer's job. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
- When approval is required, Traversal asks "in Slack, Microsoft Teams, or the Traversal web app." [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]

### Audit

- Every action taken or proposed is recorded with: who requested it, who approved it (where applicable), and what happened. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
- Activity can be reviewed "alongside changes to access and policies," and "export the record for internal reviews and audits." [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]

### Worked example (illustrative scenario in the post)

1. Team configures Traversal to prepare fixes and update incident records automatically, but require human approval to resolve incidents. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
2. Checkout failures for multi-item carts. An incident is declared; the team's "Incident Worker" starts investigating. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
3. Traversal traces the failure to a recent code change that builds checkout requests incorrectly for multi-item carts. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
4. Per policy, Traversal updates the ServiceNow incident and opens a GitHub PR with the fix and supporting evidence. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
5. The on-call engineer approves; the change is merged and deployed through the team's normal workflow. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
6. Traversal checks that checkout error rates are back to normal, then asks for approval in the incident thread to resolve. After approval it resolves the ServiceNow incident. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
7. Traversal files a Linear follow-up issue for regression test coverage of multi-item carts. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]

## Introducing Agentless Data Capture™: See Everything, Install Nothing

- Source: `blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt`
- Date: not given
- Summary: Explains the three requirements of an AI SRE data layer: read-only agentless access, schemaless reading, and push-based ingestion that avoids rate limits. It names Agentless Data Capture as meeting all three.

### Requirements and how they are met

1. **Read-only, agentless.** No agents on hosts, no sidecars. Security teams keep their own controls: "which query types are permitted, and what rate limits govern them, are configurable." [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
2. **Schemaless.** Each source is read in its own schema. Traversal "has built proprietary technology" for this. Topology is inferred from telemetry. Uploaded runbooks and docs are folded in through Knowledge Bank as "a last-mile refinement layer, not a prerequisite to deploy." [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
3. **Push, not only pull.** Pull = on-demand synchronous queries (most AI SRE tools). Push = continuous, event-driven stream through "a Kafka topic, a log forwarder, a streaming pipeline." Traversal "runs both patterns, but push is where the architectural advantage really compounds." [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- The push example: "A deploy to the checkout service... lands in the Production World Model... within seconds of shipping." [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- Traversal "isn't holding a second copy of your raw observability data." It keeps the distilled signal current. [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- Pull-only example in the post: a 2:47 AM incident where a tool queries Datadog for error rate, GitHub for deploys and PagerDuty for history. This is an illustration of a generic pull tool, not a stated Traversal integration list. [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]

### Customers stated in the post

- PepsiCo gave Traversal "more than 15,000 alerts a day, with no agent deployed anywhere in their environment." (vendor claim) [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- American Express runs it "across 250 billion log lines a day, read-only." (vendor claim) [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- "Traversal is deployed across the Fortune 500." (vendor claim; see the Fortune 100/500 contradiction below) [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- Security reviews "take days instead of quarters" (claim). [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]

## Introducing Causal Search Engine™: Because Correlation isn't Causation!

- Source: `blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt`
- Date: not given
- Summary: Launch-style explainer for the Causal Search Engine. It contrasts correlation (what moved together) with causation (what caused what) and names customer results.

### Product facts

- Described as "an agentic system that investigates your production environment" by "evaluating thousands of hypotheses in parallel." It is said to run "roughly 10,000 analytical tests in the time a standard API-driven approach manages 100." [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]
- Output: "a single, causally consistent diagnosis with evidence and a remediation path," not "a ranked list of anomalies." [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]
- Each hypothesis is tested "against your system's actual dependency structure, timing constraints, and propagation patterns." [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]
- Coverage argument: a complex incident may have "hundreds or thousands of plausible explanations." Sequential tools "evaluate them one at a time." [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]
- Layering: the Production World Model is "perception." The Causal Search Engine is "the decision engine that reasons over" it. Knowledge Bank is named as one input. [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]
- Product family named: "Alert Intelligence" applies the reasoning "across your entire alert stream: triaging thousands of signals in real time, distinguishing symptoms from causes." [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]
- Term used for the full capability: "self-driving production: autonomous detection, investigation, diagnosis, and remediation." [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]

### Customer results stated in this post (vendor claims)

- Pepsi: "over 15,000 alerts per day"; Alert Intelligence "turned that volume into actionable understanding." [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]
- A Fortune 100 financial services company: "82% RCA accuracy and a 32% reduction in MTTR, with Traversal reasoning over 250 billion logs per day." [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]
- Note: the post does not name this company. Compare the American Express MTTR figure (85%+) in other posts (see Contradictions).
- Link text "Read more on why DIY AI SRE fails here" is present, but the target page is not in this folder. [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]

## Bring Traversal to Every Team, on Your Terms: Introducing Fine-Grained (FGA) and Role-Based Access Controls (RBAC)

- Source: `blog__introducing-fga-rbac.html.txt`
- Date: Nov 25, 2026
- Authors shown: Diane Yang (Founding Product Designer), Thomas Hlebowicz.
- Summary: Launch of fine-grained access control (FGA) and role-based access control (RBAC) as the base of "Enterprise Controls." RBAC decides what a user can do in Traversal. FGA decides which systems and data the user, and the agent acting for them, can reach.

### Role-based access control (RBAC)

- Roles: "Manage what users are permitted to do within Traversal based on their assigned roles." Example personas: an on-call engineer (investigates incidents), an engineering leader (reviews investigations), an administrator (manages integrations, users and access). [blog__introducing-fga-rbac.html.txt]
- Groups: "Organize users and service accounts into groups, and manage roles, integration access, and usage limits through those groups." [blog__introducing-fga-rbac.html.txt]
- New role: **Read-only Member**. Lets "engineering leaders, auditors, and partner teams follow investigations without running them." [blog__introducing-fga-rbac.html.txt]
- Named role labels in the post: "Read-only Member" (the only named role). Other role names are not given. [blog__introducing-fga-rbac.html.txt]

### Fine-grained access control (FGA)

- Governs access "at the integration level," for users, service accounts, and the Traversal agent acting for a user. [blog__introducing-fga-rbac.html.txt]
- Integration access can be granted to "individual users, service accounts, or groups." [blog__introducing-fga-rbac.html.txt]
- Admins manage integration-level access "directly from the Integrations page." [blog__introducing-fga-rbac.html.txt] (screenshot caption: "Admins can manage integration-level access directly from the Integrations page, granting access to specific users, service accounts, or groups")
- Agent behaviour: "When a user asks Traversal to investigate, the agent operates within the integration access granted to that user." [blog__introducing-fga-rbac.html.txt]
- Shared channels and Workers each run under "their own dedicated service account." The systems reachable depend on the channel's or Worker's purpose "rather than by whoever happened to ask." [blog__introducing-fga-rbac.html.txt]

### Worked example (illustrative)

- Checkout latency spikes; on-call asks Traversal in the incident channel. The channel has a dedicated Incident Worker under a service account granted access to payment integrations. In another channel without that access, Traversal can still investigate checkout but cannot query the restricted payment systems. [blog__introducing-fga-rbac.html.txt]
- The root cause in the example: "a deploy that morning shrank a connection pool." [blog__introducing-fga-rbac.html.txt]
- A Read-only Member can follow the investigation without being able to run one. [blog__introducing-fga-rbac.html.txt]

### Positioning

- "Least privilege" applied to people and AI agents. Organizations can start with one team and expand. [blog__introducing-fga-rbac.html.txt]

## Knowledge Bank™ 2.0: See What Traversal Has Learned

- Source: `blog__introducing-knowledge-bank-tm-2-0.html.txt`
- Date: not given
- Authors shown: Brandon Kwintner, Thomas Hlebowicz.
- Summary: Next generation of Knowledge Bank. It makes Traversal's learning visible, lets users correct it with notes, and sets out how human input and generated knowledge are gated.

### Four parts in one workspace

| Part | What it is | Who can edit | Source |
|---|---|---|---|
| Traversal Wiki | Auto-generated wiki, continuously refreshed from systems and code | View only; users can inspect and annotate, not edit | [blog__introducing-knowledge-bank-tm-2-0.html.txt] |
| Skills | Shape the steps Traversal takes in an investigation | Users can create or upload; live immediately | [blog__introducing-knowledge-bank-tm-2-0.html.txt] |
| Uploaded Documentation | Adds facts and context Traversal can use | Users upload; live immediately | [blog__introducing-knowledge-bank-tm-2-0.html.txt] |
| Memories | Context Traversal picked up during investigations | Users review | [blog__introducing-knowledge-bank-tm-2-0.html.txt] |

- Navigation: "a familiar file-system model," with the four parts "in one organized workspace." [blog__introducing-knowledge-bank-tm-2-0.html.txt]

### Notes, corrections and gating

- A user leaves a note on a piece of generated knowledge. The note is visible in context and "folded into Traversal's understanding and weighed against everything else it knows." [blog__introducing-knowledge-bank-tm-2-0.html.txt]
- Team-authored content (file, runbook, instruction, note) "is available to Traversal for retrieval right away." Its automated refresh process later "incorporates uploaded files and corrections into its generated knowledge." [blog__introducing-knowledge-bank-tm-2-0.html.txt]
- Traversal can propose durable knowledge from a live investigation: "a note on an existing entity, or a new file." Human review and approval come before it takes effect. [blog__introducing-knowledge-bank-tm-2-0.html.txt]
- Knowledge Bank is optional: "If you never open it, Traversal still works." No runbooks or markdown are required. [blog__introducing-knowledge-bank-tm-2-0.html.txt]

### Other facts

- Knowledge Bank is reached from the workspace; the original post says "the Settings section of your Traversal workspace." [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt] (the 2.0 post does not state a location)
- Knowledge Bank is "part of the Production World Model." Every investigation adds to what Traversal knows. [blog__introducing-knowledge-bank-tm-2-0.html.txt]

## Introducing Production World Model™: An AI-Readable Model of Your Entire Production Environment

- Source: `blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt`
- Date: not given
- Summary: Product explainer for the Production World Model (PWM): a continuously updated, machine-readable model of the whole production environment, with four layers of content.

### Contents (four layers, per the post)

- **Behavioral baselines**: "what normal looks like for every entity." Recalculated continuously. Example: a 200ms response may be normal at 2 PM and anomalous at 2 AM. Described as "living statistical models," not static thresholds. [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- **Dependency relationships**: "the ones that actually exist in production right now, mined automatically from your telemetry and code." New services or changed integrations are reflected "in the next update cycle." [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- **Change context**: "deployments, configuration changes, infrastructure modifications." Surfaced "and connected to the impact" when something breaks. [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- **Tribal knowledge**: "debugging heuristics, service criticality, or runbooks." Captured two ways: automatically from investigations, and through Knowledge Bank. [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]

### How it is built (three points in the post)

- **Agentless by design**: no new agents, sidecars or pipelines. [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- **Recompressed for machine reasoning**: raw telemetry is recompressed "into a structured, indexed form optimized for machine consumption." [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- **Self-maintaining**: "continuously rebuilds itself from the ground truth of your telemetry and code." New services are discovered; changed dependencies are remapped. "Continuous mining, indexing, and updating runs as a fundamental property of the system." [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]

### Scale and related products

- "Millions of entities." Validated "at petabyte scale across the Fortune 100." [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- Causal Search Engine searches the model: "roughly 10,000 parallel analytical tests in the window where a traditional approach manages 100." [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- **Alert Intelligence**: "a long-running agentic system which applies that reasoning continuously across your entire alert stream." [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- The model captures topology "across application boundaries" (no silos). [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]

## Introducing Traversal for Microsoft Teams

- Source: `blog__introducing-traversal-for-microsoft-teams.html.txt`
- Date: not given
- Summary: Launch of the Traversal AI SRE agent (called Traversal Workers) in Microsoft Teams, on the same platform as the Slack version.

### Behaviour

- "Mention @Traversal in a channel" to get the full AI SRE agent: root cause through postmortem. [blog__introducing-traversal-for-microsoft-teams.html.txt]
- Workers "automatically join any new incident channel in Teams and start working the moment it's in the room." Nobody has to add or trigger them. [blog__introducing-traversal-for-microsoft-teams.html.txt]
- Workers "err toward silence": they post only when findings are worth the room's attention. They tag the right people "instead of paging everyone." [blog__introducing-traversal-for-microsoft-teams.html.txt]
- Keeps its read on the incident current as the picture changes, rather than posting once. [blog__introducing-traversal-for-microsoft-teams.html.txt]
- Streams its reasoning as it investigates. Replies in threads. [blog__introducing-traversal-for-microsoft-teams.html.txt]
- On incident close: a draft postmortem in the channel with "timeline, root cause, prevention suggestions." [blog__introducing-traversal-for-microsoft-teams.html.txt]

### Setup and scope

- "A Teams admin installs the Traversal bot into your tenant." [blog__introducing-traversal-for-microsoft-teams.html.txt]
- "Traversal captures data only from the channels and conversations where the bot can be used." [blog__introducing-traversal-for-microsoft-teams.html.txt]
- Full setup and data-handling details: "in our Microsoft Teams security documentation." That document is not in this folder. [blog__introducing-traversal-for-microsoft-teams.html.txt]
- Existing Slack customers: "Traversal already lives in Slack and writes into ServiceNow." [blog__introducing-traversal-for-microsoft-teams.html.txt]
- The chat layer is "platform-agnostic." Both Slack and Teams run "one shared foundation." The same integrations are investigated. [blog__introducing-traversal-for-microsoft-teams.html.txt]

## Introducing Traversal MCP: Production Intelligence Inside Your AI Interface

- Source: `blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt`
- Date: not given
- Summary: Launch of Traversal MCP, which brings production investigation into AI coding tools through the Model Context Protocol. It has a developer-driven mode and an autonomous mode.

### Two modes

1. **Developer-driven**: the engineer invokes Traversal "directly inside the conversation" in a tool such as Claude Code. Claude Code's codebase context lets Traversal's findings correlate with the code. "The developer and Claude steer the investigation together." [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
2. **Autonomous**: Traversal "continuously processes and enriches your production data in the background," so when an alert fires "there's already a diagnosis." [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]

- Interfaces named in the post: Claude Code, Cursor, ChatGPT. Named as the places engineers already work. [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
- Screenshot caption: "A real Traversal investigation inside Claude Code." [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]

### Output and architecture

- Findings come back as "structured output you can act on, ranked hypotheses with the evidence and the components they point to." [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
- Built on the Production World Model and the Causal Search Engine. The engine goes "often 10 or more hops out" and "runs roughly 10,000 analytical queries in parallel, in the time an older approach gets through a few hundred." [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
- Telemetry path: captured by Agentless Data Capture, re-indexed by the Causal Indexer. [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]

### Code generation and feedback loop

- Production context can be used "before any incident happens": generated code is written against "your real topology, your dependencies, the baselines, what changed recently." (Described as the intended effect; no feature detail.) [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
- Every investigation feeds back into the Production World Model, which "is the same model your code gets generated against." [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]

### Gaps

- The post says a comparison table lines up MCP servers "by what they actually do during an investigation." The table content is not in the text. [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
- No tool names, MCP method names, auth or install steps are given. [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]

## Knowledge Bank™: Closing the Gap Between Data-Driven AI and Tribal Knowledge

- Source: `blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt`
- Date: not given
- Author: Eric Schwartz, Product Manager
- Summary: The original Knowledge Bank design post. It explains three input channels (implicit learning, in-session feedback, manual items), knowledge item fields, and the multi-stage retrieval design.

### Three capture channels

1. **Automated (implicit) learning**: Traversal learns when users redirect an investigation (for example, logs to traces). "After each investigation, a background process analyzes the conversation" to extract customer-specific insights. Generic insights are filtered out. Learned items appear in Knowledge Bank for review, edit or removal. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
   - Example kept: "Querying logs by request_id is effective for tracing requests through middleware services." Example filtered: "tools work better with specific time ranges." [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
2. **In-session feedback**: after any investigation the user can say what Traversal got right, what it missed, and what to do next time. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
3. **Runbooks and custom context**: "upload a PDF, paste text, or write instructions in a simple form." [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]

### Knowledge item fields

| Field | Required | Description | Source |
|---|---|---|---|
| Title | yes | Name of the item | [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt] |
| Instruction | yes | Free-form text | [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt] |
| Use when | no | Applicability hint | [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt] |

- Examples in the post: check the third-party payment processor status page first for "payments" alerts; start with the connection pool dashboard for DB connection errors; deprioritize staging alerts unless they correlate with a release. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]

### Retrieval design

- Multi-stage retrieval for large Knowledge Banks ("hundreds or thousands" of items):
  1. Rapid candidate selection by semantic search, narrowing thousands to a small set. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
  2. Contextual ranking by a ranking model that looks at the current investigation. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
  3. Offline optimization: embedding generation and similarity indexing run ahead of time. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- The first approach (pairwise comparison) had computational cost that "grows quadratically with the number of knowledge items." [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- Network-aware learning: guidance about one service "informs how it reasons about connected services" through the topology. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- When a knowledge item is used, "it is explicitly surfaced in the UI." [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]

### Planned (the post's "What's Next")

- Bulk upload: "hundreds of documents at once" to generate knowledge items automatically. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- Enterprise governance: permissioning, approval workflows, review cycles for who can create, edit or publish items. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- Pre-publish feedback: AI feedback on how an item affects accuracy and whether it conflicts with existing items. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- Knowledge effectiveness reporting: which items are used and how they affect accuracy over time. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]

### Access

- "Access Knowledge Bank™ in the Settings section of your Traversal workspace." [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]

## Launch: Seed and Series A (Sequoia and Kleiner Perkins)

- Source: `blog__launch-announcement.html.txt`
- Date: not given
- Summary: Launch out of stealth with a $48M seed and Series A, and the first customer and accuracy claims.

### Funding and founders

- "$48M seed and Series A funding rounds, led by Sequoia and Kleiner Perkins, with participation from NFDG and Hanabi." [blog__launch-announcement.html.txt]
- Founders named in the sign-off: Anish Agarwal, Raj Agrawal, Raaz Dwivedi, Ahmed Lone. Roles are not given here. Other posts give Anish Agarwal as CEO, Raj Agrawal as Chief Scientist and Raaz Dwivedi as CTO. [blog__launch-announcement.html.txt], [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- Founding team described as "Columbia and Cornell professors, an MIT-trained researcher, and a Citadel Securities trader." [blog__launch-announcement.html.txt]

### Launch claims

- Market claims (vendor): downtime costs enterprises "$400 billion annually and up to $1 million per hour during major incidents." Engineers "spend up to 30% of their on-call time" firefighting. [blog__launch-announcement.html.txt]
- "Today's observability tools represent the second-largest software expense after cloud computing." (vendor claim) [blog__launch-announcement.html.txt]
- Customers named as deployed in "mission-critical environments": Digital Ocean, Eventbrite, Cloudways, and "some of the largest financial institutions in the Fortune 100." [blog__launch-announcement.html.txt]
- Accuracy: "we're seeing >90% accuracy on hundreds of high-impact incidents." (vendor claim; contradicts later "82%+" figures, see Contradictions.) [blog__launch-announcement.html.txt]
- Deployment: "allowing for read-only access to their data and flexible on-premise deployments." [blog__launch-announcement.html.txt]
- "Even outside of incidents, Traversal acts as an AI-powered 'health check,' proactively preventing problems before they escalate and de-noising countless alerts." [blog__launch-announcement.html.txt]
- Named DigitalOcean quote from Bratin Saha, Chief Product and Technology Officer, linked from the post (quote body not in the file). [blog__launch-announcement.html.txt]
- Product stated: "autonomously troubleshoots, remediates, and even prevents the most complex production incidents." Traversal "traverse[s] massive datasets, orchestrate[s] tool calls, and pinpoint[s] true root causes." [blog__launch-announcement.html.txt]

## Traversal Expands Leadership to Scale Its AI SRE Platform

- Source: `blog__leadership-announcement.html.txt`
- Date: not given
- Summary: Announces six senior hires across go-to-market and engineering. It restates the company's phases, customers and core technology.

### Hires named

| Name | Role | Source |
|---|---|---|
| Jim Cavanaugh | SVP of Worldwide Sales | [blog__leadership-announcement.html.txt] |
| Ryan Powers | SVP of Marketing | [blog__leadership-announcement.html.txt] |
| Patrick Wade | VP of Worldwide Field Engineering | [blog__leadership-announcement.html.txt] |
| Scott Gorman | Regional Director of East Coast Sales | [blog__leadership-announcement.html.txt] |
| Michael Kowal | Regional Director of West Coast Sales | [blog__leadership-announcement.html.txt] |
| Maxime Petazzoni | Head of Engineering | [blog__leadership-announcement.html.txt] |

- Prior employers mentioned for the group: Cribl (dozens to thousands of customers), Redis (tens of millions to hundreds of millions in ARR), SignalFx and Splunk APM. [blog__leadership-announcement.html.txt]

### Company facts stated

- Three phases in 24 months: "research, validation, and production proof." [blog__leadership-announcement.html.txt]
- Customers named as running it: American Express, Pepsi, DigitalOcean, described as "Fortune 500 companies." [blog__leadership-announcement.html.txt]
- "Traversal now live in Fortune 100 environments." Team "more than doubled... over the past two months." [blog__leadership-announcement.html.txt]
- Core technology described as: Production World Model (converts fragmented telemetry to a machine-readable model) and Causal Search Engine (identifies what caused a failure rather than correlating). [blog__leadership-announcement.html.txt]
- Functions described as: "analyze telemetry across an enterprise's entire observability stack, surface clear evidence-backed diagnoses, and autonomously triage alerts, investigate incidents, find root cause, and heal the system." [blog__leadership-announcement.html.txt]
- Describes Traversal as "the frontier lab behind the first and only AI SRE platform validated within the Fortune 100." Backed by Sequoia and Kleiner Perkins. [blog__leadership-announcement.html.txt]

## LLM Benchmarking for In-Context Retrieval and Reasoning in Incident Root Cause Analysis

- Source: `blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt`
- Date: not given
- Summary: How Traversal evaluates LLMs for the late root-cause stage. It covers the method, four factors and results for GPT-5.2 and other frontier models. It is the most detailed evaluation post in this group.

### Evaluation scope

- Stage evaluated: "in-context retrieval and reasoning for incident root cause analysis," late in the pipeline. "A swarm of agents has narrowed the search space from billions of telemetry signals to a focused candidate set on the order of hundreds." The model gets the incident description and that subset, and must pick the evidence and state the root cause. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Data: real production incidents from customer deployments, including PII handling and privacy controls. Public benchmarks are called infeasible for this domain. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Grading: each model's diagnosis was judged against "what senior SREs ultimately determined," not by syntactic comparison. Traversal SRE researchers and customer SREs manually validated a random sample. Then an LLM judge was used at scale. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]

### Four factors

1. **Accuracy**: "non-negotiable," but hard to define for RCA.
2. **Speed**: latency compounds in incidents.
3. **Token count**: larger context means more telemetry without truncation, but more latency and cost.
4. **Comprehensiveness**: answers must be citation-backed and contextualized. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]

### Models and results

- Models evaluated: GPT-5, GPT-5.1, Opus-4.5, Sonnet-4.5, and GPT-5.2 (with reasoning variants). Gemini was excluded in the GPT-5.2 round "due to rate limiting issues." [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Overall winner: **GPT-5.2-default**, "combining higher diagnostic accuracy with practical latency." [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- GPT-5.1: "very fast," but GPT-5.2 "consistently produced better root cause analyses." [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Within GPT-5.2: a reasoning-depth accuracy/latency trade-off curve. Medium reasoning "narrowly led on aggregate score." Lower-reasoning variants were faster and won more individual incidents. Higher-reasoning variants were "less practical for live incident response." [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- GPT-5.2-none vs GPT-5.2-med: similar accuracy; GPT-5.2-none "responded nearly twice as fast on average." [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Across generations: more reasoning depth "did not meaningfully improve the accuracy" but "consistently increased response time." [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- No numeric accuracy, latency or token figures are given in the post. Which model production uses is not stated. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]

### Other

- Quote from Marc Manara, Head of Startups at OpenAI, praising the evaluation approach and noting GPT-5.2 was assessed. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Process: a dedicated evaluation team; "vibe eval" was replaced by a multi-dimensional framework that treats each new model release as a rerun of the same benchmark. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]

## Managing Production Incidents in Slack: Coordination is Not Diagnosis

- Source: `blog__managing-production-incidents-in-slack.html.txt`
- Date: not given
- Summary: How to run incidents in Slack (six steps, general guidance), and the Traversal for Slack and Incident Worker features that add diagnosis to that channel.

### Traversal for Slack

- Starts or joins the incident channel "the moment something breaks, or investigates when someone @mentions it." [blog__managing-production-incidents-in-slack.html.txt]
- Findings "land in the thread as they are ready." Responders ask follow-ups by tagging @Traversal in the same thread. [blog__managing-production-incidents-in-slack.html.txt]
- Can "pull context from any channel it has been added to." [blog__managing-production-incidents-in-slack.html.txt]
- DigitalOcean example: Traversal joined the channel as it opened and identified the root cause 11 minutes later: "a recent change in a deeply nested service." The team rolled back the PR. (vendor-published account) [blog__managing-production-incidents-in-slack.html.txt]

### Traversal Incident Workers

- "Proactive AI SREs that join incident channels automatically." [blog__managing-production-incidents-in-slack.html.txt]
- Judgment about when to speak: each Worker "errs toward silence." [blog__managing-production-incidents-in-slack.html.txt]
- Live scratchpad: a running scratchpad brings late joiners up to date. [blog__managing-production-incidents-in-slack.html.txt]
- Draft postmortem: "when the incident closes, the scratchpad becomes a draft postmortem with a summary, timeline, root cause, and suggested alerts." [blog__managing-production-incidents-in-slack.html.txt]
- Clear boundaries: "Workers never touch alerting, paging, or routing on their own. Each arrival message includes a one-click remove button." [blog__managing-production-incidents-in-slack.html.txt]
- Surfaces: Workers run in Slack and Microsoft Teams. Responders can also chat with a Worker privately. [blog__managing-production-incidents-in-slack.html.txt]

### Generic guidance in the same post (not product features)

- Naming example: `inc-<id>-<service>`. Severity and owner go in the channel topic. [blog__managing-production-incidents-in-slack.html.txt]
- Roles: incident commander, operations lead, communications lead; a scribe on larger incidents. Only the operations lead changes production. [blog__managing-production-incidents-in-slack.html.txt]
- Pinned state summary: impact, what is ruled out, current lead, next action with owner. Update in place. [blog__managing-production-incidents-in-slack.html.txt]

## Four Pillars of Observability: Understanding MELT (Metrics, Events, Logs, Traces)

- Source: `blog__observability-melt-metrics-events-logs-traces.html.txt`
- Date: not given
- Summary: Generic one-line explainer of metrics, events, logs and traces. The only product statement is that Traversal "connects telemetry, changes, and system context during incident response." [blog__observability-melt-metrics-events-logs-traces.html.txt]

## OpenRCA Isn't Root Cause Analysis — and Why That Matters

- Source: `blog__openrca-isnt-root-cause-analysis-why-that-matters.html.txt`
- Date: not given
- Summary: Critique of the OpenRCA benchmark. It shows three cases where the labelled root cause cannot be recovered from the telemetry, and argues that causation, scale and system structure are outside what benchmarks measure.

### Three cases from the dataset (as the post describes them)

| Case | Injected fault (per the post) | What the post says about the data | Source |
|---|---|---|---|
| Bank 0 | High memory usage for `Mysql02` at 2021-03-04 14:57 | Memory about 98% before, during and after injection. No onset. Described as "not recoverable from the telemetry." | [blog__openrca-isnt-root-cause-analysis-why-that-matters.html.txt] |
| Bank 60 | High disk space usage for `apache01` at 2021-03-09 17:39 | Anomalies in 13 components. `apache01` has fewer anomalies, does not appear in traces, and cannot be placed in the dependency graph. | [blog__openrca-isnt-root-cause-analysis-why-that-matters.html.txt] |
| Bank 47 | High JVM CPU load for `IG01` at 2021-03-04 21:06 | `IG01` and `IG02` show near-identical patterns, and `IG01` latency falls during the incident. Strongest anomalies not in traces. | [blog__openrca-isnt-root-cause-analysis-why-that-matters.html.txt] |

### Argument and product framing

- OpenRCA is "pattern matching over bounded, static telemetry artifacts." Differences listed: GB scale vs petabytes per day; telemetry provided as files; no deployments, config changes or feature flags in the data; weak dependency representation. [blog__openrca-isnt-root-cause-analysis-why-that-matters.html.txt]
- Traversal approach: "constructs a machine-readable model of the production environment," and agents "propose and test hypotheses against explicit constraints." Explanations violating "timing, dependencies, or system behavior are eliminated early." [blog__openrca-isnt-root-cause-analysis-why-that-matters.html.txt]
- Claim: this is an architectural point; models are not the limit. [blog__openrca-isnt-root-cause-analysis-why-that-matters.html.txt]

## ORCA-Bench: How Ready Are Language Model Agents for Oncall?

- Source: `blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt`
- Date: not given
- Authors: Albert Gong, Kyuseong Choi, Abhineet Agarwal, Jason Schechner, Ryan Huang, Raj Agrawal, Anish Agarwal, Raaz Dwivedi, with Columbia University and Cornell Tech (per the post). Written by "Traversal's AI Research Team."
- Summary: Summary of a public benchmark, ORCA-bench, for AI agents on production root cause analysis. Reports low accuracy for frontier models and identifies failure modes.

### Benchmark design

- Live OpenTelemetry-instrumented e-commerce application: **19 microservices in 13 programming languages**. Over six days it generates "more than 50GB of production telemetry." [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
- Agents use the same interfaces as engineers: **Prometheus, Jaeger, OpenSearch, Grafana**. Also full source code. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
- **1,079 production RCA tasks.** Varied dimensions: report specificity (precise to vague "users are reporting site issues"); detection delay (minutes to many hours); concurrent failures (isolated, cascading, overlapping); control tasks with no injected failure. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
- Ground truth curated and validated by expert SREs. Scoring checked against independent human annotation, described as "near-perfect agreement." [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
- Claimed prior-benchmark gap: most omit at least one of (a) live observability interface, (b) telemetry from a running system, (c) source code. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]

### Results (five frontier models, unnamed in the post)

1. Overall: even at medium difficulty, the strongest model identified every root cause in **25.3%** of incidents. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
2. Vague reports: on the hardest tasks, the best model reached **10%**. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
3. Source code: removing code access reduced accuracy for every model by **9 to 16 percentage points**, and hallucination generally rose. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
4. Symptoms vs causes: agents often named the most visible downstream symptom instead of the upstream origin. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
5. Hallucination: the weakest model proposed an implausible root cause in "roughly 40%" of investigations. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]

- The post says real performance is likely lower, because the benchmark uses a public codebase, runs one incident at a time, and starts with no organizational context. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
- Traversal's stated use: the benchmark is one part of its evaluation infrastructure for "continuous regression testing, architectural evaluation, model comparisons, and post-training experiments." [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
- The paper download link is present; its content is not in this folder. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]

## Outage or Cyberattack? How to Triage a Major Outage in the First Hour

- Source: `blog__outage-or-cyberattack-triage.html.txt`
- Date: Nov 25, 2026 (printed at the end of the page; the events it covers are 12 to 17 November 2026)
- Summary: Guidance for telling an internal fault from an attack in the first hour, using the November 2026 outage cluster as the example. It contains Traversal Incident RCA claims and customer examples.

### Product facts

- Traversal's "Incident RCA" is "evidence-backed Incident RCA, which is dependency-aware and change-aware." It "tests internal-fault hypotheses against your production changes and dependencies during a live outage." [blog__outage-or-cyberattack-triage.html.txt]
- The Production World Model "keeps a continuously updated causal model of services, dependencies and changes." The Causal Search Engine "tests hypotheses across multi-hop dependencies." [blog__outage-or-cyberattack-triage.html.txt]
- Accuracy (vendor claim): "Across enterprise customers, Traversal delivers 82%+ accurate root causes in under five minutes on average." [blog__outage-or-cyberattack-triage.html.txt]
- **Alert Intelligence**: "triages alerts automatically and reduces noise. PepsiCo autonomously triages 500,000+ alerts per month with Alert Intelligence." (vendor claim) [blog__outage-or-cyberattack-triage.html.txt]
- Cloudways example (vendor claim): a WordPress site slowed with 502 and 524 errors. Traversal identified abusive IPs overwhelming the site, proposed blocking them and restarting affected services. Remediated end to end "in under 5 minutes, versus the 60 to 90 minutes Cloudways Support normally spent." The post calls it a single-site slowdown, not a major outage. [blog__outage-or-cyberattack-triage.html.txt]
- The post says the incident commander makes the security escalation call. Traversal is not described as making that decision. [blog__outage-or-cyberattack-triage.html.txt]

### Generic guidance in the post (not product features)

- Three first-hour checks: what changed, whether blast radius stops at a rollout or dependency boundary, whether adversary signals exist. [blog__outage-or-cyberattack-triage.html.txt]
- Uptime Institute 2026 survey: configuration and change management failure cited for **41%** of major network-related outages (n=122). Malicious attack cited for **9%** of the same base. [blog__outage-or-cyberattack-triage.html.txt]
- Cited expert view (Doug Madory, Infoblox): about one in a thousand outages he sees is caused by hackers. [blog__outage-or-cyberattack-triage.html.txt]
- Escalation signals table: privileged-activity anomalies to security operations and identity; outbound data transfer to security operations and network; ransom notes to security operations, IR lead and legal. [blog__outage-or-cyberattack-triage.html.txt]
- Evidence capture before rollback. Standards cited: NIST SP 800-61r3 (April 2025). Public-company disclosure: Form 8-K Item 1.05, four business days from the materiality determination (the post says counsel should confirm). [blog__outage-or-cyberattack-triage.html.txt]
- Table of November 2026 outages as presented in the post (Microsoft 365, Workday, FAA, AWS us-east-1, JPMorgan Chase, United, Apple, NSA). Each row gives approximate duration, stated cause, and who ruled out an attack. The post says every row is an operator statement or preliminary cause, not a final finding. [blog__outage-or-cyberattack-triage.html.txt]

## Proactive vs Reactive AI SRE: What Actually Separates The Two

- Source: `blog__proactive-vs-reactive-ai-sre.html.txt`
- Date: not given
- Summary: Defines "proactive" AI SRE as acting on cause before the alert, and claims Traversal does this. It also sets out Traversal's six-level autonomy model (L0 to L5) and Traversal Workers.

### Autonomy model (product claim)

- "Self-Driving Production defines six levels of autonomy, L0 to L5, modeled on the self-driving car industry." [blog__proactive-vs-reactive-ai-sre.html.txt]
- "Most AI SRE companies sit at L2, with some reaching L3, the single-domain agents where most of the industry stalls." [blog__proactive-vs-reactive-ai-sre.html.txt]
- "Traversal operates at L4 today, running autonomous causal investigation across the full production environment while humans keep control of critical decisions. On its own production it runs at L5, fixing the problem, verifying the fix, and briefing the engineer in the morning." [blog__proactive-vs-reactive-ai-sre.html.txt]
- Each step up "is earned through trust and accuracy." [blog__proactive-vs-reactive-ai-sre.html.txt]

### Workers

- A Worker "joins the Slack or Teams channel and takes point, deciding on its own when to engage." [blog__proactive-vs-reactive-ai-sre.html.txt]
- Continuously captures "channel discussion, live call transcripts, and real-time signals." Posts status, theories and evidence. Loops in engineers "only for decisions that need human judgment." [blog__proactive-vs-reactive-ai-sre.html.txt]
- At close, leaves a draft postmortem with "timeline, root-cause analysis, and prevention suggestions." [blog__proactive-vs-reactive-ai-sre.html.txt]

### Outcomes stated (vendor claims)

- "82% root-cause accuracy with RCA completing in minutes." [blog__proactive-vs-reactive-ai-sre.html.txt]
- "Reduces mean time to resolution (MTTR) by an average of 85%." [blog__proactive-vs-reactive-ai-sre.html.txt]
- Named production customers: American Express, PepsiCo, Capital One. [blog__proactive-vs-reactive-ai-sre.html.txt]
- Example: checkout slowdown shows as payments latency. Traversal "follows the dependency path to a connection pool exhausted by a recent config change." (illustrative) [blog__proactive-vs-reactive-ai-sre.html.txt]

### Safety

- "It can be, when the deployment is agentless, read-only, and runs inside your own environment." [blog__proactive-vs-reactive-ai-sre.html.txt]

### Generic claims in the post (not product features)

- Google SRE book: toil target below 50%, average about 33%, some engineers 80%. DORA 2021: nearly half of teams used none of the modern practices studied. Oxford Economics: unplanned downtime about $600B per year for the Global 2000, about $200M per affected company. IBM ITBench (Feb 2025): agents handled 13.8% of scenarios. [blog__proactive-vs-reactive-ai-sre.html.txt]

### Evaluation checklist in the post

- Five questions for buyers: acts before the alert? reasons about cause? how many hops? continuous and safe in production (read-only, in-environment)? enterprise-scale proof with named customers and numbers? [blog__proactive-vs-reactive-ai-sre.html.txt]


---

# Product facts learned

Grouped by product area. Each fact cites its source file. "Vendor claim" marks figures the vendor states without independent evidence in the folder.

## Company, funding and positioning

### Company and funding

- Launch out of stealth with a $48M seed and Series A, led by Sequoia and Kleiner Perkins, with participation from NFDG and Hanabi. [blog__launch-announcement.html.txt]
- Founders (roles from other posts): Anish Agarwal (CEO), Raj Agrawal (Chief Scientist), Raaz Dwivedi (CTO). Ahmed Lone signs the launch post, with no role given. [blog__launch-announcement.html.txt], [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- Six senior hires announced: Jim Cavanaugh (SVP Worldwide Sales), Ryan Powers (SVP Marketing), Patrick Wade (VP Worldwide Field Engineering), Scott Gorman and Michael Kowal (Regional Directors, East and West Coast Sales), Maxime Petazzoni (Head of Engineering). [blog__leadership-announcement.html.txt]
- Team "more than doubled... over the past two months." [blog__leadership-announcement.html.txt]

### Positioning

- Traversal calls itself an "AI SRE." It describes itself as an AI SRE, not an incident management platform in the coordination sense. [blog__incident-management-platforms-in-the-age-of-ai.html.txt]
- Other self-descriptions: "AI SRE platform validated within the Fortune 100"; "self-driving production"; "the premier AI agent lab for the enterprise." [blog__leadership-announcement.html.txt], [blog__proactive-vs-reactive-ai-sre.html.txt], [blog__launch-announcement.html.txt]
- Core claim: "reliability is not fundamentally an observability problem. It is a causality problem." [blog__instrument-and-filter-melt-for-ai-sre.html.txt]

## Architecture and core modules

Five named layers, in the architecture post's order: Agentless Data Capture, Causal Indexer, Knowledge Bank, Production World Model, Causal Search Engine. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]

### Agentless Data Capture

- Read-only, agentless, schemaless. No agents, sidecars or pipelines on hosts or services. [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- Sources captured: MELT (metrics, events, logs, traces), code, infrastructure, deploy history, incident history, time-series metadata. Examples named: Datadog, Splunk, an internal data lake. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Two ingestion modes: push (event-driven stream, for example a Kafka topic, log forwarder or streaming pipeline) and pull (on-demand query). Push is the one the post says gives the advantage. [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- Security controls: "which query types are permitted, and what rate limits govern them, are configurable." [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- Topology is inferred from telemetry, not mapped by hand. [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]

### Causal Indexer

- Extracts causal dependency structure between entities from raw MELT data, at ingest. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Footprint up to 1,000x smaller, with "none of sampling's information loss" (vendor claim). Example: a petabyte distilled to a terabyte. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Routine activity becomes pattern, count or baseline. Deviations keep full fidelity and their upstream dependency edges. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]

### Production World Model

- Continuously updated, machine-readable model of the whole production environment. "Millions of entities." [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- Four content types: behavioral baselines (recalculated continuously), dependency relationships (mined from telemetry and code), change context (deployments, config changes, infrastructure changes), tribal knowledge (heuristics, service criticality, runbooks). [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- Crosses application boundaries; no silos. Rebuilds itself continuously, with new services discovered and changed dependencies remapped. [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
- The MCP post says the model captures "your entire production architecture" and is the same model code generation is written against. [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]

### Causal Search Engine

- Runs parallel causal search over the Production World Model. Each hypothesis is tested against dependency structure, timing constraints and propagation patterns. [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]
- Scale (vendor claims): over 1,000 hypotheses evaluated at once; root cause "across 10+ hops and 100M+ entities"; false positive rate under 1%. [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
- Parallel test counts are given in three different ways (see Contradictions). [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt], [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt], [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
- Output: a single causally consistent diagnosis with evidence and a remediation path. The MCP surface returns "ranked hypotheses with the evidence and the components they point to." [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt], [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]

### Knowledge Bank

(Full detail in the post sections above.)

- Four parts: Traversal Wiki (auto-generated, view only), Skills (shape investigation steps), Uploaded Documentation, Memories (from investigations). [blog__introducing-knowledge-bank-tm-2-0.html.txt]
- Knowledge item fields in the original design: Title (required), Instruction (required), Use when (optional). [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- Three input channels: automated learning from investigations (background process; generic insights filtered out), in-session feedback, manual upload or text. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- Human-authored content is available for retrieval right away. Uploads and corrections are later folded into generated knowledge by an automated refresh process. Traversal-proposed knowledge needs human approval before it takes effect. [blog__introducing-knowledge-bank-tm-2-0.html.txt]
- Retrieval: semantic candidate selection, then contextual ranking, with embeddings built offline. Knowledge use is shown in the UI. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- Planned: bulk upload; enterprise governance (permissions, approval workflows, review cycles); pre-publish feedback; knowledge effectiveness reporting. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]

### Autonomy model

- Six levels, L0 to L5, "modeled on the self-driving car industry." Traversal "operates at L4 today" and "on its own production it runs at L5." Most AI SRE companies sit at L2, some at L3. [blog__proactive-vs-reactive-ai-sre.html.txt]

## Investigation, alerts and incident channels

### Causal investigation

- Triggered by alerts, by an incident channel, by a mention, or by a question from the MCP interface. [blog__managing-production-incidents-in-slack.html.txt], [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
- Root cause is delivered "in minutes" (vendor claim: 82%+ accurate, under 5 minutes average). [blog__instrument-and-filter-melt-for-ai-sre.html.txt]
- "Evidence-backed Incident RCA, which is dependency-aware and change-aware." [blog__outage-or-cyberattack-triage.html.txt]
- Autonomous mode: continuous background processing, so a diagnosis is ready when an alert fires. [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]

### Alert Intelligence

- Long-running agentic system that applies causal reasoning across the whole alert stream: triages signals, separates symptoms from causes, surfaces only what needs attention. [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt], [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]
- Named results: PepsiCo, over 15,000 alerts per day; 500,000+ triaged per month (vendor claims). [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt], [blog__outage-or-cyberattack-triage.html.txt]
- Settings, thresholds and configuration are not described in the folder.

### Incident channels: Slack and Microsoft Teams

- Traversal for Slack: starts or joins the incident channel when an incident opens, or when @mentioned. Findings land in the thread. Follow-ups by @Traversal in the thread. Can use context from any channel it has been added to. [blog__managing-production-incidents-in-slack.html.txt]
- Incident Workers (Slack) and Workers (Teams): join new incident channels automatically. Decide when to engage; "err toward silence." [blog__managing-production-incidents-in-slack.html.txt], [blog__introducing-traversal-for-microsoft-teams.html.txt]
- Worker features: live scratchpad for late joiners; draft postmortem on close; one-click remove button on each arrival message. [blog__managing-production-incidents-in-slack.html.txt]
- Teams: "Mention @Traversal in a channel." Replies in threads. Tags the right people. [blog__introducing-traversal-for-microsoft-teams.html.txt]
- Teams install: a Teams admin installs the bot into the tenant. Data is captured only from channels and conversations where the bot is usable. [blog__introducing-traversal-for-microsoft-teams.html.txt]
- Private chat with a Worker is available. [blog__managing-production-incidents-in-slack.html.txt]

### Approval surfaces

- Approval requests go to Slack, Microsoft Teams or the Traversal web app. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
- Resolution of an incident can be gated on approval in the incident thread. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]

## Traversal MCP

- Two modes: developer-driven (invoked inside an AI coding tool such as Claude Code) and autonomous (background enrichment). [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
- Named clients in the post: Claude Code, Cursor, ChatGPT. [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
- Results: structured output, ranked hypotheses with evidence and components. [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
- Not stated: tool or method names, auth, install steps, supported MCP versions. [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]

## Actions and Enterprise Controls

### Actions

| Destination | Action | Source |
|---|---|---|
| GitHub, GitLab | Open a pull request with the fix, evidence and reasoning | [blog__introducing-actions-putting-traversals-findings-to-work.html.txt] |
| PagerDuty, ServiceNow | Update incidents as the investigation progresses; resolve after approval (ServiceNow example) | [blog__introducing-actions-putting-traversals-findings-to-work.html.txt] |
| Linear | File follow-up issues with context | [blog__introducing-actions-putting-traversals-findings-to-work.html.txt] |
| Grafana | Silence a noisy alert; create a dashboard | [blog__introducing-actions-putting-traversals-findings-to-work.html.txt] |

- Policy values per action: Automatic, Approval required, Blocked. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
- Merging a pull request stays with an engineer. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]

### Audit

- Each action records: who requested it, who approved it, what happened. Activity can be reviewed with access and policy changes, and exported. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]

### Access control (RBAC and FGA)

- RBAC: roles define what a user can do in Traversal. New role: Read-only Member (can follow investigations, cannot run them). Other role names are not given. [blog__introducing-fga-rbac.html.txt]
- Groups: users and service accounts can be placed in groups. Roles, integration access and usage limits are managed through groups. [blog__introducing-fga-rbac.html.txt]
- FGA: access is set per integration, for individual users, service accounts or groups. Managed from the Integrations page. [blog__introducing-fga-rbac.html.txt]
- The agent acting for a user inherits only that user's integration access. [blog__introducing-fga-rbac.html.txt]
- Shared channels and Workers run under their own dedicated service accounts. [blog__introducing-fga-rbac.html.txt]

## Evaluations and benchmarks

### Internal LLM evaluation

- Stage tested: late RCA reasoning over a set of hundreds of candidate telemetry signals, given an incident description. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Data: real customer production incidents. Manual validation by Traversal and customer SREs, then an LLM judge at scale. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Four scored factors: accuracy, speed, token count, comprehensiveness. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Models: GPT-5, GPT-5.1, Opus-4.5, Sonnet-4.5, GPT-5.2 family (default, none, med, higher). GPT-5.2-default was the overall winner. Gemini was excluded for rate limits. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Reasoning depth: no meaningful accuracy gain; more latency. GPT-5.2-none was about twice as fast as GPT-5.2-med with similar accuracy. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- The production model choice is not stated in these posts. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]

### ORCA-bench (public benchmark)

- 1,079 RCA tasks on a live 19-service, 13-language OpenTelemetry e-commerce app; over six days, more than 50GB of telemetry; Prometheus, Jaeger, OpenSearch and Grafana interfaces; full source code. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]
- Results: best model 25.3% at medium difficulty; 10% on vague reports; removing source code cost 9 to 16 points; weakest model hallucinated about 40% of the time. [blog__orca-bench-how-ready-are-language-model-agents-for-oncall.html.txt]

### OpenRCA critique

- Argues OpenRCA labels are not recoverable from the telemetry in several cases (Banks 0, 60, 47). [blog__openrca-isnt-root-cause-analysis-why-that-matters.html.txt]

## Customers and results (all vendor claims)

| Customer or account | Claim | Source |
|---|---|---|
| American Express | 250B+ logs per day; 85%+ improvement in MTTR and MTTD; "runs it across 250 billion log lines a day, read-only" | [blog__instrument-and-filter-melt-for-ai-sre.html.txt], [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt], [blog__proactive-vs-reactive-ai-sre.html.txt] |
| PepsiCo | 15,000+ alerts per day, no agent deployed; 500,000+ alerts per month triaged with Alert Intelligence | [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt], [blog__outage-or-cyberattack-triage.html.txt] |
| Capital One | Named as running it in production | [blog__proactive-vs-reactive-ai-sre.html.txt] |
| DigitalOcean | Named as deployed; root cause in 11 minutes after a Slack incident channel opened; quote from its Chief Product and Technology Officer (quote not in the file) | [blog__launch-announcement.html.txt], [blog__managing-production-incidents-in-slack.html.txt] |
| Eventbrite | Named as deployed | [blog__launch-announcement.html.txt] |
| Cloudways | Named as deployed; WordPress slowdown remediated in under 5 minutes vs 60 to 90 minutes | [blog__launch-announcement.html.txt], [blog__outage-or-cyberattack-triage.html.txt] |
| Unnamed Fortune 100 financial services company | 82% RCA accuracy; 32% MTTR reduction; 250B logs per day | [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt] |
| Unnamed leading global crypto exchange | 95% of incident time spent locating signals; projected 40%+ MTTR reduction (projection, tested on its own incidents) | [blog__how-to-monitor-distributed-systems.html.txt] |
| Unnamed "largest financial institutions in the Fortune 100" | Named as deployed (no detail) | [blog__launch-announcement.html.txt] |

- Aggregate claims: 82%+ accurate root causes in under 5 minutes; 85% average MTTR reduction; ">90% accuracy on hundreds of high-impact incidents" (launch, see Contradictions). [blog__proactive-vs-reactive-ai-sre.html.txt], [blog__instrument-and-filter-melt-for-ai-sre.html.txt], [blog__launch-announcement.html.txt]
- The e-commerce multi-item-cart scenario in the Actions post is illustrative, not a named customer. [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]

## Deployment and security

- Deployment is agentless, sidecarless and read-only. It "runs entirely in the customer's environment" (vendor claim). [blog__instrument-and-filter-melt-for-ai-sre.html.txt]
- Deployment options: "on-premises or BYOC options that keep data inside your environment." [blog__how-to-monitor-distributed-systems.html.txt]
- Onboarding claim: "Customers typically see results in under two weeks"; "no forward-deployed engineering army needed." (vendor claim) [blog__instrument-and-filter-melt-for-ai-sre.html.txt]
- Access model: read-only data access; permitted query types and rate limits are set by the customer's security team. [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- Scoping: FGA integration-level access; service accounts per channel and Worker; Teams data scoped to channels where the bot is used. [blog__introducing-fga-rbac.html.txt], [blog__introducing-traversal-for-microsoft-teams.html.txt]
- Human control: merges and resolutions are gated by approval policy; the post says some decisions "always stay with people." [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]
- PII handling: the LLM evaluation was run on production incidents with privacy controls and PII handling. [blog__llm-benchmarking-in-context-retrieval-reasoning-incident-root-cause-analysis.html.txt]
- Teams security and data-handling details are in a separate Microsoft Teams security document. It is not in this folder. [blog__introducing-traversal-for-microsoft-teams.html.txt]

## Pricing, limits, quotas and roadmap

- Pricing: none stated in these posts.
- Limits and quotas: no numeric product limits given. The rate-limit discussion is about customers' source APIs, not Traversal's own limits. [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt]
- Roadmap (Knowledge Bank): bulk upload, enterprise governance, pre-publish feedback, knowledge effectiveness reporting. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt]
- Other items are described as "next" or "coming" only in the Knowledge Bank post.

## Dates given in this group

| Date | Item | Source |
|---|---|---|
| Nov 25, 2026 | Actions | [blog__introducing-actions-putting-traversals-findings-to-work.html.txt] |
| Nov 25, 2026 | FGA and RBAC | [blog__introducing-fga-rbac.html.txt] |
| Nov 25, 2026 | Outage or cyberattack triage (events of 12 to 17 Nov 2026) | [blog__outage-or-cyberattack-triage.html.txt] |

No dates are given for the other posts, including the launch, Teams, MCP, Knowledge Bank, and the evaluation posts.

## Contradictions and inconsistencies between pages

1. **Root-cause accuracy.** The launch post says ">90% accuracy on hundreds of high-impact incidents." Later posts say "82%+" or "82%" across customers. These cannot both describe the same thing, and "accuracy" is not defined in the launch post. [blog__launch-announcement.html.txt] vs [blog__instrument-and-filter-melt-for-ai-sre.html.txt], [blog__proactive-vs-reactive-ai-sre.html.txt], [blog__outage-or-cyberattack-triage.html.txt]

2. **MTTR for the 250B-logs-per-day customer.** The Causal Search Engine post gives a "Fortune 100 financial services company" a 32% MTTR reduction at 250B logs per day. The instrument post gives American Express 250B+ logs per day and "85%+ improvement in MTTR and MTTD." The proactive post gives a general average of 85% MTTR reduction. The posts do not say whether the 250B customer and American Express are the same. [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt] vs [blog__instrument-and-filter-melt-for-ai-sre.html.txt], [blog__proactive-vs-reactive-ai-sre.html.txt]

3. **Parallel search scale.** The number of analyses and their baseline differ between posts:
   - "roughly 10,000 analytical tests in the time a standard API-driven approach manages 100" [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt], [blog__introducing-production-world-model-ai-readable-model-your-entire-production-environment.html.txt]
   - "roughly 10,000 analytical queries in parallel, in the time an older approach gets through a few hundred" [blog__introducing-traversal-mcp-production-intelligence-inside-your-ai-interface.html.txt]
   - "Over 1,000 hypotheses are evaluated at once" [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt]
   - "thousands of hypotheses in parallel" [blog__introducing-causal-search-engine-from-correlated-alerts-to-causally-consistent-diagnoses.html.txt]

4. **Fortune 100 vs Fortune 500.** The same customers are described as Fortune 500 in some posts and as Fortune 100 in others. "Traversal is deployed across the Fortune 500." [blog__introducing-agentless-data-capture-see-everything-install-nothing.html.txt] "Live in Fortune 100 environments." [blog__leadership-announcement.html.txt] "Validated within the Fortune 100." [blog__instrument-and-filter-melt-for-ai-sre.html.txt], [blog__leadership-announcement.html.txt] The leadership post also calls American Express, Pepsi and DigitalOcean "Fortune 500 companies."

5. **Founders' schools.** The launch post says "Columbia and Cornell professors, an MIT-trained researcher, and a Citadel Securities trader." The instrument post says founders are "from MIT, Columbia, Berkeley, and Cornell." The leadership post says "MIT, Berkeley, Cornell, and Columbia." These are wording differences. [blog__launch-announcement.html.txt] vs [blog__instrument-and-filter-melt-for-ai-sre.html.txt], [blog__leadership-announcement.html.txt]

6. **Worker actions versus Actions policy.** The Slack post says Workers "never touch alerting, paging, or routing on their own." The Actions post says Traversal can update PagerDuty and ServiceNow incidents and silence Grafana alerts, under policy. The posts do not say whether Workers can use Actions. [blog__managing-production-incidents-in-slack.html.txt] vs [blog__introducing-actions-putting-traversals-findings-to-work.html.txt]

7. **Worker posture.** Workers "err toward silence" [Slack and Teams posts]. The proactive post says Workers "post status, theories, and evidence as the incident unfolds." Not a direct conflict, but the posting rules are not specified. [blog__proactive-vs-reactive-ai-sre.html.txt]

8. **Draft postmortem contents.** The Slack post: summary, timeline, root cause, suggested alerts. The Teams and proactive posts: timeline, root cause, prevention suggestions. [blog__managing-production-incidents-in-slack.html.txt] vs [blog__introducing-traversal-for-microsoft-teams.html.txt], [blog__proactive-vs-reactive-ai-sre.html.txt]

9. **Deployment wording.** Launch: "flexible on-premise deployments." Monitoring post: "on-premises or BYOC options." Instrument post: "runs entirely in the customer's environment." The posts do not describe a cloud-hosted option. [blog__launch-announcement.html.txt], [blog__how-to-monitor-distributed-systems.html.txt], [blog__instrument-and-filter-melt-for-ai-sre.html.txt]

10. **Knowledge Bank governance.** The original post lists "Enterprise governance" (permissions, approval workflows, review cycles) as future work. The 2.0 post says Traversal-proposed knowledge is already reviewed and approved by a human. The posts do not say whether the current approval is the same as the planned governance feature. [blog__knowledge-bank-closing-gap-between-data-driven-ai-tribal-knowledge.html.txt] vs [blog__introducing-knowledge-bank-tm-2-0.html.txt]

11. **Terminology.** Worker names vary: "Traversal Workers" (Teams, proactive), "Traversal Incident Workers" (Slack), "Incident Worker" (Actions and FGA posts). "Knowledge Bank" items are called "knowledge items" (original post) and sit under "Skills" and "Uploaded Documentation" (2.0 post). The architecture is described as "five layers" (architecture post) and as "four stages and a delivery layer" (monitoring post), with the same components listed in both. [blog__managing-production-incidents-in-slack.html.txt], [blog__introducing-traversal-for-microsoft-teams.html.txt], [blog__introducing-actions-putting-traversals-findings-to-work.html.txt], [blog__inside-traversals-architecture-what-it-takes-to-find-root-cause-at-scale.html.txt], [blog__how-to-monitor-distributed-systems.html.txt]

## Gaps (not in these pages)

- No API endpoints, CLI commands, webhooks, SDKs, or MCP tool names.
- No pricing, plan tiers, quotas, rate limits, timeouts or version requirements for Traversal itself.
- No settings tables, default values or enum lists.
- No full list of supported integrations. Named tools are only those in the Actions post (GitHub, GitLab, PagerDuty, ServiceNow, Linear, Grafana), those in the Agentless post (Datadog, Splunk), and Slack and Microsoft Teams.
- No role list beyond "Read-only Member."
- No integration configuration fields.
- No detail on Alert Intelligence features, Traversal Wiki, Skills authoring, or Memories review.
- Not in folder: the Teams security documentation, the "DIY AI SRE" article, the ORCA-bench paper, and the MCP comparison table.
- LLM evaluation: no numeric accuracy, latency or token results are given.
- Which model production uses is not stated.
