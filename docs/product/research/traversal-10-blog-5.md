# Traversal: research on blog posts, group ST2-5 (part 5)

Product: Traversal (AI SRE). Input folder: `/tmp/cinipal-research/groups/ST2-5`. All 10 files were read in full.

Notes on the sources:
- None of the 10 pages carries a publication date. Each date is recorded as "not given".
- No page names an author. The "Written By" field is empty on every page.
- All facts below are as the vendor wrote them. Customer numbers are vendor claims unless the text says otherwise. Figures from third parties (Google, Uptime, ITIC, DORA, Mandiant) are cited as the post cites them. They were not checked.
- Files are cited by their exact file name in brackets.

Short list of the 10 posts:

| # | Post title (H1 on page) | File | Traversal-specific content |
|---|---|---|---|
| 1 | What is a Configuration Management Database (CMDB)? | blog__what-is-cmdb.html.txt | Light (positioning only) |
| 2 | What Is MTTD (Mean Time to Detect)? | blog__what-is-mttd.html.txt | Medium (components, proof points) |
| 3 | What is MTTR (Mean Time To Resolution)? | blog__what-is-mttr.html.txt | Medium (proof points) |
| 4 | What is Site Reliability Engineering (SRE)? | blog__what-is-site-reliability-engineering.html.txt | Deep (architecture, Traversal Workers, deployment, DigitalOcean case) |
| 5 | What is Software Reliability? A Practical Guide | blog__what-is-software-reliability.html.txt | Medium (platform scope, DigitalOcean numbers) |
| 6 | Why an AI SRE That Requires Thousands of Markdown Files Isn't a Real AI SRE | blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt | Deep (architecture, enterprise criteria, proof of value) |
| 7 | Why Incidents Take So Long to Remediate | blog__why-incidents-take-so-long-to-remediate.html.txt | Medium (customer numbers) |
| 8 | Why Multi-Hop Incidents Take So Long to Remediate | blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt | Medium (investigation method) |
| 9 | Why Root Cause Analysis Breaks at Enterprise Scale | blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt | Deep (model scale, output shape) |
| 10 | Why You Can't Build an AI SRE with Claude Code | blog__why-you-cant-build-ai-sre-with-claude-code.html.txt | Deep (architecture, autonomy levels, DIY cost model, requirements) |

---

## 1. What is a Configuration Management Database (CMDB)? Records vs. live production

- Date: not given.
- One-line summary: Defines the CMDB, configuration items, CMDB data types and models, and why CMDB records go stale. It argues that a CMDB cannot answer runtime dependency questions during an incident, and that Traversal's live model fills that gap. [blog__what-is-cmdb.html.txt]
- Traversal-specific content:
  - Best practice step 6 says to answer runtime dependency questions during incidents "from a model built continuously from telemetry and code". [blog__what-is-cmdb.html.txt]
  - The closing call to action names the Production World Model™ as the live model. [blog__what-is-cmdb.html.txt]
  - Positioning line: "A CMDB tells you what should be connected. A model built from live production shows you what is connected, and why it broke." [blog__what-is-cmdb.html.txt]
  - The post says a CMDB "cannot show which runtime dependency actually carried the failure". [blog__what-is-cmdb.html.txt]
- Other facts cited (third-party, not Traversal features):
  - Google SRE book (2016): about 70% of outages were caused by changes to a live system. [blog__what-is-cmdb.html.txt]
  - Uptime Institute 2025 outage analysis: IT and networking issues were 23% of impactful 2024 outages. [blog__what-is-cmdb.html.txt]
  - AmeriCorps FY2024 federal audit: 6% of end-user devices listed with the wrong state. Scoped to that one agency. [blog__what-is-cmdb.html.txt]

## 2. What Is MTTD (Mean Time to Detect)? A Guide for Reliability Leaders

- Date: not given.
- One-line summary: Defines MTTD and its formula, warns that a low MTTD can mislead, and presents Traversal's five-part stack as the way to go from detection to root cause. [blog__what-is-mttd.html.txt]
- Traversal-specific content:
  - Lists the five components, each with a one-line description. [blog__what-is-mttd.html.txt]
    - Agentless Data Capture™: "ingests telemetry, code, and production data without agents or sidecars, running read-only in your environment." [blog__what-is-mttd.html.txt]
    - Causal Indexer™: "distills that production data by 1000x without losing the causal signal needed for analysis." [blog__what-is-mttd.html.txt]
    - Knowledge Bank™: "makes runbooks, docs, and past incidents usable in real time during an active investigation, with no manual tuning or markdown files required." [blog__what-is-mttd.html.txt]
    - Production World Model™: "a continuously updated causal model of how your systems behave." [blog__what-is-mttd.html.txt]
    - Causal Search Engine™: "follows cause and effect across 10 or more hops, from apps to services to infrastructure to networking." [blog__what-is-mttd.html.txt]
  - Customer Proof Points, stated for "enterprise customers operating at petabyte scale": RCA "82% or more accurate in under 5 minutes" and "an 85% or greater improvement in both MTTD and MTTR". The post does not define the baseline for the 85%. [blog__what-is-mttd.html.txt]
  - PepsiCo is named as a customer story, with no figures in this post. [blog__what-is-mttd.html.txt]
- Other facts cited:
  - ITIC 2024 Hourly Cost of Downtime: over 90% of mid-size and large enterprises put one hour of downtime above $300,000. 41% put it at $1 million to over $5 million. The post says these are self-estimates that exclude fines. [blog__what-is-mttd.html.txt]
  - Mandiant M-Trends 2025: median attacker dwell time 11 days in 2024 (security context only). [blog__what-is-mttd.html.txt]
  - Metric family table: MTTD (failure start to discovery), MTTA (alert to ownership), MTTR (detection to service fully restored), MTBF (average uptime between incidents). [blog__what-is-mttd.html.txt]

## 3. What is MTTR (Mean Time To Resolution)? Mean Time To Resolution Explained

- Date: not given.
- One-line summary: Defines MTTR, gives the formula and a worked example, gives directional "good" MTTR bands, lists causes of high MTTR, and presents Traversal's Production World Model™ and Causal Search Engine™ as the way to shorten diagnosis. [blog__what-is-mttr.html.txt]
- Traversal-specific content:
  - The post says Traversal "unifies your entire production environment into a continuously updated Production World Model™" and reasons over it with the Causal Search Engine™. [blog__what-is-mttr.html.txt]
  - Customer Proof Points: "82%+ accurate root causes in under five minutes on average across enterprise customers at petabyte scale". Also "85%+ improvement" on MTTR. [blog__what-is-mttr.html.txt]
- Other facts cited:
  - Uptime Institute Global Data Center Survey 2024: 54% said their most recent significant outage cost more than $100,000. [blog__what-is-mttr.html.txt]
  - Google SRE Book: teams target toil below 50%, with average toil around 33%. Google SRE Workbook: maximum of two incidents per on-call shift. [blog__what-is-mttr.html.txt]
- "Similar reads" list. These are titles only. The posts are not in this folder, so their content is unknown: "What Do Incident Management Platforms Look Like in the Age of AI?"; "AI SRE: Why Accuracy Without Speed (and Speed Without Accuracy) is Worthless"; "How AI is Exponentially Increasing Production Complexity, and Why Traditional Observability Can't Keep Up"; "The Model Isn't the Bottleneck: Findings From Benchmarking on High-Severity Incidents in Enterprise"; "Why Enterprise Security Teams Require BYOC for AI SRE Platforms". [blog__what-is-mttr.html.txt]

## 4. What is Site Reliability Engineering (SRE)?

- Date: not given.
- One-line summary: Explains SRE (SLIs, SLOs, SLAs, error budgets, toil, blameless postmortems), how SRE differs from DevOps, and how AI SRE fits in. It then describes Traversal's six-part architecture and its deployment options. [blog__what-is-site-reliability-engineering.html.txt]
- Traversal architecture, as listed in the post:
  - Agentless Data Capture™: "Ingests telemetry, code, and change data with read-only, schemaless capture and no agents to install." [blog__what-is-site-reliability-engineering.html.txt]
  - Causal Indexer™: "Performs causal distillation without sampling, keeping the causal dependencies in production telemetry while discarding redundancy." [blog__what-is-site-reliability-engineering.html.txt]
  - Production World Model™: "Maintains a live, machine-readable model of services, dependencies, and changes across the environment." [blog__what-is-site-reliability-engineering.html.txt]
  - Knowledge Bank™: "Holds runbooks, postmortems, and debugging heuristics as mostly auto-discovered operational knowledge, with human input as a last-mile refinement layer." [blog__what-is-site-reliability-engineering.html.txt]
  - Causal Search Engine™: "Tests hypotheses in parallel across many dependency hops and returns one causally consistent root cause." [blog__what-is-site-reliability-engineering.html.txt]
  - Traversal Workers: "Join Slack or Microsoft Teams incident channels when an incident fires, run the investigation, and draft the postmortem when it closes." [blog__what-is-site-reliability-engineering.html.txt]
- Output and human role:
  - Output is "one evidence-backed root cause, with the evidence chain and a remediation path." [blog__what-is-site-reliability-engineering.html.txt]
  - "Your team reviews the evidence, decides on the fix, and carries it out." [blog__what-is-site-reliability-engineering.html.txt]
- DigitalOcean case: 38% reduction in "mean time to recovery". In one incident, Traversal identified the root cause "within minutes of the incident channel opening: a recent change in a deeply nested, non-obvious service". The team rolled back the pull request and restored service. [blog__what-is-site-reliability-engineering.html.txt]
- Deployment: "Traversal runs on-premises or in your own cloud (BYOC). With BYOM, you can run Traversal with your preferred LLMs, including self-hosted or customer-managed models." [blog__what-is-site-reliability-engineering.html.txt]
- AI SRE definition in this post: "agentic systems that investigate and diagnose incidents, working through the evidence the way an experienced SRE would." [blog__what-is-site-reliability-engineering.html.txt]
- DORA 2025: AI adoption "improved software delivery throughput but still increased delivery instability". DORA called AI "an amplifier". The instability was measured by change fail rate and rework rate, not outage counts. [blog__what-is-site-reliability-engineering.html.txt]
- Outage cost: "In Uptime Institute's 2026 outage analysis, 57% of respondents said their most recent major outage cost more than $100,000." The same post says the figure came from Uptime's "2025 Annual Survey". See the contradictions section. [blog__what-is-site-reliability-engineering.html.txt]
- Diagrams with alt text but no text content in the file: "Causal chain from a change in a deep dependency to an SLO burn alert on a user-facing service"; "Six-step flow for getting started with site reliability engineering"; "Traversal architecture from data capture to Traversal Workers". [blog__what-is-site-reliability-engineering.html.txt]

## 5. What is Software Reliability? A Practical Guide for Modern Production Systems

- Date: not given.
- One-line summary: Defines software reliability through five elements, sets out a four-layer measurement model, and places Traversal in the investigation step as the source of one evidence-backed cause. [blog__what-is-software-reliability.html.txt]
- Definition, five questions: outcome, population, conditions, window, failure (unacceptable outcomes). [blog__what-is-software-reliability.html.txt]
- Measurement model, four layers: user outcomes, service behavior, failure frequency and duration, investigation quality. [blog__what-is-software-reliability.html.txt]
- Google SRE guidance example: a 99.9% success SLO over 3 million requests in four weeks permits 3,000 errors. The post calls it an example, not a target. [blog__what-is-software-reliability.html.txt]
- Multi-hop example in the post: a deployment changes how an app groups database requests. Downstream load and connection pools rise, retries increase traffic, and alerts fire across several layers. One change caused the connecting condition. [blog__what-is-software-reliability.html.txt]
- Traversal platform scope: "investigates behavior across telemetry, code, changes, dependencies, infrastructure, and operational context. It recommends one evidence-backed cause and remediation path for human review." [blog__what-is-software-reliability.html.txt]
- DigitalOcean: 38% reduction in MTTR and 3,600 engineering hours saved annually. [blog__what-is-software-reliability.html.txt]
- Related links with no content in this folder: a "Cloudways reliability operations" customer story. [blog__what-is-software-reliability.html.txt]

## 6. Why an AI SRE That Requires Thousands of Markdown Files Isn't a Real AI SRE

- Date: not given.
- One-line summary: Argues that AI SREs needing hand-written runbooks move the work to the customer rather than remove it. It describes Traversal's discovery-based architecture and the enterprise criteria buyers should test in a proof of value. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Definition used: an AI SRE is "an agentic AI system that investigates production incidents and finds root cause". No standards body defines the term. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- The "markdown trap", four reasons given for why written runbooks fail:
  - Docs drift as soon as they ship. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - Tribal knowledge is never written down. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - "Confidence laundering": stale runbooks give a wrong diagnosis an authoritative tone. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - Every new service adds a runbook and prompt to maintain. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Stated figures (sources not given in the post): 85% of human-error outages trace back to staff not following procedures, or flaws in the procedures. At Fortune 100 scale, one hour of downtime can exceed $300,000. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Architecture as described:
  - Agentless Data Capture™: "reads telemetry, code, and production data without agents, schemas, or sidecars." [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - Causal Indexer™: "distills that raw data by 1000:1, while maintaining all key causal relationships." [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - Production World Model™: "a continuously updated causal representation of your environment." [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - Causal Search Engine™: "reasons over that model, across 10+ dependency hops, explaining not just where an alert fired, but why the failure happened and where it originated." [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - Knowledge Bank™: "the system's memory of how your environment actually behaves". It "starts with what you already have, including runbooks, postmortems, and service criticality docs" and "auto-discovers the rest from every investigation". Human input is "last-mile refinement". [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Enterprise criteria the post says to test in a POV:
  - Value without an authoring project: day-one discovery, not doc migration. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - Freshness: the model must update as production changes. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - Deployment: "agentless, read-only capture, SaaS or bring-your-own-cloud (BYOC), bring-your-own-model (BYOM), and on-prem or self-hosted residency." [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Proof of value, crypto exchange (anonymous):
  - A "rigorous head-to-head evaluation" in the customer's environment against competing AI SREs. The competitors needed engineers to build and maintain markdown libraries before returning a root cause. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - "Within seven days, Traversal was operating at production-ready levels: a projected MTTR reduction of more than 40 percent", with no markdown authoring, no runbook migration, and no standing engineering investment. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - A Traversal POV "isn't an open-ended pilot". Effort is front-loaded: "agreeing on success criteria and granting read-only access". [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Validation: "validated in production inside Fortune 100 environments, across industries including financial services and consumer goods." [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Quote, "Member of Technical Staff, Leading Global Crypto Exchange": objects to having to maintain markdown files in a vendor's UI. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- FAQ:
  - Runbooks are not required. Customers "can feed it existing runbooks and docs if you have them". [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - ROI is measured by lower MTTR, fewer high-severity incidents, and engineering hours reclaimed. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
  - AIOps "correlate[s] signals"; a real AI SRE "reasons causally to return a single root cause with evidence". [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]

## 7. Why Incidents Take So Long to Remediate (Not the Fix)

- Date: not given.
- One-line summary: Argues that diagnosis, not the fix, is most of MTTR. Lists the causes of slow diagnosis and gives Traversal's customer numbers. [blog__why-incidents-take-so-long-to-remediate.html.txt]
- Incident phases used: detection, acknowledgment and triage, diagnosis, remediation, verification. [blog__why-incidents-take-so-long-to-remediate.html.txt]
- Causes of slow diagnosis: distributed failures travel across hops; tools show correlation, not causation; alert noise buries signal; the key knowledge sits in a few heads; context is split across metrics, logs, traces, deploys, and incident channels. [blog__why-incidents-take-so-long-to-remediate.html.txt]
- Levers ranked by the post: faster detection helps "at the margins"; less noise helps more (PepsiCo "autonomously triages more than 500,000 alerts a month with Traversal"); accurate RCA is "the biggest lever by far". [blog__why-incidents-take-so-long-to-remediate.html.txt]
- Method claimed for Traversal: a "Production World Model™" and a "Causal Search Engine™" that form hypotheses, test them against real data, and follow the dependency chain "even when the cause sits ten or more hops from the symptom". [blog__why-incidents-take-so-long-to-remediate.html.txt]
- Customer numbers (vendor claims):
  - Fortune 100 financial services company: MTTR cut "by over 32%" with "more than 82% root cause analysis accuracy". [blog__why-incidents-take-so-long-to-remediate.html.txt]
  - Cloudways: MTTR cut 70%; "root causing incidents in under five minutes"; "on track to save 96,000 engineering hours a year". [blog__why-incidents-take-so-long-to-remediate.html.txt]
- Accurate diagnosis makes the fix safer because the team applies one remediation instead of "three that might". [blog__why-incidents-take-so-long-to-remediate.html.txt]

## 8. Why Multi-Hop Incidents Take So Long to Remediate

- Date: not given.
- One-line summary: Defines single-hop and multi-hop incidents, explains why correlation tools fail on multi-hop cases, and describes the elimination-based causal method that Traversal claims. [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]
- Definitions: single-hop means the symptom and cause are in the same service and neighborhood. Multi-hop means the root cause is "several dependencies away" from the symptom. [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]
- Worked example in the post: checkout API latency. Cause: a queue consumer dropping messages after a schema change deployed two days earlier was only partially backward-compatible. The owning data team was not paged. [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]
- Why multi-hop incidents are more common, per the post: distributed depth; teams shipping "three to five times the code volume of two years ago" (no source given); DORA 2025 found AI adoption associated with higher throughput and higher instability at the same time. [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]
- Cost: escalation across teams, with context lost at each handoff. The FAQ says root cause may need "three or more escalations in complex systems". [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]
- Method claimed: "Ranking surfaces the most correlated signal. Elimination surfaces the actual cause." The system should trace "ten, fifteen, or twenty hops, from the application layer down through services, infrastructure, and networking". [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]
- Requirements the post names: a live map of dependencies, and causal reasoning across that map. [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]
- Product claim: "Causal Search Engine™ traces root cause across 10+ hops, from application code to infrastructure, in minutes". [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]

## 9. Why Root Cause Analysis Breaks at Enterprise Scale and How AI SRE Fixes It

- Date: not given. (The HTML title is "Why RCA Breaks at Enterprise Scale and How AI SRE Fixes It"; the H1 is the title above.)
- One-line summary: Argues that RCA needs causation, not correlation. Describes the Production World Model™ and Causal Search Engine™ and gives one scale example. [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- Definition: RCA is "identifying the underlying reason a system failed, the originating fault". [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- Architecture as described: "a unified, AI-readable model of the entire production environment: every service, dependency, deploy, and signal connected into a single structure". Production World Model™ is the structure. Causal Search Engine™ is the engine that reasons over it. [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- Scale example, "one Fortune-500-scale environment": the model connects "75,000+ services, dependencies, and infrastructure components". It replaces "30+ sequential queries across disparate observability tools" with "a single causal traversal". [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- Output shape: "a ranked causal chain: this change, propagating through these services, produced that failure." The output is not "a wall of correlated metrics". [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- The post says that brute-force agents over observability APIs "hits rate limits, burns compute, and still lands on correlation". [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- Claim: when RCA lands on a symptom, the same incident and the same alerts come back. [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- Positioning: "the system performs the causal analysis and presents the human with a conclusion to verify, not a haystack to search." [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]

## 10. Why You Can't Build an AI SRE with Claude Code (and What It Takes to Get There)

- Date: not given.
- One-line summary: Argues that a DIY AI SRE built on an LLM and observability APIs stalls at autonomy level L2 or L3. Gives the cost model, the failure modes, the autonomy framework, the two capabilities Traversal says enterprise buyers need, and Traversal's self-description. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- DIY cost model (vendor estimates):
  - "Eighteen months and $5M in senior engineering talent spend". [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
  - About 100 engineer hours per application to get an agent operational: runbooks, dependency mapping, and encoded institutional knowledge. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
  - Scale math: at "a million-plus alerts per day and ~$5 per LLM-driven investigation", the cost is $5M/day. A Fortune 100 customer of Traversal has "roughly $1440/day in standard API capacity; they'd need 3472x that". [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Failure modes listed for DIY agents: hallucinates on incomplete telemetry; times out on API rate limits; loses the thread of an investigation; gives high-confidence root causes regardless of accuracy. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Observability bottleneck: querying aggressively can "crash your Elasticsearch clusters", and throttling means the agent takes "hours to respond". [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Autonomy framework (the post's own framework, modeled on self-driving levels):
  - L0: manual. L1: rules and static runbooks. L2: LLMs for summarization and retrieval; a human still decides. L3: agents investigate within one domain. L4: "autonomous investigation across the full production environment, including the multi-hop, cross-boundary incidents". L5: "self-driving production". [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
  - The post says DIY efforts "typically top out at L2, and in narrow domains may reach L3". The post does not state Traversal's own level. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Two capabilities the post says enterprise AI SREs require:
  - "A high-fidelity, dynamic knowledge graph": a continuously updated, machine-readable model. "Not a hand-maintained CMDB. Not a static graph." It is built by mining telemetry and code, with statistical baselines and dependency relationships. Traversal calls it the Production World Model™. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
  - "Causal search at scale": Causal Search Engine™ "evaluates thousands of hypotheses in parallel, running roughly 10,000 analytical tests". Each hypothesis is filtered against topology, dependency structure, timing constraints, and behavioral baselines. Explanations that violate them are eliminated. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Access: standard observability APIs are "rate-limited, sequential, and optimized for human retrieval". Traversal "ingest[s] your telemetry and code, compress[es] and re-index[es] it" into a structured, searchable representation. The model covers "millions of entities, baselines, and dependency relationships". [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Engineering claim: the model "required years of foundational work in automated topology discovery, large-scale telemetry indexing, statistical baselining, and causal machine learning". [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Self-description: Traversal is "the frontier lab behind the only AI SRE platform built from the ground up around both capabilities, validated at petabyte scale at companies like DigitalOcean and PepsiCo. It runs agentless and schema-less, with no instrumentation overhead." [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Quote, Alex Palcuie, "Member of Technical Staff (AI Reliability Engineering), Anthropic": "We can't trust LLMs for incident response… [The problem is its inability to] step back and start discerning between causation and correlation". The quote is printed in a Traversal post. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Hidden costs claimed: every schema change, new service, and model update needs rework. Compliance and security need access controls, audit logging, and data residency. The post does not list Traversal's own controls. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- The page has an "Agentic Architecture" heading with no body text. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]

---

## Contradictions and unclear points

1. MTTR end point and definition differ across posts.
   - "What is MTTR" says the clock stops only when the whole response is complete: root cause understood, fix in place, customer communication sent, and postmortem "on its way". It says it "does not stop the clock when the system comes back online". [blog__what-is-mttr.html.txt]
   - "What is MTTD" puts MTTR as "Time from detection to when service is fully restored", and its FAQ says MTTR measures "how long it takes to restore service afterward". [blog__what-is-mttd.html.txt]
   - "What is Software Reliability" says MTTR "measures the average time needed to restore intended service behavior". [blog__what-is-software-reliability.html.txt]
   - The expansion varies too: "Mean Time To Resolution" (MTTR post), "mean time to resolve" (MTTD post), "mean time to recovery" (SRE and software reliability posts).
2. DigitalOcean's 38% figure is labeled "MTTR" in one post and "mean time to recovery" in another. Both posts cite the same 38% figure. [blog__what-is-software-reliability.html.txt] [blog__what-is-site-reliability-engineering.html.txt]
3. Uptime Institute source years are inconsistent.
   - MTTR post: "Uptime Institute Global Data Center Survey 2024": 54% say an outage cost more than $100,000. [blog__what-is-mttr.html.txt]
   - SRE post: "Uptime Institute's 2026 outage analysis": 57% say the same. The same post says the figure came from Uptime's "2025 Annual Survey". [blog__what-is-site-reliability-engineering.html.txt]
4. Google SRE book year differs. CMDB post: "(2016)". AI SRE markdown post: "as the Google SRE Book described it in 2017". [blog__what-is-cmdb.html.txt] [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
5. Deployment options are not fully clear. The SRE post lists on-prem and BYOC for Traversal. The markdown post lists "SaaS or bring-your-own-cloud (BYOC)" as a buyer requirement. Neither post states that Traversal offers SaaS. [blog__what-is-site-reliability-engineering.html.txt] [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
6. "No markdown files required" versus runbooks as input. The MTTD post says the Knowledge Bank needs "no manual tuning or markdown files". The markdown post says the Knowledge Bank "starts with" runbooks, postmortems, and service criticality docs. The FAQ says these are optional. The posts are not strictly contradictory, but the role of runbooks is stated differently. [blog__what-is-mttd.html.txt] [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
7. Who executes the fix. Traversal's posts say it recommends one cause and a remediation path, and "Your team reviews the evidence, decides on the fix, and carries it out". No post describes Traversal taking a remediation action. [blog__what-is-site-reliability-engineering.html.txt] [blog__what-is-software-reliability.html.txt]
8. How Traversal reads data is unclear. The DIY post criticizes agents that query observability APIs directly. Traversal's posts say it ingests, compresses, and re-indexes telemetry. No post says whether Traversal queries a customer's observability tools live, or receives a copy of the data. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt] [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
9. Autonomy level. The autonomy framework in the DIY post has L4 and L5 levels. The post does not say where Traversal sits. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
10. Customer improvement figures differ and are not comparable.
    - "85% or greater improvement" in MTTD and MTTR is an aggregate "Customer Proof Points" figure. No baseline is defined. [blog__what-is-mttd.html.txt] [blog__what-is-mttr.html.txt]
    - Named customers: 32% (Fortune 100 financial services), 38% (DigitalOcean), 70% (Cloudways), and "projected" 40% (crypto exchange, seven-day POV). [blog__why-incidents-take-so-long-to-remediate.html.txt] [blog__what-is-site-reliability-engineering.html.txt] [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
    - The crypto exchange figure is projected, not measured.
11. Unverified comparative and cost claims. "The only AI SRE platform built from the ground up around both capabilities", the DIY cost model ($5M, 18 months, 100 hours per app), and "roughly 10,000 analytical tests" are stated without method or source. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
12. Evaluation methods are not described. Accuracy figures (82%+, "more than 82%") are given without the test set, the labeling method, or how "accurate" is defined. [blog__what-is-mttd.html.txt] [blog__what-is-mttr.html.txt] [blog__why-incidents-take-so-long-to-remediate.html.txt]
13. Diagrams. Several pages have diagram captions but no diagram content in the text. [blog__what-is-mttd.html.txt] [blog__what-is-cmdb.html.txt] [blog__what-is-site-reliability-engineering.html.txt]

## Product facts learned

### Product components (named)

#### Agentless Data Capture™
- Ingests telemetry, code, production data and change data. Read-only, schemaless. No agents, sidecars or schemas to install. [blog__what-is-site-reliability-engineering.html.txt] [blog__what-is-mttd.html.txt] [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Runs "with no instrumentation overhead" (self-description). [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]

#### Causal Indexer™
- Distills raw production data. Ratio stated as 1000:1 (also "1000x") while keeping key causal relationships. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt] [blog__what-is-mttd.html.txt]
- Described as causal distillation "without sampling", discarding redundancy. [blog__what-is-site-reliability-engineering.html.txt]
- No method, input volume or measurement for the ratio is given. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]

#### Production World Model™
- A continuously updated, machine-readable causal model of services, dependencies, changes, and behavioral baselines. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt] [blog__what-is-site-reliability-engineering.html.txt]
- Built from telemetry and code. Updates as systems change. Not a hand-maintained CMDB. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt] [blog__what-is-cmdb.html.txt]
- Scale example: 75,000+ services, dependencies and infrastructure components in one Fortune-500-scale environment. [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- Layers "millions of entities, baselines, and dependency relationships". [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Covers the dependency chain across apps, services, infrastructure and networking. [blog__what-is-mttd.html.txt] [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]

#### Causal Search Engine™
- Agentic search plus causal machine learning. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Tests hypotheses in parallel across dependency hops. Vendor claims "thousands of hypotheses in parallel" and "roughly 10,000 analytical tests". [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt] [blog__what-is-site-reliability-engineering.html.txt]
- Filters each hypothesis against topology, dependency structure, timing constraints and behavioral baselines. Eliminates explanations that violate them. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Hop depth: "10+ dependency hops" (also "10 or more"). The multi-hop post gives "ten, fifteen, or twenty hops". [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt] [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]
- Method is elimination ("eliminating what the evidence rules out"), not ranking. [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt]
- Output: one causally consistent root cause, with evidence chain and remediation path. [blog__what-is-site-reliability-engineering.html.txt] [blog__what-is-software-reliability.html.txt]

#### Knowledge Bank™
- Memory of how the environment behaves. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Seed inputs: runbooks, postmortems, service criticality docs, debugging heuristics. Optional. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt] [blog__what-is-site-reliability-engineering.html.txt]
- Auto-discovers knowledge from every investigation. Human input is "last-mile refinement". [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Makes runbooks, docs and past incidents usable "in real time during an active investigation". No manual tuning or markdown files required. [blog__what-is-mttd.html.txt]

#### Traversal Workers
- Join Slack or Microsoft Teams incident channels when an incident fires. Run the investigation. Draft the postmortem when the incident closes. [blog__what-is-site-reliability-engineering.html.txt]
- Slack and Microsoft Teams are the only incident channels named anywhere in this group. [blog__what-is-site-reliability-engineering.html.txt]

### Investigation output and workflow
- Output is one causally consistent, evidence-backed root cause, with the evidence chain and a remediation path. [blog__what-is-site-reliability-engineering.html.txt]
- Output for human review: "recommends one evidence-backed cause and remediation path for human review". [blog__what-is-software-reliability.html.txt]
- Ranked causal chain form: "this change, propagating through these services, produced that failure". [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- Scope of analysis: telemetry, code, changes, dependencies, infrastructure, operational context. [blog__what-is-software-reliability.html.txt]
- Triggered by an alert or an incident channel opening. The DigitalOcean case gives a root cause "within minutes of the incident channel opening". [blog__what-is-site-reliability-engineering.html.txt]
- Triage of alerts: PepsiCo "autonomously triages more than 500,000 alerts a month". Triage output not described. [blog__why-incidents-take-so-long-to-remediate.html.txt]
- Speed claims: RCA "in minutes"; "82% or more accurate in under 5 minutes" (enterprise average, vendor claim). [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt] [blog__what-is-mttd.html.txt]
- Human role: "Your team reviews the evidence, decides on the fix, and carries it out." [blog__what-is-site-reliability-engineering.html.txt]
- No post says Traversal executes remediation or changes production. [blog__what-is-site-reliability-engineering.html.txt] [blog__what-is-software-reliability.html.txt]

### Integrations and channels
- Slack and Microsoft Teams incident channels (Traversal Workers). [blog__what-is-site-reliability-engineering.html.txt]
- Telemetry, code, change data, production data as input. Specific observability vendors are not named in this group. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt] [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Runbooks, postmortems, service criticality docs as Knowledge Bank inputs. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Named sources for postmortems and incident channels only. No API, webhook or MCP details appear in this group. [blog__what-is-site-reliability-engineering.html.txt]

### Deployment, residency and models
- Deployment options named: on-premises, customer cloud (BYOC), bring-your-own-model (BYOM) including self-hosted or customer-managed LLMs. [blog__what-is-site-reliability-engineering.html.txt]
- Buyer criteria list also names SaaS and on-prem or self-hosted residency. Whether Traversal offers SaaS is not stated. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Models: no LLM provider or model name is given. Self-description: "frontier lab" with "years of foundational AI research" in topology discovery, telemetry indexing, statistical baselining and causal ML. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- The DIY post argues that "The limitation isn't the LLM—it's that they stop at correlation." It does not describe which models Traversal uses. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]

### Access, scale and rate limits
- Traversal ingests and re-indexes data so investigations do not depend on rate-limited, sequential observability APIs. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Scale claims: "petabyte scale" (customers including DigitalOcean and PepsiCo). Enterprise environments of "thousands of services". [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt] [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- No rate limits, quotas, timeouts or retention periods for Traversal are given in this group. [all 10 files]

### Proof of value and onboarding
- A POV is not an open-ended pilot. Effort is at the front: agreeing on success criteria and granting read-only access. Value is expected before the evaluation ends. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Day-one discovery with no documentation migration; the post sets this as the test for any vendor. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Crypto exchange head-to-head: "within seven days" to "production-ready levels"; "projected MTTR reduction of more than 40 percent" (projected, not measured). [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Call to action on most pages: "Book a demo". No pricing, trial or self-serve path is described. [all 10 files]

### Autonomy positioning
- The DIY post uses its own six-level framework (L0 to L5). It describes L4 as where "autopilot begins": "autonomous investigation across the full production environment". Traversal's current level is not stated. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]

### Customers, results and quotes (vendor claims)
- DigitalOcean: 38% reduction in MTTR (or "mean time to recovery"); 3,600 engineering hours saved annually; root cause in minutes: a recent change in a deeply nested, non-obvious service, rolled back via pull request. Validated at petabyte scale. [blog__what-is-site-reliability-engineering.html.txt] [blog__what-is-software-reliability.html.txt] [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- PepsiCo: more than 500,000 alerts triaged autonomously per month. Named as a petabyte-scale customer. Customer story linked, no further figures here. [blog__why-incidents-take-so-long-to-remediate.html.txt] [blog__what-is-mttd.html.txt]
- Cloudways: MTTR down 70%; RCA in under five minutes; "96,000 engineering hours a year" (projected: "on track to save"). [blog__why-incidents-take-so-long-to-remediate.html.txt]
- Fortune 100 financial services company: MTTR down "over 32%"; RCA accuracy "more than 82%". [blog__why-incidents-take-so-long-to-remediate.html.txt]
- Fortune-500-scale environment: 75,000+ services and components; 30+ sequential queries collapsed to one causal traversal. [blog__why-root-cause-analysis-rca-breaks-at-enterprise-scale.html.txt]
- Fortune 100 customer: API standard capacity about $1440/day, needing "3472x" that for its alert volume. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Crypto exchange (anonymous, head-to-head POV): see Proof of value above. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Enterprise average (Customer Proof Points, petabyte scale): RCA 82%+ accurate in under 5 minutes; 85%+ improvement in MTTD and MTTR. [blog__what-is-mttd.html.txt] [blog__what-is-mttr.html.txt]
- Validated in production in Fortune 100 environments, including financial services and consumer goods. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Quotes: an anonymous MTS at a leading global crypto exchange (against markdown files); Alex Palcuie, MTS (AI Reliability Engineering), Anthropic (LLMs and causation vs correlation). [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt] [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Note on the quote: the crypto exchange quote and the Anthropic quote are printed as published in Traversal's blog. They are not verified here. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]

### Competitive and category claims
- DIY AI SRE (LLM plus observability APIs): stalls at L2 or L3. Cost: 18 months and $5M; about 100 engineer hours per app. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Markdown-runbook AI SREs (unnamed competitors) need engineers to build and maintain markdown libraries before returning a root cause. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- AIOps and observability tools: correlation, not causation; "more telemetry makes this worse". [blog__why-multi-hop-incidents-take-so-long-to-remediate.html.txt] [blog__why-incidents-take-so-long-to-remediate.html.txt]
- Competitors are not named in this group. [all 10 files]

### Security, compliance and access
- Capture is read-only (stated for MTTD and SRE and markdown posts). [blog__what-is-mttd.html.txt] [blog__what-is-site-reliability-engineering.html.txt] [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Enterprise requirements the post names (for a buyer to check): access controls, audit logging, data residency, legal and security sign-off. Traversal's own controls are not listed. [blog__why-you-cant-build-ai-sre-with-claude-code.html.txt]
- Deployment residency: on-prem or self-hosted. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]

### Metrics and ROI guidance (as Traversal publishes it)
- MTTD formula: total detection time / number of incidents. [blog__what-is-mttd.html.txt]
- MTTR formula: total time to remediate / number of incidents. Example: 615 min over 5 incidents = 123 min. [blog__what-is-mttr.html.txt]
- ROI guidance: track lower MTTR, fewer high-severity incidents and engineering hours reclaimed. [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]
- Cost of downtime context: ITIC 2024 (over 90% of mid-size and large enterprises: over $300,000 per hour). [blog__what-is-mttd.html.txt] [blog__why-an-ai-sre-that-requires-thousands-of-markdown-files-isnt-a-real-ai-sre.html.txt]

### Roadmap, limitations and gaps
- No roadmap, "coming soon" items, pricing, release dates, changelogs, FAQs about product limits, troubleshooting or known limitations appear in this group. [all 10 files]
- No product-surface details: no UI, navigation, settings, roles, APIs, CLI, MCP tools, webhooks or error codes. [all 10 files]
- Posts stated as not in this group: the "Similar reads" and the "Cloudways reliability operations" customer story (titles only). [blog__what-is-mttr.html.txt] [blog__what-is-software-reliability.html.txt]
- Unclear points are listed in the contradictions section above.
