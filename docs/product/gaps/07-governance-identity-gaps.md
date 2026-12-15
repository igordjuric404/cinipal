# Gap map: Governance, Control and Identity

Source: `docs/product/spec/07-governance-identity.md`, Part D (REQ-GOV-001 to REQ-GOV-289). Status is Cinipal as of the current `main` branch. Code references are to files in this repo. The brief's notes on Cinipal were checked against the code: `connector/app/messages.py` (FIX_ACTIONS, fix_plan), `connector/app/flow.py` (on_click, execute, run_incident), `demo/app/faults.py` (fix, audit).

## Summary

| Status | Count |
|---|---|
| have | 17 |
| partial | 46 |
| missing | 225 |
| n/a | 1 |
| **Total** | **289** |

Priority, for the 271 partial and missing items:

| Priority | Count | Meaning |
|---|---|---|
| P0 | 21 | Platform base: durable state, credentials out of the agent, policy engine, approval lifecycle, outcomes |
| P1 | 54 | Core parity: roles, audit API, metering, connections, service accounts, approval surfaces |
| P2 | 154 | Differentiators: Traversal-specific policies, Teams, paging, Workers, caps, schedules |
| P3 | 42 | Enterprise: SSO, SCIM, IdP groups, GitHub run-as-approver, OCSF, billing |

Two points to read before the detail:

- Cinipal has one approval, in one place. Every fix needs an Approve click (`flow.py` on_click), the agent cannot call a write endpoint (`agent/bin/cinipal-agent` allowedTools lists only the two query helpers and /kb), and the approval is recorded with the approver's Slack id. Most governance rows are missing because the permission model, identity and roles do not exist yet, not because the approval step is absent.
- Two places where the current code conflicts with the spec, and need a change even before new features: (a) `events` store params and the full agent result, including reasons, which REQ-GOV-097 excludes; (b) the error path in `flow.py` execute posts "No fix was run" even when the call may have reached orders-sync, which is wrong for REQ-GOV-064.

## Top gaps

In build order. Each item names the folder or file to change.

1. **Durable state in Postgres (P0).** Add `approvals` (action_id, channel, frozen tool and args, reason, state pending, approved, denied, expired, executed, failed, expires_at, approved_by) and `events` (event_id, action_id, type, actor, redacted data). This replaces the in-memory `Flow.proposals` (`connector/app/flow.py:54`) and `events.jsonl` (`connector/app/eventlog.py`). Covers 039, 048, 049, 077, 078, 080, 094, 107. Without it, Approve buttons still die on restart.
2. **Tool registry (P0).** New `connector/app/tools.py` replaces `FIX_ACTIONS` (`connector/app/messages.py:19`). Each tool has a kind (read or write), a policy value (default Needs approval for writes), and an unknown name is Blocked. The six demo fixes stay as entries. Covers 001 to 007, 011, 283.
3. **Policy engine (P0).** New `connector/app/policy.py`. The effective value is a pure function of the tool and the org default for now; the team and Task layers come later (015). Called when filing (`run_incident`) and again in `execute()` before the call (043, 044, 257, 259, 278).
4. **Approval lifecycle (P0).** Add a one-hour expiry sweep (048, 049), a reject path, and state checks at click and at execute. Re-check permission in both places once Top gap 3 exists (043, 044). Covers the open items in 043 to 051.
5. **Outcome enum (P0).** On each `fix_executed`, record applied, no_op, not_applied, partially_applied or unknown, read from the orders-sync response. Fix `error_message` in `messages.py` so an unknown outcome says "check the target system, do not repeat" instead of "No fix was run" (062, 063, 064, 263).
6. **Web app shell with sign-in (P0 for the shell).** New `web/` service. OIDC with PKCE or email magic link, HTTPS-only cookies, CSRF on writes (124). Two roles, Member and Admin (146). Gate `GET :8070/events` and `GET /admin/audit` behind Admin (102, 204, 211, 079).
7. **Audit API (P1).** Replace `GET /events` (`connector/app/main.py:126`, channel filter only) with an admin-only endpoint: start and end (24-hour default, 7-day maximum with HTTP 400), limit 1 to 1000, `action_id`, `category`, newest first, `end_before` cursor, `event_id` on every row (090 to 094, 103, 107).
8. **Encrypted credential store (P0).** Move the Slack tokens and any future write credentials out of the plaintext `.env` (read at `connector/app/main.py:21`). Only the execute engine loads write credentials. The agent container keeps only `CLAUDE_CODE_OAUTH_TOKEN` (`connector/app/agent.py:35`) (061, 208).
9. **Redaction and audit content rules (P0 and P1).** Run `redact` before anything is written to `events` (`root_cause_posted` currently stores the raw agent result). Store action metadata only: no tool arguments beyond the approved parameter, no tool output, no free-text reason in the audit row (097). Replace sensitive headers with `REDACTED` in API-activity logs (099). A failed redaction refuses to write (276).
10. **Approval surfaces (P1).** Approve, reject, approve-several and dismiss in the web app, with the Slack click checked against a web-app user. Dismiss records status `dismissed`, not `denied` (045, 046, 047, 289).
11. **Connection model (P1 and P2).** New `connections` table: access level Read only or Read and write, and Open or Restricted with a list of users, groups and accounts. The connector checks it before each helper call and before each write. Covers 028, 178 to 187, 052, 186. Today the agent's helpers reach Loki and Prometheus with no check.
12. **Service accounts and API keys (P1 for keys).** Keys stored as hashes, shown once, revocable. Member and Admin roles on accounts. 401 for a revoked or missing key, 403 for an insufficient role (189 to 196, 202 to 209).
13. **Metering and limits (P1).** A credit row written in `run_incident` and `on_mention` (`connector/app/flow.py`), classed human, auto or worker. Organization and member limits checked before a new investigation. A limit of 0 blocks new work. A running investigation is never stopped by a limit (214 to 232).
14. **Admin guardrails (P1).** Store the blocklist and the scope by alert type and team in the database, not in code. An admin can block any action without a deploy (260, 261, 280 to 282).
15. **Telemetry and output guardrails (P1 and P2).** Cap the number of Loki and Prometheus indices or series per query. Add an outbound-domain allowlist for connectors. Add a redaction rules file that stops the connector from starting when it is invalid (273, 275 to 277). Helper files: `agent/bin/cinipal-logs`, `agent/bin/cinipal-metrics`.
16. **Evidence record and "would" mode (P1).** Extend `agent/schema-investigate.json` with hypotheses, `would_make_worse` and a human-confirmation flag for low confidence. Add a replay view over `events` and the agent session volume. Add a trust-building mode that records "would act" without acting (108, 253, 255, 262, 264, 266).
17. **Team model and group links (P2).** New `teams` and `team_members` tables. Team overrides in the policy engine. Group-to-team sync later (012, 013, 018, 154 to 167).
18. **Paging integration with trust-building mode (P2).** PagerDuty adapter. Escalation decisions with "Would close" and "Would escalate" first, then real actions. Escalation fallback so a page always reaches a human (246 to 256, 287).
19. **Integration write gates (P1 and P2).** MCP adapter that treats every tool as write unless `readOnlyHint` says otherwise (008 to 010). Gate rules for AWS (029, 030), Git (031, 032), Kubernetes (038), PagerDuty (026).
20. **Multi-step plans and run-as-approver (P2 and P3).** Plan objects with one approval per step, then GitHub on github.com with the approver's own token, stored encrypted for at most 8 hours (055 to 060, 066, 067).

## Epics

Sizes: S under 1 week, M 1 to 3 weeks, L 3 to 6 weeks, XL over 6 weeks, for one engineer.

### E1. Tool registry and permission engine
- Goal: every tool classified read or write, default Blocked for unknowns, policy values, one decision function used at filing and at execute.
- REQs: 001-007, 011, 014-015, 020, 028, 257, 259, 278, 283
- Depends on: Top gap 1 (Postgres)
- Size: M

### E2. Approval lifecycle and execution outcome
- Goal: durable pending requests with expiry, reject, re-check at approve and execute, outcome enum, honest error text.
- REQs: 039-051, 061-065, 074-076, 263, 289
- Depends on: E1, E3 (event shape)
- Size: M

### E3. Action history, audit log, redaction
- Goal: append-only events with `event_id` and `action_id`, an admin-only audit API with the spec's filters, and redaction before storage.
- REQs: 077-109
- Depends on: Top gap 1; E4 for admin-only reads
- Size: L

### E4. Web app, sign-in and roles
- Goal: a web app shell with OIDC or magic-link sign-in, Member and Admin roles, invite codes, and the admin pages that gate the rest.
- REQs: 016-017, 019, 052-054, 118-124, 146, 148-153, 181, 204, 211-213
- Depends on: none (platform shell, Top gap 6)
- Size: L

### E5. Enterprise identity (SSO, SCIM, IdP groups)
- Goal: SAML or OIDC SSO, SCIM provisioning with the spec's refusal rules, sign-in enforcement with review.
- REQs: 110-117, 125-145, 147, 207
- Depends on: E4
- Size: L. Priority P3 throughout.

### E6. Teams and group mapping
- Goal: teams with overrides, group-to-team links, a Teams API with the spec's error codes and version checks.
- REQs: 012-013, 018, 154-167, 170-177
- Depends on: E4; E5 for group sync
- Size: M

### E7. Connections, service accounts, API keys
- Goal: Open or Restricted connections per instance, service accounts with Member or Admin, keys that are hashed, shown once and revocable.
- REQs: 178-197, 199-203, 205-206, 208-210
- Depends on: E4, E1
- Size: L

### E8. Usage metering and credit caps
- Goal: a credit ledger per investigation, per-member and organization limits, daily and monthly worker limits, cap notifications.
- REQs: 198, 214-232, 236-237, 239-245
- Depends on: E3 (ledger), E4 (members), E6 (teams)
- Size: L

### E9. Paging decisions, guardrails, Workers
- Goal: paging close and escalate with evidence, trust-building mode, admin guardrails by alert type and team, proactive modes that can be stopped.
- REQs: 068-072, 168-169, 238, 246-256, 258, 260-262, 264-272, 279-282, 287-288
- Depends on: E1, E2, E4; a paging adapter (P1)
- Size: XL

### E10. Telemetry and output guardrails
- Goal: read-only telemetry queries with caps, outbound allowlist, redaction rules file that fails closed.
- REQs: 273-277
- Depends on: none
- Size: S

### E11. Integration-specific write gates
- Goal: MCP classification by hints, AWS and Git gates, Kubernetes read-only, PagerDuty rules, workflow and Resolve Action blocklists.
- REQs: 008-010, 022-027, 029-038, 073
- Depends on: E1; each integration adapter (P1)
- Size: M

### E12. Multi-step plans, run-as-approver, schedules
- Goal: plans with per-step approval, GitHub run-as-approver with encrypted short-lived tokens, schedule expiry.
- REQs: 055-060, 066-067, 233-235
- Depends on: E2, E7, a GitHub adapter
- Size: L

## Full table

Columns: REQ id, requirement (shortened), R/T (from the spec tag), status, priority (`-` for have and n/a), notes or what to build.

| REQ id | requirement | R/T | status | prio | notes / Cinipal file or what to build |
|---|---|---|---|---|---|
| REQ-GOV-001 | Classify every integration tool as read or write | R, T | partial | P0 | No tool registry. Writes exist only as FIX_ACTIONS (connector/app/messages.py:19). Agent reads are a CLI allowlist (agent/bin/cinipal-agent). Build connector/app/tools.py |
| REQ-GOV-002 | Read tool never waits for an approval | R, T | have | - | Agent helpers cinipal-logs and cinipal-metrics run with no Approve step (agent/bin/cinipal-agent allowedTools) |
| REQ-GOV-003 | Each write tool has Blocked, Needs approval or Always allow | R | partial | P0 | Only Needs approval exists, fixed by the Approve button (messages.py fix_proposal_message). No per-tool value |
| REQ-GOV-004 | Traversal action policy: Blocked, Ask first or Always allow | T | partial | P0 | Same as REQ-GOV-003: Ask first is the only behaviour. Add a policy field to the tool registry |
| REQ-GOV-005 | Blocked tool not requested, not shown to agent, no events | R | partial | P0 | Action not in table gets no buttons (messages.py fix_plan). But prompt-investigate lists actions and fix_proposed is still logged (flow.py run_incident) |
| REQ-GOV-006 | New write tool starts at Needs approval | R | have | - | Any FIX_ACTIONS entry gets Approve buttons by construction (messages.py fix_plan, fix_proposal_message) |
| REQ-GOV-007 | Unrecognised tool starts Blocked | R | have | - | fix_plan returns runnable=False for any action not in FIX_ACTIONS (messages.py:150-173) |
| REQ-GOV-008 | MCP tool is a write tool unless confirmed read-only | R | missing | P1 | No MCP client. Add an MCP adapter in connector/app/ that classifies every tool as write by default |
| REQ-GOV-009 | Re-classify MCP tool when name, description or inputs change | R | missing | P2 | Needs the MCP adapter plus a hash of each tool definition stored in the registry |
| REQ-GOV-010 | Classify MCP tool by readOnlyHint and destructiveHint | R | missing | P2 | Needs the MCP adapter. Map the hints as in A1.5 |
| REQ-GOV-011 | Organization-wide default permission per integration tool | R | missing | P0 | No permission store. Add a tool_policy table in Postgres (Top gap 1) |
| REQ-GOV-012 | Per-team permission override per tool | R | missing | P1 | No teams. Depends on the team model (E6) |
| REQ-GOV-013 | Team override applies only to that team's investigations, chats and Tasks | R | missing | P1 | No team scoping on investigations. Depends on E6 |
| REQ-GOV-014 | Per-Task permission override | R | missing | P2 | No Task concept |
| REQ-GOV-015 | Effective permission: Task, else team, else organization default | R | missing | P0 | Pure function in the policy engine (Top gap 3). Only the org layer is needed first |
| REQ-GOV-016 | Non-admin can only make a Task override more restrictive | R | missing | P2 | No Tasks and no roles (E4) |
| REQ-GOV-017 | Admin can set any permission on a Task | R | missing | P2 | No Tasks and no roles (E4) |
| REQ-GOV-018 | Disabling an integration for a team removes its tools from that team | R | missing | P1 | No integration enable flags. Depends on the connection model (E7) and teams (E6) |
| REQ-GOV-019 | Admin page greys out impossible values and shows reason on hover | R | missing | P2 | No admin UI. Depends on the web app shell (E4) |
| REQ-GOV-020 | Built-in read tools default Always allow; admin can block any one | R | partial | P1 | Reads are always allowed (agent/bin/cinipal-agent). No block switch |
| REQ-GOV-021 | Chat capabilities fixed: read mention thread, post own messages | R | have | - | Bot reads incident history and posts in code (flow.py wait_for_alert, post). Not configurable |
| REQ-GOV-022 | Setting Traversal action to Always allow needs explicit confirmation | T | missing | P2 | No Always allow value exists yet. Add the confirmation when the registry has it |
| REQ-GOV-023 | Traversal action policy applies to Worker-started investigations too | T | missing | P2 | No Workers |
| REQ-GOV-024 | Traversal "Merge a PR" offers only Blocked and Ask first | T | missing | P2 | No PR or merge integration |
| REQ-GOV-025 | Traversal default policy per action matches the A1.4 table (19 rows) | T | missing | P2 | Seed data for the registry once the integrations exist |
| REQ-GOV-026 | PagerDuty requests from Workers or service accounts always need approval | T | missing | P2 | No PagerDuty. Add as a hard rule in the policy engine when it lands |
| REQ-GOV-027 | Opening a PR disabled at org level until admin enables it | T | missing | P2 | No PR integration |
| REQ-GOV-028 | Integration access level: Read only or Read and write | T | missing | P1 | No connection model. Write tools have no read-only gate (Top gap 11) |
| REQ-GOV-029 | AWS write and destructive classes each take Blocked, Needs approval or Always allow | R | missing | P1 | No AWS integration. Add as two classes in the registry |
| REQ-GOV-030 | AWS command runs only if write role IAM and tool permission both allow it | R | missing | P1 | No AWS integration |
| REQ-GOV-031 | Git connection blocks writes when disableWrites is true; blocks listed subcommands | R | missing | P2 | No Git integration |
| REQ-GOV-032 | Git write runs only with write scopes and disableWrites not true | R | missing | P2 | No Git integration |
| REQ-GOV-033 | Workflow blocklist the agent may not run, with audited changes | R | missing | P2 | No workflows. Runbooks (connector/app/runbook.py) are the nearest thing |
| REQ-GOV-034 | Resolve Action (escalate_oncall) has its own permission value | R | missing | P2 | No paging actions. Add to the registry with the paging work (E9) |
| REQ-GOV-035 | Satellite integration per-team enabled flag, locked once configured | R | missing | P2 | No Satellite. Depends on the connection model (E7) |
| REQ-GOV-036 | LaunchDarkly write tools never Always allow; each needs approval | R | missing | P2 | No LaunchDarkly. Make it a registry rule for any flag tool |
| REQ-GOV-037 | Admin lists blocked MCP tools by name per MCP integration | T | missing | P1 | No MCP. Depends on REQ-GOV-008 adapter |
| REQ-GOV-038 | Kubernetes integration read-only; no secrets, exec, port-forward, wildcards | T | missing | P1 | No Kubernetes. Enforce as an allowlist in the K8s adapter |
| REQ-GOV-039 | Each approval-needing action creates a pending request with exact change and reason | R, T | partial | P0 | The proposal is a Slack message plus an in-memory dict (flow.py:54, 224). No durable request row with the reason and the exact change |
| REQ-GOV-040 | Approval card shows action, reason, target and tool arguments | R, T | have | - | fix_proposal_message shows Action, Parameter, Target, Why (messages.py:248-285). Expected outcome is missing |
| REQ-GOV-041 | Tool name and arguments fixed at filing; run uses only those | R, T | have | - | fix_plan is stored with the proposal (flow.py run_incident) and execute() uses only that plan |
| REQ-GOV-042 | One approval covers exactly one action | R | have | - | Proposal state moves pending to approved once, under lock (flow.py on_click) |
| REQ-GOV-043 | On approval, re-check the tool permission | R | missing | P0 | No permission to check. Only proposal state is checked (flow.py on_click). Add in the approve path |
| REQ-GOV-044 | Immediately before running an approved action, re-check the permission | R | missing | P0 | Same gap. Add the check at the top of flow.py execute() |
| REQ-GOV-045 | Approve or reject in web app, Slack and Microsoft Teams | R, T | partial | P1 | Slack only (approve_fix and deny_fix buttons). No web app, no Teams |
| REQ-GOV-046 | Approve or dismiss several pending Traversal requests at once | T | missing | P2 | One proposal per incident. Needs a pending-approvals list in the web app |
| REQ-GOV-047 | Traversal Slack approval runs only after the chat account is confirmed as the user's | T | partial | P1 | The Slack user id is the approver via users.info (flow.py on_click). No web-app link fallback |
| REQ-GOV-048 | Pending approval expires one hour after it is requested | T | missing | P0 | No expiry. Pending proposals live until restart or incident end (flow.py:54) |
| REQ-GOV-049 | Expired action does not run and is recorded as expired | R, T | missing | P0 | No expired state. Add states to the approvals table (Top gap 4) |
| REQ-GOV-050 | Rejected action runs nothing and is recorded as rejected | R | have | - | Deny records a fix_denied event and makes no call (flow.py on_click). The event word is "denied", not "rejected" |
| REQ-GOV-051 | Failed approval by a person without rights is recorded as denied; request stays pending | R | missing | P1 | No rights concept. Non-bot clicks are accepted, and bot clicks are only printed to stdout (flow.py on_click) |
| REQ-GOV-052 | Only a person who can run investigations and use the connection may approve | T | missing | P1 | No connection access model (E7) and no roles (E4) |
| REQ-GOV-053 | Service accounts never approve an action | T | partial | P1 | Bots are refused (flow.py on_click is_bot check). No service-account concept |
| REQ-GOV-054 | Approver needs the rights the action itself requires | R | missing | P1 | Any non-bot Slack user can approve. Depends on roles (E4) |
| REQ-GOV-055 | Action can run as the approver's own GitHub account | R | missing | P3 | No GitHub integration |
| REQ-GOV-056 | Run-as-approver GitHub token stored encrypted for at most 8 hours, not refreshed | R | missing | P3 | No GitHub integration |
| REQ-GOV-057 | Approver without GitHub connected: no run, no shared-credential fallback | R | missing | P3 | No GitHub integration |
| REQ-GOV-058 | GitHub refusal changes nothing and records the request as denied | R | missing | P3 | No GitHub integration |
| REQ-GOV-059 | Always allow action always uses shared credentials | R | missing | P2 | No Always allow value yet (Top gap 2) |
| REQ-GOV-060 | Run-as-approver only for GitHub on github.com | R | missing | P3 | Depends on REQ-GOV-055 |
| REQ-GOV-061 | Write credentials stored encrypted, used only after approval, never given to agent | R | partial | P0 | Secrets are in a plaintext .env read by the connector (connector/app/main.py:21). The agent container gets only CLAUDE_CODE_OAUTH_TOKEN (connector/app/agent.py:35). No encrypted store (Top gap 8) |
| REQ-GOV-062 | Record one outcome value after an approved action finishes | R | partial | P0 | fix_executed records only http_status (flow.py execute). No applied, no_op, not_applied, partially_applied or unknown |
| REQ-GOV-063 | Retry an action only when its previous outcome was not applied | R | missing | P1 | No retry and no outcome. Add with the outcome enum (Top gap 5) |
| REQ-GOV-064 | After partial or unknown outcome, ask a person to check and do not repeat | R | partial | P0 | The error path in flow.py execute() posts "No fix was run" (messages.py error_message) even when the call may have reached orders-sync |
| REQ-GOV-065 | Worker proposing an action tags the requester in the same thread | T | missing | P2 | No Workers. The requester is the alert, not a person |
| REQ-GOV-066 | Multi-step plan runs only after every grant exists; each step under its approved identity | R | missing | P2 | One fix per proposal (messages.py fix_plan). Planned in the source (E12) |
| REQ-GOV-067 | Owner pre-approves a repeatable plan with conditions; each run recorded against the approval | R | missing | P3 | Planned in the source. Needs REQ-GOV-066 first (E12) |
| REQ-GOV-068 | Escalation decisions for a paging alert (close, acknowledge, escalate) run without approval | R | missing | P2 | No paging integration (E9) |
| REQ-GOV-069 | Decision-criteria revision takes effect only on edit or approved Slack proposal | R | missing | P2 | No decision criteria. Depends on paging (E9) |
| REQ-GOV-070 | Traversal memory proposed in an investigation needs person approval before it takes effect | T | missing | P2 | No memories. Reuse the runbook draft and Approve pattern (connector/app/runbook.py) |
| REQ-GOV-071 | Traversal-proposed knowledge needs human approval before it takes effect | T | have | - | Runbook drafts reach the KB only after a person clicks Approve (runbook.py on_click; kb.py) |
| REQ-GOV-072 | Approved alert silences revocable at any time and removed from the monitor at once | R | missing | P2 | No silences. Depends on a paging or monitor integration (E9) |
| REQ-GOV-073 | Deleting a Teams message through the agent needs a person's approval | R | missing | P3 | No Teams integration (E11) |
| REQ-GOV-074 | Traversal approval request names the approver in the Activity record | T | have | - | fix_approved event stores user_id and user_name (flow.py on_click) |
| REQ-GOV-075 | Approved Resolve action records approver and proposing agent together | R | partial | P1 | Approver in fix_approved and proposal in fix_proposed, joined only by proposal_id. No agent or session id on the action |
| REQ-GOV-076 | Each action records reason, source, and expected outcome | R | partial | P1 | Reason and channel are recorded (fix_proposed, root_cause_posted). agent/schema-investigate.json has no expected-outcome field |
| REQ-GOV-077 | Record request, approval, rejection, expiry, start, result and failure as events | R | partial | P0 | fix_proposed, fix_approved, fix_denied, fix_executed and error events exist (events.jsonl). No expiry or execution-start event |
| REQ-GOV-078 | Action event carries action_id, tool, integration, permission, source, team, Task, credential, outcome | R | partial | P0 | Carries proposal_id, action, target, params and user. No permission, team, credential or outcome fields |
| REQ-GOV-079 | Action History visible to admins only | R | missing | P1 | GET :8070/events is open to anything that reaches localhost (connector/app/main.py:126). No roles |
| REQ-GOV-080 | Action History searchable by Proposal ID; Proposal ID equals action_id | R | partial | P1 | proposal_id exists but is not named action_id. The only filter is channel (eventlog.py get) |
| REQ-GOV-081 | Activity view shows Time, Integration, Action, Investigation, Requested by, Status | T | missing | P2 | No web app |
| REQ-GOV-082 | Activity view groups actions proposed together in one expandable row | T | missing | P2 | No web app. One proposal per incident today |
| REQ-GOV-083 | Activity view filters by status and requester, searches, spans 90 days | T | missing | P2 | No web app |
| REQ-GOV-084 | Activity view exports rows as CSV | T | missing | P2 | No web app. Events are raw JSON lines |
| REQ-GOV-085 | Each save of tool permissions recorded as an event with from and to values | R | missing | P1 | No permission store. FIX_ACTIONS changes are git commits only |
| REQ-GOV-086 | Permission event lists first 200 changed tools and sets changes_truncated | R | missing | P2 | Depends on REQ-GOV-085 |
| REQ-GOV-087 | Each change to a Resolve Action setting and the workflow blocklist recorded as an event | R | missing | P2 | No Action settings or blocklist |
| REQ-GOV-088 | Resolve permission event sets other_settings_changed when other settings change in the same save | R | missing | P2 | Depends on REQ-GOV-085 |
| REQ-GOV-089 | Audit log records sign-in, logout, authorization, role, API and team configuration changes | R | missing | P1 | No sign-in, roles or teams. Only Slack-driven events exist (eventlog.py) |
| REQ-GOV-090 | Audit API accepts start, end, limit, category, activity_type, action_id, team_id | R | partial | P1 | GET /events takes only channel (connector/app/main.py:126). No time or limit parameters |
| REQ-GOV-091 | With neither start nor end, audit API returns the last 24 hours | R | missing | P1 | No time filter (Top gap 7) |
| REQ-GOV-092 | Audit API rejects a time range over 7 days with HTTP 400 | R | missing | P1 | No time filter (Top gap 7) |
| REQ-GOV-093 | Audit API paginates newest to oldest with end_before cursor | R | missing | P1 | Returns the whole list, oldest first (eventlog.py get). No paging |
| REQ-GOV-094 | Audit consumers de-duplicate records by event_id | R | missing | P1 | Events have no event_id (eventlog.py add) |
| REQ-GOV-095 | Audit records kept 30 days on the API; longer retention via export | R | missing | P2 | No retention policy. events.jsonl is kept forever on the connector-data volume |
| REQ-GOV-096 | Auth and API audit records use OCSF 1.5.0 classes 6001, 6002, 6003 | R | missing | P3 | No OCSF output |
| REQ-GOV-097 | Audit records exclude what was sent to the tool, what it returned, and the reason | R | missing | P1 | Events store params and the full agent result with the reason (flow.py root_cause_posted, fix_executed). This conflicts with the requirement |
| REQ-GOV-098 | Audit records never include authentication secrets or tokens | R | partial | P0 | Slack text is redacted (messages.py redact). Events are stored unredacted, including the raw agent result (flow.py root_cause_posted) |
| REQ-GOV-099 | API-activity records replace sensitive header values with REDACTED | R | missing | P1 | No API-activity records. Add with the API layer (Top gap 9) |
| REQ-GOV-100 | Satellite access logs as structured JSON with audit true, not stored by Resolve | R | missing | P3 | No Satellite |
| REQ-GOV-101 | OTLP export of Satellite logs needs a logging flag and a receiver URL | R | missing | P3 | No Satellite |
| REQ-GOV-102 | Event log endpoint Admin only, 100 requests per minute | T | missing | P1 | No auth on :8070 and no rate limit (connector/app/main.py) |
| REQ-GOV-103 | Event log newest first with type, time range, page and limit (max 100) | T | partial | P1 | GET /events filters by channel only, oldest first (eventlog.py get) |
| REQ-GOV-104 | Update event records old and new values; lifecycle event snapshots the resource | T | missing | P2 | Events record new state only. No change maps |
| REQ-GOV-105 | Service-account audit identifies the account and key creator, never the token | T | missing | P2 | No service accounts (E7) |
| REQ-GOV-106 | Action records exportable for internal reviews and audits | T | partial | P2 | Raw events via GET /events. No export format |
| REQ-GOV-107 | Each action followable by filtering on action_id | R | partial | P1 | proposal_id links the events. No filter endpoint by id (Top gap 7) |
| REQ-GOV-108 | Investigation keeps reasoning chain: hypotheses, evidence, final diagnosis | T | partial | P1 | Final result, evidence and ruled_out are stored (root_cause_posted). No hypothesis objects. Agent sessions are on the volume |
| REQ-GOV-109 | Worker writes a post-incident self-assessment of root-cause accuracy | T | missing | P2 | No self-assessment. The runbook turn (runbook.py) is the nearest step |
| REQ-GOV-110 | Resolve SAML 2.0 SSO with fixed ACS URL and entity ID | R | missing | P3 | No SSO and no web app (E5) |
| REQ-GOV-111 | SAML audience is exact entity value with no scheme, slash or path | R | missing | P3 | No SSO (E5) |
| REQ-GOV-112 | SAML assertion maps email, firstName, lastName as case-sensitive; may map groups | R | missing | P3 | No SSO (E5) |
| REQ-GOV-113 | Identify user by primary email from the assertion | R | missing | P3 | No SSO. Users are Slack ids (E5) |
| REQ-GOV-114 | Create user on first SSO sign-in unless enforcement is on | R | missing | P3 | No SSO or just-in-time creation (E5) |
| REQ-GOV-115 | Only users or groups assigned to the app in the IdP can sign in | R | missing | P3 | No SSO. Slack workspace membership is the only gate (connector/app/main.py domain_guard) (E5) |
| REQ-GOV-116 | Route sign-in by email domain to one organization; "Email not found" when none | T | missing | P3 | No organizations or sign-in (E5) |
| REQ-GOV-117 | Require user or group assigned to the app in the IdP before sign-in | T | missing | P3 | No SSO (E5) |
| REQ-GOV-118 | Offer SSO, Google sign-in and email magic links; admin chooses which | T | missing | P2 | No web sign-in (E4) |
| REQ-GOV-119 | Invite-only default and open domain-based access model | T | missing | P2 | No accounts (E4) |
| REQ-GOV-120 | Invite code one-time, tied to the email, consumed on first use | T | missing | P2 | No invites (E4) |
| REQ-GOV-121 | Resending an invite creates a new code and invalidates the old one | T | missing | P2 | No invites (E4) |
| REQ-GOV-122 | Invite to a user who already holds the role creates no duplicate account | T | missing | P2 | No invites (E4) |
| REQ-GOV-123 | Existing user invited with a higher role gets it immediately | T | missing | P2 | No roles (E4) |
| REQ-GOV-124 | Browser sign-in uses OIDC with PKCE, short-lived tokens, HTTPS-only cookies, CSRF protection | T | missing | P0 | No web app. Required by the web app shell (Top gap 6) |
| REQ-GOV-125 | Only users and groups assigned to the Entra enterprise app can sign in | R, T | missing | P3 | No Entra SSO (E5) |
| REQ-GOV-126 | Single-tenant deployment requires SSO for user sign-in | T | missing | P3 | No SSO (E5) |
| REQ-GOV-127 | Operator access to a dedicated deployment needs SSO with second factor, audited | T | missing | P3 | No operator access model (E5) |
| REQ-GOV-128 | SCIM authenticates with a token shown once at creation or rotation | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-129 | Rotating a SCIM token keeps the old one valid 24 hours; revoke stops it at once | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-130 | SCIM base URL uses the fixed API host and the connection-specific path | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-131 | SCIM accepts a user only if the email domain is configured, exact match | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-132 | SCIM refuses a user whose mail attribute is empty | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-133 | Refused SCIM pushes shown as "Sync needs attention" with the reason | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-134 | A SCIM push grants or removes no access by itself | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-135 | Inactive SCIM user is frozen and sessions end at once, record kept | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-136 | Deleted SCIM user is tombstoned, sessions end, record kept | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-137 | Removed SCIM user restored only by a fresh create | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-138 | SCIM accepts only the listed filters and returns an explicit error for others | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-139 | SCIM list responses default to 100 per page, maximum 200 | R | missing | P3 | No SCIM (E5) |
| REQ-GOV-140 | SCIM does not support bulk operations, sorting or password changes | R | missing | P3 | No SCIM (E5). A limit to keep when SCIM is built |
| REQ-GOV-141 | Sign-in enforcement off by default; enabling needs a reviewed comparison | R | missing | P3 | No directory sync (E5) |
| REQ-GOV-142 | Refuse enforcement when sync is unhealthy, no active user, or it would remove every admin | R | missing | P3 | No directory sync (E5) |
| REQ-GOV-143 | Refuse enforcement confirmation when the directory changed after the review | R | missing | P3 | No directory sync (E5) |
| REQ-GOV-144 | Keep enforcement on after a failed directory push | R | missing | P3 | No directory sync (E5) |
| REQ-GOV-145 | Turning enforcement off lets outside people sign in and resumes just-in-time creation | R | missing | P3 | No directory sync (E5) |
| REQ-GOV-146 | Two organization roles, Member and Admin; Admin includes every Member permission | R | missing | P1 | No roles or users table (E4) |
| REQ-GOV-147 | IdP groups mapped to Member or Admin through the product, not the admin UI | R | missing | P3 | No IdP groups (E5) |
| REQ-GOV-148 | Four organization roles: Org admin, Org member, Read-only member, Setup-only | T | missing | P2 | No roles (E4) |
| REQ-GOV-149 | Read-only member opens an investigation from its link and cannot run any | T | missing | P2 | No investigation links and no roles (E4) |
| REQ-GOV-150 | Setup-only user sets up integrations and cannot run investigations | T | missing | P2 | No roles (E4) |
| REQ-GOV-151 | User with several roles gets the union of their permissions | T | missing | P2 | No roles (E4) |
| REQ-GOV-152 | Users tab shows the highest effective role and its source | T | missing | P2 | No users UI (E4) |
| REQ-GOV-153 | User joining through the org email domain starts as Org member | T | missing | P2 | No domain join (E4) |
| REQ-GOV-154 | Group's Mapped role applies to each of its members | T | missing | P2 | No groups (E6) |
| REQ-GOV-155 | Group-derived role keeps applying until removal, group change or direct change | T | missing | P2 | No groups (E6) |
| REQ-GOV-156 | Refuse member removal or group deletion that leaves a restricted connection unusable | T | missing | P2 | No restricted connections (E7). Depends on E6 |
| REQ-GOV-157 | Refuse group deletion that would leave the organization without an Org admin | T | missing | P2 | No groups (E6) |
| REQ-GOV-158 | Deleting a group removes its members' group role, access and limits; irreversible | T | missing | P2 | No groups (E6) |
| REQ-GOV-159 | Resolve group linked to a team replaces the team's members, removing hand-added ones | R | missing | P2 | No teams (E6) |
| REQ-GOV-160 | A team takes at most one linked group per role; all from one source | R | missing | P2 | No teams (E6) |
| REQ-GOV-161 | Team admin cannot link a group that would remove their own Admin role | R | missing | P2 | No teams (E6) |
| REQ-GOV-162 | Organization-wide team cannot be linked to a group | R | missing | P2 | No teams (E6) |
| REQ-GOV-163 | Person in a linked team's Member and Admin groups has the Admin role | R | missing | P2 | No teams (E6) |
| REQ-GOV-164 | Removal from the Admin group only leaves the person as a Member | R | missing | P2 | No teams (E6) |
| REQ-GOV-165 | Deleting a source group removes people who were only in that group | R | missing | P2 | No teams (E6) |
| REQ-GOV-166 | Unlinking a team's last group removes all members; manual members then accepted | R | missing | P2 | No teams (E6) |
| REQ-GOV-167 | Team membership grants no access; sign-in and enforcement decide | R | missing | P2 | No teams (E6) |
| REQ-GOV-168 | On-call group member matched to a user by case-insensitive email | R | missing | P2 | No on-call sync (E9) |
| REQ-GOV-169 | Group with no matching members leaves the team unchanged | R | missing | P2 | No on-call sync (E9) |
| REQ-GOV-170 | Teams API accepts group bindings and emails; higher role wins on overlap | R | missing | P2 | No Teams API (E6) |
| REQ-GOV-171 | Teams API rejects unknown email with unknown_email and writes nothing | R | missing | P2 | No Teams API (E6) |
| REQ-GOV-172 | Teams API rejects writes containing a read-only section with unsupported_section | R | missing | P2 | No Teams API (E6) |
| REQ-GOV-173 | Teams API requires If-Match on PATCH and DELETE; 428 if missing, 412 if stale | R | missing | P2 | No Teams API (E6) |
| REQ-GOV-174 | Teams API returns 403 api_disabled on every endpoint until enabled | R | missing | P2 | No Teams API (E6) |
| REQ-GOV-175 | Teams API token acts with creator's roles; 403 when creator is not an admin | R | missing | P2 | No API tokens (E6, E7) |
| REQ-GOV-176 | Teams API names unique; duplicate create returns 409 with existing id | R | missing | P2 | No Teams API (E6) |
| REQ-GOV-177 | Teams API write rejects unknown request fields | R | missing | P2 | No Teams API (E6) |
| REQ-GOV-178 | Connection is either Open to all or Restricted to selected users, groups or accounts | T | missing | P2 | No connection model. Fixed endpoints only (agent/bin helpers) (E7) |
| REQ-GOV-179 | Restricted connection keeps at least one allowed entry; last removal makes it Open | T | missing | P2 | No connection model (E7) |
| REQ-GOV-180 | Access restriction applies per connection instance | T | missing | P2 | No connection model (E7) |
| REQ-GOV-181 | Web app investigation uses the signed-in user's connection access | T | missing | P2 | No web app (E4, E7) |
| REQ-GOV-182 | Mention or DM uses the sender's connection access | T | partial | P2 | Mentions are answered in incident channels (flow.py _handle_mention) with no access check. No DMs |
| REQ-GOV-183 | Auto-triggered Slack investigation uses the Chat service account's connection access | T | partial | P2 | Auto runs use the bot token (flow.py run_incident). No connection access check |
| REQ-GOV-184 | Worker uses its service account's connection access | T | missing | P2 | No Workers or service accounts (E7) |
| REQ-GOV-185 | API or MCP investigation uses the API key owner's connection access | T | missing | P2 | No API keys (E7) |
| REQ-GOV-186 | Investigation leaves out connections the user cannot use, and says so | T | missing | P2 | No access check. Agent sees every helper (agent/bin/cinipal-agent) (E7) |
| REQ-GOV-187 | Integrations page shows a lock on Restricted connections | T | missing | P2 | No integrations page (E7) |
| REQ-GOV-188 | Slack or Teams investigation results posted where it started, visible to all there | T | have | - | Root cause and fix proposal are posted in the incident channel (flow.py run_incident) |
| REQ-GOV-189 | Service account has role Member or Admin; Member is the default | T | missing | P2 | No service accounts (E7) |
| REQ-GOV-190 | Only an Admin service account receives every session from GET /v1/sessions | T | missing | P2 | No sessions API (E7) |
| REQ-GOV-191 | Service account authenticates with API keys only; no web sign-in | T | missing | P2 | No service accounts (E7) |
| REQ-GOV-192 | Only an Org admin creates or revokes service-account keys | T | missing | P2 | No keys (E7) |
| REQ-GOV-193 | Service-account key stops working when the account is disabled or deleted | T | missing | P2 | No keys (E7) |
| REQ-GOV-194 | Disabling an account rejects its keys without revoking them; re-enabling restores none revoked separately | T | missing | P2 | No keys (E7) |
| REQ-GOV-195 | Deleting an account needs its keys revoked first and the name typed | T | missing | P2 | No keys (E7) |
| REQ-GOV-196 | Key replaced by creating a new key before revoking the old one | T | missing | P2 | No keys (E7) |
| REQ-GOV-197 | Service-account activity view: sessions in last 7 days, status, role, export | T | missing | P2 | No activity view (E7) |
| REQ-GOV-198 | Service-account investigations count toward organization usage | T | missing | P2 | No metering (E8) |
| REQ-GOV-199 | Investigations started with a service-account key attributed to that account | T | missing | P2 | No keys (E7) |
| REQ-GOV-200 | Workers run under a Workers account and auto Slack runs under a Chat account by default | T | partial | P2 | Auto Slack runs use the bot user (flow.py run_incident). No Workers account (E7) |
| REQ-GOV-201 | Agent has its own identity; approved actions recorded against agent and approver | R | partial | P1 | Bot identity posts and the approver is recorded. The agent identity is not on the action (flow.py) |
| REQ-GOV-202 | Personal or MCP key acts as the owning user with that user's current role | T | missing | P2 | No keys (E7) |
| REQ-GOV-203 | Key restricted to the organization it was created in | T | missing | P2 | No keys (E7) |
| REQ-GOV-204 | Revoked or missing key returns 401; insufficient role returns 403 | T | missing | P1 | No API auth. The demo fix endpoint returns 400 for missing headers (demo/app/faults.py fix). Add with the API layer (E4) |
| REQ-GOV-205 | Read-only members and Setup-only users cannot create personal or MCP keys | T | missing | P2 | No roles or keys (E7) |
| REQ-GOV-206 | Resolve REST API investigation only with a personal token; organization token gets 401 | R | missing | P2 | No REST API (E7) |
| REQ-GOV-207 | Satellite list endpoint needs a token whose creator holds the admin role | R | missing | P3 | No Satellite (E5) |
| REQ-GOV-208 | API token shown once and revocable by an admin at any time | R | missing | P1 | No API tokens. Secrets only in .env (E7) |
| REQ-GOV-209 | REST API token limited to 120 requests per minute | R | missing | P2 | No REST API (E7) |
| REQ-GOV-210 | MCP connection supports OAuth and key access; OAuth returns 403 when disabled | T | missing | P2 | No MCP server (E7) |
| REQ-GOV-211 | Member role or higher for Sessions and Knowledge APIs; Admin for event logs | T | missing | P1 | No roles. /events and /admin/audit are unauthenticated (E4) |
| REQ-GOV-212 | Follow-up requires the requester to own the session | T | missing | P1 | Any channel member can @mention and continue the incident's session (flow.py on_mention). No ownership check (E4) |
| REQ-GOV-213 | Follow-up on someone else's or a failed investigation runs in the requester's own copy | T | missing | P2 | No "Send in new session" (E4) |
| REQ-GOV-214 | Meter each new investigation in credits, classed Human, Auto or Worker triggered | T | missing | P1 | No metering. run_incident and on_mention are the hook points (E8) |
| REQ-GOV-215 | Follow-up to an existing investigation is not metered again | T | missing | P1 | No metering (E8) |
| REQ-GOV-216 | Check org limit and member or account limit before a new investigation; both need headroom | T | missing | P1 | No limits (E8) |
| REQ-GOV-217 | Running investigation never stopped because a limit was reached | T | missing | P1 | No limits. Only time caps stop turns (agent.py TIMEOUT). Keep it that way when limits land (E8) |
| REQ-GOV-218 | Per-member limits counted independently, with no shared pool | T | missing | P2 | No limits (E8) |
| REQ-GOV-219 | Count against a member only investigations that person started | T | missing | P2 | No limits (E8) |
| REQ-GOV-220 | Effective member limit: personal, then lowest group, group default, org default | T | missing | P2 | No limits or groups (E8) |
| REQ-GOV-221 | Per-service-account limits for runs with that account's keys | T | missing | P2 | No service accounts (E8) |
| REQ-GOV-222 | Worker mode has daily and monthly cycle limits; both need headroom | T | missing | P2 | No Workers (E8) |
| REQ-GOV-223 | Single Worker can have its own daily and cycle limit, clearable | T | missing | P2 | No Workers (E8) |
| REQ-GOV-224 | Daily limits reset daily and cycle limits monthly, in the limit's time zone | T | missing | P2 | No limits (E8) |
| REQ-GOV-225 | Organization-wide ceiling limits cannot be set above the ceiling or to Unlimited | T | missing | P2 | No limits (E8) |
| REQ-GOV-226 | Usage alert emails at thresholds, one per threshold per window | T | missing | P2 | No email (E8) |
| REQ-GOV-227 | Changing a limit does not reset current usage | T | missing | P2 | No limits (E8) |
| REQ-GOV-228 | A limit of 0 blocks all new covered usage | T | missing | P2 | No limits (E8) |
| REQ-GOV-229 | Warn before a custom limit below current usage takes effect; block new investigations | T | missing | P2 | No limits (E8) |
| REQ-GOV-230 | Follow-ups and reads of past investigations stay available at the limit | T | missing | P2 | No limits (E8) |
| REQ-GOV-231 | If limits cannot be read, the investigation runs and no limit is reported | T | missing | P2 | No limits (E8) |
| REQ-GOV-232 | Worker warns the channel near a limit, explains blocks, picks up increases while running | T | missing | P2 | No Workers (E8) |
| REQ-GOV-233 | Recurring Worker schedule more than daily expires 12 hours to 3 days after first run | T | missing | P2 | No schedules (E12). Tasks and automations are P2 |
| REQ-GOV-234 | Recurring schedules daily or less often, and one-time schedules, do not expire | T | missing | P2 | No schedules (E12) |
| REQ-GOV-235 | Editing a schedule restarts its expiry lifetime | T | missing | P2 | No schedules (E12) |
| REQ-GOV-236 | Resolve credit cap pauses automated work at the monthly ceiling | R | missing | P2 | No credit caps (E8) |
| REQ-GOV-237 | Credit cap does not block manual work unless Block manual work is set | R | missing | P2 | No credit caps (E8) |
| REQ-GOV-238 | Resolve on-call paging continues when any cap is reached | R | missing | P2 | No paging (E9). Keep paging outside the cap check (E8) |
| REQ-GOV-239 | Automatic work runs only while both organization and team caps are under limit | R | missing | P2 | No caps or teams (E8) |
| REQ-GOV-240 | Usage without a team attributed to the organization team, with its own cap | R | missing | P2 | No teams or caps (E8) |
| REQ-GOV-241 | Incidents attributed to the organization team; only that cap or the org cap can block them | R | missing | P2 | No teams or caps (E8) |
| REQ-GOV-242 | Cap notifications at set percentages and at 100% to one Slack channel | R | missing | P2 | No caps. The Slack post pattern exists (flow.py post) (E8) |
| REQ-GOV-243 | Rate limits kept separate from credit caps | R | missing | P2 | No caps or rate limits (E8) |
| REQ-GOV-244 | Scheduled runs pause at cap; manual Run now continues unless Block manual work is set | R | missing | P2 | No schedules or caps (E8) |
| REQ-GOV-245 | Billing visible to organization admins only | R | missing | P3 | No billing or web app (E8) |
| REQ-GOV-246 | Agent escalates a page when unsure about impact, blast radius or the action | R | missing | P2 | No paging integration (E9) |
| REQ-GOV-247 | Agent closes a page only when it can cite evidence | R | missing | P2 | No paging (E9) |
| REQ-GOV-248 | Agent escalates a page when a close fails in the paging tool | R | missing | P2 | No paging (E9) |
| REQ-GOV-249 | Agent does not close a page on criteria that changed during its investigation | R | missing | P2 | No paging or criteria (E9) |
| REQ-GOV-250 | Resolve does not change an acknowledged, resolved or reassigned page | R | missing | P2 | No paging (E9) |
| REQ-GOV-251 | Page moves to the next escalation level when the decision timeout passes | R | missing | P2 | No paging (E9) |
| REQ-GOV-252 | Failed investigation start writes nothing to the page; the timeout moves it on | R | missing | P2 | No paging (E9) |
| REQ-GOV-253 | Trust-building mode records "Would close" and "Would escalate" without changing the tool | R | partial | P2 | fix_proposed records an allowed flag and changes nothing (flow.py run_incident). No paging modes (E9) |
| REQ-GOV-254 | Alert that does not page through a connected paging tool is not handled | R | missing | P2 | Every Grafana alert is handled (standin/app.py). Add a paging-only filter (E9) |
| REQ-GOV-255 | Plain-language reason for each close or escalation, shown in the alert thread | R | partial | P2 | The root-cause "Why" is shown in the incident channel (messages.py root_cause_message). No close or escalate action (E9) |
| REQ-GOV-256 | A person can take a team off Resolve paging at any time | R | missing | P2 | No paging or teams (E9) |
| REQ-GOV-257 | Tool permissions enforced in code before every execution, not by prompt | R | partial | P0 | The fix table and plan are in code (messages.py fix_plan). No permission check before execute (flow.py execute). The agent CLI allowlist is code (agent/bin/cinipal-agent) |
| REQ-GOV-258 | Agent cannot approve its own actions, change permissions or skip a required approval | R | have | - | The agent has no write tool: allowedTools is cinipal-logs, cinipal-metrics and /kb only (agent/bin/cinipal-agent). A fix runs only after an Approve click (flow.py execute) |
| REQ-GOV-259 | Same action request under the same settings gets the same permission decision | R | have | - | fix_plan is a pure function of FIX_ACTIONS and the proposal (messages.py:150). Must hold once the policy engine exists |
| REQ-GOV-260 | Deterministic guardrails an admin can use to block auto-execution of any action | R | partial | P1 | Removing an entry from FIX_ACTIONS blocks an action, but needs a code change. No admin setting (Top gap 14) |
| REQ-GOV-261 | Guardrails scoped by alert type and team | R | missing | P2 | No guardrails or teams (E9) |
| REQ-GOV-262 | Investigation or action interrogable after the fact: what the agent saw and why | R | partial | P1 | Events and agent session volumes are kept. No query view (events.jsonl, cinipal-agent-state volumes) (Top gap 16) |
| REQ-GOV-263 | External change recorded with its outcome even when it fails | R | partial | P0 | fix_executed records http_status on failure. No outcome enum. Nothing recorded if the call never reached orders-sync beyond an error event (flow.py execute) |
| REQ-GOV-264 | Confidence High, Medium or Low on each root cause; Low described as needing human confirmation | T | partial | P1 | Confidence is shown (messages.py:224) but Low has no "needs human confirmation" wording |
| REQ-GOV-265 | Customization instructions cannot override security guardrails or evidence rules | T | missing | P2 | No customization layer. Prompts are repo files only (E9) |
| REQ-GOV-266 | Worker shows the evidence behind a proposed action, including when it would make things worse | T | partial | P1 | Evidence is shown in the root-cause message. No "would make worse" field in agent/schema-investigate.json |
| REQ-GOV-267 | Worker stops proactive work when asked and keeps answering direct mentions | T | missing | P2 | No proactive mode (E9) |
| REQ-GOV-268 | Alert Worker assesses each alert as Address Now, Address Soon or Alert Needs Update | T | missing | P2 | No alert assessment (E9) |
| REQ-GOV-269 | Alert Worker answers a repeated fire once in full and links duplicates | T | partial | P2 | standin/app.py dedupes a firing alert by fingerprint while its incident is open. Duplicates are not linked or assessed |
| REQ-GOV-270 | Worker pages people or changes routing only with write access and policy allowing it | T | missing | P2 | No paging or routing (E9) |
| REQ-GOV-271 | Worker instructions are the only layer that changes when a Worker acts | T | partial | P2 | Prompt files are the only instruction layer (agent/prompt-*.md). No per-customer layer (E9) |
| REQ-GOV-272 | Worker arrival message includes a control to stop proactive mode | T | missing | P2 | No proactive mode (E9) |
| REQ-GOV-273 | Telemetry queries read-only, with duration checks and a cap on indices searched | T | partial | P1 | Helpers are read-only with a 20 s curl timeout and 1000-row cap (agent/bin/cinipal-logs, cinipal-metrics). No index-count cap (E10) |
| REQ-GOV-274 | Athena queries only SELECT, SHOW, DESCRIBE, EXPLAIN; 60 s; 100 GB; 1000 rows | R | n/a | - | No Athena. Applies to any SQL-like source; the pattern is REQ-GOV-273 (E10) |
| REQ-GOV-275 | Connector refuses to start when its redaction rules file is invalid or unreadable | T | missing | P2 | Redaction is code constants (connector/app/messages.py). No rules file (E10) |
| REQ-GOV-276 | Refuse to forward a response a redaction rule covers when it cannot be redacted safely | T | partial | P1 | redact() always runs (messages.py), but a failed redaction is not refused (E10) |
| REQ-GOV-277 | Outbound HTTP only to allowlisted domains when the allowlist is set | R | partial | P2 | Agent denies curl and wget (agent/bin/cinipal-agent deny list). No domain allowlist for connectors (E10) |
| REQ-GOV-278 | Remediation runs only when policy is Ask first or Always allow, never Blocked | T | partial | P0 | Fixes always need Approve. No policy values, so Blocked means not in FIX_ACTIONS (messages.py) |
| REQ-GOV-279 | Automation runs in order: coordination, investigation, action; remediation only where cause proven and reversible | T | partial | P2 | Order investigate, approve, fix, verify, runbook exists (flow.py). No reversibility check. Vendor statement |
| REQ-GOV-280 | Self-healing limited to fixes the team chose; out-of-scope changes go to normal review | T | partial | P1 | Out-of-table actions get no buttons and go to a person (messages.py fix_plan). No team-chosen scope (E9) |
| REQ-GOV-281 | Organization starts read-only; remediation added later behind approval policies | T | partial | P1 | Only Approve-gated fixes exist. No read-only mode setting (flow.py) |
| REQ-GOV-282 | Access starts read-only and does only what the team allows | R | partial | P1 | Agent is read-only (agent/bin/cinipal-agent). No team allowlist (E9) |
| REQ-GOV-283 | Read tools never change state in an integration | R, T | have | - | cinipal-logs and cinipal-metrics query Loki and Prometheus only. KB mounted read-only (agent/bin/) |
| REQ-GOV-284 | Humans stay in the decision seat; agent proposes, people approve high-impact changes | T | have | - | Approve click required before any fix (flow.py on_click, execute) |
| REQ-GOV-285 | Worker recommendations recorded as suggestions unless an approved action exists | T | have | - | Root cause posted as text. A fix runs only with an approved proposal (flow.py) |
| REQ-GOV-286 | Person in the approval path for any write tool set to Needs approval | R | have | - | Every fix needs an Approve click (flow.py on_click). Only one permission value exists |
| REQ-GOV-287 | Escalation policy's human level stays ahead of the agent's fallback | R | missing | P2 | No escalation policies. Depends on paging (E9) |
| REQ-GOV-288 | Person stops proactive work and clears active schedules | T | missing | P2 | No proactive work or schedules (E9) |
| REQ-GOV-289 | Person dismisses an action, status recorded as Dismissed | T | partial | P1 | Deny records fix_denied with status "denied", not "dismissed" (flow.py on_click) |
