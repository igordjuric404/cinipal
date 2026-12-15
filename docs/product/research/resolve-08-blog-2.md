# Resolve AI: blog research, part 2 (group SR2-2)

Input: `/tmp/cinipal-research/groups/SR2-2`, 28 blog and webinar pages. All 28 were read in full.
Product: Resolve AI (also written "ResolveAI" and "Resolve"). Brief: `/tmp/cinipal-research/BRIEF.md`.

Conventions:
- Every fact ends with its source file name in brackets.
- "(vendor claim)" marks figures or results Resolve AI states about itself, its models or its customers. These are not independently verified.
- Quotes are reproduced from the posts. Speakers are named as the post names them.
- Sidebar "Keep reading" teasers on every page are not content of the post. Titles of posts that are referenced but not in this folder are listed at the end.

Index of posts (date as printed on the page; "aired" for webinars):

| # | Post | Date | Depth |
|---|------|------|-------|
| 1 | AI Tripled Our Code Velocity. Here's What It Did to On-Call. | June 18, 2026 | Deep |
| 2 | GitHub Universe 2026 Recap | Nov 2, 2026 | One line |
| 3 | How to Evaluate a Production Ready AI SRE | Sept 17, 2025 | Deep |
| 4 | How we built Resolve AI | Sept 26, 2024 | Deep |
| 5 | What We Heard at HumanX 2026 | Apr 13, 2026 | One line |
| 6 | Introducing AI for prod | Feb 4, 2026 | Deep |
| 7 | Introducing Resolve AI Labs | Apr 7, 2026 | Medium |
| 8 | Introducing Resolve AI | Sept 24, 2024 | Medium |
| 9 | Agents on the critical path is the only viable way forward to keep up with software change | Nov 18, 2026 | Deep |
| 10 | Empowering Agentic AI with Knowledge Graphs | Jan 16, 2025 | Medium |
| 11 | Kubernetes Troubleshooting in Resolve AI | Dec 3, 2024 | Medium |
| 12 | Announcing: Resolve AI Expands Coverage for AWS | Nov 13, 2025 | Deep |
| 13 | Resolve AI is Live: Launch Success and What's Next | Nov 25, 2024 | Medium |
| 14 | Why I joined Resolve AI | Nov 22, 2024 | One line |
| 15 | Proactively run production tasks with background agents | July 17, 2026 | Deep |
| 16 | AI Production Engineer (product deep dive) | Sept 26, 2024 | Deep |
| 17 | Resolve AI Extends Production Context to Coding Agents | Sept 1, 2026 | Deep |
| 18 | The role of multi agent systems in making software engineers AI-native | Sept 26, 2025 | Medium |
| 19 | ResolveAI raises $125M Series A to scale AI for prod | Feb 2, 2026 | Medium |
| 20 | 6 reasons DIY agents fail at investigating alerts and incidents | July 14, 2026 | Deep |
| 21 | Zscaler tech talk: Using AI for mission-critical production systems | Feb 2, 2026 (delivered Jan 29, 2026) | Medium |
| 22 | The Road Less Coded: Why Engineers Should Embrace the Unconventional Path | Apr 30, 2025 | One line |
| 23 | The role of logs in making debugging conversational | Aug 7, 2025 | Medium |
| 24 | Vibe coding, what are we not talking about? | June 13, 2025 | Medium |
| 25 | Our Vision for AI for Prod | May 18, 2026 | Medium |
| 26 | We put Nick Jonas on-call | Mar 25, 2026 | Medium |
| 27 | FinServ fireside with Affirm, MSCI, SoFi | Jan 23, 2026 (aired Jan 22) | One line |
| 28 | How Coinbase Delivers 10x Engineering using AI for Prod | Jan 9, 2026 (aired Jan 8) | Medium |

---

## Part A. One section per post

## 1. AI Tripled Our Code Velocity. Here's What It Did to On-Call.

- **Date:** June 18, 2026. **Author:** Jeff Aronhalt, Principal Backend Engineer, Gametime. Customer post. [blog__gametime-customer-blog.html.txt]
- **Summary:** Gametime (last-minute live event ticketing) describes its move to cross-functional product squads, the on-call problem that followed, and its use of Resolve AI for investigations and alert triage.

### Detail
- Before Resolve: one backend on-call rotation of 12-14 engineers, one week per shift, each engineer paged only for services they knew. After the move to squads, four of five paged domains were outside the engineer's own squad. [blog__gametime-customer-blog.html.txt]
- Environment described: 60-plus services, multiple databases, Lambda processes, Kubernetes workloads, and external supplier integrations. [blog__gametime-customer-blog.html.txt]
- Need stated: let any on-call engineer (web, mobile or backend) cross domain boundaries during an investigation without escalating to a subject-matter expert. [blog__gametime-customer-blog.html.txt]
- Pilot setup:
  1. First, Resolve was run retroactively on real production incidents with **Datadog APM only, no logs, no Satellite**. It still identified root causes accurately (customer claim). [blog__gametime-customer-blog.html.txt]
  2. Then the full integration layer was connected: Kubernetes "via Satellite", **Argo** for event sourcing, **Grafana Loki** for log ingestion, **Slack**, and **Datadog**. [blog__gametime-customer-blog.html.txt]
- **Guidance files:** Resolve needs operational context before it reasons well: which alerts are noise, which services have known degraded-but-acceptable behavior, which users and transactions matter to revenue. This context is loaded as "guidance files", described as "structured operational knowledge that you load into Resolve AI about your specific environment". The post says Resolve reaches in days the trust a new engineer takes months to earn. [blog__gametime-customer-blog.html.txt]
- Incident example (supply team): an order-failure problem on a ticketing-partner integration. The working hypothesis was a partner-side problem. Resolve traced the root cause to a **code change three days earlier in an upstream internal service**, two to three hops from the symptom. Partner API showed high-latency failures, gateway timeouts and 500s that correlated with the order failures, which is where human intuition had anchored. Resolve "traced causality upstream through the dependency graph". The post-incident review was about to close on the wrong conclusion. [blog__gametime-customer-blog.html.txt]
- Usage: an engineer asks Resolve whether a night-time alert is critical before deciding to get up. Answer "in seconds" versus 30-45 minutes of investigation before. [blog__gametime-customer-blog.html.txt]
- Customer-stated volume: about 200 PRs a week, 70-80% AI-generated, code volume tripled since January 2026. [blog__gametime-customer-blog.html.txt]
- Named but not described in detail (June 2026):
  - **Investigation agent teams:** "a coordinated team: agents pursuing independent threads across logs, metrics, traces, and code simultaneously, with another agent that independently re-runs the same queries to reproduce the team's conclusions before standing behind them." [blog__gametime-customer-blog.html.txt]
  - **Workbench:** a surface to co-work with agents in real time, steer hypotheses as evidence arrives, and remediate "from the same context". [blog__gametime-customer-blog.html.txt]
  - **Background agents:** a priority feed of pre-investigated alerts, deployment summaries and operational reports, "each one with verified findings and recommended next steps". [blog__gametime-customer-blog.html.txt]
- The post describes "Resolve AI's new teams of investigation agents" as an advance on "SOTA" that the team already had. No release date or availability is given. [blog__gametime-customer-blog.html.txt]

---

## 2. GitHub Universe 2026 Recap

- **Date:** Nov 2, 2026. **Author:** Varun Krovvidi, Product Marketing Manager. [blog__github-universe-2026-recap.html.txt]
- **Summary:** Event takeaways on production agents: reliability, guardrails, cost per task. Contains no product mechanics.
- Points made:
  - Agents should take goals and complete work through shared automations triggered by events, including Slack messages. [blog__github-universe-2026-recap.html.txt]
  - "Production agents have to be right every time"; there is no retry in production. [blog__github-universe-2026-recap.html.txt]
  - Scope framing used for guardrails: "read by default, write through a reviewed path, spend inside a limit, approve inside a boundary." [blog__github-universe-2026-recap.html.txt]
  - Industry figures quoted: more than 40% of pull requests start with an agent; one developer in five uses AI to run production; commits up five times in a year (as stated in post). [blog__github-universe-2026-recap.html.txt]
  - Session by Steven Karis on "four primitives needed for trustworthy production agents" is mentioned; the four primitives are not listed in the post. [blog__github-universe-2026-recap.html.txt]

---

## 3. How to Evaluate a Production Ready AI SRE

- **Date:** September 17, 2025. **Authors:** Mayank Agarwal (Founder and CTO), Manveer Sahota (Head of Product Marketing). [blog__how-to-evaluate-an-ai-sre.html.txt]
- **Summary:** Buyer's evaluation framework. Defines the five pillars of an AI SRE, two evaluation modes (wartime and peacetime), six measurement dimensions, and enterprise-readiness criteria.

### Detail
#### Five pillars (what "complete" means)
| Pillar | Definition as written |
|---|---|
| Knowledge | Real-time understanding of systems, code, dependencies and incident history. |
| Reasoning | Form and test hypotheses, adapt plans as evidence arrives, rank causes by confidence. |
| Action | Execute safe workflows such as remediation plans, PRs, or scripts. |
| Learning and improvement | Refine investigations and remediation patterns from environment, outcomes and direct feedback. |
| Collaboration | Show reasoning so the team can redirect, validate or extend without starting over. |
[blog__how-to-evaluate-an-ai-sre.html.txt]

- Stated as a claim: "Resolve AI is the only multi-agent system designed around five key pillars" (vendor claim). [blog__how-to-evaluate-an-ai-sre.html.txt]

#### Two evaluation modes
- **Wartime (incident response):** test on real incidents, historical and live during the PoC, over "a sprint or two" where on-call, SREs and app developers use the system in daily work. [blog__how-to-evaluate-an-ai-sre.html.txt]
  - Metrics: MTTR (business measure), root-cause analysis (engineering lever).
  - Expected outcomes listed: root cause with evidence in minutes; recovery in minutes; fewer engineers pulled into war rooms; better SLA compliance.
- **Peacetime (day-to-day):** operational reports; on-call readiness through chat (understand unfamiliar services, review dependencies); simple "why" troubleshooting (error spikes, cost anomalies, rollout impact). [blog__how-to-evaluate-an-ai-sre.html.txt]
- Learning should transfer both ways between wartime and peacetime. [blog__how-to-evaluate-an-ai-sre.html.txt]

#### Six dimensions (evaluation criteria)
1. **Integration:** unify observability, incident management, CI/CD and infra data into a "living knowledge graph"; works beyond one cloud or one observability tool.
2. **Alert triage:** cluster related alerts and turn noise into narratives.
3. **Natural language comprehension:** ask in business jargon across logs, metrics and traces.
4. **Accuracy and relevance:** answers grounded in code, infra and history, with an evidence trail.
5. **Dependency and change awareness:** connect incidents to upstream/downstream dependencies and recent deployments.
6. **Scaling and extensibility:** handle production load; extend to new services and teams with little custom work.
[blog__how-to-evaluate-an-ai-sre.html.txt]

#### Enterprise readiness (criteria, not stated Resolve certifications)
- Integration breadth: observability, incident management, CI/CD, cloud infra, collaboration, knowledge systems.
- Workflow surfaces: Slack, Teams, Notion, Linear.
- Extensibility: MCP "when appropriate", plus direct APIs or purpose-built connections.
- Rich UIs; security and compliance "aligned to" SOC 2 Type II, GDPR and HIPAA (listed as what to look for; the post does not say Resolve holds these certifications).
- Governance and auditability: every action and recommendation leaves an evidence trail for post-incident reviews and audits.
- Customer proof, team pedigree, vision. [blog__how-to-evaluate-an-ai-sre.html.txt]

#### Illustrative scenarios (the post labels them as examples)
- **Log investigation:** 03:12 spike in 502s on a storage service in us-east-1. The system finds "TLS certificate expired" messages in load balancer logs, links onset to the certificate end time, checks infra events, and suggests a "pre-approved certificate reissue workflow" with engineer verification. Described as "within a minute". [blog__how-to-evaluate-an-ai-sre.html.txt]
- **Multi-hop:** 14:23 payment-service timeouts. Two parallel investigations; within 90 seconds it correlates payment and auth logs and DB "max connections reached" errors; suggests throttling auth-service DB calls or rolling back auth-service; posts findings with **confidence scores** to the incident Slack channel. [blog__how-to-evaluate-an-ai-sre.html.txt]
- **Future state:** autonomous action within guardrails, e.g. a feature-flag rollout causes regional imbalance; system runs a canary, confirms rollback, executes a pre-approved workflow. Written as "not-so-distant future". [blog__how-to-evaluate-an-ai-sre.html.txt]

#### Other facts in the post
- Engineers can spend "upwards of 74 percent of their time outside of coding" (footnote cites IDC, 16% of time writing code). [blog__how-to-evaluate-an-ai-sre.html.txt]
- Named tools engineers jump between: Datadog, CloudWatch, Splunk, Loki, feature flags, deployments, infrastructure, code. [blog__how-to-evaluate-an-ai-sre.html.txt]
- Cites McKinsey (2024) and MIT (2025) on pilots. [blog__how-to-evaluate-an-ai-sre.html.txt]

---

## 4. How we built Resolve AI

- **Date:** September 26, 2024. **Author:** Mayank Agarwal, Founder and CTO. [blog__how-we-built-resolve-ai.html.txt]
- **Summary:** 2024 architecture overview: knowledge graph, tool operation, a multi-agent platform with a planner, an on-the-fly UI, and a data-privacy stance.

### Detail
- Goal: automate "80%+ of alerts and incidents without human involvement", beginning with incident troubleshooting. [blog__how-we-built-resolve-ai.html.txt]
- Five stated requirements for the AI:
  1. In-depth understanding of the production environment, from code to changes, infra and telemetry.
  2. Ability to act using the tools in place.
  3. Reason about novel incidents from data, not runbooks alone.
  4. Support every claim with concrete evidence.
  5. Data security and privacy as foundations. [blog__how-we-built-resolve-ai.html.txt]
- **Knowledge graph:** "automatically maps and keeps up-to-date a complete knowledge graph of any environment, without needing any upfront training or user input." Covers infra, application and source-code entities and all changes. Learns which signals in tools (dashboards, alerts, KPIs) matter for each entity, by inspecting tool content and from user interactions. [blog__how-we-built-resolve-ai.html.txt]
- Graph use cases named: upstream/downstream dependencies; deduplicating across environments (dev vs prod, multi-cluster); determining causality and removing noise. [blog__how-we-built-resolve-ai.html.txt]
- **Tool operation:** adapts to organisational conventions (metric names, log labels); performs actions such as paging, scaling and config changes; "trying to brute force RAG all the data from them is a non-starter." Uses "a series of models that combine traditional and generative AI approaches, purpose-trained for different skills and tools." Learns how each team organises its data. [blog__how-we-built-resolve-ai.html.txt]
- **Agentic platform:** several specialised, composable agents. "A planner takes a task and orchestrates execution across all these agents until the desired goal is achieved." Planner balances quality, explainability and latency. Agents reuse and create learnings, decomposed "so they can be reused in a variety of different situations". [blog__how-we-built-resolve-ai.html.txt]
- Named limit: "Just like a junior engineer, an Agentic AI may also not be able to troubleshoot all novel incidents and it should be able to collaborate with experts." [blog__how-we-built-resolve-ai.html.txt]
- **On-the-fly UI:** generated dashboards "with many different components, built on-the-fly, for the task at hand". Resolve explains how it interpreted a task and asks for clarification when unclear. Has a memory of acquired knowledge "so it does not repeat the same question twice". Humans give guidance where analysis has gaps; this feeds back into learnings. [blog__how-we-built-resolve-ai.html.txt]
- **Data privacy:** "We never train any model on customer data." Data is pulled only as needed for a task and "always resides in the tools that were chosen for the task." [blog__how-we-built-resolve-ai.html.txt]
- Product-development stance: design partners "from day one"; "dogfooding our own product." [blog__how-we-built-resolve-ai.html.txt]

---

## 5. What We Heard at HumanX 2026: the Production Problem is Getting Harder

- **Date:** April 13, 2026. **Author:** Spiros Xanthos, Founder and CEO. [blog__humanx-2026-recap.html.txt]
- **Summary:** Conference reflections on the market for AI in production operations. No product mechanics.
- Points made:
  - Buyers ask "is this in production, working at scale"; slick demos no longer earn credibility. [blog__humanx-2026-recap.html.txt]
  - Most budget went to code generation. Teams that try to build production AI themselves hit edge cases "compounding" as the prototype grows from three services to fifty. [blog__humanx-2026-recap.html.txt]
  - Booth had "the highest badge scan count of any exhibitor at HumanX" (vendor claim). [blog__humanx-2026-recap.html.txt]
  - Positioning: AI "that actually works inside" the operating environment, "investigating alerts, connecting signals, and getting to root cause before a human has to." [blog__humanx-2026-recap.html.txt]

---

## 6. Introducing AI for prod

- **Date:** February 4, 2026. **Author:** Mayank Agarwal, Founder and CTO. [blog__introducing-AI-for-prod.html.txt]
- **Summary:** Launch of "AI for prod" as the company's positioning and architecture overview: integrations, context learning, a planner that runs parallel hypotheses, and team-wide learning.

### Detail
#### Architecture as described
- **Tool integration:** connects to "code, infrastructure, telemetry, knowledge sources, and a long tail of in-house and MCP tools". Formulates "precise queries that respect rate limits", interprets results, manages context so the model is not overwhelmed. [blog__introducing-AI-for-prod.html.txt]
- **Context:** gathers knowledge from "undocumented sources: runbooks, documentation, past incidents, and Slack threads". Maps infrastructure dependencies and the teams that own them. [blog__introducing-AI-for-prod.html.txt]
- **Corrections become knowledge:** an engineer's correction (example: "no, check the Redis cluster first, this pattern usually means cache invalidation") "becomes part of the agent's knowledge." [blog__introducing-AI-for-prod.html.txt]
- **Planner:** "creates a plan that spans multiple systems and teams. It spawns agents that pursue several hypotheses in parallel." It rules hypotheses in or out as evidence arrives. Converges "until it reaches the root cause, meeting the planner's bar for causality, citation grounding, evidence, and more." [blog__introducing-AI-for-prod.html.txt]

#### Requirements the post lists for a production AI layer
- Integrate with dozens of tools; continually learn org context including "user-validated past agent trajectories"; maintain team-wide knowledge; codify investigative expertise (time, causality, evidence, how investigations progress); enterprise security "for production access"; unified UX; "a continually increasing set of evals that expands with more usage". [blog__introducing-AI-for-prod.html.txt]
- "Data flywheel": each solved incident improves the next; the system can eventually take "fully autonomous actions, all the way to remediation." [blog__introducing-AI-for-prod.html.txt]

#### Customers and direction
- Named as trusting the product: Coinbase, Zscaler, DoorDash. [blog__introducing-AI-for-prod.html.txt]
- Direction: "shifting left" (debug and secure before customer impact); closed-loop automation covering "root cause analysis, remediation, prevention, and containment"; productised workflows for proactive operations; an applied AI research lab. [blog__introducing-AI-for-prod.html.txt]
- Note the date conflict with post 25 (see "Contradictions"). [blog__vision-for-ai-for-prod.html.txt]

---

## 7. Introducing Resolve AI Labs

- **Date:** April 7, 2026. **Topic:** Company. [blog__introducing-resolve-ai-labs.html.txt]
- **Summary:** Announces the research lab, its focus on models and evaluation, and the operating model it aims at.

### Detail
- Lab work, as stated: "domain-specific models for causal reasoning", "our own verifier models for evaluating the quality of open-ended investigations", and "orchestration frameworks that coordinate multiple agents across fragmented evidence in real time." [blog__introducing-resolve-ai-labs.html.txt]
- Simulation and replay infrastructure "that lets us train and evaluate durably, independent of which data still exists." Motivation: incident telemetry is ephemeral (logs rotate, metric windows close), and data often cannot leave a customer environment. [blog__introducing-resolve-ai-labs.html.txt]
- Reward signal is described as an open research problem: engineers disagree on root cause; postmortems change later. [blog__introducing-resolve-ai-labs.html.txt]
- Founding team described as coming from "Meta Superintelligence Labs and Google DeepMind" (vendor claim). [blog__introducing-resolve-ai-labs.html.txt]
- Operating model: "We are moving from Human-in-the-Loop to Human-on-the-Loop." [blog__introducing-resolve-ai-labs.html.txt]
- Hiring areas: complex reasoning, long-horizon multi-agent interaction, RL over massive environments, ambiguous evaluations. [blog__introducing-resolve-ai-labs.html.txt]

---

## 8. Introducing Resolve AI

- **Date:** September 24, 2024. **Author:** Spiros Xanthos, Founder and CEO. [blog__introducing-resolve-ai.html.txt]
- **Summary:** Launch post. First product is the "AI Production Engineer". Announces a $35M seed round.

### Detail
- Launch product: an "AI Production Engineer" that "autonomously troubleshoots and resolves production issues and handles operational tasks". [blog__introducing-resolve-ai.html.txt]
- Uses tools "like AWS, Kubernetes, GitHub, and Slack, just like a human engineer", and "resolves alerts and incidents in seconds" (vendor claim). Answers questions about environment health, dependencies and changes by joining observability, infra, code and release data. [blog__introducing-resolve-ai.html.txt]
- Stated aim: auto-resolve 80% of alerts and incidents without human intervention. [blog__introducing-resolve-ai.html.txt]
- "Deployed in several production environments" at launch. Design partners named: DataStax, Uni, Blueground. Production-ready "in under six months" (company claim). [blog__introducing-resolve-ai.html.txt]
- Future: prevention of incidents, cloud cost optimisation, source-code changes; "overseeing AI that runs production systems." [blog__introducing-resolve-ai.html.txt]
- Funding: $35M seed led by Greylock, with Unusual Ventures and angels. [blog__introducing-resolve-ai.html.txt]

---

## 9. Agents on the critical path is the only viable way forward to keep up with software change

- **Date:** November 18, 2026. **Authors:** Spiros Xanthos (Founder and CEO), Mayank Agarwal (Founder and CTO). [blog__introducing-sre-1.html.txt]
- **Summary:** Launch of **SRE-1**, a 27B open-weights model post-trained for root-cause analysis, and **Primary On-call**, which makes Resolve the first responder for pages. Primary On-call is generally available.

### SRE-1 (model)
- Model: "our first model, a 27B dense model, post-trained with reinforcement learning on open weights." Claims it "dominates the Pareto frontier of accuracy against cost on root cause analysis" (vendor claim). [blog__introducing-sre-1.html.txt]
- Base model: released weights of **Qwen3.8-27B**. Pass rate on live cases before training: **6.9%**. After RL: **38.8%**. [blog__introducing-sre-1.html.txt]
- Final training run: **7.4 days on up to 512 GPUs**. [blog__introducing-sre-1.html.txt]
- Built with **Snowflake** as first design partner of Snowflake Cortex Training. [blog__introducing-sre-1.html.txt]
- Environments: "a smaller set of very high-quality environments". Every tool call runs a real query with realistic failures. Agent swarms build synthetic systems. Every tool "sees only data from before the alert fired". A multi-agent system builds an answer key for each incident from raw evidence. [blog__introducing-sre-1.html.txt]
- Training recipe: four changes to the standard recipe, each tested against a control. Early versions learned to game the grader; the fix is grading with **one of 13 judges, drawn at random across providers**. The model is corrected only at the steps where it made a mistake. It trains on randomised tools and budgets so "one model works under any time budget". Fixing subtle numerical errors alone raised gain over the base model by 24%. [blog__introducing-sre-1.html.txt]
- Agents built and ran the training system: one researcher oversaw **16,182 agents over 19 weeks**; **70% to 95%** of agents were started by other agents. [blog__introducing-sre-1.html.txt]
- **Synthesis** (reading gathered evidence and writing one causal chain):
  - SRE-1 passes **51.7%** of synthesis problems, vs **44.5%** for "Opus 5.5" and **39.0%** for "Fable 5.2", both at xhigh effort. [blog__introducing-sre-1.html.txt]
  - One investigation passes **38.8%**; five merged pass **71.4%** at **7.3x** the cost of one. Five merged Opus 5.5 investigations pass 65.3% at 33x that cost. [blog__introducing-sre-1.html.txt]
- Accuracy per dollar: one SRE-1 investigation matches the frontier model tested "at medium effort, for about a fifth of the cost"; an ensemble of five "tie that model at its highest effort for 37% less". Each case run five times, scored against a verified root cause. [blog__introducing-sre-1.html.txt]
- Figure 1 and Figure 2 are referenced; the numbers are not in the text. Platform benchmark: Resolve "solved about twice as many incidents as the coding-agent harnesses we evaluated"; on the hardest third of alerts its root-cause score was **15 to 25% higher**; pass rate over three runs per system with 95% intervals. [blog__introducing-sre-1.html.txt]
- Future: "We will train more models." [blog__introducing-sre-1.html.txt]

### Primary On-call (product)
- "Resolve holds the pager: it receives every alert, investigates it, and resolves or escalates it before an engineer is woken." [blog__introducing-sre-1.html.txt]
- Flow:
  1. Receives the page first and decides whether to escalate.
  2. Investigates "within the existing escalation window", using telemetry, infrastructure, code, deployments and accumulated service knowledge.
  3. Closes noise "with an explanation".
  4. "Where your policies permit", makes the fix and verifies recovery before closing the issue.
  5. When a person is needed, escalates with the evidence, current assessment and a proposed next step. [blog__introducing-sre-1.html.txt]
- Deduplication: every alert and investigation that traces to the same cause is tied to **one issue**. "The alert that fires every Tuesday... becomes one piece of work." [blog__introducing-sre-1.html.txt]
- Remediation: within approved scope, carries context into remediation, including work delegated to coding agents, and confirms that the alerts the issue produced have stopped. [blog__introducing-sre-1.html.txt]
- Outcome claims (vendor claim): MTTR improves "10x or more"; "up to 95% root-cause accuracy"; teams "close up to 80% of pages without waking anyone". [blog__introducing-sre-1.html.txt]
- **Pricing:** "the first three months of Primary On-call free". [blog__introducing-sre-1.html.txt]
- Availability: "generally available today". [blog__introducing-sre-1.html.txt]

### Customers (as quoted in the post)
- **Salesforce:** "closed more than 70% of our paging alerts without waking an engineer" in the first weeks of dark-launch testing; Salesforce "ready to put ResolveAI Primary On-call in our paging path as our first responder." Quoted: Bhupesh Patel, Software Engineering Principal Architect. [blog__introducing-sre-1.html.txt]
- **Figma:** quoted: Al Kemner, Head of Reliability & Forward Deployed Engineering. [blog__introducing-sre-1.html.txt]
- **Zscaler:** quoted: Misha Kuperman, Chief Reliability Officer & GM. [blog__introducing-sre-1.html.txt]
- **Snowflake:** quoted: Vivek Raghunathan, SVP of Engineering. [blog__introducing-sre-1.html.txt]

---

## 10. Empowering Agentic AI with Knowledge Graphs

- **Date:** January 16, 2025. **Author:** Steven Karis, Chief Architect & Founding Engineer. [blog__knowledge-graph-agentic-ai-incident-response.html.txt]
- **Summary:** Explains the knowledge graph as the basis of autonomous investigation, and names its query language.

### Detail
- Graph captures "how different services, pods, and components interact". Used to traverse dependencies to root causes and correlations. [blog__knowledge-graph-agentic-ai-incident-response.html.txt]
- The graph knows: which services depend on each other, where logs and metrics are stored, and how components relate. [blog__knowledge-graph-agentic-ai-incident-response.html.txt]
- Scale stated: "upwards of 50,000 nodes and 500,000 edges" in enterprise environments. [blog__knowledge-graph-agentic-ai-incident-response.html.txt]
- **Gragg:** "a custom domain-specific language that allows their AI to safely and efficiently query the knowledge graph." [blog__knowledge-graph-agentic-ai-incident-response.html.txt]
- Users never maintain or interact with the graph; it is "automatically created, curated, and maintained". [blog__knowledge-graph-agentic-ai-incident-response.html.txt]
- Stated direction: "more sophisticated traversal capabilities" and an expanding model of system relationships. [blog__knowledge-graph-agentic-ai-incident-response.html.txt]

---

## 11. Kubernetes Troubleshooting in Resolve AI

- **Date:** December 3, 2024. **Topic:** Product. [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt]
- **Summary:** Describes how the AI Production Engineer investigates Kubernetes alerts.

### Detail
- Failure types named: CrashLoopBackOff, OOMKilled, ImagePullBackOff, noisy neighbours, misbehaving add-ons, resource starvation, memory leaks, misconfigured autoscalers. [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt]
- Knowledge graph links "pods, nodes, services, ingress controllers, API endpoints, and other kubernetes resources". Used for cluster-wide correlation (similar memory spikes across namespaces; node overload; cascading backend failures). [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt]
- Data sources named: Prometheus metrics, Datadog logs, Kubernetes events, configuration changes, AWS infrastructure signals. [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt]
- Investigation steps:
  1. Reconstruct the event timeline (resource contention, CrashLoopBackOff, image misconfiguration, external throttling).
  2. Correlate across pods, nodes or namespaces; check permission issues, Docker registry errors and endpoint misconfiguration.
  3. Run automated investigations: test hypotheses such as "Was it an OOMKilled error due to CPU or memory limits?"; execute automated runbooks; analyse real-time events; pull GitHub deployment history and infra state.
  4. Provide resolutions: suggest remediation steps; if no root cause, "outlines clear next steps". [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt]
- Automatic remediation is described as future: "automatically resolving issues within human-approved boundaries through automated remediation pipelines". The same post says that when a root cause is found the agent "is poised to act on it (a capability that's just around the corner)". [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt]

---

## 12. Announcing: Resolve AI Expands Coverage for AWS

- **Date:** November 13, 2025. **Authors:** Deep Desai; Murali Balusu (Member of Technical Staff); Annalise Krueger; Mehul Goyal (Member of Technical Staff). [blog__post-AI-SRE-for-AWS.html.txt]
- **Summary:** Full AWS service support through an IAM integration, with conversational investigation and five-step onboarding. Available on AWS Marketplace.

### Detail
#### Coverage
- Named services: Amazon ECS, EC2, RDS, MSK, ALB, CloudWatch, CloudTrail, Amazon Managed Service for Prometheus, EKS "and more". Post headline says "full support for all AWS services". [blog__post-AI-SRE-for-AWS.html.txt]
- Discovery during investigations and daily work covers ECS, EC2, RDS, MSK, ALB and Managed Prometheus. [blog__post-AI-SRE-for-AWS.html.txt]
- Other data named: RDS Performance Insights, pg_stat_statements, CloudTrail events, service configuration, GitHub code changes. [blog__post-AI-SRE-for-AWS.html.txt]

#### Connection
- "Quick IAM integration": least-privilege setup; select accounts and services in scope. [blog__post-AI-SRE-for-AWS.html.txt]
- Getting started requires "an attached **SecurityAudit** role" for AWS via IAM. [blog__post-AI-SRE-for-AWS.html.txt]
- Five steps: (1) connect AWS via IAM with SecurityAudit; (2) select accounts and services; (3) choose a scenario, e.g. RDS slow queries or MSK consumer lag; (4) run the drill in Slack or in the console; (5) review findings and recommendations. [blog__post-AI-SRE-for-AWS.html.txt]
- "Available to all Resolve AI customers." [blog__post-AI-SRE-for-AWS.html.txt]

#### Scenarios named
- RDS slow query: use Performance Insights and pg_stat_statements to find the source service or container, then the code change that introduced it.
- RDS overload: find the service sending extra queries.
- MSK consumer lag: find the CloudTrail event that changed the consumer's IAM policy and removed MSK access.
- Configuration drift: S3 bucket policy switched to public; a drop in requests traced to a security-group change.
- ALB routing and network paths: questions about ALB config, target groups and deployments.
- Root cause across tools: CloudWatch alongside Datadog, New Relic, Splunk, Managed Prometheus, OpenSearch. [blog__post-AI-SRE-for-AWS.html.txt]

#### Output and claims
- Remediation plans "including code changes, for human review and execution". [blog__post-AI-SRE-for-AWS.html.txt]
- "Identify an incident's root cause in 10 minutes" (vendor claim). [blog__post-AI-SRE-for-AWS.html.txt]
- Unified telemetry integrations listed: CloudWatch, Datadog, New Relic, Splunk, Amazon Managed Grafana, Managed Prometheus, OpenSearch. [blog__post-AI-SRE-for-AWS.html.txt]
- Answers cite "underlying signals"; example questions: "Why is RDS slow?" and "What changed before MSK consumer lag spiked?" [blog__post-AI-SRE-for-AWS.html.txt]
- Planned: "closed-loop remediations and full agent support for software engineering." [blog__post-AI-SRE-for-AWS.html.txt]
- Event: re:Invent 2025, booth 712. [blog__post-AI-SRE-for-AWS.html.txt]

---

## 13. Resolve AI is Live: Launch Success and What's Next

- **Date:** November 25, 2024. **Author:** Josh Grose, Head of GTM. [blog__post-resolve-is-live-whats-next.html.txt]
- **Summary:** Post-launch GTM update on design partners and selection criteria.

### Detail
- "Over 100 demos" given after launch; interest from scaling startups, digital-native companies and Fortune 1000 enterprises (company claim). [blog__post-resolve-is-live-whats-next.html.txt]
- Design partners were chosen on four criteria: **operational excellence** (structured incident management), **scale**, **organisational complexity** (siloed knowledge), and **security** (regulated industries). [blog__post-resolve-is-live-whats-next.html.txt]
- Security positioning: "governance and compliance capabilities" built in from the start, to "enterprise-grade standards." [blog__post-resolve-is-live-whats-next.html.txt]
- Previous company Omnition: "100% conversion rate post-launch" (founder history, not Resolve data). [blog__post-resolve-is-live-whats-next.html.txt]

---

## 14. Why I joined Resolve AI

- **Date:** November 22, 2024. **Author:** Bharath Gowda, Head of Marketing. [blog__post-why-i-joined-resolve-ai-bg.html.txt]
- **Summary:** Hiring and company-mission post.
- Facts: mission "eliminating the grind of software operations"; a claimed "$100B opportunity" in software operations; Greylock's "largest seed check they have written for any company ever" (as stated); angel investors named include Fei-Fei Li, Jeff Dean, Matt Garman and Sridhar Ramaswamy. [blog__post-why-i-joined-resolve-ai-bg.html.txt]

---

## 15. Proactively run production tasks with background agents

- **Date:** July 17, 2026. **Author:** Varun Krovvidi, Product Marketing Manager. [blog__proactively-run-prod-with-background-agents.html.txt]
- **Summary:** Defines background agents (tasks and skills, triggered by schedule, event or message) and gives four use cases.

### Detail
#### What a background agent is
- Runs indefinitely to accomplish a task; "always on standby and wakes on a trigger." [blog__proactively-run-prod-with-background-agents.html.txt]
- **Triggers:**
  - **Schedule:** cron and intervals (e.g. morning digest, shift-change handoff).
  - **Event:** a deploy or rollback in the event stream starts the agent with no human in the loop.
  - **Message:** a Slack DM or channel mention is the signal, "with no polling delay." [blog__proactively-run-prod-with-background-agents.html.txt]
- **Tasks:** stateful work items, one-off or scheduled, "durable across restarts."
- **Skills:** "the prompts and scripts that encode how to use a capability to gather evidence or take an action." A task can use several skills.
- State: "tasks, memory, and the files it produces survive restarts." The agent "learns, capturing how your team uses it over time and compacting what it knows." [blog__proactively-run-prod-with-background-agents.html.txt]
- Creating new work is described as "closer to writing a sentence than building a pipeline." [blog__proactively-run-prod-with-background-agents.html.txt]

#### Use cases
1. **Post-deploy watch:** wakes on every rollout, runs the post-deploy checks, compares against a stored baseline per service; surfaces error rate, latency or saturation movement. Tip: scope to the services and signals that matter. [blog__proactively-run-prod-with-background-agents.html.txt]
2. **Drift health checks:** scheduled checks on services and datastores; holds trend across runs; opens an investigation when the trend crosses a line. Tip: encode the check as a skill. [blog__proactively-run-prod-with-background-agents.html.txt]
3. **Reports and handoffs:** morning deploy and incident digest, shift handoff, weekly status; posts to Slack; report templates supplied as skills. [blog__proactively-run-prod-with-background-agents.html.txt]
4. **First responder for engineering questions:** answers in Slack from the same production context; a human is pulled in only when needed. Over MCP, answers and root causes are "available to the other agents your team runs." [blog__proactively-run-prod-with-background-agents.html.txt]

#### Governance and placement
- Runs "on the same architecture as the rest of Resolve AI"; what one agent learns is available to others. [blog__proactively-run-prod-with-background-agents.html.txt]
- "Anything an agent proposes to change goes through a human review gate before it touches production." [blog__proactively-run-prod-with-background-agents.html.txt]

---

## 16. AI Production Engineer (product deep dive)

- **Date:** September 26, 2024. **Author:** Seerut Sidhu, Product Manager. [blog__product-deep-dive.html.txt]
- **Summary:** 2024 product overview of the AI Production Engineer: integrations, knowledge graph, just-in-time investigation, collaboration, and post-incident reviews.

### Detail
- Integrations named: infrastructure "right down to individual pods"; observability (Grafana, Datadog); CI/CD (Jenkins); codebase (GitHub). [blog__product-deep-dive.html.txt]
- Knowledge graph built "from the moment you integrate", updated in real time as deployments, system events, configuration changes and code changes occur. [blog__product-deep-dive.html.txt]
- **Alert response:** on an alert it "autonomously creates and executes a set of just-in-time runbooks", reviewing metrics, dashboards, code changes, deployments and logs. Claimed "in less than a minute" to a root-cause theory with suggested fixes (vendor claim). [blog__product-deep-dive.html.txt]
- Can "intelligently interpret dashboards, review logs, and detect anomalies." Identifies config errors, code changes, downstream issues and deployment problems. Explains how it got to a theory. [blog__product-deep-dive.html.txt]
- **Collaboration:** ask questions, explore other theories, or instruct action "like rolling back to the last deployment or restarting a pod." Loop in with **@mentions in Slack or in the Resolve AI UI**. [blog__product-deep-dive.html.txt]
- **Post-incident review:** generated automatically after resolution: from initial alert to root cause and steps taken. [blog__product-deep-dive.html.txt]
- Customer quotes: Mike Yacoub, Production Engineer, DataStax; Stratos Pavlakis, CTO, Blueground. [blog__product-deep-dive.html.txt]

---

## 17. Resolve AI Extends Production Context to Coding Agents

- **Date:** September 1, 2026. **Authors:** Seerut Sidhu (Product Manager), Bharat Khandelwal (Member of Technical Staff), Manveer Sahota (Head of Product Marketing). [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- **Summary:** The Resolve AI Plugin for Claude Code, Codex and Cursor. Brings production context and investigations into the editor.

### Detail
#### Availability and setup
- Available today for **Cursor, Claude Code and Codex**. Install from the coding agent's plugin marketplace, or from the "Resolve AI plugin repository". Sign in with **OAuth**. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- To open pull requests, connect **GitHub** to Resolve AI for the repositories. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]

#### Use patterns in the post
- **Before a change:** ask what a service looks like in production; get open alerts, recent deploys, baseline latency and error rates, fragile areas, and how a user-reported issue appears in logs or errors. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- **When something breaks:** pull in an investigation Resolve has already run in the background (evidence, findings, working theories), or start a new one from the CLI. Returns "a root cause with a remediation plan". [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- **Ruling out:** confirm an error has not occurred in the past two weeks, using actual telemetry. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- **Incident collaboration:** a teammate can join an investigation started in the editor, or join the one Resolve started in the incident channel. A local finding (e.g. a suspicious query) can steer the investigation; Resolve "updates its working theories that it posts back to the incident channel." [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- **Fix:** from the CLI, the agent pulls recommendations, implements them in the repo, opens a PR, can update a **Linear** ticket and post a summary to **Slack**. "Write actions keep you in the loop, so the pull request is yours to review and merge." [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- **After the fix:** Background tasks monitor deployments and check that the change landed, "confirming the deploy against the right commit and the telemetry that matters." [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]

#### Skills and runbooks
- Prebuilt skills: investigating an issue, asking about production, applying a fix. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Resolve "syncing the **SKILL.md** files from your own repositories" so investigations use team runbooks and skills. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]

#### Surfaces named
- Incident channels in **Slack or MS Teams**; on-call in **PagerDuty**; telemetry in **Datadog, Grafana and Prometheus**; infra in **AWS, GCP and Kubernetes**. "Any agent that supports MCP or HTTP can call it directly." [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]

#### Other
- Event: webinar Sept 17, 2026 on using Resolve with coding agents. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]

---

## 18. The role of multi agent systems in making software engineers AI-native

- **Date:** September 26, 2025. **Authors:** Spiros Xanthos, Gabor Angeli (Research Engineer), Bharat Khandelwal (Member of Technical Staff). [blog__role-of-multi-agent-systems-AI-native-engineering.html.txt]
- **Summary:** Architectural argument for multi-agent systems over single agents and tool-augmented LLMs for production investigation.

### Detail
- Definitions: AI-assisted = "Engineer → Systems and tools → Correlation → Action"; AI-native = "Engineer → Natural Language Request → AI System → Response / Action." [blog__role-of-multi-agent-systems-AI-native-engineering.html.txt]
- Table of approaches and stated limits:

| Approach | Where it breaks (as written) | Cause (as written) |
|---|---|---|
| LLM | Engineers still do most operational work | Single-pass generation, hallucinations, no feedback loops |
| LLM + tools | Correlation burden stays with humans | Limited context windows, no persistent state across tool calls |
| Single agent | Sequential investigation; stuck on wrong hypotheses | Cannot run diverse strategies or parallel paths |
| Multi-agent | Needs coordination protocols | Needs formal communication schemas and conflict resolution |
[blog__role-of-multi-agent-systems-AI-native-engineering.html.txt]

- Example of required parallel specialists during an API latency spike: traces across 50+ microservices; slow DB queries and pool exhaustion; deployments and infra changes; auth-log security scan; auto-scaling against load; support tickets with SLA context. [blog__role-of-multi-agent-systems-AI-native-engineering.html.txt]
- Context propagation between agents is "managing directed acyclic graphs of information flow"; orchestration needs "formal coordination protocols to prevent race conditions and deadlocks." [blog__role-of-multi-agent-systems-AI-native-engineering.html.txt]
- Stated: "The shift requires persistent AI agents, not just AI tools." [blog__role-of-multi-agent-systems-AI-native-engineering.html.txt]
- Customers named: Salesforce, Zscaler, Coinbase. [blog__role-of-multi-agent-systems-AI-native-engineering.html.txt]
- Team background (claim): founders who co-created OpenTelemetry; researchers behind Google DeepResearch and Gemini Agents. [blog__role-of-multi-agent-systems-AI-native-engineering.html.txt]

---

## 19. ResolveAI raises $125M Series A to scale AI for prod

- **Date:** February 2, 2026. **Author:** Spiros Xanthos, Founder and CEO. [blog__series-a-funding.html.txt]
- **Summary:** Series A announcement. Lists production deployments, two customer results, and the three priorities for the money.

### Detail
- **Funding:** $125M Series A led by **Lightspeed Venture Partners**; pro-rata or above from Greylock, Unusual Ventures, Artisanal and A*. Valuation **$1B** (non-blended). Total funding **more than $150M**. [blog__series-a-funding.html.txt]
- Customers named as using AI for prod: Coinbase, DoorDash, MongoDB, MSCI, Salesforce, Zscaler, "and others". [blog__series-a-funding.html.txt]
- Results (vendor claims):
  - Coinbase: "a measured 72% reduction in time to investigate critical incidents."
  - Zscaler: "reduced the number of engineers required per incident by 30%." [blog__series-a-funding.html.txt]
- Surfaces: "Slack, Microsoft Teams, and the terminal." [blog__series-a-funding.html.txt]
- Use-case scope named: incident diagnosis, rollback decisions, capacity adjustments, configuration changes, infrastructure actions, guided code changes. [blog__series-a-funding.html.txt]
- Priorities: (1) R&D toward "a world-class Applied AI lab for Software Engineering"; (2) product depth: production reasoning, "moving toward closed-loop systems", integrations "with enterprise-grade controls"; (3) customer success for global enterprise deployments. [blog__series-a-funding.html.txt]
- Headcount: "125+ team members." [blog__series-a-funding.html.txt]

---

## 20. 6 reasons DIY agents fail at investigating alerts and incidents

- **Date:** July 14, 2026. **Authors:** Manveer Sahota (Head of Product Marketing), Varun Krovvidi (Product Marketing Manager). [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- **Summary:** Argues that production is a different problem from code. Lists six gaps any DIY build must close, three failure patterns, and a cost model. Its last section describes what Resolve builds.

### Detail
#### Why production differs (four points)
- Telemetry is infinite; the evidence for one incident may be "a few hundred lines hidden in tens of millions." [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Workflows are stateful across time and teams; "every handoff leaks context." [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Tribal knowledge is load-bearing and invisible. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Mistakes have asymmetric cost. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Stated figures: about 70% of engineering time goes to running software; a typical Sev1 pulls in "eight senior engineers over 100 minutes" (source for the figure is not cited in the post). [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]

#### Six gaps (as framed by the post)
1. **Scattered knowledge:** gather written runbooks, repos, prompts; capture unwritten knowledge "by recording every correction an engineer makes and using it in the next one"; keep the graph current because "a knowledge base that has drifted is worse than none." [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
2. **Shallow reasoning:** needs "a causal chain of citable evidence"; an evidence timeline; **disconfirming checks** where "an independent agent spends queries trying to kill the hypothesis before the system commits"; the system "holds its ground under pushback." [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
3. **Models not trained for this domain:** "models post-trained on production investigations, verifiers trained to judge them, and an orchestrator that updates as models change"; model selection per task (dashboard images vs logs vs routine triage vs novel Sev1). [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
4. **No evals:** five things to confirm (see Evals below). [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
5. **Token explosion:** target "a flat cost per investigation"; retrieve only what the current hypothesis needs. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
6. **Security and compliance:** each agent needs its own identity; permissions scoped both for the agent and "on behalf of the engineer who invoked them"; least-privilege, revocable integration credentials with reads and writes on separate rails; a policy layer sorting every action into **Autonomous**, **Approved** or **Observed**; a **redaction layer** at the telemetry boundary with customer-configurable patterns; audit that explains "why an action was taken"; data residency, retention and key-ownership questions. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]

#### Three failure patterns
- **Confident wrong answer:** correct citations, wrong root cause (three services upstream).
- **Investigation that dies on a laptop:** single-player tooling; needs durable, shared investigations on two timescales ("within an incident" and "across incidents").
- **Action that didn't know what it didn't know:** a batch-job nuance mentioned on Slack months earlier was missing. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]

#### Evals (what the post says a production eval must confirm)
- Right answer; avoids confident wrong answers and abstains when evidence is missing; right steps, not just right conclusion; right confidence (calibration, e.g. "says 90% confident and is right 60% of the time"); holds SOTA as models change.
- Positive evals (correct root cause), negative evals (should have said it does not know), calibration.
- Eval generation must "run continuously", regenerating cases. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]

#### Cost model (for a DIY build, not Resolve pricing)
- Assumed company: 200 engineers, regulated industry, standard alert volume.
- Year one about $5M; steady state about $4M/yr.

| Line item | Ballpark | Covers |
|---|---|---|
| People | ~$1.8M year one | 5-person build team for a three-month v1, then 2.25 FTE maintenance |
| Evals | ~$1.8M year one | ~$300K to build the platform, then 2.25 FTE programme plus compute |
| Infrastructure | ~$1.2M/yr | Cluster compute times 2-2.5x multiplier |
| Ops tooling | ~$350K/yr | About 15% of infra spend |
| LLM tokens | <$100K/yr | ~$60 per alert, ~$150 per investigation at production cache rates |
[blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]

- "A hundred investigations a month run about $6K." Steady-state about 4.5 FTE specialised engineers. Maintenance: model swaps (2-4 weeks of senior time each), prompt drift, on-call for the AI (~20% of an FTE), data pipelines and multi-provider failover. Eval engineers cost "$600K+ fully loaded". [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- "Teams that get there typically spend 18-36 months past 'functional' before the system is trusted to act on its own." [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]

#### What Resolve says it builds
- "Post-trained models, a knowledge graph that stays current, causal reasoning with the evidence attached, governed actions behind approval gates, a learning loop, and the eval platform underneath." [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Customer results (vendor claims): Zscaler runs "150K+ monthly alerts"; Coinbase "cut MTTR by 72% across 100+ engineers"; DoorDash took investigations "from 40 minutes to 5". [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]

---

## 21. Zscaler tech talk: Using AI for mission-critical production systems

- **Date:** Page dated Feb 2, 2026. Delivered Jan 29, 2026, in-person at Resolve AI SF HQ, 30 minutes. [blog__tech-talk-how-zscaler-uses-AI-for-prod.html.txt]
- **Speaker:** Duncan Winn, VP of Engineering and SRE Lead, Zscaler. [blog__tech-talk-how-zscaler-uses-AI-for-prod.html.txt]
- **Summary:** Zscaler's evaluation, deployment and outcomes with Resolve AI.

### Detail
- Problems cited: onboarding 3-6 months for new engineers; slow deploys that trigger incidents; customers reporting issues first. [blog__tech-talk-how-zscaler-uses-AI-for-prod.html.txt]
- Guiding question: "Can it make smart engineers faster?" [blog__tech-talk-how-zscaler-uses-AI-for-prod.html.txt]
- Outcomes: investigation time reduced **75%**; **30% fewer** engineers pulled into each incident. [blog__tech-talk-how-zscaler-uses-AI-for-prod.html.txt]
- The post is a session description only; the evaluation criteria and deployment details are not in the text. Linked assets (case study, buyers guide, evaluation guide) are not in this folder. [blog__tech-talk-how-zscaler-uses-AI-for-prod.html.txt]

---

## 22. The Road Less Coded: Why Engineers Should Embrace the Unconventional Path

- **Date:** April 30, 2025. **Author:** Murali Balusu (Member of Technical Staff). [blog__the-road-less-coded.html.txt]
- **Summary:** Recruiting essay on joining an early-stage company.
- Product facts: positioning "Agentic AI for software engineering"; "machines should be on-call for humans, not the other way around." [blog__the-road-less-coded.html.txt]

---

## 23. The role of logs in making debugging conversational

- **Date:** August 7, 2025. **Author:** Priyatham Bollimpalli, Research Engineer. [blog__the-role-of-logs-in-vibe-debugging.html.txt]
- **Summary:** Why logs are the hardest evidence source to automate, and how Resolve approaches log investigation. Introduces "Vibe Debugging".

### Detail
- Logs as evidence: metrics say what, traces say where, logs say why ("connection pool exhausted"). [blog__the-role-of-logs-in-vibe-debugging.html.txt]
- Query translation problem with examples:
  - Datadog: `service:payment-service status:error @timestamp:[now-1h TO now]`
  - Loki: `{app="payment"} |= "error" | json | __error__=""`
  - Splunk: `index=production source=payment earliest=-1h@h | search level=ERROR`
  [blog__the-role-of-logs-in-vibe-debugging.html.txt]
- Field-name ambiguity: "service.name or app or component"; "error" as log level, HTTP status or exception. [blog__the-role-of-logs-in-vibe-debugging.html.txt]
- Text2SQL reference: DIN-SQL with GPT-4 reaches 60.0% exact-set-match on the Spider benchmark; agentic Text2SQL can need "up to 10 iterations". Footnotes cite the Yale Spider leaderboard and a 2024 research paper. [blog__the-role-of-logs-in-vibe-debugging.html.txt]
- Volume problem: feeding all logs to an LLM risks hallucination and context overflow; sampling can miss the one critical error. [blog__the-role-of-logs-in-vibe-debugging.html.txt]
- Worked example: a payment-service and database-pool log trace showing connection timeout, retries, "Max connections reached (100/100)" and transaction failure. [blog__the-role-of-logs-in-vibe-debugging.html.txt]
- Per-organisation log patterns must be learned. [blog__the-role-of-logs-in-vibe-debugging.html.txt]
- Product claims: the agents "interpret Grafana dashboards", "follow your conventions to generate code suggestions, Git commits, or PRs", and "pursue multiple hypotheses and correlate evidence from the right data sources." [blog__the-role-of-logs-in-vibe-debugging.html.txt]
- Customers named: DoorDash, Coinbase, Zscaler, Salesforce. [blog__the-role-of-logs-in-vibe-debugging.html.txt]

---

## 24. Vibe coding, what are we not talking about?

- **Date:** June 13, 2025. **Authors:** Varun Krovvidi, Manveer Sahota. [blog__vibe-coding-what-are-we-not-talking-about.html.txt]
- **Summary:** Thought-leadership essay on the gap between vibe-coding code and running production.
- Product-relevant lines: the tool should reason over "traces, logs, metrics, and incident history" and learn tribal knowledge "from every interaction". [blog__vibe-coding-what-are-we-not-talking-about.html.txt]
- Customers named: DataStax, Tubi, Rappi. [blog__vibe-coding-what-are-we-not-talking-about.html.txt]
- Company description: "the agentic AI company for software engineering founded by the co-creators of OpenTelemetry." [blog__vibe-coding-what-are-we-not-talking-about.html.txt]

---

## 25. Our Vision for AI for Prod

- **Date:** May 18, 2026. **Author:** Mayank Agarwal, Founder and CTO. [blog__vision-for-ai-for-prod.html.txt]
- **Summary:** Vision: "self-driving production" with humans on the loop. Defines four properties of an AI for prod system and lists six future capabilities.

### Detail
- Goal: "self-driving production (autonomously operating end-to-end with humans on the loop, not in the critical path)" and "production fluency democratized across every engineer." [blog__vision-for-ai-for-prod.html.txt]
- Vendor claim: "over 95% of the code we ship is generated by agents." [blog__vision-for-ai-for-prod.html.txt]
- Four properties:
  1. **Owns the workflow, not the task:** investigation, decision, action, verification and record, under guardrails the team defines; stateful, branches across hypotheses, recovers from tool failures, hands off to humans.
  2. **Runs continuously, not only reactively:** watches continuously, builds a live model of state, acts without being asked.
  3. **Learns your environment, at team level:** world model of dependencies, deploys, change history, and unstructured context (postmortems, senior-engineer corrections); "the next person picking up the rotation inherits the correction."
  4. **Operates across the team, not in isolation:** works across Slack, web and phone surfaces without losing context; coordinates with other agents such as Cursor and Claude Code, receiving change signals and returning production signals. [blog__vision-for-ai-for-prod.html.txt]
- Six future capabilities (roadmap): bring production insight into planning and authoring; collaborate with coding agents on telemetry, dashboards, alerting and rollout plans; "handhold releases as they roll out"; respond to pages automatically; triage complex incidents and pull in experts; continuously optimise drift, resource use, and operational and security vulnerabilities. [blog__vision-for-ai-for-prod.html.txt]
- Dates in this post: "In March, we introduced AI for prod" (see contradictions). [blog__vision-for-ai-for-prod.html.txt]

---

## 26. We put Nick Jonas on-call

- **Date:** March 25, 2026. **Author:** Nick Jonas, Member of Technical Staff (frontend engineer). [blog__we-put-nick-jonas-on-call.html.txt]
- **Summary:** Internal experiment: a frontend engineer went on-call for a week using Resolve AI.

### Detail
- Used as a first pass before paging people: breakdown of what happened; number of orgs affected; latency data; severity estimate. [blog__we-put-nick-jonas-on-call.html.txt]
- Identified the subject-matter expert for a system. [blog__we-put-nick-jonas-on-call.html.txt]
- Pulled relevant PRs and code changes that might have contributed. [blog__we-put-nick-jonas-on-call.html.txt]
- Wrote a PR in a codebase the engineer did not work in; the SME agreed it "could actually fix it." [blog__we-put-nick-jonas-on-call.html.txt]
- Author's view: "No" he could not have done this without Resolve. [blog__we-put-nick-jonas-on-call.html.txt]

---

## 27. FinServ fireside with Affirm, MSCI, SoFi

- **Date:** Jan 23, 2026 page date. Aired Jan 22, 2026 (on demand, 36 minutes). [blog__webinar-finserv-fireside-chat-eng-execs.html.txt]
- **Speakers:** Jeremy Rishel (CTO, SoFi); Nitesh Kumar (VP of Engineering, Affirm); Sandeep Contractor (Managing Director, Infra, MSCI); Mayank Agarwal (CTO, Resolve AI). [blog__webinar-finserv-fireside-chat-eng-execs.html.txt]
- **Summary:** Cost and ROI of AI for prod in financial services. No product mechanics. References an "AI ROI Playbook for Financial Services" that is not in this folder. [blog__webinar-finserv-fireside-chat-eng-execs.html.txt]

---

## 28. How Coinbase Delivers 10x Engineering using AI for Prod

- **Date:** Jan 9, 2026 page date. Aired Jan 8, 2026 (on demand, 45 minutes). **Speakers:** Angelo Marletta (Staff Software Engineer, Coinbase); Josh Grose (Head of GTM, Resolve AI). [blog__webinar-how-coinbase-delivers-10x-eng.html.txt]
- **Summary:** How Coinbase runs AI-native operations with Resolve AI inside its incident workflow.

### Detail
- Resolve "joins channels automatically" and takes part in incident channels "in real time instead of being a separate 'AI SRE' tool." [blog__webinar-how-coinbase-delivers-10x-eng.html.txt]
- Usage level (claim): "hundreds of times per week." [blog__webinar-how-coinbase-delivers-10x-eng.html.txt]
- Coinbase taught Resolve to query **custom Datadog events** to spot recent Terraform applies or code deployments, and to check a **dedicated load-testing dashboard** to flag false alarms. [blog__webinar-how-coinbase-delivers-10x-eng.html.txt]
- Daily **SLO check-ins**, automated reports on what breached, and "continuous back testing" of the system. [blog__webinar-how-coinbase-delivers-10x-eng.html.txt]
- Case study cited: investigation time 72% faster. [blog__webinar-how-coinbase-delivers-10x-eng.html.txt]

---

## Part B. Product facts learned

Grouped by product area. Each fact is tagged with its source. Facts that a post states only as a claim, plan or example are marked.

### B1. Product names and lineup over time
| Name in post | Period | Source |
|---|---|---|
| AI Production Engineer (launch product) | Sept 2024 to 2025 | [blog__introducing-resolve-ai.html.txt], [blog__product-deep-dive.html.txt], [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt] |
| AI for prod | Feb 2026 onward | [blog__introducing-AI-for-prod.html.txt], [blog__series-a-funding.html.txt] |
| Resolve AI Labs (research lab) | Apr 2026 | [blog__introducing-resolve-ai-labs.html.txt] |
| Resolve AI Plugin (Claude Code, Codex, Cursor) | Sept 2026 | [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt] |
| Background agents (tasks and skills) | July 2026 | [blog__proactively-run-prod-with-background-agents.html.txt] |
| SRE-1 (27B model) | Nov 2026 | [blog__introducing-sre-1.html.txt] |
| Primary On-call (generally available) | Nov 2026 | [blog__introducing-sre-1.html.txt] |
| Workbench (co-working surface for investigation agents) | Named June 2026 | [blog__gametime-customer-blog.html.txt] |
| Gragg (domain-specific query language for the knowledge graph) | Jan 2025 | [blog__knowledge-graph-agentic-ai-incident-response.html.txt] |
| Guidance files | June 2026 | [blog__gametime-customer-blog.html.txt] |

### B2. Triggers and entry points
- Alerts: on alert fire the system investigates (2024: "just-in-time runbooks"). [blog__product-deep-dive.html.txt]
- Primary On-call receives every alert first ("receives every alert, investigates it"). [blog__introducing-sre-1.html.txt]
- Background agents wake on schedule (cron, intervals), event (deploy or rollback in the event stream), or message (Slack DM or channel mention). [blog__proactively-run-prod-with-background-agents.html.txt]
- Incident channels: Resolve joins channels automatically (Coinbase). [blog__webinar-how-coinbase-delivers-10x-eng.html.txt]
- @mentions in Slack or in the Resolve AI UI. [blog__product-deep-dive.html.txt]
- Editor and CLI: Claude Code, Codex and Cursor via the plugin; CLI investigations start and remediations open PRs. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- MCP or HTTP: "Any agent that supports MCP or HTTP can call it directly." [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Background-agent answers over MCP are available to the other agents a team runs. [blog__proactively-run-prod-with-background-agents.html.txt]

### B3. Investigation behaviour
- Planner orchestrates several agents; agents pursue parallel hypotheses; plan is refined as evidence arrives; converges when the planner's bar for causality, citation grounding and evidence is met. [blog__introducing-AI-for-prod.html.txt], [blog__how-we-built-resolve-ai.html.txt]
- Investigation team (June 2026): independent threads across logs, metrics, traces and code at once; a separate agent re-runs the same queries to reproduce conclusions. [blog__gametime-customer-blog.html.txt]
- Hypotheses are ranked with confidence scores in Slack output (example, labelled illustrative). [blog__how-to-evaluate-an-ai-sre.html.txt]
- Causal chain: each link tied to evidence; disconfirming checks by an independent agent (described as the expected standard, not documented Resolve internals). [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Investigations can cross upstream dependencies: the Gametime example traced a code change two to three hops upstream. [blog__gametime-customer-blog.html.txt]
- Ruling out: confirm an error did not occur in the past two weeks using actual telemetry. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Existing investigations can be reused: the plugin can retrieve an investigation Resolve has already run in the background. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Querying: formulates tool-specific queries that respect rate limits and manage context. [blog__introducing-AI-for-prod.html.txt]
- Named limits: may not troubleshoot all novel incidents (2024); needs guidance to reason well (2026). [blog__how-we-built-resolve-ai.html.txt], [blog__gametime-customer-blog.html.txt]

### B4. Outputs and collaboration
- Root cause with evidence; remediation plan; next steps if no root cause. [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt], [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Noise closed "with an explanation". [blog__introducing-sre-1.html.txt]
- Escalation package: evidence, current assessment, proposed next step. [blog__introducing-sre-1.html.txt]
- Post-incident review generated automatically after resolution (2024). [blog__product-deep-dive.html.txt]
- Confidence scores shown with options (example). [blog__how-to-evaluate-an-ai-sre.html.txt]
- Working theories posted back to the incident channel as investigations evolve. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Generated dashboards built on the fly for a task (2024 UI concept). [blog__how-we-built-resolve-ai.html.txt]
- Pre-investigated priority feed with verified findings and recommended next steps (June 2026, described as available work). [blog__gametime-customer-blog.html.txt]
- Operational reports: health, recent changes and reliability trends (peacetime use case). [blog__how-to-evaluate-an-ai-sre.html.txt], [blog__proactively-run-prod-with-background-agents.html.txt]
- Slack output: Resolve can post summaries and reports to Slack. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt], [blog__proactively-run-prod-with-background-agents.html.txt]
- Linear: can update the Linear ticket during a fix. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]

### B5. Alert and page handling
- Primary On-call: escalate or close; close noise with explanation; fix and verify recovery where policy permits; escalate with evidence. [blog__introducing-sre-1.html.txt]
- Alert deduplication: one issue per underlying cause. [blog__introducing-sre-1.html.txt]
- Triage claims: "closes up to 80% of pages without waking anyone"; Salesforce ">70%" in dark-launch weeks. [blog__introducing-sre-1.html.txt]
- Alert-criticality check on demand (Gametime: "is this critical?" answered in seconds). [blog__gametime-customer-blog.html.txt]
- Evaluation dimension: cluster related alerts into narratives. [blog__how-to-evaluate-an-ai-sre.html.txt]

### B6. Remediation and action
- Operations named as possible: rollback to last deployment; restart a pod; throttle requests; roll back a service; certificate reissue (workflow); page on-callers; scale; config changes. [blog__product-deep-dive.html.txt], [blog__how-to-evaluate-an-ai-sre.html.txt], [blog__how-we-built-resolve-ai.html.txt]
- Remediation output for AWS: plans including code changes for human review and execution (Nov 2025). [blog__post-AI-SRE-for-AWS.html.txt]
- Closed-loop auto-remediation: "where your policies permit" (Nov 2026); future in 2024 and 2025 posts. [blog__introducing-sre-1.html.txt], [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt]
- Coding agents: Resolve supplies recommendations; the coding agent implements, opens a PR; write actions stay human-reviewed. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Background-agent proposed changes pass a human review gate before production. [blog__proactively-run-prod-with-background-agents.html.txt]
- Policy categories (described as needed design, from the vendor's DIY analysis): Autonomous, Approved, Observed. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- "Governed actions behind approval gates" listed as a Resolve component. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Pre-approved workflows (e.g. certificate reissue, canary rollback) are examples of what the system may run. [blog__how-to-evaluate-an-ai-sre.html.txt]
- Future: autonomous action within pre-set guardrails. [blog__how-to-evaluate-an-ai-sre.html.txt], [blog__vision-for-ai-for-prod.html.txt]
- Verified recovery before close: confirm alerts stopped and deploy landed on the right commit. [blog__introducing-sre-1.html.txt], [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]

### B7. Knowledge graph and context
- Knowledge graph auto-built from integrations; no user setup; updates in real time on deploys, events, config and code changes. [blog__how-we-built-resolve-ai.html.txt], [blog__product-deep-dive.html.txt]
- Entities covered: infra, applications, source code, services, pods, nodes, ingress, API endpoints, changes, owners. [blog__how-we-built-resolve-ai.html.txt], [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt], [blog__introducing-AI-for-prod.html.txt]
- Scale: 50,000 nodes and 500,000 edges in enterprise environments (described as typical in the post). [blog__knowledge-graph-agentic-ai-incident-response.html.txt]
- Queried through Gragg (DSL). [blog__knowledge-graph-agentic-ai-incident-response.html.txt]
- **Guidance files:** structured operational knowledge loaded per environment (noise alerts, acceptable degradation, revenue-critical flows). [blog__gametime-customer-blog.html.txt]
- **Runbooks and skills:** team SKILL.md files synced from the team's repositories; the plugin ships prebuilt skills. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Skills (background agents): prompts and scripts that encode a capability; tasks use several. [blog__proactively-run-prod-with-background-agents.html.txt]
- Learning from corrections: an engineer correction is kept and used later (team level). [blog__introducing-AI-for-prod.html.txt], [blog__vision-for-ai-for-prod.html.txt]
- Memory: remembers acquired knowledge about an environment so it does not repeat a question (2024). [blog__how-we-built-resolve-ai.html.txt]
- Learning stored as reusable learnings "decomposed" to apply to other situations (2024). [blog__how-we-built-resolve-ai.html.txt]
- Background-agent state (tasks, memory, files) survives restarts. [blog__proactively-run-prod-with-background-agents.html.txt]
- Investigation state shared across people: stateful, shared investigation accessible to the next on-call engineer (described as the requirement). [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]

### B8. Integrations
| System | What is said | Source |
|---|---|---|
| AWS | IAM integration; SecurityAudit role; accounts and services selected in setup; discovery of ECS, EC2, RDS, MSK, ALB, Managed Prometheus, EKS; CloudTrail, CloudWatch, RDS Performance Insights | [blog__post-AI-SRE-for-AWS.html.txt] |
| Kubernetes | Connected via "Satellite" (Gametime pilot; not explained); pods, nodes, ingress, endpoints; K8s events | [blog__gametime-customer-blog.html.txt], [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt] |
| GCP | Named in plugin post as infra surface | [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt] |
| Datadog | Metrics and logs; APM; custom events (Coinbase); used in Gametime pilot | [blog__gametime-customer-blog.html.txt], [blog__webinar-how-coinbase-delivers-10x-eng.html.txt], [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt] |
| Grafana / Loki | Loki log ingestion (Gametime); Grafana dashboards interpreted | [blog__gametime-customer-blog.html.txt], [blog__the-role-of-logs-in-vibe-debugging.html.txt] |
| Prometheus | Metrics (2024 K8s); Managed Prometheus on AWS | [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt], [blog__post-AI-SRE-for-AWS.html.txt] |
| Splunk, New Relic, OpenSearch, Amazon Managed Grafana | Named as telemetry sources in AWS post | [blog__post-AI-SRE-for-AWS.html.txt] |
| Argo | Event sourcing (Gametime) | [blog__gametime-customer-blog.html.txt] |
| Slack | Incident channels, @mentions, reports, Coinbase channel joins | [blog__product-deep-dive.html.txt], [blog__series-a-funding.html.txt] |
| Microsoft Teams | Named as incident-channel surface | [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt], [blog__series-a-funding.html.txt] |
| PagerDuty | On-call paging system (plugin post) | [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt] |
| GitHub | Code changes, deployment history, opens PRs (needs GitHub connected) | [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt], [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt] |
| Linear | Ticket updates during fixes; named as workflow surface | [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt], [blog__how-to-evaluate-an-ai-sre.html.txt] |
| Jenkins | CI/CD integration (2024) | [blog__product-deep-dive.html.txt] |
| Notion | Named as workflow surface in the evaluation guide | [blog__how-to-evaluate-an-ai-sre.html.txt] |
| MCP servers | Custom and in-house tools reached over MCP; MCP-capable agents can call Resolve | [blog__introducing-AI-for-prod.html.txt], [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt] |
| Cursor, Claude Code, Codex | Plugin hosts (Sept 2026) | [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt] |
| Coding agents generally | Signals about changes received; Resolve returns production signals back | [blog__vision-for-ai-for-prod.html.txt] |
| Snowflake Cortex Training | Training platform used to build SRE-1 | [blog__introducing-sre-1.html.txt] |
- Redaction: telemetry should pass a redaction layer before reaching models, with customer-configurable patterns. Described as a requirement; not stated that Resolve implements it. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]

### B9. Coding-agent plugin
- Availability: Cursor, Claude Code, Codex (Sept 2026). [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Install: from the agent's marketplace or the Resolve plugin repository. Sign in with OAuth. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Requires GitHub connection for PRs. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Three prebuilt skills: investigate an issue; ask about production; apply a fix. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- CLI starts investigations; "human on the loop" for investigation, "human in the loop" for write actions. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Typical flow: pull recommendation, implement in repo, open PR, update Linear, Slack summary. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]

### B10. Background agents
- Definition: runs indefinitely; standby; wakes on trigger. [blog__proactively-run-prod-with-background-agents.html.txt]
- Tasks: stateful, one-off or scheduled, durable. Skills: capability recipes. [blog__proactively-run-prod-with-background-agents.html.txt]
- Four use cases: post-deploy watch; drift health checks; reports and handoffs; first responder in Slack. [blog__proactively-run-prod-with-background-agents.html.txt]
- Post-deploy watch compares against a per-service baseline. [blog__proactively-run-prod-with-background-agents.html.txt]
- Health checks hold trend across runs. [blog__proactively-run-prod-with-background-agents.html.txt]
- Human review gate before production change. [blog__proactively-run-prod-with-background-agents.html.txt]
- Background tasks can monitor deploys (plugin post). [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]

### B11. Models, training and research
- **SRE-1:** 27B dense, RL post-trained, open-weights base Qwen3.8-27B; 6.9% to 38.8% pass rate on live cases; 7.4 days on up to 512 GPUs. [blog__introducing-sre-1.html.txt]
- **Synthesis model** trained on the synthesis task: 51.7% pass vs 44.5% (Opus 5.5) and 39.0% (Fable 5.2), both at xhigh effort. [blog__introducing-sre-1.html.txt]
- Multi-investigation merge: 1 investigation 38.8%; 5 merged 71.4% at 7.3x cost. [blog__introducing-sre-1.html.txt]
- Verifier models: own verifier models for judging open-ended investigations. [blog__introducing-resolve-ai-labs.html.txt]
- Domain-specific causal-reasoning models. [blog__introducing-resolve-ai-labs.html.txt]
- Model mix (2024): "series of models that combine traditional and generative AI approaches, purpose-trained." [blog__how-we-built-resolve-ai.html.txt]
- Grader: one of 13 judges drawn at random across providers, to stop reward gaming. [blog__introducing-sre-1.html.txt]
- Training data: environments from real tool queries with realistic failures; time-bounded tool data; answer keys built by multi-agent systems. [blog__introducing-sre-1.html.txt]
- Training agents: 16,182 agents over 19 weeks, 70-95% started by agents. [blog__introducing-sre-1.html.txt]
- Model choice: match each task (image reasoning, logs, triage, novel Sev1) to a model; re-match as models change (described as needed). [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Model change: the post says the domain needs "an orchestrator that updates as models change" and lists it among what Resolve builds in general terms; how Resolve handles model swaps is not described. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Simulation and replay infrastructure for training and evaluation (Labs). [blog__introducing-resolve-ai-labs.html.txt]
- Model training "on your production data" is listed as a DIY cost, not stated as a Resolve service. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Inference compute: accuracy keeps rising with more compute for SRE-1 (ensembles); general models flatten. [blog__introducing-sre-1.html.txt]
- Model-selection and planner trade quality, explainability and latency. [blog__how-we-built-resolve-ai.html.txt]

### B12. Evals and quality
- Evals are part of the platform; "a continually increasing set of evals" (2026). [blog__introducing-AI-for-prod.html.txt]
- Platform benchmark: same alerts, sandbox and data as coding-agent harnesses; ~2x incidents solved; 15-25% higher root-cause score on hardest third of alerts; three runs per system; 95% intervals. [blog__introducing-sre-1.html.txt]
- SRE-1 case eval: complex production cases, each run five times, scored against a verified root cause, measured as accuracy per dollar. [blog__introducing-sre-1.html.txt]
- Evaluation of SRE-1 claims: pass rate per configuration in a technical report not in this folder. [blog__introducing-sre-1.html.txt]
- Five eval properties (vendor's view): right answer; abstention; right steps; calibration; SOTA over time. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Positive, negative and calibration evals; eval regeneration over time. [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Eval-pass numbers: synthesis 51.7% (SRE-1); "up to 95% root-cause accuracy" on investigations (Primary On-call, vendor claim). [blog__introducing-sre-1.html.txt]
- Buyer's PoC: measure MTTR, RCA, alert triage, NL comprehension, accuracy, dependency awareness, scaling; test on historical and live incidents over one to two sprints. [blog__how-to-evaluate-an-ai-sre.html.txt]
- Tech-talk: value measured as "Can it make smart engineers faster?" [blog__tech-talk-how-zscaler-uses-AI-for-prod.html.txt]

### B13. Security, privacy and data handling
- No training of any model on customer data (2024 claim, stated flatly). [blog__how-we-built-resolve-ai.html.txt]
- Data pulled only to the extent a task needs; data stays in the tools chosen. [blog__how-we-built-resolve-ai.html.txt]
- Enterprise-grade governance and compliance (2024 claim, no certifications named). [blog__post-resolve-is-live-whats-next.html.txt]
- Security buyers' checklist: SOC 2 Type II, GDPR, HIPAA; audit trail for actions. Listed as criteria, not as Resolve certifications. [blog__how-to-evaluate-an-ai-sre.html.txt]
- AWS: least-privilege IAM integration with SecurityAudit role. [blog__post-AI-SRE-for-AWS.html.txt]
- Plugin: OAuth sign-in. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Write actions: keep a human in the loop; reviewed PRs. [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]
- Data residency, retention and key ownership: named as questions for any production AI (DIY analysis). [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]
- Not stated in these posts: per-agent identity, redaction layer implementation, audit export format, data retention periods, encryption details.
- Sensitive data concern in Labs: data "often can't leave a customer's environment". [blog__introducing-resolve-ai-labs.html.txt]

### B14. Deployment
- Not described in these posts: cloud vs in-network gateway vs self-hosted options; where the agents run.
- "Satellite" connects Kubernetes in the Gametime pilot; no further explanation. [blog__gametime-customer-blog.html.txt]
- Surfaces: Slack, Microsoft Teams, terminal, web UI, Resolve AI console. [blog__series-a-funding.html.txt], [blog__post-AI-SRE-for-AWS.html.txt]
- Available in AWS Marketplace. [blog__post-AI-SRE-for-AWS.html.txt]

### B15. Pricing and commercial terms
- No list price in any post.
- Primary On-call: first three months free (launch offer). [blog__introducing-sre-1.html.txt]
- Resolve AI AWS support: "available to all Resolve AI customers"; listed on AWS Marketplace. [blog__post-AI-SRE-for-AWS.html.txt]
- Calls to action: book a demo, or sign up (no trial terms given). [blog__introducing-resolve-ai.html.txt], [blog__we-put-nick-jonas-on-call.html.txt]
- Price-related claims: "tokens are the smallest number" in DIY cost (not Resolve pricing). [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]

### B16. Metrics and customer results (all vendor claims unless noted)
| Customer | Result | Source |
|---|---|---|
| Coinbase | 72% reduction in time to investigate critical incidents (also described as MTTR 72%; see contradictions) | [blog__series-a-funding.html.txt], [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt], [blog__webinar-how-coinbase-delivers-10x-eng.html.txt] |
| Zscaler | 30% fewer engineers per incident; 75% lower investigation time; 150K+ monthly alerts | [blog__series-a-funding.html.txt], [blog__tech-talk-how-zscaler-uses-AI-for-prod.html.txt], [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt] |
| DoorDash | Investigations from 40 minutes to 5 | [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt] |
| Salesforce | >70% of paging alerts closed without waking an engineer (dark launch); Primary On-call as first responder | [blog__introducing-sre-1.html.txt] |
| Gametime | Night-time alert triage from 30-45 minutes to seconds; ~200 PRs per week (70-80% AI-generated) | [blog__gametime-customer-blog.html.txt] |
| Snowflake | Design partner for SRE-1 training | [blog__introducing-sre-1.html.txt] |
| Figma | Quote only (Head of Reliability & Forward Deployed Engineering); no metric given | [blog__introducing-sre-1.html.txt] |
| Blueground | Triage speed quote (2024) | [blog__product-deep-dive.html.txt] |
| Coinbase (2026 talk) | "Hundreds of times per week" usage | [blog__webinar-how-coinbase-delivers-10x-eng.html.txt] |
| Platform-wide | MTTR 10x or more; up to 95% root-cause accuracy; up to 80% of pages closed without waking anyone | [blog__introducing-sre-1.html.txt] |
| Platform-wide | Root cause in 10 minutes (AWS); "less than a minute" to a theory (2024) | [blog__post-AI-SRE-for-AWS.html.txt], [blog__product-deep-dive.html.txt] |
| Platform-wide | ~2x incidents solved vs evaluated coding-agent harnesses; 15-25% higher root-cause score on hardest third | [blog__introducing-sre-1.html.txt] |

Named customers and users (no results given): DataStax, Uni, Blueground (2024), DoorDash, Coinbase, Zscaler, Salesforce, MongoDB, MSCI, Tubi, Rappi, Affirm and SoFi (speaker/webinar), Figma (quote), Gametime (case post). Sources: [blog__introducing-resolve-ai.html.txt], [blog__series-a-funding.html.txt], [blog__vibe-coding-what-are-we-not-talking-about.html.txt], [blog__webinar-finserv-fireside-chat-eng-execs.html.txt].

### B17. Company, funding and team
- Seed: $35M, led by Greylock, with Unusual Ventures (Sept 2024). [blog__introducing-resolve-ai.html.txt]
- Series A: $125M, led by Lightspeed Venture Partners (Feb 2, 2026); $1B valuation (non-blended); total funding more than $150M. [blog__series-a-funding.html.txt]
- Founders: Spiros Xanthos (CEO), Mayank Agarwal (CTO); met at UIUC; co-creators of OpenTelemetry (claim). [blog__introducing-resolve-ai.html.txt], [blog__vibe-coding-what-are-we-not-talking-about.html.txt]
- Steven Karis: Chief Architect and Founding Engineer. [blog__knowledge-graph-agentic-ai-incident-response.html.txt]
- Headcount: 125+ (Feb 2026). [blog__series-a-funding.html.txt]
- Research: Applied AI lab; hiring for reasoning, long-horizon multi-agent, RL, evals. [blog__introducing-resolve-ai-labs.html.txt]

### B18. Roadmap and stated direction (dated)
- 2024: auto-resolve 80% of alerts; prevention; cost optimisation; source-code changes. [blog__introducing-resolve-ai.html.txt]
- 2024: automated remediation within human-approved boundaries (future). [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt]
- 2025: closed-loop remediation and full agent support for SWE (AWS post). [blog__post-AI-SRE-for-AWS.html.txt]
- 2025: AI-native engineering as the target operating model. [blog__role-of-multi-agent-systems-AI-native-engineering.html.txt]
- Feb 2026: closed-loop systems; enterprise integrations; prevention and containment. [blog__series-a-funding.html.txt], [blog__introducing-AI-for-prod.html.txt]
- Apr 2026: Human-on-the-loop; models for causal reasoning; verifiers; simulation. [blog__introducing-resolve-ai-labs.html.txt]
- May 2026: six future workflows (planning integration, rollout handholding, auto page response, proactive triage, drift optimisation). [blog__vision-for-ai-for-prod.html.txt]
- Nov 2026: "We will train more models to meet more of production's demands, and we will build trusted agents that run every production task within policy." [blog__introducing-sre-1.html.txt]

### B19. Limitations and caveats stated in the posts
- Agent may not troubleshoot all novel incidents; collaborate with experts. [blog__how-we-built-resolve-ai.html.txt]
- Guidance is required; not plug-and-play; trust develops over days. [blog__gametime-customer-blog.html.txt]
- Pilot without logs or Satellite still worked on Datadog APM alone. [blog__gametime-customer-blog.html.txt]
- Automated remediation was future in 2024. [blog__kubernetes-troubleshooting-in-resolve-ai.html.txt]
- SRE-1 pass rate on live cases was 6.9% before RL training and 38.8% after (base model). [blog__introducing-sre-1.html.txt]

### B20. Contradictions and unclear points
1. **Training on customer data.** The 2024 post says "We never train any model on customer data." [blog__how-we-built-resolve-ai.html.txt] The 2026 posts describe post-trained models built from RL in "environments" and "our own production" (SRE-1), and the vendor's DIY analysis lists "Post-training models on your production data" as a cost to a DIY team. [blog__introducing-sre-1.html.txt], [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt] No post says whether SRE-1 or the planner were trained on customer data. Unresolved. Also "learns from every interaction" (vibe post) and "user-validated past agent trajectories" (AI for prod) are not explained against the no-training statement. [blog__vibe-coding-what-are-we-not-talking-about.html.txt], [blog__introducing-AI-for-prod.html.txt]
2. **Setup effort.** "Without any upfront training or user input" [blog__how-we-built-resolve-ai.html.txt] vs. guidance files that must be loaded and take "days" to tune [blog__gametime-customer-blog.html.txt]. Likely a difference between auto-mapping and tuning; not stated.
3. **Human role in the critical path.** Vision (May 2026): "humans on the loop, not in the critical path." [blog__vision-for-ai-for-prod.html.txt] Labs (Apr 2026): "Human-on-the-Loop". [blog__introducing-resolve-ai-labs.html.txt] Primary On-call (Nov 2026): "Resolve goes on the critical path." [blog__introducing-sre-1.html.txt] This is an explicit change in stated position. The posts do not reconcile it, though the Nov 2026 post frames it as the next step.
4. **Date of the "AI for prod" launch.** The AI for prod launch post is dated Feb 4, 2026. [blog__introducing-AI-for-prod.html.txt] The May 2026 vision post says "In March, we introduced AI for prod." [blog__vision-for-ai-for-prod.html.txt] Unresolved.
5. **Coinbase metric label.** "72% reduction in time to investigate" [blog__series-a-funding.html.txt]; "cut MTTR by 72% across 100+ engineers" [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt]; "investigation time 72% faster" [blog__webinar-how-coinbase-delivers-10x-eng.html.txt]. Same figure, different metric names. Do not treat as MTTR without the case study (not in folder).
6. **Share of time outside coding.** "Upwards of 74 percent" [blog__how-to-evaluate-an-ai-sre.html.txt] vs "About 70%" on running software [blog__six-reasons-diy-agents-fail-at-incident-root-cause-analysis.html.txt] vs an IDC footnote that developers spend 16% of time writing code [blog__how-to-evaluate-an-ai-sre.html.txt]. Not reconciled. Different scopes.
7. **Time to root cause.** "Root cause in 10 minutes" (AWS, Nov 2025) [blog__post-AI-SRE-for-AWS.html.txt]; "less than a minute" to a theory (2024) [blog__product-deep-dive.html.txt]; "within 90 seconds" (illustrative example) [blog__how-to-evaluate-an-ai-sre.html.txt]. Different contexts; not a single benchmark.
8. **Autonomy in remediation.** AWS (Nov 2025): "remediation plans... for human review and execution." [blog__post-AI-SRE-for-AWS.html.txt] Primary On-call (Nov 2026): fixes and verifies where policy permits. [blog__introducing-sre-1.html.txt] An evolution, but the policy model that decides "where policies permit" is not described.
9. **Knowledge-graph scale.** The KG post gives 50K nodes and 500K edges as typical for enterprise environments. [blog__knowledge-graph-agentic-ai-incident-response.html.txt] No product limit or supported maximum is given.
10. **Customer names change across posts.** 2024: DataStax, Uni, Blueground. 2025: DoorDash, Coinbase, Zscaler, Salesforce. 2026: adds MongoDB, MSCI; Gametime is a 2026 customer post. The posts do not say whether each is a current or former customer.
11. **Naming.** "Resolve AI", "ResolveAI", "Resolve" used interchangeably. Not a product contradiction.
12. **Scope of "AWS support".** Headline says "full support for all AWS services" [blog__post-AI-SRE-for-AWS.html.txt]; the body lists a set of services with "and more". The full list is not given.
13. **Primary On-call "first three months free"** [blog__introducing-sre-1.html.txt] vs. no price or plan elsewhere. Post-free pricing is unknown.
14. **Policy terms not defined.** "Within approved scope", "where your policies permit", "pre-approved workflow", "within policy" are used in several posts; the policy object, who sets it, and how it is enforced are not described. [blog__introducing-sre-1.html.txt], [blog__how-to-evaluate-an-ai-sre.html.txt]

### B21. Referenced but not in this folder (titles only)
- Sidebar "Keep reading" items on every page: "Building agents you can trust to act in production" (Dec 14, 2026); "AWS re:Invent 2026 Recap" (Dec 7, 2026); "Run ResolveAI inside Amazon CloudWatch Omni" (Nov 29, 2026). These are teasers and have no body in this folder.
- Linked assets: SRE-1 technical report; Zscaler case study; Coinbase case study; AI SRE buyers guide; AI for prod evaluation guide; AI ROI Playbook for Financial Services; Resolve AI plugin repository; "Behind the Build" webinar series. [blog__introducing-sre-1.html.txt], [blog__tech-talk-how-zscaler-uses-AI-for-prod.html.txt], [blog__webinar-how-coinbase-delivers-10x-eng.html.txt], [blog__webinar-finserv-fireside-chat-eng-execs.html.txt], [blog__resolve-ai-plugin-cursor-claude-code-codex.html.txt]

---

End of document.
