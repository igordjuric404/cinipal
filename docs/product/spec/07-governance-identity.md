# Governance, Control and Identity

Scope: how an organization controls what the AI SRE may do: tool and action permissions (levels, scopes, precedence, defaults), the approval workflow, action history and audit logs, identity and access (SSO, SCIM, sign-in enforcement, roles, groups, team-group mapping, fine-grained access, service accounts, API keys), usage limits and credit caps as controls, and safety guardrails (escalation on uncertainty, human precedence).
Covers both Resolve AI ("Resolve") and Traversal ("Traversal"). Facts are merged from the research folder; where the two products differ, both are given. Vendor claims are marked "(vendor claim)".
Citation key: `(R: file §section)` = Resolve research file; `(T: file §section)` = Traversal research file. Files are in `docs/product/research/`. Primary sources: R = resolve-02-governance-security-surfaces.md, T1 = traversal-01-using-traversal.md, T3 = traversal-03-architecture-setup-security.md. Shorthand used in tables and in Parts B and C: `R §n` = resolve-02-governance-security-surfaces.md section n; `T1 §n` = traversal-01-using-traversal.md; `T2` = traversal-02-api-and-changelog.md; `T3 §n` = traversal-03-architecture-setup-security.md; `T4` = traversal-04-integrations.md; `R-blog` / `T-blog` = the blog posts in the resolve-07/08/09 and traversal-06 to 09 files.

---

## Part A — Capability tree

### A1. Tool and action permissions

#### A1.1 Vocabulary

- **Read tool** (R): fetches data during investigations (logs, workflow history, pull requests). Takes no actions. Built-in read tools never wait for approval (R: resolve-02-governance-security-surfaces.md §1.1, §1.3).
- **Write tool** (R): lets Resolve act in an integration (open a pull request, run a workflow, page someone). Includes tools that delete (R: resolve-02-governance-security-surfaces.md §1.1).
- **Tool permissions** (R): the setting per tool (Blocked / Needs approval / Always allow) plus "Runs as" (who the tool runs as) (R: resolve-02-governance-security-surfaces.md §1.1).
- **Action** (R, T): one use of a write tool (R: resolve-02-governance-security-surfaces.md §1.1). Traversal: "changes Traversal can make in other systems during an investigation: declaring an incident, creating an issue, commenting on a PR" (T: traversal-01-using-traversal.md §4.1).
- **Action History** (R): audit trail of actions Resolve ran; admins only (R: resolve-02-governance-security-surfaces.md §1.1, §1.12). Traversal equivalent: the **Activity** tab of **Settings → Actions** (T: traversal-01-using-traversal.md §4.7).
- Traversal posting to Slack or Microsoft Teams is **not** an "action"; it is the normal output channel (T: traversal-01-using-traversal.md §4.1; T: traversal-04-integrations.md §0.2).
- Integrations are read-only until write access is granted on the integration's page. Usually this means credentials with write access, and sometimes a setting on the connection (R: resolve-02-governance-security-surfaces.md §1.9).

#### A1.2 Permission levels (values)

| Product | Value 1 | Value 2 | Value 3 |
|---|---|---|---|
| Resolve (UI label) | **Blocked**: Resolve cannot see or use the tool | **Needs approval**: a person must approve each use | **Always allow**: Resolve uses the tool as needed, no approval |
| Traversal (Actions page label) | **Blocked**: does not run the action | **Ask first**: proposes the action and waits for someone to approve | **Always allow**: runs without asking |
| Traversal (launch blog wording) | **Blocked** (not permitted) | **Approval required** (proposes, waits for a person) | **Automatic** (runs without human intervention) |

- Sources: (R: resolve-02-governance-security-surfaces.md §1.2); (T: traversal-01-using-traversal.md §4.3); (T: traversal-08-blog-3.md, introducing-actions post, "Three policy values").
- Resolve sales wording: "Blocked never runs. Needs approval waits for a person. Always allow runs on its own." (R: resolve-05-site-product-1.md, product__actions).
- Traversal action policy is described as "Enterprise Controls" in the Actions launch post (T: traversal-08-blog-3.md, introducing-actions post).

#### A1.3 Scope levels and precedence

##### Resolve

- Three levels (R: resolve-02-governance-security-surfaces.md §1.4):
  1. **Organization default**: applies to every team and Task.
  2. **Team overrides**: change a tool's permission for one team.
  3. **Task overrides**: change a tool for one Task.
- Precedence: most specific wins. Task override > team override > organization default (R: resolve-02-governance-security-surfaces.md §1.4).
- Sales-site restatement: "The most specific level applies, in the order task, team, organization and the tool's default. Only an organization admin can make a task less strict than the levels above it." (R: resolve-05-site-product-1.md, product__actions).
- Only **admins** can change the organization default and team overrides (R: resolve-02-governance-security-surfaces.md §1.4, §1.5).
- **Disable the integration for a team**: removes the team's access; Resolve cannot use any of the integration's tools for that team (R: resolve-02-governance-security-surfaces.md §1.5).
- If the integration is enabled for a team, any tool's permission can be changed for that team; every other tool keeps the organization default (R: resolve-02-governance-security-surfaces.md §1.5).
- Teams with overrides are listed first, under a count of how many teams differ from the organization default. The rest follow the default (R: resolve-02-governance-security-surfaces.md §1.5).
- Team overrides apply to: investigations of the team's alerts, and chats and Tasks started by the team's members (R: resolve-02-governance-security-surfaces.md §1.5).
- Example use given: let the team that owns a service run its deploys without approval (R: resolve-02-governance-security-surfaces.md §1.5).
- **Task overrides** (R: resolve-02-governance-security-surfaces.md §1.6):
  - Set when a Task is set up.
  - A Task override can be made **less** permissive (for example Needs approval instead of Always allow), not more permissive.
  - Admins can set any permission on a Task.
  - UNCLEAR: "your Task" for non-admins is not defined (see Part C).
- Per-team scope for Satellite-managed integrations: `integrationScopes` (a sibling of `connection`) keyed by Resolve team ID, each entry `enabled: true|false`. Teams set to `false` cannot use the integration; teams set `true`, and teams not listed, are enabled by default. Once configured, the UI locks those controls; removing the block and running `helm upgrade` returns control to the UI (R: resolve-03-satellite-infra-code-integrations.md, Satellite Helm reference section).
- Visibility: on the admin page a permission a tool cannot take is greyed out; hovering shows why (R: resolve-02-governance-security-surfaces.md §1.3).

##### Traversal

- One **policy for the whole organization** per action. It applies wherever the investigation started, including investigations a Worker starts (T: traversal-01-using-traversal.md §4.3).
- Choosing **Always allow** prompts a confirmation because it applies to the whole organization (T: traversal-01-using-traversal.md §4.3).
- No team-level or task-level action policy is documented in the research. Per-connection scoping is handled by restricted connections (see A4.8).
- Only **Org admins** can see the Actions page and change a policy (T: traversal-01-using-traversal.md §4.2).
- Traversal's Settings → Actions page is reached via the profile at the bottom of the left navigation, then **Settings → Actions**; two tabs: **Policies** and **Activity** (T: traversal-01-using-traversal.md §4.2).

#### A1.4 Defaults

##### Resolve defaults

| Object | Default | Source |
|---|---|---|
| Built-in read tool (e.g. Datadog, Temporal) | **Always allow**. Reason: approving every read would slow every investigation, chat and Task. Block one to keep Resolve away from that data | (R: resolve-02 §1.3) |
| Built-in write tool | Not stated per tool in the Resolve integration research. Example of an Always-allow write tool given: alert threshold changes | (R: resolve-02 §1.3) |
| New write tool (sales/blog) | **Needs approval** ("each action starts at Needs approval"; "new write tools start at Needs approval") | (R: resolve-05 product__actions; R: resolve-07-blog-1.md, building-agents-you-can-trust-to-act-in-production) |
| Unrecognized tool | **Blocked** ("Resolve blocks any tool it does not recognize") | (R: resolve-07-blog-1.md, building-agents-you-can-trust-to-act-in-production; R: resolve-05 product__actions) |
| MCP tool with no read-only confirmation | Treated as a **write** tool | (R: resolve-05 product__actions; R: resolve-02 §1.7) |
| Team move to Always allow | Team moves an action once "its record holds up"; admin can move it back "at any time" | (R: resolve-07-blog-1.md; R: resolve-05 product__actions) |
| Resolve-managed GitHub App `Runs as` | Shared credentials (Resolve) unless tool set to approver | (R: resolve-02 §1.10) |
| LaunchDarkly write tools | Cannot be set to **Always allow**; each action needs approval in Resolve | (R: resolve-04-observability-paging-knowledge-integrations.md, LaunchDarkly section) |
| Resolve Action `escalate_oncall` and workflow blocklist | Default not stated | (R: resolve-02 §2.3) |
| Escalation decisions (Primary On-Call close/ack/escalate) | Automatic; no approval | (R: resolve-01-core-workflows.md §3.9) |

- Tool classification defaults: after read/write classification, the tool gets the default permission for its kind (read or write) until an admin changes it (R: resolve-02 §1.7).
- Resolve blog: "Defaults: every new tool starts at Needs approval; Resolve blocks any tool it does not recognize" (R: resolve-07-blog-1.md, building-agents-you-can-trust-to-act-in-production). Conflicts with the read-tool default in §1.3 of resolve-02 (see Part C).

##### Traversal defaults (verbatim from source table, T: traversal-01-using-traversal.md §4.4)

| Category | Action | Integrations | Default | Can be set to |
|---|---|---|---|---|
| Incident management | Declare an incident | PagerDuty, ServiceNow | Ask first | Blocked, Ask first, Always allow |
| Incident management | Resolve an incident | PagerDuty | Ask first | Blocked, Ask first, Always allow |
| Incident management | Update an incident | ServiceNow | Ask first | Blocked, Ask first, Always allow |
| Incident management | Silence or snooze an alert | Grafana, PagerDuty | Always allow | Blocked, Always allow |
| Tickets | Create an issue | Linear | Ask first | Blocked, Ask first, Always allow |
| Tickets | Update an issue | Linear | Ask first | Blocked, Ask first, Always allow |
| Dashboards | Create a dashboard | Grafana | Ask first | Blocked, Ask first, Always allow |
| Dashboards | Update a dashboard | Grafana | Ask first | Blocked, Ask first, Always allow |
| Code and pull requests | Comment on a PR | GitHub | Ask first | Blocked, Ask first, Always allow |
| Code and pull requests | Comment on a line of a PR | GitHub | Ask first | Blocked, Ask first, Always allow |
| Code and pull requests | Flag a PR as blocking | GitHub | Ask first | Blocked, Ask first, Always allow |
| Code and pull requests | Merge a PR | GitHub | Ask first | Blocked, Ask first |
| Code and pull requests | Close a pull request | GitHub | Always allow | Blocked, Always allow |
| Code and pull requests | Comment on an issue | GitHub | Always allow | Blocked, Always allow |
| Code and pull requests | Open or draft a PR | GitHub | Always allow | Blocked, Always allow |
| Code and pull requests | Edit a PR's title, description or base | GitHub | Always allow | Blocked, Always allow |
| Code and pull requests | Open or draft an MR | GitLab | Always allow | Blocked, Always allow |
| Code and pull requests | Edit an MR's title, description or target | GitLab | Always allow | Blocked, Always allow |
| Code and pull requests | Push commits to a branch | GitHub, GitLab | Always allow | Blocked, Always allow |

- Notes from source: some rows cover the same action in several integrations; expand a row to set a separate policy per integration (T: traversal-01 §4.4).
- PagerDuty actions need a person behind them: when a Worker or a service account asks for one, Traversal proposes it for approval **even under Always allow** (T: traversal-01 §4.4).
- Opening a PR also needs write access on the GitHub or GitLab connection (T: traversal-01 §4.4).
- Several code actions default to Always allow while "Comment on a PR" defaults to Ask first; the docs give no rationale (T: traversal-01 §4.4).
- "Merge a PR" has no Always allow option; its maximum is Ask first (T: traversal-01 §4.4).
- Traversal "Actions" PR-opening is **off by default** at the organization level and needs write access on the GitHub or GitLab connection (T: traversal-01 §2.3).
- Traversal GitLab draft merge requests are off by default; Traversal team turns them on (T: traversal-04-integrations.md, GitLab section).
- Traversal Blog (launch post): the policy "Automatic / Approval required / Blocked" applies per action (T: traversal-08-blog-3.md).

#### A1.5 Read vs write classification of MCP tools (Resolve)

Annotation rules for a self-built MCP server (R: resolve-02 §1.7):

| `readOnlyHint` | `destructiveHint` | Resolve treats the tool as |
|---|---|---|
| `true` | Not set or `false` | Read tool |
| `true` | `true` | Read or write tool, as Resolve determines |
| `false` | Any | Write tool |
| Not set | Any | Read or write tool, as Resolve determines |

- Resolve decides read vs write from the tool's name, description and input parameters. When in doubt it treats the tool as a write tool (R: resolve-02 §1.7).
- If any of the name, description or input parameters change, Resolve decides again (R: resolve-02 §1.7).
- Resolve checks each MCP tool as read or write when it connects, and checks again when the vendor changes the tool. Results are shown under **Tool permissions** (R: resolve-04, MCP section).
- Incident.io MCP tools are checked on connect and on change, results under **Tool permissions** on the incident.io integration (R: resolve-04, incident.io section).

Traversal MCP servers (T: traversal-04-integrations.md, MCP Server section):
- Traversal is read-only by default. Tools that write must be placed in the server's **Blocked tools** list. Default policy for enabled tools is not stated.
- Read-only status depends entirely on the server's tools; the only documented control is the **Blocked tools** list (T: traversal-04-integrations.md §Contradictions, MCP read-only default).
- MCP server settings table: Server URL; Network Access (connector or Public internet); Authentication (Bearer token, Client credentials, OAuth 2.0); Blocked tools; Tool Call Timeout (ms, under Advanced) (T: traversal-04 MCP section).

#### A1.6 Per-integration write gating (what must be granted before a write tool can run)

| Integration | Write gate, as documented | Source |
|---|---|---|
| AWS (Resolve) | Write role ARN (optional). Empty = read-only connection. A connection without tool permissions cannot run any write command. A command runs only if the write role's IAM policy allows it AND the connection's tool permissions allow it | (R: resolve-03, AWS section 7.4-7.5) |
| AWS command classes (Resolve) | Read: Always allow or Blocked. Write (e.g. `update-service`, `update-auto-scaling-group`): Blocked, Needs approval or Always allow. Destructive (e.g. `terminate-instances`, `delete-bucket`): Blocked, Needs approval or Always allow. Destructive commands are a separate tool with their own permission | (R: resolve-03, AWS section 7.5) |
| AWS Account (Traversal) | Cross-account IAM role via STS; policy described as "predominantly investigative, but it is not exclusively read-only" | (T: traversal-04, AWS Account section) |
| CloudWatch (Traversal) | Role is read-only; "Traversal observes your environment and never changes it" | (T: traversal-04; T: traversal-09-blog-4.md, CloudWatch launch) |
| Azure Resource Manager (Traversal) | Read-only; Traversal requests no Contributor, data-plane or Cost Management Reader access | (T: traversal-04, Azure section) |
| Kubernetes (Traversal) | Read-only by design; RBAC is authoritative; do not grant secrets, `pods/exec`, port forwarding, write verbs, wildcards or impersonation | (T: traversal-04, Kubernetes section; T: traversal-02 changelog) |
| Kubernetes (Resolve Satellite) | Satellite is read-only ("No. It is read-only and leverages the Kubernetes watch cache") | (R: resolve-03, Kubernetes section) |
| Athena (Resolve) | IAM role read-only; only `SELECT`, `SHOW`, `DESCRIBE`, `EXPLAIN` run; DDL/DML blocked | (R: resolve-03, aws-athena section 8.4) |
| Git / GitHub (Resolve Satellite) | `connection.disableWrites`: `true` turns off all write tools. Omitted: default depends on auth. `github` or `ghe` present: writes enabled (`false`). Token-only: read-only (`true`). Write tools need write scopes on the token AND `disableWrites: false` | (R: resolve-03, Git section) |
| Git `disabledSubcommands` (Resolve Satellite) | List such as `["config", "remote"]` blocks listed `git <subcommand>` operations | (R: resolve-03, Git section) |
| GitHub App (Resolve) | To turn on write tools: **Read and write** on Contents, Pull requests, and Actions; Satellite-run connections need v1.1.56 or later | (R: resolve-03, GitHub App section) |
| GitHub (Traversal) | Access level **Read and write** (GitHub App Recommended only) lets Traversal comment on, request changes to, and merge PRs; each action then set on Actions page. Repository selection is the lever to keep specific workflows out of reach | (T: traversal-04, GitHub section; R: resolve-03, GitHub section) |
| GitLab (Traversal) | Draft MRs off by default; requires `api` scope and a role that can push branches (e.g. Developer). `write_repository` alone is "not sufficient" (Resolve) | (T: traversal-04, GitLab; R: resolve-03, GitLab section) |
| GitHub workflows (Resolve) | Give the app Read and write on Actions, then set each workflow tool's permission. Workflow tools: Always allow = runs without approval; Needs approval = proposes and waits; Blocked = cannot run. To turn triggering off: (1) block the workflow tools in Tool permissions (org or one team), (2) remove repositories from the app installation, (3) set Actions back to Read-only on a BYO app, or narrow the fine-grained PAT for token auth. Investigations keep read access to workflow runs either way | (R: resolve-03, GitHub FAQ) |
| Temporal (Resolve) | Writes only to connections that set `allowWrites` | (R: resolve-02 §1.11) |
| Grafana (Traversal) | Editor role and Access level Read and write: silences; create and update dashboards | (T: traversal-04, Grafana section) |
| Grafana (Resolve) | Read: service account Viewer. Write alert thresholds: Grafana v11+ needs `alert.provisioning:write` RBAC permission; older versions need Admin role. Paging through Grafana IRM needs a separate OnCall bot-user API key | (R: resolve-04, Grafana section) |
| Linear (Traversal) | Optional: create and update issues; Write key and Access level Read and write | (T: traversal-04, Linear section) |
| Jira (Traversal) | Write: API key needs Write permission and connection Access level Read and write; acts as the key owner | (T: traversal-04, Jira section) |
| PagerDuty (Traversal) | Optional declare/snooze/resolve with Full access key and Access level Read and write; default API key Read-only | (T: traversal-04, PagerDuty section) |
| PagerDuty (Resolve Primary On-Call) | Account API key needs **full access** (read-only key cannot make changes). User API token needs Responder base role or higher, or Responder/Manager team role | (R: resolve-04, PagerDuty section) |
| ServiceNow (Traversal) | Write: `itil` role (or role that creates/updates incidents) plus read access to `sys_choice`; Access level Read and write. Default Read only | (T: traversal-04, ServiceNow section) |
| ServiceNow (Resolve) | Work-note write needs the application user's role to have write access to incident `work_notes` | (R: resolve-04, ServiceNow section) |
| Splunk On-Call (Resolve) | Read-only API key for ingestion; full API key for Primary On-Call actions | (R: resolve-04, Splunk On-Call section) |
| Datadog On-Call (Resolve) | App key scopes `on_call_read`, `on_call_respond`, `on_call_write`; `monitors_write` for routing tags | (R: resolve-04, Datadog section) |
| Rootly (Resolve) | Global API key with custom On-Call role; role permissions Alerts (create, read, update), Escalation Policies (create, read, update, delete), On-Call Roles (read recommended). Manual setup alternative: admin makes changes, Resolve only verifies | (R: resolve-04, Rootly section) |
| incident.io (Resolve) | API key: "Create and manage on-call resources" and "Create and manage escalations" (Primary On-Call). MCP write tools need further permissions; a tool needing a missing permission fails | (R: resolve-04, incident.io section) |
| LaunchDarkly (Resolve) | Reader role: read tools. Writer (or custom role that can update flags): read and write tools. Approval-required environments file a LaunchDarkly approval request | (R: resolve-04, LaunchDarkly section) |

- Sales-site statement on scoping: Resolve "can change only what the integration's credentials allow" (R: resolve-02 §1.11).

#### A1.7 Identity for an action ("Runs as")

##### Resolve

- Default: an action runs with the integration's shared credentials (R: resolve-02 §1.10).
- Exception documented: **App for GitHub** only. An action that needs approval can instead run as the approver (R: resolve-02 §1.10).
- Admin choice: "Runs as" field for each tool in **Tool permissions** on the Git integration (`agent.resolve.ai/integrations/git/edit`) (R: resolve-03, Git section).
- Options (blog): organization shared integration; a team's own integration scoped to its services; or the approver's own sign-in (GitHub only today) (R: resolve-07-blog-1.md, building-agents-you-can-trust-to-act-in-production).
- Approver behaviour:
  - The action can do only what both the GitHub App and the approver are allowed to do: the app's permissions on the installed repositories, and the approver's own access to those repositories (R: resolve-02 §1.10).
  - The approver signs in to GitHub through GitHub's standard OAuth sign-in the first time they approve. Approving from Slack or Teams opens Resolve in the browser to do this (R: resolve-02 §1.10).
  - Resolve gets a GitHub App user token for the approver. Token stored encrypted for **at most 8 hours**. Resolve does not keep refresh tokens (R: resolve-02 §1.10).
  - If the approver has not connected GitHub, the action does not run. **Resolve never falls back to shared credentials** (R: resolve-02 §1.10; R: resolve-07-blog-1.md, "no fallback").
  - If GitHub refuses the approver, nothing changes and the request is recorded as denied (R: resolve-02 §1.10).
  - An action whose tool is **Always allow** always uses shared credentials (R: resolve-02 §1.10; R: resolve-03, Git section).
  - Per-user credentials work on **github.com only** (R: resolve-02 §1.10; R: resolve-03, Git section: approver runs work only with the Resolve-managed app on github.com).
  - An admin can require the approver's own sign-in for a tool; GitHub then records the run under that person's name (R: resolve-05 product__actions).
  - Approver's own GitHub account: GitHub audit log shows that person; shared-app runs show the app as actor (R: resolve-03, Git section).
- Credentials: "Credentials are never passed to the agent" (R: resolve-05 product__actions; R: resolve-07-blog-1.md). Credentials are stored encrypted and used only by the execution engine, only after approval (R: resolve-07-blog-1.md, delegate-oncall-workload post).

##### Traversal

- Actions run under the integration's configured credentials; Traversal runs an approved action "exactly as proposed" (T: traversal-01 §4.5).
- Jira writes act as the user who owns the API key (T: traversal-04, Jira section).
- Whose access an investigation uses (see A4.8): web app = signed-in user; @mention or DM = sender; auto-trigger in Slack/Teams = service account Traversal Chat; API or MCP = key owner; Worker = Worker's service account (T: traversal-01 §8.9; T: traversal-03 §9.4.4).

#### A1.8 Limiting reach (scope of what the agent can touch)

- Resolve can change only what the integration's credentials allow (R: resolve-02 §1.11).
- Some integrations have their own switch: Temporal writes only to connections that set `allowWrites` (R: resolve-02 §1.11).
- Blocked keeps Resolve from a tool for the whole organization, one team, or one Task (R: resolve-02 §1.11).
- Resolve Action settings: `resolve_action_settings_updated` covers the permission of a Resolve Action (example `escalate_oncall`) and the **workflow blocklist** (list of workflows Resolve may not run) (R: resolve-02 §2.3).
- Resolve Satellite: `integrationScopes` (team enable/disable per integration, keyed by team ID; add as a sibling of `connection`) (R: resolve-03, Satellite Helm reference).
- Resolve Satellite: `domainAllowList` restricts outbound HTTP domains for HTTP-based integrations; wildcards like `*.example.com` (R: resolve-03, Satellite Helm reference).
- Traversal: write-capable integrations only with write scope; Slack and Teams exceptions (T: traversal-01 §1.2.1).
- Traversal: Workers "change systems only where write access is given and organization action policies allow" (T: traversal-01 §3.4.5).
- Traversal Alert Workers: "does not page people or change routing unless write access is given and action policies allow. Example: silencing a Grafana alert, which is Always allow by default" (T: traversal-01 §3.5.5).
- Resolve Primary On-Call: "Does not bypass tool permissions. Write tools follow the same tool permissions as any investigation" (R: resolve-01 §3.9).
- Resolve chat-platform fixed capabilities: in a chat integration Resolve can always read the thread it was mentioned in and send and edit its own messages; these cannot be changed (R: resolve-02 §1.3).
- Resolve Slack write tools: post, schedule, edit and delete its own messages; ephemeral messages; own reactions; pin/unpin; canvases; invite people; set topic and purpose (R: resolve-02 §11.1).
- Resolve Teams write tools: post messages and thread replies; edit own messages; **delete own messages (a person must approve each deletion)**; own reactions (R: resolve-02 §11.2).
- Resolve Teams read limits: only where installed; only what the asker can see; no file contents (SharePoint/OneDrive: name and link only); only own messages for writes (R: resolve-02 §11.2).

### A2. Approval workflow

#### A2.1 Where approvals appear and what the card shows

- Resolve: the request waits on an **approval card** in the web app, Slack or Microsoft Teams (R: resolve-02 §1.8). The card shows "the exact change and why. One click runs it" (R: resolve-05 product__actions). The card shows the action, the reason, the risk level, duration and reversibility (R: resolve-07-blog-1.md, delegate-oncall post).
- Resolve approval card: "The approval card ... shows the exact change and the evidence" (R: resolve-07-blog-1.md, building-agents-you-can-trust-to-act-in-production).
- Traversal: the approval request appears where the investigation runs: web app, or as a card in Slack or Teams. It shows the action and the details Traversal will send (T: traversal-01 §4.5).
- Traversal Buttons: **Approve** (run) or **Dismiss** (drop). Several requests can be approved or dismissed at once. If one cannot be approved, dismiss it to approve the others (T: traversal-01 §4.5).
- Traversal Slack/Teams approval buttons in mockup: "Review" and "Approve" (T: traversal-05-site-product.md, mockup) - mockup only.
- Resolve Slack approval flow: "Approve" / "Adjust" for criteria change proposals (R: resolve-01 §3.7 / Slack criteria proposal).
- Resolve approval buttons: Approve (action runs) / Reject (nothing changes) (R: resolve-02 §1.8).
- Traversal: when a Worker proposes an action, it tags the person who asked and posts the request in that thread (T: traversal-01 §4.5).

#### A2.2 Who can approve

- Resolve: the sources do not give a single rule. Constraints documented:
  - The user must have rights to perform the action: "A user cannot approve an action they lack rights to perform" (R: resolve-09-blog-3-news-webinars.md, guardrails-and-governance video).
  - Resolve's access "is bounded by what that user already has" (permission ceiling) (R: resolve-09 guardrails video).
  - Who may change tool permissions is stated as org admins for the organization default and team overrides (R: resolve-02 §1.4). Whether team admins may change a team's tool permissions is UNCLEAR (R: resolve-02 §15 item 15).
  - Approver role for the GitHub run-as-approver path: the approver must have connected GitHub (R: resolve-02 §1.10).
- Traversal: "anyone in the organization who can run investigations **and** can use the connection the action needs, including the requester. **Service accounts cannot approve**" (T: traversal-01 §4.5).
- Traversal Actions role gate: only Org admins can change policy (T: traversal-01 §4.2).
- Traversal: "Change a role to choose who can approve actions (roles page, not in folder)" (T: traversal-01 §4.8).

#### A2.3 Frozen arguments and exact-change approval

- Resolve: "Tool and arguments are fixed when the action is filed, so what runs is what was approved" (R: resolve-07-blog-1.md, building-agents-you-can-trust-to-act-in-production). "Each approval covers only the one change shown" (R: resolve-02 §1.8).
- Resolve: "the tool and its arguments are fixed when the action is filed" (R: resolve-05 product__actions).
- Traversal: "Traversal runs an approved action exactly as proposed" (T: traversal-01 §4.5).

#### A2.4 Re-checks

- Resolve: checks permissions again when the action is approved and again before it runs (R: resolve-02 §1.8). Blog: "The same call under the same settings gets the same result. The check runs again at approval and just before execution" (R: resolve-07-blog-1.md).
- Resolve: "Models propose Actions and code decides whether they run" (R: resolve-07-blog-1.md; R: resolve-05).
- The agent cannot approve an action, change its own permissions, or skip an approval the settings require (R: resolve-07-blog-1.md).
- "Enforced in code before every execution, not through instructions in the prompt" (R: resolve-05 product__actions).

#### A2.5 Expiry

- Traversal: a request **expires after one hour**. To run an expired action, ask Traversal to propose it again (T: traversal-01 §4.5).
- Resolve: an event type `action_expired` exists: "Nobody answered in time; nothing ran" (R: resolve-02 §2.3). Expiry duration is not stated in the Resolve research.
- Resolve `action_approval_denied`: a person tried to approve and was refused; the request is still waiting (R: resolve-02 §2.3).

#### A2.6 Approval identity checks

- Traversal: in Slack or Teams, Traversal must confirm the chat account belongs to the user. If it cannot, it replies with a link to approve in the web app (T: traversal-01 §4.5).
- Resolve: approving from Slack or Teams for GitHub approver-run opens the browser for GitHub OAuth (R: resolve-02 §1.10).

#### A2.7 Plans and pre-approval

- Resolve (blog): "Multi-step fixes are combined into a plan that Resolve prepares, owners approve, and the platform runs as one unit." Owners each see the steps they control with evidence. "Nothing runs until every access grant the plan needs is in place. Steps then run in order, under the identities and permissions approved at plan approval" (R: resolve-07-blog-1.md).
- Resolve (blog): "Approve once, ahead of time: an owner approves a repeatable plan with conditions (services, environment, alert). Matching incidents run immediately and are recorded against the original approval" (R: resolve-07-blog-1.md).
- Resolve (blog): status of plans. The same post lists "Approve-once plans, post-change watch and internal-CLI Actions are not yet shipped" (R: resolve-07-blog-1.md, status list). Conflicts with the plan description; see Part C.
- Resolve (blog): action-tuning proposals such as a pull request that tunes an alert that fires too often, "through the same approval path" (R: resolve-07-blog-1.md). Alert-tuning PRs listed as not yet shipped in the status list.
- Resolve (blog): proposal fields for the approver: action, reason, risk level, duration, reversibility (R: resolve-07-blog-1.md, delegate-oncall post).
- Traversal: no plan or pre-approval feature documented. Traversal "Recommended next steps are not actions" (T: traversal-01 §2.1.7).

#### A2.8 Failure and outcome handling

- Resolve: "ResolveAI records the outcome and retries only an action that was not applied. If the result is partial or unknown, it asks a person to check the target system rather than risk repeating the change" (R: resolve-05 product__actions).
- Resolve outcome field values: `applied`, `no_op`, `not_applied`, `partially_applied`, `unknown` (R: resolve-02 §2.3).
  - `action_failed` + `partially_applied`: part of the change went through.
  - `action_executed` + `unknown`: integration did not confirm the result.
- Traversal: Activity status **Failed**; no retry policy documented (T: traversal-01 §4.7).

#### A2.9 Statuses

Resolve action event types (audit; R: resolve-02 §2.3):

| `activity_type` | Meaning |
|---|---|
| `action_requested` | Resolve asked to use a write tool. Every action starts here |
| `action_approved` | A person approved |
| `action_approval_denied` | A person tried to approve and was refused; the request is still waiting |
| `action_rejected` | A person rejected it; nothing ran |
| `action_expired` | Nobody answered in time; nothing ran |
| `action_execution_started` | The action started |
| `action_executed` | The action ran to the end |
| `action_failed` | Did not run, or stopped partway |

- Needs-approval tool: requested, approved, started, then executed or failed. Always-allow tool: skips approval. Blocked tool: never requested, so no events (R: resolve-02 §2.3).

Traversal Activity status values (T: traversal-01 §4.7): **Needs approval**, **Running**, **Executed**, **Failed**, **Blocked**, **Dismissed**, **Expired**.

#### A2.10 Escalation decisions and automatic actions (Resolve Primary On-Call)

- Escalation decisions are automatic: closing, acknowledging and escalating happen without approval (R: resolve-01 §3.9).
- Write tools set to Needs approval wait for a person (R: resolve-01 §3.9).
- Decisions: **Closed**, **Escalated**, **Would close**, **Would escalate** (trust-building) (R: resolve-01 §3.6).
- Feedback on decisions: "Was Resolve's response correct?" (**Looks right** / **Needs work**); "Should Resolve have paged a human?" (**Yes** / **No**); optional comment. Slack: **Right call** / **Wrong call** buttons. Slack criteria change proposal: select **Propose a decision-criteria change**; Resolve replies in a separate thread; **Approve** saves a new revision; **Adjust** asks for a different version (R: resolve-01 §3.7-3.8 feedback table).
- Feedback alone does not change criteria; criteria change only when someone edits them or approves a proposal (R: resolve-01 §3.8).
- Escalation criteria editing: Org admins can edit criteria for any team; team admins for their teams (R: resolve-01 §3.7).
- Escalation criteria cap: 40,000 characters (R: resolve-01 §3.7; §16 gaps).
- Every close must cite evidence; an unconfirmed close becomes an escalation (R: resolve-01 §3.9).

#### A2.11 Other approval-like workflows

- Traversal Memories: Traversal drafts a memory and **asks before keeping it**; a person approves or rejects every proposal; "Traversal doesn't apply one itself." Actions: Approve, Reject, Download (T: traversal-01 §6.6).
- Traversal Knowledge: Traversal-proposed knowledge needs human approval before it takes effect (T: traversal-08-blog-3.md, Knowledge Bank 2.0).
- Traversal memory approvals also in Slack thread (T: traversal-02 changelog [46]).
- Resolve Team Knowledge proposals: Resolve "propose[s] new runbooks and doc edits" from conversations (R: resolve-01 §6.5); approval flow for these not described in the research.
- Resolve Apps: "Publish an update or roll back" is owner-only (R: resolve-01 §8.2).
- Resolve Issues apply-fix: fix application limited to the scope a team has approved (R: resolve-09-blog-3).

#### A2.12 Approval surfaces and notifications

- Traversal approvals in web app, Slack or Microsoft Teams (T: traversal-08-blog-3.md; T: traversal-01 §4.5).
- Resolve approvals in web app, Slack or Teams (R: resolve-02 §1.8).
- Traversal resolution of an incident can be gated on approval in the incident thread (T: traversal-08-blog-3.md, Actions post).
- Traversal Activity list: date range up to 90 days; Export CSV; actions proposed together grouped under one expandable row (T: traversal-01 §4.7).

### A3. Action history and audit logs

#### A3.1 Action History

##### Resolve

- Page: `agent.resolve.ai/admin/actions`. Admin only (R: resolve-02 §1.12).
- Lists every action Resolve requested: what and why, who approved or rejected, the result, and the investigation or Task it came from (R: resolve-02 §1.12).
- The Action History **Proposal ID** equals the `action_id` in audit events (R: resolve-02 §1.12, §2.3).
- Search by Proposal ID to see what was sent to the tool, what the tool returned, and the reason; these are excluded from Audit Logs because they can contain secrets and customer data (R: resolve-02 §2.4).
- Action History retention: not stated (R: resolve-02 §15 item 27; §16).
- Filters and export beyond "lists every action" are not described (R: resolve-02 §16).
- Team/Teams-level: "Teams use the record to decide which tools have earned Always allow" (R: resolve-07-blog-1.md).
- Record fields (blog): append-only; actor, time, permission that applied, triggering alert or chat, reason, expected outcome, approver, result including failures (R: resolve-07-blog-1.md).
- Review: "Review Action History to see every action Resolve requested and ran" (customer checklist) (R: resolve-02 §3.6).

##### Traversal

- Settings → Actions → **Activity** tab (T: traversal-01 §4.7).
- Lists actions proposed or run, with who requested, who approved or dismissed, and the source investigation (T: traversal-01 §4.7).
- Columns: **Time**, **Integration**, **Action**, **Investigation**, **Requested by**, **Status** (T: traversal-01 §4.7).
- Status values: **Needs approval**, **Running**, **Executed**, **Failed**, **Blocked**, **Dismissed**, **Expired** (T: traversal-01 §4.7).
- Actions proposed together are grouped under one expandable row (T: traversal-01 §4.7).
- Filter by **Status** or **Requested by**; search; date range **up to 90 days**; **Export CSV** (T: traversal-01 §4.7).
- Each action records who requested it, who approved it (where applicable), and what happened (T: traversal-08-blog-3.md, Actions post).
- Activity "can be reviewed alongside changes to access and policies" and exported "for internal reviews and audits" (T: traversal-08-blog-3.md, Actions post). The export format is not documented.

#### A3.2 Audit logs

##### Resolve Audit Logs: purposes and kinds

- Stated purposes: security monitoring, compliance and governance, operational troubleshooting (R: resolve-02 §2.1).
- Questions it is said to answer: who did what and when; which actions Resolve ran in integrations and who approved them; who changed what Resolve may do; which external systems were accessed and whether calls succeeded; which integration APIs Resolve used (R: resolve-02 §2.1).
- Three kinds (R: resolve-02 §2.1):
  1. **User Access Logs**: authentication, authorization and user API access. Via the Audit Logs API stream. Content: user authentication and logout; authorization, role and group changes; API requests made to Resolve; team configuration changes. No activity_type catalogue is given for this kind (R: resolve-02 §2.2).
  2. **Action and tool permission events**: each action, approvals, outcomes, and tool-permission changes. Same Audit Logs API stream (R: resolve-02 §2.3).
  3. **Integration Access Logs**: each API request to configured integrations made by the Resolve Satellite. **Not** in the Audit Logs API; available only from the Satellite (R: resolve-02 §2.1, §2.6).
- UNCLEAR: the intro implies all three kinds are API-accessed; FAQ 2 says Integration Access Logs are Satellite-only (R: resolve-02 §2.1, §15 item 5).

##### Resolve Audit Logs API

- Endpoint: `GET /audit_logs/:orgId`. Base URL `https://api.app0.resolve.ai/audit_logs/:orgId`. Path parameter `orgId` (string, required, "Your organization's unique identifier") (R: resolve-02 §2.2).
- Authentication: API token created in the web app at `https://agent.resolve.ai/admin/api-tokens` (sidebar **API Tokens**). Steps: open API Tokens; click **Create API Token**; name it; copy and store it (shown only once); click **"I copied the token!"**. Header: `Authorization: Bearer <token>` (R: resolve-02 §2.2).
- Token revocable at any time by an admin; rotation policy is the customer's (R: resolve-02 §2.2, §2.7 FAQ 4).
- Role required to create the token: not stated (UNCLEAR) (R: resolve-02 §2.2).

Query parameters (R: resolve-02 §2.2):

| Name | Type | Required | Description |
|---|---|---|---|
| `start` | string | Optional | ISO 8601 start, e.g. `2025-07-01T00:00:00Z` |
| `end` | string | Optional | ISO 8601 end, e.g. `2025-07-07T23:59:59Z`; exclusive upper bound |
| `limit` | string (sic) | Optional | Max 1000; 1 to 1000. Parameter typed "string" in source, described as numeric |
| `category` | string | Optional | One category, such as `actions` or `tool_permissions` |
| `activity_type` | string | Optional | One kind of event, such as `action_approved` |
| `action_id` | string | Optional | Events of one action |
| `team_id` | string | Optional | Events belonging to one team |

- Filters combine with AND (R: resolve-02 §2.2).
- Time-range rules: both omitted = last 24 hours; only `start` = `end` = start + 1 day; only `end` = `start` = end - 1 day; maximum range **7 days**; `start` must precede `end`; violation returns `400` (R: resolve-02 §2.2).
- Errors: 400 (invalid or missing time range, malformed dates, range over 7 days); 401 (missing or invalid Bearer token); 404 (organization not found); 500 (internal or downstream failure) (R: resolve-02 §2.2).
- Pagination: newest to oldest, up to 1000 per request (default 1000). When more may exist the response includes `end_before`; send it as `end` on the next request. Keep requesting until a response has **no** `end_before`; do not stop because a page is smaller than `limit`. Two pages can occasionally contain the same entry; use `event_id` to de-duplicate (R: resolve-02 §2.2).
- Response shape: `{ "logs": [ { "timestamp": "...", "log": { ... } } ], "end_before": "..." }`. `timestamp` = when recorded; `log` = the event (R: resolve-02 §2.2).
- Event schemas are OCSF classes, OCSF version **1.5.0** (R: resolve-02 §2.2, §2.7 FAQ 5).
- Retention: everything on the Audit Logs API, including action and tool-permission events, is kept **30 days** (R: resolve-02 §2.7 FAQ 2; §2.5).
- Timestamps: ISO 8601 UTC (R: resolve-02 §2.7 FAQ 3).

SIEM export procedure (R: resolve-02 §2.5):
1. Request a window of up to 7 days with `start` and `end`. Add `category` to get only these events.
2. While the response has `end_before`, request again with `end` = that value.
3. Skip any `event_id` already stored.
- Run on a schedule, each run starting where the last ended. Events are kept 30 days on the API, so export is the only long-term option ("For longer retention, export to your own SIEM") (R: resolve-02 §2.5, §2.7).

##### Resolve audit event fields

Fields on every event (R: resolve-02 §2.3):

| Field | Description |
|---|---|
| `event_id` | Unique ID; use to drop repeats |
| `time` | ISO 8601 UTC |
| `category`, `activity_type` | What happened |
| `organization_id` | Organization |
| `actor.type` | `user` (a person), `agent` (Resolve on an investigation or Task), `system` (housekeeping, e.g. expiring an unanswered request) |
| `actor.id`, `actor.email` | Resolve user ID and email, when known |
| `actor.surface` | `web`, `slack` or `msteams` |
| `actor.platform_id`, `actor.display_name` | Slack or Teams ID and name when Resolve could not match the person to a Resolve user |

Action event fields (`category: actions`) (R: resolve-02 §2.3):

| Field | Description |
|---|---|
| `action_id` | The action; shared by all its events. Shown as Proposal ID in Action History |
| `tool` | The write tool, as Action History names it (e.g. `git__dispatch_workflow`) |
| `integration_instance_id`, `integration_key`, `integration_name` | The integration. Absent for a Resolve Action such as `escalate_oncall` |
| `permission` | Tool permission at request time: `needs_approval` or `always_allow` |
| `granting_action_id` | Set when an earlier approval covers this action (example: a later push to an approved branch); value is that earlier `action_id` |
| `source_kind`, `source_id` | `chat` (investigation, chat or Task run; open at `agent.resolve.ai/chat/<source_id>`), `issue`, or `alert` |
| `team_id`, `task_id` | Team and Task, if any |
| `credential_used` | `shared` (integration's credentials) or `user` (approver's own account). Set on approval and on the final event |
| `provider_login` | Approver's account in the integration (e.g. GitHub login), when the action ran as them |
| `outcome` | `applied`, `no_op`, `not_applied`, `partially_applied`, `unknown` |

Tool-permission events (`category: tool_permissions`) (R: resolve-02 §2.3):

| `activity_type` | Meaning |
|---|---|
| `tool_permissions_updated` | Someone saved the organization default or a team's overrides for an integration |
| `task_tool_permissions_updated` | Someone saved a Task's overrides for an integration |
| `resolve_action_settings_updated` | Someone changed the permission of a Resolve Action (example `escalate_oncall`) or the workflow blocklist |

- `changes[]` for the first two: one entry per tool, with `integration_instance_id`, `integration_key`, `integration_name`, `task_id` (on Task events), `changes[].scope` (`organization`, `team`, `task`), `changes[].team_id`, `changes[].tool_kind` (`built_in` or `mcp`), `changes[].tool`, `changes[].from` and `changes[].to` (`permission` of `blocked`, `needs_approval` or `always_allow`, plus `runs_as: "approver"` when applicable; `null` = no setting at this level, so the tool follows the level above).
- `changes_truncated: true` when a save changed more than 200 tools; the event lists the first 200.
- `team_access_changes`: teams whose access was turned on or off.
- `cli_command_policy_changed: true` when a Task's CLI command policy changed.
- `resolve_action_settings_updated` changes: `setting: "resolve_action"` with `name` and `from`/`to`; or `setting: "workflow_blocklist"` with `added` and `removed` lists.
- `other_settings_changed: true` when the same save changed a setting the event does not list.

Sample action event (abridged from source, R: resolve-02 §2.3):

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

Sample tool-permission event (abridged, R: resolve-02 §2.3): activity `tool_permissions_updated`, actor user with email, and a `changes` array with a `scope: organization` entry moving `git__dispatch_workflow` from `blocked` to `needs_approval` with `runs_as: "approver"`, and a `scope: team` entry adding MCP tool `create_issue` as `always_allow` (team entry `from: null`).

##### Resolve OCSF samples (User Access Logs)

- Authentication, class 6001: common fields `organization_id`, `activity_id` (logon, logoff), `auth_protocol_id` (e.g. SAML, OAuth2), `category_uid`, `class_uid`, `type_uid`, `status_id` (success/failure), `user {name, email}`, `time`, `service.name` (e.g. "Resolve Web App"), `http_request {user_agent, url}`, `metadata {product, version}`, `src_endpoint {ip, type_id}`, `dst_endpoint {hostname}`, `is_remote`. Sample: `class_uid` 6001, `type_uid` 600101, `auth_protocol_id` 3, `metadata.version` "v2.3.1" (R: resolve-02 §2.7).
- Authorization, class 6002 ("Authorize Session"): `organization_id`, `activity_id`, `category_uid`, `class_uid`, `type_uid`, `status_id`, `severity_id`, `event_time`, `user`, `groups` (array of `{name}`), `session.uid`, `http_request`, `metadata`, `src_endpoint`, `message`. Sample: `"auditable": true`, `class_uid` 6002, `type_uid` 600202, message "User added to admin and editor groups" (R: resolve-02 §2.7).
- API Activity, class 6003: `activity_id`, `category_uid`, `class_uid`, `type_uid`, `status_id`, `severity_id`, `time`, `message`, `method`, `endpoint`, `actor {user, session_uid}`, `http_request {url, http_headers}` (sensitive values redacted), `http_response {status_code, http_headers}`, `src_endpoint {ip}`, `dst_endpoint {hostname, port}`, `metadata {product, environment}`. Sample redacts `authorization`, `x-generated-nonce`, `set-cookie` as `"REDACTED"` (R: resolve-02 §2.7).
- Field naming is not uniform: the Authorization sample uses `event_time`; others use `time` (R: resolve-02 §2.7, §15 item 23).
- Audit log `limit` parameter typed "string" in the parameter table; described as an integer range (R: resolve-02 §15 item 24).

##### Resolve Integration Access Logs (Satellite)

- Captures outbound API requests made by the Satellite during autonomous execution and human-in-the-loop investigations and actions: monitoring tools, cloud providers, custom integrations (R: resolve-02 §2.6).
- Fields: integration and endpoint accessed; HTTP method and status code; request and response sizes; success or failure outcome; sanitized request and response metadata (R: resolve-02 §2.6).
- Access: from the Satellite via **stdout/stderr** or **OTLP**. Not retained by Resolve (R: resolve-02 §2.6).
- Each record: structured JSON with `audit: true`; standard metadata (timestamp, level, message) (R: resolve-02 §2.6).
- Notable fields: `integrationKey` (e.g. `prometheus`, `grafana`), `method`, `baseUrl` (no query parameters), `statusCode`, `result` (`success` or `error`), `requestBodyBytes`, `responseBodyBytes` (R: resolve-02 §2.6).
- Filter examples: Loki/LogQL `{job="satellite-telemetry"} | json | audit="true"`; Splunk `index=satellite-index audit=true`; Datadog `audit:true source:satellite-telemetry` (R: resolve-02 §2.6).
- "Audit logs never capture authentication secrets or tokens used in request headers" (R: resolve-02 §2.6).
- OTLP setup (R: resolve-02 §2.6 FAQ 1): both required: `OTLP_LOGGING` (OTLP only) or `OTLP_AND_CONSOLE_LOGGING` (OTLP plus stdout/stderr), value `"true"`; and receiver URL `OTLP_LOGS_RECEIVER_URL`. Endpoint: `{OTLP_LOGS_RECEIVER_URL}/v1/logs`, protocol OTLP HTTP/JSON. Fallback: `OTLP_RECEIVER_URL` if the logs URL is unset; if neither is set, OTLP export is disabled.
- Kubernetes Satellite connection flag: `connection.enableAuditLogging: true`; records tagged `"audit": true`; view with `kubectl logs statefulset/resolve-satellite --tail=100 | grep '"audit":true'` (R: resolve-03, Kubernetes section).
- Retention of Integration Access Logs: no period given (R: resolve-02 §16).

##### Traversal audit log

- API: `GET /v0/event-logs` (beta; "may change before stabilizing at `/v1`"; excluded from public reference docs) (T: traversal-02-api-and-changelog.md, Audit area).
- Role: **Admin only**. Rate limit: 100 requests per minute (T: traversal-02, Audit area).
- Returns audit events for the organization, newest first (T: traversal-02).
- Query parameters: `type` (EventLogType enum, e.g. `integrations.update`); `start_time` (inclusive, ISO-8601 UTC); `end_time` (exclusive, must be greater than `start_time` if both set); `page` (min 1); `limit` (min 1, max 100) (T: traversal-02).
- Responses: 200 `EventLogList`; 400, 401, 403, 429 (rate limit), 500 (T: traversal-02).
- `EventLogType` values (new values may be added; clients should treat unknown values gracefully): `integrations.create`, `integrations.update`, `integrations.delete`, `api_keys.create`, `api_keys.delete`, `users.invite_sent`, `users.invite_accepted`, `users.role_granted`, `users.archive`, `auth.login`, `auth.logout`, `sessions.create`, `sessions.update`, `sessions.delete` (T: traversal-02).
- `EventLog` (required `id`, `time`, `type`, `user_id`, `user_email`, `data`). `id` integer (stable); `time` UTC; `user_id` null for system events or deleted users; `user_email` may be null or a placeholder (T: traversal-02).
- `data`: for lifecycle events (anything except `.update`) a snapshot of the resource at the event time (e.g. `integrations.create` returns `id`, `name`, `type`, `created_by_user_id`, `created_by_user_email`). For `.update` events a diff: map from field name to `{ "old": ..., "new": ... }`, only changed fields (T: traversal-02).
- `EventLogList` required: `event_logs` (newest first by `id`), `count`, `total`, `prev`, `next` (T: traversal-02).
- Audit records identify the machine caller without the token; investigations started with a service-account key are attributed to the account; the key list records the admin who created each key (T: traversal-03 §9.3.7).
- Not documented for Traversal: audit event types for policy changes (Actions policy, role changes beyond `users.role_granted`, usage-limit changes), export formats, retention period (see Part C).
- Traversal audit trail claims (vendor claims): "every action with reasoning and evidence" (T: traversal-09-blog-4.md, Enterprise Controls); "the audit trail shows what was accessed, not just what was done" (T: traversal-09-blog-4.md, data-leaves post; feature name and format not stated); "a full reasoning chain for every diagnosis ... becomes part of the audit record by default" (T: traversal-06-blog-1.md, financial services post).
- Traversal: a Worker's post-incident self-assessment "is an audit-like record of root-cause accuracy and missing data" (T: traversal-06-blog-1.md).

#### A3.3 Audit exclusions and secrets

- Resolve Audit Logs exclude: what was sent to the tool, what the tool returned, why Resolve requested the action (R: resolve-02 §2.4).
- Resolve Integration Access Logs: no authentication secrets or header tokens (R: resolve-02 §2.6).
- Traversal event logs: user identity fields; `data` snapshots (contents of data not enumerated) (T: traversal-02).

#### A3.4 Retention summary

| Store | Retention | Source |
|---|---|---|
| Resolve Audit Logs API (all categories) | 30 days | (R: resolve-02 §2.7) |
| Resolve Action History | Not stated | (R: resolve-02 §15 item 27) |
| Resolve Integration Access Logs | Not retained by Resolve; only in Satellite stdout or OTLP sink | (R: resolve-02 §2.6) |
| Resolve Satellite replica metadata | 30 days after last observation | (R: resolve-02 §12.3) |
| Traversal activity (Actions) | Date range filter up to 90 days in UI | (T: traversal-01 §4.7) |
| Traversal event logs (`/v0/event-logs`) | Not stated | (T: traversal-02) |
| Traversal service-account session activity review | "last seven days" in the console; not a retention statement | (T: traversal-02 changelog [32]) |
| Traversal Connector | No persistence of request/response data | (T: traversal-03 §1.1.6) |

#### A3.5 Traversal Knowledge and session history as audit surfaces

- Unmetered usage "still appears in session history" when limits cannot be read (T: traversal-01 §7.14).
- Investigations keep the version they started with (T: traversal-01 §6.9).
- Worker activity feed: a mirrored, searchable view of everything the Worker sees and does: each channel message plus the tool calls the Worker makes (T: traversal-01 §3.6.2).
- Worker feed for Slack and Teams Workers: channel messages plus tool calls (T: traversal-01 §3.6.2).

### A4. Identity and access

#### A4.1 Sign-in methods and entry points

##### Resolve

- Users open Resolve at `agent.resolve.ai`. Sign-in runs on `app0.resolve.ai`, so SAML values use `app0.resolve.ai`. After sign-in the app opens at `agent.resolve.ai` (R: resolve-02 §6.1).
- SAML 2.0 is the only SSO protocol with setup pages in the research (R: resolve-02 §6.1, §15 item 4). Security FAQ says "SAML and OIDC-based SSO" (R: resolve-02 §3.5).
- Supported IdPs named: Google SSO, Okta, Azure AD (Entra). All set up as SAML 2.0 custom apps (R: resolve-02 §6.1).
- Plugins: OAuth on first connect; no API key for normal plugin use (R: resolve-02 §13.1).
- Sales page: "Approved access only: SAML SSO, RBAC, and admin controls" (R: resolve-05 site-product-1, Security section). Pricing page names SAML and OIDC and SCIM; Okta and Entra appear only in the integrations library (R: resolve-05, gaps list).
- Security FAQ: "Set up SSO for user authentication" (customer responsibility) (R: resolve-02 §3.6).

##### Traversal

- Sign-in methods: **SSO, Google sign-in, email magic links**. Org admin controls which are available (T: traversal-03 §7.1).
- Entry: `app.traversal.com`, or the dedicated deployment address (single-tenant SaaS or BYOC) (T: traversal-03 §7.1).
- User enters email; Traversal matches the email domain to an organization and shows the available methods. If SSO, redirect to IdP. No match: "Email not found" (T: traversal-03 §7.1).
- Steps: (1) enter email, (2) authenticate with provider (enterprise SSO, Google, or magic link), (3) access Traversal (T: traversal-03 §7.1).
- Deployment pages say users sign in with SSO only; contradiction with auth page (T: traversal-03 §7.1, §10 C8).
- SSO on single-tenant SaaS: "SSO required" (T: traversal-02 changelog [58]).
- Operators (Traversal staff) on BYOC and single-tenant: SSO plus second factor; BYOC via Tailscale VPN; Okta is the operator IdP (T: traversal-03 §7.9, §1.1.4, §1.1.5).

#### A4.2 Organization access models (Traversal)

| Model | Who can sign in |
|---|---|
| **Invite-only** (default for most organizations) | New users must receive an email invitation. Invite email holds a sign-in link with a one-time invite code tied to the email. Code consumed on first use, cannot be reused |
| **Open access (domain-based)** | Any user with a registered matching email domain, no invite. Users whose domain is not registered still need an invite |

(T: traversal-03 §7.2.)

- Inviting users: Settings → **User Management** (auth page) vs **Settings → Account management** (roles page); enter one or more emails, comma-separated, and choose a role; invitee gets email with personalized link and one-time code (T: traversal-03 §7.3, §10 C1).
- Inviting an existing user: if already has the role nothing happens; if upgrade needed the new role is granted immediately; no duplicate accounts (T: traversal-03 §7.3).
- Common errors (T: traversal-03 §7.7): "Email not found" (domain not registered or no invite); "An invite is required" (invite-only, no valid invite); "Your invite has expired" (codes expire after "a set period"; resend creates a fresh code and invalidates the old); SSO redirect fails (redirect URI mismatch); "User is not assigned to the client application" (Okta); "Request pending" (Entra admin consent missing); "Signed in, no data" (integrations not configured).
- Invite code validity period: not stated (T: traversal-03 §11.3).
- Resolve equivalent: Resolve sign-in enforcement, JIT creation; see A4.5-A4.6.

#### A4.3 Single sign-on: Resolve SAML configuration

##### General (R: resolve-02 §6.1)

- Users are provisioned automatically the first time they log in (just-in-time, JIT). Caveat: sign-in enforcement ends JIT creation for people outside the directory (R: resolve-02 §6.1, §8).
- Directory sync for pre-provisioning: see A4.7 (R: resolve-02 §6.1).
- Roles are mapped by Resolve, not in the admin UI: define groups in the IdP (examples `eng-team`, `resolve-admins`), then ask the Resolve contact to map groups to Member or Admin (R: resolve-02 §6.2).

##### Okta SAML (R: resolve-02 §6.3)

- Must be completed by an Okta Administrator. Requires an Okta licence supporting custom SAML app integrations (typically Workforce Identity at Business or Enterprise tier).
- Steps: Okta Admin Dashboard > **Applications > Applications** > **Create App Integration** > **SAML 2.0** > **Next**. Warning: if evaluating several vendors, create a separate SAML app for Resolve.
- App name `ResolveAI`; logo.
- Single sign-on URL `https://app0.resolve.ai/auth/saml/callback`; Audience URI (SP Entity ID) `app0.resolve.ai` exactly (no scheme, trailing slash, path or fragment); Default RelayState blank; Name ID format `Unspecified`; Application username `Okta username` (must be the primary email), or `user.email` if Okta usernames are not emails.
- Attribute statements (case-sensitive): `email` = `user.email`; `firstName` = `user.firstName`; `lastName` = `user.lastName`.
- Group attribute statement (optional RBAC): Name `groups`; filter to choose groups (example `resolve-admins`). Assignments tab controls which users or groups can access.
- Sign On tab > View Setup Instructions: copy Sign on URL, Sign out URL, Issuer (Entity ID), signing certificate; send to Resolve contact.
- Test: save; assign a test user; incognito sign-in at `agent.resolve.ai`; click Resolve AI tile in Okta dashboard (IdP-initiated). "Resolve AI supports both sign-in paths."
- Troubleshooting: capture the SAML request (dev tools, Network, Preserve log, Disable cache); compare ACS and metadata URL; Okta System Log can lag.

##### Azure AD (Entra) SAML (R: resolve-02 §6.4)

- Must be completed by an Azure AD Administrator.
- Enterprise applications > **+ New application** > **+ Create your own application**; name `ResolveAI`; "Integrate any other application you don't find in the gallery".
- Single sign-on > SAML. Identifier (Entity ID) `app0.resolve.ai`; Reply URL (ACS URL) `https://app0.resolve.ai/auth/saml/callback`; Relay State blank.
- User Attributes & Claims: `nameidentifier` = `user.userprincipalname`; `email` = `user.userprincipalname` or `user.mail`; `firstName` = `user.givenname`; `lastName` = `user.surname`; optional groups; then **create SAML Certificate**.
- Assign users and groups; only those assigned can authenticate.
- Share: Login URL, Logout URL, Azure AD Identifier, Base64 Certificate.
- No troubleshooting section or group-claim example on this page.

##### Google Workspace SAML (R: resolve-02 §6.5)

- Must be completed by a Google Workspace Administrator.
- Admin console > Apps > Web and mobile apps > Add app > Add custom SAML app; name `Resolve`.
- Copy and send: SSO URL, Entity ID, Certificate (or `metadata.xml`).
- Service provider details: ACS URL `https://app0.resolve.ai/auth/saml/callback`; Entity ID `app0.resolve.ai`; Start URL blank; Name ID format `UNSPECIFIED`; Name ID `Primary email`.
- Attribute mapping: Primary email to `email`; First name to `firstName`; Last name to `lastName`; optional Groups to `groups`.
- Enable the app for the groups that should access Resolve in the admin console.
- Google SSO page does not mention SCIM.

##### SAML comparison (R: resolve-02 §6.6)

| Item | Okta | Azure AD (Entra) | Google Workspace |
|---|---|---|---|
| Protocol | SAML 2.0 | SAML 2.0 | SAML 2.0 |
| ACS / SSO URL | `https://app0.resolve.ai/auth/saml/callback` | same | same (labelled ACS URL) |
| Entity ID / Audience | `app0.resolve.ai` | `app0.resolve.ai` (Identifier) | `app0.resolve.ai` |
| Name ID format | Unspecified | nameidentifier = UPN claim | UNSPECIFIED |
| Name ID value | Okta username (primary email) | `user.userprincipalname` | Primary email |
| Email claim | `user.email` | `user.userprincipalname` or `user.mail` | Primary email |
| Groups claim | `groups` (optional filter) | Optional groups | `groups` (optional) |
| Who completes | Okta admin | Azure AD admin | Google Workspace admin |
| SCIM | Yes | Yes | Not documented |
| Troubleshooting section | Yes | No | No |
| Test steps | Yes (SP and IdP-initiated) | No | No |

#### A4.4 Single sign-on: Traversal configuration

##### Generic SAML fields to send Traversal (T: traversal-03 §7.4.4)

| Field | Required | Description |
|---|---|---|
| Metadata URL | Send this **or** Sign In URL + X509 cert | Recommended; contains sign-in URL, cert and bindings |
| Sign In URL | Required if no Metadata URL | SSO endpoint |
| X509 Signing Certificate | Required if no Metadata URL | `.pem` and `.cer` accepted |
| Sign Out URL | Optional | SLO endpoint |
| User ID Attribute | Optional | Defaults to NameID; only if primary email is under another attribute |
| Protocol Binding | Optional | `HTTP-POST` or `HTTP-Redirect`; default `HTTP-Redirect` |
| Signed authentication request | Optional | `yes`/`no`, default `no`. If yes: signing algorithm `RSA-SHA256` (default) or `RSA-SHA1`; digest `SHA256` (default) or `SHA1`. Traversal shares a signing cert back |

- Attribute mappings for `email`, `name`, optionally `groups` or `roles` (T: traversal-03 §7.4.4).
- Users are identified by email. NameID (SAML) must map to the primary email, format `EmailAddress`; OIDC `email` scope and claim must map to primary email. Wrong or missing email gives "Email not found" (T: traversal-03 §7.4.1).
- Traversal returns ACS URL and SP Entity ID to configure the IdP (T: traversal-03 §7.4.4).

##### Traversal Okta OIDC (T: traversal-03 §7.4.2)

1. Okta Admin Console > Applications > Applications > Create App Integration > **OIDC - OpenID Connect**, application type **Web Application**.
2. Sign-in redirect URI `https://dev-ppocc0m78uclwopp.us.auth0.com/login/callback`. Optional initiate login URI `https://app.traversal.com`.
3. Assignments tab: assign users or groups.
4. Copy Client ID and Client Secret; verify scopes include `openid`, `email`, `profile`.
5. Send to Traversal: Okta domain, Client ID, Client Secret, scopes `openid email profile`.

##### Traversal Entra ID OIDC (T: traversal-03 §7.4.3)

1. Entra admin center > Entra ID > App registrations > New registration.
2. Authentication > Platform configurations > add **Web**; redirect URI as above.
3. Certificates & secrets > New client secret; copy the **Value** immediately (shown once).
4. API permissions > **Grant admin consent for <tenant>**. Without it, assigned users see "Request pending". "The most common cause of failed Entra sign-ins."
5. Enterprise applications > Traversal > Properties > **Assignment required = Yes**; then Users and groups > assign.
6. Send: domain, Application (client) ID, client secret value.

##### Traversal generic OIDC (T: traversal-03 §7.4.5)

- Obtain Issuer URL (Traversal discovers via `/.well-known/openid-configuration`), Client ID, Client Secret, scopes `openid email profile`. Register the same redirect URI. Assign users.

##### Traversal Google Workspace SAML (T: traversal-03 §7.4.6)

1. Admin Console > Apps > Web and mobile apps > Add app > Add custom SAML app; download IdP metadata XML.
2. Enter ACS URL and Entity ID from Traversal; Name ID format `EMAIL`; map `email` and `name`.
3. User access: On for everyone or scoped to OUs; users in disabled OUs cannot sign in.
4. Send: Google Workspace domain, metadata XML, attribute mappings (`email`, `name`, optional `groups`).
- Tip: coordinate a test sign-in before rollout.

##### Traversal assignment rule and session security

- "Every IdP requires users or groups to be assigned to the Traversal application; unassigned users cannot sign in even with valid credentials. 'The most common cause of failed SSO logins.'" (T: traversal-03 §7.4).
- Session security: OIDC and OAuth 2.0 with PKCE for browser sign-in; short-lived access tokens refreshed in background; HTTPS-only cookies with strict same-site; CSRF protection on state-changing requests; token lifetimes not stated (T: traversal-03 §7.8).
- Redirect URI is the dev Auth0 tenant host; production callback host not given (T: traversal-03 §7.4, §10 C10).

#### A4.5 Sign-in enforcement (Resolve)

- Restricts sign-in to people in the synced directory. **Off until turned on**. Resolve shows the access change before enabling; the confirm button names the consequence (R: resolve-02 §8).
- Groups become linkable as soon as pushed; enforcement is separate (R: resolve-02 §8, §9).
- Preconditions (comparison built only when all hold):
  - Sync health is **healthy**. Otherwise the banner reads "Needs attention: the last directory push failed" with the reason.
  - The directory contains at least one **active** user.
  - Enabling must not remove every admin.
- Review procedure: Admin > Authentication > **Sign-in enforcement** > start the review. Resolve computes the comparison and opens **Review access changes**.
- Dialog shows how many people can sign in today and group changes into:
  - **Removals**: people who can sign in today and would lose access (admins who would lose access are marked).
  - **Additions**: people in the directory who would gain access.
  - **Unaffected**: people who keep access either way.
- Confirm button text: no one loses access: **Enable sign-in enforcement**; otherwise **Remove N users and enable sign-in enforcement** (styled destructive).
- Important limit: lists include only people Resolve already knows; they cannot include someone who would be created on first sign-in. Enabling also ends just-in-time creation for everyone else at the domain.
- Stale comparison: if the directory changed after the comparison was built, Resolve refuses the confirmation; start the review again.
- Turning off: **Turn off sign-in enforcement** in the same section; people outside the directory can sign in again and JIT creation resumes.
- Push failure while on: enforcement stays on; a broken directory does not reopen sign-in; the imported directory stays stale until the provider pushes again.
- Not documented: list of what "active" means; per-domain setting besides domains on the SCIM connection; MFA, session length, logout behaviour (R: resolve-02 §16).
- Traversal equivalent: invite-only access model (A4.2); no sign-in enforcement feature documented.

#### A4.6 Directory provisioning (SCIM 2.0) (Resolve)

##### Effects (R: resolve-02 §7.1)

- The IdP pushes users and groups to Resolve. Link a group to a team to keep that team's roster current. Enforce sign-in against the directory (A4.5).
- **A push does not grant or remove access.** Pushed users appear active in the imported directory.
- **A pushed group does not affect a team until linked.** Resolve stores every assigned group.
- **Push users before groups.** People without a Resolve account yet are left off the linked team.

##### Deactivation and removal (R: resolve-02 §7.2)

| Provider action | Result in Resolve |
|---|---|
| User set inactive | Account frozen, sessions ended immediately. Not deleted |
| User deleted | Account tombstoned, sessions ended. Record retained |
| User re-created | Account restored. Only a fresh create restores a removed user |
| Group deleted | Stops conferring membership; linked teams update |

##### Operations and limits (R: resolve-02 §7.3)

- `/Users` and `/Groups`: list, create, read, replace, update, delete. `/ServiceProviderConfig` and `/Schemas`: readable.
- Not supported: bulk operations, sorting, password changes.
- List results: default 100 per page; maximum page size 200.
- Accepted filters only:

| Endpoint | Accepted filter |
|---|---|
| `/Users` | `userName eq "value"` only. `externalId eq` is **not** supported |
| `/Groups` | `displayName eq "value"` or `externalId eq "value"` |

- Any other filter returns an explicit error (not a wrong result set).

##### Refused pushes (R: resolve-02 §7.4)

- Message: "Email domain is not configured for this SCIM connection."
- Only email domains configured on the connection are accepted. Matching is exact; subdomains are not included (a connection for `example.com` refuses `someone@eng.example.com`).
- Purpose: stops an IdP provisioning into a domain it does not own.
- Fix: map the provider to send an address on a configured domain, or ask the Resolve contact to add the domain.
- Refusals show as **Sync needs attention** on **Admin > Authentication**, with the reason.

##### Okta SCIM setup (R: resolve-02 §7.5)

1. Get credentials: Resolve > Admin > Authentication > **Directory provisioning (SCIM)** > **Generate SCIM credentials**. Gives a SCIM base URL `https://api.app0.resolve.ai/scim/v2/i/<your-connection-id>` and a SCIM token. Token shown only on create or rotate; lost token: use **Rotate**. Use the base URL exactly as shown.
2. Enable provisioning: Okta Admin > Applications > ResolveAI > General > App Settings > Edit > Provisioning = **SCIM** > Save. A Provisioning tab then appears.
3. Connection: Provisioning > Integration > Edit: SCIM connector base URL; Unique identifier field for users `userName`; supported provisioning actions **Push New Users**, **Push Profile Updates**, **Push Groups**; Authentication Mode **HTTP Header**; Authorization `Bearer <your SCIM token>`; **Test Connector Configuration**, then Save. `userName` must contain the person's email.
4. To App > Edit: enable **Create Users**, **Update User Attributes**, **Deactivate Users**. Deactivating in Okta freezes the account and ends sessions immediately; history is kept.
5. Attribute mapping (To App): `userName` = `user.email`; `givenName` = `user.firstName`; `familyName` = `user.lastName`. Only `userName` is required.
6. Assign: Assignments tab > assign users or groups; Okta pushes people on assignment. Push users before groups.
7. Push groups: Push Groups tab > Push Groups > select groups > keep **Push group memberships immediately** on > Save.
8. Link groups to teams in Resolve, not Okta. Then optional sign-in enforcement.

Okta SCIM troubleshooting (R: resolve-02 §7.5):
- "Test Connector Configuration fails, or Okta reports HTML instead of JSON": base URL must match the one shown and use the `api.` host. A URL built from the application host reaches the web app.
- "A group pushed, but people are missing from the team": Okta must push them as users first.
- "Someone was pushed but cannot use Resolve": the push does not grant access; access begins at first sign-in.
- Token rotation: **Rotate** issues a replacement; the old token keeps working for **24 hours**. If a token may have leaked, use **Revoke**, which stops it immediately.
- Group external IDs are empty for Okta. Renaming a group pushes the new name; linked teams keep their binding.

##### Microsoft Entra ID SCIM setup (R: resolve-02 §7.6)

1. Credentials: same Generate SCIM credentials. Use the **Entra variant** URL `https://api.app0.resolve.ai/scim/v2/i/<your-connection-id>?aadOptscim062020`. The suffix makes Entra send standards-compliant update operations; Resolve accepts the URL with or without it. Token shown once.
2. Azure Portal > Entra ID > Enterprise applications > ResolveAI > Provisioning > Get started > Provisioning Mode = **Automatic**.
3. Admin Credentials: Tenant URL = Entra variant URL; Secret Token = SCIM token. Test Connection, then Save.
4. Mappings > Provision Microsoft Entra ID Users: Entra maps `userPrincipalName` to `userName` by default; change `userName` to **`mail`**.

| Resolve attribute | Entra source |
|---|---|
| `userName` | `mail` |
| `name.givenName` | `givenName` |
| `name.familyName` | `surname` |
| `active` | account enabled state |

- Only `userName` is required. Resolve **refuses users whose `mail` is empty**; it does not invent an address.
5. Scope and on: Settings > scope = everyone assigned, or all users and groups. Assign users and groups. Provisioning Status = **On**. Save. Entra runs an initial cycle then follows its own schedule. Wait for the user cycle to finish before relying on groups.
6. Groups: Entra pushes in-scope groups automatically; link them to teams in Resolve.

Entra troubleshooting (R: resolve-02 §7.6):
- Test Connection fails: Tenant URL must use the Entra variant with `?aadOptscim062020` and the `api.` host.
- People provisioned with wrong address or refused: `userName` still mapped from `userPrincipalName`.
- Large group change looks half applied: Entra sends one request per member; refresh after a few seconds.
- Disabling an account: sets inactive; freezes the account, ends sessions, retains record.

##### Directory sync field mapping (R: resolve-02 §7.7)

| Resolve SCIM field | Okta source | Entra source |
|---|---|---|
| `userName` (must be email) | `user.email` | `mail` (changed from default UPN) |
| `givenName` | `user.firstName` | `givenName` |
| `familyName` | `user.lastName` | `surname` |
| `active` | (deactivate action) | account enabled |

- Unique identifier for users: `userName` (Okta). Entra's unique identifier is not stated.

##### Traversal directory sync

- Okta and Microsoft Entra ID push users and groups to Traversal over **SCIM** (T: traversal-03 §7.6). Endpoint, mapping, deprovisioning behavior and plan are not documented (T: traversal-03 §11.3).
- Traversal groups "can be created in Traversal or synced from Okta or Entra via directory sync" (T: traversal-03 §9.2).

#### A4.7 Roles and role-permission matrices

##### Traversal organization roles (T: traversal-03 §9.1)

Navigation: profile (bottom of left nav) > **Settings → Account management** with tabs **Users**, **Groups**, **Service accounts**. Org admin required (T: traversal-03 §9.1). The authentication page says **Settings → User Management** (T: traversal-03 §10 C1).

| Role | What it is for |
|---|---|
| **Org admin** | Running investigations and administering the organization |
| **Org member** | Running investigations |
| **Read-only member** | Reading investigations someone sends them (added in changelog [4]; "follow investigations without running them" for engineering leaders, auditors, partner teams) |
| **Setup-only** | Setting up integrations |

- Auth page example roles: Org admin, Org member, Setup-only. Roles page lists four, adding Read-only member (T: traversal-03 §10 C9).
- Service accounts hold **Org admin** or **Org member** per roles page; service-accounts page says roles are **Admin** or **Member** (T: traversal-03 §10 C2).

##### Traversal full permission matrix (verbatim, T: traversal-03 §9.1.1)

"Yes" = permitted (the source marks permitted cells with a check mark). Blank = not permitted.

| What they can do | Org admin | Org member | Read-only member | Setup-only |
|---|---|---|---|---|
| Open an investigation from its link | Yes | Yes | Yes | |
| Browse investigations in the web app | Yes | Yes | | |
| Run investigations and follow-ups in the web app, the API, or MCP | Yes | Yes | | |
| Start investigations in Slack or Microsoft Teams | Yes | Yes | | |
| Use Workers | Yes | Yes | | |
| View and manage Knowledge Bank | Yes | | | |
| Create MCP keys | Yes | Yes | | |
| Create personal API keys | Yes | Yes* | | |
| Set up integrations | Yes | | | Yes |
| Restrict connections, and manage users, groups, service accounts, usage limits, Actions, and organization settings | Yes | | | |

- `*` In some organizations only Org admins can create personal API keys (T: traversal-03 §9.1.1).
- Service accounts can hold Org admin or Org member; see service accounts page for what each role allows over API and MCP (T: traversal-03 §9.1.1).

##### Traversal additional role rules named elsewhere (T: traversal-01, traversal-02, traversal-03)

| Permission or action | Minimum role / who | Source |
|---|---|---|
| Sessions endpoints (create, list, get, stream, follow-up) | `member` | (T: traversal-02, Required roles summary) |
| Knowledge Files endpoints (`/v1/knowledge/files*`) | `member` or higher | (T: traversal-02) |
| Event logs (`GET /v0/event-logs`) | Admin only | (T: traversal-02) |
| `GET /v1/sessions` scope | Admin keys: every V1 API session in the org; Member keys: only sessions the service account created (service accounts) or narrower set (personal) | (T: traversal-02; T: traversal-03 §9.3.3) |
| Browse Knowledge Bank, add skills and docs, edit team-written content, comment on Wiki, review memories | Org member or higher. "Admin is not required." (conflicts with the matrix row "View and manage Knowledge Bank": Org admin only) | (T: traversal-01 §6.7; T: traversal-03 §9.1.1) |
| Read-only members and Setup-only users cannot use Knowledge Bank | n/a | (T: traversal-01 §6.7) |
| Deploy, start a Worker from chat (`worker start`) | Org member or higher | (T: traversal-01 §3.6.6; T: traversal-01 §3.7.3) |
| Stop a Worker from Edit Worker | Org member or higher; anyone in channel can stop via command or arrival-message control | (T: traversal-01 §3.6.6) |
| Workspace scan; auto-deploy rule | Org admins only | (T: traversal-01 §3.7.1) |
| Slack channel triggers: register, view, delete | Org admins only ("restricted" message for others) | (T: traversal-01 §8.3) |
| Teams triggers | Not stated for Teams (UNCLEAR) | (T: traversal-01 §9.3) |
| Connect Teams workspace (**Connect to Traversal**) | Traversal org admin (a Teams admin alone cannot complete) | (T: traversal-04, Teams section) |
| Read-only members cannot start investigations from Slack or Teams | n/a | (T: traversal-01 §8.9, §9.7) |
| Who can approve an action | Anyone who can run investigations and use the connection, incl. requester; not service accounts | (T: traversal-01 §4.5) |
| Change a role to choose who can approve actions | Org admin (roles page) | (T: traversal-01 §4.8) |
| Usage limits and Actions and groups and service accounts | Org admin | (T: traversal-03 §9.1.1) |
| Create Connector or Processor (Infrastructure) | Org admin | (T: traversal-03 §2.1, §3.1) |
| Processor page visibility | Contact representative if Processors not visible | (T: traversal-03 §3) |
| Usage & limits page | Org admins; "Other members see only their own usage" | (T: traversal-01 §7.2) |
| Analytics page | Available to Org Admins at `app.traversal.com/analytics` | (T: traversal-02 changelog, Analytics entry) |
| Restrict a connection to people and service accounts | Org admin required; setup-only users can add but not restrict | (T: traversal-03 §9.4.1) |

##### Traversal role assignment and combination (T: traversal-03 §9.1.2, §9.1.3)

- Each user has a **Default role**, chosen at invite, changeable (T: traversal-03 §9.1.2).
- Users joining through the org's email domain start as **Org member** (T: traversal-03 §9.1.2).
- A group can give members a **Mapped role** (T: traversal-03 §9.1.2).
- Multiple roles: user gets the permissions of each. Users tab **Effective role** column shows the highest role, direct or via group. User page shows source: group, invite or direct assignment (T: traversal-03 §9.1.2).
- Service accounts: higher of own role and groups' Mapped role (T: traversal-03 §9.1.2).
- Change a user's role: Users tab > open user > **Edit user** > choose **Default role** > **Save changes**. A group's higher role still applies; to lower access, also remove the group or change its Mapped role (T: traversal-03 §9.1.3).
- **Export** button on Users, Groups and Service accounts tabs downloads CSV (T: traversal-03 §9.1.3).
- Only "highest role" rule is documented for combinations (T: traversal-03 §11.4).

##### Resolve roles

- Two org roles: **Member** and **Admin** (R: resolve-02 §6.2).
- Role mapping from IdP groups is set up by Resolve, not in the admin UI (R: resolve-02 §6.2).
- Member and Admin matrix (R: resolve-02 §6.2):

| Permission | Member | Admin |
|---|---|---|
| View and start investigations | Yes | Yes |
| View integrations (read-only) | Yes | Yes |
| View settings (read-only) | Yes | Yes |
| Add and manage integrations | No | Yes |
| Manage ingest tokens | No | Yes |
| Configure data redaction rules | No | Yes |

- Admin "includes all Member permissions, plus" the three admin rows above.
- Other admin-only items named in the Resolve research (R: resolve-02 §6.2, §1, §2, §7, §10, §12):
  - Action History (`/admin/actions`).
  - Organization default and team overrides for tool permissions (only admins change).
  - Team-level Task overrides: admins can set any permission; non-admins may only tighten (R: resolve-02 §1.6).
  - Teams API token creation (Admin > API Tokens); token acts with creator's roles (R: resolve-02 §10.2).
  - Satellite list endpoint `GET /api/v1/satellites`: token's creator must currently hold the admin role (R: resolve-02 §12.3).
  - Admin > Authentication: SCIM credentials, imported directory, sign-in enforcement, sync health (R: resolve-02 §17).
  - Admin > Incident Channels (Teams incident model) (R: resolve-02 §11.2).
  - Admin > API Tokens (organization tokens) (R: resolve-02 §12.3).
  - Billing (Settings > Organization settings > Billing): "Billing is for organization administrators" (R: resolve-01 §14.1).
  - Escalation criteria: org admins can edit for any team; team admins for their teams (R: resolve-01 §3.7).
  - Primary On-Call setup needs an org admin, or a team admin for the team being set up (R: resolve-04, Datadog/PagerDuty sections).
  - Admin plugin (`resolve-ai-admin`) requires an **admin** role (R: resolve-02 §13.2).
  - Integration setup for each paging tool: admin access in Resolve (R: resolve-04).
  - Apps: "Publish an update or roll back" and "Rename, relabel, change owners, delete" are owner-only; open/search/ask/highlight for everyone (R: resolve-01 §8.2).
- Team membership roles (MEMBER / ADMIN) are separate from org roles and are team-scoped (R: resolve-02 §16 SSO roles; §10.5 Teams API).
- UNCLEAR: whether team admins may change tool permissions (R: resolve-02 §15 item 15).

##### Resolve combined role-permission matrix (synthesized from the rows above)

| Capability | Resolve org member | Resolve org admin | Resolve team admin (own team) |
|---|---|---|---|
| Start investigations and chats | Yes | Yes | Yes (inferred from member rights) |
| View integrations and settings (read-only) | Yes | Yes | Yes |
| Add and manage integrations | No | Yes | Yes for the team being set up (R: resolve-04 setup "org admin, or team admin for the team being set up") |
| Manage ingest tokens and redaction rules | No | Yes | Not stated |
| Tool permissions: organization default | No | Yes | Not stated (UNCLEAR) |
| Tool permissions: team override | No | Yes | Not stated (UNCLEAR) |
| Tool permissions: Task override | Tighten only (R: resolve-02 §1.6) | Any | Not stated |
| Approve an action that needs approval | Yes, if member has rights and connection (R: resolve-09 permission ceiling) | Yes | Not stated |
| Action History | No | Yes | Not stated |
| Audit Logs API (token) | Not stated | Not stated (token role not stated) | Not stated |
| Escalation criteria | No | Any team | Own teams |
| Link IdP groups to a team | No | Yes | Yes for own team, if not removing own Admin role (R: resolve-02 §9.4) |
| SCIM credentials, sign-in enforcement | No | Yes | Not stated |
| Billing and credit controls | No | Yes | Not stated |
| Satellites list (REST) | Not stated | Creator must be admin | Not stated |

##### Traversal synthesized matrix for Workers and channels

Rows are derived from the sources above; cells marked "Not stated" are not documented for that role.

| Capability | Org member | Org admin | Read-only member | Setup-only |
|---|---|---|---|---|
| Deploy a single Worker (web app or chat command) | Yes | Yes | Not stated | Not stated |
| Workspace scan and auto-deploy rules | No (admins only) | Yes | No | No |
| Stop proactive mode from Edit Worker | Yes (Org member or higher) | Yes | Not stated (command only, if in the channel) | Not stated |
| Delete a Worker (Edit Worker, type the name) | Not stated | Not stated | Not stated | Not stated |
| Slack channel triggers (register, view, delete) | Not stated (admins only per Slack page) | Yes | No | No |
| Approve a proposed action | Yes, if the member can use the connection | Yes, if the admin can use the connection | No (cannot run investigations) | No (not stated; cannot run investigations) |

#### A4.8 Groups and team-group mapping

##### Traversal groups (T: traversal-03 §9.2)

- Groups can be created in Traversal or synced from Okta or Entra through directory sync.
- A group can have: users and service accounts as members; a **Mapped role** for each member; access to restricted connections; a usage limit per member (T: traversal-03 §9.2).
- Create: Groups tab > **New group** > enter **Group name** > choose **Mapped role** > **Members & service accounts** (add one at a time or upload CSV) > **Create new group** (T: traversal-03 §9.2.1).
- Change: **Add member** (existing user or service account, or invite by email); remove via row menu > **Remove from group** (member loses role and access; usage history stays); **Edit group** to rename or change role; from a user's page **Edit user** or **Edit service account** > **Group membership** (T: traversal-03 §9.2.2).
- Integration access and usage limits are changed on their owning pages (T: traversal-03 §9.2.2).
- Delete: **Edit group** > **Delete group** > type the group name to confirm. Members lose the group's role, integration access and usage limits. **Cannot be undone** (T: traversal-03 §9.2.3).
- Guard rails (T: traversal-03 §9.2.4): Traversal refuses removing a member, deleting a group, archiving a user, or disabling or deleting a service account, if that leaves a restricted connection with no one who can use it. Refuses deleting a group if it would leave the organization without an Org admin. Fix: change the connection's access, or give another user Org admin, first.
- Group limit semantics: see A5.1.
- Traversal groups for Workers: a service account can join a group and gets the group's Mapped role and access to restricted connections; an account holding the chat or Workers default cannot join a group (T: traversal-03 §9.3.4).

##### Resolve team-group mapping (R: resolve-02 §9)

Supported group sources:

| Source | Group type | Members | Setup |
|---|---|---|---|
| Identity provider | Directory group sent over SCIM | Everyone in the group | Directory Sync (SCIM) |
| PagerDuty | Escalation policy | Everyone on the schedules the policy uses, plus users it targets directly | PagerDuty page, with an API token |
| Grafana IRM | On-call schedule | Everyone in the schedule's current rotations, **not** including overrides | Grafana page |
| Rootly | A team | Everyone on the team | Connect Rootly with an API key |

- Teams API lists more sources: Datadog and incident.io also (see Part C).

Sync timing (R: resolve-02 §9.2):
- Okta sends group changes when they happen. Microsoft Entra ID sends changes on its provisioning cycle, about every **40 minutes**. Resolve reads groups from PagerDuty, Grafana IRM and Rootly about every **10 minutes**.
- Within a linked team, Resolve updates within seconds of receiving a change.
- A group has no effect until linked to a team. Linking does not require sign-in enforcement.

Matching (R: resolve-02 §9.3):
- Identity-provider groups contain users already provisioned to Resolve.
- On-call groups are matched by **email address**, case-insensitive.
- A person who does not match a Resolve user is left off the team.

Linking (R: resolve-02 §9.4):
- Permission: you must be an admin of the team or an organization admin.
- Steps: Team > **Members**; choose a group for the **Member** role, the **Admin** role, or both; Confirm. Resolve updates the team immediately.
- **Warning**: linking replaces the team's members with the group's members. Resolve removes anyone not in a linked group, **including people added by hand**.
- Rules: one group per role (one for Members, one for Admins); one source per team (both groups from the same source); admins keep their own access (a team admin cannot link a group that would remove their own Admin role); the organization-wide team cannot be linked.

Roles (R: resolve-02 §9.5):
- Each person gets the role of the group they are in. A person in both groups gets **Admin**. Removed from the Admin group but still in the Member group: becomes Member and stays on the team.

While linked and unlinking (R: resolve-02 §9.6, §9.7):
- You cannot add or remove members by hand while a team is linked; change the group in its source or unlink.
- When a group is deleted in its source, people only in that group are removed from the team.
- Unlinking: if the team has another linked group, people only in the unlinked group are removed; if the last group is unlinked, all members are removed and you can add members by hand.

Team membership and sign-in (R: resolve-02 §9.8):
- Team membership does not give access to Resolve. A linked group can add a person to a team before their first sign-in. Sign-in and sign-in enforcement control who can use Resolve.

Troubleshooting (R: resolve-02 §9.9):
- Some people missing: not matched to a Resolve user. Identity-provider group: provision users before pushing the group. On-call group: check the on-call tool's email matches the Resolve email.
- Team did not change: if no one in the group matches, Resolve leaves the team unchanged instead of removing every member.
- Large change partly applied: each member arrives as a separate request (50 people = 50 requests). Resolve waits about **3 seconds** after the last request, then updates once.
- Change in source not visible: Entra up to 40 minutes; on-call sources up to 10 minutes.

##### Teams API membership model (R: resolve-02 §10.3-10.5)

- Team document: `id` (never changes), `version` (changes every change; also `ETag`), `schemaVersion` (currently `1`), `spec.displayName` (unique among org teams; required on create), `spec.description`, `spec.communicationChannels` (Slack `channelId` or MS Teams `conversationId`; purposes such as `ALERTS`), `spec.alertFilters` (read only; write with it returns `400 unsupported_section`), `spec.membership`.
- Membership sources, usable together: **group bindings** (`groupBindings`: a directory group and its role; at most one group per role, all from one provider) and **additional members** (`additionalMembers`: people added by email; each email must match an organization user; provision via SCIM first).
- Roles: `MEMBER` or `ADMIN`. A person in a bound group and also an additional member gets the **higher** role. If they leave the group, the additional-member entry stays.
- **Directory-managed admins**: bind a second group with role `ADMIN`; that group becomes the source of admins and the team's additional admins are removed.
- Replacing: sending `membership` replaces the whole section; omitting keeps it; empty lists remove all bindings or additional members.
- Contradiction with team-group mapping UI rules: see Part C.
- Create without `membership`: token creator joins as admin. With `membership`: declared roster is the entire team.
- Group bindings per team: 2 (one per role). Additional members per team: 500. Communication channels per team: 50.

#### A4.9 Fine-grained access: restricted connections

##### Traversal (FGA on integration connections) (T: traversal-03 §9.4; T: traversal-02 changelog [2]; T: traversal-08-blog-3.md, FGA post)

- Choose which integration connections each user can see and Traversal can use for them in investigations. Restricting limits use to selected users, groups and service accounts (T: traversal-03 §9.4.1).
- Access is set **per connection instance**. To separate part of a system, add it as its own connection with credentials scoped to that data (T: traversal-03 §9.4.1).
- Access types:

| Access type | Who Traversal uses the connection for |
|---|---|
| **Open** | Every user, group and service account in the org (default for new connections) |
| **Restricted** | Only selected users, groups and service accounts |

- A user's access is the combination of restricted connections assigned to them directly and through groups (T: traversal-03 §9.4.1).
- Restrict on add: set **Access type** to **Restricted**; search and select users, service accounts and groups; also select the Workers' or auto-trigger service accounts to keep them working (T: traversal-03 §9.4.2).
- Change later: Integrations page > the integration > connection card > **Access restriction** row > **Manage**; choose **Open** or **Restricted** (a restricted connection needs at least one user, service account or group; to remove the last one make it Open); removed items appear in the dialog; **Restore** adds back before saving; **Save changes** (T: traversal-03 §9.4.3).
- Whose access an investigation uses (T: traversal-03 §9.4.4):

| Where it starts | Whose access applies |
|---|---|
| Traversal web app | Signed-in user |
| `@mention` or DM in Slack or Teams | The person who sent the message |
| Auto-trigger in a Slack or Teams channel | Chat default service account **Traversal Chat**, unless an admin changed the default |
| API or MCP | Owner of the API key: a user, or a service account |
| Worker | The Worker's service account |

- Results post in the channel or chat where the investigation started. Everyone there can read them, including people who cannot use the connection (T: traversal-03 §9.4.4).
- Restricted connection without selecting the Workers and Chat accounts: Workers and auto-triggered investigations **stop using it** (T: traversal-03 §9.4.5).
- Selecting Traversal Chat does not change the access used by an @mention or DM (T: traversal-03 §9.4.5).
- The two default accounts "don't get access through any user or group, and these accounts can't join a group" (T: traversal-03 §9.4.5).
- What people see: integration with restricted connection shows a **lock**; org admins see who can use it on the card; other users see **Restricted**. Investigation running as a user who cannot use a connection: Traversal investigates with the connections they can use and leaves that one out (T: traversal-03 §9.4.6).
- Blog example: shared channels and Workers each run under their own dedicated service account; in a channel without access to payment integrations Traversal can still investigate checkout but cannot query the restricted payment systems (T: traversal-08-blog-3.md, FGA post).
- Blog: the agent acting for a user "operates within the integration access granted to that user" (T: traversal-08-blog-3.md).
- Blog: "Least privilege" applied to people and AI agents; organizations can start with one team and expand (T: traversal-08-blog-3.md).

##### Resolve equivalent controls

- Team overrides: disable an integration for a team, or change individual tool permissions per team (R: resolve-02 §1.5).
- Satellite `integrationScopes` per team (R: resolve-03, Satellite Helm reference).
- Permission ceiling: "Resolve AI's access to a customer's system is bounded by what that user already has" (R: resolve-09-blog-3-news-webinars.md, guardrails video).
- Resolve operates as its own identity in the customer's system; the record ties an approved action to both the agent that proposed it and the approving person (R: resolve-09 guardrails video).
- Resolve approves per-tool with a shared integration credential by default; approver-scoped only for GitHub (A1.7).
- Resolve Slack/Teams read limits: Teams reads only in teams and group chats where installed and only what the asker can see (R: resolve-02 §11.2).
- Resolve Cloud-side: "Teams: Resolve reads a channel or chat only when the asker is a member or asked from it" (R: resolve-02 §11.2); RSC `ChannelMessage.Read.Group` lets Resolve follow an incident channel without a mention (R: resolve-02 §11.3). How these combine: UNCLEAR (Part C).

#### A4.10 Service accounts (Traversal)

##### Concept and differences (T: traversal-03 §9.3.1)

- Organization-owned identity for scripts, pipelines and MCP clients. Requests and investigations belong to the service account even if a different admin created or rotated its keys.
- Use for shared integrations or unattended workflows; use a personal API key when a client should act as the user.

| | Personal API key | Service-account API key |
|---|---|---|
| Identity | The user | The service account |
| Permissions | The user's current role | The service account's current role |
| Management | The key owner | Organization administrators |
| Typical use | Local tools and scripts | Shared MCP clients, CI pipelines, scheduled scripts |

- Service-account keys work with the **Sessions API**, **Knowledge Files API**, and **Traversal MCP** (T: traversal-03 §9.3.1).

##### Roles of a service account (T: traversal-03 §9.3.3)

| Role | Access |
|---|---|
| **Member** | Create investigations; list the account's own API sessions; retrieve sessions in the organization; send follow-ups to sessions the account owns (Sessions API or MCP); manage knowledge files via Knowledge Files API |
| **Admin** | Member access. `GET /v1/sessions` returns **every API session in the organization** instead of only the account's own |

- Accounts created in the web app start as **Member**. To use Admin, "contact Traversal to configure the Admin role"; the web app flow does not show a role choice (T: traversal-03 §9.3.3; §10 C4).
- Per-request check of the account's current role; keys do not inherit the creator's permissions (T: traversal-03 §9.3.3).
- Service accounts are limited to their own org; authenticate with API keys only; cannot sign in to the web app or manage users, roles, accounts or credentials (T: traversal-03 §9.3.3).
- Changelog [32]: Admins can issue and rotate API keys, disable access, and review session activity from the last seven days (T: traversal-02 changelog).

##### Creation (T: traversal-03 §9.3.2)

- Path: Settings → Account management → Service accounts (`app.traversal.com/settings/account-management/service-accounts`). Requires organization **Admin**.
- Steps: (1) **Service accounts** tab > **New service account** > name (e.g. `ci-incident-investigations`, `shared-mcp-client`) > **Continue**; names unique in the org. (2) **Key name** (e.g. `production-ci`) > **Create**; account created with **Member** role; first API key issued. (3) Copy token into the secret manager; shown only once; confirm saved; **Done**.
- Tip: one named key per application or environment.
- Adding a key: open the account > **API keys** under **Where it runs** > **Create API key**.

##### Keys and rotation (T: traversal-03 §9.3.5)

- Auth header `Authorization: Bearer $TRAVERSAL_API_KEY` (same as personal key).
- Example: `POST https://api.traversal.com/v1/sessions` with JSON `input` and `idempotency_key` (T: traversal-03 §9.3.5).
- Key list shows name, prefix, creator, creation date, last use; full token never shown again.
- Create key: name > **Create** > save token. Key names unique among the account's **active** keys.
- All keys for one account act as the same identity; a rotated key continues the account's sessions and follow-ups. A key from a different service account is a different identity with no permission to send follow-ups to another account's sessions.
- Rotate: (1) create a replacement on the same account; (2) update the client and verify; (3) open account > **Revoke** the old key > confirm **Revoke**. Revocation is **permanent**; revoked keys remain under **Revoked API keys**.

##### Disable and delete (T: traversal-03 §9.3.6)

| Action | Effect | Reversible |
|---|---|---|
| Revoke a key | Rejects that key. Other keys keep working | No |
| Disable | Rejects every key of the account. Account and key records remain | Yes (**Enable**; revoked keys stay revoked) |
| Delete | Removes from active list; prevents authentication. Historical sessions and audit records remain | No |

- Disabling does not revoke keys; re-enabling does not restore separately revoked keys. Stop running investigations separately.
- Permanent delete: if active keys exist, the dialog asks to revoke first and offers Disable as an alternative; then type the account name to confirm.

##### Activity review (T: traversal-03 §9.3.7)

- Service accounts list shows name, status, role, **Activity last 7d** (sessions started in 7 days; not an API request count). Search, filter by status, **Export** CSV.
- **Analytics** has an account-type filter: Service accounts, Users, All accounts.
- Service-account investigations count toward organization investigation usage.
- Audit attribution: investigations with a SA key are attributed to the account; key list records the admin who created each key; audit records identify the machine caller without the token.

##### Default and built-in accounts (conflict in sources, T: traversal-03 §9.3.8, §10 C3)

- Source A (integration access): Traversal creates **Traversal Workers** (Workers by default) and **Traversal Chat** (auto-triggered investigations in Slack and Teams channels).
- Source B (service accounts): **Traversal Automation** is provisioned for organization-managed automation; marked **Default**; keeps **Admin** role; **cannot be disabled or deleted**. Worker and automatic-trigger attribution "rolling out by deployment": where enabled, new root Workers and auto-trigger rules use the default account; private-chat Workers use their parent's identity. Creating a custom account or rotating keys does not reassign existing Workers or triggers.
- Neither page mentions the other's account name.

##### Resolve service identities (R: various)

- Datadog: service account with a role that has the scopes listed, then an App Key for it (R: resolve-04, Datadog section).
- Grafana: service account with Viewer role for read; token via `POST /api/serviceaccounts` and `POST /api/serviceaccounts/<id>/tokens` (R: resolve-04, Grafana section).
- Chronosphere: a read-only service account API token (R: resolve-04, Chronosphere section).
- Splunk Observability: Org Access Token with API Token with Roles, scope `read_only`; permissions tab default "Only Admins can read" (R: resolve-04, Splunk section).
- Cribl Search: Cribl.Cloud API Credential created by Owner or Admin; read-only setup with Organization Permissions = User; without a plan that includes Organization Permissions every API Credential has Admin access (R: resolve-04, Cribl section).
- Resolve identity: "Resolve AI operates as its own identity within the customer's system" (R: resolve-09 guardrails video).
- Customers' service-account keys in Resolve: "Service accounts and secure tokens for cloud-to-cloud auth" (R: resolve-06-site-product-2.md, Security section).

#### A4.11 API keys, tokens and MCP keys

##### Traversal key types (T: traversal-02 Area: Authentication; T: traversal-01 §10.3)

| Key type | Acts as | Managed at | Source |
|---|---|---|---|
| Personal | The owning user, with their current role | **Settings → API keys** (`app.traversal.com/settings/api-keys`) | (T: traversal-02, Authentication) |
| Service account | The organization-owned account, with that account's current role, regardless of who created the key | **Settings → Account management → Service accounts** (Admin only) | (T: traversal-02) |
| MCP | The owning user, with their current role. Works only with the MCP server, not the REST API | **Settings → MCP** (`app.traversal.com/settings/mcp`) | (T: traversal-02; T: traversal-01 §10.3) |

- Personal key creation: Settings → API keys > **Create key** > name (examples `ci-pipeline`, `local-dev`) > **Create**; copy into a secret manager; shown once; if lost, create a new key and revoke the old one (T: traversal-02, Authentication).
- MCP key: Settings → MCP > **Set up** > choose client > name the key > **Create**; shown once with config filled in (T: traversal-01 §10.3).
- API key shown in the MCP section: Settings → API keys, shown once (T: traversal-01 §10.3).
- Bearer header `Authorization: Bearer $TRAVERSAL_API_KEY` (T: traversal-02).
- Revocation: personal keys revoked under Settings → API keys; an Org Admin revokes service-account keys from the account's details; revocation is immediate; later requests return `401` (T: traversal-02).
- Rotation: create and deploy a replacement before revoking the old one; keeping the replacement on the same service account preserves session ownership (T: traversal-02).
- Key hygiene (from doc): name keys after the system that uses them; a key per environment or service; rotate regularly and when someone with access leaves; keep keys out of source control (T: traversal-02).
- Role rules: read-only members and Setup-only users cannot create personal API keys or MCP keys; in some organizations only Org admins can create personal API keys (T: traversal-02; T: traversal-03 §9.1.1).
- MCP key works only with MCP server, not the REST API (T: traversal-01 §10.3).
- MCP sign-in alternative: sign in with a Traversal account (OAuth); if sign-in not enabled for org, client gets 403 after sign-in (T: traversal-01 §10.3, §10.6).
- Rotation of MCP: create the replacement on the same account so it can continue existing investigations; follow-ups require the identity that owns the session (T: traversal-01 §10.3).
- Changelog: Personal API keys "authenticate with the Traversal API and the MCP server" (T: traversal-02 changelog [81]); conflicts with the auth page's separate MCP key type (T: traversal-02, contradictions 4).

##### Traversal authentication errors (T: traversal-02, Auth errors; T: traversal-01 §10.6)

| Condition | Response |
|---|---|
| Missing, invalid or revoked token | `401 Unauthorized` |
| Service-account key for a disabled or deleted account | `401` |
| Service-account key on an endpoint that requires a personal key | `401` (no endpoint named) |
| Insufficient role, ownership, permission or endpoint-specific access | `403 Forbidden` |
| MCP after sign-in, sign-in not enabled for org | `403` |
| MCP API key wrong or revoked | `401` |

##### Traversal API rate limits as access controls

- Resolve Teams API: reads 600 per minute per token; writes 120 per minute per token; `429 rate_limited` with `Retry-After` seconds (R: resolve-02 §10.8).
- Traversal `GET /v0/event-logs`: 100 requests per minute (T: traversal-02, Audit area).
- Resolve REST `GET /api/v1/satellites`: 120 requests per minute per token (R: resolve-02 §12.3). See A5.4 for usage caps versus rate limits.

##### Resolve tokens

- Personal token: "User menu > API Tokens" (REST page) or "User menu > Personal API Tokens" (MCP page); conflicting names (R: resolve-02 §12.1, §12.3, §15 item 12).
- Organization token: **Admin > API Tokens** (`agent.resolve.ai/admin/api-tokens`) for shared or service use (R: resolve-02 §12.1, §12.3, §15 item 13).
- REST API: bearer token on all requests; personal token recommended, actions attributed to the user; organization token for shared or organization scripts (R: resolve-02 §12.3).
- REST: triggering investigations requires a **personal** token; organization tokens get `401` because every investigation is attributed to a real user (R: resolve-02 §12.3).
- REST: `GET /api/v1/satellites` requires a token whose creator currently has the admin role (R: resolve-02 §12.3).
- REST rate limit: 120 requests per minute per token; `429` with `Retry-After` (R: resolve-02 §12.3).
- MCP: OAuth for clients that support it (Claude Code, Codex, Devin); API token alternative: personal or organization token as `Authorization: Bearer <token>` (R: resolve-02 §12.1).
- MCP-only setup: `RESOLVE_API_KEY` sent as bearer; generation steps unclear (R: resolve-02 §12.2, §15 item 12).
- Teams API tokens: created by org admin in Admin > API Tokens; acts with creator's current roles; creator not org admin returns `403`; creator deactivated or missing token returns `401`; if creator loses admin or leaves, create a new token and update the pipeline (R: resolve-02 §10.2).
- Teams API preview: enabled per organization; contact `help@resolve.ai`; until enabled every endpoint returns `403 api_disabled` (R: resolve-02 §10.1).
- Teams API best practice: never store credentials in plaintext; keep token in the CI secret store (R: resolve-02 §10.2).
- Audit Logs API token: created at `agent.resolve.ai/admin/api-tokens`; revocable by an admin; role needed not stated (R: resolve-02 §2.2).
- Resolve plugins: "No API key is needed for normal plugin use" (R: resolve-02 §13.1; R: resolve-05).
- Resolve: "Keys and tokens are customer-provided and revocable at any time" (credentials FAQ) (R: resolve-02 §3.2).
- Credential and scope guidance (customer responsibilities): scope API keys to the minimum; read-only for investigation; write only where needed; audit and rotate regularly (R: resolve-02 §3.6).

#### A4.12 Session ownership and follow-ups

- Traversal: follow-ups require ownership of the session (T: traversal-02, Auth; T: traversal-03 §9.3.5).
- Traversal: a follow-up on another person's investigation (or a failed one) runs in **your own copy**; click **Send in new session** (T: traversal-01 §2.1.6).
- Traversal: a different account cannot take over follow-ups of an existing investigation (T: traversal-01 §10.3).
- Resolve: to follow up on a chat or investigation not started from the plugin or MCP, "join it first" (R: resolve-02 §12.1).
- Resolve: chats carry across platforms (start in Slack, continue in Codex) (R: resolve-02 §12.1).

### A5. Usage limits and credit caps as controls

#### A5.1 Traversal usage limits

##### Metering and control types (T: traversal-01 §7.1-7.3)

- Every new investigation is metered in **credits**. Limits cap investigations separately for people, automation and Workers.
- Three kinds of control: **Organization limits** (cap total usage by how an investigation starts); **Member, service account and Worker limits** (cap each one's usage); **Usage alerts** (email admins before a limit is reached).
- Finding the page: profile at the bottom of the left navigation > **Settings → Usage & limits**. Admins see credits used this metering cycle against each limit: **Human-triggered**, **Auto-triggered**, **Worker-triggered**; expand a row to see usage by member, by service account, or by Worker. Other members see only their own usage.
- If **Usage & limits** does not appear, usage limits are not enabled for the organization; contact a representative.
- Changelog [18] describes the page as **Settings → Usage** (T: traversal-02 changelog); the usage-limits page says **Settings → Usage & limits** (see Part C).

Usage type by investigation source (T: traversal-01 §7.3):

| Investigation source | Usage type |
|---|---|
| Traversal web app | Human-triggered |
| `@mention` or DM in Slack or Teams | Human-triggered |
| Alert or escalation | Auto-triggered |
| Scheduled or automated trigger | Auto-triggered |
| Public API or MCP, called with a user's credentials | Human-triggered |
| Public API or MCP, called by a service account | Auto-triggered |
| Investigation started by a Traversal Worker | Worker-triggered |

- Follow-ups to an existing investigation are not new investigations and are **not metered again** (T: traversal-01 §7.3).
- Traversal does not meter its own test traffic, or users the organization excluded from analytics (T: traversal-01 §7.3).
- Credit cost per investigation type: not stated (T: traversal-01 §11.2).

##### Limit types (T: traversal-01 §7.4)

| Limit | Applies to | What it does |
|---|---|---|
| **Human-triggered** | Organization | Limits investigations started by people |
| **Auto-triggered** | Organization | Limits investigations from alerts, schedules, and service-account API or MCP calls |
| **Worker-triggered** | Organization | Limits investigations started by Workers |
| **Per-member** (`Max per member`) | Every member | Default applied to each member separately. One member can have their own limit |
| **Per-service-account** (`Max per service account`) | Every service account | Default applied to each separately. One can have its own |
| **Group** | Every member of a group | One limit per group, applied to each member separately |
| **Per-Worker** | Every Worker in a mode | One limit per Worker mode, applied to each Worker separately, for a day and for a cycle |

- Per-member, per-service-account and per-Worker limits are **not shared pools**; each gets the full applicable limit.

##### Per-member limits (T: traversal-01 §7.5)

- Default for every member. Example from source: set to 50 and each member can use 50 credits independently.
- Counts only investigations with a person behind them: anything started in the web app; an `@mention` or DM to Traversal in Slack or Teams; API or MCP calls made with that member's credentials; investigations started by a private chat Worker that the member owns.
- Does not count auto-triggered or Worker-triggered investigations ("so an alert storm cannot consume a member's limit"). The organization-wide Human-triggered limit still applies on top.
- Set one member's limit: Settings → Usage & limits > member list > **⋮** on the row > **Edit limits** > select **Set custom limit for this user only** > enter limit in credits per cycle > **Save changes**.
- Custom limit can be higher or lower than the default; applies to that member only. Revert: **Edit limits** > **Use default limit**.
- If the row has no **Edit limits** option, custom limits are not on for the organization.
- A limit can be set below current usage. Traversal warns first; the member cannot start new investigations until the limit is raised or the cycle resets.

##### Per-service-account limits (T: traversal-01 §7.6)

- Applies to each service account separately. Counts investigations that run as that account, including API and MCP calls with its key.
- The organization-wide Auto-triggered limit still applies.
- Set from the service account list: **Set custom limit for this service account only**.

##### Group limits and effective limit (T: traversal-01 §7.7)

- A group limit sets the per-member limit for everyone in the group. Each member gets the full amount; not a shared pool.
- Member's effective limit, in order:
  1. A limit set on that member alone. Applies whether higher or lower than group limits.
  2. The **lowest** limit among the member's groups. A group without its own limit uses the org's **default group limit**, if set.
  3. The organization's per-member limit, for a member with neither.
- Example from source: groups at 100 and 20 give 20. A personal limit of 200 then gives 200, as long as Human-triggered usage is available.
- Set a group limit: on Usage & limits, switch the Human-triggered row from **Member** to **Group**; the table shows each group's members, its **Limit per member**, and how many members are near or at the limit. Open a group's menu > **Edit limits** > **Set custom limit for this group's members only** > enter **Cycle limit per member**.

##### Worker limits (T: traversal-01 §7.8, §3.6.4)

- Configured separately for each Worker mode: **Incident Workers**, **Alert Workers**, **Custom Workers**.
- Two periods per mode: **Daily limit** (resets at the start of each day); **Cycle limit** (resets at the start of each month). Resets happen in the time zone configured for the limit.
- A Worker must have usage under **both** limits to start a new investigation.
- A single Worker can have its own limit, set from the **Workers** view. It applies to that Worker only. Clear it to return to the mode's limit.
- Default values are not stated ("leave it on the default for its type").
- A Worker reaching its **daily** limit stops until the daily limit resets, even with cycle usage left (T: traversal-01 §7.11).
- Workers turn down a schedule their usage cannot support and suggest a lower frequency (T: traversal-01 §7.11).

##### Organization ceiling (T: traversal-01 §7.9)

- Set by Traversal based on the contract. Human-triggered, Auto-triggered and Worker-triggered limits **cannot exceed** the ceiling. Per-member and per-service-account limits do not count toward it. Value not stated.

##### Enforcement (T: traversal-01 §7.10-7.11)

- Checked **before** a new investigation starts. Two checks: the organization-wide limit for that investigation type, and the limit for the member, service account or Worker it counts against. Both must have usage available.
- Reaching a limit stops **new** investigations covered by it; the message names the limit and when it resets.
- Still allowed: investigations already running (not stopped mid-run); follow-ups to existing investigations; reading and searching past investigations; work covered by a different limit.
- Example: reaching Auto-triggered does not stop a person if Human-triggered still has usage.
- Workers at a limit: stay in the channel and keep answering from the channel and existing investigations; cannot start a new investigation until the limit resets; warn the channel when approaching a limit; explain when a limit blocks and when it resets; turn down unsupported schedules; pick up a limit increase while running.

##### Usage alerts (T: traversal-01 §7.12)

| Setting | Options |
|---|---|
| **Limit** | Any configured usage limit |
| **Threshold** | A percentage, or a number of credits |
| **Recipients** | Organization admins; admins and the affected member; or selected users |
| **Channel** | Email (the only channel listed) |

- Multiple thresholds per limit allowed (example 50% and 80%). A separate notification fires when the limit is reached.
- Each threshold sends **at most one email per usage window**. Raising the limit so the threshold is no longer met lets it fire again later in the same window. Alerts stay attached when the limit is changed.

##### Changing limits (T: traversal-01 §7.13)

- Changing a limit does **not** reset current usage (500 limit with 400 used; raising to 800 leaves 400 available).
- **0** blocks all new usage covered by the limit. **Unlimited** removes the limit; organization-wide limits that count toward the ceiling cannot be set to Unlimited.

##### Usage-limit FAQ (T: traversal-01 §7.14)

- Who can change limits: organization admins. Ceiling set by Traversal.
- Does reaching a limit stop a running investigation? No.
- Are follow-ups metered? No.
- Can a member exceed the org-wide limit? No; both apply.
- Does a member's limit cover alert or Worker investigations? No, except a private chat Worker, whose investigations count against its owner.
- Auto-triggered vs Worker-triggered: an investigation counts against one, never both.
- If Traversal cannot read limits: the investigation runs; a limit-read problem is never reported as a reached limit; unmetered usage still appears in session history.

##### Traversal usage-limit claims in marketing (T: traversal-07-blog-2.md; T: traversal-09-blog-4.md)

- "Admins can set usage limits across their organization. Engineering teams can adopt broadly; finance gets predictability and visibility." Enterprise Controls list: "role-based access, action policies per Worker and system, human-in-the-loop approval, usage limits, cost control, audit logs with reasoning and evidence."

#### A5.2 Resolve credit caps

##### Location and access (R: resolve-01 §14.1)

- Settings > Organization settings > **Billing**. Tabs: **Usage** and **Credit controls**.
- Billing is for organization administrators; others must ask an admin.

##### Billable actions (R: resolve-01 §14.2)

| Action | Definition |
|---|---|
| Chats | Conversations in the app or Slack |
| Tasks | Task runs, scheduled or on demand. Grouped with Chats unless the contract lists Tasks separately |
| Investigations | Deep root-cause analysis |
| Incidents | Incidents Resolve works |
| Triages | Lightweight impact analysis |

- Investigations and triages follow the alert's mode. Adaptive starts as a triage and meters an investigation only if it escalates.
- How each action is metered and how many credits it costs is defined in the customer's contract (R: resolve-01 §14.2).
- Usage page: credits billed against the contract allowance, broken down by billable action (R: resolve-01 §14.3).
- Limits page: deep budget default **100/day** per page; triage budget for Adaptive (R: resolve-01 §Contradictions B1; limits.md).

##### Credit caps (R: resolve-01 §14.4-14.6)

- A cap is a monthly ceiling on **automated work**. Reaching it pauses automated work until the month ends or the cap is raised.
- By default it never blocks manual work started by a person.
- Not a hard spend stop: usage can pass a cap because manual work is not blocked. It does genuinely pause automation.
- Monthly window: usage resets each calendar month.

Automated items that pause at cap:
- Auto-investigations, including triage and adaptive mode.
- Scheduled task runs.
- Work triggered by external bots.
- API and MCP usage from an organization-scoped token.

Items that keep running unless **Block manual work** is set:
- Chats, investigations, tasks, incidents started by a person.
- Manual **Run now** on tasks.
- API and MCP usage from a personal token or OAuth.
- On-call paging (always continues).
- Anything already running.

**On-call paging always continues.** Resolve still pages a human and hands over the alert; it skips only the analysis it would have run first (R: resolve-01 §14.4).

**Block manual work** option:
- Makes the cap apply to all usage, automated and manual.
- Also pauses: manual chats, investigations, tasks, incidents; manual Run now; personal-token or OAuth API and MCP usage.
- Incidents are always attributed to the organization team. With Block manual work, incidents can be blocked by the org-wide cap or the org team cap, but never by another team's cap.
- Work already running finishes. On-call paging continues. Manual work resumes at month end or when the cap is raised.

Organization and team caps (R: resolve-01 §14.5):
- Two cap kinds, independent: **Organization cap** (one for the whole org; when reached, new automatic work pauses everywhere); **Team caps** (each team uses the org default team cap, a custom amount, or no cap; a team without a custom amount follows the default, and default changes carry over).
- Usage not attributable to a team goes to the **organization team**, which has its own team cap.
- Automatic work runs only while both the org cap and the team cap are under their limits. A team cap pauses only that team's automation.

Notifications (R: resolve-01 §14.6):
- One notification policy covers the org cap and every team cap.
- Warning levels: percentages of a cap, plus a 100% notice when reached.
- Delivered to a Slack channel chosen in the Notifications section. No channel, no notifications.

Tasks and caps (R: resolve-01 §6.6): credit caps pause scheduled task runs when reached; **Run now** continues unless **Block manual work** is set.

Escalation and caps (R: resolve-01 §3.9): "A credit limit has been reached. Resolve escalates immediately, without investigating." Conflicts in wording with billing (on-call continues but skips analysis); the research says they "match in substance" (R: resolve-01 §Contradictions P2). See Part C.

Trial and offer caps (R: resolve-05 site-product-1.md, offer terms): "a monthly usage limit set by Resolve AI. If an organization reaches the limit, Resolve AI may restrict further use for the rest of that month unless both parties agree otherwise in writing." Amount not stated.

Pricing unit: "We price on credits, not tokens"; credits tied to completed work; no credit price or unit definition in the research (R: resolve-07-blog-1.md, AWS Summit NYC recap; R: resolve-05 §10).

#### A5.3 Usage caps versus rate limits

- Resolve: "Rate limits are separate from credit caps" (R: resolve-01, limits section).
- Resolve REST: 120 requests per minute per token (R: resolve-02 §12.3).
- Resolve Teams API: 600 reads and 120 writes per token per minute (R: resolve-02 §10.8).
- Traversal event logs: 100 requests per minute (T: traversal-02).
- Traversal Worker schedule and investigation caps: separate from rate limits; per-Worker daily and cycle limits (A5.1).

#### A5.4 Scheduled and autonomous work as a control surface

- Traversal schedules for Workers: recurring schedules more than once a day expire between 12 hours and 3 days after the first run; daily or less frequent and one-time schedules do not expire; the Worker gives notice during the last few runs; any edit restarts the lifetime (T: traversal-01 §3.6.4).
- Traversal Worker schedules: a Worker can create, list, update and delete **its own** schedules when asked; if a time or timezone is ambiguous it asks (T: traversal-01 §3.6.4).
- Traversal Worker stop halts new proactive work and clears active schedules (T: traversal-01 §3.6.6).
- Resolve Tasks: lifecycle states active, paused, done, canceled; "Only an explicit status change stops a recurring task. A single run finishing does not end the schedule" (R: resolve-01 §6.5).
- Resolve Tasks are scoped to the teams the agent belongs to (R: resolve-01 §6.4).
- Resolve: "Scope Handle-pages filters to alerts worth a deep investigation" to control usage (R: resolve-01, limits section).

### A6. Safety guardrails and human precedence

#### A6.1 Escalate on uncertainty (Resolve Primary On-Call)

Always escalates when (R: resolve-01 §3.9; R: resolve-05 primary-on-call):
- **It is unsure**: material uncertainty about impact, blast radius, or action needed.
- **It cannot support a close with evidence**: every close must cite evidence; an unconfirmed close becomes an escalation.
- **A close fails in the paging tool**: Resolve escalates instead.
- **Criteria changed during the investigation**: Resolve does not close on criteria no longer current.
- **A credit limit has been reached**: Resolve escalates immediately, without investigating (see A5.2 for the wording conflict).

Fallbacks (R: resolve-01 §3.9):
- Resolve does not decide in time: the policy timeout expires and the page moves to the next level. Timeout value: not stated.
- Investigation fails or cannot start: Resolve writes nothing to the page; the timeout moves it on.
- Resolve cannot reach the paging tool to escalate: the timeout still runs.
- Resolve does not override a person (acknowledged, resolved, or reassigned pages are left as they are).

Positioning (R: resolve-01, scope list):
- "Does not replace the escalation policy. The rotation stays on the policy, behind Resolve."
- "Does not close a page when unsure. Material uncertainty about impact or action is an escalation."
- "Does not bypass tool permissions."
- "Does not handle alerts that do not page."

Trust building (R: resolve-01, trust-building section):
- Step 3: leave the filter on **Investigate**; the engineer is still paged as usual; Resolve records **Would close** or **Would escalate** (nothing changes in the paging tool).
- Step 5: keep reviewing decisions over the first days of Closed and Escalated decisions; review each filter the same way before setting it to **Handle pages**.
- Activity line on a Handle-pages filter counts pages handled, closed and escalated in the last 30 days.
- Resolve paging: "every matched page goes to Resolve first."

Decision feedback (R: resolve-01 §3.8): Wrong "Would close" needs a reason a person was needed; for an unneeded "Would escalate", say what made the page safe to close.

#### A6.2 Resolve guardrail model (product claims)

- Deterministic guardrails: hard limits; "the actions that are simply not permitted". Customers adjust these most directly. "A team that does not want the agent auto-executing any action can turn that off." (R: resolve-09-blog-3-news-webinars.md, guardrails video).
- AI-based guardrails: shaped by knowledge and customer artifacts; nondeterministic; "best-effort rather than a hard boundary" (R: resolve-09 guardrails video).
- Guardrails are "the constraints that hold when the agent behaves in a way nobody predicted"; deterministic and "do not scale well"; investment goes to evals and model quality "so that the guardrails rarely have to fire" (R: resolve-09 guardrails video).
- Permission ceiling: "Resolve AI's access to a customer's system is bounded by what that user already has." A user cannot approve an action they lack rights to perform (R: resolve-09 guardrails video).
- Attribution: "Resolve AI operates as its own identity within the customer's system"; the record ties an action to the proposing agent and the approving person (R: resolve-09 guardrails video).
- Explainability: "An investigation or action can be interrogated after the fact to surface what the agent saw and why it decided what it did" (R: resolve-09 guardrails video).
- Position: "safety comes first in the ordering and efficiency follows"; model releases move "the line between efficiency and safety" (R: resolve-09 guardrails video).
- Scope framing: "read by default, write through a reviewed path, spend inside a limit, approve inside a boundary" (R: resolve-08-blog-2.md, GitHub Universe recap).
- Guardrails "the team sets" and "the agent only does what your team allows" (R: resolve-07-blog-1.md, AWS re:Invent 2026 recap: "In ResolveAI, access starts read-only, and the agent only does what your team allows").
- Guardrail scoping in product copy: "alert type and team" (R: resolve-06-site-product-2.md, gaps). Configuration UI, field names and defaults: not in the research.
- "Models propose Actions and code decides whether they run" (R: resolve-07-blog-1.md; R: resolve-05).
- Pre-approved workflows (example: certificate reissue; canary rollback) are examples of what the system may run (R: resolve-08-blog-2.md).
- Future state (vendor statement): "autonomous action within guardrails" (R: resolve-08-blog-2.md).
- Failure handling: "ResolveAI records the outcome and retries only an action that was not applied. If the result is partial or unknown, it asks a person to check the target system rather than risk repeating the change" (R: resolve-05 product__actions).
- Resolve site FAQ: "You define the boundary. Guardrails control what agents can do on their own versus what requires engineer approval." (R: resolve-05 FAQ; R: resolve-06 FAQ).
- Resolve autonomy statement: "Autonomous remediation is described in the labs pages; read-only by default; mitigations need approval unless policy says Always allow" (R: resolve-05, analysis summary).

#### A6.3 Traversal guardrails

- "No layer can override Traversal's security guardrails or its evidence and citation rules" (T: traversal-01 §5.1; customization).
- Recommendations are suggestions. Traversal changes something only where write access was given and organization policies allow (T: traversal-01 §2.1.7, §2.2.5).
- Confidence levels: **High** (strong correlation with consistent evidence across multiple signals), **Medium** (plausible and likely but missing full visibility or traces), **Low** (weak or partial signals; **requires human confirmation**). The docs say confidence "reflects data completeness, not certainty" (T: traversal-01 §2.1.5).
- Incident Worker: "shows evidence behind a proposed action, including when it would make things worse"; example "stops a failover that would have extended the outage"; recovery verified against live signals, not a deployed fix (T: traversal-01 §3.4.1).
- Incident Worker "stays quiet rather than react to chatter"; threads findings; backs conclusions with citations (T: traversal-01 §3.4.2).
- Worker stop control: "Can be stopped at any time (stop proactive mode). Still answers @Traversal questions afterwards" (T: traversal-01 §3.4.5).
- Alert Worker verdicts: **Address Now**, **Address Soon**, **Alert Needs Update**. Verdict does not come from how often the alert fires (T: traversal-01 §3.5.2).
- Alert Worker repeated-fire handling: responds once in full and links duplicates (T: traversal-01 §3.5.5).
- Alert Worker wrong verdict correction: reply `@Traversal` in thread; re-investigates when new context changes the picture (T: traversal-01 §3.5.5).
- Traversal Worker "does not page people or change routing unless write access is given and action policies allow" (T: traversal-01 §3.5.5).
- Investigation time anchor guidance: time of first observed symptoms; too early/late may give vague or low-confidence results (T: traversal-01 §2.4).
- Approved actions run "exactly as proposed" (T: traversal-01 §4.5).
- Blocked actions: "Traversal usually says the organization's policy blocks it" (T: traversal-01 §4.6).
- Custom instructions cannot override guardrails (T: traversal-01 §5.1).
- Read-only members cannot start investigations from Slack or Teams (T: traversal-01 §8.9, §9.7).
- Query guardrails (blog, Traversal): "query duration checks, blocking expensive patterns such as leading wildcards, and a cap on how many indices can be searched at once. No numeric limits are given" (T: traversal-07-blog-2.md).
- Guardrails listed in Traversal blog: hallucinated root cause (demand inspectable reasoning); automation bias; over-suppressed alerts (tune against missed-incident risk); action safety: "High-impact changes need human approval, audit trails, and least-privilege access" (T: traversal-06-blog-1.md).
- Remediation stance: AI drives self-healing for safe, repeatable issues; for novel or higher-risk issues it gives "evidence-backed recommendations for a human to approve" (T: traversal-06-blog-1.md).
- Self-healing scope: "Teams can limit self-healing workflows to fixes they choose. Changes outside that scope follow the team's normal review and approval" (T: traversal-07-blog-2.md).
- Customers start read-only and add remediation later behind approval policies (T: traversal-07-blog-2.md; T: traversal-09-blog-4.md).
- Autonomy levels (vendor framing): (1) read-only insights; (2) advised actions, a human reviews and executes; (3) approval-based action, AI "proposes an action and waits for explicit human approval"; (4) guarded autonomy, predefined actions within boundaries. Traversal: "operates in read-only mode, keeping humans in the decision and action seat" (T: traversal-06-blog-1.md).
- Automation order (vendor): coordination (channels, paging, status drafts) first; investigation (read-only, rate-limited) second; action last, only where cause is proven and the change is reversible; state-dependent remediation including rollback behind a human gate (T: traversal-09-blog-4.md). The gate table is referenced but not in the research.
- Guardrails for regulated use: "a transparent investigation record: hypotheses evaluated, evidence considered, reasoning chain, and final diagnosis that can survive examiner review" (T: traversal-06-blog-1.md, financial services).
- Traversal blog: "Enterprise controls keep your team in charge of what Workers can do" (T: traversal-06-blog-1.md).
- Traversal Worker "Policies define which actions each Worker can take, in which systems, 'with human-in-the-loop approval wherever teams want it'. The platform enforces the policies itself." Every Worker "sandboxed, with fine-grained role-based access controls, isolated credentials, and protections against prompt injection, on durable execution workflows built on Temporal" (T: traversal-09-blog-4.md).
- Traversal Worker: "Read-only where it can be, and it never touches your alerting, paging, or routing on its own" (T: traversal-05-site-product.md, workers page).
- Traversal Worker arrival message: one-click button to remove the Worker (T: traversal-05-site-product.md, Workers page).

#### A6.4 Network and data-path guardrails (pointers)

- Traversal Connector: destinations are set by organization admins; network controls decide which HTTP(S) destinations the Connector can reach including redirect targets; NetworkPolicy cannot match DNS names (T3 §1.1.6, §2.8).
- Traversal Connector: request-level timeout `REQUEST_TIMEOUT` 60s; body caps 32 MB request and response; decoded response 256 MB (T3 §2.5.2).
- Traversal Connector refuses to run unredacted if rules file invalid (T3 §2.11.2).
- Traversal Connector refuses a redaction-covered response that breaks rules (T3 §6.4).
- Resolve Satellite: `domainAllowList` restricts outbound domains for HTTP-based integrations (R: resolve-03, Satellite Helm reference).
- Resolve Athena: 60-second timeout; 100 GB scan limit; 1,000 row result limit; only read SQL (R: resolve-03, Athena section 8.4).
- Resolve Satellite Kubernetes: read-only ClusterRole; no Secrets read; "Read only, no Secrets" (R: resolve-03, Kubernetes/AKS sections).
- Traversal Kubernetes: scoped read-only `kubectl`; "Kubernetes RBAC remains the authoritative boundary for what Traversal can read" (T: traversal-02 changelog).
- Data redaction is a separate control surface documented in the security specification; rules and limits are in T3 §6 and R2 §4.

#### A6.5 Human precedence

- Resolve: "Resolve escalates when unsure, uses write tools only as tool permissions allow, and can be taken off the pager at any time" (R: resolve-01, about-resolve-ai summary).
- Resolve: "Human-on-the-loop": "AI systems that operate continuously within defined policies and guardrails, while humans set objectives, govern boundaries, and step in for exceptions" (R: resolve-05 site-product-1.md, market framing).
- Resolve: "humans on the loop, not in the critical path" (R: resolve-08-blog-2.md, vision post).
- Resolve: "Your call, your approval: every mitigation waits for an engineer. Access is read-only by default, and every action carries an audit trail." (R: resolve-05 site-product-1.md, incidents page).
- Resolve: "Your review, your merge": every fix lands as a PR; team reviews and merges (R: resolve-06 site-product-2.md, issues page).
- Resolve: Escalation decisions are automatic (no approval for close/ack/escalate), but write tools still wait (R: resolve-01 §3.9).
- Traversal: "Investigates, explains, recommends. Changes systems only where write access is given and organization action policies allow" (T: traversal-01 §3.4.5).
- Traversal: "people still decide and act" on remediation (T: traversal-06-blog-1.md).
- Traversal: "Your team reviews the evidence, decides on the fix, and carries it out." (T: traversal-10-blog-5.md).
- Traversal: some decisions "always stay with people" (T: traversal-08-blog-3.md, Actions post).
- Traversal Actions: "Resolution of an incident can be gated on approval in the incident thread" (T: traversal-08-blog-3.md).
- Traversal: "Validate recommendations before acting" (T: traversal-01 §8.11 note on generative AI outputs).

#### A6.6 Read-only defaults

| Product | Default | Exceptions |
|---|---|---|
| Resolve | Read tools run without approval; write tools are gated per tool. Resolve describes access as starting read-only (R: resolve-02 §1.3; R: resolve-07-blog-1.md) | Write tools enabled per integration; Omni integration read-only (R: resolve-07-blog-1.md) |
| Traversal | Read-only by default for all integrations (T: traversal-01 §1.2.1; T3 §1.1.1) | Slack and Microsoft Teams post findings; write tools only on write-scoped connections or write-capable MCP tools; GitHub App requests write permission on Contents and Pull requests at install (T: traversal-04, GitHub) |

#### A6.7 Compliance and security posture (vendor claims)

- Resolve: "ResolveAI is SOC2 Type 2, HIPAA, and GDPR compliant." (vendor claim); Trust Center `https://trust.resolve.ai/` (R: resolve-02 §3.1).
- Resolve: encryption at rest AES-256; in transit TLS 1.2+ (R: resolve-02 §3.5).
- Resolve: "Shared data: No"; customer data siloed; learning signals generalized and stripped of sensitive information (R: resolve-02 §3.3).
- Resolve: sales wording: "SOC 2, GDPR, and HIPAA aligned" (R: resolve-07-blog-1.md, agents post). Checklist items only in an evaluation post (R: resolve-08-blog-2.md).
- Traversal: SOC 2 Type II attested (vendor claim); GDPR "aligned"; HIPAA "Aligned (BAA required for PHI)"; regular third-party penetration testing (vendor claim); Trust Center `https://trust.traversal.com/`; security contact `security@traversal.com` (T3 §8.1).
- Traversal: encryption AES-256 at rest and TLS 1.3 in transit (single-tenant and BYOC) (T3 §1.1.4, §1.3.6).
- Traversal: customer data not used for cross-customer training "unless otherwise agreed"; LLM calls under zero-data-retention agreements (vendor claim) (T3 §8.2).
- Traversal: operator access via SSO with second factor; single-tenant and BYOC audited (T3 §1.1.4, §1.3.5).
- Traversal: BYOC "narrows your trust boundary but does not replace contracts" (T: traversal-07-blog-2.md; vendor framing).
- Traversal: IAM roles in BYOC account: temporary credentials expire after one hour; revocation by deleting roles (T3 §1.3.5).


---

## Part B — Side-by-side comparison table

| # | Feature | Resolve | Traversal | Gap or note |
|---|---|---|---|---|
| B1 | Permission levels for write actions | Blocked / Needs approval / Always allow (R §1.2) | Blocked / Ask first / Always allow (T1 §4.3) | Same three semantics, different labels |
| B2 | Read actions gated? | No. Built-in reads are Always allow by default and can be blocked (R §1.3) | No approval for reads. Read-only by default (T1 §1.2.1) | Equivalent |
| B3 | Scope levels | Organization default, team override, Task override; most specific wins (R §1.4) | One org-wide policy per action (T1 §4.3) | Resolve is finer-grained |
| B4 | Who may change policy | Org admins for org default and team overrides; any admin for Task (R §1.4, §1.6) | Org admins only (T1 §4.2) | Team admins for Resolve: UNCLEAR |
| B5 | Team disable | Yes, per integration per team (R §1.5) | Restricted connections per connection (T1 §9.4) | Different models |
| B6 | Per-team scope for Satellite integrations | `integrationScopes` by team ID (R: Satellite Helm) | Not documented | Resolve only |
| B7 | Default for new write tools | Needs approval (blog and sales copy) (R: resolve-07-blog-1) | Per-action defaults table (T1 §4.4) | Resolve integration docs do not confirm the blanket default |
| B8 | Default for unknown or unrecognized tools | Blocked (R: resolve-07-blog-1) | Not documented | |
| B9 | Approve/reject UI | Approval card in web app, Slack, Teams; Approve / Reject (R §1.8) | Approval card in web app, Slack, Teams; Approve / Dismiss (T1 §4.5) | Dismiss vs Reject |
| B10 | Batch approve | Not documented | Several requests at once (T1 §4.5) | |
| B11 | Who can approve | User with rights to perform the action (R: resolve-09) | Anyone who can run investigations and use the connection, incl. requester; not service accounts (T1 §4.5) | |
| B12 | Approval expiry | `action_expired` event; duration not stated (R §2.3) | 1 hour (T1 §4.5) | |
| B13 | Frozen arguments | Tool and arguments fixed at filing; approval covers one change (R: resolve-07-blog-1) | Runs exactly as proposed (T1 §4.5) | Equivalent |
| B14 | Re-check at approval and before execution | Yes (R §1.8) | Not documented | |
| B15 | Run as approver | GitHub.com only; 8-hour token; no fallback (R §1.10) | Not documented | Resolve only |
| B16 | Action plans and pre-approval | Plans prepared up front; approve-once (status: not yet shipped per blog) (R: resolve-07-blog-1) | Not documented | |
| B17 | Action outcome states | applied, no_op, not_applied, partially_applied, unknown (R §2.3) | Executed, Failed (T1 §4.7) | Resolve is finer |
| B18 | Action history UI | `/admin/actions`, admin only (R §1.12) | Settings → Actions → Activity; 90-day range; CSV export (T1 §4.7) | |
| B19 | Audit log API | `GET /audit_logs/:orgId`; 7-day window; 1000 per page; 30-day retention (R §2.2) | `GET /v0/event-logs`; beta; Admin only; 100 per page; 100 req/min (T: traversal-02) | Different shape and retention |
| B20 | Audit log format | OCSF 1.5.0 classes 6001/6002/6003 for user access; JSON action/tool-permission events (R §2.3, §2.7) | JSON `EventLog` with `data` snapshot or diff (T2) | |
| B21 | Audit retention | 30 days on API; export to SIEM (R §2.7) | Not stated (T2) | |
| B22 | Audit export | Scheduled pull to SIEM (R §2.5) | Action Activity CSV; event logs pull (T1 §4.7; T2) | |
| B23 | Integration access logs | Satellite stdout or OTLP; `audit: true` (R §2.6) | Not documented | |
| B24 | SSO protocol | SAML 2.0 setup pages; SAML and OIDC claimed (R §6, §3.5) | SSO (SAML 2.0, OIDC), Google sign-in, magic link (T3 §7) | |
| B25 | Email-domain routing | SSO per org; app0 callback (R §6.1) | Email domain match to organization (T3 §7.1) | |
| B26 | JIT provisioning | Yes (R §6.1) | Invite-only default; open domain option (T3 §7.2) | Traversal invite-first |
| B27 | Sign-in enforcement | Yes; off by default; review and confirm (R §8) | Not documented; invite-only is the closest | |
| B28 | SCIM 2.0 | Yes; Okta and Entra (R §7) | Okta and Entra push over SCIM (T3 §7.6) | Traversal endpoint details absent |
| B29 | SCIM token | Generated; shown once; Rotate (24h old token) or Revoke (immediate) (R §7.5) | Not documented | |
| B30 | Group-to-team linking | Linked groups replace team members; one group per role; one source per team (R §9) | Groups carry role, restricted connection access and usage limit (T3 §9.2) | Different purposes |
| B31 | Groups with roles | Team-scoped MEMBER/ADMIN; org-level via IdP mapping by Resolve (R §9, §6.2) | Groups carry Mapped role (T3 §9.2) | |
| B32 | Org roles | Member, Admin (R §6.2) | Org admin, Org member, Read-only member, Setup-only (T3 §9.1) | Traversal has more roles |
| B33 | Role of the reader | Member can view and start investigations (R §6.2) | Read-only member can open investigations from links only (T3 §9.1.1) | |
| B34 | Fine-grained access | Team overrides; permission ceiling; per-team Satellite scope (R §1.5, §9) | Restricted connections per user, group, service account (T3 §9.4) | Traversal is per connection |
| B35 | Service accounts | Not a first-class concept in the Resolve docs; service-level credentials for integrations (R §13 Datadog, Grafana) | Org-owned identity; Member or Admin; keys; 7-day activity (T3 §9.3) | Traversal only |
| B36 | Personal API tokens | User menu > API Tokens (R §12.3) | Settings → API keys (T2) | |
| B37 | Org/shared API tokens | Admin > API Tokens (R §12.3) | Service account keys (T2) | |
| B38 | MCP auth | OAuth; API token alternative (R §12.1) | OAuth sign-in; MCP key; API key; service account key (T1 §10.3) | |
| B39 | Token rules | Investigation trigger needs personal token (R §12.3) | Sessions require Member role; key types differ (T2) | |
| B40 | Usage caps | Monthly org cap, team caps, Block manual work, notifications (R: resolve-01 §14) | Credits; human, auto, Worker limits; per member, SA, group, Worker; email alerts (T1 §7) | Traversal richer per person |
| B41 | Usage unit | Credits by billable action in contract (R: resolve-01 §14.2) | Credits per investigation (T1 §7.1) | Credit price not stated in either |
| B42 | Rate limits | REST 120/min; Teams API 600 reads / 120 writes per min (R §12.3, §10.8) | Event logs 100/min; Teams limits not stated (T2) | |
| B43 | Escalation-on-uncertainty | Always escalates when unsure, lacks evidence, close fails, criteria changed, cap reached (R: resolve-01 §3.9) | Low-confidence results require human confirmation (T1 §2.1.5) | Resolve auto-escalation is a formal mechanism; Traversal is a display convention |
| B44 | Guardrail types | Deterministic plus AI-based; permission ceiling; attribution (R: resolve-09) | Policy per action; guardrails cannot be overridden by customization (T1 §5.1) | |
| B45 | Read-only default | Read tools not gated; write tools gated (R §1.3) | Read-only by default for all integrations (T1 §1.2.1) | Same stated posture |
| B46 | Human precedence | Escalation decisions automatic; writes need approval (R: resolve-01 §3.9) | Recommendations not actions; approvals per action (T1 §2.1.7, §4.5) | |
| B47 | Certification claims | SOC 2 Type 2, HIPAA, GDPR (vendor claim) (R §3.1) | SOC 2 Type II, GDPR aligned, HIPAA aligned with BAA (vendor claim) (T3 §8.1) | |

---

## Part C — Contradictions and unknowns

### C1. Contradictions between sources

| ID | Topic | Version A | Version B | Sources |
|---|---|---|---|---|
| GOV-C01 | Manual members on a linked team | Team-group mapping: while linked you cannot add or remove members by hand; linking removes people added by hand (R §9.6, §9.4) | Teams API: `groupBindings` and `additionalMembers` can be used together; an additional member stays when they leave a bound group (R §10.5) | R §15.1 |
| GOV-C02 | Admin keeps own access when linking | Team-group mapping: a team admin cannot link a group that removes their own Admin role (R §9.4) | Teams API: no such check mentioned (R §10) | R §15.2 |
| GOV-C03 | Group source list | Team-group mapping: SCIM, PagerDuty, Grafana IRM, Rootly (R §9.1) | Teams API: adds Datadog and incident.io (R §10.4 provider filter) | R §15.3 |
| GOV-C04 | SSO protocol | Security FAQ: "SAML and OIDC-based SSO" (R §3.5); pricing page names SAML and OIDC (R: resolve-05, pricing and SSO notes) | All SSO setup pages are SAML 2.0; no OIDC setup (R §6) | R §15.4 |
| GOV-C05 | Integration Access Logs in the API | Audit page intro lists three kinds as one stream (R §2.1) | FAQ 2: Satellite only (R §2.7) | R §15.5 |
| GOV-C06 | Built-in redaction covers secrets | Security FAQ: "PII, secrets, tokens" (R §3.3) | Built-in redaction: ten PII-type patterns; no secret or token pattern (R §4.3) | R §15.6 |
| GOV-C07 | Email claim for Entra SSO vs SCIM | Azure SSO page: email may be `user.userprincipalname` or `user.mail` (R §6.4) | Entra SCIM: `userName` must be `mail`; UPN default is wrong (R §7.6) | R §15.11 |
| GOV-C08 | Personal token location | REST page: User menu > API Tokens (R §12.3) | MCP page: User menu > Personal API Tokens (R §12.1) | R §15.12 |
| GOV-C09 | MCP API key generation | Migration page: `RESOLVE_API_KEY` from the plugin page (R §12.2) | Plugin page: OAuth only, no API key steps; "No API key is needed" (R §13.1) | R §15.12 |
| GOV-C10 | Who may trigger investigations with an organization token | REST: organization tokens get 401 on trigger (R §12.3) | MCP: organization token for "shared/service use" (R §12.1); behaviour for `start_investigation` not stated | R §15.14 |
| GOV-C11 | Who is "admin" for tool overrides | Tool permissions: only admins change org defaults and team overrides (R §1.4) | Team-group mapping: team admins can link groups; unclear whether team admins may change tool permissions (R §9.4) | R §15.15 |
| GOV-C12 | Task override wording | "for your Task" non-admins may only tighten (R §1.6) | "Admins can set any permission on a Task" (R §1.6) | R §15.16 (consistent if "your" means non-admin; not stated) |
| GOV-C13 | JIT vs sign-in enforcement | SSO page: users provisioned automatically on first login (R §6.1) | Enforcement ends JIT for people outside directory (R §8) | R §15.17; not contradictory once enforcement is on |
| GOV-C14 | Audit log `limit` type | Parameter table: string (R §2.2) | Text: integer range 1 to 1000 (R §2.2) | R §15.24 |
| GOV-C15 | OCSF timestamp field | Sample Authorization event uses `event_time` (R §2.7) | Authentication sample and envelope use `time` (R §2.7) | R §15.23 |
| GOV-C16 | Action History vs audit retention | Audit API retains 30 days (R §2.7) | Action History retention not stated (R §16) | R §15.27 |
| GOV-C17 | Teams asker visibility vs incident channel follow | Resolve reads a channel only when the asker is a member or asked from it (R §11.2) | RSC `ChannelMessage.Read.Group` lets Resolve follow an incident channel without a mention (R §11.3) | R §15.28 |
| GOV-C18 | New-tool default approval | Sales and blog: new tools start at Needs approval (R: resolve-05 site, resolve-07 blog) | Integration docs: read tools Always allow; write-tool default not stated (R §1.3) | Not in R §15; flagged here |
| GOV-C19 | Permission level names | Blog "org, team, individual" (R: resolve-07 agents post) | Blog and docs: Organization, Team, Task (R §1.4, resolve-07 building-agents post) | Likely the same levels |
| GOV-C20 | Read-only vs write | Resolve "access starts read-only" and Omni integration read-only (R: resolve-07) | Actions write through integrations and approval cards (R: resolve-07 Actions post); Traversal "Read-only access, always" alongside self-healing "supported remediation actions" (T: traversal-05; T: traversal-07) | Both products |
| GOV-C21 | Resolve Actions launch date | "Governed actions" listed as shipped May 21, 2026 (R: resolve-07 agents post); July 2, 2026 describes approvals (R: resolve-07 delegate post); Dec 2026 approval primitives (R: resolve-07 building-agents post) | Launch date not authoritative | Date only |
| GOV-C22 | Resolve plans status | Plans described as prepared, approved and run as a unit (R: resolve-07) | Same post: "Approve-once plans ... not yet shipped" (R: resolve-07) | Ambiguous whether multi-step plans ship |
| GOV-C23 | Resolve credit cap on on-call | Safety page: escalates immediately without investigating when cap reached (R: resolve-01 §3.9) | Billing: on-call paging always continues; only analysis skipped (R: resolve-01 §14.4). Research says these "match in substance" (R: resolve-01 contradictions P2) | Wording only |
| GOV-C24 | Resolve pricing unit | "We price on credits, not tokens" (R: resolve-07 AWS Summit) | Omni trial offers "Resolve tokens" and "Resolve Pro tokens" (R: resolve-05, offers page; resolve-07 Omni) | Unit naming |
| GOV-C25 | Resolve compliance strength | Security FAQ: "SOC2 Type 2, HIPAA, and GDPR compliant" (R §3.1) | Blog: "SOC 2, GDPR, and HIPAA aligned" (R: resolve-07) | Claim strength differs |
| GOV-C26 | Traversal action policy labels | Actions page: Blocked / Ask first / Always allow (T1 §4.3) | Launch blog: Automatic / Approval required / Blocked (T: traversal-08 Actions post) | Same semantics; different labels |
| GOV-C27 | Traversal Knowledge Bank access | Roles matrix: "View and manage Knowledge Bank" is Org admin only (T3 §9.1.1) | Knowledge Bank page: Org member or higher can browse, add and edit team content; Admin not required (T1 §6.7); changelog: "Every member, not only admins" (T2) | T1, T2, T3 |
| GOV-C28 | Service-account Knowledge Files access | Roles table: Knowledge Bank admin-only (T3 §9.1.1) | Service-accounts page: Member can manage knowledge files via the Knowledge Files API (T3 §9.3.3) | T3 §10 C15 |
| GOV-C29 | Service-account roles | Roles page: service accounts hold Org admin or Org member (T3 §9.1.1) | Service-accounts page: roles are Admin or Member; created as Member (T3 §9.3.3) | T3 §10 C2 |
| GOV-C30 | Default Traversal service accounts | Integration access: **Traversal Workers** and **Traversal Chat** (T3 §9.4.5) | Service accounts: **Traversal Automation** default, Admin, cannot be disabled or deleted (T3 §9.3.8) | T3 §10 C3 |
| GOV-C31 | Admin role for org-wide session listing | Service-accounts: Admin needed for `GET /v1/sessions` across org; "contact Traversal to configure the Admin role" (T3 §9.3.3) | Web app flow offers only Member creation (T3 §10 C4) | T3 §10 C4 |
| GOV-C32 | Navigation to user management | Authentication page: Settings → User Management (T3 §7.3) | Roles page: Settings → Account management (T3 §9.1) | T3 §10 C1 |
| GOV-C33 | Sign-in methods | Deployment pages: SSO only (T3 §1.1.4, §1.3.5) | Authentication page: SSO, Google sign-in, email magic links, admin choice (T3 §7.1) | T3 §10 C8 |
| GOV-C34 | Sign-in role examples | Authentication page: Org admin, Org member, Setup-only (T3 §7.5) | Roles page: four roles adding Read-only member (T3 §9.1) | T3 §10 C9 |
| GOV-C35 | Redirect URI host | Auth page: every IdP uses `https://dev-ppocc0m78uclwopp.us.auth0.com/login/callback` (dev tenant) (T3 §7.4) | Production callback host not given anywhere (T3 §10 C10) | T3 §10 C10 |
| GOV-C36 | BYOC web app and auth | BYOC page: web app and auth handled outside BYOC (T3 §1.1.5) | PrivateLink page exposes an `app` endpoint for the deployment (T3 §4.1; §10 C7) | T3 §10 C7 |
| GOV-C37 | Slack trigger management | Slack page: only org admins can register, view or delete triggers (T1 §8.3) | Teams page does not say so (T1 §9.3) | T1 §11.1 C7 |
| GOV-C38 | Auto-deploy scope | Auto-deploy covers public channels only (T1 §3.7.6) | Teams channel-join triggers deploy a Worker in any team where Traversal is installed (T1 §9.3) | T1 §11.1 C8 |
| GOV-C39 | Channel instructions vs Worker timing | Channel instructions apply to every investigation in a Slack channel (T1 §5.1) | Worker instructions are the only layer that shapes when a Worker acts (T1 §5.1, §5.3) | T1 §11.1 C11 |
| GOV-C40 | Teams memory and feedback | Slack output includes feedback and memory proposal card (T1 §8.6) | Teams output list omits both (T1 §9.5) | T1 §11.1 C9 |
| GOV-C41 | Usage limits page path | Changelog [18]: **Settings → Usage** (T2) | Usage-limits page: **Settings → Usage & limits** (T1 §7.2) | Path |
| GOV-C42 | Read-only member access | Read-only member "cannot run investigations ... via API or MCP" (T2 changelog [4]) | Roles matrix consistent (T3 §9.1.1) | Consistent; listed for completeness |
| GOV-C43 | Service-account key scope | Changelog: service-account keys support the Sessions API and Traversal MCP (T2) | Auth page: service accounts serve Sessions and Knowledge Files APIs (T2 contradiction 3) | T2 contradictions 3 |
| GOV-C44 | Personal keys and MCP | Changelog: personal API keys authenticate with the API and the MCP server (T2) | Auth page: MCP is its own key type with its own location (T2; T1 §10.3) | T2 contradictions 4 |
| GOV-C45 | Read-only vs GitHub App write | GitHub App read-only by default for Traversal (T4) | GitHub App (Recommended) requests write on Contents and Pull requests at install even when PR opening is off (T4 GitHub) | T4 contradiction |
| GOV-C46 | GitHub merge | GitHub section: Traversal "doesn't merge pull requests" (T4) | Write access section: Read and write lets Traversal merge PRs (T4) | T4 contradiction |
| GOV-C47 | Read-only AWS policy | CloudWatch: read-only (T4) | AWS Account: "predominantly investigative, but it is not exclusively read-only" (T4) | T4 contradiction |
| GOV-C48 | Read-only claim vs self-healing | "Read-only access, always" (T: traversal-05 security) | Self-healing "supported remediation actions" and PR opening (T: traversal-05; T: traversal-06) | Product copy |
| GOV-C49 | RBAC and FGA status | Blog-8 post dated Nov 25, 2026: FGA and RBAC launch (T: traversal-08) | Blog-7 says RBAC and FGA are the "next" step with no date; changelog [2] shows FGA on connections on Dec 8, 2026 (T: traversal-07; T2) | Status and date |
| GOV-C50 | Knowledge Bank approval | Blog-8 original post: enterprise governance (permissions, approval workflows) is future (T: traversal-08) | Knowledge Bank 2.0: Traversal-proposed knowledge is already human-approved (T: traversal-08) | Whether current approval equals future governance is unstated |
| GOV-C51 | Usage cap visibility | Traversal limits: Settings → Usage & limits, Edit limits only if custom limits are on (T: T1 §7.5) | Changelog: managed under Settings → Usage (T2) | Path |
| GOV-C52 | Worker stop rights | Anyone in the channel can stop (T1 §3.6.6) | Restart and Edit Worker need Org member or higher (T1 §3.6.6) | Consistent; listed for clarity |
| GOV-C53 | Traversal Chat account and Slack channel default | Auto-trigger in Slack uses Traversal Chat unless admin changed the default (T3 §9.4.4) | Default accounts section: Traversal Automation attribution "rolling out by deployment" (T3 §9.3.8) | T3 §10 C3 |

### C2. Unknowns (not answered by the research)

Resolve:
- Action History retention period and export or filter options beyond "lists every action" (R §16).
- Approval expiry duration for Resolve approval requests (R §2.3 shows `action_expired` only).
- Default permission for each built-in write tool (only the example of alert threshold changes is given) (R §1.3).
- Default permission for AWS, GitHub, Temporal and LaunchDarkly actions (R: resolve-05, gaps list).
- Whether team admins can change tool permissions for their team (R §15.15).
- Full list of Resolve roles beyond Member and Admin; approver roles; RBAC roles (R: resolve-05 gaps; R: §16 SSO roles).
- Role needed to create an Audit Logs API token (R §2.2, §16).
- Whether a Resolve organization token can start `ask` or `start_investigation` over MCP (R §15.14).
- SSO session length, MFA, logout behaviour, IdP-initiated sign-in for Azure and Google, and OIDC setup (R §16 SSO).
- Sign-in enforcement: who counts as active; per-domain setting besides SCIM domains (R §16).
- Entra SCIM unique identifier field (R §16).
- PATCH behaviour on Groups via SCIM (R §16).
- Escalation policy fallback timeout value (R: resolve-01, gaps list).
- Resolve credit price, unit definition, contract allowance, per-cycle cap values, deep budget values beyond "default 100/day" (R: resolve-01 §16; resolve-05 gaps).
- Whether approve-once and multi-step plans are shipped (R: resolve-07 status list).
- Resolve audit User Access Logs activity-type catalogue (R §2.2, §16).
- Resolve audit: SIEM export format beyond JSON; webhook or streaming options (R §2.5).
- Resolve Integration Access Logs retention; current Satellite version (R §16).
- Resolve guardrail configuration UI, field names and defaults (R: resolve-06 gaps).
- Resolve Team Knowledge approval flow for proposed runbooks (R: resolve-01 §6.5).
- Resolve Teams approver flow beyond approve/reject; approver identity matching in Teams (R: resolve-02 §11.2).

Traversal:
- Invite code validity period (T3 §11.3).
- Session and access-token lifetimes (T3 §7.8, §11.3).
- SCIM endpoints, mapping, deprovisioning, plan requirements (T3 §7.6, §11.3).
- Whether Google sign-in and magic links are offered on single-tenant and BYOC (T3 §11.3).
- Production OIDC callback host (T3 §10 C10).
- Default values for per-member, per-service-account, group and Worker limits; organization ceiling value; credit cost per investigation (T1 §11.2).
- Whether channel instructions affect Worker timing (T1 §5.5; §11.2).
- Whether Teams trigger management is admin-only (T1 §9.3, §11.2).
- Whether Teams supports feedback and memory proposal cards (T1 §9.5).
- Whether Custom Workers are in beta (T1 §3.2).
- Gate table for remediation (T: traversal-09-blog-4.md; table not in research).
- Audit event types for action policy changes, usage-limit changes and role changes beyond `users.role_granted` (T2 EventLogType enum).
- Event log retention and export format (T2).
- Event-log `type` enum completeness (T2: "new values may be added").
- Exact role names beyond the four documented (T: traversal-08 FGA post "Read-only Member" is the only named new role).
- Admin role configuration path for service accounts (T3 §9.3.3, §10 C4).
- Whether Traversal Admin-keyed `GET /v1/sessions` is the only Admin-only endpoint besides event logs (T3 §11.4).
- Action approval expiry for Worker-proposed actions (T1 §4.5 states one hour generally).
- Slack and Teams app bot-scope list counts (T1 §11.5 says 23 scope tokens in 13 rows; the OAuth table lists more tokens) (T1 §8.10).
- Who can approve in Slack when the chat account match fails beyond the web-app fallback (T1 §4.5).
- How the Traversal post-mortem "consensus" is detected (T1 §11.2) - not governance; listed for completeness.


---

## Part D — Functional requirements

Requirements are numbered `REQ-GOV-NNN`, one line each. Tags: `[R]` = Resolve has it, `[T]` = Traversal has it, `[R,T]` = both. Where a requirement describes a behaviour only one product documents, the tag names that product. Items marked "(planned)" are described in a source as not yet shipped.

### D1. Tool and action permissions

- REQ-GOV-001: The system shall classify every integration tool as either a read tool or a write tool. [R,T]
- REQ-GOV-002: A read tool shall never wait for an approval. [R,T]
- REQ-GOV-003: Each write tool shall have one of three permission values: Blocked, Needs approval, Always allow. [R]
- REQ-GOV-004: Each action in Traversal shall have one of three policy values: Blocked, Ask first, Always allow. [T]
- REQ-GOV-005: A Blocked tool shall not be requested, shall not appear to the agent, and shall produce no action events. [R]
- REQ-GOV-006: A newly added write tool shall start at Needs approval. [R]
- REQ-GOV-007: A tool the system does not recognize shall start Blocked. [R]
- REQ-GOV-008: An MCP tool shall be treated as a write tool unless the system can confirm that it only reads. [R]
- REQ-GOV-009: The system shall re-classify an MCP tool when its name, description or input parameters change. [R]
- REQ-GOV-010: The system shall classify an MCP tool using `readOnlyHint` and `destructiveHint` according to the table in A1.5. [R]
- REQ-GOV-011: The system shall store an organization-wide default permission for each integration tool. [R]
- REQ-GOV-012: The system shall store a per-team permission override for each integration tool. [R]
- REQ-GOV-013: A team permission override shall apply only to that team's alert investigations, chats and Tasks. [R]
- REQ-GOV-014: The system shall store a per-Task permission override. [R]
- REQ-GOV-015: The effective permission for a tool shall be the Task override if set, else the team override if set, else the organization default. [R]
- REQ-GOV-016: A non-admin shall be able to make a Task override more restrictive only, never more permissive. [R]
- REQ-GOV-017: An admin shall be able to set any permission on a Task. [R]
- REQ-GOV-018: Disabling an integration for a team shall remove every tool of that integration from that team. [R]
- REQ-GOV-019: The admin page shall grey out permission values that a tool cannot take and show the reason on hover. [R]
- REQ-GOV-020: Built-in read tools shall default to Always allow, and an admin shall be able to block any one of them. [R]
- REQ-GOV-021: Some chat-integration capabilities shall be fixed and not configurable: reading the thread where the agent was mentioned, and sending or editing the agent's own messages. [R]
- REQ-GOV-022: Setting a Traversal action to Always allow shall require an explicit confirmation because the policy applies to the whole organization. [T]
- REQ-GOV-023: A Traversal action policy shall apply wherever the investigation started, including investigations started by Workers. [T]
- REQ-GOV-024: The Traversal "Merge a PR" action shall offer only Blocked and Ask first, never Always allow. [T]
- REQ-GOV-025: The Traversal default policy for each listed action shall match the table in A1.4 (19 rows in the source table; for example, Silence or snooze an alert defaults to Always allow). [T]
- REQ-GOV-026: When a Worker or service account requests a PagerDuty action, the system shall require approval even if the action policy is Always allow. [T]
- REQ-GOV-027: Opening a pull request or merge request shall be disabled at organization level until an admin enables it, and shall require write access on the code connection. [T]
- REQ-GOV-028: Each integration with write capability shall have an access level of Read only or Read and write, and write tools shall not run while the level is Read only. [T]
- REQ-GOV-029: The AWS write and destructive command classes shall each take Blocked, Needs approval or Always allow, and a connection without tool permissions shall run no write commands. [R]
- REQ-GOV-030: An AWS command shall run only when both the write role's IAM policy and the connection's tool permission allow it. [R]
- REQ-GOV-031: The Git connection shall block all write tools when `disableWrites` is true, and shall block listed Git subcommands. [R]
- REQ-GOV-032: A Git write shall run only when the token holds the write scopes and `disableWrites` is not true. [R]
- REQ-GOV-033: Resolve shall keep a workflow blocklist of workflows the agent may not run, and changes to it shall be audited. [R]
- REQ-GOV-034: A Resolve Action (for example `escalate_oncall`) shall have its own permission value. [R]
- REQ-GOV-035: A Resolve Satellite integration shall support a per-team enabled flag that the UI locks once configured. [R]
- REQ-GOV-036: LaunchDarkly write tools shall never take Always allow; each action shall need approval. [R]
- REQ-GOV-037: The MCP server settings shall let an admin list blocked tools by name for each MCP integration. [T]
- REQ-GOV-038: The Traversal Kubernetes integration shall use read-only access and shall not request secrets, `pods/exec`, port forwarding, write verbs, wildcards or impersonation. [T]

### D2. Approval workflow

- REQ-GOV-039: Every action that needs approval shall create a pending request that carries the exact change and the reason before anything runs. [R,T]
- REQ-GOV-040: The approval card shall show the action, the reason, the target and the details the tool will receive. [R,T]
- REQ-GOV-041: The tool name and arguments of a filed action shall be fixed at filing, and the run shall use only those arguments. [R,T]
- REQ-GOV-042: One approval shall cover exactly one action. [R]
- REQ-GOV-043: On approval, the system shall re-check the tool permission. [R]
- REQ-GOV-044: Immediately before running an approved action, the system shall re-check the tool permission. [R]
- REQ-GOV-045: The system shall let a person approve or reject a pending action in the web app, in Slack and in Microsoft Teams. [R,T]
- REQ-GOV-046: The system shall let a person approve or dismiss several pending Traversal requests at once. [T]
- REQ-GOV-047: A Traversal approval from Slack or Teams shall run only after the system confirms the chat account belongs to the approving user; otherwise it shall send a link to approve in the web app. [T]
- REQ-GOV-048: A pending Traversal approval shall expire one hour after it is requested. [T]
- REQ-GOV-049: An expired action shall not run, and the system shall record it as expired. [R,T]
- REQ-GOV-050: A rejected action shall run nothing and shall be recorded as rejected. [R]
- REQ-GOV-051: A failed approval attempt by a person who lacks rights shall be recorded as denied and the request shall stay pending. [R]
- REQ-GOV-052: Only a person who can run investigations and can use the connection the action needs may approve a Traversal action. [T]
- REQ-GOV-053: Service accounts shall never approve an action. [T]
- REQ-GOV-054: The approver shall need the rights that the action itself requires. [R]
- REQ-GOV-055: The system shall let an action run as the approver's own GitHub account when the tool is set to run as approver. [R]
- REQ-GOV-056: The run-as-approver GitHub token shall be stored encrypted for at most 8 hours and shall not be refreshed. [R]
- REQ-GOV-057: If the approver has not connected GitHub, the action shall not run and the system shall not fall back to shared credentials. [R]
- REQ-GOV-058: If GitHub refuses the approver, nothing shall change and the request shall be recorded as denied. [R]
- REQ-GOV-059: An action set to Always allow shall always use shared credentials. [R]
- REQ-GOV-060: Run-as-approver shall be available only for GitHub on github.com. [R]
- REQ-GOV-061: Write credentials shall be stored encrypted and used only by the execution engine after approval; they shall never be passed to the agent. [R]
- REQ-GOV-062: After an approved action finishes, the system shall record one outcome value of applied, no_op, not_applied, partially_applied or unknown. [R]
- REQ-GOV-063: The system shall retry an action only when its previous outcome was not applied. [R]
- REQ-GOV-064: After a partial or unknown outcome, the system shall ask a person to check the target system and shall not repeat the change. [R]
- REQ-GOV-065: A Traversal Worker proposing an action shall tag the requester and post the request in the same thread. [T]
- REQ-GOV-066: A multi-step plan shall run only after every access grant it needs exists, and each step shall run under the identity approved for it. (planned per R-blog status list) [R]
- REQ-GOV-067: An owner shall be able to pre-approve a repeatable plan with conditions so that matching incidents run it, with each run recorded against the original approval. (planned) [R]
- REQ-GOV-068: Escalation decisions (close, acknowledge, escalate) for a paging alert shall run without approval. [R]
- REQ-GOV-069: A decision-criteria revision shall take effect only when someone edits the criteria or approves a Slack criteria proposal; feedback alone shall not change criteria. [R]
- REQ-GOV-070: A Traversal memory proposed during an investigation shall not take effect until a person approves it. [T]
- REQ-GOV-071: Traversal-proposed knowledge shall require human approval before it takes effect. [T]
- REQ-GOV-072: Approved alert silences shall be revocable at any time and removed from the monitoring platform immediately. [R]
- REQ-GOV-073: Deleting a Teams message through the agent shall require a person's approval. [R]
- REQ-GOV-074: The Traversal approval request shall name the person who approved it in the Activity record. [T]
- REQ-GOV-075: An approved Resolve action shall record the approver and the proposing agent together. [R]
- REQ-GOV-076: Each action shall record the reason, the source chat, alert or issue that started it, and the expected outcome that Resolve gave for it. [R]

### D3. Action history and audit

- REQ-GOV-077: The system shall record each action request, approval, rejection, expiry, execution start, execution result and failure as an event. [R]
- REQ-GOV-078: Each action event shall carry `action_id`, tool, integration identity, permission at request time, source kind and id, team, Task, credential used and outcome. [R]
- REQ-GOV-079: Action History shall be visible to admins only. [R]
- REQ-GOV-080: Action History shall be searchable by Proposal ID, and Proposal ID shall equal `action_id`. [R]
- REQ-GOV-081: The Traversal activity view shall show the columns Time, Integration, Action, Investigation, Requested by and Status. [T]
- REQ-GOV-082: The Traversal activity view shall group actions proposed together under one expandable row. [T]
- REQ-GOV-083: The Traversal activity view shall filter by Status and Requested by, search, and span a date range of up to 90 days. [T]
- REQ-GOV-084: The Traversal activity view shall export its rows as CSV. [T]
- REQ-GOV-085: The system shall record each save of tool permissions as an event listing the scope, tool, from-value and to-value, the actor and the time. [R]
- REQ-GOV-086: A tool-permission event shall list the first 200 changed tools and set `changes_truncated` when a save changed more than 200 tools. [R]
- REQ-GOV-087: The system shall record each change to a Resolve Action setting and to the workflow blocklist as an event. [R]
- REQ-GOV-088: A Resolve tool-permission event shall set `other_settings_changed` when the same save changed a setting that the event does not list. [R]
- REQ-GOV-089: The audit log shall record user authentication, logout, authorization, role and group changes, API requests and team configuration changes. [R]
- REQ-GOV-090: The Resolve audit API shall accept `start`, `end`, `limit` (1 to 1000), `category`, `activity_type`, `action_id` and `team_id`, combined with AND. [R]
- REQ-GOV-091: With neither `start` nor `end`, the Resolve audit API shall return the last 24 hours. [R]
- REQ-GOV-092: The Resolve audit API shall reject a time range longer than 7 days with HTTP 400. [R]
- REQ-GOV-093: The Resolve audit API shall paginate newest to oldest and continue while the response contains `end_before`, using that value as the next `end`. [R]
- REQ-GOV-094: Audit consumers shall de-duplicate records by `event_id`. [R]
- REQ-GOV-095: Resolve audit records shall be kept 30 days on the API, and longer retention shall rely on export. [R]
- REQ-GOV-096: Resolve audit records for authentication and API activity shall use the OCSF 1.5.0 classes 6001, 6002 and 6003. [R]
- REQ-GOV-097: Audit records shall not include what was sent to the tool, what the tool returned, or the reason for the action. [R]
- REQ-GOV-098: Audit and access records shall never include authentication secrets or tokens from request headers. [R]
- REQ-GOV-099: In API-activity records, sensitive header values (for example `authorization`, `set-cookie`) shall be replaced with the literal `REDACTED`. [R]
- REQ-GOV-100: Satellite integration access logs shall be structured JSON with `audit: true`, sent to stdout or stderr, or to an OTLP receiver, and shall not be stored by Resolve. [R]
- REQ-GOV-101: OTLP export of Satellite logs shall require both a logging flag and a receiver URL, and shall be disabled when either is missing. [R]
- REQ-GOV-102: The Traversal event log endpoint shall be available to Admins only and shall allow 100 requests per minute. [T]
- REQ-GOV-103: The Traversal event log shall return records newest first, with optional `type`, `start_time`, `end_time`, `page` and `limit` (maximum 100). [T]
- REQ-GOV-104: A Traversal update event shall record a map of changed fields with old and new values, and a lifecycle event shall record a snapshot of the resource. [T]
- REQ-GOV-105: Traversal audit records for service-account activity shall identify the account and the admin who created the key, without the token. [T]
- REQ-GOV-106: Traversal shall let action records be exported for internal reviews and audits. [T]
- REQ-GOV-107: Each action in Resolve and Traversal shall be followable through its events by filtering on `action_id`. [R]
- REQ-GOV-108: Traversal investigations shall retain a reasoning chain with hypotheses, evidence and the final diagnosis as part of the audit record. [T]
- REQ-GOV-109: A Traversal Worker shall write a post-incident self-assessment of root-cause accuracy and missing data. [T]

### D4. Identity: sign-in, SSO and directory sync

- REQ-GOV-110: Resolve shall authenticate users through SAML 2.0 SSO with the ACS URL `https://app0.resolve.ai/auth/saml/callback` and the entity ID `app0.resolve.ai`. [R]
- REQ-GOV-111: The SAML audience value for Resolve shall be `app0.resolve.ai` exactly, without a scheme, trailing slash, path or fragment. [R]
- REQ-GOV-112: The Resolve SAML assertion shall map `email`, `firstName` and `lastName` as case-sensitive attributes, and may map `groups`. [R]
- REQ-GOV-113: Resolve shall identify a user by the primary email address from the assertion. [R]
- REQ-GOV-114: Resolve shall create a user on first successful SSO sign-in unless sign-in enforcement is on. [R]
- REQ-GOV-115: Resolve shall allow only users or groups assigned to the application in the IdP to authenticate. [R]
- REQ-GOV-116: Traversal shall route a sign-in by matching the user's email domain to one organization, and shall show "Email not found" when none matches. [T]
- REQ-GOV-117: Traversal shall require the user or group to be assigned to the Traversal application in the IdP before sign-in succeeds. [T]
- REQ-GOV-118: Traversal shall offer SSO, Google sign-in and email magic links, and the org admin shall choose which are available. [T]
- REQ-GOV-119: Traversal shall support an invite-only access model (default) and an open domain-based access model. [T]
- REQ-GOV-120: A Traversal invite code shall be one-time, tied to the invited email address, and consumed on first use. [T]
- REQ-GOV-121: Resending a Traversal invite shall create a new code and invalidate the previous code. [T]
- REQ-GOV-122: A Traversal user who already holds a role receiving the same invite shall not create a duplicate account. [T]
- REQ-GOV-123: Traversal shall grant the upgraded role immediately when an existing user is invited with a higher role. [T]
- REQ-GOV-124: Traversal browser sign-in shall use OIDC with PKCE, short-lived access tokens refreshed in the background, HTTPS-only cookies and CSRF protection on state-changing requests. [T]
- REQ-GOV-125: Only users and groups assigned to the Entra enterprise application shall be able to sign in. [R,T]
- REQ-GOV-126: A single-tenant Traversal deployment shall require SSO for user sign-in. [T]
- REQ-GOV-127: Traversal operator access to a dedicated deployment shall require SSO with a second factor and shall be audited. [T]
- REQ-GOV-128: Resolve SCIM shall authenticate with a token shown once at creation or rotation. [R]
- REQ-GOV-129: Rotating a Resolve SCIM token shall keep the old token valid for 24 hours; revoking shall stop it immediately. [R]
- REQ-GOV-130: The Resolve SCIM base URL shall use the `api.app0.resolve.ai` host and the connection-specific path. [R]
- REQ-GOV-131: Resolve SCIM shall accept a pushed user only if the email domain is configured on the connection, matched exactly, with no subdomain matching. [R]
- REQ-GOV-132: Resolve SCIM shall refuse a user whose `mail` attribute is empty rather than create an address. [R]
- REQ-GOV-133: Resolve SCIM shall show refused pushes as "Sync needs attention" on Admin > Authentication, with the reason. [R]
- REQ-GOV-134: A Resolve SCIM push shall not grant or remove access by itself. [R]
- REQ-GOV-135: Setting a Resolve SCIM user inactive shall freeze the account and end its sessions immediately, without deleting it. [R]
- REQ-GOV-136: Deleting a Resolve SCIM user shall tombstone the account, end its sessions and keep the record. [R]
- REQ-GOV-137: A removed Resolve SCIM user shall be restored only by a fresh create. [R]
- REQ-GOV-138: Resolve SCIM shall accept only `userName eq` on `/Users` and `displayName eq` or `externalId eq` on `/Groups`, and shall return an explicit error for any other filter. [R]
- REQ-GOV-139: Resolve SCIM list responses shall default to 100 items per page with a maximum page size of 200. [R]
- REQ-GOV-140: Resolve SCIM shall not support bulk operations, sorting or password changes. [R]
- REQ-GOV-141: Resolve sign-in enforcement shall be off by default, and enabling it shall require a reviewed comparison of removals, additions and unaffected people. [R]
- REQ-GOV-142: Resolve shall refuse to enable sign-in enforcement when sync health is not healthy, when the directory has no active user, or when enabling would remove every admin. [R]
- REQ-GOV-143: Resolve shall refuse confirmation of sign-in enforcement when the directory changed after the comparison was built, and require a new review. [R]
- REQ-GOV-144: Resolve shall keep sign-in enforcement on after a failed directory push. [R]
- REQ-GOV-145: Turning off Resolve sign-in enforcement shall let people outside the directory sign in again and resume just-in-time creation. [R]

### D5. Roles, groups and team membership

- REQ-GOV-146: Resolve shall support two organization roles, Member and Admin, where Admin includes every Member permission. [R]
- REQ-GOV-147: Resolve shall configure the mapping from IdP groups to Member or Admin through Resolve, not in the admin UI. [R]
- REQ-GOV-148: Traversal shall support four organization roles: Org admin, Org member, Read-only member and Setup-only. [T]
- REQ-GOV-149: A Traversal Read-only member shall be able to open an investigation from its link and shall not run investigations in the web app, Slack, Teams, the API or MCP. [T]
- REQ-GOV-150: A Traversal Setup-only user shall be able to set up integrations and shall not run investigations. [T]
- REQ-GOV-151: A Traversal user with several roles shall receive the union of their permissions. [T]
- REQ-GOV-152: The Traversal Users tab shall show the highest effective role and the source of each role (group, invite or direct assignment). [T]
- REQ-GOV-153: A user who joins through the organization's email domain shall start with the Org member role. [T]
- REQ-GOV-154: A Traversal group's Mapped role shall apply to each of its members. [T]
- REQ-GOV-155: A group-derived Traversal role shall keep applying until the user is removed from the group, the group's Mapped role changes, or the user's direct role is changed. [T]
- REQ-GOV-156: Traversal shall refuse to remove a member, delete a group, archive a user or disable a service account when that would leave a restricted connection with no one able to use it. [T]
- REQ-GOV-157: Traversal shall refuse to delete a group when that would leave the organization without an Org admin. [T]
- REQ-GOV-158: Deleting a Traversal group shall remove its members' group role, integration access and usage limits, and the deletion cannot be undone. [T]
- REQ-GOV-159: A Resolve group linked to a team shall replace the team's members with the group's members, and shall remove members that were added by hand. [R]
- REQ-GOV-160: A Resolve team shall accept at most one linked group per role, and all linked groups for a team shall come from one source. [R]
- REQ-GOV-161: A team admin shall not be able to link a group that would remove their own Admin role. [R]
- REQ-GOV-162: The organization-wide team shall not be linkable to a group. [R]
- REQ-GOV-163: A person in both the Member group and the Admin group of a linked team shall have the Admin role on that team. [R]
- REQ-GOV-164: Removing a person from a linked team's Admin group but keeping them in its Member group shall leave them on the team as a Member. [R]
- REQ-GOV-165: When a group is deleted in its source, the system shall remove people who were only in that group from the team. [R]
- REQ-GOV-166: Unlinking a team's last group shall remove all members, and the team shall then accept manual members. [R]
- REQ-GOV-167: Team membership shall not grant access to Resolve; sign-in and sign-in enforcement shall decide access. [R]
- REQ-GOV-168: A Resolve on-call group member shall be matched to a Resolve user by case-insensitive email. [R]
- REQ-GOV-169: A Resolve group with no matching members shall leave the team unchanged. [R]
- REQ-GOV-170: The Teams API shall accept group bindings, with at most one group per role, and additional members by email, with the higher role winning when a person is in both. [R]
- REQ-GOV-171: The Teams API shall reject an unknown email with `unknown_email` and write nothing. [R]
- REQ-GOV-172: The Teams API shall reject writes that contain a read-only section with `unsupported_section`. [R]
- REQ-GOV-173: The Teams API shall require an `If-Match` header on PATCH and DELETE, return 428 when it is missing and 412 when the version is stale. [R]
- REQ-GOV-174: The Teams API shall return 403 `api_disabled` for every endpoint until it is enabled for the organization. [R]
- REQ-GOV-175: A Teams API token shall act with its creator's current roles, and shall return 403 when the creator is not an organization admin. [R]
- REQ-GOV-176: A Teams API team name shall be unique among the organization's teams, and a duplicate create shall return 409 with the existing team id. [R]
- REQ-GOV-177: A Teams API write shall reject unknown request fields. [R]

### D6. Restricted connections and service accounts

- REQ-GOV-178: A Traversal integration connection shall be either Open (every user, group and service account) or Restricted (only the selected users, groups and service accounts). [T]
- REQ-GOV-179: A Restricted Traversal connection shall have at least one allowed user, group or service account; to remove the last one the connection shall become Open. [T]
- REQ-GOV-180: Traversal access restriction shall apply per connection instance. [T]
- REQ-GOV-181: The Traversal web app shall use the signed-in user's connection access for an investigation. [T]
- REQ-GOV-182: A Traversal @mention or DM shall use the sender's connection access. [T]
- REQ-GOV-183: A Traversal auto-triggered Slack or Teams investigation shall use the Traversal Chat service account's connection access. [T]
- REQ-GOV-184: A Traversal Worker shall use its service account's connection access. [T]
- REQ-GOV-185: A Traversal API or MCP investigation shall use the connection access of the API key's owner. [T]
- REQ-GOV-186: A Traversal investigation shall leave out any connection the running user cannot use, and shall say so. [T]
- REQ-GOV-187: The Traversal Integrations page shall show a lock on a restricted connection, show admins who can use it and show other users "Restricted". [T]
- REQ-GOV-188: Results of a Slack or Teams investigation shall be posted where the investigation started, visible to everyone there, including people who cannot use the connection. [T]
- REQ-GOV-189: A Traversal service account shall have a role of Member or Admin, with Member the default for accounts created in the web app. [T]
- REQ-GOV-190: Only a Traversal service account with the Admin role shall receive every API session in the organization from `GET /v1/sessions`. [T]
- REQ-GOV-191: A Traversal service account shall authenticate with API keys only and shall not sign in to the web app or manage users, roles, accounts or credentials. [T]
- REQ-GOV-192: A Traversal service-account key shall be created and revoked only by an Org admin. [T]
- REQ-GOV-193: A Traversal service-account key shall stop working once the account is disabled or deleted. [T]
- REQ-GOV-194: Disabling a Traversal service account shall reject every key of the account without revoking the keys; enabling it again shall not restore keys that were revoked separately. [T]
- REQ-GOV-195: Deleting a Traversal service account shall require revoking its active keys first, and the account name shall be typed to confirm. [T]
- REQ-GOV-196: A Traversal service-account key shall be replaced by creating a new key on the same account before the old key is revoked. [T]
- REQ-GOV-197: The Traversal service-account activity view shall show sessions started in the last seven days, status, role and an export. [T]
- REQ-GOV-198: Traversal service-account investigations shall count toward organization investigation usage. [T]
- REQ-GOV-199: Traversal investigations started with a service-account key shall be attributed to that account. [T]
- REQ-GOV-200: Traversal shall run Workers under a service account (by default the Traversal Workers account) and auto-triggered Slack and Teams investigations under the Traversal Chat account, unless an admin changes these defaults. [T]
- REQ-GOV-201: Resolve shall identify the agent as its own identity in the customer's system, and shall record an approved action against both the proposing agent and the approving person. [R]
- REQ-GOV-202: A Traversal personal API key and an MCP key shall act as the owning user with that user's current role. [T]
- REQ-GOV-203: A Traversal key shall be restricted to the organization it was created in. [T]
- REQ-GOV-204: A Traversal request with a revoked or missing key shall return 401, and an insufficient role shall return 403. [T]
- REQ-GOV-205: Read-only members and Setup-only users shall not be able to create personal or MCP keys. [T]
- REQ-GOV-206: The Resolve REST API shall trigger an investigation only with a personal token; an organization token shall receive 401. [R]
- REQ-GOV-207: The Resolve satellite list endpoint shall require a token whose creator currently holds the admin role. [R]
- REQ-GOV-208: A Resolve API token shall be shown once and be revocable by an admin at any time. [R]
- REQ-GOV-209: A Resolve REST API token shall be limited to 120 requests per minute. [R]
- REQ-GOV-210: The Traversal MCP connection shall support OAuth sign-in and key-based access, and OAuth sign-in shall return 403 when sign-in is not enabled for the organization. [T]
- REQ-GOV-211: Traversal shall require the Member role or higher for every Sessions API and Knowledge Files API endpoint, and the Admin role for event logs. [T]
- REQ-GOV-212: A Traversal follow-up shall require the requesting identity to own the session; another account shall not take over the follow-up. [T]
- REQ-GOV-213: A follow-up on an investigation started by someone else, or one that failed, shall run in the requesting user's own copy ("Send in new session"). [T]

### D7. Usage limits and credit caps

- REQ-GOV-214: Traversal shall meter each new investigation in credits and classify it as Human-triggered, Auto-triggered or Worker-triggered by its source. [T]
- REQ-GOV-215: Traversal shall not meter a follow-up to an existing investigation again. [T]
- REQ-GOV-216: Traversal shall check the organization-wide limit for the investigation type and the limit for the member, service account or Worker, and both must have headroom before a new investigation starts. [T]
- REQ-GOV-217: Traversal shall never stop a running investigation because a limit was reached. [T]
- REQ-GOV-218: Traversal shall count per-member limits independently for each member, with no shared pool. [T]
- REQ-GOV-219: Traversal shall count against a member's limit only investigations started by that person (web app, mention or DM, personal-credential API or MCP, and owned private-chat Workers). [T]
- REQ-GOV-220: Traversal shall derive a member's effective limit from, in order: a personal limit; the lowest group limit; the group default limit; the organization per-member limit. [T]
- REQ-GOV-221: Traversal shall apply per-service-account limits to investigations run with that account's keys. [T]
- REQ-GOV-222: Traversal shall give each Worker mode a daily limit and a monthly cycle limit, and a Worker shall need headroom under both. [T]
- REQ-GOV-223: Traversal shall allow a single Worker to have its own daily and cycle limit, cleared to return to the mode's limit. [T]
- REQ-GOV-224: Traversal shall reset daily Worker limits at the start of each day and cycle limits at the start of each month, in the time zone set on the limit. [T]
- REQ-GOV-225: Traversal shall prevent any organization-wide limit that counts toward the ceiling from being set above the ceiling or to Unlimited. [T]
- REQ-GOV-226: Traversal shall send usage alert emails at configured percentage or credit thresholds, with at most one email per threshold per usage window. [T]
- REQ-GOV-227: Traversal shall not reset current usage when a limit is changed. [T]
- REQ-GOV-228: A Traversal limit of 0 shall block all new usage covered by that limit. [T]
- REQ-GOV-229: Traversal shall warn a member before a custom limit set below current usage takes effect, and shall block new investigations for that member until the limit is raised or the cycle resets. [T]
- REQ-GOV-230: Traversal follow-ups and reads of past investigations shall remain available when a limit is reached. [T]
- REQ-GOV-231: If Traversal cannot read its limits, the investigation shall run and the failure shall never be reported as a reached limit. [T]
- REQ-GOV-232: A Traversal Worker shall warn the channel when approaching a limit, explain when a limit blocks a new investigation, and pick up a limit increase while running. [T]
- REQ-GOV-233: A recurring Traversal Worker schedule more than once a day shall expire 12 hours to 3 days after its first run, and the Worker shall give notice in its last few runs. [T]
- REQ-GOV-234: A Traversal recurring schedule that runs daily or less often, and a one-time schedule, shall not expire. [T]
- REQ-GOV-235: Editing a Traversal schedule shall restart its expiry lifetime. [T]
- REQ-GOV-236: A Resolve credit cap shall be a monthly ceiling on automated work only, and reaching it shall pause automated work until the month ends or the cap is raised. [R]
- REQ-GOV-237: A Resolve credit cap shall not block manual work unless the admin sets Block manual work. [R]
- REQ-GOV-238: Resolve on-call paging shall continue when any cap is reached. [R]
- REQ-GOV-239: Resolve shall run automatic work only while both the organization cap and the team cap are under their limits. [R]
- REQ-GOV-240: Resolve shall attribute usage without a team to the organization team, which has its own team cap. [R]
- REQ-GOV-241: Resolve shall attribute incidents to the organization team, so that only the organization cap or that team's cap can block them. [R]
- REQ-GOV-242: Resolve shall send cap notifications, at configured percentages and at 100%, to one chosen Slack channel. [R]
- REQ-GOV-243: Resolve shall keep rate limits separate from credit caps. [R]
- REQ-GOV-244: Resolve scheduled Task runs shall pause when a cap is reached, and a manual Run now shall continue unless Block manual work is set. [R]
- REQ-GOV-245: Resolve Billing shall be visible to organization admins only. [R]

### D8. Safety guardrails and human precedence

- REQ-GOV-246: The Resolve agent shall escalate a page when it is unsure about impact, blast radius or the action needed. [R]
- REQ-GOV-247: The Resolve agent shall close a page only when it can cite evidence for the close. [R]
- REQ-GOV-248: The Resolve agent shall escalate a page when a close fails in the paging tool. [R]
- REQ-GOV-249: The Resolve agent shall not close a page on criteria that changed during its investigation. [R]
- REQ-GOV-250: Resolve shall not change an acknowledged, resolved or reassigned page. [R]
- REQ-GOV-251: If the Resolve decision does not arrive before the escalation policy timeout, the page shall move to the next escalation level. [R]
- REQ-GOV-252: If an investigation fails to start, Resolve shall write nothing to the page and the timeout shall move it on. [R]
- REQ-GOV-253: During trust building, Resolve shall record "Would close" and "Would escalate" without changing the paging tool. [R]
- REQ-GOV-254: Resolve shall not handle an alert that does not page through a connected paging tool. [R]
- REQ-GOV-255: Resolve shall record the reason for each close or escalation, in plain language, and show it in the alert thread. [R]
- REQ-GOV-256: A person shall be able to take a team off Resolve paging at any time. [R]
- REQ-GOV-257: Resolve shall enforce tool permissions in code before every execution, not through prompt instructions. [R]
- REQ-GOV-258: The Resolve agent shall not approve its own actions, change its own permissions or skip an approval that the settings require. [R]
- REQ-GOV-259: The same Resolve action request under the same settings shall receive the same permission decision. [R]
- REQ-GOV-260: Resolve shall support deterministic guardrails that an admin can use to block auto-execution of any action. [R]
- REQ-GOV-261: Resolve shall allow guardrails to be scoped by alert type and team. [R]
- REQ-GOV-262: An investigation or action in Resolve shall be interrogable after the fact to show what the agent saw and why it decided. [R]
- REQ-GOV-263: A Resolve action that changes an external system shall be recorded with its outcome even when it fails. [R]
- REQ-GOV-264: Traversal shall show a confidence level of High, Medium or Low on each root cause and alert assessment, and shall describe Low confidence as requiring human confirmation. [T]
- REQ-GOV-265: Traversal shall not let customization instructions override its security guardrails or its evidence and citation rules. [T]
- REQ-GOV-266: A Traversal Worker shall show the evidence behind a proposed action, including when it would make things worse. [T]
- REQ-GOV-267: A Traversal Worker shall stop proactive work when asked and keep answering direct mentions. [T]
- REQ-GOV-268: A Traversal Alert Worker shall assess each alert as Address Now, Address Soon or Alert Needs Update, based on current telemetry, prior investigations, linked tickets and team statements, and not on how often the alert fires. [T]
- REQ-GOV-269: A Traversal Alert Worker shall answer a repeated fire once in full and link the duplicates to that answer. [T]
- REQ-GOV-270: A Traversal Worker shall not page people or change routing unless write access is granted and the organization action policy allows it. [T]
- REQ-GOV-271: A Traversal Worker's instructions shall be the only layer that can change when a Worker acts. [T]
- REQ-GOV-272: A Traversal Worker's arrival message shall include a control to stop proactive mode. [T]
- REQ-GOV-273: Traversal shall run only read queries against telemetry systems, with query duration checks and a cap on how many indices may be searched at once. [T]
- REQ-GOV-274: Resolve Athena queries shall run only `SELECT`, `SHOW`, `DESCRIBE` and `EXPLAIN`, shall time out at 60 seconds, shall be cancelled above 100 GB scanned, and shall return at most 1,000 rows. [R]
- REQ-GOV-275: The Traversal Connector shall refuse to start when its redaction rules file is invalid or unreadable. [T]
- REQ-GOV-276: The Traversal Connector shall refuse to forward a response that a redaction rule covers when it cannot redact the response safely. [T]
- REQ-GOV-277: The Resolve Satellite shall send outbound HTTP only to domains on its configured allowlist, when the allowlist is set. [R]
- REQ-GOV-278: Traversal shall run a remediation action only when the action policy is Ask first or Always allow, and shall not run a Blocked action. [T]
- REQ-GOV-279: Traversal shall run automation in the order coordination first, investigation second and action last, with remediation only where the cause is proven and the change is reversible. (vendor statement) [T]
- REQ-GOV-280: Traversal shall offer self-healing only within the scope of fixes the team chose to allow, and shall route out-of-scope changes to normal review. [T]
- REQ-GOV-281: Traversal shall start an organization in read-only mode and let teams add remediation later behind approval policies. [T]
- REQ-GOV-282: Resolve shall describe access as starting read-only and shall do only what the team allows. [R]
- REQ-GOV-283: Read tools in both products shall never change state in an integration. [R,T]
- REQ-GOV-284: Traversal shall keep humans in the decision and action seat, with the agent proposing and people approving high-impact changes. [T]
- REQ-GOV-285: Traversal Worker recommendations shall be recorded as suggestions and shall not be executed unless an approved action exists. [T]
- REQ-GOV-286: Resolve shall keep a person in the approval path for any write tool that is set to Needs approval. [R]
- REQ-GOV-287: Resolve shall keep the escalation policy's human level in front of the agent's fallback, so that a page always reaches a human if the agent does not act. [R]
- REQ-GOV-288: Traversal shall let a person stop proactive work on a Worker, and shall clear active schedules when proactive work stops. [T]
- REQ-GOV-289: Traversal shall let an action be dismissed by a person, which records the status as Dismissed. [T]

---

Requirement count: REQ-GOV-001 to REQ-GOV-289 (289 requirements). The list is longer than the 60 to 200 guideline because the area covers two products and seven sub-areas (permissions, approval, audit, identity, roles and access, usage limits, guardrails).
