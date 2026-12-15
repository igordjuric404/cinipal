# Gap map: Deployment, networking, secrets, redaction, data handling, encryption, compliance and sandboxing

Source: `docs/product/spec/02-deployment-data-security.md`, Part D (REQ-DEP-001 to REQ-DEP-233, 233 requirements, tags R = Resolve, T = Traversal). Cinipal state checked against the repo at HEAD (`main`), using `connector/`, `agent/`, `demo/`, `standin/`, `deploy/`, the compose files and `CLAUDE.md`.

Method: every Part D line has one row below. Status and priority are my judgement from the code and config cited in each row. The n/a rows are vendor-specific architecture (Resolve Satellite, Traversal Connector and Processor internals, Azure, Athena, Splunk, Trust Center pages) or vendor facts, and each says why. Re-check any row before using it in a plan.

## Summary

| Status | P0 | P1 | P2 | P3 | Total |
|---|---:|---:|---:|---:|---:|
| have | - | - | - | - | 4 |
| partial | 8 | 16 | 24 | 2 | 50 |
| missing | 7 | 23 | 61 | 34 | 125 |
| n/a | - | - | - | - | 54 |
| **Total** | **15** | **39** | **85** | **36** | **233** |

Priority counts apply to partial and missing rows only (175 rows): P0 15, P1 39, P2 85, P3 36.

The four "have" rows: REQ-DEP-006 (no vendor backend, no standing vendor access), REQ-DEP-181 (agent holds no write credentials), REQ-DEP-184 (one proposal, one fixed action), REQ-DEP-231 (no remote config). Each is a boundary to keep, not a feature to extend.

## Top gaps

In build order. Items 1 to 7 are the P0 base; everything after depends on them. Priorities follow the brief.

1. **Postgres state layer (P0).** Replace `events.jsonl` (`connector/app/eventlog.py`) and the in-memory pending proposals (`connector/app/flow.py`) with Postgres. Tables: `incidents`, `proposals` (status, expires_at, approver_id, proposal_id as UUID), `audit_events` (event_id UUID, actor, action, decision, result), `connections`, `api_keys`, `roles`. Unblocks REQ-DEP-019, 126, 150, 187, 205 and proposals that survive a restart.
2. **Policy engine (P0).** Turn the `FIX_ACTIONS` table (`connector/app/messages.py`) into a `policies` table: agent, action, class (blocked, needs_approval, always_allow). Check it when a proposal is created, when Approve is clicked and again just before the `POST /admin/fix/...` call (`connector/app/flow.py` around lines 331-366). Covers REQ-DEP-182, 183, 202, 203.
3. **Approver roles and proposal expiry (P0).** Today any non-bot Slack user can click Approve (CLAUDE.md gotchas; `flow.py` `on_approve`). Require a role lookup on the approver, add `expires_at` on proposals, and record approver and time in `proposals`. Covers REQ-DEP-150, 187, 230 (per-connection part later).
4. **Credential vault and injection proxy (P0).** New encrypted `secrets` table (envelope encryption; master key from a root-owned file or KMS, never in .env). The connector injects secrets into outbound requests (the `$.load` idea), so the agent never sees a value. Move SLACK_*, CLAUDE_CODE_OAUTH_TOKEN and the fix-call credentials out of `.env`. Covers REQ-DEP-089, 090, 093, 094, 083, 084, 098, 099, 100.
5. **Web app shell with auth (P0).** New `web/` service behind a TLS reverse proxy (new `edge/` with Caddy, TLS 1.3). Sessions with PKCE, Secure + SameSite=Strict cookies, CSRF tokens on POST. Roles admin, approver, viewer. Adds the admin-only Action History (`GET /admin/audit` in `demo/app/main.py` is open today). Covers REQ-DEP-167, 200, 011 later.
6. **Encryption at rest and in transit (P0).** Encrypt the Docker volumes (`connector-data`, `cinipal-kb`, `standin-data`) or the host disk, and the Postgres data. Put TLS in front of every published port in place of the 127.0.0.1-only binds (`connector/compose.yml`, `demo/compose.yml`, `standin/compose.yml`). Covers REQ-DEP-160, 161, 162, 163, 165, 007.
7. **Audit log with retention and paged API (P1, but needed by 1 and 5).** Append-only `audit_events` with 30-day retention job; `GET /audit?start=&end=&limit=&end_before=` with the 7-day range and 1 to 1000 page limits. Replace `GET :8070/events` (`connector/app/main.py:126`). Covers REQ-DEP-124, 125, 126, 205, 065, 066, 127, 128.
8. **Redaction at the data-access boundary (P2, high impact).** Raw Loki and Prometheus results go to the Claude model unredacted (`agent/bin/cinipal-logs`, `agent/bin/cinipal-metrics`). Add a redaction filter in those helpers, driven by a rules file that fails closed (REQ-DEP-101, 114, 118). Start with the 10 PII families and field-name rules (REQ-DEP-102 to 107, 109).
9. **Agent container hardening (P1, quick win).** Add `USER` lines to the connector, standin and demo Dockerfiles (only `agent/Dockerfile` has one). In all compose files set `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, `read_only: true` where possible, and memory and CPU limits. Covers REQ-DEP-018, 020, 201, 217.
10. **Stop and drain for in-flight turns (P1).** On SIGTERM wait for in-flight turns; add a stop control that kills the turn's container by name (`connector/app/agent.py`, `flow.py`). Covers REQ-DEP-038, 206, 207 and 208 when sub-agents come.
11. **Connections model with admin-only destinations (P1).** New `connections` table: kind, endpoint, scopes text, write flag (default off), allowed users and groups. Stop reading LOKI_URL and FIX endpoints from fixed env and code. Covers REQ-DEP-073, 218, 219, 221, 228, 232.
12. **Egress control (P1 to P2).** One explicit allowlist per container, enforced by a forward proxy (CONNECT, `HTTPS_PROXY`, no TLS interception, redirects off). Add a CA bundle mount for `UPSTREAM_TLS`-style trust. Files: `agent/compose.yml`, `connector/compose.yml`, new `proxy/`. Covers REQ-DEP-064, 069, 070, 071, 072, 074, 077.
13. **Model provider interface and per-task model (P2).** Put the `claude` call behind a provider in `agent/bin/cinipal-agent` (today it is hard-wired, with `AGENT_MODEL` global). Per-task choice in config, and a Bedrock or private-gateway option for BYOC. Covers REQ-DEP-152, 154, 159, 155, 156.
14. **Data-use and privacy package (P1 to P3, cheap).** Written data-use statement (no cross-customer training, Slack data use), DPA, sub-processor list (Anthropic, Slack), GDPR role text. Write it before the first outside pilot. Covers REQ-DEP-142, 143, 144, 146, 151, 176, 177.
15. **Service accounts and API keys (P1).** Keys shown once, stored hashed, revocable, never reused (`api_keys` table, `web/` routes). Needed before any REST or MCP surface. Covers REQ-DEP-098, 099, 100.
16. **Kubernetes integration with a read-only verb allowlist (P1).** When built: a read-only ServiceAccount (get, list, watch only), no secrets, no pods/exec, no wildcards, cert check from the vault. Add to `connections`. Covers REQ-DEP-021, 081, 213, 022, 023.
17. **In-network gateway (P2, XL, only when private sources are needed).** Outbound-only mTLS tunnel to a broker, P-256 connector keys, connector ID header, heartbeat table with Offline status, drain on stop. Covers REQ-DEP-030 to 036, 038, 045, 061, 082, 164, 166, 171.
18. **Supply chain and packaging (P2).** Cosign signing and SBOM in `.github/workflows/ci.yml`, pinned image tags, a Helm chart for the stack, `/readyz` next to `/healthz`. Covers REQ-DEP-012, 027, 028, 039, 041, 042, 172.
19. **GitHub integration: read-only first, then approver-attributed writes (P1 read, P2 write).** Read through the API, no clones, snippets only. Writes only with the approver's connected token (encrypted, 8 hours, no refresh). Covers REQ-DEP-130, 170, 185, 186, 188, 189, 210, 211, 212, 220.
20. **Dedicated and BYOC deployment (P2 to P3, after 1 to 6).** Per-deployment keys, dedicated domain, single-tenant SSO, Terraform for an AWS account with IMDSv2 and private subnets, operator access via AssumeRole with audit. Covers REQ-DEP-002, 003, 005, 009, 010, 075, 076, 222 to 227.

## Epics

| # | Epic | Goal | REQ ids | Depends on | Size |
|---|---|---|---|---|---|
| E1 | Policy, approvals and action history | Policy table, approver checks, re-check before run, proposal state in Postgres | REQ-DEP-150, REQ-DEP-182, REQ-DEP-183, REQ-DEP-187, REQ-DEP-200, REQ-DEP-202, REQ-DEP-203, REQ-DEP-204 | E3 (roles), state layer (top gap 1) | L |
| E2 | Credential vault and injection | Encrypted secrets, injection so the agent never sees values, per-secret rules, revocation | REQ-DEP-083, REQ-DEP-084, REQ-DEP-089, REQ-DEP-090, REQ-DEP-093, REQ-DEP-094, REQ-DEP-096, REQ-DEP-097, REQ-DEP-098, REQ-DEP-099, REQ-DEP-100 | E5 (encryption) | L |
| E3 | Web app shell, auth and roles | Web app with SSO-ready login, PKCE, cookies, CSRF, roles, TLS edge | REQ-DEP-011, REQ-DEP-167, REQ-DEP-214 | none | L |
| E4 | Audit log, retention and telemetry | Append-only audit with retention, paged audit API, egress audit, no-customer-data usage counts | REQ-DEP-065, REQ-DEP-066, REQ-DEP-124, REQ-DEP-125, REQ-DEP-126, REQ-DEP-127, REQ-DEP-128, REQ-DEP-138, REQ-DEP-205 | state layer (top gap 1) | M |
| E5 | Encryption, TLS and egress control | Encrypted volumes and DB, TLS everywhere, proxy with allowlist, CA trust | REQ-DEP-007, REQ-DEP-064, REQ-DEP-069, REQ-DEP-070, REQ-DEP-071, REQ-DEP-072, REQ-DEP-074, REQ-DEP-077, REQ-DEP-160, REQ-DEP-161, REQ-DEP-162, REQ-DEP-163, REQ-DEP-165 | none | L |
| E6 | Redaction layer | Rules file, PII and field-name redaction at the data boundary, fail-closed reloads | REQ-DEP-101, REQ-DEP-102, REQ-DEP-103, REQ-DEP-104, REQ-DEP-105, REQ-DEP-106, REQ-DEP-107, REQ-DEP-109, REQ-DEP-110, REQ-DEP-111, REQ-DEP-112, REQ-DEP-113, REQ-DEP-114, REQ-DEP-115, REQ-DEP-116, REQ-DEP-117, REQ-DEP-118, REQ-DEP-119, REQ-DEP-122, REQ-DEP-123, REQ-DEP-149 | E5 (config trust) | M |
| E7 | Data-use, model and privacy policy | Provider interface, per-task model, ZDR, data-use and DPA artifacts | REQ-DEP-139, REQ-DEP-141, REQ-DEP-142, REQ-DEP-143, REQ-DEP-144, REQ-DEP-145, REQ-DEP-146, REQ-DEP-151, REQ-DEP-152, REQ-DEP-153, REQ-DEP-154, REQ-DEP-155, REQ-DEP-156, REQ-DEP-159, REQ-DEP-176, REQ-DEP-177 | none (provider code depends on nothing) | M |
| E8 | Connections and access scopes | Admin-managed connections, read-only default, write flags, per-connection users and groups | REQ-DEP-073, REQ-DEP-218, REQ-DEP-219, REQ-DEP-221, REQ-DEP-228, REQ-DEP-230, REQ-DEP-232 | E3 (roles), E2 | M |
| E9 | In-network gateway, Helm and packaging | Outbound mTLS gateway, gateway identity and heartbeat, Helm chart, image signing, probes, non-root | REQ-DEP-012, REQ-DEP-017, REQ-DEP-018, REQ-DEP-019, REQ-DEP-020, REQ-DEP-021, REQ-DEP-022, REQ-DEP-023, REQ-DEP-026, REQ-DEP-027, REQ-DEP-028, REQ-DEP-030, REQ-DEP-031, REQ-DEP-032, REQ-DEP-033, REQ-DEP-034, REQ-DEP-035, REQ-DEP-036, REQ-DEP-038, REQ-DEP-039, REQ-DEP-041, REQ-DEP-042, REQ-DEP-043, REQ-DEP-045, REQ-DEP-049, REQ-DEP-052, REQ-DEP-057, REQ-DEP-061, REQ-DEP-082, REQ-DEP-095, REQ-DEP-164, REQ-DEP-166, REQ-DEP-171, REQ-DEP-172 | E2, E5, E4 | XL |
| E10 | Dedicated and BYOC deployment | Single-tenant domain and keys, BYOC AWS account, private networking, operator access | REQ-DEP-001, REQ-DEP-002, REQ-DEP-003, REQ-DEP-005, REQ-DEP-009, REQ-DEP-010, REQ-DEP-013, REQ-DEP-014, REQ-DEP-075, REQ-DEP-076, REQ-DEP-222, REQ-DEP-223, REQ-DEP-224, REQ-DEP-225, REQ-DEP-226, REQ-DEP-227 | E3, E5, E9 | XL |
| E11 | Integration writes and sources (GitHub, AWS, Kubernetes, Teams, others) | Read-first integrations, approver-attributed writes, K8s read-only, AWS command rules | REQ-DEP-068, REQ-DEP-091, REQ-DEP-092, REQ-DEP-081, REQ-DEP-140, REQ-DEP-130, REQ-DEP-147, REQ-DEP-148, REQ-DEP-170, REQ-DEP-185, REQ-DEP-186, REQ-DEP-188, REQ-DEP-189, REQ-DEP-190, REQ-DEP-191, REQ-DEP-192, REQ-DEP-193, REQ-DEP-194, REQ-DEP-195, REQ-DEP-196, REQ-DEP-197, REQ-DEP-198, REQ-DEP-199, REQ-DEP-210, REQ-DEP-211, REQ-DEP-212, REQ-DEP-213, REQ-DEP-220, REQ-DEP-229 | E1, E2, E8 | L |
| E12 | Agent sandbox and isolation | Per-turn sandbox, distinct agent identities, RBAC per worker, stop and cancel, retry clean-up, injection defences | REQ-DEP-180, REQ-DEP-201, REQ-DEP-206, REQ-DEP-207, REQ-DEP-208, REQ-DEP-209, REQ-DEP-215, REQ-DEP-217 | E1, E2 | M |

## Full table

Columns: requirement id, requirement (shortened), source R or T, status, priority, and the Cinipal file or what to build.

| REQ id | requirement (shortened) | R/T | status | prio | notes / Cinipal file or what to build |
|---|---|---|---|---|---|
| REQ-DEP-001 | Multi-tenant SaaS deployment hosted in vendor cloud | R,T | missing | P3 | No hosted service; single-tenant compose and VM only (Makefile, deploy/). Needs tenant_id on every table and a hosted control plane. |
| REQ-DEP-002 | Single-tenant deployment in vendor-operated dedicated account | R,T | partial | P2 | Single tenant on one VM via `make deploy` (deploy/deploy.sh, docs/deploy.md). No vendor-operated account, provisioning or dedicated domain. |
| REQ-DEP-003 | Bring-your-own-cloud deployment inside customer AWS organization | T | missing | P3 | Nothing cloud-specific in repo. Needs Terraform or CloudFormation for dedicated account, VPC and roles (see REQ-DEP-075). |
| REQ-DEP-004 | BYOC limited to AWS | T | n/a | - | Traversal's own cloud limit. Cinipal's cloud is not chosen; decide when BYOC is planned. |
| REQ-DEP-005 | Content stays in customer VPC, vendor-managed | R | partial | P2 | All data stays on the customer VM (compose stack). Only Claude model calls leave (agent/bin/cinipal-agent). No vendor-managed layer. |
| REQ-DEP-006 | No standing vendor access ("customer managed") | R | have | - | No vendor backend exists; the only outbound call is to Anthropic. Keep it that way: no phone-home (no telemetry code found). |
| REQ-DEP-007 | Dedicated encryption keys per single-tenant or BYOC deployment | R,T | missing | P2 | No encryption keys at all (see REQ-DEP-160). Add a per-deployment key, held in the secrets store (new). |
| REQ-DEP-008 | Customer-managed keys only on Custom plan | R | n/a | - | Resolve commercial plan rule. Nothing to build until a plan model exists. |
| REQ-DEP-009 | Dedicated domain, delegable to vendor | T | missing | P3 | All ports bind 127.0.0.1 (connector/compose.yml, demo/compose.yml, standin/compose.yml). No domain, no reverse proxy, no TLS. |
| REQ-DEP-010 | Dedicated API endpoint, not multi-tenant base URL | T | missing | P3 | No public API. Connector HTTP API on 127.0.0.1:8070 (connector/app/main.py). Needs an API gateway per tenant. |
| REQ-DEP-011 | Single-tenant SaaS requires SSO sign-in | T | missing | P3 | No web app and no login. Only Slack identity (connector/app/flow.py). Needs SSO (OIDC or SAML) in the web app shell. |
| REQ-DEP-012 | Satellite-style gateway deployable on Kubernetes via Helm | R | missing | P2 | Compose only, no chart (no Helm file in repo). Build a Helm chart for connector, agent runner and the Grafana stack. |
| REQ-DEP-013 | Gateway deployable on AKS with Entra Workload Identity | R | missing | P3 | Azure-specific. No AKS path. Add only when an Azure customer needs it. |
| REQ-DEP-014 | Gateway deployable on ECS Fargate from CloudFormation | R | missing | P3 | AWS-specific. No CloudFormation template in repo. |
| REQ-DEP-015 | CDK8s install path wrapping the same Helm chart | R | n/a | - | Vendor's install tooling choice. Not needed unless the Helm chart (REQ-DEP-012) exists. |
| REQ-DEP-016 | Gateway as StatefulSet with PVC templates off by default | R | n/a | - | Kubernetes detail of Resolve's gateway. Cinipal's analogue: named volumes in compose (connector-data, cinipal-kb). |
| REQ-DEP-017 | Gateway replicas do not coordinate; backend load-balances | R | missing | P2 | Cinipal is one replica. Replicas need shared state (Postgres) and a stateless connector first (P0). |
| REQ-DEP-018 | Gateway minimum 1 CPU and 8 GB | R | missing | P3 | No sizing spec and no resource limits in any compose file. Document a sizing table and set limits. |
| REQ-DEP-019 | Gateway keeps working data in memory, storage only for images and repos | R | partial | P2 | Pending fix proposals are in memory (connector/app/flow.py). Events and KB use volumes (connector/app/eventlog.py). No rule on what is kept in memory. |
| REQ-DEP-020 | Gateway runs non-root UID 1000, no escalation, all caps dropped | R | partial | P1 | Agent image runs as USER agent (agent/Dockerfile:35). Connector, demo and standin Dockerfiles have no USER line, so they run as root. No cap_drop or no-new-privileges in compose. |
| REQ-DEP-021 | Gateway reads Kubernetes API with get, list, watch only | R | missing | P1 | No Kubernetes integration yet. When added: read-only ServiceAccount, verbs limited to get, list, watch. |
| REQ-DEP-022 | K8s CRD ingestion limited to a fixed set; others need enablement | R | missing | P3 | No K8s integration. Vendor-specific CRD list (Argo Rollouts, Istio). Make it an allowlist in the K8s connector when built. |
| REQ-DEP-023 | One gateway connects to many clusters via kubeconfig secret | R | missing | P2 | No K8s integration and no secrets store. Needs per-cluster credentials in the vault (REQ-DEP-093 area). |
| REQ-DEP-024 | AKS kubeconfig uses unique user name and kubelogin server ID | R | n/a | - | Azure AKS auth detail. Applies only if an AKS integration is built (REQ-DEP-013). |
| REQ-DEP-025 | On AKS the gateway holds no token, client secret or cert | R | n/a | - | Azure Workload Identity detail. Same condition as REQ-DEP-013. |
| REQ-DEP-026 | ECS task role reads only secrets under one prefix | R | missing | P2 | No AWS secrets integration. General rule to adopt: scope every secret read to one prefix in the vault. |
| REQ-DEP-027 | Liveness endpoint on port 13131 at /live returns 200 | R | partial | P2 | Health endpoints exist: connector /healthz on 8070 (connector/app/main.py), demo and standin /healthz. No /live, no /readyz, no shared port standard. |
| REQ-DEP-028 | Rolling upgrade and rollback with helm upgrade or rollback | R | partial | P2 | `make deploy` re-copies HEAD and restarts (deploy/deploy.sh). No versioned release and no rollback command. |
| REQ-DEP-029 | Version-gated features exposed only from listed minimum versions | R | n/a | - | Resolve's own release gating. Cinipal has no feature-version table. Use feature flags when a gateway exists. |
| REQ-DEP-030 | Gateway opens persistent outbound mTLS tunnel, no inbound rules | T | partial | P2 | Slack Socket Mode is already outbound-only (connector/app/main.py). No tunnel to a vendor edge and no mTLS. |
| REQ-DEP-031 | Connector listens on no external port except health check | T | partial | P2 | Connector serves /events, /healthz and the test hook /test/slack-action on 8070 (connector/app/main.py:115-130). Only loopback-bound. Needs a split of health vs admin API. |
| REQ-DEP-032 | Connector CSR uses NIST P-256 EC key; RSA rejected | T | missing | P2 | No connector identity or certificates. Build when the in-network gateway exists. |
| REQ-DEP-033 | CSR with empty subject, one SPIFFE SAN, SHA-2 signature | T | missing | P2 | No certificate issuance. Same condition as REQ-DEP-032. |
| REQ-DEP-034 | Connector cert valid one year, max two active certs | T | missing | P2 | No certificate lifecycle. Add an issuance table with expiry and a two-cert limit when gateway exists. |
| REQ-DEP-035 | Connector sends lower-case UUID connector ID on every request | T | missing | P2 | No gateway identity. Add a gateway_id UUID in the gateway table; send it on each request. |
| REQ-DEP-036 | Connector refuses start if telemetry endpoints not https | T | missing | P2 | No telemetry endpoints. Generic rule: refuse to start on insecure config (fail closed). |
| REQ-DEP-037 | Connector refuses start if termination grace below 16 s | T | n/a | - | Traversal config check. Cinipal's equivalent is a shutdown setting; see REQ-DEP-038. |
| REQ-DEP-038 | Connector drains for grace minus 15 s on stop | T | missing | P2 | No drain. On SIGTERM the single-worker queue (connector/app/flow.py) is not waited for. Add a drain that waits for in-flight turns. |
| REQ-DEP-039 | Helm chart defaults five replicas, PDB 25%, OTLP on 443 | T | missing | P2 | No Helm chart and no PDB. Part of the Helm chart work (REQ-DEP-012). |
| REQ-DEP-040 | Connector defaults two tunnels (max 8), 200 pipes, 100 streams | T | n/a | - | Traversal tunnel tuning values. No tunnel exists in Cinipal. |
| REQ-DEP-041 | Health at /healthz and /readyz on HTTP_PORT (default 8080) | T | partial | P1 | /healthz exists on 8070 (connector/app/main.py). No /readyz (no check that Slack and Loki are reachable). |
| REQ-DEP-042 | Images signed with Cosign, with SBOM and provenance | T | missing | P2 | CI builds and runs lint and tests only (.github/workflows/ci.yml). No signing, SBOM or provenance. |
| REQ-DEP-043 | Processor ingests log data only, via HTTP, OTLP and HEC | T | missing | P2 | Cinipal reads Loki and never ingests. A log ingest gateway would be new. Keep ingest and read paths separate. |
| REQ-DEP-044 | Processor install needs existing namespace, not created | T | n/a | - | Helm install detail of Traversal's Processor. No equivalent. |
| REQ-DEP-045 | Processor shows Offline after 15 min with no health report | T | missing | P2 | No gateway heartbeat. Add a heartbeat table and an offline status in the console. |
| REQ-DEP-046 | Processor needs deploymentId to fetch dynamic config | T | n/a | - | Traversal's Processor config model. Cinipal has no remote config (REQ-DEP-231). |
| REQ-DEP-047 | Failed first config fetch is fatal (crash loop) | T | n/a | - | Traversal Processor startup policy. Cinipal reads only local env. |
| REQ-DEP-048 | Processor accepts exactly one mTLS credential source | T | n/a | - | Processor-specific config rule. Revisit with mTLS (REQ-DEP-171). |
| REQ-DEP-049 | Processor defaults to ClusterIP service, no Ingress | T | partial | P2 | Ports bind 127.0.0.1 (compose files). No ingress exists and no service model. |
| REQ-DEP-050 | Processor size presets normal and large with throughput figures | T | n/a | - | Traversal Processor sizing. Cinipal's log volume is not measured. |
| REQ-DEP-051 | Field statistics only at image 0.9.0+, hourly, memory capped | T | n/a | - | Traversal Processor feature. No field statistics in Cinipal. |
| REQ-DEP-052 | Processor telemetry goes through a buffering, retrying forwarder | T | missing | P2 | No telemetry forwarder. Connector retries only Slack calls (connector/app/flow.py:145). |
| REQ-DEP-053 | Processor rejects HEC batches over 10,000 events with 413 | T | n/a | - | Splunk HEC detail. No HEC endpoint in Cinipal. |
| REQ-DEP-054 | HEC endpoint has no token check; restrict by network | T | n/a | - | Splunk HEC detail. Cinipal has no HEC endpoint. |
| REQ-DEP-055 | Processor rejects Splunk raw and ack endpoints with 404 | T | n/a | - | Splunk HEC detail. No HEC endpoint. |
| REQ-DEP-056 | SQS ingestion from one credential route, chart 0.5.0+ | T | n/a | - | AWS SQS ingest detail. No SQS ingest in Cinipal (P3 long-tail if needed). |
| REQ-DEP-057 | Startup log names cert and key sources, never values | T | partial | P2 | Errors pass through redact() (connector/app/messages.py:37). No startup-log policy and no certs yet. |
| REQ-DEP-058 | PrivateLink exposes four endpoint services: api, app, edge, ingest | T | n/a | - | Traversal's AWS PrivateLink layout. Cinipal has no PrivateLink. Private endpoints belong in REQ-DEP-076. |
| REQ-DEP-059 | PrivateLink security groups allow 443 from listed CIDRs only | T | n/a | - | AWS PrivateLink detail. Applies only to a BYOC build on AWS. |
| REQ-DEP-060 | PrivateLink DNS resolves only in authorized VPCs | T | n/a | - | AWS PrivateLink detail. Same condition as REQ-DEP-059. |
| REQ-DEP-061 | Gateway-to-vendor traffic uses HTTP/2, TLS, token on every request | R | missing | P2 | No gateway and no vendor backend. Needed only with the in-network gateway (REQ-DEP-030). |
| REQ-DEP-062 | Gateway keeps long-lived streams open over 30 minutes | R | n/a | - | Resolve's gateway stream behaviour. Cinipal has no long-lived stream to a backend. |
| REQ-DEP-063 | Proxy that blocks long streams bypassed by vendor IP allowlist | R | n/a | - | Resolve's published IP range. Not applicable to Cinipal. |
| REQ-DEP-064 | Gateway enforces domainAllowList on every HTTP request | R | partial | P2 | Agent denies curl, wget and python in Bash (agent/bin/cinipal-agent deny list). The container still has network. No code-level domain allowlist. |
| REQ-DEP-065 | Audit each external HTTP call: method, URL, body, status, outcome | R | partial | P1 | events.jsonl logs turns and fix calls (connector/app/eventlog.py, flow.py). Outbound HTTP per call is not recorded. No "audit": true tag. |
| REQ-DEP-066 | Audit records never contain auth tokens from headers | R | partial | P1 | redact() covers token patterns and error text (connector/app/messages.py). Only applied to some event fields. Add a header-level filter for audit records. |
| REQ-DEP-067 | Collection interval changed only by vendor-side config change | R | n/a | - | Resolve gateway collection setting. Cinipal has no collection interval. |
| REQ-DEP-068 | DNS Tap receives DNS logs on TCP 4444 from CoreDNS | R | missing | P3 | Resolve DNS Tap feature. No DNS source in Cinipal. P3 long-tail if ever needed. |
| REQ-DEP-069 | Connector makes outbound calls only to controller and telemetry on 443 | T | partial | P2 | Outbound calls are to Slack, Loki, Prometheus, Claude and the fix endpoints. Not declared or enforced as one allowlist. |
| REQ-DEP-070 | Connector supports HTTP CONNECT forward proxy without TLS interception | T | missing | P2 | No proxy setting in connector or agent. Add HTTPS_PROXY support (Slack SDK and curl honour it). |
| REQ-DEP-071 | Upstream TLS verified by default (UPSTREAM_TLS_VERIFY=true) | T | partial | P2 | Defaults verify (curl in agent/bin/cinipal-logs, Slack SDK). No explicit setting. Loki is plain http on localhost. Document and pin it. |
| REQ-DEP-072 | Customer CA trusted in addition to system roots | T | missing | P2 | No custom CA setting. Add a CA bundle mount and env var to connector and agent images. |
| REQ-DEP-073 | Destination allowed only when an admin has configured it | T | missing | P1 | Destinations are fixed in env and code (LOKI_URL, FIX_ACTIONS in connector/app/messages.py). No admin-managed connection config. |
| REQ-DEP-074 | No redirects to destinations network controls disallow | T | partial | P2 | cinipal-logs and cinipal-metrics do not follow redirects (no curl -L). Connector HTTP clients have no redirect policy. |
| REQ-DEP-075 | BYOC in dedicated /20 VPC over three /22 private subnets | T | missing | P3 | No BYOC network code. Terraform or CloudFormation needed. |
| REQ-DEP-076 | BYOC inbound only via private network, no public inbound | T | partial | P3 | All ports bind loopback, so no public inbound today. No private endpoint layer (PrivateLink or VPC endpoint). |
| REQ-DEP-077 | BYOC egress allowlist for listed vendor, AWS, Slack and LLM domains | T | missing | P2 | No egress list is written down or enforced. Write the domain list (Slack, Anthropic, Loki image registry) and enforce at the network. |
| REQ-DEP-078 | SaaS allowlisting uses published IP lists, not permanent | T | n/a | - | Traversal's published IP lists. Cinipal is not a SaaS. |
| REQ-DEP-079 | No reliance on Kubernetes NetworkPolicy for hostname rules | T | n/a | - | Traversal design note. Cinipal has no Kubernetes deployment. Use proxy-level hostname rules if K8s is added. |
| REQ-DEP-080 | IMDS on connector EC2 hosts requires IMDSv2, hop limit 1 | T | n/a | - | EC2 instance setting. Apply only in a BYOC AWS build (REQ-DEP-075). |
| REQ-DEP-081 | Kubernetes API certificate validated with upstream trust config | T | missing | P1 | No Kubernetes integration. Add when built: verify API server cert with the CA from the vault. |
| REQ-DEP-082 | Non-internet-reachable integration connected through a connector | T | missing | P2 | No in-network connector. Data sources reachable only from the VM (Loki, Prometheus) are local. Needed for private SaaS sources. |
| REQ-DEP-083 | Production ingest tokens in a secret store, not inline values | R | partial | P1 | Secrets live in .env (gitignored, .env.example). Compose injects them as env (connector/compose.yml:9). No external secret manager. |
| REQ-DEP-084 | Raw integration secret values never leave customer infrastructure | R | partial | P2 | No integration secrets today: Loki and Prometheus are unauthenticated local services. Slack and Claude tokens go to their own vendors by design. Rule to keep in vault design. |
| REQ-DEP-085 | Integration defines not both secret and secretName | R | n/a | - | Resolve Satellite config schema. Cinipal has no integration config file. |
| REQ-DEP-086 | Integration with neither secret field has no runtime secrets | R | n/a | - | Resolve Satellite config rule. Cinipal has no integration config file. |
| REQ-DEP-087 | Grafana and Elasticsearch tokens under key "token" in K8s secret | R | n/a | - | Resolve secret key name. Cinipal's Grafana is unauthenticated locally. |
| REQ-DEP-088 | Secrets Store CSI tokens mounted at a fixed path, plain or JSON | R | n/a | - | Kubernetes CSI mount detail. Applies only with a K8s deployment. |
| REQ-DEP-089 | Sidecar injects secret into header placeholder; process never sees raw value | R | missing | P0 | No credential injection layer. Agent container holds its own Claude token in env (agent/bin/cinipal-agent). Build a tool gateway that injects secrets into requests (connector side). |
| REQ-DEP-090 | Secret key must match its placeholder name exactly | R | missing | P0 | Depends on the placeholder injection layer (REQ-DEP-089). Build with it. |
| REQ-DEP-091 | Git signing key stored under one key; removed first on disable | R | missing | P2 | No Git writes and no signing. Part of the GitHub write path (P2). |
| REQ-DEP-092 | Git signing stops before push if only one of key or email set | R | missing | P2 | No Git signing. Same as REQ-DEP-091. |
| REQ-DEP-093 | Integration API keys stored encrypted | R | missing | P0 | Cinipal stores secrets in plain .env. No encrypted store exists. Build an encrypted secrets table (envelope encryption, key from KMS or a local key file). |
| REQ-DEP-094 | Write credentials encrypted, used only by engine after approval | R | partial | P0 | The fix call is made by the connector after approval (connector/app/flow.py:361-366), not by the agent. Credentials are not encrypted and no separate write-credential store exists. |
| REQ-DEP-095 | Connector private keys generated on customer machine; only CSR uploaded | T | missing | P2 | No connector keys. Design with REQ-DEP-032. |
| REQ-DEP-096 | Processor mTLS private key kept out of env vars, mounted read-only | T | missing | P2 | No mTLS. Cinipal's tokens are in env vars today (connector/compose.yml). Move to read-only file mounts when vault lands. |
| REQ-DEP-097 | Startup and config logs never log credentials; proxies logged as set or unset | T | partial | P2 | Errors are redacted (connector/app/messages.py). No startup-config logging policy. Proxies not yet configurable. |
| REQ-DEP-098 | Service-account API keys shown in full only once at creation | T | missing | P1 | No API keys or service accounts. Build with the REST surface. |
| REQ-DEP-099 | Revoked service-account key stops permanently; account disable reversible | T | missing | P1 | No service accounts. Build revocation as a status column; never reuse keys. |
| REQ-DEP-100 | Customers can revoke every integration credential at any time | R,T | partial | P1 | Revocation happens outside the product: rotate the Slack app tokens and the Claude subscription token. No in-product revoke. |
| REQ-DEP-101 | Connector refuses to run unredacted if redaction rules invalid | T | missing | P2 | No redaction rules file. redact() is fixed code (connector/app/messages.py). Add a rules file that fails closed. |
| REQ-DEP-102 | Redaction covers logs, span attributes, metric names and label values | R | missing | P2 | Agent reads Loki and Prometheus raw (agent/bin/cinipal-logs, cinipal-metrics). No redaction on data read. |
| REQ-DEP-103 | Ten built-in PII regex families (email, phone, DOB, card, SSN and more) | R | missing | P2 | No PII patterns. redact() covers tokens only (connector/app/messages.py:33). |
| REQ-DEP-104 | Custom regex is case-sensitive JS; invalid pattern skipped and logged | R | missing | P2 | No custom regex support. Needed with the redaction rules file (REQ-DEP-101). |
| REQ-DEP-105 | Redacted matches replaced with the fixed marker | R | partial | P2 | Tokens are replaced with "[redacted]" (connector/app/messages.py:45). PII redaction does not exist. Pick one marker and use it everywhere. |
| REQ-DEP-106 | Field-name redaction matches whole dotted segments, case-insensitive | R | missing | P2 | No field-name redaction. Part of the redaction layer (REQ-DEP-102). |
| REQ-DEP-107 | Field-name redaction rejects JSON paths, allows only .* wildcard | R | missing | P2 | No field-name rules. Same layer as REQ-DEP-106. |
| REQ-DEP-108 | Field-name redaction requires gateway version 1.1.61+ | R | n/a | - | Resolve Satellite version gate. Not applicable. |
| REQ-DEP-109 | Redaction applied before data is sent to the model or cloud | R | missing | P2 | Raw Loki lines go to the Claude model unredacted (agent turns read via cinipal-logs). Add redaction in cinipal-logs and cinipal-metrics output. |
| REQ-DEP-110 | Datadog cloud masks values at configured JSON paths | R | missing | P2 | No Datadog integration (P1 integration). Generic JSON-path masking belongs in the redaction layer (REQ-DEP-109). |
| REQ-DEP-111 | Connector rules carry explicit type regex or regex-structured-data | T | missing | P2 | No Connector rules file. Adopt when REQ-DEP-101 lands; make type a required field. |
| REQ-DEP-112 | Connector rule hosts match whole hostname regex on request URL | T | missing | P2 | No host-scoped redaction. Needed only with a proxy connector (REQ-DEP-070). |
| REQ-DEP-113 | Rule with empty hosts list applies to every hostname | T | missing | P2 | Same as REQ-DEP-112. |
| REQ-DEP-114 | Connector refuses responses it cannot fully redact (non-text, SSE, partial) | T | missing | P2 | No response redaction and no refusal rule. Fail-closed rule for the redaction layer. |
| REQ-DEP-115 | Rules reload every 10 s, keep last valid, exit after three failures | T | missing | P2 | No rules reload. Build with the rules file (REQ-DEP-101). |
| REQ-DEP-116 | Structured-data rules run before regex rules on JSON | T | missing | P2 | No structured rules. Order matters in the redaction layer. |
| REQ-DEP-117 | Processor redaction applies to string and number values, not keys | T | missing | P2 | No Processor. Set the same rule in the redaction layer: values only, booleans and nulls unchanged. |
| REQ-DEP-118 | Invalid rule rejects whole config; pod keeps last good config | T | missing | P2 | No config validation for redaction rules. Build with REQ-DEP-101 and REQ-DEP-115. |
| REQ-DEP-119 | Processor rules refresh every 60 s plus jitter, no restart | T | missing | P3 | No dynamic rules. Vendor-side config pattern. Low priority. |
| REQ-DEP-120 | Processor redaction default replacement is [REDACTED] | T | n/a | - | Traversal default value. Cinipal already uses lowercase [redacted]; choose one marker (REQ-DEP-105). |
| REQ-DEP-121 | Processor rules reject a hosts key and type regex | T | n/a | - | Traversal Processor schema rule. Cinipal has no rules file yet. |
| REQ-DEP-122 | Query raw telemetry live; never persist raw logs, traces or metrics | R | partial | P2 | Queries are live (cinipal-logs and cinipal-metrics). But evidence excerpts with log lines are saved in events.jsonl and Slack messages. |
| REQ-DEP-123 | Cache investigation summaries only in customer-specific environments | R | partial | P2 | Summaries are stored per deployment (events.jsonl, KB incident notes). No cache policy written down. Single tenant so no cross-customer risk now. |
| REQ-DEP-124 | Keep audit events, including tool-permission events, 30 days | R | missing | P1 | events.jsonl is never pruned (connector/app/eventlog.py). No 30-day retention, no tool-permission events. |
| REQ-DEP-125 | Audit query range max 7 days, default 24 h, page 1 to 1000 | R | partial | P1 | GET :8070/events filters by channel only (connector/app/main.py:126). No range, no paging, no default window. |
| REQ-DEP-126 | Audit consumers page by end_before and dedupe by event_id | R | missing | P1 | Events have no event_id cursor or end_before paging. Add event_id (UUID) and cursor paging. |
| REQ-DEP-127 | Integration access logs only from the gateway, not the audit API | R | partial | P2 | Container logs via docker compose logs. Agent turns log stderr tail (connector/app/agent.py). No OTLP export. |
| REQ-DEP-128 | OTLP export of gateway logs needs logging flag and receiver URL | R | missing | P2 | OTLP only in demo/app/telemetry.py for orders-sync. Agent and connector have no OTLP export. |
| REQ-DEP-129 | Replica metadata retained 30 days after last observation | R | n/a | - | Resolve replica metadata. Cinipal has no replicas. |
| REQ-DEP-130 | Source code streamed from GitHub, never mirrored, except small snippets | R | missing | P1 | No GitHub integration. Build with read-only clone-free access (stream via API) and snippet-only storage. |
| REQ-DEP-131 | Feedback never converted to long-term memory automatically | R | n/a | - | Cinipal has no feedback buttons or memory (see gap brief: no feedback loop). Rule to keep when feedback is added. |
| REQ-DEP-132 | Customer data siloed; learning signals stripped before cross-customer reuse | R | n/a | - | No cross-customer reuse exists (single tenant). Applies when multi-tenant or shared learning is built. |
| REQ-DEP-133 | Connector does not store, cache or log request or response bodies | T | n/a | - | Traversal Connector rule. Cinipal has no body-proxy path. |
| REQ-DEP-134 | Connector telemetry has tunnel status and rates, no customer data | T | n/a | - | Traversal Connector telemetry. No connector telemetry exists. |
| REQ-DEP-135 | Processor field statistics send paths, counts and sketches, no values | T | n/a | - | Traversal Processor feature. Not in Cinipal. |
| REQ-DEP-136 | Processor telemetry contains counters and identifiers only | T | n/a | - | Traversal Processor telemetry. Not in Cinipal. |
| REQ-DEP-137 | Throughput logs contain rates and IPs, no content | T | n/a | - | Traversal throughput logs. Not in Cinipal. |
| REQ-DEP-138 | Usage telemetry never contains customer data | T | missing | P1 | No usage metering. Build metering as counts and IDs only (P1 metering item). |
| REQ-DEP-139 | BYOC keeps stored data in customer cloud; only system telemetry leaves | T | partial | P3 | Data stays on the customer VM today. No BYOC telemetry design and no telemetry leaves except Claude calls. |
| REQ-DEP-140 | In BYOC, alerts from in-environment telemetry still egress to PagerDuty | T | missing | P1 | PagerDuty egress rule. PagerDuty integration not built (P1 integration). |
| REQ-DEP-141 | Customer data used only for that customer's investigations | T | partial | P2 | Single tenant, data used only for that VM's incidents. No written purpose limit. Sub-processor is Anthropic (CLAUDE.md, agent/bin). |
| REQ-DEP-142 | No cross-customer training, model improvement or optimization on customer data | R,T | partial | P1 | Cinipal does not train models. No written statement. Add a data-use statement and a check that nothing exports incident data. |
| REQ-DEP-143 | Slack data used only for described features, not for model training | T | partial | P2 | Slack text reaches the agent (ask turn reads channel text per CLAUDE.md). No training by Cinipal. Written statement missing. |
| REQ-DEP-144 | GDPR roles: customer controller, vendor processor for customer data | T | missing | P3 | No privacy roles documented. Document in the DPA (REQ-DEP-146). |
| REQ-DEP-145 | EEA, Swiss and UK transfers rely on SCCs and UK addendum | T | missing | P3 | No transfer mechanism. Contract work, not code. |
| REQ-DEP-146 | DPA and sub-processor list published via Trust Center or support | T | missing | P3 | No DPA or sub-processor list. Sub-processors today: Anthropic, Slack. Write both. |
| REQ-DEP-147 | Teams group-chat worker visibility limited to members in hosted orgs | T | missing | P3 | Teams integration not built (Cinipal has no Teams). |
| REQ-DEP-148 | Notion access covers only pages shared with the integration | T | missing | P3 | Notion integration not built. Rule to keep when added. |
| REQ-DEP-149 | Processor redaction applies before logs leave customer network | T | missing | P2 | No Processor. Same gap as REQ-DEP-109 for log data leaving the VM. |
| REQ-DEP-150 | Record each requested action with request, decision, approver, result | R | partial | P0 | Events record fix approval with approver id and execution time (connector/app/flow.py:341, 402). No table for request and decision; approver is a raw Slack id. |
| REQ-DEP-151 | No training on one customer's data for other customers | R | partial | P1 | Cinipal does not train models or share data across customers. No written statement and no provider-side zero-retention check. |
| REQ-DEP-152 | Model selection configurable per alert rule, chat or task | R | partial | P2 | One global model: AGENT_MODEL env var, default sonnet (agent/bin/cinipal-agent). No per-rule, per-chat or per-task choice. |
| REQ-DEP-153 | Default LLM calls under zero-data-retention agreements | T | missing | P3 | Model runs on the Claude subscription token. No ZDR agreement. Contract work. |
| REQ-DEP-154 | BYOC lets customer choose inference: direct, private gateway or Bedrock | T | missing | P2 | Claude only, hard-wired in agent/bin/cinipal-agent. Add a provider interface with a config choice. |
| REQ-DEP-155 | BYOC requires Bedrock model access and quotas when Bedrock used | T | missing | P3 | No Bedrock path. Add with REQ-DEP-154. |
| REQ-DEP-156 | BYOM routes reasoning to self-hosted or customer-managed models | T | missing | P3 | No self-hosted model path. Add with the provider interface (REQ-DEP-154). |
| REQ-DEP-157 | Post-trained models served only to the customer whose data trained them | T | n/a | - | Traversal post-training feature. Cinipal does not post-train. |
| REQ-DEP-158 | Autoresearch never trains on one customer's data for another | T | n/a | - | Traversal research feature. Not in Cinipal. |
| REQ-DEP-159 | BYOC sends no inference to a vendor endpoint | T | missing | P2 | Inference goes to Anthropic, a vendor endpoint. Closes with the provider choice (REQ-DEP-154). |
| REQ-DEP-160 | Data encrypted at rest with AES-256 | R | missing | P0 | No application-level encryption. Data sits on Docker volumes (connector-data, cinipal-kb, standin-data). Encrypt the disk (LUKS or cloud KMS) and encrypt the Postgres store and secrets table. |
| REQ-DEP-161 | Data in transit TLS 1.2+ between environment, gateway and cloud | R | partial | P0 | HTTPS to Slack and Claude. Internal links are plain http on loopback (Loki, Prometheus, connector 8070). No TLS terminator for the web app. |
| REQ-DEP-162 | Single-tenant and BYOC encrypt data at rest with AES-256 | T | missing | P1 | Same as REQ-DEP-160 for dedicated deployments. |
| REQ-DEP-163 | Single-tenant and BYOC encrypt data in transit with TLS 1.3 | T | missing | P1 | No TLS between components. Add a reverse proxy with TLS 1.3 at the edge. |
| REQ-DEP-164 | Connector and Processor to single-tenant SaaS use mTLS by default | T | missing | P2 | No mTLS. Needed with the in-network gateway (REQ-DEP-030). |
| REQ-DEP-165 | Service-to-service traffic TLS-encrypted in single-tenant | T | missing | P1 | Internal services talk plain http (compose networks). Add TLS between web app, connector, Postgres and Loki. |
| REQ-DEP-166 | Connector and Processor certificate keys use NIST P-256 | T | missing | P2 | No certificate keys. Design with REQ-DEP-032. |
| REQ-DEP-167 | Browser sessions use PKCE, secure strict-same-site cookies, CSRF protection | T | missing | P0 | No web app and no browser sessions. Build the web app shell with these controls as the first item. |
| REQ-DEP-168 | Kubernetes secrets protected by etcd encryption or external manager | R | n/a | - | Kubernetes secret store detail. Applies only with K8s. The vault (REQ-DEP-093) covers the general need. |
| REQ-DEP-169 | Git volume encrypted at rest when EFS | R | n/a | - | AWS EFS detail. No Git volume in Cinipal. |
| REQ-DEP-170 | Approver GitHub user tokens encrypted, at most 8 hours, no refresh tokens | R | missing | P2 | No GitHub user tokens. Build with user-attributed GitHub writes (P2). |
| REQ-DEP-171 | mTLS client cert, key and CA accepted inline PEM or by file path | R | missing | P2 | No mTLS. Build with REQ-DEP-164. |
| REQ-DEP-172 | Connector and Processor images verifiable with Cosign | T | missing | P2 | No image signing. Same as REQ-DEP-042. |
| REQ-DEP-173 | Compliance statements separate SOC 2 Type II from GDPR and HIPAA alignment | R | n/a | - | Resolve's marketing and claim wording. Cinipal makes no compliance claims. Apply when Cinipal writes claims. |
| REQ-DEP-174 | Resolve states scope and date of its SOC 2 report | R | n/a | - | Resolve's own company fact. Not applicable to Cinipal. |
| REQ-DEP-175 | Traversal maintains SOC 2 Type II across all deployment options | T | n/a | - | Traversal's own attestation. Cinipal has no attestation. |
| REQ-DEP-176 | Business Associate Agreement before processing PHI | T | missing | P3 | No PHI handling process. Needed before any health customer; contract work plus Anthropic terms. |
| REQ-DEP-177 | Regular third-party penetration testing | T | missing | P3 | No pentest. Schedule one before any external customer. |
| REQ-DEP-178 | Compliance reports, DPA and sub-processor list on a Trust Center | T | n/a | - | Vendor Trust Center page. Cinipal has no public trust page. Document in REQ-DEP-146 instead. |
| REQ-DEP-179 | SOC 2 attests only to vendor environment, not to customer contract terms | T | n/a | - | Traversal's wording for customer documents. Apply when customer docs are written. |
| REQ-DEP-180 | Agents run in a sandboxed filesystem that persists and resumes | R | partial | P1 | Per-turn container with a per-channel session volume (cinipal-agent-state-<id>, agent/bin/cinipal-agent). No per-investigation sandbox policy and no standby resume. |
| REQ-DEP-181 | Write credentials never passed to the agent; engine uses them after approval | R | have | - | The agent container holds no Slack tokens and no fix endpoint. Fix calls run in the connector after Approve (connector/app/flow.py:361-366). Keep this boundary in the vault design. |
| REQ-DEP-182 | Each action classified Blocked, Needs approval or Always allow | R | partial | P0 | Fix actions are a fixed table, all approval-gated (connector/app/messages.py FIX_ACTIONS). Agent tools limited by deny rules. No per-action classification or Blocked state. |
| REQ-DEP-183 | Tool permission re-checked at approval and again before the run | R | missing | P0 | Approve checks only proposal state (connector/app/flow.py:331). No permission re-check at approve or before the call. Add a policy check at both points. |
| REQ-DEP-184 | Approval covers only the single change shown in the request | R | have | - | Each proposal carries one fixed action and one checked parameter, run once by proposal id (connector/app/flow.py:361-366, messages.py). |
| REQ-DEP-185 | No user-attributed write without connected GitHub; no shared-credential fallback | R | missing | P2 | GitHub-specific. No GitHub writes exist. Rule applies to the GitHub write path (P2). |
| REQ-DEP-186 | Write as approver only on github.com with the managed app | R | missing | P2 | GitHub-specific. No GitHub integration. |
| REQ-DEP-187 | Record requester and approver for each approved write | R | partial | P0 | Approver Slack id and execution time are stored (connector/app/flow.py:402). Requester is the agent turn, not a person. No DB record. |
| REQ-DEP-188 | GitHub write set to Always allow runs with shared credentials | R | missing | P2 | GitHub-specific. Not applicable until GitHub writes exist. |
| REQ-DEP-189 | GitHub App never merges code or changes repository settings | R | missing | P2 | Resolve GitHub App scope rule. Apply when a GitHub app is built. |
| REQ-DEP-190 | AWS writes run one command, once, in one region, with write role and policy | R | missing | P2 | AWS-specific. No AWS integration. Generic one-call rule is already met (REQ-DEP-184). |
| REQ-DEP-191 | AWS command rules: most specific match wins; tie goes to less permissive | R | missing | P2 | AWS rule engine detail. No AWS command rules. |
| REQ-DEP-192 | Destructive AWS command more permissive than its class only by exact rule | R | missing | P2 | AWS rule engine detail. Same as REQ-DEP-191. |
| REQ-DEP-193 | AWS connection without tool permissions runs no write commands | R | missing | P2 | AWS-specific. Generic default-deny is covered by REQ-DEP-182. |
| REQ-DEP-194 | Athena queries limited to SELECT, SHOW, DESCRIBE and EXPLAIN | R | missing | P3 | Athena-specific. No Athena source. Generic: queries read-only, which cinipal-logs already is (HTTP GET only). |
| REQ-DEP-195 | Athena queries cancelled at 60 s, 100 GB scanned or 1000 rows | R | partial | P2 | cinipal-logs caps --limit at 1000 and curl at 20 s (agent/bin/cinipal-logs). No scan cap. Athena itself not built. |
| REQ-DEP-196 | Athena IAM read-only except writing results to results bucket | R | missing | P3 | AWS Athena IAM detail. No Athena. |
| REQ-DEP-197 | Temporal writes only with allowWrites and listed namespaces | R | missing | P3 | Temporal integration not built (P3 long-tail). |
| REQ-DEP-198 | Teams message deletion needs approval for each deletion | R | missing | P3 | Teams integration not built. |
| REQ-DEP-199 | Teams channel reads limited to where app is installed and asker is member | R | missing | P3 | Teams integration not built. |
| REQ-DEP-200 | Action History visible only to administrators | R | missing | P1 | No roles or admins. GET :8070/events and /admin/audit are unauthenticated (connector/app/main.py, demo/app/main.py). Add roles (P1) and restrict. |
| REQ-DEP-201 | Every Worker sandboxed with isolated credentials and RBAC | T | partial | P0 | Per-turn containers and no creds for the agent except its model token (agent/bin/cinipal-agent). No RBAC and no per-worker credentials. |
| REQ-DEP-202 | Policies define which actions each Worker may take, platform enforces | T | missing | P0 | No policy engine. FIX_ACTIONS is a static table (connector/app/messages.py). Build a policy table (blocked, needs approval, always allow) per agent and action. |
| REQ-DEP-203 | Human approval required for actions teams configure | T | partial | P0 | Every fix needs Approve (connector/app/flow.py). Approval requirement is not configurable per action. |
| REQ-DEP-204 | Remediation ordered rollback first; fixes tested in staging before prod | T | missing | P1 | No rollback actions and no staging target. verify turn checks recovery after the fix only (agent/prompt-verify.md). |
| REQ-DEP-205 | Record every Worker action with reasoning and evidence in audit log | T | partial | P0 | Turn results and fix events saved in events.jsonl. Tool calls (each cinipal-logs query) and reasoning per action are not saved. |
| REQ-DEP-206 | Stop cancels in-flight work, propagates, releases sandbox, reports end reason | T | partial | P1 | Incidents end and post an ended message (connector/app/judge.py, flow.py). No stop control for an in-flight agent turn; no cancel signal to the container. |
| REQ-DEP-207 | Sub-agent runs as child workflow with its own ID, budget and cancellation | T | missing | P2 | No sub-agents (one container per turn). Build when multi-step plans exist. |
| REQ-DEP-208 | Stopping a parent stops its child work | T | missing | P2 | No child work exists. Same as REQ-DEP-207. |
| REQ-DEP-209 | Step retry clears rows its failed attempt wrote | T | partial | P2 | Turns retry after rate-limit errors, 10 s then 30 s (connector/app/flow.py:145). No stored rows per attempt to clear. Needed when the DB exists. |
| REQ-DEP-210 | Repository checkouts in ephemeral sandbox limited to allowed repos | T | missing | P1 | No repository checkout (GitHub integration not built). |
| REQ-DEP-211 | Reject customer repository writes unless explicitly granted | T | missing | P1 | No repository access. Default-deny for repo writes goes with the GitHub integration. |
| REQ-DEP-212 | Repository access uses read-only Git operations | T | missing | P1 | No Git access. Use the GitHub API read calls instead of clones (REQ-DEP-130). |
| REQ-DEP-213 | Kubernetes access without secrets, pods/exec, port-forward, writes or wildcards | R,T | missing | P1 | No Kubernetes integration. Build the K8s connector with a fixed read-only verb and resource allowlist. |
| REQ-DEP-214 | Slack and Teams apps verify inbound requests | T | partial | P1 | Socket Mode uses the app token; no inbound HTTP to verify (connector/app/main.py). POST /test/slack-action is an unauthenticated test hook when E2E_TEST_HOOKS is set (connector/app/main.py:130). Teams n/a. |
| REQ-DEP-215 | Workers protected against prompt injection | T | partial | P1 | Deny rules, read-only tools and read-only KB (agent/bin/cinipal-agent). Channel text reaches the ask turn (CLAUDE.md). No injection tests or content filter. |
| REQ-DEP-216 | Agents have documented prompt-injection defences | R | n/a | - | Resolve documentation gap (source set has none). Cinipal's equivalent is REQ-DEP-215. |
| REQ-DEP-217 | Each agent has a distinct identity, least privilege, read-only by default | T | partial | P1 | Read-only tool set and read-only KB. One shared agent image and one identity; no per-agent identity or policy. |
| REQ-DEP-218 | Integrations read-only until write access granted on integration page | R | missing | P1 | No integration pages or connections. Writes exist only as the fixed fix table. Build integration records with a write flag default off. |
| REQ-DEP-219 | Integrations read-only by default; writes need write token or change tool | T | partial | P1 | Data access is read-only by design (cinipal-logs, cinipal-metrics). Writes are the fixed endpoints with approval. No write-scope check. |
| REQ-DEP-220 | GitHub App read-only on code and PRs keeps investigate-only | R | missing | P1 | GitHub-specific. No GitHub app. |
| REQ-DEP-221 | Integration page lists exact scope or role for each integration | T | missing | P1 | No integration pages. Scopes live only in code and manifests (slack/cinipal.manifest.yaml). Add a connections table with scope text. |
| REQ-DEP-222 | BYOC operator access via cross-account AssumeRole, one-hour credentials | T | missing | P3 | No vendor operator access (single-tenant VM, no BYOC). Build with BYOC (REQ-DEP-003). |
| REQ-DEP-223 | BYOC operator access via Tailscale VPN with SSO and 2FA | T | missing | P3 | No operator access path. Build with BYOC. |
| REQ-DEP-224 | Single-tenant operator access via SSO with second factor, audited | T | missing | P3 | No operator access path. Build with single-tenant SaaS (REQ-DEP-002). |
| REQ-DEP-225 | Customer can revoke BYOC operator access by deleting roles or SCP | T | missing | P3 | No BYOC roles. Build with BYOC. |
| REQ-DEP-226 | BYOC bootstrap template published for review before deploy | T | missing | P3 | No BYOC template. Build with BYOC. |
| REQ-DEP-227 | BYOC CloudTrail records each vendor session and API call | T | missing | P3 | No BYOC account. Build with BYOC. |
| REQ-DEP-228 | Slack app has no write or data access beyond posting results | T | partial | P1 | Connector posts messages and calls fix endpoints itself (connector/app/flow.py). Slack scopes in slack/cinipal.manifest.yaml not reviewed against this rule. |
| REQ-DEP-229 | Teams apps default to resource-specific consent | T | missing | P3 | Teams integration not built. |
| REQ-DEP-230 | Integration access restricted per connection to users, groups, service accounts | T | missing | P1 | No per-connection access. Any non-bot Slack user can approve (CLAUDE.md gotchas). Build connection access lists plus approver roles. |
| REQ-DEP-231 | Satellite configOverride defaults to false; no remote config changes | R | have | - | No remote config path. Settings come from local env and compose files only (.env.example). Keep it this way until a remote config is designed. |
| REQ-DEP-232 | integrationScopes disables an integration for listed teams only | R | missing | P2 | No teams model. Build with teams and connection scopes (REQ-DEP-230). |
| REQ-DEP-233 | ECS template defaults ImageTag to latest; pinned tag is explicit override | R | n/a | - | ECS CloudFormation parameter. Cinipal builds images locally and has no registry tags. |
