# Resolve AI (ResolveAI): governance, security, identity and integration surfaces

Research group R2. Product: Resolve AI (product name appears as "Resolve", "ResolveAI" and "Resolve AI" in the sources).
Input: 25 pages from `/tmp/cinipal-research/groups/R2`, all read in full. Every fact carries its source file in brackets.

Conventions used below:
- `[file.md]` = the source page the fact comes from.
- "Vendor claim" = a compliance, performance or outcome statement that the vendor makes and the page does not back with evidence.
- "UNCLEAR" = the page does not say, or two pages disagree. Contradictions are collected in section 15 and gaps in section 16.
- Host names are copied exactly. Three hosts appear: `agent.resolve.ai` (web app, Teams API, REST API, MCP), `api.app0.resolve.ai` (Audit Logs API, SCIM) and `app0.resolve.ai` (SAML sign-in).
- Admin navigation paths are copied from the sources (for example `Admin > Authentication`).

Source files covered (25): `tool-permissions`, `audit-logs`, `security-and-administration`, `sensitive-data-redaction`, `secret-management`, `single-sign-on-sso`, `okta`, `azure-ad`, `google-sso`, `directory-sync-scim`, `okta-scim`, `entra-scim`, `scim-sign-in-enforcement`, `team-group-mapping`, `teams-api`, `app-for-slack`, `app-for-ms-teams`, `app-permissions`, `resolve-mcp-server`, `resolve-rest-api`, `migrating-from-the-mcp-beta`, `ai-assistant-plugins`, `admin-plugin`, `setup-and-integrations`, `developers`.

---

## 1. Tool permissions and write actions

Source: `[tool-permissions.md]` unless stated.

### 1.1 Concepts and terms

- Resolve uses tools to work with integrations. Two kinds:
  - **Read tools**: fetch data during investigations (logs, workflow history, pull requests). They take no actions.
  - **Write tools**: let Resolve act in an integration, for example open a pull request, run a workflow, page someone. Includes tools that delete.
- Admins choose, tool by tool, what Resolve may do on its own, what needs a person's approval, and what it cannot use.
- Glossary as defined in the source:
  - **Tool permissions**: the setting per tool (Blocked / Needs approval / Always allow) plus who the tool runs as.
  - **Action**: one use of a write tool.
  - **Action History**: audit trail of actions Resolve ran; admins only.
- Each integration's docs page lists its read and write tools under **Tools** (cross-reference only; the integration pages are not in this group).

### 1.2 Permission values

| Permission (UI label) | Behaviour |
| - | - |
| **Blocked** | Resolve cannot see or use the tool. |
| **Needs approval** | A person must approve each use of the tool. |
| **Always allow** | Resolve uses the tool as needed, no approval. |

### 1.3 Which permission a tool can take

| Tool type | Blocked | Needs approval | Always allow |
| - | - | - | - |
| Read tool of a built-in integration (e.g. Datadog, Temporal) | Yes | No | Yes |
| Write tool of a built-in integration | Yes | Yes | Yes, except a few (example given: alert threshold changes) |
| Any tool of an MCP integration | Yes | Yes | Yes |

- Built-in read tools never wait for approval. Reason given: approving each read would slow every investigation, chat and Task. They start as **Always allow**. Block one to keep Resolve away from that data.
- A few tools cannot be changed. Example: in a chat integration such as Slack, Resolve can always read the thread it was mentioned in and send and edit its own messages.
- On the admin page a permission a tool cannot take is greyed out; hovering shows why.

### 1.4 Where permissions apply (scope levels and precedence)

- Only admins can change the organization default and team overrides.
- Three levels:
  1. **Organization default**: applies to every team and Task.
  2. **Team overrides**: change a tool's permission for one team.
  3. **Task overrides**: change a tool for one Task.
- Precedence: the most specific wins. Task override > team override > organization default.

### 1.5 Team overrides

- **Disable the integration for a team**: removes the team's access. Resolve cannot use any of the integration's tools for that team.
- If the integration is enabled for a team, any tool's permission can be changed for that team. Every other tool keeps the organization default.
- Teams with overrides are listed first, under a count of how many teams differ from the organization default. The rest follow the default.
- Team overrides apply to: investigations of the team's alerts, and chats and Tasks started by the team's members.
- Example use given: let the team that owns a service run its deploys without approval.

### 1.6 Task overrides

- Set when a Task is set up.
- A Task override can be made **less** permissive (for example Needs approval instead of Always allow), but not more permissive.
- Admins can set any permission on a Task. [tool-permissions.md, "Task overrides"]
  - UNCLEAR: the page says "for your Task, you can make a tool less permissive ... but not more", and "Admins can set any permission on a Task". The two statements are consistent only if "your" means a non-admin user; the page does not say so.

### 1.7 How MCP tools are classified as read or write

- Resolve sorts each MCP tool into read or write. A read tool only reads. A write tool can create, change, delete or send something.
- Annotation rules for a self-built MCP server (table in source):

| `readOnlyHint` | `destructiveHint` | Resolve treats the tool as |
| - | - | - |
| `true` | Not set or `false` | Read tool |
| `true` | `true` | Read or write tool, as Resolve determines |
| `false` | Any | Write tool |
| Not set | Any | Read or write tool, as Resolve determines |

- Resolve decides read vs write from the tool's name, description and input parameters. When in doubt it treats the tool as a write tool.
- If any of those three change, Resolve decides again.
- After classification the tool gets the default permission for its kind (read or write) until an admin changes it.

### 1.8 How an action runs (the approval flow)

1. Resolve decides an action would help and requests it, with the reason and the exact change. Resolve never requests a tool that is Blocked.
2. Resolve checks the tool's permission:
   - **Needs approval**: the request waits on an approval card in the web app, Slack or Microsoft Teams. Approve: the action runs. Reject: nothing changes.
   - **Always allow**: runs without waiting.
3. The action runs as whoever the tool's **Runs as** setting names: Resolve (integration's shared credentials) or the approver (their own account). See 1.10.
4. The request, the decision and the result are recorded in Action History.
- Each approval covers only the one change shown.
- Resolve checks permissions again when the action is approved and again before it runs.

### 1.9 Turning on write tools

- Integrations are read-only until write access is granted, by following the steps on the integration's page.
- Usually this means credentials with write access, and sometimes a setting on the connection.
- Then each write tool's permission is set on the integration's page.

### 1.10 Credentials and "Runs as"

- Default: an action runs with the integration's shared credentials.
- Exception documented: **App for GitHub** only. An action that needs approval can instead run as the approver.
  - The action can do only what both the GitHub App and the approver are allowed to do: the app's permissions on the repositories it is installed on, and the approver's own access to those repositories.
  - The approver signs in to GitHub through GitHub's standard OAuth sign-in the first time they approve. Approving from Slack or Teams opens Resolve in the browser to do this.
  - Resolve gets a GitHub App user token for the approver.
  - The token is stored encrypted for **at most 8 hours**. Resolve does not keep refresh tokens.
  - If the approver has not connected GitHub, the action does not run. **Resolve never falls back to shared credentials.**
  - If GitHub refuses the approver, nothing changes and the request is recorded as denied.
  - An action whose tool is **Always allow** always uses shared credentials.
  - Per-user credentials work on **github.com only**.
- The "Runs as" field in audit events is `credential_used`: `shared` or `user` (see 2.3).

### 1.11 Limiting what Resolve can reach

- Resolve can change only what the integration's credentials allow.
- Some integrations have their own switch. Example: Temporal writes only to connections that set `allowWrites` (Temporal page not in this group).
- Blocked keeps Resolve from a tool for the whole organization, one team, or one Task.

### 1.12 Action History

- Page: `agent.resolve.ai/admin/actions` (Admin only). Lists every action Resolve requested: what and why, who approved or rejected, the result, and the investigation or Task it came from.
- Action History's **Proposal ID** equals the `action_id` in audit events. [audit-logs.md]
- Audit Logs record the same actions in exportable form (who, which tool, how it ended, tool-permission changes). They leave out what was sent to the tool, the reason, and the result. Those are only in Action History. [tool-permissions.md; audit-logs.md "Audit Logs and Action History"]

---

## 2. Audit logs

Source: `[audit-logs.md]` unless stated.

### 2.1 Purpose and the three log kinds

- Stated purposes: security monitoring, compliance and governance, operational troubleshooting.
- Questions it is said to answer: who did what and when; which actions Resolve ran in integrations and who approved them; who changed what Resolve may do; which external systems were accessed and whether calls succeeded; which integration APIs Resolve used.
- Three kinds, as the page lists them:
  1. **User Access Logs**: authentication, authorization and user API access. Via the Audit Logs API stream.
  2. **Action and tool permission events**: each action, approvals, outcomes, and tool-permission changes. Same Audit Logs API stream.
  3. **Integration Access Logs**: each API request to configured integrations made by the Resolve Satellite. **Not** in the Audit Logs API (see 2.6).
- UNCLEAR: the page says "ResolveAI produces three kinds of audit logs ... in the same Audit Logs API stream" for kinds 1 and 2 only; kind 3 is described as separate. The intro list reads as if all three are API-accessed; the FAQ says kind 3 is only available from the Satellite.

### 2.2 User Access Logs and the Audit Logs API

**Content of User Access Logs** (as listed):
- User authentication and logout events
- Authorization, role and group changes
- API requests made to ResolveAI
- Team configuration changes
- Intended use: security monitoring and compliance review.
- UNCLEAR: no activity_type catalogue is given for User Access Logs (unlike action events in 2.3). Only three OCSF sample records are shown (2.7).

**Endpoint**
- `GET /audit_logs/:orgId`
- Base URL: `https://api.app0.resolve.ai/audit_logs/:orgId`
- Path parameter: `orgId` (string, required), "Your organization's unique identifier".

**Authentication**
- API token created in the web app at `https://agent.resolve.ai/admin/api-tokens` (sidebar: **API Tokens**).
- Steps: 1) open API Tokens in sidebar; 2) click **Create API Token**; 3) name it; 4) copy and store it, shown only once; 5) click **"I copied the token!"**.
- Header: `Authorization: Bearer <token>`.
- Token rotation: tokens can be revoked at any time by an admin; new tokens created in the UI; rotation policy is the customer's (FAQ).
- UNCLEAR: the page does not state which role is needed to create this token. The path is under `/admin`.

**Query parameters**

| Name | Type | Required | Description (source) |
| - | - | - | - |
| `start` | string | Optional | ISO8601 start, e.g. `2025-07-01T00:00:00Z` |
| `end` | string | Optional | ISO8601 end, e.g. `2025-07-07T23:59:59Z` |
| `limit` | string | Optional | Max limit 1000 |
| `category` | string | Optional | Return only one category, such as `actions` or `tool_permissions` |
| `activity_type` | string | Optional | Return only one kind of event, such as `action_approved` |
| `action_id` | string | Optional | Return only the events of one action |
| `team_id` | string | Optional | Return only events belonging to one team |

- Filters combine with AND: an event is returned only if it matches all of them.
- The page types `limit` as "string" but describes it as a number range (1 to 1000). Treat the type as UNCLEAR.

**Time-range rules**
- Both `start` and `end` omitted: last 24 hours.
- Only `start`: `end` = start + 1 day.
- Only `end`: `start` = end - 1 day.
- Maximum range: **7 days**.
- `start` must be before `end`.
- Violation returns `400`.

**Errors**

| Code | Reason |
| - | - |
| 400 | Invalid or missing time range, malformed dates, or range over 7 days |
| 401 | Missing or invalid Bearer token |
| 404 | Organization not found |
| 500 | Internal server error or downstream failure |

**Pagination**
- Pages by timestamp, newest to oldest. Up to 1000 entries per request.
- Default page size 1000. `limit` may be 1 to 1000.
- When more may exist the response includes `end_before`. Send it as `end` on the next request.
- Keep requesting until a response has **no** `end_before`. Do not stop because a page is smaller than `limit`.
- Two pages can occasionally contain the same entry. Action and tool-permission events carry `event_id` for de-duplication.
- The `end` parameter is an exclusive upper bound.
- Response shape: `{ "logs": [ { "timestamp": "...", "log": { ... } } ], "end_before": "..." }`. `timestamp` is when recorded; `log` is the event.
- Event schemas are OCSF classes: Authentication, Authorization, API Activity. Stated OCSF version: 1.5.0 [FAQ, accordion 5].

### 2.3 Action and tool-permission events (category `actions` and `tool_permissions`)

**Categories**

| `category` | What it covers |
| - | - |
| `actions` | One event for each step of an action |
| `tool_permissions` | One event each time someone saves a change to tool permissions |

- Request example: `curl -H "Authorization: Bearer $RESOLVE_API_TOKEN" "https://api.app0.resolve.ai/audit_logs/ORG_ABC123?category=actions"`.
- To follow one action, filter by `action_id`.

**Fields on every event**

| Field | Description |
| - | - |
| `event_id` | Unique ID; use to drop repeats |
| `time` | ISO 8601 UTC |
| `category`, `activity_type` | What happened |
| `organization_id` | Organization |
| `actor.type` | `user` (a person), `agent` (Resolve on an investigation or Task), `system` (housekeeping, e.g. expiring an unanswered request) |
| `actor.id`, `actor.email` | Resolve user ID and email, when known |
| `actor.surface` | `web`, `slack` or `msteams` |
| `actor.platform_id`, `actor.display_name` | Slack or Teams ID and name, when the person acted from chat and Resolve could not match them to a Resolve user |

**Action activity types** (`category: actions`)

Every action starts with `action_requested`. What follows depends on the tool's permission.

| `activity_type` | Meaning |
| - | - |
| `action_requested` | Resolve asked to use a write tool |
| `action_approved` | A person approved |
| `action_approval_denied` | A person tried to approve and was refused; the request is still waiting |
| `action_rejected` | A person rejected it; nothing ran |
| `action_expired` | Nobody answered in time; nothing ran |
| `action_execution_started` | The action started |
| `action_executed` | The action ran to the end |
| `action_failed` | Did not run, or stopped partway |

- A **Needs approval** tool: requested, approved, started, then executed or failed.
- An **Always allow** tool: skips approval.
- A **Blocked** tool: never requested, so no events.

**Action event fields**

| Field | Description |
| - | - |
| `action_id` | The action; shared by all its events. Shown as **Proposal ID** in Action History |
| `tool` | The write tool, as Action History names it (e.g. `git__dispatch_workflow`) |
| `integration_instance_id`, `integration_key`, `integration_name` | The integration. **Absent** for a Resolve Action such as `escalate_oncall` |
| `permission` | Tool permission at request time: `needs_approval` or `always_allow` |
| `granting_action_id` | Set when an earlier approval covers this action (example: a later push to a branch already approved); value is that earlier `action_id` |
| `source_kind`, `source_id` | `chat` (investigation, chat or Task run; open at `agent.resolve.ai/chat/<source_id>`), `issue`, or `alert` |
| `team_id`, `task_id` | Team and Task, if any |
| `credential_used` | `shared` (integration's credentials) or `user` (approver's own account). Set on approval and on the final event |
| `provider_login` | Approver's account in the integration (e.g. GitHub login), when the action ran as them |
| `outcome` | What the integration reported: `applied`, `no_op`, `not_applied`, `partially_applied`, `unknown` |

- Note on `outcome`: `action_failed` + `partially_applied` = part of the change went through. `action_executed` + `unknown` = the integration did not confirm the result.

**Sample action event (from source)**

```json
{
  "organization_id": "ORG_ABC123",
  "event_id": "01KA7Z3N8Q4T6V9XB2C5D8F0GH",
  "time": "2025-07-09T18:04:11.532Z",
  "category": "actions",
  "activity_type": "action_approved",
  "actor": { "type": "user", "id": "usr_42", "surface": "slack" },
  "action_id": "act_9f2c",
  "tool": "git__dispatch_workflow",
  "integration_instance_id": "c752f83452d79a6d",
  "integration_key": "git",
  "integration_name": "GitHub production",
  "permission": "needs_approval",
  "source_kind": "chat",
  "source_id": "cnv_7781",
  "team_id": "team_payments",
  "credential_used": "shared"
}
```

**Tool-permission events** (`category: tool_permissions`)

| `activity_type` | Meaning |
| - | - |
| `tool_permissions_updated` | Someone saved the organization default or a team's overrides for an integration |
| `task_tool_permissions_updated` | Someone saved a Task's overrides for an integration |
| `resolve_action_settings_updated` | Someone changed the permission of a Resolve Action (example: `escalate_oncall`) or the list of workflows Resolve may not run |

- `changes` lists what changed. For the first two there is one entry per tool, with:
  - `integration_instance_id`, `integration_key`, `integration_name`
  - `task_id` (on `task_tool_permissions_updated`)
  - `changes[].scope`: `organization`, `team` or `task`; `changes[].team_id`
  - `changes[].tool_kind`: `built_in` or `mcp`; `changes[].tool`
  - `changes[].from`, `changes[].to`: `permission` of `blocked`, `needs_approval` or `always_allow`, plus `runs_as: "approver"` when the tool runs as the approver. `null` = no setting at this level, so the tool follows the level above.
  - `changes_truncated`: `true` when a save changed more than 200 tools; the event lists the first 200.
  - `team_access_changes`: teams whose access was turned on or off.
  - `cli_command_policy_changed`: `true` when a Task's CLI command policy changed.
- `resolve_action_settings_updated`: has `scope` with `team_id` or `task_id`. Each `changes` entry is either:
  - `setting: "resolve_action"` with `name`, and `from` / `to` permission; or
  - `setting: "workflow_blocklist"` with `added` and `removed` lists of workflows Resolve may not run.
- `other_settings_changed`: `true` when the same save changed a setting the event does not list.

**Sample tool-permission event (from source)**

```json
{
  "organization_id": "ORG_ABC123",
  "event_id": "01KA7Z5R2M8W3Y6ZA1B4C7E9FJ",
  "time": "2025-07-09T18:10:42.107Z",
  "category": "tool_permissions",
  "activity_type": "tool_permissions_updated",
  "actor": { "type": "user", "id": "usr_7", "email": "alex@company.com" },
  "integration_instance_id": "c752f83452d79a6d",
  "integration_key": "git",
  "integration_name": "GitHub production",
  "changes": [
    { "scope": "organization", "tool_kind": "built_in", "tool": "git__dispatch_workflow",
      "from": { "permission": "blocked" },
      "to": { "permission": "needs_approval", "runs_as": "approver" } },
    { "scope": "team", "team_id": "team_payments", "tool_kind": "mcp", "tool": "create_issue",
      "from": null, "to": { "permission": "always_allow" } }
  ]
}
```

### 2.4 What audit logs leave out

- Audit logs do not include what Resolve sent to a tool, what the tool returned, or why Resolve requested the action. Reason: those can contain secrets and customer data.
- To see them, use Action History (admin only), searching by Proposal ID = `action_id`.

### 2.5 Export to a SIEM (procedure)

1. Request a window of up to 7 days with `start` and `end`. Add `category` to get only these events.
2. While the response has `end_before`, request again with `end` = that value.
3. Skip any `event_id` already stored.
- Run on a schedule, each run starting where the last ended.
- Events are kept **30 days** on the Audit Logs API.

### 2.6 Integration Access Logs (Satellite)

- Captures outbound API requests made by the Resolve Satellite during autonomous execution and human-in-the-loop investigations and actions. Covers monitoring tools, cloud providers and custom integrations.
- Fields captured: integration and endpoint accessed; HTTP method and status code; request and response sizes; success or failure outcome; sanitized request and response metadata.
- Access: from the Satellite via **stdout/stderr** or **OTLP**, for in-environment monitoring. Not in the Audit Logs API. Not retained by Resolve (FAQ 2: available only from the Satellite).
- Collection: structured JSON; each record has `audit: true`; standard metadata fields (timestamp, level, message); optionally exported via OTLP.
- Notable fields:
  - `integrationKey` (e.g. `prometheus`, `grafana`)
  - `method` (HTTP method)
  - `baseUrl` (URL without query parameters)
  - `statusCode`
  - `result` (`success` or `error`)
  - `requestBodyBytes`, `responseBodyBytes`
- Filter examples in the source:
  - Loki/LogQL: `{job="satellite-telemetry"} | json | audit="true"`
  - Splunk: `index=satellite-index audit=true`
  - Datadog: `audit:true source:satellite-telemetry`
- Note: "Audit logs never capture authentication secrets or tokens used in request headers."

**OTLP setup (FAQ 1)**
- Both must be set:
  - An OTLP logging flag: `OTLP_LOGGING` (OTLP only) or `OTLP_AND_CONSOLE_LOGGING` (OTLP plus stdout/stderr), value `"true"`.
  - A receiver URL: `OTLP_LOGS_RECEIVER_URL`.
- If either is missing, OTLP export does not work.
- Logs endpoint: `{OTLP_LOGS_RECEIVER_URL}/v1/logs`. Protocol: OTLP HTTP/JSON.
- Fallback: if `OTLP_LOGS_RECEIVER_URL` is unset, the Satellite uses `OTLP_RECEIVER_URL`. If neither is set, OTLP export is disabled.
- Example given as Helm-style `env:` list with `name`/`value` pairs.

### 2.7 FAQ entries and OCSF samples

- **FAQ 2, retention**: everything on the Audit Logs API, including action and tool-permission events, is kept **30 days**. Integration access logs are available only from the Satellite. For longer retention, export to your own SIEM.
- **FAQ 3, timestamps**: all in ISO 8601 UTC.
- **FAQ 4, token rotation**: supported. Tokens are created and managed in the UI; revocable by an admin at any time; rotation policy is the organization's.
- **FAQ 5, schema**: output follows OCSF **version 1.5.0**.
  - **Authentication** (class 6001): common fields include `organization_id`, `activity_id` (logon, logoff), `auth_protocol_id` (e.g. SAML, OAuth2), `category_uid`, `class_uid`, `type_uid`, `status_id` (success/failure), `user {name, email}`, `time`, `service.name` (e.g. "Resolve Web App"), `http_request {user_agent, url}`, `metadata {product, version}`, `src_endpoint {ip, type_id}`, `dst_endpoint {hostname}`, `is_remote`.
    - Sample values: `class_uid` 6001, `type_uid` 600101, `auth_protocol_id` 3, `metadata.version` "v2.3.1".
  - **Authorization** (class 6002, "Authorize Session"): fields include `organization_id`, `activity_id`, `category_uid`, `class_uid`, `type_uid`, `status_id`, `severity_id`, `event_time`, `user`, `groups` (array of `{name}`), `session.uid`, `http_request`, `metadata`, `src_endpoint`, `message`.
    - Sample: `"auditable": true`, `class_uid` 6002, `type_uid` 600202, message "User added to admin and editor groups". The sample groups are `admin` and `editor`.
  - **API Activity** (class 6003): fields include `activity_id`, `category_uid`, `class_uid`, `type_uid`, `status_id`, `severity_id`, `time`, `message`, `method`, `endpoint`, `actor {user, session_uid}`, `http_request {url, http_headers}` (sensitive values redacted), `http_response {status_code, http_headers}`, `src_endpoint {ip}`, `dst_endpoint {hostname, port}`, `metadata {product, environment}`.
    - Sample redacts `authorization`, `x-generated-nonce` and `set-cookie` as `"REDACTED"`.
- Note: the sample Authorization event uses `event_time` while Authentication and the common envelope use `time`. Field naming is not uniform across the OCSF samples.

### 2.8 Audit page internal inconsistencies

- The intro says Integration Access Logs are one of "three kinds ... through the audit stream" (see 2.1). FAQ 2 says they are Satellite-only. Flagged in section 15.

---

## 3. Security and administration posture

Source: `[security-and-administration.md]` unless stated. This page is an FAQ. Most answers are vendor statements.

### 3.1 Certifications

- "ResolveAI is SOC2 Type 2, HIPAA, and GDPR compliant." Vendor claim.
- Trust Center: `https://trust.resolve.ai/` (request details).
- Overview bullets (vendor statements): read-only access by default; write tools that admins configure; redaction of sensitive information; customer-specific data isolation; "SOC 2 compliance and ongoing audits"; "Strong encryption and SSO support".

### 3.2 Data access and permissions (FAQ)

- What data is accessed: observability data (logs, metrics, traces, alerts, dashboards) and change events (deployments, feature flags, commits) to investigate incidents. Uses read-only credentials "scoped to the minimum required datasets" by default.
- Production write permissions: "By default, no." Read-only access to observability platforms (examples: Datadog, Grafana, Tempo, Sentry, New Relic).
- Write tools work only where write access is granted.
  - Admins set each tool to Blocked / Needs approval / Always allow, for the whole organization or per team.
  - Resolve checks tool permissions before every action. Needs approval runs only after a person approves.
  - On GitHub, an action can run as the approver's own account (see `[tool-permissions.md]` 1.10).
  - Every action is recorded in Action History (admins only).
  - Git code remediation also needs write access to open pull requests for review (link to `docs.resolve.ai/git`; page not in this group).
- Credentials: every integration uses customer-provided credentials: API keys, OAuth or service accounts. The customer sets what they can access and can revoke at any time. "Investigations need only read access."

### 3.3 Data handling and privacy (FAQ)

- Stored: "only the minimum data needed for investigations." Raw telemetry (logs, traces, metrics) is queried live and not retained. Summaries and metadata "may be cached for investigation continuity", stored securely in customer-specific environments.
- Redaction: "Yes. ResolveAI applies regex-based redaction for sensitive fields (PII, secrets, tokens). Customers can configure additional patterns." In Satellite deployments sensitive span attributes are stripped before leaving the customer environment. (The redaction page's built-in list does not name secrets or tokens; see 4.3 and section 15.)
- Shared data: "No." Customer data is siloed. Learning signals (example: improving log-parsing prompts) are generalized and stripped of sensitive information before reuse.

### 3.4 Deployment and infrastructure (FAQ)

- Two deployment forms:
  - Cloud-hosted SaaS.
  - **Satellite**: a containerized agent deployed in customer clusters to access local telemetry, enforce data redaction and proxy observability queries.
- Satellite behaviour (FAQ):
  - Scrapes Kubernetes APIs and DNS Tap.
  - Proxies queries to observability backends.
  - Applies redaction policies before transmitting data to the Resolve cloud.
- Misconfiguration: satellites and scraping integrations require an explicit environment (e.g. prod, staging). Misconfigured integrations **fail creation** rather than defaulting to a non-existent "default" environment.

### 3.5 Security controls (FAQ)

- Encryption at rest: AES-256.
- Encryption in transit: TLS 1.2+ between customer environment, Satellite and Resolve cloud.
- SSO: "Yes. ResolveAI supports SAML and OIDC-based SSO for customer users." (See section 6 and section 15: the SSO pages describe SAML only.)

### 3.6 Customer responsibilities (FAQ checklist)

- Scope API keys to the minimum: read-only for investigation; write only for integrations used with write tools.
- Configure redaction rules for PII and secrets.
- Audit and rotate credentials regularly.
- Set up SSO for user authentication.
- Verify satellite environment configuration.
- Review Action History to see every action Resolve requested and ran.

---

## 4. Sensitive data redaction

Source: `[sensitive-data-redaction.md]` unless stated.

### 4.1 Overview and options

- Purpose: ensure sensitive data in logs or traces does not reach ResolveAI storage.
- Sensitive data categories named: PII, customer-identifiable information (CII), cardholder data (CHD). Stated relevance: PCI, DSS, GDPR compliance.
- Three options:
  1. **Cloud**: advanced settings on a cloud-based integration page (example: Datadog).
  2. **Satellite**: redaction with standard regexes, configured in `redactionConfig` in Helm values.
  3. **Sidecar**: deployed alongside the satellite to customise redaction logic.
- The approach depends on the integration (on-prem or cloud observability tool).

### 4.2 Data subject to redaction

| Data type | What is redacted |
| - | - |
| Logs | Entire raw log messages |
| Spans / traces | Attributes and tags |
| Metrics | All metric names and label values |

### 4.3 Built-in redaction patterns (regex list)

Regex-based, on common sensitive data. Ten patterns in two groups:

| Group 1 | Group 2 |
| - | - |
| Email | Card expiration date |
| Phone number | SSN |
| DOB | EIN |
| Credit card number | IP Address |
| Bank account | US street address |

- The page does not name secrets or tokens as built-in patterns. The security FAQ says "PII, secrets, tokens" (section 3.3). Flagged in section 15.
- When redaction is enabled the built-in patterns always apply (Satellite section).

### 4.4 Option 1: redaction for cloud integrations

- Enable per integration: open the integration (example Datadog) and turn on **Redaction Config** in its settings.
- By default ResolveAI redacts "all JSON paths listed in the 'Supported data types and observability platforms' section above". That section does not appear in this page (UNCLEAR, see section 15).
- Extra custom target JSON paths can be added. Example given: `$.data[*].attributes.spans[*].mytags..*`.

### 4.5 Option 2: Satellite redaction (`redactionConfig`)

Prerequisites:
1. Resolve Satellite already installed (see `setup-and-integrations`/Satellite page, not in this group).
2. The integration is set up through the Satellite.
3. The integration's own docs (not in this group) for installation.

**Enable** (Helm values file, e.g. `resolve-values.yaml`):

```yaml
integrations:
  grafanaOnPrem:
    type: grafana
    create: true
    secretName: <name-from-your-secret-manager>
    connection:
      region: <enum>
      accessKeyId: <string>
      secretAccessKey: <string>
      redactionConfig:
        enabled: true
```

- UNCLEAR: this example for a `grafana` type includes `region`, `accessKeyId` and `secretAccessKey`, which look like AWS-style fields. Treat the example as the source's, not as a confirmed Grafana schema.
- Apply: `helm upgrade --install oci://registry-1.docker.io/resolveaihq/satellite-chart --version <LatestChart> --values resolve-values.yaml --set image.tag=<LatestImage>`.
- Chart and image tags are listed on Docker Hub (`resolveaihq/satellite-chart`, `resolveaihq/satellite`).
- After redeploy Resolve redacts the configured integration's data automatically.

**Custom patterns and field names**

```yaml
integrations:
  opensearchIntegration:
    type: opensearch
    create: true
    secretName: <name-from-your-secret-manager>
    connection:
      url: <string>
      redactionConfig:
        enabled: true
        additionalRegexPatterns:
          - "[Aa]pi[Kk]ey=[A-Za-z0-9]+"
        redactFieldNames:
          - "authorization"
          - "http.request.header.*"
```

| Field | Description |
| - | - |
| `additionalRegexPatterns` | Regex applied in addition to built-ins. Each match replaced with `*redacted*` |
| `redactFieldNames` | Field names whose whole value becomes `*redacted*`, whatever it contains. **Requires Satellite newer than v1.1.61** |

Rules for `additionalRegexPatterns`:
- JavaScript regex syntax.
- Matching is **case sensitive**. A leading `(?i)` is invalid JavaScript; use character classes such as `[Aa]`.
- A pattern that does not compile is skipped, and the Satellite logs `Invalid regex pattern`. Check the logs after adding a pattern.

Rules for `redactFieldNames`:
- Matching is **not** case sensitive.
- A name matches the end of a field's dotted path at any depth. `authorization` matches `request.headers.authorization`. `request.headers.authorization` matches only that path.
- Matches whole path segments. `id` matches `user.id`, not `user_id`.
- End a name with `.*` to cover every field under it (example `http.request.header.*`). `*` is not supported anywhere else.
- Use field names, not JSON paths. `$.user.id` is rejected.

**Verify**
- In the web app (`agent.resolve.ai`), open the integrations page, select the integration. An automatically created integration based on the configuration appears, showing whether redaction is enabled.

### 4.6 Option 3: Security Sidecar

- A lightweight HTTP proxy container deployed in the same pod as the Satellite. Two capabilities beyond the web app:
  1. **Secret resolution**: resolves Kubernetes secrets into HTTP headers before requests leave the pod, so the Satellite process never sees raw API keys.
  2. **Response redaction**: strips sensitive data (credit cards, emails, SSNs and so on) from API responses before the Satellite processes them.
  3. **Auditable redaction logic**: source code available for review and customisation; request access at `help@resolve.ai`.
- Image: public on Docker Hub, `clouddatalabs/security-sidecar` (different namespace from the Satellite's `resolveaihq/...`).

**How secret resolution works**
1. The Satellite sends outbound HTTP through the sidecar in the same pod.
2. The sidecar detects headers containing the `$.load.` prefix.
3. For each match it resolves the value from a Kubernetes secret (env var or mounted file).
4. It replaces the placeholder and forwards the request.
- Placeholder example: `$.load.DATADOG_API_KEY` in the Satellite integration config.

**How response redaction works**
- Applied to response bodies on the return path, using the same patterns as the built-in list (4.3).
- Enabled by default; controlled by the `ENABLE_REDACTION` environment variable.
- UNCLEAR: the Helm value is `enableRedaction: "true"`; the env var name is `ENABLE_REDACTION`. The page does not say whether the Satellite's custom `additionalRegexPatterns` or `redactFieldNames` also apply on the sidecar path.

**Prerequisites**: Satellite installed; at least one on-prem integration configured through the Satellite.

**Install steps**
1. Values file: `httpApiClientProxyUrl: "http://localhost:8080"` and a `sidecarProxy` block:
   - `enableRedaction: "true"`
   - `container.image.repository: clouddatalabs/security-sidecar`, `tag: v13`, `pullPolicy: Always`
   - resources: limits and requests `cpu: 1`, `memory: 8Gi`.
2. Secrets via `sidecarProxy.secretsConfig.secretKeyRefs`. Each entry maps a Kubernetes secret key to an env var name, which must match a `$.load.<name>` placeholder. Example: `DATADOG_API_KEY` from secret `datadog-resolve-token`, key `apiKey`; `DATADOG_APP_KEY` from key `appKey`.
   - Advanced alternative: mount the secret as files. Set `sidecarProxy.secretsConfig.mountPath: "/etc/secrets"` and `secretMounts[].name` / `mountPath`. Add a matching top-level `volumes` entry whose name must be `sidecar-<secretMounts[].name>`. Secret keys must match the `$.load` placeholders exactly. Reason given: avoids secrets in `kubectl describe pod`; suits external CSI drivers.
3. Apply: `helm upgrade --install resolve-satellite oci://registry-1.docker.io/resolveaihq/satellite-chart --values resolve-values.yaml`.
4. Verify: pod has two containers, `satellite` and `sidecar-proxy`. Check with `kubectl get pods -l app.kubernetes.io/name=satellite -o jsonpath=...` and `kubectl logs <pod> -c sidecar-proxy`.

**Full example (from source)**: a values file with `ingest.token`, `clusterName: prod-main`, `environment: production`, the sidecar block, `secretsConfig`, and a `datadogOnPrem` integration (`type: datadog`, `secretName: datadog-resolve-token`, `connection: { site: datadoghq.com, serviceMapEnabled: true, redactionConfig: { enabled: true } }`).

---

## 5. Secret management (Satellite)

Source: `[secret-management.md]` unless stated.

### 5.1 Secret types

1. **Ingest token**: authenticates the Satellite to the Resolve backend over an encrypted channel.
2. **Integration tokens**: authenticate the Satellite with on-premises data sources (examples: Grafana, Elasticsearch, Splunk).

- Practice stated: use Kubernetes secrets and encrypt etcd at rest.
- The Satellite mounts these as files at `/etc/secrets/<secret-name>/`.
- Raw secret values are "never exposed to Resolve's Cloud" and stay inside the Satellite deployment.

**Production recommendation (note box)**
- Use secret management approved by the security team.
- With Kubernetes Secrets, encrypt etcd at rest (link to Kubernetes docs).
- Or integrate HashiCorp Vault, AWS Secrets Manager, Azure Key Vault or Google Secret Manager through External Secrets Operator.

### 5.2 Ingest token with a Kubernetes secret

1. Create: `kubectl create secret generic resolve-satellite-token --from-literal=token=<your-resolve-satellite-token>`
2. Reference in values:

```yaml
ingest:
  tokenSecretName: resolve-satellite-token
clusterName: <your cluster name>
environment: <your environment>
```

- Best practice: a cluster admin applies the values file; do not check it into version control.
- The Satellite reads the token from the secret at runtime.

### 5.3 Ingest token with an external secrets manager

- Prerequisites: Secrets Store CSI Driver installed; a secret named `resolve-satellite-token` created in the secrets manager holding the ingest token.
- Step 1: create a `SecretProviderClass` (`apiVersion: secrets-store.csi.x-k8s.io/v1`, `kind: SecretProviderClass`, name `resolve-satellite-secrets`, `spec.provider: <your-provider>` such as aws, azure, gcp, vault). Parameters are provider-specific.
- Step 2: `kubectl apply -f secret-provider-class.yaml`.
- Step 3 values:

```yaml
ingest:
  providerSecretName: resolve-satellite-token
externalSecretsStore:
  secretProviderClass: resolve-satellite-secrets
```

- The token mounts from `/mnt/secrets-store/resolve-satellite-token`. The secret must hold the token as plain text or as a JSON object with a `token` key.

### 5.4 Integration tokens

- Pattern: create a Kubernetes secret, then reference it in values.
- Most integrations need only an API token: `kubectl create secret generic <secret-name> --from-literal=token="<your-api-token>"`.
- Key names differ by integration. Example for Logz.io: `--from-literal=apiToken="..."`.
- Multiple credentials: multiple `--from-literal` flags.
- Values file block:

```yaml
integrations:
  <integration-name>:
    type: "<integration-type>"
    create: true
    secretName: <secret-name>
    connection:
      # See integration-specific documentation for connection parameters
```

- Logz.io example: `type: "logzio"`, `secretName: logz-token`, `connection: { url: api.logz.io }`.
- Connection parameters: see the Reference Schema (`docs.resolve.ai/reference-schema.md`, not in this group).
- The Helm chart has a file watcher that detects integration changes; no manual Satellite restart needed.

### 5.5 Kubernetes secret reference commands

- Single key: `kubectl create secret generic <secret-name> --from-literal=<key>="<your-token>"`
- Multiple keys: repeated `--from-literal`.
- Resulting Secret: `apiVersion: v1`, `kind: Secret`, `type: Opaque`, base64 `data`.
- Check existence: `kubectl get secret <secret-name>`.
- Read a value: `kubectl get secret <secret-name> -o jsonpath='{.data.<key>}' | base64 -d`. Page warns to be careful with sensitive data.

---

## 6. Single sign-on (SSO) and identity providers

Sources: `[single-sign-on-sso.md]`, `[okta.md]`, `[azure-ad.md]`, `[google-sso.md]`.

### 6.1 General SSO facts

- Supported IdPs named: Google SSO, Okta, Azure AD. All three are set up as SAML 2.0 custom apps in these pages.
- Users open Resolve at `agent.resolve.ai`. Sign-in runs on `app0.resolve.ai`, so SAML values use `app0.resolve.ai`. After sign-in the app opens at `agent.resolve.ai`.
- "Users are provisioned automatically the first time they log in." Just-in-time (JIT) creation. Caveat: sign-in enforcement (section 8) ends JIT creation for people outside the directory.
- Directory sync for pre-provisioning: see section 7.
- Security FAQ claims "SAML and OIDC-based SSO". Only SAML 2.0 setup pages exist in this group. (Flagged in section 15.)

### 6.2 Roles and role assignment

- Two org roles: **Member** and **Admin**.
- Assignment: define groups in the IdP (examples `eng-team`, `resolve-admins`), then ask the Resolve contact to map groups to Member or Admin. Role mapping is set up by Resolve, not in the admin UI, per these pages.

| Permission | Member | Admin |
| - | - | - |
| View and start investigations | Yes | Yes |
| View integrations (read-only) | Yes | Yes |
| View settings (read-only) | Yes | Yes |
| Add and manage integrations | No | Yes |
| Manage ingest tokens | No | Yes |
| Configure data redaction rules | No | Yes |

- Admin "includes all Member permissions, plus" the three rows above.
- Other admin-only items named elsewhere in this group: Action History (`tool-permissions.md`), Team overrides and organization tool defaults (`tool-permissions.md`), Teams API token creation (`teams-api.md`), Satellites list (`resolve-rest-api.md`), Admin > Authentication (`directory-sync-scim.md`), Admin > Incident Channels (`app-for-ms-teams.md`), Admin > API Tokens (`resolve-rest-api.md`).

### 6.3 Okta SAML SSO (setup, by Okta administrator)

Note: must be completed by an Okta Administrator.

Features listed: SAML 2.0; JIT user provisioning; group-based access via SAML attributes (optional); SCIM provisioning incl. Group Push (see section 7).

Licence: needs an Okta licence supporting custom SAML app integrations (SAML assertions and attributes). Typically Okta Workforce Identity at Business or Enterprise tier. Verify with the Okta admin.

Steps:
1. Okta Admin Dashboard (e.g. `yourcompany.okta.com`) > **Applications > Applications** > **Create App Integration** > **SAML 2.0** > **Next**.
   - Warning: if evaluating several vendors, create a separate SAML app for Resolve AI. Do not reuse another vendor's SSO URL, metadata, app ID or config. Check the app name and callback URL belong to Resolve AI. Confirm the correct Okta instance if there are several.
2. App details:
   - **App Name**: `ResolveAI`
   - App logo: the Resolve logo (`docs.resolve.ai/images/resolveai-logo.png`).
3. SAML settings:
   - **Single sign-on URL**: `https://app0.resolve.ai/auth/saml/callback`
   - **Audience URI (SP Entity ID)**: `app0.resolve.ai`, exactly: no scheme, no trailing slash, no path, no fragment.
   - **Default RelayState**: blank.
   - **Name ID format**: `Unspecified`.
   - **Application username**: `Okta username`, which must be the primary email. If Okta usernames are not emails, select `user.email`.
4. Attribute statements (case-sensitive):
   - `email` = `user.email`
   - `firstName` = `user.firstName`
   - `lastName` = `user.lastName`
5. Sign On tab > **View Setup Instructions**. Copy: Sign on URL, Sign out URL, Issuer (Entity ID), signing certificate. Send to the Resolve contact.
6. Test:
   1. Save the app.
   2. Assign a test user.
   3. Incognito: sign in at `agent.resolve.ai`; confirm arrival.
   4. Click the Resolve AI tile in the Okta dashboard (IdP-initiated); confirm arrival.
   - "Resolve AI supports both sign-in paths."

Group attribute mapping (optional RBAC):
- Group Attribute Statements: **Name** `groups`; **Filter** to choose groups (example `resolve-admins`).
- Contact Resolve to map group names to roles (Admin, Member).
- Assignments tab controls which users or groups can access.

Troubleshooting:
- Symptom: login fails though SAML fields look right. Capture the SAML request (browser dev tools > Network, enable **Preserve log** and **Disable cache**, retry, find `SAML` request) and compare ACS and metadata URL to this guide. Send to the Resolve contact if it cannot be read. Mismatch usually means a wrong Okta app, a different vendor's configuration, or a different Okta instance.
- The Okta System Log can lag; wait a few minutes before concluding an event is missing.

### 6.4 Azure AD (Entra) SAML SSO (setup, by Azure AD administrator)

Note: must be completed by an Azure AD Administrator.

Steps:
1. Azure Portal > **Azure Services > Enterprise applications** > **+ New application** > **+ Create your own application**.
   - Name: `ResolveAI`. Select **Integrate any other application you don't find in the gallery**. Create. Icon: Resolve logo. Next.
2. **Single sign-on** > choose **SAML**.
   - **Identifier (Entity ID)**: `app0.resolve.ai`
   - **Reply URL (ACS URL)**: `https://app0.resolve.ai/auth/saml/callback`
   - **Relay State**: blank.
3. User Attributes & Claims:
   - `nameidentifier` = `user.userprincipalname`
   - `email` = `user.userprincipalname` **or** `user.mail`
   - `firstName` = `user.givenname`
   - `lastName` = `user.surname`
   - Optional: groups, for role-based access.
   - Then click **create SAML Certificate**.
4. Assign users and groups. Only those assigned can authenticate.
5. Share with the Resolve contact: **Login URL**, **Logout URL**, **Azure AD Identifier**, **Base64 Certificate**.
- Once confirmed, users log in at `agent.resolve.ai`.
- Note: unlike the Okta and Google pages, the Azure page does not give a troubleshooting section or a group-claim example.

### 6.5 Google Workspace SAML SSO (setup, by Google Workspace administrator)

Note: must be completed by a Google Workspace Administrator.

Steps:
1. Google Admin console (`admin.google.com`) > **Apps > Web and mobile apps** > **Add app** > **Add custom SAML app**. Name it `Resolve`. **Continue**.
2. Copy and send to the Resolve contact: **SSO URL**, **Entity ID**, **Certificate** (or `metadata.xml`). **Continue**.
3. Service provider details:
   - **ACS URL**: `https://app0.resolve.ai/auth/saml/callback`
   - **Entity ID**: `app0.resolve.ai`
   - **Start URL**: blank.
   - **Name ID format**: `UNSPECIFIED`.
   - **Name ID**: `Primary email`.
4. Attribute mapping (from Basic Information): Primary email to `email`; First name to `firstName`; Last name to `lastName`; optional Groups to `groups` (for role mapping).
5. Finish. In Admin console enable the app for the groups that should access Resolve.
6. The Resolve contact uses the SSO URL, Entity ID and certificate to create an organization for the customer. Then users log in at `agent.resolve.ai`.
- Google SSO page does not mention SCIM (section 7 covers only Okta and Entra).

### 6.6 SSO comparison table

| Item | Okta | Azure AD (Entra) | Google Workspace |
| - | - | - | - |
| Protocol | SAML 2.0 | SAML 2.0 | SAML 2.0 |
| ACS / SSO URL | `https://app0.resolve.ai/auth/saml/callback` | same | same (labelled ACS URL) |
| Entity ID / Audience | `app0.resolve.ai` (no scheme, slash, path) | `app0.resolve.ai` (Identifier) | `app0.resolve.ai` |
| Name ID format | Unspecified | nameidentifier = UPN claim | UNSPECIFIED |
| Name ID value | Okta username (must be primary email) | `user.userprincipalname` | Primary email |
| Email claim | `user.email` | `user.userprincipalname` or `user.mail` | Primary email |
| Groups claim | `groups` (optional filter) | Optional groups | `groups` (optional) |
| Who completes | Okta admin | Azure AD admin | Google Workspace admin |
| SCIM | Yes (section 7) | Yes (section 7) | Not documented in this group |
| Troubleshooting section | Yes | No | No |
| Test steps | Yes (SP and IdP-initiated) | No | No |

- Azure email claim: the page allows UPN. SCIM for Entra requires `mail` (section 7.6). See section 15.

---

## 7. Directory sync (SCIM 2.0)

Sources: `[directory-sync-scim.md]`, `[okta-scim.md]`, `[entra-scim.md]` unless stated.

### 7.1 Overview and effects of a push

- SCIM 2.0 provisioning. The IdP pushes users and groups to Resolve. Link a group to a team to keep that team's roster current. Enforce sign-in against the directory (section 8).
- Setup providers: Okta (`okta-scim.md`), Microsoft Entra ID (`entra-scim.md`).
- Effects:
  - **A push does not grant or remove access.** Pushed users appear active in the imported directory. Sign-in enforcement controls sign-in and is off until turned on.
  - **A pushed group does not affect a team until linked.** Resolve stores every assigned group.
  - **Push users before groups.** People without a Resolve account yet are left off the linked team.

### 7.2 Deactivation and removal

| Provider action | Result in Resolve |
| - | - |
| User set inactive | Account frozen, sessions ended immediately. Not deleted. |
| User deleted | Account tombstoned, sessions ended. Record retained. |
| User re-created | Account restored. Only a fresh create restores a removed user. |
| Group deleted | Stops conferring membership; linked teams update. |

### 7.3 Supported operations and limits

- `/Users` and `/Groups`: list, create, read, replace, update, delete.
- `/ServiceProviderConfig` and `/Schemas`: readable.
- Not supported: bulk operations, sorting, password changes.
- List results: default 100 per page; maximum page size 200.

**Filters (only these forms accepted)**

| Endpoint | Accepted filter |
| - | - |
| `/Users` | `userName eq "value"` only. `externalId eq` is **not** supported. |
| `/Groups` | `displayName eq "value"` or `externalId eq "value"` |

- Any other filter returns an explicit error (not a wrong result set).

### 7.4 Refused pushes

- Message: **"Email domain is not configured for this SCIM connection."**
- Resolve accepts only email domains configured on the connection. Matching is exact; subdomains are not included. Example: a connection for `example.com` refuses `someone@eng.example.com`.
- Purpose: stops an IdP provisioning into a domain it does not own.
- Fix: map the provider to send an address on a configured domain, or ask the Resolve contact to add the domain.
- Refusals show as **Sync needs attention** on **Admin > Authentication**, with the reason.

### 7.5 Okta SCIM setup

Note: Okta admin completes; a Resolve organization admin generates credentials. Set up Okta SSO first; SCIM attaches to the same app.

1. **Get credentials**: Resolve > **Admin > Authentication** > **Directory provisioning (SCIM)** > **Generate SCIM credentials**.
   - Gives a **SCIM base URL**, format `https://api.app0.resolve.ai/scim/v2/i/<your-connection-id>`, and a **SCIM token**.
   - The token is shown only on create or rotate. Lost token: use **Rotate**.
   - Use the base URL exactly as shown; Okta needs no query suffix.
2. **Enable provisioning**: Okta Admin > **Applications > Applications** > ResolveAI > **General** > **App Settings** > **Edit** > **Provisioning** = **SCIM** > **Save**. A **Provisioning** tab then appears.
3. **Connection**: **Provisioning** > **Integration** > **Edit**:
   - **SCIM connector base URL**: from step 1.
   - **Unique identifier field for users**: `userName`.
   - **Supported provisioning actions**: enable **Push New Users**, **Push Profile Updates**, **Push Groups**.
   - **Authentication Mode**: **HTTP Header**.
   - **Authorization**: `Bearer <your SCIM token>`.
   - **Test Connector Configuration**, then **Save**.
   - `userName` must contain the person's email address.
4. **To App** (left panel) > **Edit**: enable **Create Users**, **Update User Attributes**, **Deactivate Users**. Save.
   - Deactivating in Okta freezes the account and ends sessions immediately; history is kept.
5. **Attribute mapping** (To App):

| Resolve attribute | Okta value |
| - | - |
| `userName` | `user.email` |
| `givenName` | `user.firstName` |
| `familyName` | `user.lastName` |

   - Only `userName` is required. A person with no first or last name is accepted with those fields empty.
6. **Assign**: Assignments tab > assign users or groups. Okta pushes people on assignment. Confirm in **Admin > Authentication** (imported directory).
   - Warning: push users before groups.
7. **Push groups**: **Push Groups** tab > **Push Groups** > select groups > keep **Push group memberships immediately** on > **Save**. Pushed groups appear in the groups list under **Admin > Authentication**.
8. **Link groups to teams in Resolve**, not Okta. Then optional sign-in enforcement.

Okta SCIM troubleshooting:
- "Test Connector Configuration fails, or Okta reports HTML instead of JSON": check the base URL matches the one shown and uses the `api.` host. A URL built from the application host reaches the web app, not SCIM.
- "Email domain is not configured..." (7.4).
- "A group pushed, but people are missing from the team": confirm Okta pushed them as users first.
- "Someone was pushed but cannot use Resolve": the push does not grant access. Access begins at first sign-in. Team membership is separate from organization access.
- **Rotating a token**: **Rotate** issues a replacement; the old token keeps working for **24 hours** while you update Okta. If a token may have leaked, use **Revoke**, which stops it immediately.
- Group external IDs are empty for Okta (Okta sends none). Empty value does not affect sync. Renaming a group pushes the new name; linked teams keep their binding.

### 7.6 Microsoft Entra ID SCIM setup

Note: Entra admin completes; org admin generates credentials. Set up Azure AD SSO first.

1. **Credentials**: same Admin > Authentication > Generate SCIM credentials. Use the **Entra variant** of the URL:
   - `https://api.app0.resolve.ai/scim/v2/i/<your-connection-id>?aadOptscim062020`
   - The `?aadOptscim062020` suffix makes Entra send standards-compliant update operations. Resolve accepts the URL with or without the suffix.
   - Token shown once.
2. **Add provisioning**: Azure Portal > **Entra ID > Enterprise applications** > ResolveAI > **Provisioning** > **Get started** > **Provisioning Mode** = **Automatic**.
3. **Admin Credentials**: **Tenant URL** = Entra variant URL; **Secret Token** = SCIM token. **Test Connection**, then **Save**.
4. **Mappings** > **Provision Microsoft Entra ID Users**:
   - Warning: Entra maps `userPrincipalName` to `userName` by default. A UPN is often not an email. Change `userName` to **`mail`**.
   - Mapping table:

| Resolve attribute | Entra source |
| - | - |
| `userName` | `mail` |
| `name.givenName` | `givenName` |
| `name.familyName` | `surname` |
| `active` | account enabled state |

   - Only `userName` is required.
   - Resolve **refuses users whose `mail` is empty**. It does not invent an address. Populate `mail` or exclude those users from scope.
5. **Scope and on**: **Settings** > scope = everyone assigned to the app, or all users and groups. Assign users and groups. **Provisioning Status** = **On**. **Save**.
   - Entra runs an initial cycle then follows its own schedule. Confirm people appear under Admin > Authentication.
   - Warning: wait for the user cycle to finish before relying on groups.
6. Groups: Entra pushes in-scope groups automatically. Link them to teams in Resolve.

Entra troubleshooting:
- **Test Connection fails**: Tenant URL must use the Entra variant with `?aadOptscim062020` and the `api.` host.
- **People provisioned with the wrong address, or refused**: `userName` still mapped from `userPrincipalName`. Change to `mail`.
- "Email domain is not configured..." (7.4).
- **Large group change looks half applied**: Entra sends one request per member; refresh after a few seconds.
- **Disabling an account**: setting inactive freezes the account and ends sessions; the record is retained, not deleted.

### 7.7 Directory sync: field mapping summary

| Resolve SCIM field | Okta source | Entra source |
| - | - | - |
| `userName` (must be email) | `user.email` | `mail` (changed from default UPN) |
| `givenName` | `user.firstName` | `givenName` |
| `familyName` | `user.lastName` | `surname` |
| `active` | (deactivate action) | account enabled |

- Unique identifier for users: `userName` (Okta). Entra's unique identifier is not stated.

---

## 8. Sign-in enforcement

Source: `[scim-sign-in-enforcement.md]` unless stated.

- Restricts sign-in to people in the synced directory.
- **Off until you turn it on.** Resolve shows the access change before enabling; the confirm button names the consequence.
- Groups become linkable as soon as pushed; enforcement is separate (see section 9).

**Preconditions (comparison built only when)**
- Sync health is **healthy**. Otherwise the banner reads **"Needs attention: the last directory push failed"** with the reason. Fix the connection first.
- The directory contains at least one **active** user.
- Enabling must not remove every admin.

**Review procedure**
1. **Admin > Authentication** > **Sign-in enforcement** > start the review.
2. Resolve computes the comparison and opens **Review access changes**.
3. The dialog shows how many people can sign in today and groups changes into:

| Category | Who is in it |
| - | - |
| **Removals** | People who can sign in today and would lose access |
| **Additions** | People in the directory who would gain access |
| **Unaffected** | People who keep access either way |

- Admins who would lose access are marked.
- Confirm button text:
  - No one loses access: **Enable sign-in enforcement**.
  - Otherwise: **Remove N users and enable sign-in enforcement**, styled as destructive.

**Important limit (warning box)**
- The lists include only people Resolve already knows. They cannot include someone who would be created on first sign-in.
- Read the comparison as "who is affected among people we already know about". It is not the full set.
- Enabling also ends just-in-time creation for everyone else at the domain.

**Stale comparison**: if the directory changes after the comparison is built, Resolve refuses the confirmation. Start the review again.

**Turning off**: **Turn off sign-in enforcement** in the same section. People outside the directory can sign in again and JIT creation resumes.

**Push failure while on**: enforcement stays on. A broken directory does not reopen sign-in. The imported directory stays stale until the provider pushes again.

---

## 9. Team membership from groups (team-group mapping)

Source: `[team-group-mapping.md]` unless stated.

### 9.1 Supported group sources

| Source | Group type | Members | Setup |
| - | - | - | - |
| Identity provider | Directory group sent over SCIM | Everyone in the group | Directory Sync (SCIM) |
| PagerDuty | Escalation policy | Everyone on the schedules the policy uses, plus users it targets directly | PagerDuty page, with an API token |
| Grafana IRM | On-call schedule | Everyone in the schedule's current rotations, **not** including overrides | Grafana page |
| Rootly | A team | Everyone on the team | Connect Rootly with an API key |

- On-call groups include everyone in the rotation, not just the person on call. Membership does not change when a shift changes.
- Gap: `[teams-api.md]` lists more sources (Datadog and incident.io as well). See section 15.

### 9.2 Sync timing

- Okta sends group changes when they happen.
- Microsoft Entra ID sends changes on its provisioning cycle, about every **40 minutes**.
- Resolve reads groups from PagerDuty, Grafana IRM and Rootly about every **10 minutes**.
- Within a linked team, Resolve updates within seconds of receiving a change.
- A group has no effect until linked to a team. Linking does not require sign-in enforcement.

### 9.3 Matching people to Resolve users

- Identity-provider groups contain users already provisioned to Resolve.
- On-call groups are matched by **email address**, case-insensitive.
- A person who does not match a Resolve user is left off the team.

### 9.4 Linking a group

- Permission: you must be an admin of the team or an organization admin.
- Steps:
  1. Open the team > **Members**.
  2. Choose a group for the **Member** role, the **Admin** role, or both.
  3. Confirm.
- Resolve updates the team immediately.

**Warning**: linking replaces the team's members with the group's members. Resolve removes anyone not in a linked group, **including people added by hand**.

Rules:
- **One group per role**: one group for Members, one for Admins.
- **One source per team**: both groups from the same source. Example: cannot use an Okta group for Members and a PagerDuty escalation policy for Admins.
- **Admins keep their own access**: a team admin cannot link a group that would remove their own Admin role. Add yourself to the Admin group first, or ask an org admin.
- **The organization-wide team cannot be linked** (it contains every user).

### 9.5 Roles

- Each person gets the role of the group they are in. A person in both groups gets **Admin**.
- Removed from the Admin group but still in the Member group: becomes Member and stays on the team.

### 9.6 While a team is linked

- You cannot add or remove members by hand. Change the group in its source or unlink.
- When a group is deleted in its source, people only in that group are removed from the team.

### 9.7 Unlinking

- If the team has another linked group: people only in the unlinked group are removed.
- If the last group is unlinked: all members are removed. You can then add members by hand.

### 9.8 Team membership and sign-in

- Team membership does not give access to Resolve.
- A linked group can add a person to a team before their first sign-in.
- Sign-in, and sign-in enforcement if on, control who can use Resolve.

### 9.9 Troubleshooting

- **Some people in the group are missing**: not matched to a Resolve user. Identity-provider group: provision users before pushing the group. On-call group: check the on-call tool's email matches the Resolve email. Identity-provider: team updates next time the provider pushes. On-call: updates within about 10 minutes.
- **Team did not change**: if no one in the group matches, Resolve leaves the team unchanged instead of removing every member.
- **Large change partly applied**: each member arrives as a separate request (50 people = 50 requests). Resolve waits about **3 seconds** after the last request, then updates once. Refresh after a few seconds.
- **Change in source not visible**: Resolve updates within seconds of receipt. The provider decides when to send. Entra: allow up to 40 minutes. On-call sources: up to 10 minutes. Confirm the source sent the change.

---

## 10. Teams API

Source: `[teams-api.md]` unless stated.

### 10.1 Status and scope

- **Preview**: enabled per organization. To enable, contact `help@resolve.ai`.
- Until enabled, every endpoint returns **403** with code `api_disabled`.
- Manageable parts of a team:

| Part of a team | Teams API |
| - | - |
| Name and description | Read and write |
| Membership: directory group bindings and additional members | Read and write |
| Communication channels (Slack, MS Teams) | Read and write |
| Alert filters | Read only |

- Resolve also changes channels and alert filters itself (for example when someone accepts a suggestion in Resolve). Expect those changes when reading.

### 10.2 Base URL and authentication

- Base URL: `https://agent.resolve.ai/api/v1`. Organizations with their own Resolve host use that host instead.
- JSON requests and responses.
- Header: `Authorization: Bearer <your-token>`.
- Create the token in **Admin > API Tokens**, by an organization admin.
- The token acts with its creator's current roles:
  - The token decides the organization. A request never names one. A team of another organization returns `404`.
  - Missing, invalid or expired token, or creator deactivated: `401`.
  - Creator not an organization admin: `403`. If the creator loses admin or leaves, create a new token and update the pipeline.
- Best practice (warning): never store credentials in plaintext in config files or source control; keep the token in the CI secret store.

### 10.3 The team document

```json
{
  "id": "Xb2kQ9vLm3TfR7wYc1NpA",
  "version": 7,
  "schemaVersion": 1,
  "spec": {
    "displayName": "Payments",
    "description": "Checkout and ledger services",
    "communicationChannels": {
      "channels": [
        {
          "key": { "integrationInstanceId": "<slack integration id>", "slack": { "channelId": "C07PAYALERTS" } },
          "purposes": ["ALERTS"]
        }
      ]
    },
    "alertFilters": { "filters": [] },
    "membership": {
      "groupBindings": [{ "groupId": "pD7rT2xN9qLs4KvB0cWeJ", "role": "MEMBER" }],
      "additionalMembers": [{ "email": "alice@example.com", "role": "ADMIN" }]
    }
  }
}
```

| Field | Set by | Description |
| - | - | - |
| `id` | Resolve | Never changes, even on rename |
| `version` | Resolve | Changes on every change; also the `ETag` header |
| `schemaVersion` | You | Currently `1` |
| `spec.displayName` | You | Unique among the org's teams. Required on create |
| `spec.description` | You | Optional; empty if omitted |
| `spec.communicationChannels` | You | Slack (`channelId`) or MS Teams (`conversationId`) channels with purposes such as `ALERTS`. Optional. Responses are sorted |
| `spec.alertFilters` | Resolve | Read only. A write containing it returns `400` `unsupported_section` |
| `spec.membership` | You | Group bindings and additional members |

- Channel key shape for Slack: `integrationInstanceId` plus `slack.channelId`. Teams uses `conversationId` (per the field table).
- Channel purposes shown: `ALERTS`. Other values not listed in this group.

### 10.4 Endpoints

| Method and path | Purpose | Required headers | Success |
| - | - | - | - |
| `GET /teams` | List teams (`id`, `displayName`, `version`), paged | none | `200` |
| `GET /teams?displayName=<name>` | Find team by exact name | none | `200` |
| `POST /teams` | Create | none | `201`, `ETag`, `Location` |
| `GET /teams/{id}` | Read | none | `200`, `ETag` |
| `PATCH /teams/{id}` | Update sections sent; `?dryRun=true` previews | `If-Match` | `200`, new `ETag` |
| `DELETE /teams/{id}` | Delete | `If-Match` | `204` |
| `GET /groups` | Find directory groups to bind | none | `200` |
| `GET /integrations?integrationKey=slack` | Find connected integrations and their IDs | none | `200` |

**List**: `limit` default 100, max 500. Use `nextCursor` as `?cursor=`; `null` on last page. Example: `GET /teams?limit=50`.

**Create**
- Body: `schemaVersion`, `spec` with `displayName`, optional `description`, optional `membership`.
- Response `201` with full document, `ETag`, `Location: /api/v1/teams/<id>`.
- Name exists: `409` `name_conflict` with the existing team id. Retried creates never duplicate.
- Without `membership`: the token creator joins as admin. With `membership`: the declared roster is the entire team, so declare admins you want.

**Update (PATCH)**
- Send only sections to change. An omitted section stays. A sent section **replaces that section completely**.
- Must send `If-Match: "<version>"`.
- `?dryRun=true` shows the change without saving. Dry run returns `dryRun: true`, `changes` per section, and the `ETag` does not change. A dry run does not run every check (a taken name or unknown channel can still preview as success).
- If there are pending Resolve changes awaiting review touching the same parts, the update succeeds and replaces them; response lists them in `supersededProposals`.

**Delete**: `DELETE /teams/{id}` with `If-Match`. Response `204`.

**Find a group**: `GET /groups?provider=PAGERDUTY&name=Payments%20on-call`. Response includes `id`, `provider`, `integrationInstanceId`, `providerId`, `name`, `memberCount`. Filters: `provider` (`SCIM`, `PAGERDUTY`, `IRM`, `ROOTLY`, `DATADOG`, `INCIDENT_IO`), `name`, `providerId`, `integrationInstanceId`. Use returned `id` as `groupId`.

### 10.5 Membership model

- Two sources, usable together:
  - **Group bindings** (`groupBindings`): a directory group and its role. Groups from SCIM, PagerDuty, Grafana IRM, Rootly, Datadog or incident.io. Resolve keeps the team in step with the group. At most one group per role, all from one provider.
  - **Additional members** (`additionalMembers`): people added by email. Each email must match an organization user; provision via SCIM first.
- Roles: `MEMBER` or `ADMIN`. A person in a bound group and also an additional member gets the **higher** role. If they leave the group, the additional-member entry stays.
- **Directory-managed admins**: bind a second group with role `ADMIN`. That group becomes the source of admins, and the team's additional admins are removed.
- **Replacing**: sending `membership` replaces it all. Omitting keeps it. Empty lists remove all bindings or additional members.
- Contradiction with `[team-group-mapping.md]`: see section 15.

### 10.6 Concurrency

- Read returns `ETag` (the version). `PATCH` and `DELETE` must send it back unchanged in `If-Match`. Treat as opaque.
- Stale version: `412` `stale_version`; read again and retry. `details.currentVersion` gives the new version.
- Missing `If-Match` on PATCH/DELETE: `428` `precondition_required`.
- Version changes on every change from any source (API, Resolve UI, Slack, accepted suggestion). People joining or leaving a bound group do **not** change it.

### 10.7 Errors

| Status | `code` | When |
| - | - | - |
| 400 | `invalid_input` | Body or parameter invalid. `details` lists field errors |
| 400 | `unknown_email` | An additional member's email matches no user. Nothing written. `details` lists all unmatched emails |
| 400 | `unsupported_section` | Write contains a read-only section (e.g. `alertFilters`) |
| 401 | `unauthorized` | Token missing, invalid or expired |
| 403 | `forbidden` | Token creator is not an organization admin |
| 403 | `api_disabled` | Teams API not enabled for the org |
| 404 | `not_found` | No such team or group in the org |
| 409 | `name_conflict` | Another team has the name. `details.existingTeamId` |
| 412 | `stale_version` | Team changed since read. `details.currentVersion` |
| 428 | `precondition_required` | `If-Match` missing on PATCH or DELETE |
| 429 | `rate_limited` | Too many requests. Wait for `Retry-After` seconds |

- Error body shape: `{ "error": "<message>", "code": "<code>", "details": { ... } }`.

### 10.8 Limits

| Item | Limit |
| - | - |
| Reads per token | 600 per minute |
| Writes per token | 120 per minute |
| Teams per list page | 100 default, 500 max |
| Communication channels per team | 50 |
| Group bindings per team | 2 (one per role) |
| Additional members per team | 500 |

### 10.9 Compatibility policy

- Send `schemaVersion` with every write. Resolve changes only fields your version knows.
- Responses may contain unknown fields: ignore them. **Requests with unknown fields are refused.**
- Treat enum values (roles, channel purposes) as open strings.
- Breaking changes ship only under `/api/v2`, with notice before `/api/v1` changes.

---

## 11. Chat app surfaces: Slack and Microsoft Teams

### 11.1 Resolve app for Slack

Sources: `[app-for-slack.md]` unless stated.

**Purpose**: investigate alerts autonomously in incident channels, and ask questions of observability data interactively.
- Access: "To get access to the ResolveAI application, request a demo." (Gated.)

**Read tools (Slack)**
- Read channel messages and threads
- Search messages
- Read change announcements from change event channels
- Search channels, list channels Resolve is in, list a channel's members
- Search users and read user profiles
- List user groups and members
- Read canvases and text files, and get details of other files
- Get reactions on a message
- List messages Resolve has scheduled

**Write tools (Slack)**
- Post, schedule, edit and delete its own messages and thread replies
- Reply with a message only one person can see (ephemeral)
- Add and remove its own emoji reactions
- Pin and unpin messages
- Create and edit canvases
- Invite people to a channel
- Set a channel's topic and purpose

- Permission management: see `[tool-permissions.md]`.

**Install (Connect Resolve to Slack)**
1. Log in at `agent.resolve.ai`; open **App Integration** at `agent.resolve.ai/integrations/slack/connect`.
2. Add a **Name**; click **Install Application**.
3. In Slack pick the workspace (top right) and click **Allow**.
4. Invite: in the alerts channel (e.g. `#monitoring-alerts-webstore`), type `/add` > **Add apps to this channel** > search **Resolve** > **Add**.
5. List monitored channels: `/resolve list-channels`.

**Required bot scopes (29)**

| OAuth scope | Use |
| - | - |
| `app_mentions:read` | Receive @Resolve messages |
| `assistant:write` | Set chat titles and suggest prompts in the agent pane |
| `canvases:read` | Read canvases in conversations Resolve is in |
| `canvases:write` | Create and edit canvases, share in channels |
| `channels:history` | Read messages and threads in public channels |
| `channels:read` | Find public channels, details, members |
| `channels:write.invites` | Invite to public channels |
| `channels:write.topic` | Set topic and description of public channels |
| `chat:write` | Send, edit, schedule, delete own messages |
| `commands` | Add slash commands such as `/resolve` |
| `files:read` | Read files and images in conversations |
| `files:write` | Upload files and images such as charts |
| `groups:history` | Read messages in private channels Resolve is in |
| `groups:read` | Details and members of private channels |
| `groups:write.invites` | Invite to private channels |
| `groups:write.topic` | Set topic of private channels |
| `im:history` | Read DMs with Resolve |
| `im:read` | Basic info about DMs with Resolve |
| `im:write` | Send DMs to people |
| `links:read` | See Resolve URLs in messages |
| `links:write` | Preview Resolve URLs in messages |
| `mpim:history` | Read messages in group DMs |
| `mpim:read` | Basic info about group DMs |
| `pins:read` | View pinned messages and files |
| `pins:write` | Pin the agent summary message in incident channels |
| `reactions:read` | Read emoji reactions |
| `reactions:write` | Add and remove own reactions |
| `usergroups:read` | Look up user groups (e.g. on-call group) and mention them |
| `users:read` | Look up people |
| `users:read.email` | Match Slack users to Resolve users by email |

**Required user scope (1)**: `channels:read`, to view basic information about public channels on behalf of the user who installs the app.

**Optional bot scopes (2)**
- `channels:join`: join public channels configured through an incident webhook or team settings. **On by default**; if declined, add Resolve to those channels manually.
- `search:read.public`: search public Slack channels when asked to search Slack.
- To grant more scopes: a workspace admin reinstalls from the App Integration page.

**Overview**: connects to Datadog, Grafana, Kubernetes, GitHub and similar; aims to reduce MTTR (vendor claim; no metrics given on this page).

**Ways to reach Resolve in Slack**
- Mention `@Resolve` in any joined channel. Answers in Slack and links to the investigation.
- Reply in a thread with `@Resolve` to follow up; context kept. In incident channels with **Proactively share insights** on, follow-ups in a thread Resolve is part of need no new mention.
- `@Resolve /rca` in an alert message thread: investigate on demand, even if no auto-investigation filter matched.
- **Watch rules**: ask in plain language (example: "watch #deploys for rollbacks, check the SLO dashboard, and DM me if things are trending poorly"); creates an event-driven task. Several watch rules per channel. Details at `docs.resolve.ai/tasks.md#when-tasks-run` (not in group).
- Direct messages with Resolve (see `docs.resolve.ai/chats.md`, not in group).
- `/resolve list-channels`: alert channels monitored across the org.
- Stop Resolve responding: open channel > channel name > **Integrations** > **Apps** > remove **Resolve**. Limit who can add apps through Slack's workspace app-management settings.

**Three channel connection modes**

| Mode | How connected | Answers `@Resolve` | Team context | Acts without a mention |
| - | - | - | - | - |
| Team channel, type **Alert** | Team settings > Slack channels, type Alert | Yes | Yes | Matches alert messages to alerts. For alerts matching an auto-investigation filter, replies with progress and updates |
| Team channel, type **Change event** | same, type Change event | Yes | Yes | Reads deploy and release notifications as change events. Does not post on its own |
| Team channel, type **General** | same, type General | Yes | Yes | Nothing; discussion only |
| Channel Resolve was invited to | `/invite @Resolve` or mention | Yes | No | Nothing. Alerts there are not auto-investigated |
| Incident channel | Name matches an incident pattern (example `inc-*`), or created by an incident webhook | Yes, with current incident investigation state | The incident's context | Runs an incident investigation in the background. With **Proactively share insights**: posts evidence-backed findings and answers thread follow-ups. With **Catch up new participants**: sends new joiners a private summary |

- Each turn needs a fresh `@Resolve` mention, except the incident-channel exception.
- Org-wide settings for proactivity: **Decide how Resolve acts**. Incident channels: see `docs.resolve.ai/incident-channels.md` (not in group).

**Auto-investigations (team-level)**
1. ResolveAI > **Team Knowledge** (`agent.resolve.ai/teams`).
2. Open or create a team.
3. Tab **Alerts**.
4. Create an **alert filter** for the important alerts.
5. Turn on **Auto-Investigate** for the filter; save.
6. Matching new alerts are investigated automatically.
7. To respond in Slack, add the channel as an **Alert** channel under **Slack channels**.
- Alerts with no matching filter, or auto-investigation disabled, are not auto-investigated but can be investigated with `@Resolve /rca` in the Slack thread.
- Filters decide **which alerts** are investigated. Slack alert channels decide **where** Resolve sees and responds in Slack.

**Feedback**: 👍 and 👎 on responses and investigation output. Recorded for ResolveAI quality review. Not automatically converted into long-term memory. Org-specific memory comes from connected and curated Team Knowledge (runbooks, best practices, dashboards). See `docs.resolve.ai/team-knowledge`.

**Support**: `help@resolve.ai`; Privacy policy linked.

### 11.2 Resolve app for Microsoft Teams

Sources: `[app-for-ms-teams.md]` unless stated.

**Supported features table**

| Feature | Status |
| - | - |
| Chat: ask questions and query data via `@ResolveAI` | Supported |
| Incident investigations in incident channels, threads, group chats | Supported |
| Proactive alert investigations when an alert fires | Supported |
| Change Events from deploy, release or infrastructure posts in a channel | **Coming soon** |

**Prerequisites**: if the org restricts third-party Teams apps, a Teams admin must allow the app and grant admin consent. Otherwise end users can install from the Microsoft Teams marketplace (listing link in source).

**Tools (Teams)**
- Limits:
  - Only where the app is installed. Reads and posts only in teams and group chats where installed, and one-to-one chats people start with the app.
  - Only what the person asking can see: reads a channel or chat only when the asker is a member or asked from it.
  - No file contents. For SharePoint or OneDrive attachments, only the file name and link.
  - Only its own messages: can edit, delete or react only as itself.

Read tools (Teams):
- Read messages and threads in channels and group chats
- Find channels and group chats by name
- List channels and group chats a person is in, among those the asker is also in
- List members of a channel or group chat
- Find a person by name or email, to mention them. Searches members of installed teams and chats; an exact email is checked against the organization's directory
- Read images pasted into messages; get names and links of attached files
- Get reactions on a message
- Check app installation in a team or group chat and its permissions

Write tools (Teams):
- Post messages and thread replies
- Edit its own messages
- Delete its own messages. **A person must approve each deletion.**
- Add and remove its own reactions

**Installation (steps)**
1. Install ResolveAI from the Teams marketplace.
2. Admin consent: Teams Admin Center (`admin.teams.microsoft.com`) > **Teams Apps** > ResolveAI > **Grant admin consent**. If the org restricts third-party apps, also allow ResolveAI under **Org-wide app settings** or **App permission policies**.
3. Add to a channel (**[ + ]** icon) or group chat (**Add agents and bots**). It may take a few minutes to appear.
4. Configure channel: the app posts a welcome card with **Configure Channel**. Channel types:
   - **General**: @-mention Resolve to ask questions in any team channel.
   - **Alerts**: Resolve proactively investigates alerts posted; team can @-mention for follow-ups.
   - **Incident**: Resolve acts as incident responder, investigating with channel context and posting findings.
   - How Resolve recognises incidents across the org (one channel, one group chat, or one thread per incident in a standing channel) is set in **Admin > Incident Channels**.
5. Authenticate: first add prompts sign-in to the ResolveAI organization.
6. Chat examples given: `@ResolveAI get 5 error log lines from <clusterName>`; `@ResolveAI list a few alerts from PagerDuty from the last 6 hours`.

**Commands** (mention the bot; a leading slash is optional)

| Command | Effect |
| - | - |
| `@ResolveAI configure` | Reopen the channel configuration card to change type (General / Alerts / Incident) |
| `@ResolveAI subscribe` | Subscribe the channel to proactive alert responses |
| `@ResolveAI unsubscribe` | Stop proactive responses in the channel; direct @-mentions still work |
| `@ResolveAI list` | List all channels in the org subscribed to proactive investigations. Tenant-wide |

- `subscribe` and `unsubscribe` are not available in **Incident** channels. Change the type first with `configure`.

**Incident models (Teams)**: **Thread per incident**, **Group chat per incident**, **Channel per incident**. Chosen in **Admin > Incident Channels**.

### 11.3 Microsoft app permissions (Teams RSC and Graph)

Sources: `[app-permissions.md]`.

- App installed in `team` and `groupChat` scopes.
- Six RSC permissions (resource-specific consent: scope limited to the team or chat where installed):

| Permission | Scope | Description |
| - | - | - |
| `ChatMessage.Read.Chat` | Chat | Read messages in a group chat where installed |
| `TeamsAppInstallation.Read.Chat` | Chat | Check installation and permissions in a group chat |
| `ChannelMessage.Read.Group` | Team | Read channel messages in an installed team; lets Resolve follow an incident channel without an @mention |
| `ChannelSettings.Read.Group` | Team | Read a channel's type (standard, private, shared) to list members |
| `ChannelMember.Read.Group` | Team | List members of private and shared channels |
| `TeamsAppInstallation.Read.Group` | Team | Check installation and permissions in a team |

- If the app was installed before a permission was requested, a team owner or chat member must update the app and consent again.
- One tenant-wide Microsoft Graph permission: `User.ReadBasic.All` (Application type; granted once by a Microsoft admin for the tenant). Reads basic profile details (name, email) so Resolve knows who sent a message. Cannot read messages, files or calendar.
- Without `User.ReadBasic.All`: Resolve may not know who sent some messages, and the integration's health check shows a warning.

---

## 12. Resolve MCP server, MCP migration and REST API

### 12.1 Resolve MCP server (Resolve as an MCP server)

Source: `[resolve-mcp-server.md]` unless stated.

- Purpose: use ResolveAI as an MCP server from a coding agent or any MCP client.
- Note: this is different from Resolve calling other MCP servers (page `mcp-integrations.md`, not in group).
- Easiest route: install the plugin (Claude Code, Codex, Cursor, Devin), which wires MCP and OAuth sign-in. See section 13.

**Endpoint and transport**
- URL: `https://agent.resolve.ai/mcp/v2`
- Transport: Streamable HTTP, **stateless** (no session management).

**Authentication (two ways)**
- **OAuth**: clients that support it (Claude Code, Codex, Devin) discover Resolve OAuth and prompt sign-in on first connect.
- **API token**: personal token from **User menu > Personal API Tokens**, or organization token from **Admin > API Tokens** for shared or service use. Send as `Authorization: Bearer <token>`.
- UNCLEAR: the REST page calls the personal token location **User menu > API Tokens** (no "Personal"). See section 15.

**Tools (11)**

| Tool | Description |
| - | - |
| `ask` | Send a question or request in a new or existing chat or investigation |
| `start_investigation` | Start a deep root-cause investigation from a problem description |
| `steer_investigation` | Send a finding, hypothesis or directive into an active investigation |
| `get_investigation` | Full state: report, theories, alerts, mitigations, resolution timing |
| `list_investigations` | List by team, run type, use case, label and time range |
| `get_chat` | Messages and current state of a chat |
| `list_chats` | List recent chats |
| `list_alerts` | List and filter alerts |
| `read_file` | Read a file path Resolve returned (cited evidence, report sections) |
| `upload_attachment` | Upload an attachment for a chat or investigation |
| `submit_feedback` | Feedback on an investigation, chat answer or the product |

**Live progress**
- `ask`, `start_investigation` and `steer_investigation` may return a `stream_command`: a self-contained `curl` for live progress.
- The host agent runs it as a background process and reads stdout until done.
- The command carries a **short-lived scoped watch token**; no API key is needed.

**Usage and billing**
- `ask` may start a new billable chat or continue an existing one, depending on context. The MCP client chooses the tool. To follow up on an existing chat, ask which chat you are in and continue there.
- Chats carry across platforms (example: start in Slack, continue in Codex).
- `start_investigation` starts a new **billable** deep investigation.
- Follow-up questions or steering of an existing investigation: from the plugin or MCP. If the investigation was not started from the plugin or MCP, **join it first**.

**Resolution timing in `get_investigation`**: returned as `mttr_metrics` in snake_case (`first_hypothesis`, `converged_rca`, `investigation_end`, each with `at` and `elapsed_seconds`, plus `measured`). Defined in `[resolve-rest-api.md]` 12.3.

### 12.2 Migrating from the MCP beta

Source: `[migrating-from-the-mcp-beta.md]` unless stated.

- Moved from `/mcp` to `/mcp/v2`. OAuth and plugin install flow now used.
- Old endpoint and tools kept for reference only.

**Migration steps**
1. Remove the old Resolve MCP entry from the host config.
2. Remove any old `RESOLVE_API_KEY` from the shell profile or host config.
3. Install `resolve-ai` from the plugin marketplace (see `ai-assistant-plugins.md`).
4. Sign in with OAuth when prompted.
5. Restart the host. `/mcp` should show `resolve` connected.

**MCP-only setup (no plugin)**
- URL: `https://agent.resolve.ai/mcp/v2`.
- Auth: `RESOLVE_API_KEY` sent as a bearer token. Source says to see "Authentication" in `ai-assistant-plugins` for how to generate one. (UNCLEAR: that section describes OAuth only, with no API key generation; see section 15.)
- Static header config:

```jsonc
"resolve": {
  "type": "http",
  "url": "https://agent.resolve.ai/mcp/v2",
  "headers": { "Authorization": "Bearer ${RESOLVE_API_KEY}" }
}
```

- Codex (TOML):

```toml
[mcp_servers.resolve]
url = "https://agent.resolve.ai/mcp/v2"
bearer_token_env_var = "RESOLVE_API_KEY"
```

- Cursor (`mcp.json`, env var form `${env:NAME}`):

```jsonc
"resolve": {
  "type": "http",
  "url": "https://agent.resolve.ai/mcp/v2",
  "headers": { "Authorization": "Bearer ${env:RESOLVE_API_KEY}" }
}
```

- MCP-only setup does not give the plugin's bundled skills, only the same tools.

**Legacy reference (old `/mcp` server, accordion)**
- Endpoint: `https://agent.resolve.ai/mcp`, Streamable HTTP, stateless.
- Setup for Claude Code in `.mcp.json` with `Authorization: Bearer ${RESOLVE_API_KEY}`; set env var, restart.
- Legacy tools:

| Tool | Parameters | Notes |
| - | - | - |
| `resolve_start_chat` | `message` (required) | Start a conversation; returns full response text and a canvas URL |
| `resolve_start_investigation` | `message` (required), `canvasId` (optional) | Deep RCA-style investigation; returns transition message, canvas URL and canvas ID. Equivalent to toggling **Deep Investigation** in the chat UI |
| `reply` | `canvasId` (required), `message` (required) | Follow-up in an existing conversation |
| `resolve_list_investigations` | `startTime` (required), `endTime` (required), `labels` (optional object) | Find past investigations; labels AND-ed |
| `resolve_get_investigation` | `canvasId` (required) | Full details, status, RCA reports, theories |

- Legacy notes: `resolve_start_chat` blocked until Resolve finished; simple questions returned in under a minute. Deep investigations: `resolve_start_investigation` preferred (returned canvas URL quickly). Including `/rca` in a `resolve_start_chat` message also worked. Each tool call independent; no session state.

### 12.3 Resolve REST API

Source: `[resolve-rest-api.md]` unless stated.

- Purpose: query investigations and Satellite metadata from scripts, dashboards or any HTTP client.
- Coding agents and MCP clients should use the plugins instead.

**Authentication**
- Bearer token on all requests.
- Recommended: personal token from **User menu > API Tokens**; actions attributed to the user.
- Shared or organization scripts: organization token from **Admin > API Tokens**.
- Header: `Authorization: Bearer <your-token>`.

**List Satellites**
- `GET /api/v1/satellites`. Lists retained metadata for individual Satellite replicas (connected and disconnected).
- Requires a bearer token whose **creator currently has the admin role**.
- Query parameters:

| Parameter | Type | Description |
| - | - | - |
| `limit` | integer | 1 to 200. Default 100 |
| `cursor` | UUID | `nextCursor` from the previous response |
| `from` | ISO 8601 datetime | Replicas last seen at or after this time |
| `to` | ISO 8601 datetime | Replicas last seen before this time |

- `from` must be earlier than `to` when both given. Include a timezone. Keep the same filters on the next page.
- Example: `GET /api/v1/satellites?limit=100&from=2026-12-01T00%3A00%3A00Z`.
- Response fields per satellite: `id` (UUID), `satelliteGroupId`, `hostName`, `firstSeenAt`, `lastSeenAt`, `lastConfigChangeAt` (null if none recorded). Top level: `satellites`, `nextCursor`.
- `hostName`: hostname the Satellite reports; for Kubernetes, helps identify the pod.
- `firstSeenAt`: when Resolve first observed the replica after metadata tracking was enabled; not the installation time.
- `lastSeenAt`: checkpointed about every **5 minutes** while connected.
- Metadata retained **30 days** after last observation. A replica returning after expiry can get a new ID and first-seen time.
- Rate limit: **120 requests per minute per token**; `429` with `Retry-After` in seconds.

**Trigger an investigation**
- `POST /api/v1/investigations`, base `https://agent.resolve.ai`.
- Requires a **personal token**. Organization tokens get `401` because every investigation is attributed to a real user.
- Body: exactly one of:

| Field | Type | Description |
| - | - | - |
| `source` | string | Free-form problem text (example: built from a ServiceNow incident short description) |
| `alertId` | string | `alert.id` of an alert already ingested |

- Returns `202 Accepted` immediately; investigation continues in background. Poll Get Investigation until `isComplete` is `true`.
- Response: `canvasId`, `canvasUrl` (`https://agent.resolve.ai/canvas/<id>`). `canvasUrl` is the link to paste into ServiceNow work notes.
- Errors:

| Status | Cause |
| - | - |
| 400 | Body does not contain exactly one of `source` or `alertId`, or the referenced event is not an alert |
| 401 | Organization token used instead of personal token |
| 404 | `alertId` not found in the org |

- To find an alert for an incident labelled with its INC number: `GET /api/v1/investigations?startTime=...&label.number=INC12345678`, then trigger by id.

**List investigations**
- `GET /api/v1/investigations`
- Query parameters:

| Parameter | Type | Description |
| - | - | - |
| `startTime` | ISO datetime | Start of window. Default 1 hour ago |
| `endTime` | ISO datetime | End of window. Default now |
| `cursor` | string | Pagination cursor |
| `label.*` | string | Filter by alert labels (e.g. `label.service_name=checkout-api`). Multiple labels AND-ed |

- Response: `investigations[]` with `canvasId`, `name`, `alert {id, name, labels}`, `createdAt`; plus `nextCursor`.

**Get investigation details**
- `GET /api/v1/investigations/:canvasId`.
- Returns status, completion state and report files.
- Response fields: `canvasId`, `name`, `status` (example value `stopped`), `isComplete`, `reportFinishedAt`, `mttrMetrics`, `reports[]`.
- Each report: `filePath` (examples `/problem.md`, `/status_update.md`), `versions[]` with `versionId`, `createdAt`, `content`.
- Known report file types in source: problem summary, status updates, theories.

**Resolution timing (`mttrMetrics`)**
- `null` while running.
- Milestones:

| Field | Meaning |
| - | - |
| `firstHypothesis` | When the report first stated a candidate root cause |
| `convergedRca` | When the report settled on its final root cause |
| `investigationEnd` | When the investigation finished |
| `measured` | `true` when milestones measured from report revision history; `false` when only `investigationEnd` is known |

- Each milestone has `at` and `elapsedSeconds`. `elapsedSeconds` excludes time waiting on a human response, so it is deliberately not `at` minus start.
- `investigationEnd` always present. If `measured` is true, `convergedRca` is always present; only `firstHypothesis` may be absent (a report that never states a cause).
- Example average-time-to-RCA script in source (jq over `convergedRca.elapsedSeconds`).

---

## 13. AI assistant plugins and the admin plugin

### 13.1 ResolveAI plugin (`resolve-ai`)

Sources: `[ai-assistant-plugins.md]`, `[resolve-mcp-server.md]`.

- Hosts: Claude Code, Codex, Cursor, Devin.
- Repo: `resolve-ai-oss/resolve-ai-plugins` on GitHub.
- Use cases listed:
  - Pull production context before a risky change (traffic, telemetry coverage, baseline error rate, recent deploys, open alerts).
  - Join an incident or investigation; pull findings; steer with local context; run parallel threads in shared context.
  - Drive reliability sprints and on-call work from the editor.
  - Wire Resolve into your own skills.

**Install paths**

| Host | Steps |
| - | - |
| Claude Code, option 1 | `/plugin marketplace add anthropics/claude-plugins-community`; then `/plugin install resolve-ai@claude-community`. Restart; `/mcp`; authenticate |
| Claude Code, option 2 | `/plugin marketplace add resolve-ai-oss/resolve-ai-plugins`; then `/plugin install resolve-ai@resolve-ai-plugins`. Restart; `/mcp`; authenticate |
| Codex | `codex plugin marketplace add resolve-ai-oss/resolve-ai-plugins`; `codex plugin add resolve-ai@resolve-ai-plugins`; `codex mcp login resolve`. Restart; `/mcp` shows `resolve` |
| Cursor, option 1 | Cursor marketplace listing `cursor.com/marketplace/resolve-ai`, **Add to Cursor**, or `/add-plugin resolve-ai`. Enable; authenticate |
| Cursor, option 2 | Cursor Dashboard > Plugins > add team marketplace from the repo URL; assign distribution groups; install `resolve-ai`; restart. `resolve` appears in Settings > MCP |
| Devin, web | Customize > Plugins; scope **Myself** (or an admin picks the organization); **Add plugin** > **From repository**; repo `resolve-ai-oss/resolve-ai-plugins`, subdirectory `plugins/devin/resolve-ai`; **Connect** |
| Devin, CLI | `devin plugins install resolve-ai-oss/resolve-ai-plugins#plugins/devin/resolve-ai`; `devin mcp login resolve` |

- Devin: do **not** also add Resolve under **MCPs** (creates a second server). Devin skills run as `/resolve-ai:<skill>`, e.g. `/resolve-ai:overview`.
- Devin CLI install also adds the plugin to Devin Cloud sessions.
- Devin organization install: each person signs in with their own account.
- Continue in Devin: from a Resolve investigation or chat, **Continue in…** > **Devin** > copy the prompt. Same picker on Slack alert reports as **Open in…**. Devin loads the investigation with `get_investigation`.

**Authentication**
- OAuth. On first connect the host discovers Resolve OAuth and prompts sign-in. No API key for normal plugin use.
- Non-plugin users: see MCP server page.

**Skills (13)**

| Skill | Use |
| - | - |
| `alerts` | List and filter firing alerts by team, time range, label, severity, auto-investigation status |
| `ask` | Ask a question in a new chat or follow up in an existing chat or investigation |
| `apply-fix` | Translate root-cause findings into local code changes and a PR |
| `chats` | List recent chats; see which are running |
| `create-skill` | Write or tune a skill for the plugin |
| `demo` | Guided tour using live data from the connected org |
| `feedback` | Capture a verdict on an investigation, chat answer or the product |
| `help-resolve` | Explain Resolve and route to the right workflow |
| `investigate` | Open an existing investigation or start a new RCA |
| `investigations` | List and filter by team, run type, use case, time range |
| `overview` | Compact snapshot of investigations, alerts and chats |
| `prod-context` | Pull production context before a risky code, infra, config or migration change |
| `steer` | Send a finding, hypothesis or directive into an active investigation |

- Built on the MCP tools in section 12.1.

### 13.2 Admin plugin (`resolve-ai-admin`)

Source: `[admin-plugin.md]`.

- Companion plugin for administrators who manage integrations.
- No MCP server of its own. Reuses the `resolve-ai` plugin's `/mcp/v2` connection and hands off to the `ask` skill. **Install `resolve-ai` first.**
- Prerequisite: an **admin** role in Resolve. Most skills need admin access to read or change integration configuration. Plugin installed and signed in via OAuth.

**What it does**
- Connect a new data source: route a vendor name (Datadog, ClickHouse, ServiceNow and others) to a setup path: SaaS REST API, satellite-backed config, or UI/OAuth flow.
- Diagnose a failing or quiet integration: unhealthy, missing data, or not auto-investigating.
- Edit satellite Helm config: update a satellite `values.yaml` for satellite-backed integrations and networking, with schema walk-through.

**Skills (3)**

| Skill | Use |
| - | - |
| `create-integration` | Route a new data source to the right setup path |
| `debug-integration` | Diagnose or explain a failing or quiet integration |
| `satellite-configs` | Edit a satellite Helm `values.yaml` |

**Install**
- Claude Code: `/plugin install resolve-ai-admin@resolve-ai-plugins`. (Only the repo marketplace is shown here, not the community marketplace.)
- Codex: `codex plugin add resolve-ai-admin@resolve-ai-plugins`.
- Cursor: install from the same team marketplace after `resolve-ai`, in Plugins. Optional unless every developer manages integrations.
- Devin web: **Customize > Plugins > Add plugin > From repository**; repo `resolve-ai-oss/resolve-ai-plugins`, subdirectory `plugins/devin/resolve-ai-admin`.
- Devin CLI: `devin plugins install resolve-ai-oss/resolve-ai-plugins#plugins/devin/resolve-ai-admin`.

---

## 14. Setup, integrations and developer index

Sources: `[setup-and-integrations.md]`, `[developers.md]`.

- Positioning: "like adding a junior SRE to your team". Observes systems, learns from data, helps investigate alerts with growing precision. Builds a contextual knowledge graph of the environment.
- Integrates with infrastructure, telemetry and collaboration tools.
- Capabilities of integrations: observe service deployments and interactions; access logs, traces, metrics and dashboards; see on-call alerts and where incidents are discussed.
- Recommended next steps, in order:
  1. Single Sign-On (SSO): authentication and role-based access control.
  2. Resolve Satellite: Kubernetes, on-prem observability, and DNS Tap (`dns-tap.md`, not in group).
  3. Observability: alerts, metrics, dashboards, traces.
  4. Git: connect telemetry to the codebase (`docs.resolve.ai/git`, not in group).
  5. App for Slack: automatic responses in incident channels and interactive chat.
- Developers index, in the source's order:
  - AI Assistant Plugins: connect Claude Code, Codex or Cursor over MCP.
  - Resolve MCP Server: connect a coding agent or MCP client to Resolve's server.
  - Resolve REST API: query investigations from scripts, dashboards or HTTP clients.
  - Teams API: create and manage teams and membership from scripts and pipelines.
- Note: the developers index names Claude Code, Codex and Cursor; the plugin page adds Devin.

---

## 15. Contradictions and inconsistencies between pages

Each item names the pages in conflict. None is resolved by the sources.

1. **Team membership with linked groups (major).**
   - `[team-group-mapping.md]` (9.6 and "Linking" warning): while a team is linked you **cannot add or remove members by hand**. Linking removes anyone not in a linked group, including people added by hand.
   - `[teams-api.md]` (10.5): `groupBindings` and `additionalMembers` **can be used at once**. An additional member "stays" when they leave a bound group.
   - The API page does not say whether additional members are allowed while a group is bound in the UI sense. Treat as unresolved.

2. **Admin-keeps-own-access rule.**
   - `[team-group-mapping.md]`: a team admin cannot link a group that would remove their own Admin role.
   - `[teams-api.md]`: no such check mentioned. Unclear whether the API enforces it.

3. **Group sources list.**
   - `[teams-api.md]`: groups come from SCIM, PagerDuty, Grafana IRM, Rootly, **Datadog** and **incident.io** (and the `provider` filter adds these two, `DATADOG` and `INCIDENT_IO`).
   - `[team-group-mapping.md]`: Supported Groups table lists four sources (SCIM, PagerDuty, Grafana IRM, Rootly).

4. **SSO protocol.**
   - `[security-and-administration.md]`: "supports SAML and OIDC-based SSO".
   - `[single-sign-on-sso.md]`, `[okta.md]`, `[azure-ad.md]`, `[google-sso.md]`: all setups are SAML 2.0. No OIDC setup in this group.

5. **Integration Access Logs in audit API.**
   - `[audit-logs.md]` intro: "ResolveAI produces three kinds of audit logs", the kinds shown as on the same API stream (kinds 1 and 2) and kind 3 described separately.
   - FAQ 2 in the same page: integration access logs are "only available directly from the Resolve Satellite".

6. **Redaction built-in patterns vs security FAQ.**
   - `[security-and-administration.md]`: regex redaction for "PII, secrets, tokens".
   - `[sensitive-data-redaction.md]`: built-in list covers PII-type patterns only (10 patterns). No secret or token pattern is listed.

7. **Dangling reference in redaction.**
   - `[sensitive-data-redaction.md]` Option 1: default redaction covers paths "listed in the 'Supported data types and observability platforms' section above". That section is not in the page.

8. **Redaction option naming.**
   - `[sensitive-data-redaction.md]` option list: option 2 is "Satellite" (standard regexes) and option 3 is "Sidecar" (customise logic).
   - The Option 2 heading reads "On-Prem Redaction from Satellite Sidecar", and the Security Sidecar section is the separate proxy with secret resolution and response redaction, which the option list calls customisable. Naming is inconsistent.

9. **Environment variable vs Helm value for sidecar redaction.**
   - Helm: `sidecarProxy.enableRedaction: "true"`.
   - Text: "controlled by the `ENABLE_REDACTION` environment variable". Both are said to control the same thing; the mapping is not shown.

10. **Redaction example for a Grafana integration.**
    - `[sensitive-data-redaction.md]` example for `type: grafana` uses `region`, `accessKeyId`, `secretAccessKey`, which are AWS-style fields. Likely example error; UNCLEAR.

11. **Email claim source in Azure SSO vs Entra SCIM.**
    - `[azure-ad.md]`: SAML `email` may be `user.userprincipalname` **or** `user.mail`.
    - `[entra-scim.md]`: SCIM `userName` must be `mail`; the default UPN mapping is called wrong and refused or wrong.
    - Implication: if SSO email and SCIM `userName` diverge, the identities may not line up. Not addressed in the sources.

12. **Personal token naming.**
    - `[resolve-mcp-server.md]`: "User menu > Personal API Tokens".
    - `[resolve-rest-api.md]`: "User menu > API Tokens".
    - `[migrating-from-the-mcp-beta.md]`: `RESOLVE_API_KEY`, with generation referenced to the plugin page.
    - `[ai-assistant-plugins.md]`: "No API key is needed for normal plugin usage." Its Authentication section has no key generation steps.

13. **Admin token location.**
    - `[audit-logs.md]`: `https://agent.resolve.ai/admin/api-tokens`.
    - `[teams-api.md]`: **Admin > API Tokens**.
    - `[resolve-rest-api.md]`: **Admin > API Tokens** for org tokens.
    - Consistent in substance; labelled differently.

14. **Who can trigger investigations via REST and MCP.**
    - `[resolve-rest-api.md]`: triggering investigations requires a personal token; organization tokens get `401`.
    - `[resolve-mcp-server.md]`: API token options include an organization token for "shared/service use". The page does not say whether `start_investigation` or `ask` accept org tokens. Unclear.

15. **Who is "admin" for team overrides.**
    - `[tool-permissions.md]`: only **admins** change org defaults and team overrides.
    - `[team-group-mapping.md]`: a **team admin** can link groups. The page distinguishes team admins from org admins. Unclear if team admins can change tool permissions.

16. **Task override wording.**
    - `[tool-permissions.md]`: "for your Task" a user can only make a tool less permissive, and "Admins can set any permission on a Task". Not contradictory, but it does not say what a non-admin "your Task" covers.

17. **JIT provisioning vs sign-in enforcement.**
    - `[single-sign-on-sso.md]`: "Users are provisioned automatically the first time they log in" (unconditional).
    - `[scim-sign-in-enforcement.md]`: enforcement ends JIT creation for everyone outside the directory.
    - Not contradictory once enforcement is on; the SSO page omits the condition.

18. **Okta username vs email claim.**
    - `[okta.md]`: Application username set to Okta username "must be the user's primary email"; if not, select `user.email`.
    - `[okta-scim.md]`: `userName` (SCIM) must contain email; mapped to `user.email`.
    - Consistent. Listed for the record.

19. **Audit Logs token scope.**
    - `[audit-logs.md]`: token created in the web app; the page does not state an admin-only requirement. The path sits under `/admin`.

20. **Slack channel key shape vs Teams field naming.**
    - `[teams-api.md]` field table: Slack channels (`channelId`) or MS Teams channels (`conversationId`).
    - Example only shows Slack, with `integrationInstanceId`. The Teams key form is not shown.

21. **Group sync latency wording.**
    - `[team-group-mapping.md]` says "ResolveAI updates the team within seconds of receiving a change" and also "Okta sends group changes when they happen". Consistent.

22. **Satellite list endpoint host.**
    - `[resolve-rest-api.md]` base `https://agent.resolve.ai` for `/api/v1`; `[teams-api.md]` base `https://agent.resolve.ai/api/v1`; `[audit-logs.md]` `https://api.app0.resolve.ai`; SCIM `https://api.app0.resolve.ai/scim/v2`. Three API hosts, noted as facts, not errors.

23. **OCSF field naming.**
    - The Authorization sample uses `event_time`; the Authentication sample and the common envelope use `time` (section 2.7).

24. **Audit log `limit` type.**
    - Parameter table says `string`; text says 1 to 1000 (integer behaviour).

25. **Okta SCIM group "External IDs" vs filters.**
    - `[directory-sync-scim.md]`: `/Groups` supports `externalId eq`; `[okta-scim.md]`: Okta sends no external IDs. Not contradictory; the empty field is explained.

26. **Entra sync timing.**
    - `[directory-sync-scim.md]` and `[entra-scim.md]`: no fixed interval; Entra follows its own provisioning schedule.
    - `[team-group-mapping.md]`: Entra sends group changes "about every 40 minutes", and allows "up to 40 minutes" for a change to appear.
    - Consistent with each other; the page gives no source for the 40-minute figure.

27. **Audit log retention of action events.**
    - `[audit-logs.md]`: 30 days for everything on the Audit Logs API.
    - `[tool-permissions.md]`: Action History kept with no stated period. Action History retention is not stated.

28. **Teams app: "only what the asker can see" vs RSC group follow.**
    - `[app-for-ms-teams.md]`: Resolve reads a channel or chat only when the asker is a member or asked from it.
    - `[app-permissions.md]`: `ChannelMessage.Read.Group` lets Resolve follow an incident channel without an @mention. Following an incident channel may read without an asker present. Unclear how these combine.

29. **Slack "Teams-like" reading.**
    - `[app-for-slack.md]` lists "Read channel messages and threads" with no asker restriction. The Teams page imposes one. Different platforms, so not a contradiction, but the product's asker-visibility rule is per-platform.

---

## 16. Gaps and UNCLEAR items

- **Audit Logs API**: no activity_type catalogue for User Access Logs. No list of `actor.type` or `actor.surface` beyond the values in section 2.3. No response-size or page-size statement beyond 1000.
- **Action History retention**: not stated.
- **Action History filters and export**: UI behaviour beyond "lists every action" not described.
- **Integration Access Logs**: no retention period; no field catalogue beyond the notable list.
- **OCSF**: classes named, fields partly named; no full schema.
- **Tool permission defaults**: which specific write tools are "Always allow" by default (beyond the example of alert threshold changes) is not listed in this group.
- **Built-in tool catalogue**: per-integration read and write tools live on each integration's page, not in this group (Datadog, Temporal, GitHub, PagerDuty, Grafana, Rootly and others are referenced only).
- **GitHub App**: installation and permissions page is not in this group; only the approval-time behaviour is.
- **Satellite Helm chart reference**: `reference-schema.md` and the Satellite install page are not in this group. Integration-specific connection parameters are unknown from this group.
- **Satellite versioning**: `redactFieldNames` needs Satellite > v1.1.61. Current version not stated. Sidecar tag `v13`.
- **Teams API**: no rate-limit headers listed beyond `Retry-After`; no pagination for `GET /groups` beyond `nextCursor`; no `GET /teams/{id}` response example beyond the team document; no `ETag` format detail beyond "opaque". `unknown_email` and `unsupported_section` codes covered.
- **Teams API preview end date**: none stated.
- **SSO**: no SCIM for Google Workspace; no SSO session length, MFA or logout behaviour; no IdP-initiated behaviour for Azure or Google; no OIDC setup.
- **SSO roles**: only Member and Admin; no finer roles. Team roles (MEMBER, ADMIN) are separate and team-scoped.
- **Sign-in enforcement**: no list of who the "active" check considers; no per-domain setting besides domains already on the SCIM connection.
- **SCIM**: Entra's unique identifier field not stated; Okta is `userName`. Supported `PATCH` and filter behaviour for `PATCH` on Groups is not described.
- **MCP**: no per-tool rate limits; no list of MCP tool argument schemas; no token expiry for OAuth.
- **MCP `stream_command` watch token**: lifetime is "short-lived"; no number given.
- **REST API investigation list**: no pagination size; no `status` enum list (only `stopped` in the example).
- **REST API Satellite endpoint**: requires admin-created token; the admin check applies to the token's creator.
- **Redaction**: the list of built-in regex patterns is given in name form only; no regex text, no locale or per-country scope for SSN, EIN or DOB.
- **Redaction Option 1 cloud**: the default JSON-path list is not included (see 15.7).
- **Sidecar**: secret-resolution `$.load.` placeholder is described for headers only. Other fields are not covered.
- **Security FAQ**: certifications are vendor claims; no audit report dates or scope.
- **Slack**: list of event types or notification settings beyond the named toggles (**Proactively share insights**, **Catch up new participants**) is not given; the settings page is not in this group.
- **Teams**: no limit numbers for Teams app use (rate, size, concurrency).
- **Teams commands**: the `list` command is tenant-wide, but the admin visibility of that list is not stated.

---

## 17. Quick reference: admin navigation paths named in this group

| Path (as written in sources) | Used for | Source |
| - | - | - |
| Admin > Authentication | SCIM credentials, imported directory, groups, sign-in enforcement, sync health | `[directory-sync-scim.md]`, `[okta-scim.md]`, `[scim-sign-in-enforcement.md]` |
| Admin > API Tokens (`agent.resolve.ai/admin/api-tokens`) | Organization API tokens | `[audit-logs.md]`, `[teams-api.md]`, `[resolve-rest-api.md]`, `[resolve-mcp-server.md]` |
| User menu > API Tokens / Personal API Tokens | Personal tokens | `[resolve-rest-api.md]`, `[resolve-mcp-server.md]` |
| Admin > Actions / Action History (`agent.resolve.ai/admin/actions`) | Action History | `[tool-permissions.md]` |
| Admin > Incident Channels | Incident model and recognition (Teams and general) | `[app-for-ms-teams.md]` |
| Integrations (`agent.resolve.ai/integrations`) | Tool permissions per integration; Slack connect at `/integrations/slack/connect` | `[tool-permissions.md]`, `[app-for-slack.md]` |
| Team Knowledge (`agent.resolve.ai/teams`) | Teams, alert filters, Auto-Investigate, Slack channels | `[app-for-slack.md]`, `[teams-api.md]` |
| Team > Members | Link groups to teams | `[team-group-mapping.md]` |
| Decide how Resolve acts | Org-wide proactivity settings for Slack | `[app-for-slack.md]` |
| Team settings > Slack channels | Slack channel types | `[app-for-slack.md]` |
| Integrations > Apps (Slack channel) | Remove Resolve from a channel | `[app-for-slack.md]` |
| Customize > Plugins (Devin) | Install plugins | `[ai-assistant-plugins.md]` |
| Teams Admin Center > Teams Apps | Admin consent | `[app-for-ms-teams.md]` |
</content>
