# Competitor product spec: Resolve AI and Traversal

Researched on 15 Dec 2026 from vendor sites, docs (`docs.resolve.ai/llms.txt`, `docs.traversal.com/llms.txt`),
changelogs, blogs, trust centers and one paper (ORCA-bench). Web search was not available, so there is no
independent press or review data. Every number is a vendor claim. "(inferred)" marks a reading, not a statement.
Where docs and marketing disagree, the docs and changelog win.

Legend: **R** = Resolve AI, **T** = Traversal. Each leaf is one capability.

This file is the one-page-per-area overview. The full detail (every setting, limit, field, step and 1 915
numbered requirements) is in `spec/`; the gap analysis is in [gap-blueprint.md](gap-blueprint.md) and `gaps/`.
Start at [README.md](README.md).

---

## 0. Product in one paragraph

Both sell an "AI SRE": an agent that connects read-only to a company's observability, code, cloud, paging and
chat tools, investigates alerts and incidents by testing several hypotheses in parallel against live data, posts a
cited root cause and a fix, and (opt-in, behind approvals) runs the fix and checks recovery. Around that core they
build a model of production (R: "Production graph / Hivemind", T: "Production World Model"), a knowledge layer
(runbooks, skills, memories), many surfaces (web, Slack, Teams, MCP, REST), governance (tool permissions,
approvals, audit) and enterprise deployment (SaaS, single-tenant, BYOC, an in-network gateway).
R leads with **Primary On-Call** (it takes the page first and closes or escalates). T leads with **Workers**
(always-on agents per role: incident, alert, deploy, custom) and **causal search**.

---

## 1. Integrations and connectors

### 1.1 Integration framework (shared by every connector)
| # | Capability | R | T |
|---|---|---|---|
| 1.1.1 | Query live, do not ingest raw telemetry (federated) | yes, "no data ingestion"; metadata scraped on a schedule | yes, read APIs through the Connector (inferred federated) |
| 1.1.2 | Access level per connection: read, or read and write | yes, write opt-in per integration | yes, labelled "Read" / "Read and write" |
| 1.1.3 | Auth types | API key, app key, service-account token, OAuth, cross-account IAM role + External ID, mTLS, PAT, GitHub App | same set; AWS cross-account role, short-lived creds |
| 1.1.4 | Least-privilege scope list in docs per vendor | yes (e.g. Datadog scope list) | yes (e.g. Datadog Read Only Role) |
| 1.1.5 | Health check per integration | health on Integrations page | staged: connectivity, auth, query; remediation text |
| 1.1.6 | Dataset / coverage view (which indices, which gaps) | not found | "Datasets" |
| 1.1.7 | Allowed query types and rate limits per source | not found | yes |
| 1.1.8 | Fine-grained access to a connection (users, groups, service accounts) | not found | yes (Dec 2026) |
| 1.1.9 | Custom integration on request | request form | team builds it |
| 1.1.10 | Generic MCP client (any remote MCP server = new integration) | yes: Streamable HTTP or SSE, `tools/list` refresh, auth token/oauth/oidc/custom header/none, read/write from `readOnlyHint`/`destructiveHint`, unknown = write | yes, "right alongside native integrations" |
| 1.1.11 | Site/region config (Datadog site, Splunk realm, EU toggles) | yes | yes |
| 1.1.12 | Admin assistant to set up and debug integrations | admin plugin for coding agents | not found |

### 1.2 Observability sources
| # | Area | R | T |
|---|---|---|---|
| 1.2.1 | All-in-one APM | Datadog (metrics, logs, traces, monitors, dashboards, notebooks, SLOs, events, incidents, RUM, CI, synthetics, DBM, profiling; write: monitor threshold), New Relic (NRQL, entities, logs, errors inbox, alerts, change events), Dynatrace, Splunk Observability, Honeycomb (BubbleUp, service map), Chronosphere, Kloudfuse, Wavefront, LogicMonitor, SolarWinds | Datadog (same read set), Dynatrace, AppDynamics, Splunk, Coralogix; New Relic via MCP |
| 1.2.2 | Grafana stack | Grafana + Prometheus, Loki, Tempo, Mimir, Pyroscope, Alertmanager, IRM; write: alert-rule thresholds | Grafana, Prometheus, Loki, Mimir, Tempo, Alertmanager; write: dashboards, silences |
| 1.2.3 | Log platforms | Elasticsearch (DSL, ES\|QL), OpenSearch, Splunk Enterprise, Sumo Logic, Logz.io, LogZilla, Humio, Scalyr, VictoriaLogs, Cribl Search | Elasticsearch, OpenSearch, Splunk |
| 1.2.4 | Metrics stores | VictoriaMetrics, Chronosphere | VictoriaMetrics |
| 1.2.5 | Error tracking | Sentry | Sentry |
| 1.2.6 | Network / synthetic | Catchpoint, DNS Tap (runtime dependency discovery) | ThousandEyes; Forward Networks, Akamai, F5 via MCP |
| 1.2.7 | Data warehouses as sources | Snowflake, ClickHouse, Athena | ClickHouse (read-only SQL), MotherDuck; Databricks via MCP |
| 1.2.8 | Workflow engines | Temporal (read; write: cancel, terminate, reset, pause schedules) | not found |
| 1.2.9 | Monitoring (legacy) | — | Zabbix via MCP |

### 1.3 Alerting, paging and incident management
| # | Tool | R | T |
|---|---|---|---|
| 1.3.1 | PagerDuty | read incidents, schedules, policies; write page, ack, resolve, note, escalate, reassign; Resolve inserted as level 1 of an escalation policy | read incidents, timelines, on-call; write declare, snooze, resolve, "as the person behind it" |
| 1.3.2 | incident.io | read + write incidents, alerts, escalations, status page drafts | yes |
| 1.3.3 | Rootly | alerts and escalation policies | via MCP |
| 1.3.4 | Datadog On-Call, Grafana IRM, Splunk On-Call | yes | — |
| 1.3.5 | FireHydrant | — | yes |
| 1.3.6 | ServiceNow | yes (ITSM) | read; write declare and update incidents |
| 1.3.7 | Opsgenie | coming soon | not found |
| 1.3.8 | Inbound alert webhooks (generic, Alertmanager, vendor) with signing secrets | yes | yes (inferred) |

### 1.4 Communication and meetings
| # | Tool | R | T |
|---|---|---|---|
| 1.4.1 | Slack | full app: mentions, `/rca`, `/resolve list-channels`, DMs, pins, canvases, files, reactions, watch rules | full app: auto-join, threads, live reasoning stream, charts/files |
| 1.4.2 | Microsoft Teams | yes: channel, group chat or thread per incident | yes, same agent; private chats scoped to members |
| 1.4.3 | Webex, Google Chat, Zoom | Webex listed | via MCP; incident-call transcripts as input |

### 1.5 Code, CI/CD, change
| # | Tool | R | T |
|---|---|---|---|
| 1.5.1 | GitHub (cloud, Enterprise, Server) | read code (streamed, not stored), commits, PRs, Actions, checks, deployments; write branches, PRs, revert, re-run workflows; never merges | read same set in an ephemeral sandbox clone; write comment, flag blocking, open/draft PRs, push to `traversal-ai/` branch |
| 1.5.2 | GitLab, Bitbucket, Azure DevOps | GitLab, Bitbucket; Azure DevOps soon | GitLab (MRs, push), Azure DevOps |
| 1.5.3 | CD and deploy | Argo; Jenkins, Buildkite, Terraform soon | Jenkins via MCP |
| 1.5.4 | Change events (deploys, flags, annotations, Slack change channels) | yes | yes (deploy history) |

### 1.6 Cloud and infrastructure
| # | Tool | R | T |
|---|---|---|---|
| 1.6.1 | AWS | CloudWatch metrics/logs/alarms, RDS PI, S3, Athena, read-only CLI (EC2, ECS, EKS, CloudTrail, X-Ray, Cost Explorer); write role: scale ECS/ASG, reboot EC2/RDS, Lambda settings, support cases; CloudWatch Omni + AWS Marketplace | AWS account inventory, CloudWatch, EKS |
| 1.6.2 | Kubernetes | read-only ClusterRole via Satellite: pods, deployments, events, logs, Argo Rollouts, Istio; multi-cluster | read; K8s RBAC is the boundary |
| 1.6.3 | GCP, Azure | GCP; Azure docs + AKS | Azure Resource Manager, Azure Monitor; GCP soon |
| 1.6.4 | Security tools | Upwind, Argus; Rapid7 soon | Wiz via MCP |

### 1.7 Ticketing, knowledge, docs
| # | Tool | R | T |
|---|---|---|---|
| 1.7.1 | Jira, Confluence | via Atlassian hosted MCP; write issues/pages | Jira, Confluence |
| 1.7.2 | Linear | hosted MCP; write issues off by default | read; write issues |
| 1.7.3 | Notion | hosted MCP; live, not synced | yes |
| 1.7.4 | Glean, Backstage (catalog) | yes | Glean via MCP |
| 1.7.5 | Zendesk | soon | — |

### 1.8 Feature flags
| # | Tool | R | T |
|---|---|---|---|
| 1.8.1 | LaunchDarkly | read flags, targeting, audit history; write toggle/rollout, submits LD approval requests, never "Always allow" | via MCP |

### 1.9 Identity (for the product's own login)
Okta, Entra ID, Google SSO; SAML/OIDC SSO; SCIM (R). T: OAuth sign-in; SSO details not found.

### 1.10 Private-network gateway
| # | Capability | R "Satellite" | T "Connector" + "Processor" |
|---|---|---|---|
| 1.10.1 | Runs in customer network (Helm, ECS, AKS) | yes | yes (Helm, any container runtime) |
| 1.10.2 | Outbound-only long-lived tunnel, no inbound ports | gRPC/HTTP2 stream | tunnel to Edge Controller, mTLS, PrivateLink, HTTP CONNECT proxy |
| 1.10.3 | Holds credentials locally (Vault, Secrets Manager, Key Vault) | yes; Security Sidecar swaps secrets for placeholders | not stated |
| 1.10.4 | Redacts before egress | regex classes + custom; strips span attributes | Processor redacts and pre-aggregates logs into signals |
| 1.10.5 | Destination allowlist | not found | yes |
| 1.10.6 | Gateway's own telemetry / audit export over OTLP | yes | yes, no customer data |
| 1.10.7 | Stores no request data | not stated | stated |

---

## 2. Agent core: the investigation engine

### 2.1 Triggers
2.1.1 Alert webhook or alert in a watched Slack/Teams channel. 2.1.2 Paging-tool page (R Primary On-Call). 2.1.3
Incident channel created (name pattern such as `inc-*`, `sev-*`) or incident-tool webhook. 2.1.4 @mention, `/rca`,
web "New investigation" (paste an alert or ticket; entities and time window extracted). 2.1.5 API / MCP call.
2.1.6 Schedule or watch rule (Tasks / Automations). 2.1.7 PR opened (T release-risk check).

### 2.2 Depth modes
| R | T |
|---|---|
| Adaptive (default: triage, then decide), Triage (runbook + impact, stop; "Continue investigation"), Always deep (multi-agent, may use write tools) | Lightning (30 s to 2 min), Default (deep, multi-service), Ultra, Auto (picks depth) |

### 2.3 Reasoning loop
2.3.1 Read the context first (responder messages, ticket, runbooks, recent alerts, deploys, K8s events, call transcript).
2.3.2 Generate a list of candidate hypotheses. 2.3.3 Test them in parallel with specialist sub-agents
(R lead agent + specialists + verifier; T "Causal Search Engine", thousands of targeted queries).
2.3.4 Close each one as confirmed, ruled out (with a one-line reason) or traced downstream. 2.3.5 Stop when evidence
converges, not when sources run out. 2.3.6 Express the root cause as a cited causal chain from the trigger to the
symptom ("four hops"), and explain why other alerts stayed silent. 2.3.7 Reconstruct timeline and blast radius
(by region, service, customer). 2.3.8 Rank mitigations by time to recover, blast radius and what stays unfixed,
including "when that action would make things worse". 2.3.9 Durable execution (T: Temporal).

### 2.4 Evidence and output
2.4.1 Typed evidence: Metric, Log, Trace, Deploy, PR, Event, Doc. 2.4.2 Every claim carries a citation that opens the
query and result (T `read_citation`). 2.4.3 Confidence label (high/medium/low; no numeric score found).
2.4.4 Report sections (T): What happened, Timeline, Request analysis, Mitigation, Evidence. 2.4.5 Rejected
hypotheses table. 2.4.6 Visualisations (charts) in web, Slack, Teams. 2.4.7 Share link.

### 2.5 Control of a running investigation
2.5.1 Live reasoning stream. 2.5.2 Steer (R `steer_investigation`) or follow up in the same session. 2.5.3 Stop.
2.5.4 Run many in parallel (tabs, "no queue"). 2.5.5 Background runs with polling or SSE.

### 2.6 Models
2.6.1 Route each subtask to the cheapest adequate model. 2.6.2 Own post-trained models (R SRE-1: 27B, RL on live
incidents, replays, synthetic environments; T optional per-customer open-weight post-training). 2.6.3 BYOK / BYOM /
private inference endpoints (T BYOC). 2.6.4 Zero data retention agreements with LLM providers (T).

---

## 3. Workflows and use cases

### 3.1 Alert triage and primary on-call
3.1.1 Alert filters by condition (severity, service, tag), each set to Off / Investigate / Handle pages (R).
3.1.2 Shadow mode: record "Would close / Would escalate" with no pager change, then switch on.
3.1.3 Decision per page: close, mitigate or escalate, ~50 s average (R); fallback timeout pages the human if no
decision in N minutes. 3.1.4 Close behaviour: resolve or ack only. 3.1.5 Escalation criteria in free text (up to
40 000 chars), versioned with restore; escalate on uncertainty, missing evidence, blast radius, credit cap.
3.1.6 Humans take precedence: an ack/resolve/reassign by a person stops the agent. 3.1.7 Dedupe and group repeat
pages into one issue ("14th benign episode"). 3.1.8 Rank alert sources by business impact (T Urgent / Attention /
Stable). 3.1.9 Suppress expected patterns, decide not to page. 3.1.10 Alert hygiene: propose monitor threshold
changes for approval (T "Tune Alert Definition"; R Datadog/Grafana threshold writes); backtest ("still catches all 3
real incidents"). 3.1.11 Feedback per decision: "Right call / Wrong call"; feedback can propose a criteria change.
3.1.12 Daily digest DM to on-call engineers.

### 3.2 Incident co-pilot (in the incident channel)
3.2.1 Auto-join by name pattern or webhook; start before responders arrive. 3.2.2 Pinned, updated-in-place summary
/ scratchpad with working theories and "Worth fixing" list. 3.2.3 Private catch-up for late joiners. 3.2.4 Quiet by
default; proactive mode switch; "go quiet" command. 3.2.5 Private chat with the agent from inside an incident.
3.2.6 Run checks on request and fold answers in. 3.2.7 Scheduled rechecks ("recheck in 15 min, post only if recovery
stalls"). 3.2.8 Recovery verification on live telemetry, not "deployed = fixed". 3.2.9 Leave after inactivity (R 96 h).
3.2.10 Postmortem: T drafts it when the room agrees it is resolved (summary, timeline, RCA, 5 whys, prevention,
self-review of the agent); R on request from a template / skill. 3.2.11 Link the incident to an Issue for the
permanent fix.

### 3.3 Remediation and actions
3.3.1 Default: recommend only. 3.3.2 Actions on approval: rollback, scale, restart, flag flip, workflow reset,
silence alert, ticket comment, Terraform push, open PR. 3.3.3 Multi-step action plans approved up front (R).
3.3.4 Autonomy per category set in plain language (T self-healing). 3.3.5 Fix as draft PR linked to the
investigation and requester. 3.3.6 Watch after action; roll back or escalate on degradation (partly roadmap).
3.3.7 Hand off to coding agents (Devin, Claude Code). 3.3.8 Unknown outcomes (timeouts) marked Unknown, never
retried.

### 3.4 Change and release risk
3.4.1 Correlate deploys/flags/commits with the symptom ("14 min before the alert"). 3.4.2 PR risk check (T):
"Safe to merge" or "Don't merge", citing past incidents, suggesting a safer change; via GitHub check, MCP or review
thread. 3.4.3 Deploy Workers: compare before/after, separate regression from noise, roll back first.
3.4.4 Deploy monitoring as a scheduled task (R).

### 3.5 Production Q&A
3.5.1 One box over all sources; answers tagged by source type. 3.5.2 Follow-ups in the same thread. 3.5.3 Summarise
across channels. 3.5.4 Promote a chat to an investigation (`/rca`) or to a Task. 3.5.5 Non-engineer users (support,
PM; T Cloudways "self-service reliability").

### 3.6 Tasks and automations
3.6.1 Created in plain language from chat, Slack or UI. 3.6.2 Triggers: cron/interval (time-zone aware), channel
watch rule, on demand. 3.6.3 Outputs: markdown, HTML with charts, images; to channel, DM or task page.
3.6.4 Examples: weekly alert summary, deploy watch, anomaly vs baseline, ticket first response, handoff report.

### 3.7 Issues (R) — root-cause tracking
3.7.1 Group alerts, incidents and tickets by shared root cause. 3.7.2 Track the permanent fix to ship.
3.7.3 Log root causes of pages that were closed. 3.7.4 Claim: fewer alerts over time as root problems get fixed.

### 3.8 Apps (R)
Dashboards and reports built in chat, published to the org, versioned with rollback.

### 3.9 Coding-agent integration
3.9.1 MCP server and plugins for Claude Code, Codex, Cursor, Devin, OpenCode, VS Code, ChatGPT. 3.9.2 Production
context during coding ("steer around the failure mode behind the last incident"). 3.9.3 The server never runs
commands on the user's machine (T).

---

## 4. Knowledge, memory and learning

### 4.1 Model of production
| # | Layer (T names six) | Notes |
|---|---|---|
| 4.1.1 | Entities (services, pods, hosts, operations, storage) | T: 100M+ entities, 10B+ links; entity health views |
| 4.1.2 | Live dependencies from traffic | flags stale ones ("no traffic in 30d"); R uses DNS Tap, Honeycomb/Datadog service maps |
| 4.1.3 | Behavioural baselines | for anomaly checks |
| 4.1.4 | Code linked to runtime | e.g. p99 share of one handler line |
| 4.1.5 | Change context | deploys, flags, PRs |
| 4.1.6 | Tribal knowledge | runbooks, chats, incidents, rules learned from incidents |
| 4.1.7 | Updated on every deploy and investigation; browsable service by service | |

### 4.2 Knowledge sources a person maintains
4.2.1 Org and team baseline instructions (R `Resolve.md`; T custom instructions: where to look, who to tag).
4.2.2 Runbooks attached to specific alerts. 4.2.3 Dashboard guidance. 4.2.4 Uploaded docs (md, txt, csv, json,
yaml, pdf), edited in app, conflict detection. 4.2.5 Team-over-org precedence. 4.2.6 Knowledge Files API (T).

### 4.3 Auto-generated knowledge (T)
4.3.1 Wiki generated from telemetry, code and deploys; read-only; comments feed corrections, checked against live
traffic. 4.3.2 Memories proposed from investigations; pending until a person approves; approve from Slack.

### 4.4 Skills
4.4.1 `SKILL.md` open standard with front matter. 4.4.2 Sources: template, GitHub import (auto-updated), in-app
editor; T proposes skills from live incidents. 4.4.3 Activated by description match, `/name`, or attached with `+`.
4.4.4 Skill usage heatmap by alert (R).

### 4.5 Feedback and learning loops
4.5.1 Thumbs up/down with a note on every output; MCP `submit_feedback` / `product_feedback`. 4.5.2 Tuning loop:
find the gap, fix knowledge, re-investigate the same alert. 4.5.3 Engineer corrections become retrievable skills (R).
4.5.4 Incidents become new eval cases (R). 4.5.5 Self-play / "Autoresearch" on live workloads (T).

---

## 5. Interfaces

### 5.1 Web app
| Page | R | T |
|---|---|---|
| Home | Chats, Activity | "What should Traversal investigate?", mode picker, recent escalations, suggested prompts |
| Investigations | list, Alerts tab by team, report view | list, run view (step trace, typed evidence, hypothesis, root cause, PR table, follow-up, Share) |
| On-call | decisions table with filter, daily chart, CSV export | — |
| Workers | — | roster, feed, message a worker, hours saved / downtime averted |
| Teams | knowledge, alerts, channels, resources, dashboards, members, skills | groups |
| Knowledge | Team Knowledge, Skills | Knowledge Bank (wiki, memories, docs, skills) |
| World model | — | service-by-service browser, entity health |
| Tasks / Automations | yes | yes |
| Issues, Apps | yes | — |
| Integrations | yes | yes, health, datasets |
| Analytics | feedback, usage | usage (sessions, users, heatmap), CSV/PNG |
| Actions | Action History | Activity tab |
| Settings | on-call, billing, admin, API tokens, permissions | actions policy, usage limits, groups, service accounts |

### 5.2 Slack / Teams
Covered in 1.4, 3.1, 3.2. Also: approval cards, memory approval cards, one-click remove on worker arrival,
"View in web" links, "send to thread only".

### 5.3 MCP server
| R `agent.resolve.ai/mcp/v2` | T `api.traversal.com/mcp` |
|---|---|
| `ask`, `start_investigation`, `steer_investigation`, `get_investigation`, `list_investigations`, `get_chat`, `list_chats`, `list_alerts`, `read_file`, `upload_attachment`, `submit_feedback` | `investigate` (+`follow_up_session_id`), `read_investigation`, `read_citation`, `list_investigations`, `product_feedback`, `list_knowledge`, `read_knowledge`, `list_workers`, `read_worker`, `read_worker_feed`, `send_to_worker` |
| OAuth or bearer; watch token for streaming | OAuth or bearer (MCP key, personal, service account) |

### 5.4 REST API
R: `POST/GET /api/v1/investigations`, `GET /investigations/:id` (status, reports, `mttrMetrics`:
firstHypothesis, convergedRca, investigationEnd), `GET /satellites`, audit API; 120 req/min.
T: Sessions API (create, list, get, follow-up, `thinking_mode`), SSE `GET /v1/sessions/{id}/events`,
Knowledge Files API, Analytics API, OpenAPI spec.

---

## 6. Dashboards and visibility
6.1 Investigation history with filters by team, label, time; origin of each session. 6.2 Run view with trace,
evidence, hypotheses, timing. 6.3 On-call decision log (Closed / Escalated / Would close / Would escalate), CSV.
6.4 Time metrics per investigation (time to first hypothesis, to converged RCA, to end). 6.5 Feedback analytics.
6.6 Usage analytics: sessions, active users, top users and channels, heatmap, export, shareable filters (T,
admin-only). 6.7 Value metrics: engineering hours saved, downtime averted (T Workers). 6.8 Spend: credit burn by
action type, per team (R). 6.9 Alert hygiene and team reliability reports (R Enterprise). 6.10 Skill heatmap.
6.11 World-model browser and entity health. 6.12 Action activity with statuses and 90-day history (T).
6.13 Notifications: digest, budget warnings at thresholds.

---

## 7. Governance and control

### 7.1 Tool / action permissions
7.1.1 Three levels per tool: Blocked, Needs approval (Ask first), Always allow. 7.1.2 Read tools: Blocked or Always
allow only. 7.1.3 Defaults: integrations read-only; new write tools Needs approval; MCP tools write unless annotated;
unknown tools blocked. 7.1.4 Scope (R): org default, team override, task override; non-admins can only tighten.
T: one org-wide policy per action, admins only. 7.1.5 Some actions can never be Always allow (R LaunchDarkly).
7.1.6 Enforced in code before each call, never by prompt; the agent cannot approve itself or change permissions.

### 7.2 Approval workflow
7.2.1 Card in Slack, Teams or web with the exact change and reason. 7.2.2 Tool and arguments frozen when filed; run
"exactly as proposed". 7.2.3 Permission re-checked at approval and before run. 7.2.4 Expiry (T 1 h). 7.2.5 Who may
approve: T any member who can use the connection, not service accounts; R "a person". 7.2.6 Run as the approver
(R GitHub OAuth, token ≤ 8 h, no fallback; T PagerDuty acts as the matching user). 7.2.7 Multi-step plans approved
up front. 7.2.8 Statuses: Needs approval, Running, Executed, Failed, Blocked, Dismissed, Expired, Unknown.

### 7.3 Audit
7.3.1 Action history: request, reason, decision, result, source investigation, approver, policy applied. 7.3.2 Audit
log types (R): user access, action and permission events, gateway outbound calls. 7.3.3 OCSF format, API, 30-day
retention, SIEM export; no secrets, tool payloads or reasoning in action events. 7.3.4 PRs name the investigation and
requester (T). 7.3.5 Every automated action attributable to an identity (T service accounts).

### 7.4 Identity and access
7.4.1 SSO (SAML, OIDC), SCIM. 7.4.2 Roles: org admin, team admin, member, read-only member, setup-only. 7.4.3 Groups
with role, connection access and usage limit. 7.4.4 Service accounts with centrally managed keys; personal API keys.
7.4.5 Visibility follows chat membership (T Teams).

### 7.5 Safety guardrails
7.5.1 Escalate when unsure; never close without evidence. 7.5.2 Humans take precedence. 7.5.3 Credentials never
reach the agent. 7.5.4 Sandboxed execution, prompt-injection protections. 7.5.5 "Errs toward silence" in channels.
7.5.6 Output disclaimer on generated content.

### 7.6 Usage limits
Org and team monthly caps, per-run limits, budget alerts; at cap, automation pauses but paging continues (R).
Org and group limits (T).

---

## 8. Security, data and deployment
8.1 Deployment: multi-tenant SaaS (T AWS us-west-2), single-tenant (customer KMS keys), BYOC / customer VPC
(Resolve-managed or customer-managed with no standing access; T operators via management VPN). 8.2 Private links:
PrivateLink, outbound gateway (1.10). 8.3 Data: raw telemetry not stored; summaries and metadata cached per
customer; LLM zero data retention; regex/field redaction; custom retention (enterprise). 8.4 Training: no
cross-customer training; per-customer fine-tuning allowed. 8.5 Compliance: SOC 2 Type II, GDPR, HIPAA (claimed),
pentests, trust center with subprocessors. 8.6 Encryption AES-256 at rest, TLS 1.2+ (R).

---

## 9. Onboarding and admin
9.1 Connect the paging tool or Datadog first, then GitHub, then chat. 9.2 Health tiles. 9.3 Guided tour (R: overview,
connect, knowledge, auto-investigations, tuning). 9.4 Start with one team / one Slack channel. 9.5 Shadow mode
before delegation; "expect many Would escalate at first". 9.6 Time to value: R "two weeks to hold your pager", T
"7 days to actionable RCA".

## 10. Commercial
R: prepaid units, token-based rate card per model tier, published median costs (page $6.90, task $0.95,
incident $193.64), Standard / Enterprise / Custom plans, AWS Marketplace trial. T: sales-led, priced on alert and
incident volume, stack size and capabilities; pilots.

## 11. Evaluation and quality
11.1 Benchmarks against coding agents (R 63% vs 31%; T Elo 1696 vs 1441 on 25 Sev 1–3). 11.2 Public benchmark
ORCA-bench (T: 1 079 RCA tasks on an OpenTelemetry microservice system with Prometheus, Jaeger, OpenSearch).
11.3 LLM-judge scoring against reference causal chains, threshold 0.8 (R). 11.4 Training environments: replays,
synthetic services with fake vendors (R). 11.5 Customer-graded pilots (T Harvey: 22 of 24 SEVs correct).

## Key sources
Resolve: resolve.ai, docs.resolve.ai/llms.txt, /tool-permissions.md, /audit-logs.md, /primary-on-call.md,
/resolve-satellite.md, /mcp-integrations.md, /resolve-mcp-server.md, /resolve-rest-api.md, resolve.ai/labs/sre-1,
resolve.ai/pricing, trust.resolve.ai.
Traversal: traversal.com, docs.traversal.com/llms.txt, /using-traversal/actions.md, /incident-workers.md,
/knowledge-bank.md, /mcp.md, /architecture/connector.md, /architecture/byoc.md, /changelog.md,
traversal.com/platform/production-world-model, arxiv.org/abs/2607.28545.
