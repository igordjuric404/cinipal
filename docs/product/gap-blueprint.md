# Gap blueprint: from Cinipal today to Resolve AI / Traversal parity

Rebuilt 15 Dec 2026 from the deep spec. The source of truth is per area:
`spec/NN-*.md` (what the products do, as numbered requirements) and `gaps/NN-*-gaps.md` (every requirement
with Cinipal's status, priority and what to build). This file sums them up and orders the work.
Index of all files: [README.md](README.md).

**Scope change, 15 Dec 2026: no enterprise features.** M19 and M20 are not built, M17 keeps only Cinipal's own
hardening (no in-network gateway), and 322 enterprise requirements are excluded. The build plan in
[docs/plan/](../plan/PLAN.md) is current; [docs/plan/scope.csv](../plan/scope.csv) marks each requirement.

Priority:
- **P0**: the platform base the rest stands on.
- **P1**: core parity, what a buyer checks first.
- **P2**: what sets the two products apart.
- **P3**: enterprise and commercial.

---

## 1. Where Cinipal stands

### 1.1 Requirement coverage (1 915 requirements)

| Area | Reqs | have | partial | missing | n/a | P0 | P1 | P2 | P3 |
|---|---|---|---|---|---|---|---|---|---|
| 01 Integrations | 302 | 4 | 22 | 253 | 23 | 11 | 89 | 129 | 46 |
| 02 Deployment and data security | 233 | 4 | 50 | 125 | 54 | 15 | 39 | 85 | 36 |
| 03 Investigation engine | 220 | 6 | 68 | 141 | 5 | 7 | 86 | 98 | 18 |
| 04 Workflows | 183 | 4 | 45 | 132 | 2 | 7 | 78 | 84 | 8 |
| 05 Knowledge and learning | 200 | 3 | 55 | 137 | 5 | 2 | 104 | 79 | 7 |
| 06 Interfaces and APIs | 305 | 3 | 53 | 243 | 6 | 8 | 99 | 149 | 40 |
| 07 Governance and identity | 289 | 17 | 46 | 225 | 1 | 21 | 54 | 154 | 42 |
| 08 Visibility and commercial | 183 | 0 | 34 | 121 | 28 | 0 | 65 | 78 | 12 |
| **Total** | **1 915** | **41** | **373** | **1 377** | **124** | **71** | **614** | **856** | **209** |

Most of the 41 "have" rows are the safety core: the agent cannot write, an approved fix runs exactly as proposed,
unknown actions get no buttons, recovery is checked on live data, runbook drafts need a person.
The 373 partial rows are mostly the demo-sized version of a real feature (one alert source, one data stack,
six fixed actions, one KB folder, one Slack workspace).

### 1.2 What exists today

| Area | What exists | Where |
|---|---|---|
| Trigger | Grafana alert webhook → stand-in opens `#inc-NNNN-<alert>` → `channel_created`. The stand-in ignores repeat fires of a fingerprint while its incident is open. | `standin/app.py`, `connector/app/main.py` |
| Agent | Claude Code CLI, one container per turn, read-only by deny rules; turns investigate, verify, ask, runbook; JSON schema per turn; session resume from a volume | `agent/`, `connector/app/agent.py` |
| Data access | Loki and Prometheus through two helper commands; KB read-only | `agent/bin/cinipal-logs`, `cinipal-metrics` |
| Output | Root cause with exact log excerpts and a metric point, ruled-out false leads, confidence, "Seen before" counted by code, one fix | `agent/prompt-investigate.md`, `connector/app/messages.py` |
| Action | Approve / Deny; plain code calls one of 6 fixed endpoints with one checked parameter, `X-Approved-By`, `X-Proposal-Id`; verify turn checks recovery | `messages.py` `FIX_ACTIONS`, `flow.py` |
| Knowledge | Markdown KB with seed refresh; runbook draft after recovery with Approve / Edit / Discard and history | `kb/`, `kb.py`, `runbook.py` |
| Visibility | `events.jsonl` + `GET :8070/events`; fix audit list on the demo app | `eventlog.py` |
| Ops and tests | Compose, Makefile, VM deploy, locked e2e suite, 7 fault kinds with an oracle | `Makefile`, `deploy/`, `e2e/` |

Rules that stay: the agent cannot write; plain code runs every action after the policy engine says yes; no kind
id in `connector/` or prompts; `e2e/` stays locked. The demo world grows into the eval harness (M13).

---

## 2. Biggest gaps, in build order

1. **No state store.** Proposals live in memory (a restart kills Approve buttons), events are a JSONL file,
   nothing is queryable. Everything else needs Postgres.
2. **No tool layer.** Two hard-wired helpers; no connection config, credential store, health checks, query
   limits or evidence ledger. Both vendors put every read and write through one place that checks policy.
3. **No policy engine.** One implicit rule (fixed list + any human clicks Approve). Both have Blocked / Needs
   approval / Always allow per tool, expiry, re-check before run, approver rules and a full status set.
4. **No web app, no users.** Both products' main surface. Needed for run views, approvals, settings, analytics.
5. **One alert source.** No generic webhook, no alert filters, no paging tool. Primary On-Call and Alert
   Workers both start here.
6. **Flat investigation.** No hypothesis objects, causal chain, timeline, ranked mitigations or stored queries
   behind citations; no depth modes, steer or stop.
7. **No triage layer.** No shadow mode, close/escalate decisions, escalation criteria or decision feedback.
8. **Thin knowledge loop.** No skills, memories, org instructions, uploads, feedback or postmortems.
9. **No API or MCP server.** Both expose investigations to coding agents and scripts.
10. **No metering.** No cost per run, usage limits or analytics.

---

## 3. Master epics

The 8 gap maps define 95 area epics. They collapse into 20 master epics. "Area epics" points to the epic ids
inside each gap map (`INT E1` = `gaps/01-integrations-gaps.md` epic E1), where the REQ ids are listed.
Sizes are for one engineer: S < 1 week, M 1–3 weeks, L 3–6 weeks, XL > 6 weeks.

### Phase 1 — Platform base (P0)

| Id | Master epic | What it delivers | Area epics | Depends on | Size |
|---|---|---|---|---|---|
| M1 | State store and durable runs | Postgres (every row has `org_id`), job queue, proposals, sessions and events in the DB, run records with timings | ENG E1, VIS E1, WF E1 | — | L |
| M2 | Tool layer and connector framework | Connector plugin interface (`config_schema`, `health()`, typed read/write tools, webhook parsers); MCP tool server for the agent; encrypted credential store; evidence ledger (query, range, result hash); query limits; health checks | INT E1, DEP E2, UI E3, ENG E1 | M1 | XL |
| M3 | Policy engine and approval lifecycle | Blocked / Needs approval / Always allow per tool; unknown = blocked; frozen args; expiry; re-check at approve and run; approver rules; statuses incl. expired, failed, unknown; action history | GOV E1, GOV E2, DEP E1, UI E2, WF E2, ENG E6, VIS E6 | M1, M2 | L |
| M4 | Web app shell, sign-in, roles | FastAPI + React app, local and OIDC sign-in, Admin / Member / Read-only, Investigations list + run view, Actions, Integrations | GOV E4, DEP E3, UI E1, UI E6, INT E11, VIS E2 | M1 | XL |
| M5 | Alert ingestion and triggers | Signed webhook per connection; parsers for Grafana, Alertmanager, Datadog, PagerDuty, generic JSON → one `Alert` model; fingerprint dedupe; manual and API starts | INT E2, UI E4, WF E3, ENG E3 (intake) | M1, M2 | M |
| M6 | Audit log and redaction before storage | Append-only audit events (who, what, before/after, no secrets or tool payloads), admin audit API, token/PII redaction on every stored text | GOV E3, DEP E4, DEP E6 | M1 | L |

Exit: today's happy path runs end to end through the new path. Proposals survive a restart. The run view shows
evidence that reopens its query. The locked e2e suite stays green.

### Phase 2 — Core parity (P1)

| Id | Master epic | What it delivers | Area epics | Depends on | Size |
|---|---|---|---|---|---|
| M7 | Investigation core v2 | Hypotheses with status and reason, parallel sub-agents + verifier, causal chain, timeline, impact, ranked mitigations, typed citations, report versions, steer / stop / follow-up | ENG E4, E5, E7; VIS E4 | M2 | L |
| M8 | Triage and primary on-call | Alert filters (Off / Investigate / Handle), shadow mode ("would close / would escalate"), decisions with fallback, escalation criteria with versions, humans-take-precedence, digest, paging adapters (PagerDuty, Opsgenie, incident.io) | WF E3, E4, E5; ENG E3; VIS E3; GOV E9; INT E7 | M3, M5, M7 | XL |
| M9 | Core integrations | Grafana stack (rules, dashboards, annotations, Tempo, Mimir), Datadog, Elastic/OpenSearch, Sentry, Kubernetes (read + restart/scale/undo), AWS (read), GitHub (read), generic MCP client with read/write hints | INT E4, E5, E6, E9; GOV E11 | M2, M3 | XL |
| M10 | Knowledge v2 | Knowledge store with versions, `CINIPAL.md` org/team instructions, runbooks bound to alerts, skills (`SKILL.md`), memories proposed and approved, uploads, postmortem turn | KNW E1, E3, E4, E10; WF E6, E9; ENG E8 | M1, M3 | L |
| M11 | Surfaces: REST, SSE, MCP, Slack v2 | `/api/v1` with API keys and OpenAPI, SSE run stream, MCP server (`ask`, `investigate`, `get_investigation`, `read_citation`, `steer`, `submit_feedback`), Slack slash commands, DMs, alert channels, pinned living summary, feedback buttons | UI E5, E7; WF E11; KNW E5 | M4, M7 | L |
| M12 | Metering, limits, analytics v1 | Tokens and cost per turn, usage limits (org, member) checked before start, time metrics (first hypothesis, RCA, end), feedback and decision analytics, CSV export | VIS E7, E8, E10; ENG E9; GOV E8; UI E10 | M1, M4 | L |
| M13 | Evals and models | Scored eval harness over the fault kinds (root cause, fix, param, excerpts, time, cost), more and multi-hop kinds, depth modes (triage / deep / auto), per-turn model, API key / Bedrock option | ENG E10; KNW E9 | M7 | L |

Exit: a team connects Grafana, Kubernetes, GitHub and PagerDuty from the UI, runs a week in shadow mode, and
reads accuracy and cost per alert.

### Phase 3 — Differentiators (P2)

| Id | Master epic | What it delivers | Area epics | Depends on | Size |
|---|---|---|---|---|---|
| M14 | World model | Service catalog from K8s and traces, dependency graph from service-graph metrics, baselines, change feed (deploys, flags, annotations), log pattern reduction, service browser | ENG E11, KNW E11, KNW E6 | M9 | XL |
| M15 | Workers, tasks, issues | Persistent workers per role, scheduled and event tasks, scheduled rechecks, Issues that group alerts by root cause and track the fix | WF E7, E8, E9 (issues); UI E11; VIS E9 | M8, M10 | L |
| M16 | Change risk and self-healing | PR risk check, deploy watch, fix as draft PR, rollback on approval, multi-step plans, autonomy per category, run as approver | WF E10, GOV E12 | M3, M9, M14 | XL |
| M17 | Gateway and deployment hardening | Outbound-only gateway that holds credentials and redacts, egress allowlist, TLS, encryption at rest, sandbox hardening, Helm chart | DEP E5, E9, E12; INT E10 | M2 | XL |
| M18 | More surfaces and sources | Microsoft Teams, Jira / Linear / Notion / Confluence (via MCP), ServiceNow, LaunchDarkly, SQL sources, uploads with PDF, generated wiki | UI E8; INT E12; KNW E7 | M9, M11 | L |

### Phase 4 — Enterprise and commercial (P3)

| Id | Master epic | What it delivers | Area epics | Depends on | Size |
|---|---|---|---|---|---|
| M19 | Enterprise identity | SAML / OIDC SSO, SCIM, sign-in enforcement, teams and group mapping, per-connection access, service accounts | GOV E5, E6, E7; UI E12; KNW E2 | M4 | XL |
| M20 | Enterprise deployment and commercial | Dedicated and BYOC options, SIEM / OCSF audit export, retention controls, multi-tenant SaaS, billing and caps, coding-agent plugins | DEP E7, E8, E10, E11; VIS E12 (vendor facts: not built) | M17, M19 | XL |

### Order and parallel tracks

```
M1 ─┬─ M2 ─┬─ M3 ─┬─ M8 ── M15
    │      │      ├─ M9 ── M14 ── M16
    │      │      └─ M10
    │      ├─ M5
    │      ├─ M7 ─┬─ M11
    │      │      └─ M13
    │      └─ M17
    ├─ M4 ─┬─ M12
    │      └─ M19 ── M20
    └─ M6
```
Two people can run M2→M3 and M4 in parallel after M1. M7 and M13 can start as soon as M2 gives a tool layer.

---

## 4. Target architecture

```
                       ┌────────────── surfaces ──────────────┐
 Slack ─┐              │ Slack adapter · Teams adapter · Web  │
 Teams ─┤              │ REST /api/v1 + SSE · MCP server      │
 Web   ─┘              └──────────────────┬───────────────────┘
                                          │
 alert / page /        ┌──────────────────▼───────────────────┐
 change webhooks ─────▶│ control plane (FastAPI + Postgres)   │
                       │  orgs, users, roles, teams           │
                       │  connections + secrets + health      │
                       │  alert rules, dedupe, incidents      │
                       │  investigations, evidence, streams   │
                       │  knowledge (KB, skills, memories)    │
                       │  policies, actions, approvals, audit │
                       │  job queue + scheduler (tasks)       │
                       └───────┬───────────────────┬──────────┘
                               │ runs turns        │ executes approved actions
                    ┌──────────▼─────────┐   ┌─────▼──────────────┐
                    │ agent runner       │   │ action executor    │
                    │ container per turn │   │ policy check →     │
                    │ Claude Code, no    │   │ connector write    │
                    │ creds, MCP client  │   │ tool → audit       │
                    └──────────┬─────────┘   └─────┬──────────────┘
                               │ tool calls (read)  │
                    ┌──────────▼────────────────────▼──────────┐
                    │ tool server (MCP): policy check, limits, │
                    │ redaction, evidence recording            │
                    │ connectors: grafana, prometheus, loki,   │
                    │ tempo, datadog, elastic, sentry, k8s,    │
                    │ aws, github, pagerduty, … , generic MCP  │
                    └──────────┬───────────────────────────────┘
                               │ direct, or through
                    ┌──────────▼──────────┐
                    │ cinipal-gateway     │ (customer network, outbound-only)
                    └─────────────────────┘
```

Rules of the design:
1. The agent container has no credentials and no network except the tool server and the model API.
2. Every tool call goes through one place that checks policy, applies limits, redacts, and records evidence.
3. Writes never run inside a turn. A turn files a proposal; the action executor runs it after approval.
4. Every row has `org_id`. Every state the Slack buttons need lives in Postgres (no memory-only proposals).
5. Connectors are plugins with one interface: `config_schema`, `health()`, `tools()` (read and write, typed params),
   `webhook_parsers()`.

---

## 5. Decisions to make before Phase 1
1. **Tenancy.** Self-hosted only for now, or SaaS later? (`org_id` on every row keeps both open.)
2. **Model access.** Keep the Claude subscription token only, or allow API keys / Bedrock? The entry script
   rejects API keys today on purpose.
3. **Front-end stack.** Suggested: React + Vite served by the FastAPI backend.
4. **Job execution.** Postgres queue first (simple) vs Temporal (Traversal rebuilt its agent runtime on it).
5. **Locked tests.** The new tool path changes how the agent reads data. The locked e2e scripts call the system
   from outside, so they should keep passing; any needed change to `e2e/` needs a new lock and a reason.
