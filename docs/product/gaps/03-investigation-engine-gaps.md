# Gap map: Investigation engine and agent architecture

Source: `docs/product/spec/03-investigation-engine.md` Part D, 220 requirements (REQ-ENG-001 to REQ-ENG-220). Status is judged against the code as it is on `main` today. Scope of the code read: `agent/prompt-*.md`, `agent/schema-*.json`, `agent/bin/*` (cinipal-agent, cinipal-logs, cinipal-metrics), `connector/app/flow.py`, plus the helpers those files call (`connector/app/agent.py`, `messages.py`, `kb.py`, `runbook.py`, `main.py`, `eventlog.py`) and `standin/app.py`.

## Summary

| Status | Count |
|---|---|
| have | 6 |
| partial | 68 |
| missing | 141 |
| n/a | 5 |
| **Total** | **220** |

| Priority (partial and missing only) | Count |
|---|---|
| P0 platform base | 7 |
| P1 core parity | 86 |
| P2 differentiators | 98 |
| P3 enterprise and commercial | 18 |
| (no priority: have or n/a) | 11 |

Points to know before planning:

- The engine is one linear Claude session per alert channel. Almost all of Part D (parallel hypotheses, sub-agents, steering, durable workflows, metering) needs a new runtime, not more prompt work. The P0 base (items 1 to 4 below) comes first.
- Two things are safety-relevant and already better than the spec's bar: fixes need a human click, and the fix path is a fixed table in `connector/app/messages.py`. But approval is open to any non-bot Slack user, proposals live in memory, and there is no expiry.
- Findings the spec does not cover directly: `agent/bin/cinipal-agent` keeps only `structured_output` from the claude result line, so the token usage and `total_cost_usd` there are dropped (REQ-ENG-168 gap). The connector never checks that an evidence excerpt occurs in the helper output (REQ-ENG-060 gap). The Claude session transcripts in the `cinipal-agent-state` volumes keep every tool output with no retention rule (REQ-ENG-153 gap).
- The `n/a` rows are Resolve-specific: the SRE-1 model and its training data, Resolve's price list and billing unit, and the Ultra depth launch claim. The training items in D9 and D10 (REQ-ENG-172 to 178) are marked missing P3 and kept out of the epics' main scope.
- REQ-ENG-161 (zero-data-retention terms) is a contract item, not code. The current path is a Claude subscription token, which is not a ZDR API agreement. Flag it to legal before any customer use.

## Top gaps

Build order, P0 first. Each item names the folder and the new piece to build in this repo.

1. **Postgres state and durable runs (P0).** Add a `db` service to the root `docker-compose.yml` and a new `platform/` package. Tables: investigations, turns, steps, evidence, proposals, audit. Replace `connector/app/eventlog.py` (events.jsonl) and the in-memory `Flow.proposals` in `connector/app/flow.py`. Each turn becomes a resumable step with its own retry. Covers 128-131, 136, 138.
2. **Read-only tool layer that keeps credentials out of the agent (P0).** Put Loki and Prometheus behind a tool service with allowlisted, read-only query templates, in a new `platform/tools/`. Keep `agent/bin/cinipal-logs` and `cinipal-metrics` as thin clients for now. Record each tool call with its output in the ledger. Covers 153, 158, 074.
3. **Action policy table (P0).** Add an `action_policy` table with run, ask first and never run per action. Check it in `flow.py execute()` before any call. Turn `messages.FIX_ACTIONS` into data loaded from that table. Covers 089, 199, 200.
4. **Approval hardening (P1).** Give each proposal `expires_at` (one hour) and check it in `on_click`. Require the approver to hold a role and be able to run investigations (`connector/app/flow.py` on_click). Reject service accounts by account type, not only `is_bot`. Covers 118, 120, 201, 139.
5. **Generic alert ingestion and alert filters (P0 then P1).** Replace the one-payload `standin/app.py` `/alert` handler with source adapters that normalise to one alert record. Add a filter table (Off, Investigate, Handle pages) and dedupe on fingerprint plus rule. Covers 001, 002, 014, 015, 016, 033.
6. **Structured hypotheses and causal chain (P1).** In `agent/schema-investigate.json`, add `hypotheses[]` with status (confirmed, ruled_out, traced_downstream), per-item evidence references, `causal_chain[]` with evidence per link, plus `scope`, `impact`, `timeline` and `missing_evidence`. Render them in `messages.root_cause_message`. Covers 050, 052, 053, 068, 070, 079, 085.
7. **Verifier gate before posting (P1).** Add a `verify-report` turn with its own prompt and schema. It re-runs the cited queries. Enforce in code that every excerpt occurs in the stored tool output, and drop findings that do not. Covers 059, 060, 061, 084.
8. **Evidence kinds and full query trail (P1).** Add `deploy`, `code`, `pr` and `topology` to the evidence schema. Store every tool call from the session transcript in the ledger, not only the cited ones. Covers 071, 073, 074, 155.
9. **Fix proposal details (P1).** Add `risk`, `duration` and `reversible` to the `fix` object in the schema, and show them in `messages.fix_proposal_message`. Covers 123.
10. **Feedback loop (P1).** Add thumbs up and down buttons to the root-cause message. A thumbs-down opens a reason modal, like `runbook.py` does now. Store both in the ledger. Thumbs-down cases feed the eval set. Covers 099, 113, 114, 145, 182.
11. **Stop, steer and reinvestigate (P1).** Add a stop control that uses the existing kill path in `connector/app/agent.py` (`docker kill`), and keep the findings so far. Queue new context into the next turn. Add a Reinvestigate action. Covers 105-112.
12. **Usage and metering (P1).** In `agent/bin/cinipal-agent` `finish()`, pass `usage` and `total_cost_usd` from the claude result line into `cinipal_result`. Keep per-hour and per-day counters in Postgres and block at limits. Covers 038, 039, 049, 168, 205-211.
13. **Eval harness with repeated runs (P1).** Run each `e2e/lib/scenarios.py` case N times and report pass rate with a 95 percent interval. Add a quality gate to `make gate` that rejects regressions. Covers 180, 181, 183, 186, 194.
14. **Post-mortem turn and runbook links (P1).** Add a `postmortem` turn (`agent/prompt-postmortem.md` and a schema) and reuse the runbook approval in `connector/app/runbook.py`. Link runbooks to alert rules by name, not only by front matter. Covers 090-092, 142.
15. **Web app shell with auth, then investigation view (P0, P1).** Add a new `web/` service with login. Build investigation pages with versioned sections, citation hover and detail, steer, and feedback. Covers 072, 075, 083, 098, 220.
16. **REST and MCP investigation API (P1).** Add `POST /investigations` (from problem text or an alert), `GET /investigations/{id}` and follow-up by session id, with `wait_seconds`. Wrap the same turns. Covers 025-027, 030, 197, 198.
17. **Roles and identity (P1).** Add a users table that maps Slack user ids to roles (admin, approver, member). Use it for trigger registration, approver rules and session ownership. Covers 023, 139, 140, 201.
18. **Code and deploy ingestion (P1).** Add a read-only GitHub connector and a deploy-event feed. Use them for the `code` and `pr` evidence kinds (item 8). Covers 076, 125, 126, 157.
19. **Model and output-budget settings (P2).** Make the model a per-rule setting instead of `AGENT_MODEL` alone. Set the CLI output-token limit to at least 16000 in `agent/bin/cinipal-agent`. Confirm the env var name for the pinned CLI (2.1.332) before relying on it. Covers 045-047.
20. **Knowledge snapshot per incident (P2).** Copy `/kb` into a per-incident snapshot at investigate start, and read that snapshot in every turn of the incident. Covers 141, 143.
21. **Service graph from service cards (P2).** Turn `kb/services/*.md` into a structured dependency graph, and traverse it in both directions. This feeds shadow-mode and dependency-based elimination before the live model (E11). Covers 054, 064, 147.

## Epics

Size: S under a week, M one to three weeks, L three to six weeks, XL over six weeks, for one engineer.

| Epic | Goal | REQ ids | Depends on | Size |
|---|---|---|---|---|
| E1 Platform base: durable runs, ledger, read-only tool layer | Postgres state, resumable steps, ledger, tool service | 066, 128, 129, 130, 131, 136, 138, 158 | none | XL |
| E2 Surfaces: API, web investigation view, citations UI | REST and MCP entry points, web views for reports, citations and queries | 025, 026, 027, 029, 030, 072, 075, 077, 083, 093, 094, 095, 098, 197, 198, 220 | E1 | XL |
| E3 Alert intake, filters, triage, paged decisions | Alert filters, triage outcomes, shadow decisions, thread replies, paging fallback | 001-010, 012-018, 031-033, 035-037, 040, 096, 218, 219 | E1 | L |
| E4 Investigation core: hypotheses, parallel tests, roles, verifier | Multiple hypotheses, parallel sub-tests, investigator and verifier roles | 050-063, 065, 137, 143 | E1 | L |
| E5 Evidence, citations, reports and channel output | Causal chain, citation kinds, report sections, versions, Slack output controls | 067, 068, 070, 071, 073, 074, 076, 078-082, 084-088, 097, 155, 213-217 | E1, E4 | L |
| E6 Actions, approvals, policy and audit | Action policy, approval expiry and approver rules, proposal details, audit | 089, 118-127, 199, 200, 201 | E1 | L |
| E7 Follow-ups, steering, stop, feedback | Follow-up rules, steer and stop, reinvestigate, feedback and reasons | 099, 101-103, 105-110, 112-114 | E1, E5 | M |
| E8 Knowledge, memory and post-mortems | Post-mortem turn, memory cards, runbook links, knowledge approval and reuse | 090, 091, 092, 100, 141, 142, 144, 145, 146, 154 | E1, E7 | M |
| E9 Usage, metering, spend and billing | Budgets, caps, run cost, limit behaviour, usage emails | 011, 038, 039, 049, 104, 111, 167, 168, 169, 205-212 | E1 | M |
| E10 Models, depth, evals and latency | Per-rule model, output budget, depth modes, scored eval harness, calibration (training items out of scope) | 028, 034, 041-048, 069, 164-166, 170-196 | E1, E5 | L |
| E11 World model and telemetry reduction | Service graph, live model, log pattern reduction, code and change ingestion | 064, 147-153, 156, 157 | E1, E2 | XL |
| E12 Workers, governance and enterprise | Worker concept, Slack and Teams triggers, visibility, BYO model, ZDR, gateway | 019-024, 115-117, 132-135, 139, 140, 159-163, 202-204 | E1, E6 | L |

## Full table

Status key: `have`, `partial`, `missing`, `n/a`. Notes cite repo files (relative to the repo root). The R/T column is the spec's tag: R for Resolve, T for Traversal, R,T for both.

| REQ id | requirement | R/T | status | prio | notes / Cinipal file or what to build |
|---|---|---|---|---|---|
| REQ-ENG-001 | Alert filter per alert: Off, Investigate or Handle pages | R | missing | P1 | No filter model. standin/app.py alert() opens an incident for every firing alert. Add filter table and routing in standin. |
| REQ-ENG-002 | Investigate-level filter defaults to Adaptive mode | R | missing | P1 | Depends on 003. Nothing in code. |
| REQ-ENG-003 | Triage, Adaptive and Always deep modes selectable per filter | R | missing | P1 | Only one path: the investigate turn (flow.py run_incident). Add modes as turn options. |
| REQ-ENG-004 | Deep investigation for every Handle-pages match, no mode choice | R | missing | P1 | Depends on 001 and paging (012). |
| REQ-ENG-005 | Filter change into or out of Handle pages needs Review and apply | R | missing | P1 | Needs admin UI and audit (127). No config UI exists. |
| REQ-ENG-006 | Reply in thread of each matching alert in alert channels | R | missing | P1 | connector/app/main.py only reacts to channel_created. No alert-channel watch. Post root cause in the alert thread. |
| REQ-ENG-007 | Continue Investigation control on Triage results that escalate | R | missing | P1 | No triage result exists. Depends on 036. |
| REQ-ENG-008 | "go deeper" in a Triage thread is chat, not a deep run | R | missing | P2 | Mentions only (flow.py on_mention). Plain thread replies are ignored. |
| REQ-ENG-009 | Close-or-escalate decision per paged alert before deep run ends | R | missing | P1 | No close or escalate field in schema-investigate.json. Add a decision field. |
| REQ-ENG-010 | Escalate a paged alert whenever a close lacks cited evidence | R | missing | P1 | Evidence minItems 1 is schema-only. No close path exists. Add a close gate in the verifier (058-061). |
| REQ-ENG-011 | Escalate without investigating when credit limit reached | R | missing | P2 | No credit or usage model. Depends on 049 and 205. |
| REQ-ENG-012 | Keep paging-tool escalation timeout as fallback | R | missing | P1 | No paging tool integration. Needs a PagerDuty-style adapter. |
| REQ-ENG-013 | Record Would close and Would escalate without changing routing | R | missing | P1 | No shadow mode. Store the decision in the ledger (128-131 base). |
| REQ-ENG-014 | Auto-join webhook with channel ID, type and bearer token | R | partial | P1 | Slack channel_created event over Socket Mode (connector/app/main.py:48, flow.py on_channel_created). No webhook, no channel-type or token check. |
| REQ-ENG-015 | Wildcard channel name pattern with * and ? | R | partial | P1 | Fixed prefix only: name.startswith(PREFIX) in flow.py on_channel_created. Add a glob matcher and a rule table. |
| REQ-ENG-016 | Start investigation when agent is invited to a matching channel | R | partial | P1 | Starts on channel_created, then self-joins (flow.py join). Not triggered by an invite event. |
| REQ-ENG-017 | Stop reading a channel after 96 h idle; Resume channel updates | R | missing | P2 | No idle timer. Needs the durable scheduler (128) and channel state. |
| REQ-ENG-018 | Auto-deploy rule joins and investigates new matching channels | T | partial | P1 | The fixed prefix trigger acts as one rule. No rule table, no deploy-rule concept. |
| REQ-ENG-019 | At most one Worker per channel or conversation | T | missing | P2 | No Worker concept. Closest is one turn queue per channel (flow.py channel_queue, max_workers=1). |
| REQ-ENG-020 | Worker custom instructions capped at 5,000 characters, required for Custom | T | missing | P2 | No custom instructions field. Add with the Worker and skills model (E12). |
| REQ-ENG-021 | Slack join triggers match channel name, topic or description | T | missing | P2 | Only the name is checked (flow.py on_channel_created). Read topic and purpose from conversations.info. |
| REQ-ENG-022 | Teams join triggers match channel name or description only | T | missing | P2 | No Teams integration. Slack only (slack/cinipal.manifest.yaml). |
| REQ-ENG-023 | Trigger registration, viewing and deletion limited to org admins | T | missing | P1 | No roles or admins. Needs the roles model (E12). |
| REQ-ENG-024 | Trigger keyword and sender matches are case-sensitive | T | missing | P2 | No keyword triggers exist yet. |
| REQ-ENG-025 | MCP investigate runs lightning depth unless mode is default | T | missing | P1 | No MCP surface. Add an MCP tool over the investigate turn (E2). |
| REQ-ENG-026 | MCP investigate returns report within wait_seconds, else session_id | T | missing | P1 | No caller-facing API. The turn runs only from the Slack flow (flow.py run_incident). |
| REQ-ENG-027 | Continue an investigation when caller passes follow_up_session_id | T | partial | P1 | Sessions resume internally (--resume in agent/bin/cinipal-agent; flow.py sessions dict). No caller-supplied session id. |
| REQ-ENG-028 | Accept thinking_mode default, lightning, auto, deep, fast | T | missing | P2 | No depth modes. Model is one env setting (AGENT_MODEL in connector/app/agent.py). |
| REQ-ENG-029 | Response header stating requested and resolved depth | T | missing | P2 | Depends on 025-028 API. |
| REQ-ENG-030 | Start investigation from a problem description in one tool call | R | missing | P1 | Investigations start only from the channel alert (flow.py wait_for_alert). Add a problem-based entry point in the API. |
| REQ-ENG-031 | Thread reply with verdict reaction: Address Now, Soon, Alert Needs Update | T | missing | P2 | No verdict concept. Needs a verdict field in the schema. |
| REQ-ENG-032 | Verdict from telemetry, history, tickets and discussion, not frequency | T | partial | P2 | Investigate reads live telemetry and KB notes (prompt-investigate.md). No tickets, no discussion, no verdict labels. |
| REQ-ENG-033 | Answer a repeated alert once in full and link each duplicate | T | partial | P1 | standin/app.py alert() dedupes by fingerprint while the incident is open. Duplicate posts are not linked to one answer. |
| REQ-ENG-034 | Switch session depth on follow-up via depth control or thinking_mode | T | missing | P2 | Depends on 028. |
| REQ-ENG-035 | Triage uses attached runbook, or builds impact estimate if none | R | partial | P1 | Investigate reads runbooks in /kb (prompt-investigate.md step 1). No triage turn and no impact estimate. |
| REQ-ENG-036 | Triage outcomes: silence, group, route to team, go deeper | R | missing | P1 | No triage turn. Add a triage schema with this outcome enum. |
| REQ-ENG-037 | Record past-engagement signals: views, replies, reactions, clicks | R | partial | P2 | events.jsonl logs button clicks (fix_approved, fix_denied) and mentions (ask_received). No view or reaction tracking. |
| REQ-ENG-038 | Separate budgets: triage 250/h and 750/day; deep 30/h and 100/day | R | missing | P1 | No budgets. Needs usage counters in the ledger (E9). |
| REQ-ENG-039 | Deep budget charged under Adaptive only when Adaptive escalates | R | missing | P1 | Depends on 038 and 002. |
| REQ-ENG-040 | Deep Investigation control and /rca command from chat | R | missing | P2 | No slash commands (manifest has none). Add a button and a command. |
| REQ-ENG-041 | Depth options: default (scaled to scope) and lightning (quick) | T | missing | P2 | One depth only. See 028. |
| REQ-ENG-042 | Choose depth automatically when the user does not choose | T | missing | P2 | No depth routing. Depends on 028. |
| REQ-ENG-043 | Worker chooses depth per question, from fast pass to full | T | missing | P2 | No Worker concept. Depends on 041. |
| REQ-ENG-044 | Ultra depth for the hardest problems (launch post only) | T | n/a | - | Launch-post marketing item, not in the API enum. Nothing to build. |
| REQ-ENG-045 | Admin picks a model family per alert rule, chat or task | R | partial | P2 | One global AGENT_MODEL (default sonnet, connector/app/agent.py, agent/bin/cinipal-agent). No per-rule choice or UI. |
| REQ-ENG-046 | Run incident investigations on the Pro Fast tier by default | R | partial | P2 | Default model is sonnet, set in code. No tier concept. |
| REQ-ENG-047 | Per-response output token budget of at least 16,000 per agent call | R | missing | P2 | No max-output setting in agent/bin/cinipal-agent or the docker run args (connector/app/agent.py). Set the CLI output-token limit (confirm the env var name for CLI 2.1.332) and test it. |
| REQ-ENG-048 | No "be thorough" or "think carefully" in 4.6-model prompts | R | have | - | Grep of agent/prompt-*.md finds neither phrase. Add a check in tests/ to keep it so. |
| REQ-ENG-049 | Spend caps per run, team and org; pause run at per-run limit | R | missing | P1 | No spend tracking. The claude result line has total_cost_usd, but bin/cinipal-agent keeps only structured_output. Needs E9. |
| REQ-ENG-050 | Generate multiple candidate root-cause hypotheses per investigation | R,T | partial | P1 | One root_cause object (schema-investigate.json). ruled_out holds false leads. No hypothesis list with status. |
| REQ-ENG-051 | Test each hypothesis in parallel on metrics, logs, traces, deploys, code | R,T | missing | P1 | One sequential Claude session with Bash, Read, Grep, Glob. No traces, no deploy data, no code source. |
| REQ-ENG-052 | Mark each hypothesis confirmed, ruled out or traced downstream | R | partial | P1 | Only ruled_out and root_cause exist. No per-hypothesis status. |
| REQ-ENG-053 | List each ruled-out hypothesis with the evidence that eliminated it | R,T | partial | P1 | ruled_out has component and why. No evidence reference per item (schema-investigate.json). |
| REQ-ENG-054 | Eliminate explanations contradicting dependencies, timing or baselines | T | partial | P2 | Timing rule in prompt-investigate.md (problem that ended before the alert). No dependency graph or baselines. |
| REQ-ENG-055 | Spawn sub-agents as child tasks with ID, budget and cancel scope | T | missing | P2 | No sub-agents. bin/cinipal-agent allows only Bash, Read, Grep, Glob. |
| REQ-ENG-056 | Run analyses dispatched in the same turn in parallel | T | partial | P2 | Claude Code can issue parallel tool calls in one message. Not designed, not tested. |
| REQ-ENG-057 | Collect child-task results at next decision point without blocking | T | missing | P2 | Depends on 055. |
| REQ-ENG-058 | Investigator, verifier and communicator roles | R | partial | P1 | Turns investigate, verify, ask, runbook exist (agent/bin/cinipal-agent). No separate verifier or communicator agent. |
| REQ-ENG-059 | Verifier checks each hypothesis against production evidence before report | R | partial | P1 | Evidence rules in prompt-investigate.md step 4 and schema minItems 1. No check before posting. The verify turn runs only after a fix. |
| REQ-ENG-060 | Discard conclusions that fail verification instead of reporting them | R | missing | P1 | Nothing discards. Code does not check that excerpts appear in the helper output (flow.py posts the result as given). |
| REQ-ENG-061 | Verifier re-runs queries to reproduce a conclusion before standing by it | R | partial | P1 | verify turn re-queries the alert metric after a fix (prompt-verify.md). Root-cause evidence is not reproduced before the report. |
| REQ-ENG-062 | Communicator posts stakeholder updates while investigation runs | R | partial | P2 | The status message is edited with agent progress lines (flow.py on_line, messages.status_message). No stakeholder updates. |
| REQ-ENG-063 | Lead or planner frames the investigation and assigns hypotheses | R | missing | P2 | No planner. Depends on 055 and 058. |
| REQ-ENG-064 | Dependency graph analysed both ways from symptom, ten-plus hops | T | missing | P2 | Service cards list components and owners only (kb/services/orders-sync.md). No graph, no traversal. |
| REQ-ENG-065 | Distinguish originating failure from downstream symptoms | R,T | partial | P1 | root_cause.component (origin) and trigger_component (what set it off). No symptom list. Prompt step 3 says to follow the symptom back. |
| REQ-ENG-066 | Shared evidence layer outliving a session, readable by agents and engineers | R | partial | P1 | events.jsonl (connector-data) keeps results per channel, served at GET :8070/events. Agents cannot query it, and it is not shared across incidents. |
| REQ-ENG-067 | One causally consistent root cause with evidence chain and remediation path | T | partial | P1 | One root cause and one fix in the schema. No chain and no consistency check. |
| REQ-ENG-068 | Causal chain from root cause to trigger, each link cites evidence | R | missing | P1 | Only component and trigger_component. Evidence is not linked per step (schema-investigate.json). |
| REQ-ENG-069 | Score causal chain against reference chain; pass at 0.8 or more | R | missing | P1 | No chain to score. e2e/lib/scenarios.py is a pass or fail oracle for 7 kinds only. Depends on 068. |
| REQ-ENG-070 | State scope, impact, evidence chain, remediation, missing or contradictory evidence | T | partial | P1 | Evidence and fix reason exist. No scope, impact or missing-evidence fields in the schema. |
| REQ-ENG-071 | Citation for each finding: metric, log, deploy, diff, PR, topology | R,T | partial | P1 | Evidence kinds are log and metric only (schema-investigate.json). No deploy, diff, PR or topology kinds. |
| REQ-ENG-072 | Citation preview on hover and full detail on click | R,T | missing | P2 | No web app. Slack shows the excerpt inline (messages.root_cause_message). |
| REQ-ENG-073 | Link each citation to the source platform's underlying data | R,T | partial | P2 | One Grafana dashboard link in the root cause message (messages.py DASHBOARD_PATH). No per-citation links. |
| REQ-ENG-074 | Evidence trail of every query and data point used | R | partial | P1 | Only cited evidence is in events.jsonl. The full tool calls survive in the session files of the cinipal-agent-state volume (CLAUDE.md State). Make it a queryable record. |
| REQ-ENG-075 | User pulls and edits the source queries behind any finding | R | missing | P2 | No UI. The ask turn can re-query but not edit. Needs the web view (E2). |
| REQ-ENG-076 | File path and line number for every code finding | R | missing | P2 | No code access. Depends on code ingestion (157). |
| REQ-ENG-077 | Read-citation operation exposing the evidence behind a citation | T | missing | P2 | No API. GET :8070/events returns raw events, not citations. |
| REQ-ENG-078 | Tie alerts and tickets that share one cause to a single issue | R,T | missing | P2 | Each alert opens its own channel (standin/app.py open_incident). No issue record. |
| REQ-ENG-079 | Report: summary, confidence, evidence, anomalies, timeline, impact, next steps | T | partial | P1 | Summary, confidence, evidence and ruled out are posted (messages.root_cause_message). No anomalies, timeline or impact. |
| REQ-ENG-080 | Report sections: What happened, Root cause, Key evidence, Recommendations | R | partial | P2 | Root-cause and fix messages roughly map to Root cause, Evidence and Recommendations. No What happened section. |
| REQ-ENG-081 | Structured incident report: Root Cause Analysis, Causal Timeline, Impact | R | missing | P2 | standin keeps open and resolved times only (standin/app.py incident_outcome). No report object. |
| REQ-ENG-082 | Label each root-cause analysis and alert assessment High, Medium or Low | T | have | - | Schema confidence enum, shown as Confidence in root_cause_message. Alert assessments do not exist yet. |
| REQ-ENG-083 | Hover explanation: confidence reflects data completeness, not certainty | T | missing | P2 | Needs a web or hover UI. Slack has no hover, so put the sentence in the message text. |
| REQ-ENG-084 | Flag Low-confidence results as needing human confirmation | T | missing | P1 | Confidence is shown but not flagged (messages.py root_cause_message). Add a flag and a confirm action. |
| REQ-ENG-085 | Present hypotheses, including ruled-out ones, in the report | T | partial | P1 | Ruled-out list is shown. Candidate hypotheses are not (see 050). |
| REQ-ENG-086 | Versioned report sections with version id and creation time | R | missing | P2 | Runbook drafts have history (connector/app/runbook.py, runbooks/history). Investigate results are not versioned. |
| REQ-ENG-087 | Milestones (first hypothesis, converged cause, end) excluding human wait | R | partial | P2 | Events have ts, and ask_answered records seconds. No milestones, no human-wait exclusion. |
| REQ-ENG-088 | Mark milestones as measured only when derived from revision history | R | missing | P2 | Depends on 086. |
| REQ-ENG-089 | Recommendations labelled as suggestions; run only with write access and policy | T | partial | P0 | Fix shows as Proposed fix and needs Approve (messages.fix_proposal_message). No connection write-access or action-policy check. Ties to 199. |
| REQ-ENG-090 | Post-mortem draft: summary, timeline, five whys, comparison, suggested alerts | T | missing | P1 | The runbook turn is the nearest thing (bin/cinipal-agent, prompt-runbook.md). No post-mortem schema or content. |
| REQ-ENG-091 | Post post-mortem draft when channel agrees the incident is resolved | T | missing | P1 | Runbook draft posts after verify says recovered (flow.py agent flow). Depends on 090 and an agreement signal. |
| REQ-ENG-092 | Post-mortem requested by mention or from the web app | T | missing | P1 | The ask turn answers questions only (prompt-ask.md). Needs a postmortem turn. |
| REQ-ENG-093 | Visuals: health board, trend, comparison, timeline, topology, noise | T | missing | P2 | No visuals. Grafana dashboards exist (demo/grafana) but the agent renders no charts. |
| REQ-ENG-094 | Static visuals expandable in the web app and posted as images in chat | T | missing | P2 | Depends on 093. |
| REQ-ENG-095 | Visual status colours: green good, orange watch, red act | T | missing | P2 | Depends on 093. |
| REQ-ENG-096 | Investigation summary posted in the same thread as the triggering message | R,T | partial | P1 | Ask replies are threaded. Root cause and fix are top-level posts in the incident channel (flow.py run_incident). |
| REQ-ENG-097 | Keep agent summary current and pin it when pins scope is granted | R | missing | P2 | Only judge.py pins its own start message. No summary message. |
| REQ-ENG-098 | Link to the full investigation in the web app in every chat report | T | missing | P1 | No web app. Only the Grafana dashboard link exists. Depends on the web shell (P0). |
| REQ-ENG-099 | Feedback control on every chat-platform report | T | missing | P1 | No feedback buttons. messages.py has Approve, Deny and runbook buttons only. |
| REQ-ENG-100 | Memory proposal card in a thread when the agent proposes to remember | T | missing | P1 | No memory concept. The runbook approval flow (connector/app/runbook.py) is the nearest pattern. |
| REQ-ENG-101 | Continue investigation on a follow-up in its thread or web session | R,T | partial | P1 | Mentions in incident channels run the ask turn on the same session (flow.py answer_question). Plain thread replies are ignored. No web session. |
| REQ-ENG-102 | Run follow-up on another's or a failed investigation in requester's copy | T | missing | P2 | One shared session per channel (flow.py sessions). No copies. |
| REQ-ENG-103 | New investigation, not follow-up, when the analysis window changes | T | missing | P2 | No analysis window concept. |
| REQ-ENG-104 | Do not meter a follow-up as a new investigation | T | missing | P2 | No metering yet (E9). Keep this rule when metering is added. |
| REQ-ENG-105 | Steer control in the investigation view | R | missing | P2 | No investigation view. A mention is the only way to add context. |
| REQ-ENG-106 | Accept new context from human, Worker, MCP client or parent while running | R,T | partial | P2 | A mention during an investigate turn queues behind it and runs after (flow.py channel_queue). Context is not injected into the running turn. |
| REQ-ENG-107 | Apply new context at the next step boundary | T | missing | P2 | No steering of a running Claude session. Depends on 106. |
| REQ-ENG-108 | Synchronous accept or reject for steer or stop, with state | T | missing | P2 | No steer or stop command. |
| REQ-ENG-109 | On stop: cancel in-flight work, propagate, release sandbox, finalise with findings | T | partial | P1 | A timeout kill exists (agent.py run_turn: docker kill, proc.kill). No user stop. A killed turn keeps no findings. |
| REQ-ENG-110 | Stopped investigation stays available for follow-ups | T | partial | P2 | Session persists in the cinipal-agent-state volume and ask can resume it. No stopped state. |
| REQ-ENG-111 | Running investigation not stopped at a usage limit; only new ones blocked | T | missing | P2 | A usage-limit error is retried twice, then fails the turn (flow.py RETRYABLE_RE, RETRY_DELAYS). Needs a limits model (E9). |
| REQ-ENG-112 | Reinvestigate action re-runs the alert with current knowledge | R | missing | P2 | No re-run. A new alert creates a new channel only. |
| REQ-ENG-113 | Thumbs-up and thumbs-down feedback per investigation | R,T | missing | P1 | None. Store in the ledger (E7). |
| REQ-ENG-114 | Record the user's description when feedback is thumbs-down | R | missing | P1 | Depends on 113. |
| REQ-ENG-115 | Clear Worker schedules when stopped; keep feed and scratchpad readable | T | missing | P3 | No Worker and no schedules. |
| REQ-ENG-116 | Stopped Worker keeps answering @mentions | T | missing | P3 | No Worker. Mentions in incident channels keep working (flow.py on_mention), but there is no stopped state. |
| REQ-ENG-117 | Restart a Worker with its previous type and instructions | T | missing | P3 | No Worker. |
| REQ-ENG-118 | Action approval expires after one hour; proposal must be made again | T | missing | P1 | Proposals are in memory with no expiry (flow.py self.proposals). Add expires_at and check it in on_click. |
| REQ-ENG-119 | Approved action runs exactly as proposed; params unchanged after approval | T | have | - | execute() runs the plan stored at proposal time (flow.py execute, messages.fix_plan). Add a plan hash to the audit record. |
| REQ-ENG-120 | Prevent service accounts from approving action requests | T | partial | P1 | Bot users are rejected (flow.py on_click is_bot). Any human Slack user can approve, and there are no account types. |
| REQ-ENG-121 | PagerDuty action from a Worker or service account needs approval even on Always allow | T | partial | P1 | No PagerDuty. Every fix already needs a click (flow.py execute), but there is no policy level to override. |
| REQ-ENG-122 | Reject code repository writes by default; permit only when granted | T | have | - | No code write path: the six FIX_ACTIONS call only orders-sync and payment-webhook. A grant mechanism is needed when code actions arrive. |
| REQ-ENG-123 | Proposed fix shows action, reason, risk level, duration, revertibility | R | partial | P1 | Shows action, parameter, target and reason (messages.fix_proposal_message). No risk, duration or revert fields in schema-investigate.json. |
| REQ-ENG-124 | Confirm recovery on live signals and that the incident's alerts stopped | R,T | partial | P1 | verify turn checks the alert metric only (prompt-verify.md). The alert-stopped signal comes from the Grafana resolved webhook (standin/app.py alert()), not checked before close. |
| REQ-ENG-125 | Verify a proposed code fix in staging before production | T | missing | P2 | No code fixes exist. |
| REQ-ENG-126 | Roll back a failed deployment before proposing a code fix | T | missing | P2 | No deploy tool and no rollback action. |
| REQ-ENG-127 | Audit trail of every action with reasoning, evidence and requester | R,T | partial | P1 | Events fix_proposed, fix_approved (user_id) and fix_executed (params) in events.jsonl, and GET /admin/audit on orders-sync. No single audit log with reasoning. |
| REQ-ENG-128 | Each investigation loop a durable workflow another worker can replay | T | missing | P0 | Single connector process with in-memory queues (flow.py). Needs a durable workflow engine and Postgres. |
| REQ-ENG-129 | Each model call and each tool call retryable on its own, with its own timeout | T | partial | P0 | Each turn has a timeout and turn-level retries (agent.py TIMEOUT, flow.py RETRY_DELAYS). No per-tool-call retry. |
| REQ-ENG-130 | Clear a partial step's written rows before a retry rebuilds the step | T | missing | P0 | No step rows. A retry starts a new container and session (flow.py _run_queued). Needs a step ledger. |
| REQ-ENG-131 | Durable ledger of messages, evidence, analysis, sandbox for any worker to resume | T | partial | P0 | events.jsonl and the session volume, rebuilt at start (flow.py restore). File-based, not a queryable ledger. |
| REQ-ENG-132 | Wake a dormant Worker workflow on a channel signal, schedule or timer | T | missing | P3 | No Worker and no scheduler. |
| REQ-ENG-133 | Run each Worker schedule with the Worker's full channel context | T | missing | P3 | No schedules. |
| REQ-ENG-134 | Expire a recurring schedule running more than daily after 12 h to 3 days | T | missing | P3 | No schedules. Vendor-specific expiry rule. |
| REQ-ENG-135 | Do not expire daily, less frequent or one-time schedules | T | missing | P3 | No schedules. |
| REQ-ENG-136 | Background task durable across restarts, with sandbox and memory; resume | R | partial | P0 | Session volume and restore() survive restarts (flow.py). No background task object and no sandbox state. |
| REQ-ENG-137 | Manage context: decide what to retrieve, compress and omit per step | R,T | partial | P2 | Claude Code manages its session context. Prompts say to read the KB selectively. No explicit context manager. |
| REQ-ENG-138 | Persist session status: running, idle, follow_up_running, failed, cancelled | T | partial | P1 | agent_finished has an ok flag only (flow.py). No status enum. |
| REQ-ENG-139 | Require the session owner's identity to send follow-ups | T | missing | P1 | Any channel member can mention and get an answer (flow.py on_mention). No owner check. |
| REQ-ENG-140 | Give each chat an owner of Me or Organization | R | missing | P2 | No owner concept. |
| REQ-ENG-141 | Search organization and team knowledge together; team guidance first | R | partial | P2 | KB is one folder (kb/services, kb/runbooks, kb/incidents). No team scope or ranking. |
| REQ-ENG-142 | Use a runbook linked to an alert rule in full; find unlinked by relevance | R | partial | P1 | Linked runbook via front matter (connector/app/kb.py). Unlinked runbooks are found by the model reading files, with no relevance search. |
| REQ-ENG-143 | Keep an investigation on the knowledge version it started with | T | partial | P2 | /kb is mounted read-only per turn (docker run -v cinipal-kb:/kb:ro). Later turns see later edits. No per-incident snapshot. |
| REQ-ENG-144 | Person approves every memory or knowledge proposal before it takes effect | R,T | partial | P1 | Runbook drafts need Approve, Edit or Discard (connector/app/runbook.py). No memory proposals exist. |
| REQ-ENG-145 | Turn an engineer's correction into a reusable skill or knowledge item | R,T | partial | P1 | Approved runbook drafts become KB files that agents read (runbook.py save). No correction path from feedback. |
| REQ-ENG-146 | Validate a knowledge change through the same eval pipeline as the agent | R | missing | P2 | Runbook drafts are not evaluated. e2e tests cover the fault kinds, not KB edits. |
| REQ-ENG-147 | Live model of services, dependencies, deploys, baselines and change history | T | missing | P2 | Hand-written service cards in kb/services only. No live model. |
| REQ-ENG-148 | Rebuild the live model as telemetry arrives and deploys happen | T | missing | P2 | Depends on 147. |
| REQ-ENG-149 | Keep the live model without a hand-maintained configuration database | T | missing | P2 | The current model is hand-maintained (kb/services). The opposite of this requirement. |
| REQ-ENG-150 | Reduce routine log records to a pattern, a count and a baseline rate | T | missing | P2 | Agent reads raw lines (cinipal-logs, --limit up to 1000). No reduction. |
| REQ-ENG-151 | Keep deviating records at full fidelity with change, size and first upstream mover | T | missing | P2 | Depends on 150. |
| REQ-ENG-152 | Run telemetry reduction inside the customer boundary before any reasoning | T | missing | P2 | Agent queries Loki and Prometheus directly over the Docker network. No reduction step. |
| REQ-ENG-153 | Query observability at runtime; no raw data kept beyond investigations | R | partial | P1 | Queries are live (bin/cinipal-logs, bin/cinipal-metrics). Raw tool output stays in session files of cinipal-agent-state volumes with no retention rule. |
| REQ-ENG-154 | Shared memory across agents that persists learnings from investigations | R | partial | P1 | Shared KB and incident notes persist. No agent write path; only approved runbook drafts reach the KB. |
| REQ-ENG-155 | Per investigation, store hypotheses, evidence considered and reasoning chain as a record | R,T | partial | P1 | events.jsonl stores the result, evidence and ruled out. Hypotheses and reasoning are not stored as a record (see 050). |
| REQ-ENG-156 | Add each finished investigation's findings to the live model | T | missing | P2 | Depends on 147. Incident notes in kb/incidents are written by hand. |
| REQ-ENG-157 | Ingest code and change history from configured source repositories | R,T | missing | P1 | No repository connector and no index. Needs a GitHub integration. |
| REQ-ENG-158 | Read-only access to every observability source by default | R,T | have | - | Helpers are GET only (bin/cinipal-logs, bin/cinipal-metrics), KB mounted :ro, Bash deny rules in bin/cinipal-agent. True for the two sources that exist. |
| REQ-ENG-159 | Bring-your-own model option | T | missing | P3 | Only Claude through a subscription token (bin/cinipal-agent). Needs a model adapter interface. |
| REQ-ENG-160 | Customer picks inference: managed, private gateway, or own cloud account | T | missing | P2 | One managed path only. Depends on 159 and 161. |
| REQ-ENG-161 | LLM calls under zero-data-retention agreements with providers | T | missing | P1 | Contract item, not code. The path is a Claude subscription token, not a ZDR API agreement. Needs a legal and procurement check. |
| REQ-ENG-162 | No customer data used to train models that serve other customers | R,T | partial | P1 | Nothing in the repo trains a model. Provider terms are not recorded in the repo. Needs written provider terms. |
| REQ-ENG-163 | Model post-trained on one customer's data served only to that customer | T | missing | P3 | No training. Depends on 159. |
| REQ-ENG-164 | Route each investigation step to a model chosen for quality, latency, cost | R,T | missing | P2 | One model per turn (AGENT_MODEL, connector/app/agent.py). No per-step routing. |
| REQ-ENG-165 | Route each subtask to the strongest available model for it | T | missing | P2 | Depends on 055 and 164. |
| REQ-ENG-166 | Re-match tasks to models at new releases; run evals before adoption | R,T | partial | P2 | The model is a setting (AGENT_MODEL). No eval gate before a switch (see 180). |
| REQ-ENG-167 | Publish list prices per million tokens for each tier | R | n/a | - | Vendor's public price list. Cinipal's own prices are a product decision, not an engine feature. |
| REQ-ENG-168 | Bill each run by the tokens it uses and show its cost on the run | R | missing | P1 | The claude result line has total_cost_usd and usage. bin/cinipal-agent keeps only structured_output. Pass usage into cinipal_result and store it. |
| REQ-ENG-169 | Billing unit: one dollar of usage at published token rates | R | n/a | - | Vendor billing unit (Resolve Unit). Only relevant if Cinipal adopts a unit. |
| REQ-ENG-170 | Train own model SRE-1 as a 27-billion-parameter dense open-weights model with RL | R | n/a | - | Vendor-specific model. Cinipal has no training plan. Out of scope for this build. |
| REQ-ENG-171 | Base the own model on released open weights (Qwen3.8-27B) | R | n/a | - | Vendor-specific model choice. Out of scope. |
| REQ-ENG-172 | Grade training outputs with a random judge from a 13-judge ensemble | R | missing | P3 | No training pipeline. Revisit only if Cinipal trains a model. |
| REQ-ENG-173 | Correct the model only at the steps where it made a mistake | R | missing | P3 | No training pipeline. |
| REQ-ENG-174 | Pin each training tool's data to the time before the alert fired | R | missing | P3 | No training pipeline. Note that the replay fixtures in agent/fixtures are not time-pinned. |
| REQ-ENG-175 | Build an answer key per training incident from raw evidence, multi-agent | R | partial | P2 | e2e/lib/scenarios.py holds hand-written answer keys for 7 kinds. Not built from raw evidence. |
| REQ-ENG-176 | Randomise tools and budgets during training | R | missing | P3 | No training pipeline. |
| REQ-ENG-177 | Run several investigations per case, merge them, report pass rate and cost | R | missing | P2 | One run per e2e fault. Depends on 186 and 168. |
| REQ-ENG-178 | Accuracy rises with added inference compute through ensembles | R | missing | P3 | One run per alert, no ensemble. |
| REQ-ENG-179 | On a model-selection decision, evaluate the candidate on live production cases | R,T | missing | P2 | No live-case evaluation. Depends on 166 and the eval harness. |
| REQ-ENG-180 | Run an eval set against every agent change before it ships | R,T | partial | P1 | make test, make lint and the e2e gate run before demo-ready (Makefile, e2e/mk). These are replay and oracle checks, not a scored eval set. |
| REQ-ENG-181 | Reject agent change that regresses quality, costs more, or is slower | R | missing | P1 | No quality metrics or thresholds. Depends on 186 and 168. |
| REQ-ENG-182 | Turn a customer-reported bad investigation into an eval case after a quality check | R | missing | P2 | No feedback (113). Add a case from a thumbs-down. |
| REQ-ENG-183 | Score investigations against a verified root cause from a human incident record | R,T | partial | P1 | e2e/lib/scenarios.py scores injected faults against the known kind and fix. Not built from human incident records. |
| REQ-ENG-184 | Human grader scores output without seeing the system's answer | T | missing | P2 | No human grading flow. |
| REQ-ENG-185 | Recalibrate the scorer against engineers' judgements every three to four months | R | missing | P3 | No scorer to calibrate. |
| REQ-ENG-186 | Report pass rate over repeated runs with a 95 percent confidence interval | R | missing | P1 | Each e2e test runs once. Add repeated runs and a confidence interval to the harness. |
| REQ-ENG-187 | Score root cause in tiers from exact to misleading; no credit for confident wrong | T | missing | P2 | The oracle is binary (e2e/lib/scenarios.py). |
| REQ-ENG-188 | Full credit only when the answer is both correct and highly confident | T | missing | P2 | Depends on 187 and 082. |
| REQ-ENG-189 | Define accuracy as output that produces the steps to remediate | T | partial | P2 | The oracle checks the fix action and component (scenarios.py). It does not grade remediation steps. |
| REQ-ENG-190 | Pairwise blind quality judging, five votes, majority, Elo centred at 1500 | T | missing | P3 | No pairwise judging. |
| REQ-ENG-191 | Measure latency from alert to correct root cause as an eval dimension | R,T | partial | P2 | Event timestamps exist (events.jsonl), and ask_answered records seconds. Not measured in evals. |
| REQ-ENG-192 | Treat "able to say it does not know" as a pass when evidence is missing | R | partial | P2 | Prompt says to choose none and not to guess (prompt-investigate.md steps 6 and rules). No test checks it. |
| REQ-ENG-193 | Evaluate calibration: stated confidence against observed correctness | R | missing | P2 | Confidence is recorded (schema) but never checked against outcomes. |
| REQ-ENG-194 | Run a new model through the eval set within about a day of release | R | missing | P2 | Depends on 180 and 186. |
| REQ-ENG-195 | Return a first insight within a couple of minutes of an alert | R | partial | P2 | The ack is posted at once (flow.py run_incident). The first insight is the root cause after the whole investigate turn (300 s limit, agent.py TIMEOUT). No interim insight. |
| REQ-ENG-196 | Return a root-cause answer within a few minutes for a typical investigation | R | partial | P2 | Investigate timeout is 300 s, with no latency measurement or target. |
| REQ-ENG-197 | First-pass answer to an agent-to-agent MCP call in about 30 s to 2 min | T | missing | P2 | No MCP surface. Needs a fast-path turn. |
| REQ-ENG-198 | MCP client checks status and fetches the report by session id | T | missing | P1 | No API. Events are served by channel only (GET :8070/events?channel=). |
| REQ-ENG-199 | Set each action to run, ask first or never run, for the whole organisation | T | partial | P0 | All six fixes need Approve (flow.py execute), but there is no per-action policy setting. Add an action-policy table. |
| REQ-ENG-200 | Write-capable actions for new tools start in a needs-approval state | R | have | - | Every fix starts pending and runs only after a click, so a new FIX_ACTIONS entry inherits this. Keep it as a test. |
| REQ-ENG-201 | Approved action only when the approver can run investigations and use the connection | T | missing | P1 | No role or connection check on the approver. Depends on roles (E12). |
| REQ-ENG-202 | Worker visible only to private channel members in hosted deployments | T | missing | P3 | Single tenant, Slack channel membership. No hosted visibility rule. |
| REQ-ENG-203 | Match users to chat members by email when checking Worker visibility | T | missing | P3 | No user directory and no email matching. |
| REQ-ENG-204 | Worker channel instructions cannot override guardrails or evidence rules | T | partial | P2 | Prompts are built into the image (agent/prompt-*.md). No channel instructions exist yet. Keep them layered under the rules when added. |
| REQ-ENG-205 | Admin usage cap per Worker mode, daily and cycle; block at the limit | T | missing | P1 | No caps. Depends on E9 metering. |
| REQ-ENG-206 | Check org-wide and member limits before each investigation | T | missing | P1 | Depends on 205 and user identity. |
| REQ-ENG-207 | Worker keeps answering from existing investigations while at its limit | T | missing | P2 | No limits. Ask already reads existing sessions (flow.py answer_question). |
| REQ-ENG-208 | Warn the channel when a Worker is approaching its limit | T | missing | P2 | Depends on 205. |
| REQ-ENG-209 | Exclude a member's personal limit from auto and Worker-triggered investigations | T | missing | P2 | No personal limits. |
| REQ-ENG-210 | Allow a limit below current usage; block until raised or cycle resets | T | missing | P1 | Depends on 205. |
| REQ-ENG-211 | A 0 limit blocks all covered usage; Unlimited removes the limit | T | missing | P1 | Depends on 205. |
| REQ-ENG-212 | Usage alert email at each threshold, at most once per window | T | missing | P2 | No email. Depends on 205. |
| REQ-ENG-213 | Slack or Teams report with citations linked to sources and a web app link | T | partial | P1 | Slack report has evidence and one Grafana dashboard link (messages.py). No per-citation links and no web app link. |
| REQ-ENG-214 | Teams report without feedback or memory card unless enabled for Teams | T | missing | P2 | No Teams integration. |
| REQ-ENG-215 | Incident-channel replies limited to mentions when proactive posting is off | R | missing | P2 | No proactive-posting switch. The bot posts ack, status, root cause and fix unconditionally. |
| REQ-ENG-216 | Honour "stop posting updates" in an incident channel for that incident only | R | missing | P2 | No stop-updates control. |
| REQ-ENG-217 | "Mute updates for everyone" silences proactive posts and still answers mentions | R | missing | P2 | No channel mute setting. Depends on 215. |
| REQ-ENG-218 | Send each Primary On-call decision to the alert thread with outcome, page, reason, buttons | R | missing | P1 | No paging or on-call concept. Depends on 012. |
| REQ-ENG-219 | Daily digest of closed and escalated pages to on-call at 09:00 Pacific | R | missing | P2 | No pages and no digest. Depends on 218. |
| REQ-ENG-220 | Export investigations with their decision as CSV | R | missing | P2 | No export. events.jsonl is the data source; an export endpoint is missing. |
