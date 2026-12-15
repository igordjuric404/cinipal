# Gap map: Interfaces, APIs and surfaces

Source: `docs/product/spec/06-interfaces-apis.md`, Part D (305 requirements). Each requirement was checked against the repo as it is on `main`: `connector/app/*.py`, `standin/app.py`, `demo/app/main.py`, `agent/bin/*`, `agent/*.md`, `agent/schema-*.json`, `slack/*.manifest.yaml`, `docs/slack-message-design.md`, `kb/`.

Status: `have` = Cinipal does it today. `partial` = some of it exists. `missing`. `n/a` = does not apply to Cinipal (reason in the row).
Priority follows the brief: P0 platform base, P1 core parity, P2 differentiators, P3 enterprise and commercial. Priority is `-` for `have` and `n/a`.

## Summary

| Status | P0 | P1 | P2 | P3 | Not applicable (`-`) | Total |
|---|---:|---:|---:|---:|---:|---:|
| have | - | - | - | - | 3 | 3 |
| partial | 6 | 35 | 11 | 1 | - | 53 |
| missing | 2 | 64 | 138 | 39 | - | 243 |
| n/a | - | - | - | - | 6 | 6 |
| **Total** | **8** | **99** | **149** | **40** | **9** | **305** |

By area (status counts):

| Area | Reqs | have | partial | missing | n/a |
|---|---:|---:|---:|---:|---:|
| WEB (web app) | 55 | - | 8 | 47 | - |
| SLK (Slack) | 47 | 1 | 21 | 23 | 2 |
| TMS (Teams) | 30 | - | - | 30 | - |
| MCP | 30 | - | 1 | 28 | 1 |
| API | 71 | - | 9 | 61 | 1 |
| PLG (plugins) | 15 | - | 1 | 14 | - |
| ADM (admin, policy) | 42 | 2 | 8 | 31 | 1 |
| CLI | 6 | - | - | 5 | 1 |
| GEN (both) | 9 | - | 5 | 4 | - |

Reading the numbers: the nearest existing pieces are the Slack investigate and ask flow, the approval card with a fixed action table, the event log, the KB with runbook drafts, and the alert webhook. Almost all of the product surface (web app, API, MCP, Teams, policy UI, identity) is not built. The 8 P0 items are the policy and approval base and the auth base that everything else sits on.

## Top gaps

Build order: each item depends on the ones above it.

1. **State store and API auth (P0).** Add a Postgres service to the root compose for proposals, investigations, audit, policy, feedback. Add API keys (Bearer), roles (admin, member, read-only) and service accounts that cannot approve, enforced by a FastAPI dependency on `connector/` and on the stand-in `/alert`. Covers REQ-API-004..006, REQ-API-071, REQ-MCP-002, REQ-SLK-046, REQ-ADM-022.
2. **Approvals that survive restart and expire (P0/P1).** Replace the in-memory `proposals` dict in `connector/app/flow.py` with rows in the state store. Add `expires_at` (one hour), write `action_expired`, and re-check permission before the run. Covers REQ-ADM-014, REQ-ADM-015, REQ-ADM-021.
3. **Policy engine (P0).** Per-tool setting Blocked, Needs approval or Always allow, at org, team and task level, in a `tool_permissions` table. Check it at proposal, click and execute in `flow.py`. Confirm an Always allow change. Reads default to Always allow. Covers REQ-WEB-052, REQ-ADM-009, REQ-ADM-010, REQ-ADM-019, REQ-ADM-020, REQ-SLK-017, REQ-GEN-004.
4. **Tool registry and broker (P0/P1).** Replace the hard-coded `FIX_ACTIONS` in `connector/app/messages.py` with a registry: name, read or write kind, JSON schema, endpoint, timeout, credential reference. The agent calls tools only through the connector, so credentials never enter `agent/`. Covers REQ-MCP-023..026.
5. **Generic alert ingestion (P1).** Turn `standin/app.py POST /alert` into one ingest path: bearer token, a template that renders `{id, time, action: fire|warn|resolve}`, and rejection of template output that lacks a field. Grafana becomes one template. Covers REQ-API-067, REQ-API-068, REQ-API-069, REQ-WEB-054.
6. **Investigation object and API (P1).** An investigations table with status, `isComplete`, MTTR fields and report versions. Add `POST /v1/investigations` (one of `source` or `alertId`, 202), `GET` by id, and list with cursor and label filters, in a new `api/` service (FastAPI, as in the connector). Covers REQ-API-034..038, REQ-MCP-005, REQ-MCP-014..017, REQ-GEN-009.
7. **Structured hypotheses and citations (P1).** Extend `agent/schema-investigate.json` and `agent/prompt-investigate.md` with theories, evidence ids and per-theory confidence. `e2e/` and `agent/fixtures/` are locked (`e2e/LOCK.sha256`), so decide the lock change before editing the schema. Covers REQ-WEB-002, REQ-WEB-003 (in part), REQ-SLK-035.
8. **Feedback capture (P1, cheap, early).** Thumbs buttons on the root cause and ask messages in `connector/app/messages.py`, stored in a `feedback` table, shown in the web app. Covers REQ-SLK-013, REQ-GEN-006, REQ-WEB-051, REQ-SLK-039 (in part).
9. **Audit log as the system of record (P1).** Write one `audit_events` row per action with actor, action, outcome and origin, next to `events.jsonl`. Add a read endpoint with a 24 h default, a 7-day cap, `end_before` paging and CSV export. Covers REQ-API-039..043, REQ-ADM-013, REQ-GEN-005, REQ-WEB-020.
10. **Web app shell (P1).** A new `web/` folder behind the auth from item 1: sidebar, investigation view (evidence, theories, report), Actions page with Policies and Activity tabs (admin only). Covers REQ-WEB-001..003, REQ-WEB-019, REQ-GEN-003.
11. **Slack entry points (P1).** `@Cinipal /rca` in an alert thread; ask replies that use the Slack thread history, not only the channel session; wildcard channel patterns in `flow.py on_channel_created`; a link to the investigation in replies. Covers REQ-SLK-003..005, REQ-SLK-007, REQ-SLK-033, REQ-GEN-002.
12. **Alert-channel watch and verdicts (P1).** Watch alert channels, not only the `inc-` prefix; add a `verdict` (Address Now, Address Soon, Alert Needs Update) to the schema; add channel types Alert, Change event, General. Covers REQ-SLK-006, REQ-SLK-034, REQ-ADM-041.
13. **Approval in the web app and approver identity (P1).** Show the same approval card in the web app; map the Slack user to a linked account before an approval counts; keep bots refused. Covers REQ-SLK-038, REQ-GEN-004 (web part), REQ-SLK-014.
14. **Metering and limits (P1).** Generalise `connector/app/judge.py decide()` to investigations: check limits before a new run, do not meter follow-ups, never stop a running one, reset per cycle in a configured timezone (today it is UTC per day, judge only). Covers REQ-ADM-026..030.
15. **MCP server (P1).** Serve `ask`, `start_investigation`, `get_investigation`, `list_investigations` and `submit_feedback` over stateless Streamable HTTP on the item 6 API, with keys from item 1. Covers REQ-MCP-001, REQ-MCP-003, REQ-MCP-012, REQ-MCP-017, REQ-MCP-018.
16. **Skills and memories with approval (P1).** Skills as `skill-name/SKILL.md` in the KB volume (`connector/app/kb.py`). Memories reuse the runbook draft flow (`connector/app/runbook.py`) with Approve and Reject, and load at the next investigation. Covers REQ-WEB-024, REQ-WEB-026, REQ-SLK-040, REQ-API-026, REQ-WEB-037.
17. **MCP client and integration health (P1).** `connector/app/mcp_client.py`: `tools/list` on connect and on a timer, read or write from hints (write when unsure), allowlist, 30 s default timeout, unhealthy on an empty list. Covers REQ-MCP-021..027, REQ-WEB-040, REQ-WEB-041.
18. **GitHub integration, approved as the approver (P1).** Needed before `apply-fix` (REQ-PLG-007) and the GitHub approval rule (REQ-ADM-017). Depends on items 1, 2, 3 and 17.

## Epics

| # | Epic | Goal | REQ ids | Depends on | Size |
|---|---|---|---|---|---|
| E1 | Platform base: API and web auth, roles, token limits | Keys, roles, service accounts, token rate limits, state store access | ADM-034, API-004..006, API-011, API-033, API-071, MCP-002, MCP-010..012, MCP-018, SLK-024 (have), SLK-046 | none | L |
| E2 | Policy engine and approvals | Per-tool permission levels, approval expiry, re-check before run, Always allow rules | ADM-009..010, ADM-014..017, ADM-019..025, GEN-004, SLK-014, SLK-017, SLK-038, WEB-052 | E1, E5 | L |
| E3 | Tool registry, MCP client and integration health | Registry replaces the fixed table; MCP client; health badges | MCP-021..030, WEB-035, WEB-039..041 | E1 | L |
| E4 | Alert ingestion, triage and verdicts | Generic webhook, templates, triage thread, alert-channel verdicts, channel types | ADM-041..042, API-067..069, SLK-006..007, SLK-034..036, SLK-042, WEB-004, WEB-043..044, WEB-054 | E1, E5 | M |
| E5 | Investigation runtime, API, MCP server and coding-agent surfaces | Investigation object, endpoints, MCP server, streaming, modes, plugin packaging | API-001..003, API-007..010, API-012..019, API-030, API-034..038, API-070 (n/a), GEN-009, MCP-001, MCP-003..009, MCP-013..017, PLG-001..015, WEB-009..011 | E1 | L |
| E6 | Web app | Shell, investigation view, composer, navigation, Actions page, apps, issues | WEB-001..003, WEB-006..008, WEB-012, WEB-014..019, WEB-046..050 | E1, E5 | XL |
| E7 | Slack chat surfaces | Mentions, /rca, thread context, channel rules, slash commands, CLI replies | CLI-001..002, CLI-005..006, GEN-001..003, GEN-007..008, SLK-001..005, SLK-008..012, SLK-015, SLK-018..023, SLK-033, SLK-041 (n/a), SLK-043..045, SLK-047 (n/a), WEB-005, WEB-036, WEB-055 | E4, E5 | M |
| E8 | Microsoft Teams | Teams install, commands, channel rules, Teams Workers and triggers | CLI-003..004, TMS-001..030 | E7, E12 | L |
| E9 | Knowledge, skills, memories and feedback | Knowledge API, skills, memories with approval, thumbs feedback | API-020..027, GEN-006, SLK-013, SLK-039..040, WEB-021..026, WEB-037, WEB-045, WEB-051 | E1, E6 | M |
| E10 | Audit log, metering, limits and analytics | Audit API and export, retention, usage limits, analytics page | ADM-013, ADM-018, ADM-026..033, API-028..029, API-039..047, GEN-005, WEB-020, WEB-038 | E1, E2 | M |
| E11 | Workers, tasks and triggers | Persistent Workers, scheduled and event tasks, channel and message triggers | MCP-019..020, SLK-016, SLK-025..032, SLK-037, WEB-013, WEB-027..034 | E5, E7 | L |
| E12 | Org model and enterprise identity | Teams and groups, SCIM, SSO, sign-in enforcement, Teams API, gateway for satellites | ADM-001..008, ADM-011..012, ADM-035..040, API-031..032, API-048..066, WEB-042, WEB-053 | E1, E10 | XL |

Sizes: S = a few days, M = a sprint, L = several sprints, XL = a quarter or more, one person. Priorities: E1, E2 and E3 are P0/P1. E8, E11 and E12 are mostly P2/P3. E5 holds plugin packaging (P3).

## Full table

One row per requirement, in spec order. Status and priority use the values above. The notes give the Cinipal file, or what to build.

| REQ id | requirement (short) | R/T | status | prio | notes / Cinipal file or what to build |
|---|---|---|---|---|---|
| REQ-WEB-001 | Investigations and Alerts tabs; manual start from Alerts tab | R | missing | P1 | No web app. Only Slack channels exist (connector/app/main.py). Needs the web shell (P0) first. |
| REQ-WEB-002 | Investigation view: theories, evidence trail, report with citations | R | partial | P1 | Evidence and ruled_out come back in the investigate result and go to events.jsonl (flow.py root_cause_posted). No web view, no theories model. |
| REQ-WEB-003 | Steer, @-mention, reinvestigate, thumbs controls on investigation | R | partial | P1 | Only @-mention exists, and only as ask in incident channels (flow.py on_mention). No steer, reinvestigate or thumbs. |
| REQ-WEB-004 | Triage thread with Continue Investigation escalation button | R | missing | P1 | No triage mode. Every prefix channel gets investigate at channel_created (flow.py on_channel_created). |
| REQ-WEB-005 | Go-deeper reply in triage continues as chat, not deep investigation | R | missing | P2 | Depends on triage (WEB-004). Nearest is the ask turn in an incident channel. |
| REQ-WEB-006 | Deep Investigation button in chat; /rca escalates a standalone chat | R | missing | P1 | No standalone chat session. Needs a chat session type (see GEN-001). |
| REQ-WEB-007 | Composer takes free text or pasted incident; extracts entities and time window | T | missing | P1 | No composer. Incidents start only from a Grafana alert via standin/app.py POST /alert. |
| REQ-WEB-008 | Time control with date, time, timezone; use-current-time; timezone prompt | T | missing | P2 | No time-range input anywhere. Depends on WEB-007. |
| REQ-WEB-009 | Depth selector beside send, labels set per organization | T | missing | P2 | No depth modes. One fixed prompt and schema per turn (agent/prompt-*.md). |
| REQ-WEB-010 | Stop control while running; keep stopped chain and run time | T | missing | P2 | No user stop. Only the 300 s turn timeout (connector/app/agent.py TIMEOUT). |
| REQ-WEB-011 | Send a follow-up in the same thread after a stop | T | missing | P2 | Depends on stop (WEB-010) and a chat session model. |
| REQ-WEB-012 | Send in new session on another person's or failed investigation | T | missing | P2 | No per-user investigation ownership. Sessions are keyed by channel (flow.py sessions). |
| REQ-WEB-013 | Collaborate with Worker hands investigation to a Worker | T | missing | P2 | No Worker concept. Fold into the Workers and tasks epic (E11). |
| REQ-WEB-014 | Static visuals; expand, zoom, Escape to close | T | missing | P2 | No charts or diagrams in output. Output is text and Slack blocks (connector/app/messages.py). |
| REQ-WEB-015 | Inline request-analysis diagram for cross-service traces | T | missing | P2 | No trace queries. Tempo runs in grafana/otel-lgtm but no agent helper reads it (agent/bin has logs and metrics only). |
| REQ-WEB-016 | Cmd-K search: investigations, integrations, Workers with live status | T | missing | P2 | No web app and no search index. |
| REQ-WEB-017 | Left rail for sessions, integrations, settings; pinned Workers with status | T | missing | P2 | No web app navigation. |
| REQ-WEB-018 | Settings: personalization, channels, actions, usage, keys, MCP, connectors | T | missing | P1 | No settings UI. Config is .env only (CLAUDE.md Gotchas). |
| REQ-WEB-019 | Actions page with Policies and Activity tabs, admin-only | T | missing | P1 | No policy store or UI. The fix list is hard-coded (connector/app/messages.py FIX_ACTIONS). |
| REQ-WEB-020 | Activity tab: columns, status and requester filters, 90-day range, CSV | T | partial | P1 | Fix calls at GET /admin/audit (demo/app/main.py) and events at GET :8070/events. No filters, no range, no export. |
| REQ-WEB-021 | Knowledge Bank opens on Wiki; Memories, Uploaded docs, Skills tabs | T | partial | P1 | KB markdown in kb/ (services, runbooks, incidents), seeded by connector/app/kb.py. No web view, memories, uploads or skills. |
| REQ-WEB-022 | KB search matches names, folder paths, summaries; not full text | T | missing | P2 | No KB search UI or index. The agent reads KB files only through Read(//kb/**). |
| REQ-WEB-023 | Wiki view-only; comments on a page or on a quoted passage | T | missing | P2 | No wiki. Runbook drafts are the only KB writes (connector/app/runbook.py). |
| REQ-WEB-024 | Skills saved as skill-name/SKILL.md, used from next investigation | T | missing | P1 | No skills loader. Prompts are fixed files (agent/prompt-investigate.md). |
| REQ-WEB-025 | Uploaded docs with Source column and Publishing state | T | missing | P2 | No upload feature. |
| REQ-WEB-026 | Memories: Approve, Reject, Download; related investigation for approved | T | partial | P1 | Runbook drafts have Approve, Edit, Discard in Slack (connector/app/runbook.py). No memories, reject, download or web view. |
| REQ-WEB-027 | Workers fleet table with status and filters | T | missing | P2 | No Workers. |
| REQ-WEB-028 | Hide stopped Workers unless the user asks to see them | T | missing | P2 | No Workers. |
| REQ-WEB-029 | Worker deploy flow: location, type, instructions up to 5,000 characters | T | missing | P2 | No Workers. Same instruction limit reusable from SLK-029. |
| REQ-WEB-030 | Shared web Worker name at most 80 characters | T | missing | P3 | Product-specific limit. Applies only if Workers are built. |
| REQ-WEB-031 | Edit Worker: rename, type, instructions, schedules; delete by typing name | T | missing | P2 | No Workers. |
| REQ-WEB-032 | Worker detail: scratchpad, activity feed, private chat, schedules | T | partial | P2 | events.jsonl is a per-incident activity feed (connector/app/eventlog.py). No scratchpad, schedules or private chat. |
| REQ-WEB-033 | Worker activity feed accepts messages; Slack Workers keep them in feed | T | missing | P2 | No Workers. |
| REQ-WEB-034 | Worker Impact panel: hours saved and downtime averted, month over month | T | missing | P2 | Stand-in stores open and resolve times (standin/app.py) as raw input. No model or panel. |
| REQ-WEB-035 | Disabled deploy state with tooltip naming the missing integration | T | missing | P2 | No deploy gating. make preflight checks tokens only. |
| REQ-WEB-036 | Channel management: every active Slack channel, per-channel settings and instructions | T | missing | P2 | No channel settings. Connector keeps channel names only (flow.py on_channel_created). |
| REQ-WEB-037 | Personal instructions applied to every investigation in Slack and web | T | missing | P1 | No user or org instructions. Prompts are fixed files in agent/. |
| REQ-WEB-038 | Analytics page: usage over time, sessions by origin, CSV export | T | missing | P2 | No analytics. Events are per incident only. |
| REQ-WEB-039 | Connectors and Processors tabs: deploy commands, certificate and connection status | T | missing | P2 | No connector registry. Only the Cinipal connector and stand-in are deployed. |
| REQ-WEB-040 | Connection-health badge per integration; test query from settings | T | partial | P1 | connector /healthz (connector/app/main.py) and make preflight check Slack. No per-integration badge or test query. |
| REQ-WEB-041 | Integration tiles with counts; click shows each connection's health check | T | missing | P2 | No integration registry or tiles. |
| REQ-WEB-042 | Team Knowledge with Knowledge and Configuration sections | R | missing | P2 | No teams concept. |
| REQ-WEB-043 | Alert filters: condition builder with live match count, Save | R | missing | P2 | No alert filters. Standin opens an incident for every firing alert (standin/app.py). |
| REQ-WEB-044 | Alert filter moves are pending until Review and apply | R | missing | P2 | No alert filters. |
| REQ-WEB-045 | Skills page: Add, template and GitHub import, New Skill, usage heatmap | R | missing | P1 | No skills. Heatmap is a detail for later. |
| REQ-WEB-046 | Published apps: New from template or dashboard, publish, share link, pin | R | missing | P2 | Only one fixed Grafana dashboard link (connector/app/messages.py DASHBOARD_PATH). |
| REQ-WEB-047 | App update creates a new version; owner can roll back | R | missing | P2 | No app versions. |
| REQ-WEB-048 | Issues in the sidebar filtered by team; issue workflow tasks | R | missing | P2 | No issues model. |
| REQ-WEB-049 | Chats with Me or Org ownership, pin to team, star, rename | R | missing | P2 | No chats outside incident channels. |
| REQ-WEB-050 | Home activity list of team-pinned and starred chats | R | missing | P2 | No home page. |
| REQ-WEB-051 | Analytics > Feedback lists thumbs up and down per investigation | R | missing | P1 | No feedback capture (see GEN-006). |
| REQ-WEB-052 | Tool permission Blocked, Needs approval, Always allow; org, team and task override | R | partial | P0 | Implicit two states: the six fix actions need Approve, unlisted actions get no button (messages.py FIX_ACTIONS). Read tools always allowed in the agent (cinipal-agent). No levels or overrides. |
| REQ-WEB-053 | Team members added by hand or linked to a group, with removal warning | R | missing | P2 | No teams or members. |
| REQ-WEB-054 | Incident Channels: Create webhook action; token shown once | R | missing | P1 | Standin POST /alert has no token check (standin/app.py). No token issuance. |
| REQ-WEB-055 | Slack-started sessions show sender, channel, instruction status in web chat | T | missing | P2 | No web chat. |
| REQ-SLK-001 | Named app; Slack OAuth with 29 bot scopes and 1 user scope | R | partial | P1 | slack/cinipal.manifest.yaml has 15 bot scopes and no user scope. No OAuth install flow. |
| REQ-SLK-002 | Request channels:join by default; keep working when declined via manual invite | R | partial | P1 | conversations_join in flow.py join(). A declined join has no manual-invite path. |
| REQ-SLK-003 | Reply to every @mention in a joined channel and link the investigation | R | partial | P1 | on_mention answers only in incident channels (flow.py); other channels get a fixed reply. No investigation link. |
| REQ-SLK-004 | Keep thread context for follow-up @mention replies | R | partial | P1 | ask resumes the channel's investigate session (flow.py answer_question), not the Slack thread history. |
| REQ-SLK-005 | @Cinipal /rca in an alert thread starts an on-demand investigation | R | missing | P1 | No /rca. Ask answers from the existing session only. |
| REQ-SLK-006 | Three channel types: Alert, Change event, General | R | missing | P2 | Every prefix channel gets investigate. No channel types. |
| REQ-SLK-007 | Channel match by wildcard pattern, or by auto-join webhook | R | partial | P1 | Prefix match on channel name (flow.py on_channel_created, startswith). No wildcards, no auto-join webhook. |
| REQ-SLK-008 | Incident settings: proactive insights, catch-up summary, auto-pin summary | R | missing | P2 | No proactive posts. Pins are used only for the judge start message (judge.py pins_add). |
| REQ-SLK-009 | Stop proactive posts on "stop"; resume on "chime in again" | R | missing | P2 | No proactive posts. |
| REQ-SLK-010 | Resume channel updates button after 96 hours of silence | R | missing | P2 | No proactive posts to resume. |
| REQ-SLK-011 | Read only joined channels and linked conversations asked about | R | partial | P1 | Connector reads its joined incident channels (flow.py run_incident, wait_for_alert). No linked-conversation rule. |
| REQ-SLK-012 | /resolve list-channels returns the monitored alert channels | R | missing | P2 | No slash commands. Duplicates CLI-001. |
| REQ-SLK-013 | Thumbs up and thumbs down feedback on responses and output | R | missing | P1 | No feedback controls. Manifest has reactions:read and reactions:write, unused in code. |
| REQ-SLK-014 | Approval card: exact change, Approve and Reject; GitHub sign-in on Slack approval | R | partial | P1 | Card shows action, parameter, target, reason, Approve and Deny (messages.py fix_proposal_message). No GitHub sign-in. |
| REQ-SLK-015 | Chat limits per user, bot and organization (per second and per minute) | R | missing | P2 | No Slack limits. Retries exist only for model rate limits (flow.py RETRY_DELAYS). |
| REQ-SLK-016 | Plain-language watch request becomes an event-driven Task | R | missing | P2 | No tasks. |
| REQ-SLK-017 | Use only write tools that are switched on, with admin-set permissions, in Slack | R | partial | P0 | Only the six fix actions, each needing an Approve click (flow.py on_click). No switches or permission settings. |
| REQ-SLK-018 | Post, schedule, edit and delete only its own messages and replies | R | partial | P2 | Connector edits only its own messages (chat.update in flow.py). No delete, no schedule. |
| REQ-SLK-019 | Ephemeral replies, own reactions, pin and unpin, canvases | R | partial | P2 | Pin and unpin only in judge.py. No ephemeral, reactions or canvases. |
| REQ-SLK-020 | Invite people, set topic or purpose, only when a write tool is enabled | R | partial | P2 | Stand-in sets the channel topic at resolve (standin/app.py). No invites, no write-tool gate. |
| REQ-SLK-021 | Never add itself to a private channel; a person must invite it | R | partial | P1 | Stand-in creates public channels only (conversations_create without is_private). No explicit private-channel rule in connector. |
| REQ-SLK-022 | Always read the mentioned thread and edit own messages, whatever the permissions | R | partial | P2 | No permission layer, so the rule holds trivially. No test covers it. |
| REQ-SLK-023 | Install from Integrations tile; tile passes its health check after install | T | missing | P2 | No Integrations tiles. make preflight is the nearest check. |
| REQ-SLK-024 | Single-tenant deployment uses a dedicated Slack app for that organization | T | have | - | slack/cinipal.manifest.yaml is a dedicated app; domain_guard in connector/app/main.py pins the workspace. |
| REQ-SLK-025 | Slash commands: help, register-trigger, show-triggers, worker start/stop, alert-summary | T | missing | P2 | No slash commands. |
| REQ-SLK-026 | Message triggers: channel, keyword and sender match, case-sensitive | T | missing | P2 | No triggers. |
| REQ-SLK-027 | Channel-join triggers match name, topic or description pattern | T | partial | P2 | channel_created prefix match fires on creation (flow.py). No pattern on topic or description, no trigger registry. |
| REQ-SLK-028 | Only org admins register, view or delete Slack triggers | T | missing | P2 | No triggers, no roles. |
| REQ-SLK-029 | /worker start form: Incident (default), Alerts or Custom; instructions max 5,000 characters | T | missing | P2 | No Workers. |
| REQ-SLK-030 | At most one Worker per channel; start request shows its type | T | partial | P2 | One investigate session per channel (flow.py sessions). No Worker type, no start request. |
| REQ-SLK-031 | Start and stop confirmation visible only to the requester | T | missing | P2 | No ephemeral messages (same gap as CLI-005). |
| REQ-SLK-032 | /worker stop posts who stopped it; tells requester privately if none runs | T | missing | P2 | No Workers. |
| REQ-SLK-033 | Post findings in the mention thread, with progress updates and a reply box | T | partial | P1 | Ask answers in the mention thread and edits "Looking..." (flow.py). Root cause posts to the channel. No reply box. |
| REQ-SLK-034 | Reply to every alert in a watched channel with a verdict, impact and fixes | T | missing | P1 | Only prefix incident channels are watched. Schema has no verdict field (agent/schema-investigate.json). |
| REQ-SLK-035 | Reuse an earlier finding and say so when root cause matches | T | partial | P1 | seen_before counts KB incidents by code (connector/app/kb.py) and shows the count. No reuse of the earlier finding. |
| REQ-SLK-036 | alert-summary report over a chosen period in an alert channel | T | missing | P2 | No summary report. events.jsonl is the raw input. |
| REQ-SLK-037 | Arrival message has a one-click remove control for the Worker | T | missing | P2 | No Workers. |
| REQ-SLK-038 | Approver must be linked to a Traversal account; else send a web approval link | T | partial | P1 | Approver is the Slack user id (flow.py on_click), bots refused. No account link, no web approval link. |
| REQ-SLK-039 | Feedback option and memory-proposal card in Slack investigation threads | T | missing | P1 | No feedback option, no memory proposals. |
| REQ-SLK-040 | Approve or reject a memory proposal in the same Slack thread | T | partial | P1 | Runbook draft Approve, Edit, Discard in Slack (connector/app/runbook.py). No memory proposals. |
| REQ-SLK-041 | Use only the Slack scopes listed in A2.2.6; no others | T | n/a | - | Traversal's own scope list. Cinipal keeps its own 15-scope manifest (slack/cinipal.manifest.yaml); least-privilege review is separate. |
| REQ-SLK-042 | No Worker in a read-only channel; admin changes channel Mode to allow | T | missing | P2 | No channel modes or Workers. |
| REQ-SLK-043 | Pin milestones with pins:write; read pins for context | T | partial | P2 | Judge pins and reads its own start message (judge.py pins_add, pins_list). No milestone pins, no pin context in investigations. |
| REQ-SLK-044 | Read any added channel for a cross-channel summary | T | missing | P2 | Connector reads only incident channels. No summary command. |
| REQ-SLK-045 | Investigation runs with the asker's access and posts where it started | T | partial | P1 | Posts where started (flow.py). Runs with the bot's own read-only identity, not the asker's access. |
| REQ-SLK-046 | Read-only member cannot start an investigation from Slack | T | missing | P1 | No member roles. Any non-bot Slack user can approve (flow.py on_click). |
| REQ-SLK-047 | Verify Slack signature before processing webhook requests | T | n/a | - | Socket Mode: no Slack HTTP endpoint (connector/app/main.py SocketModeHandler). Bolt authenticates with SLACK_APP_TOKEN. |
| REQ-TMS-001 | Teams install needs admin consent; allowed under org-wide app policy | R | missing | P2 | No Teams app. |
| REQ-TMS-002 | Welcome card with Configure Channel action when added to a channel | R | missing | P2 | No Teams app. |
| REQ-TMS-003 | Teams channel configuration: General, Alerts, Incident types | R | missing | P2 | No Teams app. Slack has one channel type (SLK-006). |
| REQ-TMS-004 | Accept configure, subscribe, unsubscribe, list commands, slash optional | R | missing | P2 | No Teams bot. |
| REQ-TMS-005 | Reject subscribe and unsubscribe in Incident channel; configure first | R | missing | P2 | No Teams bot. |
| REQ-TMS-006 | Read a Teams channel or chat only where installed and visible to the asker | R | missing | P2 | No Teams. Slack side reads joined channels only (SLK-011). |
| REQ-TMS-007 | Do not read SharePoint or OneDrive contents; file name and link only | R | missing | P2 | No Teams and no file connectors. |
| REQ-TMS-008 | Delete own Teams messages only after a person approves each deletion | R | missing | P2 | No Teams. Nothing deletes in Slack either (SLK-018). |
| REQ-TMS-009 | One organization-wide incident model: thread, group chat or channel per incident | R | missing | P2 | No Teams. Slack model is one channel per incident (standin/app.py). |
| REQ-TMS-010 | Name-pattern and thread modes only in standard channels | R | missing | P2 | No Teams. |
| REQ-TMS-011 | Teams agent summary shows only incident headline and status | R | missing | P2 | No Teams. Slack status message exists (standin incident_blocks). |
| REQ-TMS-012 | No private messages in channel, no pins, no unmentioned thread replies | R | missing | P2 | No Teams. |
| REQ-TMS-013 | Request six RSC permissions, scoped to the team or chat where installed | R | missing | P2 | No Teams. |
| REQ-TMS-014 | Use User.ReadBasic.All only to read name and email for sender matching | R | missing | P2 | No Teams. |
| REQ-TMS-015 | Health warning when User.ReadBasic.All is missing | R | missing | P2 | No Teams. connector /healthz is where this would go. |
| REQ-TMS-016 | @Traversal in channel or chat starts investigation; report in same thread | T | missing | P2 | No Teams. |
| REQ-TMS-017 | Second mention in group chat follows up; direct-chat message starts new investigation | T | missing | P2 | No Teams. |
| REQ-TMS-018 | worker-start sends a private card with Open Worker form (Incident, Alerts, Custom) | T | missing | P2 | No Teams or Workers. |
| REQ-TMS-019 | Invalid form entry closes the form and says why, without redisplaying entries | T | missing | P2 | No Teams or Workers. |
| REQ-TMS-020 | worker-stop stops the Worker and names who stopped it | T | missing | P2 | No Teams or Workers. |
| REQ-TMS-021 | register-trigger offers new channel, new meeting and message-posted triggers | T | missing | P2 | No Teams or triggers. |
| REQ-TMS-022 | Channel-join trigger matches channel name or description, not topic | T | missing | P2 | No Teams or triggers. |
| REQ-TMS-023 | Meeting trigger matches meeting name; offers Deploy a worker or Just join | T | missing | P2 | No Teams or meetings. |
| REQ-TMS-024 | Deploy a Worker into a new channel when a channel-join trigger matches | T | missing | P2 | No Teams or Workers. |
| REQ-TMS-025 | Private Teams Workers visible only to chat members, matched by email | T | missing | P2 | No Teams. |
| REQ-TMS-026 | Private-channel Workers need Teams package 1.6.0 and ChannelMember.Read.Group | T | missing | P3 | Vendor-specific Teams detail. Only if Teams is built. |
| REQ-TMS-027 | Consent to ChannelMessage.Read.Group and ChatMessage.Read.Chat to receive all messages | T | missing | P2 | No Teams. |
| REQ-TMS-028 | Install blocked when tenant RSC is DisabledForAllApps | T | missing | P3 | Vendor-specific Teams policy. Only if Teams is built. |
| REQ-TMS-029 | Admin consent by Global Administrator or Privileged Role Administrator | T | missing | P3 | Vendor-specific Teams policy. Only if Teams is built. |
| REQ-TMS-030 | Show Connect to Traversal on first use; link tenant only on org admin click | T | missing | P2 | No Teams. Cinipal has no tenant link step. |
| REQ-MCP-001 | Serve MCP at /mcp/v2 as stateless Streamable HTTP | R | missing | P1 | No MCP server in connector or agent (grep finds none). |
| REQ-MCP-002 | Accept OAuth sign-in or bearer token (personal or org) in Authorization header | R | missing | P1 | No API auth. All ports bind 127.0.0.1 with no auth (CLAUDE.md Architecture). |
| REQ-MCP-003 | Expose 11 tools: ask, start/steer/get/list investigations, chats, alerts, files, feedback | R | missing | P1 | No MCP server. Nearest are GET :8070/events and the Slack ask turn. |
| REQ-MCP-004 | ask and investigation tools return stream_command curl with short-lived watch token | R | missing | P2 | No streaming API. Events are polled from GET :8070/events. |
| REQ-MCP-005 | start_investigation creates a billable deep investigation on each call | R | missing | P1 | No API to start an investigation. Investigations start only from channel_created. |
| REQ-MCP-006 | get_investigation returns MTTR metrics with timestamps and a measured flag | R | partial | P2 | events.jsonl has timestamps for channel seen, root cause, fix (connector/app/eventlog.py). No MTTR fields. |
| REQ-MCP-007 | Follow-up or steer on investigation not started via MCP needs a join first | R | missing | P2 | No MCP and no join concept. |
| REQ-MCP-008 | Keep legacy /mcp endpoint with its five legacy tools for reference | R | n/a | - | Resolve legacy surface. Cinipal has no legacy endpoint to keep. |
| REQ-MCP-009 | Traversal MCP at api.traversal.com/mcp; private deploys use org API URL | T | missing | P1 | No MCP server. Cinipal should serve its own endpoint; the URL itself is vendor-specific. |
| REQ-MCP-010 | Connection with no Authorization header starts browser OAuth sign-in | T | missing | P1 | No auth. |
| REQ-MCP-011 | Return 403 after sign-in when sign-in is not enabled for the organization | T | missing | P1 | No auth or tenants. |
| REQ-MCP-012 | MCP keys created in Settings, shown once, rejected by REST API | T | missing | P1 | No API keys. |
| REQ-MCP-013 | investigate runs in lightning mode unless mode is default | T | missing | P2 | No thinking or depth modes. |
| REQ-MCP-014 | investigate returns the report within wait_seconds, else the session_id | T | missing | P1 | No investigate API. |
| REQ-MCP-015 | investigate with follow_up_session_id continues the same caller's investigation | T | missing | P1 | Sessions resume per channel (flow.py sessions). No API and no caller check. |
| REQ-MCP-016 | read_investigation waits for the report while the investigation runs | T | missing | P1 | No API. |
| REQ-MCP-017 | Investigation tools return a ui_url to the web app | T | missing | P1 | No web app. Only a Grafana dashboard link (messages.py). |
| REQ-MCP-018 | list_investigations lists all org investigations only for an OAuth org admin | T | missing | P1 | No roles and no OAuth. |
| REQ-MCP-019 | send_to_worker posts to the Worker feed in the web app only, no reply | T | missing | P2 | No Workers. |
| REQ-MCP-020 | Worker tools appear only where Workers are enabled | T | missing | P2 | No Workers. |
| REQ-MCP-021 | MCP client: Streamable HTTP or SSE; tools/list on connect and periodically; tools/call | R | missing | P1 | No MCP client. Only fixed HTTP calls to orders-sync (flow.py execute). |
| REQ-MCP-022 | Mark MCP integration unhealthy when tools/list fails or returns nothing | R | missing | P1 | No MCP client. |
| REQ-MCP-023 | Classify each tool read or write from hints; treat as write when unsure | R | missing | P1 | No MCP client. Read-only limits for the agent are deny rules (agent/bin/cinipal-agent). |
| REQ-MCP-024 | Newly seen MCP write tool is set to Needs approval | R | missing | P1 | No MCP client. The approval gate exists for the six fix calls (flow.py on_click). |
| REQ-MCP-025 | Tool-call timeout 30000 ms default, 300000 ms maximum | R | missing | P1 | No MCP client. Analogues: fix call 30 s (flow.py execute), agent turn 300 s (agent.py). |
| REQ-MCP-026 | MCP auth methods: token, OAuth, OIDC client credentials, custom header, none | R | missing | P1 | No connection config or credentials store (CLAUDE.md Gotchas). |
| REQ-MCP-027 | Accept provider-hosted MCP servers only from a trusted allowlist | R | missing | P1 | No MCP client. |
| REQ-MCP-028 | At most 20 enabled MCP tools across servers; descriptions up to 500 characters | T | missing | P2 | No MCP client. Numeric defaults for the MCP epic. |
| REQ-MCP-029 | MCP auth: Bearer, client credentials, OAuth 2.0 with PKCE and dynamic registration | T | missing | P1 | No MCP client or credentials store. |
| REQ-MCP-030 | Admin lists tools to block; default tool timeout 30,000 ms | T | missing | P2 | No MCP client. |
| REQ-API-001 | API base URL; Sessions and Knowledge under /v1, event logs under /v0 | T | missing | P1 | Connector API is FastAPI on :8070 with /healthz and /events (connector/app/main.py). No versioning. |
| REQ-API-002 | Error envelope {error: code, message, retry_after} with 11 codes | T | missing | P1 | FastAPI default error bodies (HTTPException in connector/app/main.py). |
| REQ-API-003 | Send Retry-After whenever the body includes retry_after | T | missing | P1 | No retry_after in any error. |
| REQ-API-004 | 401 includes WWW-Authenticate: Bearer; 405 includes Allow | T | missing | P1 | No auth to challenge. |
| REQ-API-005 | Accept personal, service-account and MCP keys as Bearer; role rule per endpoint | T | missing | P1 | No API keys or roles. |
| REQ-API-006 | Key revocation takes effect at once; later requests get 401 | T | missing | P1 | No keys. |
| REQ-API-007 | POST sessions requires input and idempotency_key; optional title, time, thinking_mode | T | missing | P1 | No session-creation API. Investigations start from Slack channel_created only. |
| REQ-API-008 | POST sessions returns 201 for new, 200 with existing on repeated idempotency key | T | missing | P1 | No session API. Channel dedupe exists internally (flow.py seen_channels). |
| REQ-API-009 | At most 15 running sessions per org (follow-ups count); 429 with retry_after beyond | T | partial | P1 | Per-channel single-worker queue only (flow.py channel_queue). No org cap, no 429. |
| REQ-API-010 | Investigations time out after one hour and move to failed | T | partial | P1 | Per-turn timeout 300 s (connector/app/agent.py TIMEOUT) posts an error. No one-hour investigation timeout, no failed state. |
| REQ-API-011 | GET sessions returns only V1 API sessions, scoped by role and key type | T | missing | P1 | No session list endpoint. |
| REQ-API-012 | GET session by id is the only sessions endpoint that returns messages | T | missing | P1 | No session endpoint. GET :8070/events returns the event log, not messages. |
| REQ-API-013 | POST messages: 202 when idle or cancelled by a person, else 409 with retry_after | T | missing | P2 | Follow-ups are Slack mentions only (flow.py on_mention). No API. |
| REQ-API-014 | SSE sends a status event on connect and on every status change | T | missing | P2 | No SSE. Events are polled. |
| REQ-API-015 | SSE sends a keepalive comment every 15 seconds while running | T | missing | P2 | No SSE. |
| REQ-API-016 | SSE closes after a terminal status (idle, failed, cancelled) | T | missing | P2 | No SSE. |
| REQ-API-017 | SSE client reconnects with no cursor after an early disconnect | T | missing | P2 | No SSE. |
| REQ-API-018 | thinking_mode values default, lightning, auto, deep, fast, with aliases | T | missing | P2 | No thinking modes. Model is fixed by AGENT_MODEL (agent/bin/cinipal-agent, default sonnet). |
| REQ-API-019 | Responses carry X-Traversal-Thinking-Mode with requested and resolved modes | T | missing | P2 | No thinking modes. |
| REQ-API-020 | Knowledge paths relative, case-sensitive, under user_generated/ and skills/, with byte limits | T | missing | P2 | No Knowledge API. KB is local files (connector/app/kb.py). |
| REQ-API-021 | Knowledge upload: raw bytes, 10 MiB maximum, 413 above | T | missing | P2 | No upload API. |
| REQ-API-022 | Knowledge upload returns 415 on extension or Content-Type mismatch, or non-identity encoding | T | missing | P2 | No upload API. |
| REQ-API-023 | Knowledge writes honour If-None-Match and If-Match; 412 on failure | T | missing | P2 | No Knowledge API. Runbook save already uses a sha check (connector/app/runbook.py); reuse it. |
| REQ-API-024 | Knowledge list: default limit 50, cap 100 | T | missing | P2 | No Knowledge API. |
| REQ-API-025 | Knowledge download returns 304 when If-None-Match matches the ETag | T | missing | P2 | No Knowledge API. |
| REQ-API-026 | Skill upload validates SKILL.md frontmatter; 400 if invalid, 409 if name taken | T | missing | P2 | No skills. |
| REQ-API-027 | Knowledge API does not expose Wiki content or agent memories | T | missing | P3 | Design rule. Applies only once a Knowledge API exists. |
| REQ-API-028 | Event logs admin-only, 100 requests per minute, newest first, type and time filters | T | partial | P1 | GET :8070/events?channel= (connector/app/main.py) is open to anyone on the port. No type or time filter, no rate limit. |
| REQ-API-029 | Event data: snapshot on create and delete, {old,new} diff on update | T | partial | P2 | Events carry a data dict (connector/app/eventlog.py). No snapshot or diff shape. |
| REQ-API-030 | Publish OpenAPI 3.1.0 document on the docs site | T | partial | P3 | FastAPI 0.115.6 (connector/requirements.txt) serves /openapi.json by default. Not published as docs. |
| REQ-API-031 | GET satellites requires a token whose creator is an admin | R | missing | P2 | No satellites. Nearest is an in-network gateway (P2 epic). |
| REQ-API-032 | Satellites list: 200 per page max, default 100; replica metadata kept 30 days | R | missing | P2 | No satellites. |
| REQ-API-033 | Rate-limit each token to 120 requests per minute; 429 with Retry-After | R | missing | P1 | No API tokens. |
| REQ-API-034 | POST investigations takes exactly one of source or alertId; 202 with canvasId and canvasUrl | R | missing | P1 | No investigation API. |
| REQ-API-035 | POST investigations rejects org tokens with 401; 404 for unknown alertId | R | missing | P1 | No API. |
| REQ-API-036 | GET investigations: last hour by default, label filters ANDed, cursor paging | R | missing | P1 | No API. Events are per channel. |
| REQ-API-037 | GET investigation by id: isComplete, mttrMetrics, report versions with content | R | partial | P1 | Result is held per channel in events.jsonl (flow.py root_cause_posted). No completion flag, no versions, no id route. |
| REQ-API-038 | mttrMetrics.elapsedSeconds excludes time spent waiting for a human | R | missing | P2 | No MTTR metrics. Human wait is known from fix_proposed and fix_approved events. |
| REQ-API-039 | Audit Logs API: GET /audit_logs/:orgId with Bearer token from API Tokens | R | partial | P1 | Per-incident events.jsonl and demo /admin/audit exist. No audit API, no org scope, no token. |
| REQ-API-040 | Audit API defaults to 24 hours, caps range at 7 days, returns 400 on violation | R | missing | P1 | No audit API. |
| REQ-API-041 | Audit API pages newest first with end_before until no cursor is returned | R | missing | P1 | No audit API. |
| REQ-API-042 | Audit API caps limit at 1000; end is exclusive | R | missing | P1 | No audit API. |
| REQ-API-043 | Audit events carry event_id, time, category, activity_type, actor, action, outcome | R | partial | P1 | events.jsonl has ts, incident_id, type, data (connector/app/eventlog.py). No event_id, category, actor or outcome fields. |
| REQ-API-044 | Audit events omit tool payload, reason and result; those stay in Action History | R | missing | P2 | Results are stored in events (ask_answered, root_cause_posted). No split between audit and history. |
| REQ-API-045 | Tool-permission audit events list changes[] (from, to), flag truncation above 200 tools | R | missing | P2 | No tool permissions yet (WEB-052). |
| REQ-API-046 | Audit events retained 30 days in the API | R | missing | P2 | No retention settings. events.jsonl grows without limit. |
| REQ-API-047 | Audit events use OCSF 1.5.0 classes 6001, 6002, 6003 | R | missing | P3 | SIEM export format. P3. |
| REQ-API-048 | Teams API returns 403 api_disabled on every endpoint until enabled | R | missing | P2 | No Teams API. |
| REQ-API-049 | Teams API needs an org-admin token creator: 403 otherwise, 401 if deactivated | R | missing | P2 | No Teams API and no users. |
| REQ-API-050 | Teams writes need If-Match with team version; 412 stale, 428 missing | R | missing | P2 | No Teams API. |
| REQ-API-051 | Teams API refuses writes that include unknown fields | R | missing | P2 | No Teams API. |
| REQ-API-052 | Teams PATCH replaces each sent section fully, leaves omitted sections unchanged | R | missing | P2 | No Teams API. |
| REQ-API-053 | dryRun=true previews changes without changing version or ETag | R | missing | P2 | No Teams API. |
| REQ-API-054 | Writes to alertFilters refused with unsupported_section | R | missing | P2 | No Teams API or alert filters. |
| REQ-API-055 | Refuse additional member emails that match no user; write nothing; list all unmatched | R | missing | P2 | No Teams API or members. |
| REQ-API-056 | Teams API limits: 600 reads, 120 writes per minute; 50 channels per team | R | missing | P2 | No Teams API. Numbers kept for reference. |
| REQ-API-057 | POST teams: 409 name_conflict with existing id; retries do not duplicate | R | missing | P2 | No Teams API. |
| REQ-API-058 | POST teams without membership adds the token creator as admin | R | missing | P2 | No Teams API. |
| REQ-API-059 | SCIM /Users and /Groups CRUD; ServiceProviderConfig and Schemas read-only | R | missing | P3 | SCIM is P3. No users model. |
| REQ-API-060 | SCIM rejects bulk operations, sorting and password changes | R | missing | P3 | SCIM is P3. |
| REQ-API-061 | SCIM accepts only userName eq and displayName or externalId eq filters | R | missing | P3 | SCIM is P3. |
| REQ-API-062 | SCIM refuses users whose email domain is not configured (exact match) | R | missing | P3 | SCIM is P3. |
| REQ-API-063 | SCIM inactive user is frozen and sessions ended; record kept | R | missing | P3 | SCIM is P3. |
| REQ-API-064 | SCIM push grants no access; access starts at first sign-in | R | missing | P3 | SCIM is P3. |
| REQ-API-065 | SCIM token rotation keeps old token 24 hours; revoke is immediate | R | missing | P3 | SCIM is P3. |
| REQ-API-066 | SCIM refuses an Entra user whose mail is empty | R | missing | P3 | SCIM is P3. |
| REQ-API-067 | Alert webhook: bearer header or token query; template renders id, time, action (fire, warn, resolve) | R | partial | P1 | standin/app.py POST /alert accepts one fixed Grafana payload and matches fingerprints for fire and resolve. No bearer check, no template, no warn action. |
| REQ-API-068 | Reject a template output that lacks id, time or action | R | missing | P1 | No template layer. |
| REQ-API-069 | Incident auto-join webhook: bearer token; body with channelId and channelType | R | missing | P2 | Auto-join is driven by Slack channel_created events (flow.py). No webhook. |
| REQ-API-070 | Product API exposes no inbound webhook or event-push endpoint | T | n/a | - | Vendor design. Cinipal needs inbound alert webhooks (see REQ-API-067), so this does not apply. |
| REQ-API-071 | Both products authenticate REST calls with a Bearer token over HTTPS | R/T | missing | P0 | No REST auth. Ports are plain HTTP on 127.0.0.1 (CLAUDE.md Architecture). |
| REQ-PLG-001 | resolve-ai plugin: OAuth on first MCP connect; no API key for normal use | R | missing | P3 | No plugin and no MCP server. |
| REQ-PLG-002 | Plugin installs from its plugin repo and the Claude community marketplace | R | missing | P3 | No plugin. |
| REQ-PLG-003 | Plugin exposes 13 skills (alerts, ask, apply-fix, ... steer) | R | missing | P3 | No plugin. Vendor skill list. |
| REQ-PLG-004 | Skills invocable as /plugin:skill; Claude Code picks a skill from intent | R | missing | P3 | No plugin. |
| REQ-PLG-005 | Devin plugin installable for self or org; not duplicated under MCPs | R | missing | P3 | No Devin integration. |
| REQ-PLG-006 | Continue in Devin: Devin loads the investigation via get_investigation | R | missing | P3 | No Devin integration and no investigation API (API-034 to 037). |
| REQ-PLG-007 | apply-fix turns findings into local code changes and a pull request | R | missing | P2 | No code or PR action. Needs the GitHub integration (P1) first. |
| REQ-PLG-008 | Coding agent reviews the change before commit (Codex /review) | R | missing | P3 | No plugin. |
| REQ-PLG-009 | Cursor installation via /add-plugin or a team marketplace | R | missing | P3 | No plugin. |
| REQ-PLG-010 | Admin plugin requires admin role and the resolve-ai plugin first | R | missing | P3 | No plugin and no roles. |
| REQ-PLG-011 | Admin plugin skills: create-integration, debug-integration, satellite-configs | R | missing | P3 | No plugin. |
| REQ-PLG-012 | Coding-agent connection via MCP server with OAuth or key, for six clients | T | missing | P3 | No MCP server. |
| REQ-PLG-013 | OpenCode plugin adds MCP server and skills; requires OpenCode 2 | T | missing | P3 | No plugin. |
| REQ-PLG-014 | Coding-agent plugins give production context: open alerts, recent deploys, error rates | R | partial | P2 | Error rates can be queried (agent/bin/cinipal-metrics). Not exposed to a coding agent; no open alerts or deploy data. |
| REQ-PLG-015 | Let a coding-agent user join an investigation that started in the incident channel | R | missing | P2 | No coding-agent surface. Slack thread is the only entry point. |
| REQ-ADM-001 | Authentication page: SCIM credentials, imported directory, linked groups, sync health | R | missing | P3 | No SSO, SCIM or admin UI. |
| REQ-ADM-002 | Sign-in enforcement off until admin turns it on; comparison of removals, additions, unaffected | R | missing | P3 | No sign-in enforcement. |
| REQ-ADM-003 | Refuse enforcement when the directory has no active user or would remove every admin | R | missing | P3 | No sign-in enforcement. |
| REQ-ADM-004 | Refuse confirmation if the directory changed after the comparison; restart review | R | missing | P3 | No sign-in enforcement. |
| REQ-ADM-005 | Team group linking by team or org admin; replaces members not in a linked group | R | missing | P3 | No teams or groups. |
| REQ-ADM-006 | One group per role and one source per team | R | missing | P3 | No teams or groups. |
| REQ-ADM-007 | Organization-wide team cannot be linked to a group | R | missing | P3 | No teams or groups. |
| REQ-ADM-008 | Refuse a team-admin link that would remove the linking admin's own Admin role | R | missing | P3 | No roles. |
| REQ-ADM-009 | Tool permission Blocked, Needs approval, Always allow at org, team or task level | R | partial | P0 | Implicit two states: fix-list actions need approval, others get no button (messages.py FIX_ACTIONS). No levels, no override scopes. |
| REQ-ADM-010 | Read tools default Always allow; new write tools default Needs approval | R | partial | P0 | Reads always allowed for the agent (cinipal-agent --allowedTools). Writes need an Approve click. No registry for new write tools. |
| REQ-ADM-011 | Team tool override applies to that team's alerts, chats and Tasks | R | missing | P2 | No teams. |
| REQ-ADM-012 | Disable an integration for one team; removes that team's access to its tools | R | missing | P2 | No teams or integration registry. |
| REQ-ADM-013 | Record each action request, approval or rejection, result and origin in Action History | R | partial | P1 | Events fix_proposed, fix_approved, fix_denied, fix_executed carry user and status (connector/app/flow.py). No origin field, no history view. |
| REQ-ADM-014 | Expire a pending approval with no answer; record action_expired; do not run | R | missing | P1 | Pending proposals are in memory with no expiry (flow.py proposals). Lost on restart. |
| REQ-ADM-015 | Check tool permission at request, at approval and again before the action runs | R | missing | P0 | No permission check. Only the approval click and the fixed table. |
| REQ-ADM-016 | Run an approved action only for the single change shown on the card | R | have | - | flow.py execute runs p["plan"], fixed when proposed from FIX_ACTIONS (messages.py fix_plan). |
| REQ-ADM-017 | GitHub actions set to approval run as approver only if connected; never shared credentials | R | missing | P1 | No GitHub integration. |
| REQ-ADM-018 | Log tool_permissions_updated events with actor and each from and to value | R | missing | P1 | No tool permission settings. The event log exists (connector/app/eventlog.py). |
| REQ-ADM-019 | Actions policy per action across org: Blocked, Ask first, or Always allow | T | partial | P0 | Ask first only: the six fix actions each need Approve. Unlisted actions are never offered. No Blocked or Always allow setting. |
| REQ-ADM-020 | Extra confirmation when an admin sets an action to Always allow | T | missing | P1 | No Always allow setting. |
| REQ-ADM-021 | Approval requests expire after one hour; an expired action is proposed again before it runs | T | missing | P1 | No expiry (same gap as ADM-014). |
| REQ-ADM-022 | Service accounts cannot approve actions | T | partial | P1 | Bot users are refused on click (flow.py on_click, is_bot). No service-account concept. |
| REQ-ADM-023 | Run an approved action exactly as proposed | T | have | - | The stored plan runs unchanged at approval (flow.py execute). Parameter is checked and cut to the action's own parameter (messages.py fix_plan). |
| REQ-ADM-024 | PagerDuty actions need a person behind them; always approval even under Always allow | T | missing | P1 | No PagerDuty integration (P1). |
| REQ-ADM-025 | Merge a PR has a maximum policy of Ask first | T | missing | P2 | No PR actions. |
| REQ-ADM-026 | Usage limits checked before a new investigation; a running one is not stopped | T | partial | P1 | Judge daily cap and cooldown checked before a start (connector/app/judge.py decide). Judge only, no investigation metering. |
| REQ-ADM-027 | Follow-ups to an existing investigation are not metered again | T | missing | P1 | No metering. Judge counts started incidents only. |
| REQ-ADM-028 | Changing a limit does not reset current usage | T | partial | P1 | Judge counts persist in judge-state.json (judge.py load and save), so a changed cap keeps the count. Judge only. |
| REQ-ADM-029 | At most one usage email per threshold per usage window | T | missing | P2 | No email and no thresholds. |
| REQ-ADM-030 | Daily limits reset at day start; cycle limits monthly; in the configured timezone | T | partial | P1 | Judge daily count resets per UTC day (judge.py utc_day). No timezone setting, no monthly cycle. |
| REQ-ADM-031 | Block a Worker's new investigation when its daily or cycle limit is used up | T | missing | P2 | No Workers. |
| REQ-ADM-032 | Member, service-account and Worker limits do not share a pool | T | missing | P2 | No per-member or Worker limits. |
| REQ-ADM-033 | Auto-triggered and Worker investigations count against org-wide limits | T | missing | P2 | Only channel_created triggers exist; the org-wide pool is the judge cap alone. |
| REQ-ADM-034 | Read-only member can open an investigation from its link without running new ones | T | missing | P2 | No members, roles or links. |
| REQ-ADM-035 | Restrict a connection to named users, groups and service accounts under fine-grained access | T | missing | P3 | No connections or RBAC (FGA is P3). |
| REQ-ADM-036 | Worker and auto investigations use a restricted connection only if service accounts are granted | T | missing | P3 | No connections or service accounts. |
| REQ-ADM-037 | Single-tenant SaaS requires SSO | T | missing | P3 | No SSO. Cinipal is single-tenant self-hosted today. |
| REQ-ADM-038 | Resolve SAML sign-in: ACS URL and audience for Okta, Entra, Google Workspace | R | n/a | - | Vendor-specific SAML endpoint values. Cinipal's SSO (P3) needs its own values. |
| REQ-ADM-039 | Create a user on first sign-in unless sign-in enforcement is on | R | missing | P3 | No users. JIT provisioning belongs to SSO (P3). |
| REQ-ADM-040 | Sync needs attention banner on Authentication page when a directory push is refused | R | missing | P3 | No directory sync. |
| REQ-ADM-041 | Team Slack channels typed Alert, Change event or General; type sets behaviour | R | missing | P2 | One channel type only (prefix match in flow.py). See SLK-006. |
| REQ-ADM-042 | "Decide how Cinipal acts" setting applies to every incident channel in the org | R | missing | P2 | No mode setting. Behaviour is set globally by env (INCIDENT_CHANNEL_PREFIX) only. |
| REQ-CLI-001 | /resolve list-channels in Slack returns the monitored alert channels | R | missing | P2 | No slash commands. Duplicates SLK-012. |
| REQ-CLI-002 | Accept the slash commands in A2.2.1 in Slack | T | missing | P2 | No slash commands. |
| REQ-CLI-003 | Teams bot commands: configure, subscribe, unsubscribe, list | R | missing | P2 | No Teams bot. |
| REQ-CLI-004 | Teams bot commands: register-trigger, show-triggers, show-channel-triggers, worker-start, worker-stop | T | missing | P2 | No Teams, triggers or Workers. |
| REQ-CLI-005 | Refusal replies in Slack and Teams visible only to the requester | T | missing | P2 | No ephemeral messages. The ask-outside reply is public (flow.py on_mention). |
| REQ-CLI-006 | Specify any standalone CLI's command set before building it | R/T | n/a | - | Conditional. Cinipal has no product CLI; its operator surface is the Makefile (make help, CLAUDE.md). |
| REQ-GEN-001 | Start an investigation from a chat mention in Slack and Microsoft Teams | R/T | partial | P1 | Slack mention runs an ask in incident channels only (flow.py on_mention); it starts no investigation. Teams missing. |
| REQ-GEN-002 | Post investigation output into the thread where the request was made | R/T | partial | P1 | Ask answers in the mention thread (flow.py). Root cause posts to the channel, not the request thread. |
| REQ-GEN-003 | Link chat output to the full investigation in the web app | R/T | missing | P1 | No web app. Grafana dashboard link only (messages.py). |
| REQ-GEN-004 | Approval for write actions unless Always allow; approval request shown in web, Slack, Teams | R/T | partial | P0 | Approval in Slack only (messages.py fix_proposal_message). No web or Teams view. No Always allow. |
| REQ-GEN-005 | Record each action with approver identity and outcome in an exportable audit log | R/T | partial | P1 | events.jsonl records approver id and outcome (flow.py execute). No export. |
| REQ-GEN-006 | Thumbs or written feedback on an investigation | R/T | missing | P1 | No feedback capture. |
| REQ-GEN-007 | Chat-started investigations run with the asker's own access; results post where started | T | missing | P2 | Runs with the bot's identity. See SLK-045. |
| REQ-GEN-008 | Chat command opens or pauses proactive behaviour in a channel | R/T | missing | P2 | No proactive behaviour. Judge start and stop is a demo button, not a command. |
| REQ-GEN-009 | Expose the investigation in an API or MCP tool by its identifier | R/T | partial | P1 | GET :8070/events?channel=<id> returns one incident's events by channel id (connector/app/main.py). No MCP tool, no auth, no investigation object. |
