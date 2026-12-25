# Tracker

Status of the [implementation plan](PLAN.md). The board between the GENERATED markers is rebuilt from the
ticket files by `make plan`; do not edit it by hand. Everything else in this file is written by hand.

## Needs your attention

Decisions only the owner can make. Full options and reasons: [DECISIONS.md](DECISIONS.md). To decide: move the
row to "Decided" with the date and the choice (accepting the recommendation is fine: write "as recommended"),
then run `make plan`. Tickets that wait on an open decision are not listed as ready to start.

| # | Decision | Recommended | Waits |
|---|---|---|---|

## Decided

| # | Decision | Date |
|---|---|---|
| D0 | **No enterprise features.** Self-hosted, one company. 53 P1 requirements excluded, 10 tickets dropped, M19 not built; see PLAN.md §1 and scope.csv. | 2026-12-15 |
| D1 | **Tenancy**: self-hosted single tenant; no SaaS multi-tenancy (follows D0). `org_id` stays on rows, it costs nothing. | 2026-12-15 |
| D10 | **Roles**: two roles, Admin and Member (follows D0: no Read-only or Setup-only roles). Role read at call time. | 2026-12-15 |
| D3 | **Front end and control-plane home**: one `control/` FastAPI service serving the React + Vite app on 127.0.0.1:3100? **As recommended:** Yes, one service (owner delegated all decisions to the build agent) | 2026-12-15 |
| D4 | **Job execution**: Postgres queue or Temporal? **As recommended:** Postgres queue via **DBOS Python** (MIT, see D25); covers durable steps (`M01-02`), background tasks (`M01-04`), and schedules (`M15-05`) on the same Postgres. Parallel tests get their own lane. | 2026-12-25 |
| D7 | **Service layout**: one new `control/` service; credentials injected in-process (no separate gateway, D0); MCP client owned by M02/M09? **As recommended:** As stated (owner delegated all decisions to the build agent) | 2026-12-15 |
| D9 | **Who may act**: approve, stop, follow up, share; what unlinked Slack users may do **As recommended:** Spec as written: requester may approve if rules pass; unknown Slack users refused; unconfirmed may ask, not approve (owner delegated all decisions to the build agent) | 2026-12-15 |
| D11 | **Retention and audit content** **As recommended:** Raw evidence 24 h after close; audit and action history 30 days; audit stores references and hashes; history Admin-only (owner delegated all decisions to the build agent) | 2026-12-15 |
| D12 | **API conventions**: base paths, errors, pagination, owner of the Knowledge Files API **As recommended:** `/api/v1`; 400/404/409 rules; cursor pages of 1–1000; M11 owns the Knowledge Files routes (owner delegated all decisions to the build agent) | 2026-12-15 |
| D13 | **Naming**: product names from the spec in UI, API, files **As recommended:** UI says Cinipal, `@Cinipal /rca`, `CINIPAL.md`; API keeps spec field names for parity (owner delegated all decisions to the build agent) | 2026-12-15 |
| D15 | **Incident close signal and feedback capture** **As recommended:** Closed on Resolve click, judge resolve or archive; feedback by buttons first, one vote per person (owner delegated all decisions to the build agent) | 2026-12-15 |
| D16 | **Caps and budgets**: owner and behaviour at a cap **As recommended:** M02 owns the counter, M12 adds cost and member limits; running work never stopped; judge cap unchanged (owner delegated all decisions to the build agent) | 2026-12-15 |
| D18 | **Fail-safe defaults**: empty allow lists; retry after an unknown write outcome **As recommended:** Empty list = deny (explicit allow-all flag); unknown write is never retried (owner delegated all decisions to the build agent) | 2026-12-15 |
| D19 | **Credentials**: secret store, key-encryption key source, GitHub auth model **As recommended:** M02 encrypted store with one versioned DEK per org (`org_keys`, shared by M02-02 and M17-01, see D25), KEK from `CINIPAL_KEK_FILE` (`~/.config/cinipal/kek`, mode 600) with a KMS adapter later; tokens stay in `.env`; GitHub fine-grained token per connection, write token 8 h. Owner signed off on 2026-12-25. | 2026-12-25 |
| D20 | **Repeat alerts**: skip, verify or re-run **As recommended:** Skip a repeat within 30 min when the runbook fix still applies; a second `/rca` returns the running investigation (owner delegated all decisions to the build agent) | 2026-12-15 |
| D21 | **Legacy demo state at cut-over** (`events.jsonl`, drafts) **As recommended:** Import once with redaction, verify counts, move the raw file out of the app's data folder (owner delegated all decisions to the build agent) | 2026-12-15 |
| D22 | **Demo and test seed data** without touching locked `e2e/` **As recommended:** Seed from env and an unlocked config; demo writes only in the demo or test profile (owner delegated all decisions to the build agent) | 2026-12-15 |
| D24 | **Codex model**: always `gpt-6-luna` (Luna). Pinned in Cinipal's Codex backend (M13-08) and enforced by the repo hook. | 2026-12-15 |
| D23 | **Codex is verification-only**: `AGENT_BACKEND=codex` (ChatGPT subscription) may run `make preflight`, `make e2e-agent` and one single-incident run, never a benchmark or eval suite. Enforced by the repo hook `.claude/hooks/no_codex_benchmark.py` and by M13-08 in code. | 2026-12-15 |
| D2 | **Model access**: agent turns run on the **Cursor CLI** (`AGENT_BACKEND=cursor`, `CURSOR_API_KEY`), models composer and grok; Claude Code stays as a second backend for later. Cost shown as tokens and turns. Benchmarks: hard subset of 20–30 scenarios, run rarely. | 2026-12-15 |
| D5 | **Locked tests**: may change when a ticket needs it; `make lock` and a log line. First renewal: the Nucipal→Cinipal rename. | 2026-12-15 |
| D6 | **Commits**: the build agent commits one ticket per commit on `main` of the `cinipal` repo after tests pass. | 2026-12-15 |
| D8 | **Slack scopes**: the full set for all P0/P1 tickets is in `slack/cinipal.manifest.yaml` from the start (one install, no reinstall later). | 2026-12-15 |
| D17 | **Eval gate**: no human review for now; evals run on the hard subset, results committed. | 2026-12-15 |
| D14 | **Scope of settings**: org level and task level only; no teams (follows D0). | 2026-12-15 |
| D25 | **Build-vs-buy libraries and encryption key model**: DBOS Python (MIT) on Postgres for durable steps/tasks/schedules (`M01-02`, `M01-04`, `M15-05`); official Python MCP SDK everywhere (`M02-05`, `M02-12`, `M02-14`, `M09-08`, `M11-11`); Microsoft Presidio for PII (`M06-02`); official vendor SDKs (`boto3`, `kubernetes`, `datadog-api-client`, `elasticsearch`, `PyGithub`), Prism/WireMock (`M09-15`), typed/upstream query parsers (`M02-07`); Authlib for `M04-01` (`M04-04` left as-is); Promptfoo custom provider for eval matrix (`M13-03`, `M13-04`); maintained envelope-encryption primitives with one versioned DEK per org (`org_keys`) shared by `M02-02` and `M17-01`. | 2026-12-25 |

<!-- BEGIN GENERATED: do not edit, run `make plan` -->

## Board

**167 live tickets in 18 epics** (10 dropped). Requirements done: 28 of 632. todo: 156 · in-progress: 0 · review: 0 · blocked: 0 · needs-attention: 0 · done: 11 · dropped: 10

| Epic | Title | Phase | Status | Tickets | todo | in progress | review | blocked | attention | done |
|---|---|---|---|---|---|---|---|---|---|---|
| [M01](tickets/M01-state-store/EPIC.md) | State store and durable runs | 1 | todo | 6 | 5 | 0 | 0 | 0 | 0 | 1 |
| [M02](tickets/M02-tool-layer/EPIC.md) | Tool layer and connector framework | 1 | todo | 15 | 10 | 0 | 0 | 0 | 0 | 4 |
| [M03](tickets/M03-policy-engine/EPIC.md) | Policy engine and approval lifecycle | 1 | todo | 15 | 15 | 0 | 0 | 0 | 0 | 0 |
| [M04](tickets/M04-web-app/EPIC.md) | Web app shell, sign-in, roles | 1 | todo | 15 | 14 | 0 | 0 | 0 | 0 | 0 |
| [M05](tickets/M05-alert-ingestion/EPIC.md) | Alert ingestion and triggers | 1 | todo | 5 | 5 | 0 | 0 | 0 | 0 | 0 |
| [M06](tickets/M06-audit-redaction/EPIC.md) | Audit log and redaction before storage | 1 | todo | 9 | 9 | 0 | 0 | 0 | 0 | 0 |
| [M07](tickets/M07-investigation-core/EPIC.md) | Investigation core v2 | 2 | todo | 10 | 10 | 0 | 0 | 0 | 0 | 0 |
| [M08](tickets/M08-triage-on-call/EPIC.md) | Triage and primary on-call | 2 | todo | 12 | 12 | 0 | 0 | 0 | 0 | 0 |
| [M09](tickets/M09-core-integrations/EPIC.md) | Core integrations | 2 | todo | 15 | 14 | 0 | 0 | 0 | 0 | 0 |
| [M10](tickets/M10-knowledge/EPIC.md) | Knowledge v2 | 2 | todo | 17 | 14 | 0 | 0 | 0 | 0 | 3 |
| [M11](tickets/M11-surfaces/EPIC.md) | Surfaces: REST, SSE, MCP, Slack v2 | 2 | todo | 14 | 13 | 0 | 0 | 0 | 0 | 1 |
| [M12](tickets/M12-metering-analytics/EPIC.md) | Metering, limits and analytics v1 | 2 | todo | 14 | 14 | 0 | 0 | 0 | 0 | 0 |
| [M13](tickets/M13-evals-models/EPIC.md) | Evals and models | 2 | todo | 8 | 7 | 0 | 0 | 0 | 0 | 0 |
| [M14](tickets/M14-world-model/EPIC.md) | World model | 3 | todo | 2 | 2 | 0 | 0 | 0 | 0 | 0 |
| [M15](tickets/M15-workers-tasks/EPIC.md) | Workers, tasks, issues | 3 | todo | 5 | 4 | 0 | 0 | 0 | 0 | 0 |
| [M17](tickets/M17-gateway-hardening/EPIC.md) | Deployment hardening | 3 | todo | 12 | 7 | 0 | 0 | 0 | 0 | 2 |
| [M18](tickets/M18-more-surfaces/EPIC.md) | More surfaces and sources | 3 | todo | 1 | 1 | 0 | 0 | 0 | 0 | 0 |
| [M19](tickets/M19-enterprise-identity/EPIC.md) | Enterprise identity | 4 | dropped | 2 | 0 | 0 | 0 | 0 | 0 | 0 |

### Blocked or waiting for you

- none

### Open decisions and the tickets waiting on them (0 decisions)

See "Needs your attention" above and [DECISIONS.md](DECISIONS.md).

- none

### Ready to start (19: todo, every dependency done)

- [M01-02](tickets/M01-state-store/M01-02-durable-workflow-steps.md) P0 Durable investigation workflow and step records
- [M02-04](tickets/M02-tool-layer/M02-04-credential-injection.md) P0 Credential injection and write-credential isolation
- [M03-01](tickets/M03-policy-engine/M03-01-tool-registry.md) P0 Tool registry and read/write classification
- [M04-01](tickets/M04-web-app/M04-01-web-shell-browser-sign-in.md) P0 Web app shell and browser sign-in (OIDC PKCE, secure cookies, CSRF)
- [M06-01](tickets/M06-audit-redaction/M06-01-audit-event-model.md) P0 Audit event model and append-only store
- [M09-01](tickets/M09-core-integrations/M09-01-connection-registry.md) P0 Connection registry, secrets and environment scoping
- [M13-08](tickets/M13-evals-models/M13-08-codex-verify-backend.md) P0 Agent backend layer and Codex backend for verification only (enforced)
- [M07-01](tickets/M07-investigation-core/M07-01-hypothesis-ledger.md) P1 Hypothesis ledger: candidates, status, ruled-out evidence
- [M09-15](tickets/M09-core-integrations/M09-15-vendor-api-mocks.md) P1 Vendor API mocks built from official API specs
- [M10-06](tickets/M10-knowledge/M10-06-skill-store-format-validation.md) P1 Skill store, SKILL.md format and validation
- [M10-13](tickets/M10-knowledge/M10-13-feedback-capture-thumbs.md) P1 Thumbs feedback capture on investigations
- [M10-15](tickets/M10-knowledge/M10-15-setup-checklist-connection-health.md) P1 Setup checklist gate and per-integration connection health
- [M11-05](tickets/M11-surfaces/M11-05-slack-app-connection.md) P1 Slack app: fixed scopes, channels:join default and connected-state health
- [M12-03](tickets/M12-metering-analytics/M12-03-usage-ledger-cost.md) P1 Usage ledger and per-turn token and cost capture
- [M15-02](tickets/M15-workers-tasks/M15-02-owner-and-admin-checks.md) P1 Session owner and admin checks
- [M15-03](tickets/M15-workers-tasks/M15-03-posting-controls.md) P1 Incident posting controls - proactive switch, pinned summary, mentions always answered
- [M17-04](tickets/M17-gateway-hardening/M17-04-container-hardening.md) P1 Container hardening - non-root, no escalation, dropped capabilities
- [M17-11](tickets/M17-gateway-hardening/M17-11-prompt-injection-defenses.md) P1 Prompt-injection defenses
- [M18-01](tickets/M18-more-surfaces/M18-01-elasticsearch-connection-keys.md) P1 Elasticsearch Cloud connection keys (read-only, user key)

### M01 State store and durable runs

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M01-01](tickets/M01-state-store/M01-01-postgres-state-store.md) | Postgres state store with org-scoped schema and step ledger | P0 | M | done | — | 3 |
| [M01-02](tickets/M01-state-store/M01-02-durable-workflow-steps.md) | Durable investigation workflow and step records | P0 | M | todo | M01-01 | 2 |
| [M01-03](tickets/M01-state-store/M01-03-per-call-retry-timeout.md) | Per-call retry and timeout for model and tool calls | P0 | S | todo | M01-02 | 1 |
| [M01-04](tickets/M01-state-store/M01-04-durable-background-tasks.md) | Durable background tasks across restarts | P0 | M | todo | M01-01, M01-02, M01-06 | 1 |
| [M01-05](tickets/M01-state-store/M01-05-audit-events-split-history.md) | Audit events with event and proposal ids, split from history | P1 | M | todo | M01-01, M06-01 | 4 |
| [M01-06](tickets/M01-state-store/M01-06-redacted-legacy-state-import.md) | Redacted legacy state import | P0 | S | todo | M01-01, M06-01, M06-02 | 0 |

### M02 Tool layer and connector framework

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M02-01](tickets/M02-tool-layer/M02-01-tool-registry-permissions.md) | Tool registry and permission model | P0 | M | done | M01-01 | 4 |
| [M02-02](tickets/M02-tool-layer/M02-02-secret-store.md) | Encrypted secret store | P0 | M | done | M01-01 | 3 |
| [M02-03](tickets/M02-tool-layer/M02-03-connection-model-verify.md) | Connection model, save-verify-rollback and health status | P0 | M | done | M02-01, M02-02, M01-01 | 4 |
| [M02-04](tickets/M02-tool-layer/M02-04-credential-injection.md) | Credential injection and write-credential isolation | P0 | M | todo | M02-02, M02-03 | 3 |
| [M02-05](tickets/M02-tool-layer/M02-05-tool-server-boundary.md) | Tool server boundary and evidence ledger | P0 | M | todo | M01-01, M02-01, M02-04, M06-02, M17-07 | 1 |
| [M02-06](tickets/M02-tool-layer/M02-06-execution-gate.md) | Execution gate - permission re-check at approval and before run | P0 | M | todo | M02-01, M02-03, M02-05, M03-03, M03-05 | 4 |
| [M02-07](tickets/M02-tool-layer/M02-07-query-guardrails.md) | Query guardrails and redaction refusal | P1 | S | todo | M02-05 | 2 |
| [M02-08](tickets/M02-tool-layer/M02-08-permission-resolution.md) | Permission resolution - task and org levels | P1 | M | todo | M02-01, M02-06 | 2 |
| [M02-09](tickets/M02-tool-layer/M02-09-connection-access.md) | Connection scope text and approver check | P1 | M | todo | M02-03, M02-06 | 2 |
| [M02-10](tickets/M02-tool-layer/M02-10-health-and-test-query.md) | Health check and test query | P1 | S | todo | M02-03, M02-05 | 2 |
| [M02-11](tickets/M02-tool-layer/M02-11-investigation-budgets.md) | Investigation budgets and usage limits | P1 | M | done | M01-01 | 2 |
| [M02-12](tickets/M02-tool-layer/M02-12-mcp-client-discovery.md) | MCP client - connect, discovery and health | P1 | M | todo | M02-01, M02-05 | 3 |
| [M02-13](tickets/M02-tool-layer/M02-13-mcp-tool-classification.md) | MCP tool classification and approval default | P1 | S | todo | M02-01, M02-12 | 3 |
| [M02-14](tickets/M02-tool-layer/M02-14-mcp-timeouts-auth.md) | MCP timeouts and authentication methods | P1 | M | todo | M02-04, M02-12 | 4 |
| [M02-15](tickets/M02-tool-layer/M02-15-service-account-keys.md) | Service-account API keys | P1 | S | dropped | M01-01 | 0 |

### M03 Policy engine and approval lifecycle

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M03-01](tickets/M03-policy-engine/M03-01-tool-registry.md) | Tool registry and read/write classification | P0 | M | todo | M02-01 | 5 |
| [M03-02](tickets/M03-policy-engine/M03-02-policy-table.md) | Policy table and effective permission | P0 | M | todo | M03-01 | 11 |
| [M03-03](tickets/M03-policy-engine/M03-03-enforce-permissions.md) | Enforce permissions in code before request, approval and run | P0 | M | todo | M03-01, M03-02, M02-03, M04-02, M04-06 | 12 |
| [M03-04](tickets/M03-policy-engine/M03-04-connection-write-access.md) | Connection write access and write credential isolation | P0 | M | todo | M02-02, M02-03, M03-02 | 5 |
| [M03-05](tickets/M03-policy-engine/M03-05-approval-request-record.md) | Durable approval request record | P0 | M | todo | M01-01, M03-01 | 4 |
| [M03-06](tickets/M03-policy-engine/M03-06-approval-surfaces.md) | Approval surfaces: Slack card, web app, Teams hook | P0 | M | todo | M03-05, M04-01 | 4 |
| [M03-07](tickets/M03-policy-engine/M03-07-expiry-and-states.md) | Approval expiry and action states | P0 | M | todo | M03-05 | 9 |
| [M03-08](tickets/M03-policy-engine/M03-08-execution-outcomes.md) | Execution outcomes and retry rules | P0 | M | todo | M01-02, M02-06, M03-03, M03-04, M03-06, M03-07, M04-07, M05-01 | 6 |
| [M03-09](tickets/M03-policy-engine/M03-09-action-history-records.md) | Action history records | P0 | M | todo | M01-01, M03-08, M06-01 | 6 |
| [M03-10](tickets/M03-policy-engine/M03-10-admin-permission-controls.md) | Admin permission controls | P0 | M | todo | M03-01, M03-02, M03-03, M04-01 | 5 |
| [M03-11](tickets/M03-policy-engine/M03-11-approver-rules.md) | Approver rules | P1 | M | todo | M03-03, M04-02, M04-06 | 9 |
| [M03-12](tickets/M03-policy-engine/M03-12-requester-identity.md) | Requester identity | P1 | S | todo | M03-09, M04-02, M04-03, M04-06 | 2 |
| [M03-13](tickets/M03-policy-engine/M03-13-audit-retention-admin-visibility.md) | Audit retention, admin visibility and integration events | P1 | S | todo | M03-09, M04-02, M06-07, M02-03 | 3 |
| [M03-14](tickets/M03-policy-engine/M03-14-action-history-view.md) | Action history query API and actions view | P1 | M | todo | M03-09, M04-01, M04-02 | 4 |
| [M03-15](tickets/M03-policy-engine/M03-15-github-write-identity.md) | GitHub write identity | P1 | M | todo | M03-04, M04-01, M04-02 | 4 |

### M04 Web app shell, sign-in, roles

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M04-01](tickets/M04-web-app/M04-01-web-shell-browser-sign-in.md) | Web app shell and browser sign-in (OIDC PKCE, secure cookies, CSRF) | P0 | M | todo | M01-01 | 3 |
| [M04-02](tickets/M04-web-app/M04-02-users-org-roles-local-sign-in.md) | Organizations, users, roles and local sign-in | P1 | M | todo | M01-01, M04-01 | 2 |
| [M04-03](tickets/M04-web-app/M04-03-api-keys-bearer-auth.md) | API keys and Bearer authentication | P0 | M | todo | M01-01, M04-02 | 6 |
| [M04-04](tickets/M04-web-app/M04-04-sessions-scope-rate-limit-mcp-oauth.md) | Sessions API scoping, token rate limit and MCP OAuth entry | P1 | M | todo | M04-01, M04-03 | 5 |
| [M04-05](tickets/M04-web-app/M04-05-connection-access-model.md) | Connection access model (Open or Restricted) | P1 | M | dropped | M02-09, M04-02 | 0 |
| [M04-06](tickets/M04-web-app/M04-06-slack-actor-identity-checks.md) | Slack actor identity and inbound checks | P1 | M | todo | M01-01, M04-02 | 2 |
| [M04-07](tickets/M04-web-app/M04-07-approval-authority.md) | Approval authority (who may approve, and with which rights) | P1 | S | todo | M03-03, M04-02, M04-06 | 2 |
| [M04-08](tickets/M04-web-app/M04-08-team-knowledge-roles.md) | Knowledge roles and org-wide sources | P1 | M | todo | M04-02, M02-03 | 2 |
| [M04-09](tickets/M04-web-app/M04-09-knowledge-endpoint-gating-retention.md) | Knowledge endpoint gating and retention statement | P1 | M | todo | M04-08, M06-02, M01-02 | 5 |
| [M04-10](tickets/M04-web-app/M04-10-investigations-list-visibility.md) | Investigations list, tabs and visibility | P1 | M | todo | M01-01, M04-02 | 3 |
| [M04-11](tickets/M04-web-app/M04-11-investigation-run-view.md) | Investigation run view (theories, evidence trail, report with citations) | P1 | M | todo | M04-10, M02-05 | 2 |
| [M04-12](tickets/M04-web-app/M04-12-investigation-start-paths.md) | Investigation start paths (composer and Deep Investigation) | P1 | S | todo | M04-11, M07-09 | 2 |
| [M04-13](tickets/M04-web-app/M04-13-actions-page.md) | Actions page (Policies and Activity tabs, admin only) | P1 | M | todo | M03-10, M03-14, M06-02, M04-02 | 2 |
| [M04-14](tickets/M04-web-app/M04-14-settings-and-usage-view.md) | Settings shell and personal usage view | P1 | S | todo | M02-03, M04-02, M04-03 | 2 |
| [M04-15](tickets/M04-web-app/M04-15-admin-integration-setup.md) | Admin integration setup UI | P1 | M | todo | M04-14, M02-10, M09-02 | 0 |

### M05 Alert ingestion and triggers

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M05-01](tickets/M05-alert-ingestion/M05-01-generic-alert-webhook.md) | Generic alert webhook with bearer or token auth and a normalising template | P0 | M | todo | M01-02, M04-06, M02-03, M02-05, M17-07 | 4 |
| [M05-02](tickets/M05-alert-ingestion/M05-02-webhook-setup-tokens-health.md) | Webhook setup: token shown once, health check, auto-join webhook | P1 | M | todo | M05-01 | 3 |
| [M05-03](tickets/M05-alert-ingestion/M05-03-alert-filters-channel-match.md) | Alert filters, wildcard channel match and on-demand investigation | P1 | M | todo | M05-01, M05-02 | 3 |
| [M05-04](tickets/M05-alert-ingestion/M05-04-triage-verdicts-reuse.md) | Triage thread, verdicts and reuse of earlier findings | P1 | M | todo | M05-03 | 3 |
| [M05-05](tickets/M05-alert-ingestion/M05-05-additional-alert-sources.md) | Additional alert sources: Sentry, pulled alerts, CloudWatch | P1 | M | todo | M05-01, M01-02, M02-03, M09-02, M09-06, M09-12 | 3 |

### M06 Audit log and redaction before storage

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M06-01](tickets/M06-audit-redaction/M06-01-audit-event-model.md) | Audit event model and append-only store | P0 | M | todo | — | 2 |
| [M06-02](tickets/M06-audit-redaction/M06-02-redaction-and-storage-allowlist.md) | Redaction and storage allow-list before write | P0 | M | todo | M06-01 | 5 |
| [M06-03](tickets/M06-audit-redaction/M06-03-action-lifecycle-events.md) | Action lifecycle and permission-change events | P0 | M | todo | M06-01, M03-08, M03-10 | 2 |
| [M06-04](tickets/M06-audit-redaction/M06-04-reasoning-and-evidence-trail.md) | Reasoning and evidence trail per Worker action | P0 | M | todo | M06-01, M06-02, M02-05 | 2 |
| [M06-05](tickets/M06-audit-redaction/M06-05-outbound-call-audit.md) | Outbound integration call audit | P1 | S | todo | M06-01, M06-02 | 1 |
| [M06-06](tickets/M06-audit-redaction/M06-06-identity-and-config-events.md) | Sign-in, role and API events | P1 | S | todo | M06-01, M06-02, M04-04 | 1 |
| [M06-07](tickets/M06-audit-redaction/M06-07-retention-30-days.md) | 30-day retention of audit events | P1 | S | todo | M06-01 | 1 |
| [M06-08](tickets/M06-audit-redaction/M06-08-audit-query-api.md) | Audit query API (filters, window, paging) | P1 | M | todo | M06-01, M06-03 | 6 |
| [M06-09](tickets/M06-audit-redaction/M06-09-admin-gate-and-rate-limit.md) | Admin-only access for audit reads | P1 | S | todo | M06-08, M04-04 | 1 |

### M07 Investigation core v2

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M07-01](tickets/M07-investigation-core/M07-01-hypothesis-ledger.md) | Hypothesis ledger: candidates, status, ruled-out evidence | P1 | M | todo | M01-01 | 3 |
| [M07-02](tickets/M07-investigation-core/M07-02-parallel-tests-roles.md) | Parallel hypothesis tests and investigator roles | P1 | M | todo | M07-01, M02-05 | 2 |
| [M07-03](tickets/M07-investigation-core/M07-03-verifier-gate.md) | Verifier gate: check, discard, reproduce | P1 | M | todo | M04-09, M06-02, M07-01, M07-02 | 3 |
| [M07-04](tickets/M07-investigation-core/M07-04-causal-chain.md) | Causal chain and originating failure | P1 | M | todo | M07-01 | 3 |
| [M07-05](tickets/M07-investigation-core/M07-05-citations-evidence-trail.md) | Typed citations and queryable evidence trail | P1 | M | todo | M02-05, M07-01 | 5 |
| [M07-06](tickets/M07-investigation-core/M07-06-report-sections-confidence.md) | Report sections, confidence and low-confidence flag | P1 | M | todo | M07-03, M07-04, M07-05 | 5 |
| [M07-07](tickets/M07-investigation-core/M07-07-revisions-milestones.md) | Report revisions and milestones | P1 | M | todo | M01-01, M07-06 | 6 |
| [M07-08](tickets/M07-investigation-core/M07-08-record-list-decision.md) | Investigation list and escalation decision record | P1 | S | todo | M07-07 | 2 |
| [M07-09](tickets/M07-investigation-core/M07-09-follow-up-stop.md) | Follow-up on a thread and stop with findings | P1 | M | todo | M07-02, M01-04 | 2 |
| [M07-10](tickets/M07-investigation-core/M07-10-feedback.md) | Feedback on each investigation and report | P1 | S | todo | M01-01, M07-06 | 3 |

### M08 Triage and primary on-call

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M08-01](tickets/M08-triage-on-call/M08-01-write-access-guardrails.md) | Read-only default, write access and action guardrails | P1 | M | todo | M03-03, M03-04, M01-01 | 5 |
| [M08-02](tickets/M08-triage-on-call/M08-02-alert-filters.md) | Alert filters and Review and apply | P1 | M | todo | M08-01, M05-03 | 6 |
| [M08-03](tickets/M08-triage-on-call/M08-03-channel-intake.md) | Alert channel intake: auto-join webhook and wildcard rules | P1 | M | todo | M08-02, M05-03 | 7 |
| [M08-04](tickets/M08-triage-on-call/M08-04-depth-modes.md) | Depth modes per filter level | P1 | M | todo | M08-02 | 7 |
| [M08-05](tickets/M08-triage-on-call/M08-05-triage-turn.md) | Triage turn, outcomes and alert context | P1 | M | todo | M08-04 | 5 |
| [M08-06](tickets/M08-triage-on-call/M08-06-verdicts-and-thread-replies.md) | Alert-thread replies, verdicts and corrections | P1 | M | todo | M08-05, M05-04 | 8 |
| [M08-07](tickets/M08-triage-on-call/M08-07-duplicates-and-reuse.md) | Duplicate fires and shared root-cause reuse | P1 | S | todo | M08-06, M05-04 | 4 |
| [M08-08](tickets/M08-triage-on-call/M08-08-paging-adapters-and-digest.md) | Paging adapters, on-call roster and daily digest | P1 | M | todo | M01-04, M02-03, M03-03, M08-01, M09-15 | 6 |
| [M08-09](tickets/M08-triage-on-call/M08-09-decision-and-close-gate.md) | Decision record and close-or-escalate gate | P1 | M | todo | M08-05, M08-08 | 8 |
| [M08-10](tickets/M08-triage-on-call/M08-10-shadow-mode.md) | Shadow mode: Would close and Would escalate | P1 | S | todo | M03-08, M08-09 | 3 |
| [M08-11](tickets/M08-triage-on-call/M08-11-escalation-criteria.md) | Escalation criteria with revisions | P1 | S | todo | M08-09, M01-01 | 2 |
| [M08-12](tickets/M08-triage-on-call/M08-12-explainability.md) | Explainability: confidence and evidence trail | P1 | S | todo | M08-09, M06-04, M07-06 | 3 |

### M09 Core integrations

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M09-01](tickets/M09-core-integrations/M09-01-connection-registry.md) | Connection registry, secrets and environment scoping | P0 | M | todo | M01-01, M02-02, M02-03 | 4 |
| [M09-02](tickets/M09-core-integrations/M09-02-grafana-loki-mimir.md) | Grafana, Loki and Mimir connection | P1 | M | todo | M09-01, M09-15 | 3 |
| [M09-03](tickets/M09-core-integrations/M09-03-knowledge-source-sync.md) | Knowledge source sync engine | P1 | M | todo | M09-01 | 7 |
| [M09-04](tickets/M09-core-integrations/M09-04-github-read-connector.md) | GitHub read-only connector and directory import | P1 | M | todo | M09-01, M09-03, M03-01, M09-15 | 11 |
| [M09-05](tickets/M09-core-integrations/M09-05-datadog-connection.md) | Datadog connection | P1 | S | todo | M09-01, M09-15 | 3 |
| [M09-06](tickets/M09-core-integrations/M09-06-sentry-read-connector.md) | Sentry read-only connection | P1 | S | todo | M09-01, M09-15 | 2 |
| [M09-07](tickets/M09-core-integrations/M09-07-elasticsearch-allowlist.md) | Elasticsearch and OpenSearch index allowlist | P1 | S | todo | M09-01, M09-15 | 1 |
| [M09-08](tickets/M09-core-integrations/M09-08-generic-mcp-client.md) | Generic MCP client and write classification | P1 | M | todo | M02-12, M03-01, M02-14 | 2 |
| [M09-09](tickets/M09-core-integrations/M09-09-kubernetes-connection.md) | Kubernetes connection, RBAC and namespaces | P1 | M | todo | M09-01, M02-03, M02-05, M09-15 | 7 |
| [M09-10](tickets/M09-core-integrations/M09-10-kubernetes-verb-allowlist.md) | Kubernetes read-only verb and resource allowlist | P1 | S | todo | M09-09 | 3 |
| [M09-11](tickets/M09-core-integrations/M09-11-aws-read-connection.md) | AWS read connection (cross-account role) | P1 | M | todo | M09-01, M09-15 | 4 |
| [M09-12](tickets/M09-core-integrations/M09-12-cloudwatch-limits.md) | CloudWatch queries with region and log group limits | P1 | S | todo | M09-11 | 2 |
| [M09-13](tickets/M09-core-integrations/M09-13-aws-write-gates.md) | AWS write and destructive gates | P1 | M | todo | M09-11, M03-08 | 4 |
| [M09-14](tickets/M09-core-integrations/M09-14-egress-and-sizing.md) | Connector egress and sizing rules | P1 | S | dropped | M09-01 | 0 |
| [M09-15](tickets/M09-core-integrations/M09-15-vendor-api-mocks.md) | Vendor API mocks built from official API specs | P1 | M | todo | M02-03 | 0 |

### M10 Knowledge v2

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M10-01](tickets/M10-knowledge/M10-01-knowledge-store-versions-tiers.md) | Knowledge store with document versions and durable agent state | P0 | M | done | M01-01 | 2 |
| [M10-02](tickets/M10-knowledge/M10-02-alert-linked-runbooks-retrieval.md) | Alert-linked runbooks and relevance retrieval | P1 | M | done | M10-01 | 3 |
| [M10-03](tickets/M10-knowledge/M10-03-proposal-lifecycle-review-publish.md) | Proposal lifecycle with review and publish states | P1 | M | todo | M10-01, M03-05 | 7 |
| [M10-04](tickets/M10-knowledge/M10-04-memories-proposed-and-approved.md) | Memories proposed in chat and approved by a person | P1 | M | todo | M10-03 | 9 |
| [M10-05](tickets/M10-knowledge/M10-05-instruction-layers-guidance.md) | Instruction layers and always-included guidance document | P1 | M | todo | M10-01, M10-03, M04-02 | 6 |
| [M10-06](tickets/M10-knowledge/M10-06-skill-store-format-validation.md) | Skill store, SKILL.md format and validation | P1 | M | todo | M10-01 | 9 |
| [M10-07](tickets/M10-knowledge/M10-07-skill-discovery-progressive-loading.md) | Skill discovery, progressive loading and next-investigation use | P1 | M | todo | M10-06 | 8 |
| [M10-08](tickets/M10-knowledge/M10-08-skill-slash-commands-slack.md) | Skill slash commands and skill attribution in Slack | P1 | S | todo | M10-07, M11-05 | 3 |
| [M10-09](tickets/M10-knowledge/M10-09-skill-authoring-templates-git-corrections.md) | Skill authoring from templates, Git import and corrections | P1 | M | todo | M10-06, M10-03 | 7 |
| [M10-10](tickets/M10-knowledge/M10-10-postmortem-draft-generation.md) | Postmortem draft generation | P1 | M | todo | M10-03, M10-06, M01-01 | 5 |
| [M10-11](tickets/M10-knowledge/M10-11-postmortem-triggers-edit-loop.md) | Postmortem triggers, requests and edit loop | P1 | M | todo | M10-10, M10-03 | 6 |
| [M10-12](tickets/M10-knowledge/M10-12-link-investigations-to-issues.md) | Link investigations to Issues | P1 | S | done | M01-01 | 1 |
| [M10-13](tickets/M10-knowledge/M10-13-feedback-capture-thumbs.md) | Thumbs feedback capture on investigations | P1 | M | todo | M01-01 | 7 |
| [M10-14](tickets/M10-knowledge/M10-14-feedback-analytics-reinvestigate.md) | Feedback analytics and Reinvestigate action | P1 | S | todo | M10-13, M07-07 | 3 |
| [M10-15](tickets/M10-knowledge/M10-15-setup-checklist-connection-health.md) | Setup checklist gate and per-integration connection health | P1 | S | todo | M02-03 | 2 |
| [M10-16](tickets/M10-knowledge/M10-16-knowledge-bank-web-memories-feedback.md) | Knowledge Bank web views for memories and feedback | P1 | M | todo | M04-02, M10-04, M10-14 | 3 |
| [M10-17](tickets/M10-knowledge/M10-17-skills-page-new-skill-editor.md) | Skills page with new-skill editor | P1 | S | todo | M04-01, M10-06, M10-09 | 2 |

### M11 Surfaces: REST, SSE, MCP, Slack v2

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M11-01](tickets/M11-surfaces/M11-01-rest-base-envelope.md) | REST base path, error envelope and Retry-After | P1 | S | done | — | 4 |
| [M11-02](tickets/M11-surfaces/M11-02-api-keys-identity.md) | API keys, key scopes and agent identity on actions | P1 | M | todo | M11-01, M03-05, M04-03, M06-01 | 3 |
| [M11-03](tickets/M11-surfaces/M11-03-investigations-rest.md) | Investigations REST: start, list, get, report content | P1 | M | todo | M11-01, M11-02, M05-01, M07-07, M01-02 | 7 |
| [M11-04](tickets/M11-surfaces/M11-04-sessions-rest.md) | Sessions REST: idempotent create, follow-ups, concurrency cap and timeout | P1 | M | todo | M11-02, M01-04, M07-09 | 7 |
| [M11-05](tickets/M11-surfaces/M11-05-slack-app-connection.md) | Slack app: fixed scopes, channels:join default and connected-state health | P1 | S | todo | M02-03 | 4 |
| [M11-06](tickets/M11-surfaces/M11-06-slack-mentions-threads.md) | Slack mentions: thread replies, thread context, links and asker identity | P1 | M | todo | M11-03, M11-05, M07-09 | 11 |
| [M11-07](tickets/M11-surfaces/M11-07-slack-rca-and-chats.md) | Slack /rca command and standalone chats with escalation | P1 | S | todo | M11-03, M11-05, M05-01, M04-02, M01-01 | 3 |
| [M11-08](tickets/M11-surfaces/M11-08-slack-alert-incident-channels.md) | Incident and alert channels: follow-ups without mention, proactive findings, alert progress | P1 | M | todo | M05-03, M07-09, M11-03, M11-05 | 3 |
| [M11-09](tickets/M11-surfaces/M11-09-mcp-server-transport.md) | MCP server: stateless Streamable HTTP at /mcp/v2 with the tool registry | P1 | M | todo | M11-02, M11-03 | 5 |
| [M11-10](tickets/M11-surfaces/M11-10-mcp-investigation-tools.md) | MCP investigation tools: investigate, wait, follow-up, read and ui_url | P1 | M | todo | M11-03, M11-04, M11-09 | 8 |
| [M11-11](tickets/M11-surfaces/M11-11-mcp-client-connection.md) | MCP client: connect, tools/list health, timeouts and auth methods | P1 | M | todo | M02-14 | 5 |
| [M11-12](tickets/M11-surfaces/M11-12-mcp-client-tool-exposure.md) | MCP client: tool exposure limits, description rules and Blocked list | P1 | S | todo | M11-11, M02-01 | 3 |
| [M11-13](tickets/M11-surfaces/M11-13-knowledge-files-paths.md) | Knowledge files REST: roots, path rules, formats, sizes and list | P1 | M | todo | M11-01, M11-02, M10-01 | 11 |
| [M11-14](tickets/M11-surfaces/M11-14-knowledge-files-writes.md) | Knowledge files REST: create, replace, delete and download with HTTP semantics | P1 | M | todo | M11-13, M10-01 | 7 |

### M12 Metering, limits and analytics v1

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M12-01](tickets/M12-metering-analytics/M12-01-audit-action-record.md) | Action audit record and Action History fields | P0 | M | todo | M01-05, M04-02, M06-01 | 6 |
| [M12-02](tickets/M12-metering-analytics/M12-02-roles-admin-gates.md) | Role gates for admin views, approvals and triggers | P1 | M | todo | M04-02 | 2 |
| [M12-03](tickets/M12-metering-analytics/M12-03-usage-ledger-cost.md) | Usage ledger and per-turn token and cost capture | P1 | M | todo | M01-01 | 3 |
| [M12-04](tickets/M12-metering-analytics/M12-04-investigation-classification.md) | Investigation trigger classes and unit counting | P1 | M | todo | M01-01, M12-02, M12-03 | 9 |
| [M12-05](tickets/M12-metering-analytics/M12-05-limit-model.md) | Limit model with scopes, windows and values | P1 | M | todo | M01-01, M12-03, M12-04 | 11 |
| [M12-06](tickets/M12-metering-analytics/M12-06-pre-start-limit-check.md) | Pre-start limit check with fail-open | P1 | M | todo | M12-05, M12-04 | 7 |
| [M12-07](tickets/M12-metering-analytics/M12-07-cap-behaviour-running-work.md) | Behaviour at the cap for running work and paging | P1 | S | todo | M12-06 | 5 |
| [M12-08](tickets/M12-metering-analytics/M12-08-manual-auto-caps-notify.md) | Monthly auto cap, Block manual work and cap notifications | P1 | M | todo | M12-05 | 6 |
| [M12-09](tickets/M12-metering-analytics/M12-09-budgets-spend-concurrency.md) | Triage and deep budgets, per-run spend caps and org concurrency | P1 | M | todo | M01-01, M08-05, M12-03, M12-05 | 4 |
| [M12-10](tickets/M12-metering-analytics/M12-10-analytics-query-layer.md) | Analytics query layer with origin, starter and sessions list | P1 | M | todo | M01-01, M12-04 | 4 |
| [M12-11](tickets/M12-metering-analytics/M12-11-analytics-and-usage-pages.md) | Admin analytics page and usage page | P1 | M | todo | M04-01, M04-02, M12-03, M12-05, M12-10 | 1 |
| [M12-12](tickets/M12-metering-analytics/M12-12-decision-count-chat.md) | Decision-count answers in chat | P1 | S | todo | M02-05 | 1 |
| [M12-13](tickets/M12-metering-analytics/M12-13-activity-tab-csv.md) | Activity tab with filters, 90-day range and CSV export | P1 | M | todo | M04-01, M12-01, M12-02 | 3 |
| [M12-14](tickets/M12-metering-analytics/M12-14-event-and-audit-read-apis.md) | Admin event log and audit read API | P1 | M | todo | M04-03, M12-01, M12-02 | 2 |

### M13 Evals and models

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M13-01](tickets/M13-evals-models/M13-01-data-use-statement.md) | Data-use statement and no-export check | P1 | S | dropped | — | 0 |
| [M13-02](tickets/M13-evals-models/M13-02-eval-case-set.md) | Eval case set from human incident records | P1 | M | todo | M06-02 | 2 |
| [M13-03](tickets/M13-evals-models/M13-03-chain-scorer-repeat-runs.md) | Causal-chain scorer and repeated-run statistics | P1 | M | todo | M13-02 | 4 |
| [M13-04](tickets/M13-evals-models/M13-04-change-gate.md) | Change gate on quality, cost and latency | P1 | M | todo | M13-03, M12-03 | 5 |
| [M13-05](tickets/M13-evals-models/M13-05-self-assessment-repeat-link.md) | Post-incident self-assessment and repeat-work link | P1 | M | todo | M13-02 | 3 |
| [M13-06](tickets/M13-evals-models/M13-06-postmortem-template-skill.md) | Postmortem template skill with suggested alerts and tests | P1 | S | todo | M10-06 | 2 |
| [M13-07](tickets/M13-evals-models/M13-07-cursor-agent-backend.md) | Cursor CLI agent backend (composer and grok models) | P0 | M | todo | M13-08 | 0 |
| [M13-08](tickets/M13-evals-models/M13-08-codex-verify-backend.md) | Agent backend layer and Codex backend for verification only (enforced) | P0 | M | todo | — | 0 |

### M14 World model

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M14-01](tickets/M14-world-model/M14-01-raw-data-retention.md) | Raw telemetry retention limited to active investigations | P1 | M | todo | M02-05, M06-02 | 1 |
| [M14-02](tickets/M14-world-model/M14-02-github-change-history.md) | Code and change history ingestion from GitHub | P1 | L | todo | M01-01, M02-05, M06-02, M09-04 | 1 |

### M15 Workers, tasks, issues

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M15-01](tickets/M15-workers-tasks/M15-01-provider-data-terms.md) | Model provider data terms (ZDR and no training) | P1 | S | dropped | — | 0 |
| [M15-02](tickets/M15-workers-tasks/M15-02-owner-and-admin-checks.md) | Session owner and admin checks | P1 | M | todo | — | 2 |
| [M15-03](tickets/M15-workers-tasks/M15-03-posting-controls.md) | Incident posting controls - proactive switch, pinned summary, mentions always answered | P1 | M | todo | — | 3 |
| [M15-04](tickets/M15-workers-tasks/M15-04-incident-scratchpad.md) | Incident scratchpad with citations | P1 | M | todo | M01-01, M02-05 | 1 |
| [M15-05](tickets/M15-workers-tasks/M15-05-worker-schedules.md) | Worker schedules - store, durable scheduler, Slack create/list/edit/delete | P1 | M | todo | M01-01, M01-02, M15-04 | 1 |

### M17 Deployment hardening

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M17-01](tickets/M17-gateway-hardening/M17-01-encryption-at-rest.md) | AES-256 encryption at rest | P0 | M | done | M01-01, M02-02 | 1 |
| [M17-02](tickets/M17-gateway-hardening/M17-02-tls-at-the-edge.md) | TLS at the edge (1.2 or later) | P0 | M | todo | M04-01 | 1 |
| [M17-03](tickets/M17-gateway-hardening/M17-03-worker-identity-and-credentials.md) | Per-worker identity, isolated credentials, read-only by default | P0 | M | todo | M01-01, M02-04, M02-05, M03-03 | 2 |
| [M17-04](tickets/M17-gateway-hardening/M17-04-container-hardening.md) | Container hardening - non-root, no escalation, dropped capabilities | P1 | M | todo | — | 1 |
| [M17-05](tickets/M17-gateway-hardening/M17-05-gateway-runtime.md) | Gateway runtime - health | P1 | M | todo | M02-05 | 1 |
| [M17-06](tickets/M17-gateway-hardening/M17-06-internal-tls.md) | Internal TLS between services (single-tenant) | P1 | M | dropped | M17-02 | 0 |
| [M17-07](tickets/M17-gateway-hardening/M17-07-egress-allowlist.md) | Egress allow list for Cinipal services | P1 | M | done | — | 1 |
| [M17-08](tickets/M17-gateway-hardening/M17-08-gateway-http-audit.md) | Gateway HTTP audit records, secret-free | P1 | M | todo | M06-01, M06-02, M17-07 | 2 |
| [M17-09](tickets/M17-gateway-hardening/M17-09-declarative-integrations-file.md) | Declarative integrations file | P1 | S | dropped | M02-03 | 0 |
| [M17-10](tickets/M17-gateway-hardening/M17-10-sandbox-stop-and-resume.md) | Sandbox stop and resume | P1 | M | todo | M01-02 | 2 |
| [M17-11](tickets/M17-gateway-hardening/M17-11-prompt-injection-defenses.md) | Prompt-injection defenses | P1 | M | todo | M02-01 | 1 |
| [M17-12](tickets/M17-gateway-hardening/M17-12-kubernetes-read-binding.md) | Kubernetes read-only binding | P1 | M | dropped | M02-03, M17-09 | 0 |

### M18 More surfaces and sources

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M18-01](tickets/M18-more-surfaces/M18-01-elasticsearch-connection-keys.md) | Elasticsearch Cloud connection keys (read-only, user key) | P1 | S | todo | M02-03 | 2 |

### M19 Enterprise identity

| Ticket | Title | Prio | Size | Status | Depends on | Reqs |
|---|---|---|---|---|---|---|
| [M19-01](tickets/M19-enterprise-identity/M19-01-team-model-and-tool-overrides.md) | Team model and per-team tool overrides | P1 | M | dropped | M01-01, M03-02, M04-02 | 0 |
| [M19-02](tickets/M19-enterprise-identity/M19-02-team-integration-disable.md) | Per-team integration disable | P1 | S | dropped | M02-03, M02-05, M19-01 | 0 |

<!-- END GENERATED -->

## Activity log

Newest last. One line per change: date, who, what. Never delete lines.

| Date | Who | Entry |
|---|---|---|
| 2026-12-15 | Claude | Research and deep spec of Resolve AI and Traversal written to `docs/product/` (1 915 requirements, gap maps). |
| 2026-12-15 | Claude | Plan created: 20 master epics, 685 P0/P1 requirements ticketed (`requirements.csv`), tracker and `make plan` check added. |
| 2026-12-15 | Claude | 172 tickets written in 18 epics (M16 and M20 have no P0/P1 work). Every one of the 685 P0/P1 requirements is in exactly one ticket. |
| 2026-12-15 | Claude | Review pass: whole-epic dependencies replaced by ticket dependencies (no cycles); overlapping tickets reconciled (alert filters, MCP client, API keys, audit store, investigation lineage); API base path set to `/api/v1`. |
| 2026-12-15 | Claude | 271 ticket questions sorted: 20 decisions for the owner (D2–D5, D7–D22, see DECISIONS.md), 122 ticket-local questions given a default. |
| 2026-12-15 | Claude | Docker was not running, so `make test` / `make lint` were not run in Docker; `scripts/plan.py` and `tests/test_plan.py` were checked with host Python and ruff. |
| 2026-12-15 | Claude | Owner: no enterprise features (D0). 322 open requirements classed enterprise (`scope.csv`); 53 P1 removed from tickets, 10 tickets dropped; D1, D10, D14 decided as a result. |
| 2026-12-15 | Claude | Review page generator added (`scripts/plan_review.py`); built to `.artifact-drafts/plan-review.html` (git-ignored). Publishing as a Wonderful artifact failed: the Artifacts service returned HTTP 404 for every call. |
| 2026-12-15 | Claude | Repo moved to `cinipal` and the product renamed Nucipal → Cinipal everywhere (1 135 mentions, 4 files); e2e lock renewed (46 files). D2, D5, D6, D8, D17 decided by the owner. |
| 2026-12-15 | Claude | All remaining decisions accepted as recommended (owner delegated them). GitHub repo `igordjuric404/cinipal` (private) created; KEK file generated. |
| 2026-12-15 | Claude | Slack tokens checked (both bots ok in cinipal.slack.com, all scopes granted, Socket Mode ok). Codex CLI reinstalled (0.177.4, ChatGPT login); one smoke call ok. D23 Codex verification-only, hook + tests added; ticket M13-08 added. `.env` backend set to codex until the Cursor key exists. |
| 2026-12-15 | Claude | D24: Codex model pinned to `gpt-6-luna` (smoke call ok); hook blocks any Codex run without it. |
| 2026-12-25 | Devin | Aligned `PLAN.md` §4 with decisions D5 (`make lock`) and D6 (build-agent commits); recorded owner sign-off on D19 (credentials). |
| 2026-12-25 | Devin | Completed M01-01: added Postgres 16 compose service, org-scoped SQL migration + runner, `connector/app/store/` repositories, DB-backed EventLog/Flow restore, unit tests, and `scripts/state_check.py` (real Postgres check passed). |
| 2026-12-25 | Devin | M17-07: added the gateway egress HTTP allow list with D18 fail-safe defaults, exact and wildcard host matching, IP-literal refusal and refusal events. |
| 2026-12-25 | Devin | D25: updated plan tickets and decisions with approved build-vs-buy libraries (DBOS Python, official MCP SDK, Presidio, official vendor SDKs, Prism/WireMock, Authlib for M04-01, Promptfoo) and settled M02-02 vs M17-01 on a shared per-org DEK envelope-encryption model. |
| 2026-12-25 | local-orchestrator | M02-01 done (Tool registry and permission model) |
| 2026-12-25 | local-orchestrator | M10-01 done (Knowledge store with document versions and durable agent state) |
| 2026-12-25 | local-orchestrator | M02-11 done (Investigation budgets and usage limits) |
| 2026-12-25 | local-orchestrator | M02-02 done (Encrypted secret store) |
| 2026-12-25 | local-orchestrator | M10-12 done (Link investigations to Issues) |
| 2026-12-25 | local-orchestrator | M10-02 done (Alert-linked runbooks and relevance retrieval) |
| 2026-12-25 | local-orchestrator | M17-01 done (AES-256 encryption at rest) |
| 2026-12-25 | local-orchestrator | M02-03 done (Connection model, save-verify-rollback and health status) |
