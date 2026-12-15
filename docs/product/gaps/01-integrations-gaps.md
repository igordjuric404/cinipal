# Gap map: Integrations and connectors

Source: `docs/product/spec/01-integrations.md`, Part D (REQ-INT-001 to REQ-INT-302, 302 requirements). Status is Cinipal's state at the repo snapshot on branch `main`. Nothing was changed in code.

## Summary

| Status | Count |
|---|---|
| have | 4 |
| partial | 22 |
| missing | 253 |
| n/a | 23 |
| **Total** | **302** |

| Priority | Count | Meaning |
|---|---|---|
| P0 | 11 | Platform base: state, credential broker, policy, alert ingestion, web shell |
| P1 | 89 | Core parity: main integrations, approvals hardening, audit, roles, MCP, metering |
| P2 | 129 | Differentiators and vendor-specific integrations |
| P3 | 46 | Enterprise (SSO, SCIM) and long-tail vendors |
| none | 27 | 4 "have" and 23 "n/a" need no priority |

Reading: almost every requirement is about a connection, permission or audit layer that Cinipal does not have yet. Cinipal is a single-tenant demo stack with fixed Loki and Prometheus reads, six fixed fix endpoints and Slack approvals. The 11 P0 items come first, because every P1 connector depends on them.

## Top gaps

Build order. Each item names the folder or service and the new pieces.

1. **Platform state in Postgres (P0).** Add a `platform/` service with Postgres tables `connections`, `tool_permissions`, `proposals` (stored plan, state, `expires_at`), `audit_events` (requester, approver, permission, identity, outcome; 30-day retention) and `alert_events`. Replace the in-memory proposals and `events.jsonl` as the system of record. Covers 048, 052, 063, 285, 286.
2. **Durable job queue (P0).** Replace the single-worker in-process queue in `connector/app/flow.py` with Postgres job rows (investigate, verify, ask, runbook, poll). Drain in-flight jobs on stop and resume queued jobs after restart. Covers 033, 040, 129.
3. **Credential broker and tool gateway (P0).** New `gateway/` service holds connection secrets and runs tools for the agent over HTTP, returning results only. `cinipal-logs` and `cinipal-metrics` (`agent/bin/`) call the gateway instead of Loki and Prometheus directly. Covers 001, 006, 010.
4. **Tool registry and policy engine (P0).** One table of tools with class (read or write) and permission (Blocked, Needs approval, Always allow). New write tools default to Needs approval. Resolve in order: task override, team override, org default; check at proposal and again before execute. Covers 041-047, 062, 043, 044, 284.
5. **Generic alert ingestion (P0).** In `standin/app.py` add `POST /alerts/{source}` with a per-source bearer token (`/alert` accepts any request today). Normalise to id, time (ISO 8601), action (fire, warn, resolve) and fingerprint; keep the Grafana payload as one adapter. Covers 120, 121.
6. **Alert filters and channel types (P1).** An `alert_filters` table decides auto-investigation; a channel type (alert, incident, change) decides where Cinipal responds. Today every firing alert opens a channel. Covers 131, 132, 150.
7. **Approval hardening (P0/P1).** In `connector/app/flow.py` and `connector/app/messages.py`: expire unapproved proposals after one hour; allow only users with the right to run investigations on that connection (today any non-bot Slack user can approve); re-check permission at approve and at execute; show the reason and exact parameters on the card. Covers 048, 063, 065, 066, 300, 301.
8. **Web app shell with OIDC sign-in and roles (P0).** New `web/` with OIDC and PKCE, HTTPS-only cookies, roles (admin, responder, viewer) and connection access lists. Action History and Activity pages read `audit_events`. Covers 277, 278, 280, 302, 068.
9. **Gateway egress allowlist and request audit (P1).** Per-connection domain allowlist with redirect checks. Log every outbound request (method, URL, status, outcome) with the existing `redact()` (`connector/app/messages.py`) applied. Covers 016, 017, 018, 039.
10. **Connection write flags (P1).** Per connection: read-only by default, `allow_writes` plus a scope list. Enforced in the gateway before any write tool runs. Covers 053, 054, 055, 069.
11. **Connection health and verify-on-save (P1).** Gateway test endpoint per connection: verify on save, roll back a failed secret, show status on an Integrations page. Generalises `make preflight`. Covers 002, 004, 005, 028, 089.
12. **Redaction rules file (P2, needed for audit).** Move the hard-coded `redact()` rules to a validated rules file with JSON-path masking; refuse to start on invalid rules. Covers 019, 030, 031.
13. **Grafana stack as the first real connection (P1).** Grafana connection with a Viewer service account, Loki tenant header (`X-Scope-OrgID`) and a Tempo traces read (traces are not queried today). Covers 105, 211.
14. **Pull-based alert sources (P1).** Poller jobs on the durable queue for vendor APIs (CloudWatch, Datadog, Sentry), instead of inbound webhooks only. Covers 128, 129, 130.
15. **Datadog, Sentry and Elasticsearch read connectors (P1).** Read-only scopes per connector, index allowlist for Elasticsearch, DSN never used for reads. Covers 084, 192, 193, 199, 200, 204.
16. **Slack follow-up replies without a mention (P1).** Message handler for threads in incident channels that have a session (`connector/app/main.py`, `flow.py`). Covers 152, 153.
17. **MCP client in the gateway (P1).** `tools/list` on connect and periodically; 30 s tool timeout; Blocked list; 500-character description cap; 20-tool cap; OAuth and token endpoints over HTTPS. Covers 163-172, 294.
18. **Kubernetes read-only connector (P1).** One connection per cluster; namespace allowlist; read-only RBAC (get, list, watch); verb allowlist with no pipes, redirects or chained commands. Covers 038, 073, 085, 104, 245, 246.
19. **AWS connector (P1).** Cross-account read role with External ID, region and log-group allowlists, read-only managed policies. Separate permissions for update and remove commands. Covers 057, 058, 075-077, 236-238.
20. **Metering and budgets (P1).** Two investigation classes with separate hourly and daily budgets; usage settings for org admins. Covers 291, 292.
21. **Service accounts and API keys (P1).** Named service accounts for automatic and API-driven investigations; API keys scoped to one surface (MCP or REST). Covers 175, 283, 298, 299.

## Epics

Each REQ id appears in exactly one epic.

| Epic | Goal | REQ ids | Depends on | Size |
|---|---|---|---|---|
| E1 Platform core | Connections, credential broker, tool permissions, limits | 001-006, 041-048, 053, 284, 288-296 | none | L |
| E2 Alert ingestion and triggers | Generic webhook, normalised alerts, filters, on-demand investigation | 120-132 | E1 | M |
| E3 Approvals, action history and identity | Approval hardening, audit records, requester and approver identity | 049-052, 062-069, 285-287, 297-302 | E1, E11 | L |
| E4 Observability data sources | Grafana and Loki and Prometheus, Datadog, Elastic, Splunk, Sentry and other metrics/logs/APM | 083, 084, 086, 093, 096, 105-107, 192, 193, 204-222 | E1 | L |
| E5 Cloud, Kubernetes and write guards | AWS, Azure, GCP, Kubernetes, Temporal; vendor write rules | 054-061, 073-077, 085, 087, 097-100, 103, 104, 232-248, 251, 252, 254, 255 | E1, E3 | XL |
| E6 Code hosts and CI/CD | GitHub, GitLab, Azure DevOps, Git writes, PR feature | 070-072, 101, 102, 223-231 | E1, E3 | M |
| E7 Paging and on-call | PagerDuty, Splunk On-Call, incident.io, Datadog On-Call, routing and setup | 088, 094, 095, 133-148, 272 | E2, E3 | M |
| E8 Chat surfaces | Slack alert and incident channels, follow-ups, Teams | 089, 149-162 | E2, E3 | M |
| E9 MCP and API surfaces | MCP client and server, API keys, MCP limits | 163-177 | E1, E3, E11 | M |
| E10 Connector, gateway and Satellite ops | Egress, TLS, redaction rules, telemetry, deploy and health | 007-022, 024-040, 108-119, 249, 250, 253, 256, 257 | E1 | L |
| E11 Web app shell, identity and access | Web sign-in, roles, team and connection access, SSO and SCIM later | 023, 258-271, 273-283 | none (P0 shell) | L |
| E12 Ticketing, knowledge and data stores | ServiceNow, Jira, Linear, Notion, feature flags, SQL and warehouse stores | 078-082, 090-092, 178-191, 194-203 | E1, E3 | M |

## Full table

| REQ id | Requirement (short) | R/T | Status | Prio | Notes / Cinipal file or what to build |
|---|---|---|---|---|---|
| REQ-INT-001 | Connection takes name, optional environments and credentials; saved before health check | R | missing | P0 | No connection model. Add connections table and gateway service; today config is .env only. |
| REQ-INT-002 | Health result after save; Integrations page shows every connection status | R | missing | P1 | No Integrations page. make preflight checks Slack tokens only (Makefile). |
| REQ-INT-003 | Integration tile shows connected and needs-attention counts; click opens health check | T | missing | P2 | UI on top of connection health (001, 002). Needs web app shell. |
| REQ-INT-004 | Credentials verified on save; failed credentials rolled back | T | missing | P1 | Add verify step in gateway connection create; keep previous secret on failure. |
| REQ-INT-005 | Test query runnable against a connected integration from settings | T | missing | P1 | Gateway test endpoint plus settings page; needs connections. |
| REQ-INT-006 | Credentials never reach agent or model; agent gets only tool results | R | partial | P0 | No integration credentials exist yet. Agent gets cinipal-logs and cinipal-metrics output and KB only (agent/bin), but holds the Claude token. Keep the model token the only secret in the agent. |
| REQ-INT-007 | Satellite keeps credentials in customer network; never sends raw values to SaaS | R | have | - | No SaaS plane; secrets stay in .env on the host. Keep this rule when a gateway or hosted part is added. |
| REQ-INT-008 | Satellite opens encrypted HTTP/2 stream to SaaS authenticated by ingest token | R | n/a | - | Vendor SaaS link. Cinipal is single host with outbound Slack Socket Mode only. Needed only if a hosted control plane is built. |
| REQ-INT-009 | Static Resolve egress block for proxies without long-lived HTTP/2 | R | n/a | - | Vendor egress range for its own SaaS. Cinipal has no SaaS endpoint. |
| REQ-INT-010 | Satellite integrations declared with type, create, secret or secretName, connection | R | missing | P1 | Add declarative integrations file validated by schema in gateway; config is env vars today. |
| REQ-INT-011 | Reject both secret and secretName; neither set means no runtime secrets | R | missing | P2 | Validation rule for the declarative config (010). |
| REQ-INT-012 | Mount each Secret key as a file and merge values into connection | R | missing | P2 | Kubernetes packaging detail. Only with a Helm or K8s deploy. |
| REQ-INT-013 | Deployment needs ingest token, clusterName and environment; environment must match exactly | R | missing | P2 | Needs an environment concept (096) and a gateway registration token. |
| REQ-INT-014 | configOverride false by default; integration changes only through Helm | R | have | - | Config changes only through the repo and make deploy; no UI edits exist. Same effect as the default. |
| REQ-INT-015 | With configOverride true, UI edits allowed and marked not recommended for production | R | missing | P2 | Needs web app and connection editing (001). Mark the same way if built. |
| REQ-INT-016 | Reject HTTP requests to domains not on domainAllowList; allow all when empty | R | missing | P1 | Add egress allowlist to the gateway HTTP client. No per-integration allowlist exists. |
| REQ-INT-017 | With audit on, log each external HTTP request: method, URL, body, status, key, outcome | R | missing | P1 | Gateway audit table (052). events.jsonl logs agent turns, not HTTP calls. |
| REQ-INT-018 | Audit records never contain authentication secrets or header tokens | R | partial | P1 | redact() in connector/app/messages.py removes token patterns and secret forms from error text. No audit log yet to apply it to. |
| REQ-INT-019 | Mask values at redactionConfig.targetJsonPaths before transmission | R | missing | P2 | redact() matches token patterns only, not JSON paths or PII. Add a rules file applied in gateway. |
| REQ-INT-020 | Per-integration TLS material as raw PEM or file paths for CA, cert and key | R | missing | P2 | No per-connection TLS. Loki and Prometheus are plain HTTP inside the stack. |
| REQ-INT-021 | Run as user 1000, no privilege escalation, all capabilities dropped | R | missing | P1 | Compose files have healthchecks only: no user, cap_drop or no-new-privileges in any compose.yml. Add to every service and the agent. |
| REQ-INT-022 | Declare own requirement of 1 CPU, 8 GB memory and 1 GB storage | R | n/a | - | Vendor sizing of its own component. Cinipal should publish its own sizing in deploy docs instead. |
| REQ-INT-023 | Team integrationScopes disabled blocks that team; UI locks the controls | R | missing | P2 | No teams or groups; Slack identity only. Needs roles (P1) first. |
| REQ-INT-024 | Structured JSON integration access logs with audit true; also OTLP when set | R | partial | P1 | connector/app/flow.py writes plain text lines and events.jsonl. No structured audit field, no OTLP export. |
| REQ-INT-025 | Traversal Connector outbound mTLS tunnel; no inbound traffic except health | T | missing | P2 | In-network gateway pattern. Cinipal Slack Socket Mode is already outbound only. Build gateway with outbound-only registration. |
| REQ-INT-026 | Connector client key is P-256 generated locally; strict CSR rules | T | missing | P3 | Only for a hosted control plane with client certificates. |
| REQ-INT-027 | Connector certificate valid one year; at most two active certificates | T | missing | P3 | Same as 026. |
| REQ-INT-028 | Connector status shown as Waiting for connection, Online or Offline | T | partial | P2 | make status shows container and connector health on the VM (CLAUDE.md). No connector status model. |
| REQ-INT-029 | Connector health page: active tunnels, requests last hour, success percentage | T | missing | P2 | No request metrics. Derive from gateway audit table (017) and show in web app. |
| REQ-INT-030 | Connector refuses to start if redaction rules file is missing or invalid | T | missing | P2 | Redaction is hard-coded in messages.py. Move rules to a validated file. |
| REQ-INT-031 | Connector exits after three consecutive failed reloads of redaction rules | T | missing | P2 | Depends on 030 and a reloadable rules file. |
| REQ-INT-032 | Validate upstream TLS unless disabled; accept private CA settings | T | missing | P2 | No upstream TLS handling. Gateway HTTP client should verify by default with a CA setting. |
| REQ-INT-033 | Stopping connector drains in-flight requests within the grace period | T | partial | P1 | Single-worker queue in connector/app/flow.py. No drain on stop; queued turns and pending proposals lost on restart. Durable queue (P0) covers it. |
| REQ-INT-034 | Connector exports telemetry over HTTPS OTLP; exits at start if endpoint invalid | T | missing | P2 | Only demo services export OTLP. Add OTLP config to gateway and connector. |
| REQ-INT-035 | Processor accepts Splunk HEC batches up to 10,000 events with documented codes | T | missing | P2 | No push log ingest; Cinipal pulls from Loki. Only if HEC ingest is added. |
| REQ-INT-036 | HEC endpoint checks no sender token; network controls must restrict it | T | missing | P2 | Do not copy: any push ingest should require a per-source token (120). |
| REQ-INT-037 | SQS adapter polls from inside cluster with SQS receive, delete, attribute, visibility rights | T | missing | P2 | Alert pull from a queue. Add as a poller job type on the durable queue. |
| REQ-INT-038 | Connector required for Kubernetes; each Kubernetes integration bound to one cluster | T | missing | P1 | No Kubernetes integration. Bind each K8s connection to one cluster context in gateway. |
| REQ-INT-039 | Connector egress limited to admin-set destinations; redirects only to allowed ones | T | missing | P1 | Same gateway allowlist as 016, with a redirect check. |
| REQ-INT-040 | Connector does not store request or response data except in-memory redaction buffers | T | partial | P1 | Turn output including log excerpts is kept in events.jsonl (connector-data volume). Add retention rule and never log raw tool payloads. |
| REQ-INT-041 | Each tool classified read or write; read tools start as Always allow | R | partial | P0 | Agent read tools fixed by deny rules in agent/bin/cinipal-agent. FIX_ACTIONS is the only write list; no tool registry or classification field. |
| REQ-INT-042 | Each tool has one permission: Blocked, Needs approval or Always allow | R | missing | P0 | No permission model. FIX_ACTIONS has no permission value. Add to policy engine. |
| REQ-INT-043 | Most specific permission wins: task override, team override, org default | R | missing | P1 | No override levels. Add three-level resolution after 042. |
| REQ-INT-044 | Non-admin task override can only make a tool less permissive | R | missing | P1 | Part of policy resolution (043). Enforce in the API that writes overrides. |
| REQ-INT-045 | MCP tool treated as write unless it can confirm it only reads | R | missing | P1 | No MCP client (163). Default MCP tools to write. |
| REQ-INT-046 | Newly classified write tool starts at Needs approval | R | missing | P0 | Default in tool registry. |
| REQ-INT-047 | Never request an action on a tool whose permission is Blocked | R | missing | P0 | Policy check before a proposal is made. |
| REQ-INT-048 | Approval covers one action; permission checked again at approval and before execution | R | partial | P0 | Approve path in connector/app/flow.py runs the stored plan once, with proposal id. No permission re-check at approval or before execute. |
| REQ-INT-049 | Always-allow action runs under shared integration credentials | R | missing | P1 | Shared credentials do not exist yet. Model as one credential per connection in gateway. |
| REQ-INT-050 | GitHub approver token kept at most 8 hours; no refresh token | R | missing | P2 | No GitHub connector or per-user OAuth. |
| REQ-INT-051 | Approver-run action does not run without approver GitHub; no shared fallback | R | missing | P2 | Same as 050. |
| REQ-INT-052 | Action history records requester, approver, permission, identity and outcome | R | partial | P1 | events.jsonl records fix_approved with user id, proposal id, click source. No requester, permission or identity field. Add audit table (285). |
| REQ-INT-053 | Action runs only when connection credentials allow it (role, scope, disableWrites) | R | missing | P1 | No credential checks. Add per-connection write flags checked in gateway. |
| REQ-INT-054 | Git connection with disableWrites true rejects every write tool | R | missing | P1 | No Git connection. Use the write flag from 053. |
| REQ-INT-055 | Token-only Git connection with disableWrites omitted defaults to read-only | R | missing | P1 | Default read-only for any token-based connection in gateway. |
| REQ-INT-056 | Temporal write tools only with allowWrites and listed namespaces | R | missing | P2 | No Temporal. Pattern: explicit write flag plus scope list. |
| REQ-INT-057 | AWS write tools only when IAM and tool permissions allow, in connection region | R | missing | P1 | No AWS connector. Pattern for every write: IAM, tool policy and region. |
| REQ-INT-058 | Removal AWS commands governed by separate permission from update commands | R | missing | P1 | Separate permission classes for destructive and update verbs. |
| REQ-INT-059 | LaunchDarkly writes need per-action approval; never Always allow | R | missing | P2 | No LaunchDarkly. Enforce as a hard cap in policy per tool. |
| REQ-INT-060 | LaunchDarkly write changes one flag in one environment | R | missing | P2 | No LaunchDarkly. Single-target write rule. |
| REQ-INT-061 | Flag write in approval-required environment files approval request first | R | missing | P2 | No LaunchDarkly. Needs external approval hook. |
| REQ-INT-062 | Traversal action policy Blocked, Ask first or Always allow; org-wide incl. Workers | T | missing | P0 | No org policy. The fix path has no policy at all today. |
| REQ-INT-063 | Ask-first action proposed for approval; unapproved request expires after one hour | T | partial | P1 | Proposals exist in connector/app/flow.py but live in memory with no expiry. Add expires_at and check on click. |
| REQ-INT-064 | PagerDuty action from Worker or service account needs approval even if Always allow | T | missing | P2 | No PagerDuty. Rule: non-human requester forces approval. |
| REQ-INT-065 | Service account cannot approve an action | T | partial | P1 | Bot users cannot approve (flow.py), but there is no service account type. |
| REQ-INT-066 | Only people who can run the investigation and use the connection may approve | T | missing | P1 | Any non-bot workspace user can click Approve (CLAUDE.md). Check roles and connection access. |
| REQ-INT-067 | Approved action runs exactly as proposed | T | have | - | Approve runs the plan stored at proposal (flow.py execute uses p["plan"]), validated against FIX_ACTIONS (messages.py). Keep the stored-plan rule. |
| REQ-INT-068 | Activity view of actions: filters up to 90 days, CSV export | T | missing | P2 | No web app or action view. Build from audit table (285). |
| REQ-INT-069 | Connection exposes writes only with Read and write access or write-scoped credential | T | missing | P1 | No write-access setting. The only write path is FIX_ACTIONS. |
| REQ-INT-070 | GitHub PR feature pushes to a traversal-ai branch and never merges | T | missing | P2 | No PR feature. If built, keep merge disabled by policy. |
| REQ-INT-071 | Repo checkouts in ephemeral sandbox; credentials only for operation; output redacted | T | missing | P2 | No checkouts. Use a sandbox container and redact() on output. |
| REQ-INT-072 | Code integrations reject customer repository writes | T | missing | P1 | No code integration. Read-only per connection in gateway (053). |
| REQ-INT-073 | Kubernetes investigations allow only read-only kubectl; reject mutating or chained commands | T | missing | P1 | No kubectl access. Use a verb allowlist in gateway; agent shell is denied by rule today. |
| REQ-INT-074 | Azure access uses short-lived workload identity tokens; stores no secret | T | missing | P2 | No Azure. |
| REQ-INT-075 | AWS uses cross-account IAM role with External ID; no long-lived keys | R,T | missing | P1 | No AWS. Standard AWS connection (236, 238). |
| REQ-INT-076 | CloudWatch queries only the regions configured on the connection | T | missing | P1 | No CloudWatch. Region list in connection config. |
| REQ-INT-077 | CloudWatch queries only log groups on the allow list when set | R | missing | P1 | No CloudWatch. Allowlist check in gateway tool. |
| REQ-INT-078 | Athena: SELECT, SHOW, DESCRIBE, EXPLAIN only; 60 s, 100 GB, 1,000 rows | R | missing | P2 | No warehouse. Reusable read-only SQL guard and limits. |
| REQ-INT-079 | ClickHouse: one statement starting with read verbs, sent as HTTP GET | T | missing | P2 | No ClickHouse. Any SQL tool needs the same read-only guard. |
| REQ-INT-080 | ClickHouse user holds SELECT grants only | T | missing | P2 | No ClickHouse. Ops rule for DB user. |
| REQ-INT-081 | Snowflake authenticates with RSA key pair only | R | missing | P2 | No Snowflake. |
| REQ-INT-082 | Snowflake username must match the user LOGIN_NAME | R | missing | P2 | No Snowflake. |
| REQ-INT-083 | Splunk Enterprise adds mandatoryQueryFields to every query | R | missing | P2 | No Splunk. Pattern: forced query fragments in gateway. |
| REQ-INT-084 | Elasticsearch queries limited to indices matched by indexAllowList | R | missing | P1 | No Elasticsearch. Index allowlist in gateway tool. |
| REQ-INT-085 | Kubernetes reads limited to namespaceIncludeList when set | R | missing | P1 | No Kubernetes. Namespace allowlist check. |
| REQ-INT-086 | Honeycomb uses environment-scoped config key; classic ingest keys rejected | R | missing | P2 | No Honeycomb. |
| REQ-INT-087 | Temporal health passes only if CLI present and first namespace reachable | R | missing | P2 | No Temporal. |
| REQ-INT-088 | PagerDuty routing check reports loss of first page or vendor routing change | R | missing | P2 | No paging routing. Part of paging setup (133-141). |
| REQ-INT-089 | Slack integration passes health check before tile counts as connected | T | partial | P1 | make preflight checks tokens and scopes (CLAUDE.md). No connected-state model. |
| REQ-INT-090 | ClickHouse runs SELECT 1 as the configured user on save | T | missing | P2 | No ClickHouse. Same save check as 004. |
| REQ-INT-091 | ServiceNow connection test reads the incident table | T | missing | P2 | No ServiceNow. |
| REQ-INT-092 | Confluence Cloud health check passes with search:confluence scope alone | T | missing | P3 | No Confluence. Vendor detail. |
| REQ-INT-093 | Dynatrace check tests each credential and reports pass or fail per surface | T | missing | P2 | No Dynatrace. Per-credential health (002). |
| REQ-INT-094 | Splunk On-Call setup verifies API access and webhook signature | R | missing | P2 | No Splunk On-Call. Signature check applies to any webhook (120). |
| REQ-INT-095 | incident.io setup reports last signed event time and key permissions | R | missing | P2 | No incident.io. |
| REQ-INT-096 | Group data by environment; never link alerts, logs and dashboards across environment names | R | missing | P1 | Single environment only. Add environment to connections and alerts; check on joins. |
| REQ-INT-097 | GCP resourceNames for log search; projectId for metrics and BigQuery | R | missing | P2 | No GCP. Split connection config by use. |
| REQ-INT-098 | GCP folder or organization entry covers child projects, including new ones | R | missing | P2 | No GCP. |
| REQ-INT-099 | Azure scoped to tenant with subscriptions, resource groups and workspace IDs | R,T | missing | P2 | No Azure. |
| REQ-INT-100 | Traversal Azure discovers all visible subscriptions; one integration per identity | T | missing | P2 | No Azure. |
| REQ-INT-101 | GitHub Repositories or Organization scope narrows repos Traversal can access | T | missing | P1 | No GitHub. Scope filter in GitHub connector. |
| REQ-INT-102 | GitLab project or group setting does not restrict token access | T | n/a | - | Describes a vendor behaviour where the token alone controls access. Do not offer a setting that looks like a filter but is not one; enforce scope in the connector if built. |
| REQ-INT-103 | AWS Account and CloudWatch configured once per AWS account | T | missing | P2 | No AWS. |
| REQ-INT-104 | Kubernetes integration bound to one cluster | T | missing | P1 | No Kubernetes. Same as 038. |
| REQ-INT-105 | Mimir or Loki sends X-Scope-OrgID on every request when org ID set | T | missing | P1 | No org ID setting; the cinipal-logs and cinipal-metrics helpers have no tenant header. Add in gateway. |
| REQ-INT-106 | Dynatrace Platform reads no Grail table without storage read scopes | T | missing | P2 | No Dynatrace. |
| REQ-INT-107 | Splunk management URL on port 8089 with no /services/ path | T | missing | P2 | No Splunk. |
| REQ-INT-108 | Satellite on Kubernetes installed by Helm from OCI registry with values file | R | missing | P2 | No Helm chart. Deploy is docker compose over SSH (make deploy). |
| REQ-INT-109 | Satellite upgrade uses helm upgrade; rollback uses helm rollback | R | missing | P2 | No release model and no rollback in Makefile or e2e/mk. |
| REQ-INT-110 | Satellite StatefulSet and PVC templates require Satellite v1.1.0 or later | R | n/a | - | Vendor version gate. |
| REQ-INT-111 | Git write tools need Satellite v1.1.28, v1.1.48 and v1.1.56 by feature | R | n/a | - | Vendor version gate. |
| REQ-INT-112 | Git commit signing on Satellite needs v1.1.68 or later | R | n/a | - | Vendor version gate. |
| REQ-INT-113 | Temporal Cloud, mTLS and writes need Satellite v1.1.35, v1.1.36, v1.1.52 | R | n/a | - | Vendor version gate. |
| REQ-INT-114 | AWS write tools through Satellite need v1.1.65 or later | R | n/a | - | Vendor version gate. |
| REQ-INT-115 | LogicMonitor LMv1 and Cribl Search need Satellite v1.1.59 and v1.1.62 | R | n/a | - | Vendor version gate. |
| REQ-INT-116 | Connector chart 0.10+ needs pipes.* trust values and refuses to run without | T | n/a | - | Vendor chart version gate. The general rule (refuse start on missing config) is covered by 030. |
| REQ-INT-117 | Connector telemetry over HTTPS 443 from chart 0.11.0 | T | n/a | - | Vendor chart version detail. |
| REQ-INT-118 | Connector refuses start with terminationGracePeriodSeconds below 16 | T | missing | P2 | Only meaningful if a Helm chart is built (108). |
| REQ-INT-119 | SQS adapter needs chart 0.5.0; HEC needs chart 0.8.2 | T | n/a | - | Vendor chart version gate. |
| REQ-INT-120 | Generic alert webhook accepts ingest token as Bearer header or token query | R | missing | P0 | standin/app.py POST /alert accepts any request; no token check. Add per-source token and verify it. |
| REQ-INT-121 | Webhook template produces JSON with id, time (ISO 8601) and action fire, warn, resolve | R | partial | P0 | standin/app.py reads Grafana fields (status, fingerprint, alerts list). Add a generic normalized schema with these fields. |
| REQ-INT-122 | Webhook health check reports a missing required field or invalid JSON | R | missing | P1 | No webhook health check. Add test payload endpoint. |
| REQ-INT-123 | Webhook setup shows endpoint and token; setup finished before dialog closes | R | missing | P2 | No setup UI. Part of web app shell (P0). |
| REQ-INT-124 | Splunk alert forwarded only when Sharing is App or Global | R | missing | P2 | No Splunk. Vendor filter. |
| REQ-INT-125 | Sentry alert rule sends through internal integration with Alert Rule Action | R | missing | P1 | No Sentry. Add Sentry source on the generic ingest (120). |
| REQ-INT-126 | Auto-join webhook takes channelId and channelType with bearer token shown once | R | partial | P1 | Auto-join exists: standin opens the channel and connector joins on channel_created. No bearer-token webhook or channel type. |
| REQ-INT-127 | Auto-join webhook returns 409 when Slack declined channels:join | R | missing | P2 | No such endpoint or response code. |
| REQ-INT-128 | Dynatrace pulls problems as alerts without a webhook | R | missing | P2 | No pull source. Add poller job (129). |
| REQ-INT-129 | Traversal reads alerts through connected API; no inbound alert webhook | T | missing | P1 | Cinipal alerts arrive only by webhook. Add poller job type on durable queue. |
| REQ-INT-130 | CloudWatch alarm state transitions ingested when AWS connected | R | missing | P1 | No AWS. |
| REQ-INT-131 | Alert filter decides auto-investigation; Slack alert channel decides where to respond | R | missing | P1 | No filters. Every firing alert opens a channel (standin/app.py open_incident). Add alert_filters table. |
| REQ-INT-132 | Alert matching no filter investigable on demand with @Resolve /rca | R | partial | P1 | Mentions work only in incident channels with an investigate session (flow.py on_mention). No on-demand investigation of an alert without a channel. |
| REQ-INT-133 | Primary On-Call routes pages per alert filter: Handle pages, Investigate or Off | R | missing | P2 | No paging integration. |
| REQ-INT-134 | Removing Resolve from pager removes only routing rules it created | R | missing | P2 | No paging. |
| REQ-INT-135 | Paging vendor setup needs a dedicated Resolve user, not a responder account | R | missing | P2 | No paging. Rule: dedicated service identity for any write-capable paging. |
| REQ-INT-136 | Resolve first in escalation path with fallback to existing path after timeout | R | missing | P2 | No paging. |
| REQ-INT-137 | Datadog routing with support hours or ack timeout not routed to Resolve | R | missing | P2 | No Datadog On-Call. |
| REQ-INT-138 | Datadog monitor pages exactly one On-Call team to be routed | R | missing | P2 | No Datadog On-Call. |
| REQ-INT-139 | Resolve reads routing back after change and reports routing as verified | R | missing | P2 | No paging. |
| REQ-INT-140 | PagerDuty "Every page on a service" adds Resolve as level 1; key unchanged | R | missing | P2 | No PagerDuty. |
| REQ-INT-141 | PagerDuty "Selected alerts" creates one service, policy and rule per service | R | missing | P2 | No PagerDuty. |
| REQ-INT-142 | Paging setup changes no users, teams, schedules, billing; deletes nothing | R | missing | P2 | No paging. Least-change rule for any vendor write (053). |
| REQ-INT-143 | PagerDuty write action needs API token and Write From Email address | R | missing | P2 | No PagerDuty. |
| REQ-INT-144 | Splunk On-Call setup needs full-access key; read-only key suffices for reads | R | missing | P2 | No Splunk On-Call. |
| REQ-INT-145 | incident.io setup needs two on-call API key permissions | R | missing | P2 | No incident.io. |
| REQ-INT-146 | Rootly setup needs On-Call role; offers manual setup if writes not permitted | R | missing | P3 | No Rootly (R only). |
| REQ-INT-147 | Grafana IRM write needs IRM API key; service account token not accepted | R | missing | P2 | No IRM. |
| REQ-INT-148 | Traversal PagerDuty writes need Full access key, Read and write, email attribution | T | missing | P2 | No PagerDuty. |
| REQ-INT-149 | Slack app requests fixed bot scopes; channels:join optional and on by default | R | partial | P1 | slack/cinipal.manifest.yaml includes channels:join for auto-join. No optional-scope setting. |
| REQ-INT-150 | Alert-type Slack channel matches alerts and replies with progress for auto-investigated ones | R | missing | P1 | No alert channel watch. standin opens channels only from webhook alerts. Needs 131 and a channel type. |
| REQ-INT-151 | Change-event channel reads deploy notices and never posts on its own | R | missing | P2 | No change events. Pattern from 150. |
| REQ-INT-152 | Incident channel runs background investigation; proactive mode posts evidence findings | R | partial | P1 | Investigate turn posts root cause and evidence once on channel_created (flow.py, messages.py). No background follow-up or proactive findings. |
| REQ-INT-153 | Reply to thread follow-ups without a mention in incident channels | R | missing | P1 | Mentions only (flow.py on_mention, app_mention). Add message handler for threads in channels with a session. |
| REQ-INT-154 | Teams app reads only teams and chats where installed and asker is a member | R | missing | P2 | No Teams. |
| REQ-INT-155 | Teams app requires approval for every message deletion | R | missing | P2 | No Teams. |
| REQ-INT-156 | Teams incident channel reads without mention only with ChannelMessage.Read.Group | R | missing | P2 | No Teams. |
| REQ-INT-157 | Traversal Teams delivers only @mentions when channel read consent is absent | T | missing | P2 | No Teams. |
| REQ-INT-158 | Traversal Teams package 1.6.0 or later includes ChannelMember.Read.Group | T | n/a | - | Vendor package version. |
| REQ-INT-159 | Traversal Slack write scopes grant no write to connected systems | T | have | - | Slack bot scopes cover chat, pins and files only. Infra writes go only through FIX_ACTIONS. Keep Slack scopes to chat. |
| REQ-INT-160 | Traversal Slack install started from tile by a user, completed by workspace admin | T | missing | P2 | Slack app is installed by hand from the manifest (slack/). No in-app install flow. |
| REQ-INT-161 | Traversal Teams app with DisabledForAllApps RSC cannot be installed | T | missing | P2 | No Teams. |
| REQ-INT-162 | /resolve list-channels lists alert channels monitored across the organisation | R | missing | P2 | No slash commands. Needs channel types (150). |
| REQ-INT-163 | MCP integration calls tools/list on connect and periodically; empty or failed marks unhealthy | R | missing | P1 | No MCP client. Add in gateway. |
| REQ-INT-164 | MCP tool call times out after 30,000 ms default, 300,000 ms max | R | missing | P1 | No MCP client. Only AGENT_TURN_TIMEOUT exists (connector/app/agent.py), for whole turns. |
| REQ-INT-165 | MCP auth methods token, oauth, oidc, custom, none; token is default | R | missing | P1 | No MCP client. |
| REQ-INT-166 | Satellite MCP rejects both secret and secretName | R | missing | P2 | No Satellite. Same validation as 011. |
| REQ-INT-167 | Provider-hosted MCP only from trusted allowlist; self-hosted only via gateway | R | missing | P2 | No MCP. |
| REQ-INT-168 | Traversal MCP allows at most 20 enabled tools across all servers | T | missing | P1 | No MCP. Cap in tool registry (041). |
| REQ-INT-169 | MCP tool description at most 500 characters; no description means not exposed | T | missing | P1 | No MCP. |
| REQ-INT-170 | MCP Blocked tools list excluded from exposure | T | missing | P1 | No MCP. Maps to Blocked permission (042). |
| REQ-INT-171 | MCP fetches fresh OAuth or client-credentials token; stores OAuth tokens encrypted | T | missing | P1 | No MCP OAuth. Use credential broker (006). |
| REQ-INT-172 | MCP OAuth authorization and token endpoints use HTTPS | T | missing | P1 | No MCP OAuth. |
| REQ-INT-173 | Resolve MCP server stateless Streamable HTTP at /mcp/v2 with eleven tools | R | missing | P1 | No MCP server. REST and MCP surfaces are P1. Build after tool registry (041). |
| REQ-INT-174 | Traversal MCP investigate runs lightning mode unless mode is default | T | missing | P2 | No depth modes (CLAUDE.md has one turn per kind, no modes). |
| REQ-INT-175 | Traversal MCP key works only with MCP and not the REST API | T | missing | P1 | No API keys or REST API. Scope keys per surface when built. |
| REQ-INT-176 | Traversal MCP OAuth sign-in returns 403 when not enabled for org | T | missing | P2 | No MCP OAuth. |
| REQ-INT-177 | MCP-triggered investigation counted human or auto by credential type | T | missing | P2 | No metering or MCP. Depends on 299. |
| REQ-INT-178 | Linear write tools off by default, enabled per tool | R | missing | P2 | No Linear. |
| REQ-INT-179 | Notion write tools off by default | R | missing | P2 | No Notion. |
| REQ-INT-180 | Atlassian MCP selects view-only tools by default | R | missing | P2 | No Atlassian. |
| REQ-INT-181 | Glean uses user-scoped Client API token with listed scopes | R | missing | P3 | No Glean (R only). |
| REQ-INT-182 | Backstage uses static token restricted to catalog plugin | R | missing | P2 | No service catalog. Part of world model (P2). |
| REQ-INT-183 | Traversal Notion reads only pages and databases shared with the integration | T | missing | P2 | No Notion. |
| REQ-INT-184 | Jira Data Center uses username and password only, REST API v2 | T | missing | P2 | No Jira. |
| REQ-INT-185 | Jira Cloud attachment read when image, text, JSON or XML up to 512 KiB | T | missing | P3 | No Jira. |
| REQ-INT-186 | ServiceNow reads with GET only; batch endpoint sends GET sub-requests only | T | missing | P2 | No ServiceNow. |
| REQ-INT-187 | Resolve ServiceNow write needs write access to incident work notes | R | missing | P2 | No ServiceNow. |
| REQ-INT-188 | Traversal ServiceNow write needs Read and write, itil role, no snc_read_only | T | missing | P2 | No ServiceNow. |
| REQ-INT-189 | Traversal Linear write needs personal API key with Write permission | T | missing | P2 | No Linear. |
| REQ-INT-190 | Resolve LaunchDarkly: Reader token for reads; Writer or custom role for writes | R | missing | P2 | No LaunchDarkly. |
| REQ-INT-191 | Traversal Confluence Data Center bearer token needs Data Center 7.9 or later | T | n/a | - | Vendor version gate. |
| REQ-INT-192 | Traversal Sentry uses only read scopes: event, project, releases, org, member, team, alerts | R,T | missing | P1 | No Sentry. Copy the read-only scope list as the rule. |
| REQ-INT-193 | Traversal Sentry does not use the DSN for reads | T | missing | P1 | No Sentry. DSN is ingest-only. |
| REQ-INT-194 | Snowflake private key as base64 body only, without BEGIN and END lines | R | missing | P3 | No Snowflake. |
| REQ-INT-195 | Cribl Search Client ID and Secret from Owner or Admin; Organization Permissions User | R | missing | P3 | No Cribl. |
| REQ-INT-196 | ClickHouse user has SELECT on databases; SELECT 1 on save | R,T | missing | P2 | No ClickHouse. |
| REQ-INT-197 | MotherDuck Read Scaling access token enforces read-only queries | T | missing | P3 | No MotherDuck. |
| REQ-INT-198 | OpenSearch JWT connection requires OpenSearch 2.11 or later | R | n/a | - | Vendor version gate. |
| REQ-INT-199 | Elasticsearch Cloud uses encoded read-only API key with monitor and index read | R | missing | P1 | No Elasticsearch. Least-privilege key is the pattern. |
| REQ-INT-200 | Traversal Elastic Cloud uses user API key, not cross-cluster key | T | missing | P1 | No Elasticsearch. |
| REQ-INT-201 | LogicMonitor rejects tokens from the built-in Administrator role | R | missing | P3 | No LogicMonitor. |
| REQ-INT-202 | SolarWinds DPM uses token with Read-Only (with samples) role | R | missing | P3 | No SolarWinds. |
| REQ-INT-203 | Honeycomb creates one connection per Honeycomb environment | R | missing | P2 | No Honeycomb. |
| REQ-INT-204 | Datadog needs API key, application key and site; app key includes metrics_read and timeseries_query | R,T | missing | P1 | No Datadog connector. Datadog is a P1 integration. |
| REQ-INT-205 | Traversal Datadog RUM query does not retrieve Session Replay recordings | T | missing | P2 | No Datadog RUM. |
| REQ-INT-206 | Datadog Primary On-Call setup needs seven App Key scopes and Actions API access | R | missing | P2 | No Datadog On-Call. |
| REQ-INT-207 | Splunk Observability uses Org Access Token with read_only scope and realm | R | missing | P2 | No Splunk Observability. |
| REQ-INT-208 | Dynatrace uses Access Token and Platform Token with document and storage read scopes | R | missing | P2 | No Dynatrace. |
| REQ-INT-209 | Traversal Dynatrace Classic needs metrics.read; Platform OAuth needs document read | T | missing | P2 | No Dynatrace. |
| REQ-INT-210 | Traversal Dynatrace Platform account URN has urn:dtaccount: form | T | missing | P3 | No Dynatrace. Vendor format. |
| REQ-INT-211 | Traversal Grafana uses service account Viewer for reads, Editor for writes | T | partial | P1 | Reads go to local lgtm with no token (admin password, CLAUDE.md). No service accounts or read/write split. Add Grafana connection with Viewer account. |
| REQ-INT-212 | Grafana threshold write needs alert.provisioning:write on Grafana v11 or later | R | missing | P2 | No Grafana writes. Would be a write tool under 053. |
| REQ-INT-213 | Traversal Prometheus to Grafana Cloud uses basic auth with instance ID and glc_ token | T | missing | P2 | No Grafana Cloud. |
| REQ-INT-214 | AppDynamics uses OAuth client with two viewer roles; client ID format | T | missing | P3 | No AppDynamics. |
| REQ-INT-215 | Coralogix uses personal API key with DataQuerying preset | T | missing | P3 | No Coralogix. |
| REQ-INT-216 | Catchpoint uses API key and secret from Settings > API | R | missing | P3 | No Catchpoint. |
| REQ-INT-217 | ThousandEyes uses OAuth Bearer Token | T | missing | P3 | No ThousandEyes. |
| REQ-INT-218 | Chronosphere uses service account API token; read-only account recommended | R | missing | P3 | No Chronosphere. |
| REQ-INT-219 | Splunk Enterprise service account with Power role and REST endpoint capability | R | missing | P2 | No Splunk Enterprise. |
| REQ-INT-220 | Traversal Splunk token made by user with edit_tokens role; shown once | T | missing | P2 | No Splunk. |
| REQ-INT-221 | Sumo Logic uses Access ID and Access Key with three view roles | R | missing | P3 | No Sumo Logic. |
| REQ-INT-222 | Kloudfuse stores username and password in the Secret | R | missing | P3 | No Kloudfuse. |
| REQ-INT-223 | Traversal Azure DevOps PAT with Code, Work Items, Build, Project and Team read | T | missing | P2 | No Azure DevOps. |
| REQ-INT-224 | GitLab uses read_api and read_repository scopes with Reporter role | R,T | missing | P2 | No GitLab. |
| REQ-INT-225 | GitLab merge request creation needs api scope and Developer role | R,T | missing | P2 | No GitLab PRs. |
| REQ-INT-226 | Traversal GitHub PAT uses repo and read:org scopes | T | missing | P1 | No GitHub connector. GitHub is a P1 integration. |
| REQ-INT-227 | Resolve Git with GitHub App needs Contents, Pull requests, Actions read and write | R | missing | P2 | No Git write or PR feature. |
| REQ-INT-228 | Resolve Git token auth accepts only HTTPS repository URLs | R | missing | P2 | No Git connection. |
| REQ-INT-229 | Git commit signing stops before push when signing fails | R | missing | P3 | No Git writes. |
| REQ-INT-230 | Git on Satellite defaults to 10 GiB emptyDir; PVC recommended for production | R | n/a | - | Vendor Satellite storage default. |
| REQ-INT-231 | Traversal GHE checkout only at hostname root with API at /api/v3 | T | missing | P3 | No GHE. |
| REQ-INT-232 | Resolve Azure needs Monitoring Reader and Log Analytics Reader roles | R | missing | P2 | No Azure. |
| REQ-INT-233 | Traversal Azure needs Reader and Log Analytics Reader roles | T | missing | P2 | No Azure. |
| REQ-INT-234 | Azure integrations support Azure Commercial Cloud only | R,T | missing | P3 | No Azure. Scope rule if Azure is built. |
| REQ-INT-235 | Resolve Azure stores client secret; Satellite reads clientSecret from K8s Secret | R | missing | P2 | No Azure. Store in credential broker (006). |
| REQ-INT-236 | Resolve AWS needs read role with four managed policies and External ID; optional write role | R | missing | P1 | No AWS. Standard AWS connection. |
| REQ-INT-237 | Resolve AWS states the read role needs no write permissions | R | missing | P1 | No AWS. Statement in connection UI. |
| REQ-INT-238 | Traversal AWS cross-account role with sts:ExternalId set per organisation | T | missing | P1 | No AWS. Per-deployment External ID (075). |
| REQ-INT-239 | Resolve CloudWatch Satellite stores access key pair in Secret; writes need v1.1.65 | R | missing | P2 | No AWS. Prefer role over static keys (075). Version gate is n/a. |
| REQ-INT-240 | Resolve AWS support action needs Business Support plan or higher | R | n/a | - | Depends on the customer's AWS support plan; commercial detail. |
| REQ-INT-241 | Resolve GCP service account needs logging.viewer per log scope and monitoring.viewer | R | missing | P2 | No GCP. |
| REQ-INT-242 | Resolve GCP Workload Identity Federation stores federation JSON as a string | R | missing | P3 | No GCP. |
| REQ-INT-243 | Resolve GCP Satellite uses projected service account token with IAM audience | R | missing | P3 | No GCP. |
| REQ-INT-244 | GCP cli.enabled allows read-only gcloud only on Satellite connections | R | missing | P2 | No GCP. Read-only CLI wrapper pattern (073). |
| REQ-INT-245 | Kubernetes Satellite ClusterRole grants only get, list and watch | R,T | missing | P1 | No Kubernetes. Use read-only RBAC for gateway K8s access. |
| REQ-INT-246 | Traversal Kubernetes uses ServiceAccount TokenRequest; static token only if unsupported | T | missing | P1 | No Kubernetes. |
| REQ-INT-247 | Resolve AKS uses federated managed identity; stores no Kubernetes token or secret | R | missing | P3 | No AKS. |
| REQ-INT-248 | Resolve Satellite on AKS uses one Kubernetes integration per cluster, unique user name | R | missing | P2 | No Kubernetes. One connection per cluster (038). |
| REQ-INT-249 | Resolve Satellite on ECS reads ingest token from Secrets Manager with scoped IAM role | R | missing | P3 | No ECS. Deploy target is a VM. |
| REQ-INT-250 | Satellite on ECS exposes /live on port 13131 that returns 200 when healthy | R | partial | P2 | Docker healthchecks exist for demo, connector, standin, e2e (compose files). No HTTP health endpoint pattern. |
| REQ-INT-251 | Resolve Temporal commands run from Satellite in every mode, including Cloud | R | missing | P2 | No Temporal. |
| REQ-INT-252 | Temporal API key and mTLS certificate cannot both be set on one connection | R | missing | P2 | No Temporal. |
| REQ-INT-253 | Resolve DNS Tap receives DNS logs on TCP 4444 from CoreDNS | R | n/a | - | Vendor DNS log tap. Cinipal has no DNS source. |
| REQ-INT-254 | Traversal Azure Resource Manager creates no credential in customer tenant | T | missing | P3 | No Azure. Keep the rule if Azure is added. |
| REQ-INT-255 | Connector Kubernetes validates API server certificate with connector upstream trust | T | missing | P2 | No Kubernetes. |
| REQ-INT-256 | Traversal PrivateLink offers api, app, edge and ingest endpoint services | T | n/a | - | Vendor SaaS network endpoints. Cinipal is single host. |
| REQ-INT-257 | Traversal egress IP lists do not apply to single-tenant SaaS or BYOC | T | n/a | - | Vendor SaaS egress detail. Cinipal has no SaaS. |
| REQ-INT-258 | Resolve SAML ACS and SP entity ID set to vendor's own app host | R | missing | P3 | No SAML. Cinipal would use its own URLs. |
| REQ-INT-259 | Resolve SAML email claim maps to primary email address | R,T | missing | P3 | No SSO. |
| REQ-INT-260 | Resolve provisions users just in time at first login unless enforcement on | R | missing | P3 | No users; Slack identity only. |
| REQ-INT-261 | Resolve SCIM accepts only configured email domains, matched exactly | R | missing | P3 | No SCIM. |
| REQ-INT-262 | Resolve SCIM /Users filters only userName eq; /Groups displayName or externalId eq | R | missing | P3 | No SCIM. |
| REQ-INT-263 | Resolve SCIM lists 100 items per page by default, at most 200 | R | missing | P3 | No SCIM. |
| REQ-INT-264 | Resolve SCIM token rotation keeps old token 24 h; revocation immediate | R | missing | P3 | No SCIM. |
| REQ-INT-265 | Resolve SCIM on Entra maps userName to mail; refuses empty mail | R | missing | P3 | No SCIM. |
| REQ-INT-266 | SCIM deactivation freezes account, ends sessions, keeps record | R | missing | P3 | No users or sessions. |
| REQ-INT-267 | Sign-in enforcement shows changes before enabling; refuses stale comparison | R | missing | P3 | No sign-in enforcement. |
| REQ-INT-268 | Sign-in enforcement not enabled while sync unhealthy or when it removes every admin | R | missing | P3 | No SSO. |
| REQ-INT-269 | Linking a team to a group replaces members; needs team or org admin | R | missing | P3 | No teams or groups. |
| REQ-INT-270 | Team admin cannot link a group that would remove their own admin role | R | missing | P3 | No teams. |
| REQ-INT-271 | Organisation-wide team cannot be linked to a group | R | missing | P3 | No teams. |
| REQ-INT-272 | On-call group members matched to users by case-insensitive email | R | missing | P2 | No users or on-call groups. Needs user table (roles, P1). |
| REQ-INT-273 | Invite-only org issues one-time invite code consumed on first use | T | missing | P3 | No invites. |
| REQ-INT-274 | Domain-based org admits users with a registered email domain | T | missing | P3 | No domain admission. |
| REQ-INT-275 | SSO for Okta or Entra refuses users not assigned to the application | T | missing | P3 | No SSO. |
| REQ-INT-276 | Entra sign-in requires admin consent for the app registration | T | missing | P3 | No Entra. |
| REQ-INT-277 | Browser sign-in uses OIDC with PKCE, short-lived tokens and HTTPS-only cookies | T | missing | P0 | No web app and no sign-in. Build in web app shell (P0). |
| REQ-INT-278 | Restricted connection usable only by selected users, groups, service accounts; at least one | T | missing | P1 | No connection ACL. Needed before approver checks (066). |
| REQ-INT-279 | New connection defaults to Open access | T | missing | P1 | No connection access model. Set default in 278 design. |
| REQ-INT-280 | Only org admins change which users and service accounts may use a connection | T | missing | P1 | No roles (P1). |
| REQ-INT-281 | Workers and auto investigations use restricted connections only when service accounts granted | T | missing | P2 | No service accounts. |
| REQ-INT-282 | Investigation leaves out any connection the initiating user cannot use | T | missing | P1 | Agent gets all fixed sources; no per-user filtering. |
| REQ-INT-283 | Service account created and rotated by org admin; activity reviewable for 7 days | T | missing | P2 | No service accounts. |
| REQ-INT-284 | Team override disables an integration for one team; its tools unusable there | R | missing | P1 | No teams or overrides. Part of policy resolution (043). |
| REQ-INT-285 | Audit Logs API records kept for 30 days | R | missing | P1 | No audit table; events.jsonl has no retention rule. Add audit table with 30-day retention. |
| REQ-INT-286 | Action History proposal ID equals action_id of the matching audit event | R | partial | P1 | Connector generates proposal id, sends it as X-Proposal-Id and records it in events.jsonl; demo keeps it in its audit list (demo/app/faults.py). No shared action_id. |
| REQ-INT-287 | Integration create, update and delete events record id, name, type and creator | T | missing | P1 | No integration CRUD. Add audit events when connections exist. |
| REQ-INT-288 | Event log API returns at most 100 events per minute | T | missing | P2 | GET :8070/events exists with no rate limit. Add cap. |
| REQ-INT-289 | Resolve Standard plan limits 5 integrations and 100 users; Enterprise unlimited | R | n/a | - | Commercial plan limits. Cinipal is single tenant with no plans. |
| REQ-INT-290 | Chat limits per user, bot and organisation per minute | R | missing | P2 | Only outbound retry on Slack rate limits (10 s, then 30 s). No inbound limits. |
| REQ-INT-291 | Triage investigations have separate hourly and daily budgets from deep investigations | R | missing | P1 | No budgets. Add metering with two investigation classes. |
| REQ-INT-292 | Traversal usage limits set by org admins under Settings > Usage | T | missing | P1 | No usage limits or settings. Metering (P1). |
| REQ-INT-293 | Traversal connector caps request body at 32 MB; response 32 MB (256 MB decoded) | T | missing | P2 | No connector size caps. Add in gateway. |
| REQ-INT-294 | Traversal MCP tool call timeout 30,000 ms by default | T | missing | P1 | No MCP client (164). |
| REQ-INT-295 | Honeycomb Max Dependencies 1 to 64,000, default 10,000 | R | n/a | - | Honeycomb-specific world-model setting. Not applicable until Honeycomb exists. |
| REQ-INT-296 | Athena workgroup needs a default result S3 location before queries | R | missing | P3 | No Athena. |
| REQ-INT-297 | Chat investigation uses identity of the person who sent the message | T | missing | P1 | Mention turns run without the sender identity; only approvals record a Slack user id. Pass requester into turns. |
| REQ-INT-298 | Auto-triggered channel investigation uses Chat service account by default | T | partial | P1 | Auto investigate runs under the implicit connector identity. No named service account object. |
| REQ-INT-299 | Investigation via API or MCP uses identity of the API key owner | T | missing | P1 | No API. Depends on 173 and 175. |
| REQ-INT-300 | Slack or Teams approval card shows exact change and reason; one click runs it | R | partial | P1 | Fix message shows root cause and fix with Approve and Deny (messages.py fix_proposal_message); one click runs (flow.py execute). Check the card states the reason and exact params. |
| REQ-INT-301 | Approval from Slack needs a confirmed chat account; unconfirmed gets web link | T | missing | P1 | Any non-bot Slack user can approve (CLAUDE.md). No account linking. |
| REQ-INT-302 | Approval requests visible to requester and approver in Activity or Action History | R,T | missing | P1 | No Activity view. Only events.jsonl and the demo /admin/audit list. |
