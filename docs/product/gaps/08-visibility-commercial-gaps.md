# Gap map: Visibility and commercial (REQ-VIS, spec 08)

Source: `docs/product/spec/08-visibility-commercial-market.md`, Part D, REQ-VIS-001 to REQ-VIS-183. Method: the brief in `/tmp/cinipal-research/GAP-BRIEF.md`, checked against `connector/app/eventlog.py`, `connector/app/flow.py`, `connector/app/main.py`, `connector/app/judge.py`, `connector/app/runbook.py`, `standin/app.py`, `agent/bin/cinipal-agent`, `slack/cinipal.manifest.yaml` and `demo/grafana/dashboards/acme-overview.json`.

Scope call: D.11 (plans, prices, offers), D.13 (company facts) and D.14 (positioning) are vendor commercial and marketing facts, so they are `n/a`. D.1 to D.10 and D.12 (analytics, metering, caps, onboarding) are in scope.

## Summary

| Status | P0 | P1 | P2 | P3 | n/a | Total |
|---|---|---|---|---|---|---|
| have | 0 | 0 | 0 | 0 | 0 | 0 |
| partial | 0 | 24 | 8 | 2 | 0 | 34 |
| missing | 0 | 41 | 70 | 10 | 0 | 121 |
| n/a | 0 | 0 | 0 | 0 | 28 | 28 |
| **Total** | **0** | **65** | **78** | **12** | **28** | **183** |

No requirement is P0 on its own. The P0 platform items that the P1 work depends on (store, policy engine, web shell with auth, generic alert ingestion, durable queue) are Top gaps 2 to 6 and epics E1, E2 and E6.

Brief corrections found while checking code:
- The brief says "no dedupe". `standin/app.py` ignores a repeat fire of an open fingerprint (lines 346-347). It does not dedupe across fingerprints and does not link duplicates (REQ-VIS-029 is `partial`).
- The brief says "no cost tracking". Correct. `agent/bin/cinipal-agent` keeps only `structured_output` from the Claude result line and drops usage and duration.
- The only cap today is `JUDGE_DAILY_CAP` (default 30 a UTC day), which gates the demo judge button only (`connector/app/judge.py:53, 172`).

## Top gaps

Build order. Each item names where the work goes in this repo.

1. **Event schema: ids, origin, starter, trigger type.** Add a uuid `id` and fields for origin, starting user and trigger type to every event in `connector/app/eventlog.py` `add()` and `connector/app/flow.py` (`channel_seen`, `agent_started`). Needed by REQ-VIS-002, 048, 092-094. Size S.
2. **Store and durable queue (P0 base).** Move `events.jsonl`, `standin/incidents.json` and pending proposals into Postgres. Add a durable job table for agent turns in place of the per-channel `ThreadPoolExecutor` (`flow.py:108`). Keep JSONL as an export. New `store/` package used by `connector/` and `standin/`. Size L.
3. **Durable proposals.** Pending fix proposals live in memory (`flow.py`), so a restart kills the Approve buttons. Persist them in the store with expiry. Needed by REQ-VIS-043. Size S.
4. **Action policy engine (P0).** Per-action policy of blocked, needs approval or always allow, read from a table, not from the hard-coded `FIX_ACTIONS` gate. Start every action at Needs approval. New module next to `connector/app/messages.py`. Needed by REQ-VIS-164, 183. Size M.
5. **Web shell with login and roles (P0).** A `web/` service behind the gateway, with OAuth login, users, admin and member roles, and service-account keys. Needed by REQ-VIS-037, 038, 042, 101, 102, 052. Size L.
6. **Generic alert ingestion.** Turn `standin/app.py` `POST /alert` into `POST /alerts/{source}` with a normalised alert model, fingerprint dedupe and a link from each duplicate to the first response. Needed by REQ-VIS-029. Size M.
7. **Investigation record with revisions and milestones.** Store each report revision. Record first hypothesis, root cause, end and the measured flag. Return them from one API. Needed by REQ-VIS-035, 060-064. Size M.
8. **Triage turn and decision record.** Add `agent/prompt-triage.md` and `schema-triage.json` with a verdict and an escalate or close decision. Record shadow decisions for every alert with no paging. Needed by REQ-VIS-027, 099, 163, 011. Size M-L.
9. **Feedback capture.** Add thumbs buttons, a modal for the free-text reason, a `reaction_added` subscription in the manifest and a handler in `connector/app/main.py`. Tie each rating to the decision and criteria revision. Needed by REQ-VIS-066, 067, 073, 076. Size S-M.
10. **Usage metering.** Write one usage record per investigation with trigger type, follow-up flag and billable action (investigate, ask, runbook, verify). Needed by REQ-VIS-092-098. Size M.
11. **Live cost and usage capture.** Keep `usage`, `duration_ms` and `num_turns` from the Claude result line in `agent/bin/cinipal-agent`, pass them through `flow.py` and show them per run. On a subscription token show tokens and turns, not dollars. Needed by REQ-VIS-129. Size S.
12. **Pre-start check and org concurrency limit.** Check limits before an investigation starts (`flow.py` `run_incident`, following the `judge.py:172` pattern). Add an org-wide semaphore of 15 running sessions with a 429 and `retry_after`. Fail open when limits cannot be read. Needed by REQ-VIS-119, 120, 127, 135. Size M.
13. **Monthly cap on automated work.** Admin cap, Block manual work flag, paging that stays on when a cap is reached, Slack threshold notices and a cap state that survives restart. Built on item 10. Needed by REQ-VIS-103-107, 112, 122, 126. Size L.
14. **Audit query API.** Cursor paging, newest first, 1,000 per page, windows over 7 days rejected with 400, event ids for de-duplication. Built on item 1. Needed by REQ-VIS-046, 047, 048. Size S-M.
15. **Action history view.** Derived statuses (Needs approval, Running, Executed, Failed, Blocked, Dismissed, Expired), filters, search, 90-day range and CSV export, visible to admins only. Needed by REQ-VIS-041, 043, 044, 042. Size M.
16. **Analytics API and page.** Sessions by origin, top users, channels and investigators, period comparison, with a link from each number to its sessions. Needed by REQ-VIS-001-005, 007. Size L. Depends on items 2, 5 and 10.
17. **PagerDuty connection and on-call filter modes.** Connection test, Investigate and Handle pages filters, a pending state until a person applies a change, and the 30-day Handle pages stats. Needed by REQ-VIS-160-162, 011. Size L. Integration is P1.
18. **Connection health and setup gate.** Per-integration connected and needs-attention counts (extend `GET /healthz` beyond Socket Mode), and a setup checklist that blocks investigations until the connections pass. Needed by REQ-VIS-156, 159. Size M.
19. **Stop and inactivity.** A Slack command to stop a running investigation, and a 96-hour inactivity rule with a Resume control in `connector/app/flow.py`. Needed by REQ-VIS-057, 138. Size S.
20. **Session status stream and event-log limit.** Server-sent events on the connector API for session status, and a 100 per minute limit on `GET /events`. Needed by REQ-VIS-091, 136. Size S.
21. **Skills folder with validators.** Name, description and file-size checks, a skill source and last-used field, and the rule that skill folders are never executed. Turns saved runbooks into skills. Needed by REQ-VIS-079-083, 082. Size M.

## Epics

Each REQ id is in exactly one epic. E12 collects the n/a items.

| Epic | Goal | REQ ids | Depends on | Size |
|---|---|---|---|---|
| E1 Event store and audit schema | One store with event ids, origin and trigger fields, audit separated from history | VIS-045, 048, 049, 050, 051 | none (P0 base) | M |
| E2 Web shell, auth and roles | Login, admin and member roles, service-account keys, per-connection access | VIS-009, 020, 037, 038, 042, 052, 053, 072, 101, 102, 166, 172 | E1 | L |
| E3 Triage and on-call decisions | Verdicts, escalate or close decisions, shadow mode, criteria revisions, paging views | VIS-011, 012, 014, 015, 016, 017, 027, 028, 029, 040, 099, 160, 161, 162, 163 | E1, E2; digest also E9 | XL |
| E4 Investigation record and milestones | Report revisions, milestones and measured flag, stop, citations, confidence, progress | VIS-030, 031, 035, 036, 039, 057, 058, 059, 060, 061, 062, 063, 064, 075 | E1 | M |
| E5 Feedback and learning | Thumbs and decision ratings, reactions, criteria change proposals, feedback views | VIS-013, 066, 067, 068, 069, 070, 071, 073, 074, 076 | E1, E2, E3 | M |
| E6 Actions, policy and audit query | Policy engine, Needs approval to Always allow, action history, audit query with cursors | VIS-041, 043, 044, 046, 047, 164, 183 | E1, E2; policy engine | M |
| E7 Metering and usage | Usage records by trigger type and billable action, live run cost, usage page | VIS-092, 093, 094, 095, 096, 097, 098, 100, 129 | E1 | M |
| E8 Caps, limits and rate limits | Monthly caps, Block manual work, per-member and per-account limits, pre-start check, concurrency and event-log limits | VIS-103-128, 130, 131, 132-138 | E7; E9 for worker limits | L |
| E9 Workers, schedules and impact | Worker types and console, schedules and expiry, impact figures, workspace deploy | VIS-022, 023, 024, 025, 026, 032, 033, 034, 065, 165 | E3, E4, E7, E8 | XL |
| E10 Analytics, dashboards, exports and API | Analytics page and API, chart and session exports, server-sent events, chat counts | VIS-001-008, 010, 018, 019, 021, 084-091 | E1, E2, E4, E7 | L |
| E11 Knowledge, skills and onboarding | Skills, memories, uploads, KB sync, setup checklist and connection gates | VIS-054, 055, 056, 077-083, 156-159, 167-171 | E1, E2 | L |
| E12 Commercial and company facts (not built) | Plans, prices, offers, trials, company and benchmark claims. Not Cinipal product work | VIS-139-155, 173-182 | none | - |

## Full table

Status: `have` = done today, `partial` = some exists, `missing`, `n/a`. Priority P0 to P3 from the brief, for partial and missing only. R = Resolve AI, T = Traversal.

| REQ id | requirement (shortened) | R/T | status | prio | notes / Cinipal file or what to build |
|---|---|---|---|---|---|
| REQ-VIS-001 | Admin-only analytics page: sessions, active users, per-user, new users, 7/30/90 days | T | missing | P1 | No web app, users or auth. Needs P0 web shell and auth (E2), then aggregation over the event store (E1). connector/app/eventlog.py |
| REQ-VIS-002 | Break sessions down by origin: web, Slack, API, MCP | T | missing | P1 | Every session is Slack today. Add an origin field to agent_started (connector/app/flow.py:254) |
| REQ-VIS-003 | Analytics numbers link to sessions list, sortable by UTC time | T | missing | P1 | No session list API. Only GET :8070/events?channel= (connector/app/main.py:125) and standin GET /incidents (standin/app.py:357) |
| REQ-VIS-004 | Rank top users, channels and investigators by session count | T | missing | P1 | User ids exist only on approval and ask events (flow.py:341, 493). Record the starter on each investigation |
| REQ-VIS-005 | Compare usage against previous period of equal length | T | missing | P1 | Aggregation over events.jsonl once a query layer exists (E10) |
| REQ-VIS-006 | Daily heatmap of sessions showing weekly rhythm | T | missing | P2 | UI over agent_started counts. Depends on the web shell (E2) |
| REQ-VIS-007 | Analytics filters and date range stored in page URL | T | missing | P2 | Web app feature; depends on E2 shell |
| REQ-VIS-008 | Hover definition for every analytics metric | T | missing | P2 | UI copy; depends on REQ-VIS-001 page |
| REQ-VIS-009 | Filter accounts by type: service, users or all | T | missing | P2 | No service accounts or user model (see REQ-VIS-052). Built with E2 |
| REQ-VIS-010 | Exclude vendor test traffic and excluded users from analytics | T | missing | P2 | e2e and judge incidents look like real ones in events. Tag the source on channel_seen (flow.py:164) |
| REQ-VIS-011 | Investigations list with escalation decision column and filter per decision | R | missing | P1 | Cinipal has no escalate or close decision. Needs triage turn (REQ-VIS-099) and shadow decisions (REQ-VIS-163) |
| REQ-VIS-012 | Per-day summary of investigations by decision; click filters list | R | missing | P2 | Depends on REQ-VIS-011 |
| REQ-VIS-013 | One feedback analytics view for all thumbs up and down | R | missing | P1 | No feedback exists at all (REQ-VIS-066). E5 |
| REQ-VIS-014 | Daily digest to primary on-call at 09:00 Pacific, previous 24 hours | R | missing | P2 | No on-call roster, paging or scheduler. Needs E3 and a scheduler (E9) |
| REQ-VIS-015 | Digest counts closed/escalated pages and would-close/would-escalate for human pages | R | missing | P2 | Needs decisions (REQ-VIS-011) and shadow records (REQ-VIS-163) |
| REQ-VIS-016 | Configurable digest send time and optional end-of-workday digest | R | missing | P2 | Scheduler and config. Depends on REQ-VIS-014 |
| REQ-VIS-017 | Digest postable to up to 10 additional channels | R | missing | P3 | Slack post helper exists (flow.py:82). Trivial once the digest exists |
| REQ-VIS-018 | Chat answers decision-count questions over a stated window and team | R | partial | P1 | @mention ask turn exists (flow.py:443, agent/prompt-ask.md) but only inside incident channels and only over logs and metrics. No decision store or stats tool |
| REQ-VIS-019 | Chat-built dashboard publishable as live page reloading integration data | R | missing | P2 | Grafana dashboards are provisioned from demo/grafana/dashboards only. No generated pages |
| REQ-VIS-020 | Published page: org can view, search, comment; only owners publish and edit | R | missing | P2 | Needs roles (REQ-VIS-072) and web shell (E2) |
| REQ-VIS-021 | Chart hover cards show aligned series values with dotted guide | T | missing | P3 | Cinipal draws no charts. Grafana already has hover. Only build with REQ-VIS-001 |
| REQ-VIS-022 | Workers console: Urgent, Attention or Stable status with summary and last-updated | T | partial | P2 | Open/resolved state in standin/incidents.json (standin/app.py:61) and last event ts exist. No status classes, no console. Cinipal has no Workers; the nearest unit is an incident channel |
| REQ-VIS-023 | Filter Workers by type, status and last update; hide stopped ones | T | missing | P2 | No worker types or stopped state |
| REQ-VIS-024 | Worker Impact this month vs last month, same elapsed days | T | missing | P2 | No impact measure. Needs timing data (REQ-VIS-060) |
| REQ-VIS-025 | Report hours saved and downtime averted separately, never summed | T | missing | P2 | No hours-saved model. Keep the two figures as separate fields |
| REQ-VIS-026 | Fixed impact assumptions: 4 h incident, 30% hands-on, 10% effort, 10 min per alert | T | missing | P3 | Traversal model constants. If built, store them as config, not code |
| REQ-VIS-027 | Alert verdict: Address Now, Address Soon or Alert Needs Update | T | missing | P1 | Every alert is investigated; schema-investigate.json has no verdict. Add a triage verdict (E3) |
| REQ-VIS-028 | Alert Worker reacts to each alert with its verdict | T | missing | P1 | Depends on REQ-VIS-027. Post the verdict in the channel that standin opens (standin/app.py:247) |
| REQ-VIS-029 | Duplicate fires get one full response; duplicates link to it | T | partial | P1 | standin ignores repeat fires of an open fingerprint silently (standin/app.py:346-347). No link, no dedupe across different fingerprints of one monitor |
| REQ-VIS-030 | Each background task shows trigger type and run history | R | partial | P2 | agent_started events per channel exist (flow.py:254). No trigger type field, no run history view |
| REQ-VIS-031 | Task output in chat abbreviated, linking to full report | R | partial | P2 | Slack sections are cut (messages.py MAX_SECTION). Full result is in events. No link to it |
| REQ-VIS-032 | Schedule view: queued and run schedules, creator, edit and delete | T | missing | P2 | Cinipal has no schedules. Needs tasks (E9) |
| REQ-VIS-033 | Recurring schedule above daily expires 12 h to 3 days after first run | T | missing | P2 | Depends on REQ-VIS-032 |
| REQ-VIS-034 | Any schedule edit restarts its lifetime | T | missing | P2 | Depends on REQ-VIS-032 |
| REQ-VIS-035 | Investigation keeps report revision history; milestones derived from it | R | partial | P1 | root_cause_posted and recovery_posted store the report (flow.py:214, 411), but each is one post, not revisions |
| REQ-VIS-036 | List investigations by team, time window and alert labels, cursor paging | R | partial | P1 | Only GET :8070/events?channel= (main.py:125) and standin GET /incidents (standin/app.py:357). No filters, no cursor |
| REQ-VIS-037 | Users see investigations they started or opened, and Worker ones | T | missing | P1 | No user on investigations; needs a user field and login (E2) |
| REQ-VIS-038 | Org admin signed in via OAuth lists every investigation in the org | T | missing | P1 | No OAuth or roles (E2) |
| REQ-VIS-039 | Escalation decision records reason, cited evidence and firing-to-decision time | R | partial | P1 | Root cause and evidence are posted (root_cause_posted). Firing-to-root-cause time is in standin resolve text (rc_secs). No decision record |
| REQ-VIS-040 | Each criteria save creates a restorable revision recording the saver | R | missing | P2 | No criteria exist. Copy the runbook history pattern (connector/app/runbook.py, runbooks/history/) |
| REQ-VIS-041 | Action record: what, why, who approved or rejected, result, source investigation | R | partial | P1 | fix_proposed, fix_approved or fix_denied and fix_executed share proposal_id (flow.py:230-377). No joined record view |
| REQ-VIS-042 | Action history visible to administrators only | R | missing | P1 | No roles. Any non-bot Slack user can approve (CLAUDE.md gotcha) |
| REQ-VIS-043 | Action status values: Needs approval, Running, Executed, Failed, Blocked, Dismissed, Expired | T | partial | P1 | States must be derived from events; no status field. Pending proposals live in memory only (flow.py), so Expired is not durable. M12-13 mapping decision (`control/activity.py`): `pending`/`requested`→Needs approval; `approved`/`running`→Running; `executed` (applied/no_op/partially_applied)→Executed; `failed`/`unknown`→Failed (`outcome` preserves `"unknown"`); `blocked`/policy-blocked/RBAC denial→Blocked; `denied`/`rejected`/`dismissed`→Dismissed; `expired`/`ended`→Expired. |
| REQ-VIS-044 | Actions view: filter status and requester, search, 90-day range, CSV export | T | missing | P1 | Depends on REQ-VIS-043 and a query API (E6) |
| REQ-VIS-045 | Audit events carry the same identifier as the Proposal ID | R | partial | P1 | proposal_id keys the events and the X-Proposal-Id header (messages.py:271, flow.py:341). No separate audit stream |
| REQ-VIS-046 | Audit query newest first, 1,000 per page, end cursor, reject windows over 7 days | R | missing | P1 | GET /events returns the full list with no paging (main.py:125-127). Add cursor endpoint (E6) |
| REQ-VIS-047 | Clients page until no end cursor, even on short pages | R | missing | P1 | Depends on REQ-VIS-046 |
| REQ-VIS-048 | Audit events carry an event identifier for de-duplication | R | missing | P1 | eventlog.py add() writes no id. Add a uuid in add() (connector/app/eventlog.py) |
| REQ-VIS-049 | Audit events kept 30 days and exportable to a SIEM | R | missing | P2 | events.jsonl is kept forever with no retention. SIEM export is P3 in the brief |
| REQ-VIS-050 | Audit logs never contain auth secrets or header tokens | R | partial | P1 | redact() in messages.py is applied to error and preflight events (flow.py:91, 551). No audit-specific rule or test |
| REQ-VIS-051 | Audit logs exclude tool content, tool results and reasons | R | missing | P1 | events.jsonl mixes both: root_cause_posted holds the full result, fix_proposed holds the reason. Split audit from history (E1) |
| REQ-VIS-052 | Service-account investigations attributed; key list records admin creator | T | missing | P2 | No service accounts or API keys. No REST surface yet (E2) |
| REQ-VIS-053 | Each service account shows activity over last seven days | T | missing | P2 | Depends on REQ-VIS-052 |
| REQ-VIS-054 | Approved memory links to the investigation that produced it | T | partial | P2 | A runbook save adds an incident note linking runbook and incident (connector/app/runbook.py; kb.py:10). No general memory object |
| REQ-VIS-055 | Knowledge regeneration reports per pass: time, pages added, updated, removed | T | partial | P3 | kb.py copies and refreshes files at each connector start, but reports no counts |
| REQ-VIS-056 | Wiki read-only for people; comments folded in at next refresh | T | partial | P3 | KB is read-only to agents (/kb mount, agent/bin/cinipal-agent). People edit the volume; no comments |
| REQ-VIS-057 | User can stop a running investigation | T | missing | P2 | No stop command. judge.py abort_run only stops judge runs; agent turns end at AGENT_TURN_TIMEOUT (agent.py:14) |
| REQ-VIS-058 | Root-cause confidence High, Medium or Low, with completeness explanation | T | partial | P1 | Enum in schema-investigate.json:218, shown capitalised (messages.py:224). No explanation field |
| REQ-VIS-059 | Each claim cites evidence, with clickable citations opening the data | R,T | partial | P1 | Evidence is text (timestamp plus log excerpt). Queries not stored. Grafana link is dashboard-level only (messages.py:225) |
| REQ-VIS-060 | Investigation API returns three milestones with timestamp and elapsed seconds | R | partial | P1 | root_cause_posted and agent_finished timestamps exist (flow.py:214, 417). No first-hypothesis event and no API |
| REQ-VIS-061 | Milestone elapsed seconds exclude time waiting for human response | R | missing | P1 | Wait is visible between root_cause_posted and fix_approved. Not computed |
| REQ-VIS-062 | Milestone record has measured flag, true only from revision history | R | missing | P1 | Depends on REQ-VIS-035 |
| REQ-VIS-063 | Measured false: API still returns investigation end time | R | missing | P1 | End time is agent_finished. Depends on REQ-VIS-060 |
| REQ-VIS-064 | Measured true: API returns a converged root cause milestone | R | missing | P1 | No convergence; root cause is posted once (flow.py:214) |
| REQ-VIS-065 | Worker productivity reported as hours saved and downtime averted, not MTTR | T | missing | P2 | No productivity metric. standin resolve text prints "alert cleared after N s" (standin/app.py resolve steps), which is a timing figure, not MTTR |
| REQ-VIS-066 | Each investigation accepts thumbs up or thumbs down | R,T | missing | P1 | No reaction or feedback handler. Manifest has reactions:read but no reaction_added event (slack/cinipal.manifest.yaml:28-33) |
| REQ-VIS-067 | Thumbs-down allows free-text on what was wrong | R | missing | P1 | Depends on REQ-VIS-066. Use a modal (pattern in main.py:101) |
| REQ-VIS-068 | Decision rating: Looks right or Needs work, page Yes or No, optional comment | R | missing | P2 | No paging decision (REQ-VIS-011) |
| REQ-VIS-069 | Slack alert thread offers Right call and Wrong call buttons | R | missing | P2 | Button pattern exists (messages.py:271). No decision to rate yet |
| REQ-VIS-070 | Feedback alone never changes criteria; only save or approved proposal does | R | missing | P2 | No criteria today. Vacuously met. Keep as a design rule |
| REQ-VIS-071 | Slack criteria change applies only on Approve; offers Adjust and Reject | R | missing | P2 | Approve pattern reusable (flow.py:304 on_click). Needs a criteria object |
| REQ-VIS-072 | Approving a criteria change needs the same role as editing it | R | missing | P2 | No roles (E2) |
| REQ-VIS-073 | Emoji reactions on bot messages captured as feedback signals | T | missing | P2 | Add reaction_added to bot_events in the manifest and a handler in connector/app/main.py |
| REQ-VIS-074 | Quality-review feedback never becomes long-term memory automatically | R | missing | P2 | No memory exists. Design rule; vacuous today |
| REQ-VIS-075 | Thread correction makes the Worker re-investigate when context changes | T | missing | P2 | ask turn answers in thread (flow.py:497) but never re-runs investigate |
| REQ-VIS-076 | Feedback recorded against the exact decision and criteria revision used | R | missing | P2 | Depends on REQ-VIS-040 and REQ-VIS-011 |
| REQ-VIS-077 | Skills view: heatmap of skill invocations by alert | R | missing | P2 | No skills. Agent reads only /kb (agent/bin/cinipal-agent --allowedTools) |
| REQ-VIS-078 | Each skill shows its source and when last used | T | missing | P2 | Depends on REQ-VIS-077 |
| REQ-VIS-079 | Skill name 1 to 64 chars: lowercase, digits, single hyphens | R | missing | P2 | No skills. Validator is a regex when skills arrive |
| REQ-VIS-080 | Skill description at most 1,024 characters | R | missing | P2 | No skills. Validator |
| REQ-VIS-081 | Skill file is Markdown, at most 10 MB | T | missing | P2 | kb.py reads Markdown with no size limit. Add a check when skills arrive |
| REQ-VIS-082 | Saved skill available in next investigation with no setup | R,T | partial | P2 | A runbook save writes runbooks/<id>.md to the KB volume, which the next agent turn reads (connector/app/runbook.py). No skill type, UI or source metadata |
| REQ-VIS-083 | Skill scripts, references and assets never executed or fetched by agent | R | partial | P2 | Holds for /kb today: agent Bash is limited to cinipal-logs and cinipal-metrics, curl, wget and python are denied. No skill folders yet |
| REQ-VIS-084 | Every investigation export includes the escalation decision per row | R | missing | P2 | No export and no decision (REQ-VIS-011) |
| REQ-VIS-085 | Each analytics chart exports as CSV or PNG | T | missing | P2 | Depends on REQ-VIS-001 page |
| REQ-VIS-086 | Session analytics CSV: standard, no internal turn fields, origin and Teams/Slack labels | T | missing | P2 | Build from events.jsonl. Needs origin (REQ-VIS-002). No Teams |
| REQ-VIS-087 | App data exports as Markdown, CSV or shareable link | R | missing | P2 | KB is Markdown on a volume; no export endpoint |
| REQ-VIS-088 | Analytics metrics available through an API for external dashboards | T | missing | P2 | GET :8070/events is the only query API (main.py:125). REST surface in E10 |
| REQ-VIS-089 | Files generated in a session downloadable from that session | T | missing | P3 | Agent emits only the cinipal_result JSON (agent/bin/cinipal-agent). No session files |
| REQ-VIS-090 | Memory downloadable as a file that can be read in full | T | missing | P3 | Runbooks are files on cinipal-kb but have no download path |
| REQ-VIS-091 | Session status streamed as server-sent events until idle, failed or cancelled | T | missing | P2 | connector/app/main.py serves GET /events only. Add a StreamingResponse on the FastAPI app |
| REQ-VIS-092 | Each new investigation counts as one unit in exactly one usage type | T | partial | P1 | One agent_started per investigate (flow.py:254) gives the count. No usage-type field, no metering store |
| REQ-VIS-093 | Web, @mention, DM or user-credential API investigations count as human | T | partial | P1 | ask_received records source (flow.py:493). Only @mention exists; no web or API triggers |
| REQ-VIS-094 | Alert, schedule or service-account investigations count as auto-triggered | T | partial | P1 | channel_created starts investigate automatically (flow.py:153). No classification |
| REQ-VIS-095 | Worker-started investigations count as worker-triggered | T | missing | P2 | No Workers |
| REQ-VIS-096 | Follow-ups to an investigation are not metered again | T | missing | P1 | ask turns (flow.py:497) are not metered. Rule applies once metering exists |
| REQ-VIS-097 | Private-chat Worker investigations count against owner's member limit | T | missing | P3 | No DM or private-chat support (manifest has no im events) |
| REQ-VIS-098 | Meter five billable actions: chats, tasks, investigations, incidents, triages | R | partial | P1 | Turns exist (investigate, ask, runbook, verify in agent/bin/cinipal-agent) but nothing records them as billable units |
| REQ-VIS-099 | Adaptive mode: alert starts as triage, metered as investigation only if it escalates | R | missing | P1 | No triage turn and no escalate step. Add agent/prompt-triage.md and schema-triage.json |
| REQ-VIS-100 | Usage page: credits billed against allowance, by billable action | R | missing | P1 | Usage page is metering (E7). Credits are vendor pricing (REQ-VIS-144) |
| REQ-VIS-101 | Non-admin members see only their own usage | T | missing | P1 | No users or roles (E2) |
| REQ-VIS-102 | Billing and credit controls visible to org administrators only | R | missing | P3 | Billing is P3. Roles are P1 (E2) |
| REQ-VIS-103 | Org admin sets a monthly cap on automated work | R | missing | P1 | Only cap is JUDGE_DAILY_CAP, a per-UTC-day cap on the demo button (judge.py:53, 172). Not automated work |
| REQ-VIS-104 | Reaching a cap pauses new automated work until month end or raise | R | partial | P1 | judge.py decide() refuses new starts at the daily cap (line 172). Judge button only, daily not monthly |
| REQ-VIS-105 | Cap does not block manual work unless Block manual work is set | R | missing | P1 | The judge cap blocks manual presses, the opposite default. Needs a manual/automated split |
| REQ-VIS-106 | Block manual work also pauses chats, tasks, Run now and personal API use | R | missing | P1 | Depends on REQ-VIS-105. No Run now or personal API tokens |
| REQ-VIS-107 | On-call paging continues when a cap is reached, skipping analysis | R | missing | P1 | No paging path (E3). Needs a cap check that skips analysis only |
| REQ-VIS-108 | Work already running at a cap finishes | R,T | partial | P1 | judge cap gates only new starts; running judge runs end on their own (judge.py decide, abort_run). Agent turns run to completion or timeout |
| REQ-VIS-109 | Org cap pauses automated work everywhere; team cap only that team | R | missing | P2 | No teams. One Slack workspace (SLACK_TEAM_DOMAIN) |
| REQ-VIS-110 | Incidents attributed to the organization team, blocked only by org caps | R | missing | P2 | No team attribution. Depends on REQ-VIS-109 |
| REQ-VIS-111 | Team uses org default cap, custom amount or none; follows default changes | R | missing | P2 | Depends on REQ-VIS-109 |
| REQ-VIS-112 | Cap notifications at set percentages and 100%, to one Slack channel | R | missing | P1 | Slack post helper exists (flow.py:82). No thresholds |
| REQ-VIS-113 | Organization limits kept separate for human, auto and worker investigations | T | missing | P1 | Depends on REQ-VIS-092 |
| REQ-VIS-114 | Per-member limit with custom override and reset to default | T | missing | P2 | No member model (E2) |
| REQ-VIS-115 | Effective group limit: personal, else lowest group, else org per-member | T | missing | P2 | No groups |
| REQ-VIS-116 | Each service account has a per-account limit with optional override | T | missing | P2 | No service accounts (REQ-VIS-052) |
| REQ-VIS-117 | Each Worker mode and each Worker has daily and cycle limits | T | missing | P2 | No Workers (E9) |
| REQ-VIS-118 | Worker starts only when daily and cycle limits both have room | T | missing | P2 | Depends on REQ-VIS-117 |
| REQ-VIS-119 | Before an investigation starts, check org and owner limits; refuse if exhausted | T | missing | P1 | judge.py:172 is the pattern. flow.py has no pre-start check |
| REQ-VIS-120 | Reaching a limit does not stop running work, follow-ups or reading | T | partial | P1 | judge cap gates only new starts (judge.py:172). Same rule must hold for every future cap |
| REQ-VIS-121 | Usage alerts emailed once per threshold per window | T | missing | P2 | No email path. Use Slack first (REQ-VIS-112) |
| REQ-VIS-122 | Changing a limit does not reset current usage | T | missing | P1 | No usage counters or limit store. Design into E7 and E8 |
| REQ-VIS-123 | A limit set to 0 blocks all new usage it covers | T | partial | P1 | judge.py:172 (>= daily_cap) blocks judge starts at 0. Other limits not built |
| REQ-VIS-124 | Org limit counting toward vendor ceiling never set to unlimited | T | missing | P3 | Vendor ceiling is commercial. Cinipal is single tenant |
| REQ-VIS-125 | Vendor-set ceiling bounds every org-level limit | T | missing | P3 | Only meaningful for a hosted product. Depends on REQ-VIS-124 |
| REQ-VIS-126 | Limit below current usage warns and blocks until raised or cycle resets | T | missing | P1 | Depends on usage store (REQ-VIS-122) |
| REQ-VIS-127 | If limits cannot be read, run the investigation and do not report a limit | T | missing | P1 | Fail-open rule. Put it into the REQ-VIS-119 check |
| REQ-VIS-128 | Run reaching per-run spend or team cap pauses until a person approves | R | missing | P2 | No per-run spend. Agent result has no cost (see REQ-VIS-129) |
| REQ-VIS-129 | Every run shows its live cost | R | missing | P1 | cinipal-agent keeps only structured_output and drops usage and duration. Capture them. Subscription auth gives tokens and turns, not dollars |
| REQ-VIS-130 | Worker at its limit warns the channel and explains reset and block | T | missing | P2 | Depends on REQ-VIS-117 |
| REQ-VIS-131 | Worker declines a schedule its usage cannot support; suggests lower frequency | T | missing | P2 | Depends on REQ-VIS-032 and REQ-VIS-117 |
| REQ-VIS-132 | Chat limits: per user 1/s and 5/min; per bot 2/s and 30/min; org 500/min | R | missing | P2 | No per-user limits. Only Slack retry for Claude (flow.py:36-38) |
| REQ-VIS-133 | Triage budget 250/hour and 750/day, separate from deep 30/hour and 100/day | R | missing | P2 | No triage or deep modes (REQ-VIS-099) |
| REQ-VIS-134 | Always-deep alerts use deep budget; triage-mode alerts use triage budget | R | missing | P2 | Depends on REQ-VIS-133 |
| REQ-VIS-135 | Org limit of 15 concurrent sessions incl. follow-ups; excess gets 429 with retry_after | T | missing | P1 | One worker per channel (flow.py:108-112) but no org-wide limit. Add a semaphore in run_agent |
| REQ-VIS-136 | Event-log requests limited to 100 per minute | T | missing | P2 | GET /events has no limit (main.py:125-127) |
| REQ-VIS-137 | Enterprise customers run unlimited manual investigations when auto is limited | R | n/a | - | Enterprise plan entitlement (vendor packaging). Not a Cinipal product fact |
| REQ-VIS-138 | Channel with no new messages for 96 hours stops being read; Resume offered | R | missing | P2 | No inactivity timer. standin closes only archived channels (standin/app.py:297-312) |
| REQ-VIS-139 | Three plans: Standard, Enterprise and Custom | R | n/a | - | Vendor plan packaging and prices. Brief marks pricing claims n/a |
| REQ-VIS-140 | Enterprise and Custom include SSO, SCIM, RBAC, audit logs, spend limits | R | n/a | - | Vendor plan packaging. The features themselves are tracked in specs 06 and 07 |
| REQ-VIS-141 | Standard limited to 100 users and 5 integrations | R | n/a | - | Vendor plan entitlement |
| REQ-VIS-142 | Rate card per million tokens for each model family, four price types | R | n/a | - | Vendor price list. Cinipal runs on a subscription token (no per-token billing) |
| REQ-VIS-143 | Two model families, Resolve Pro and Resolve Pro Fast; incidents default to Fast | R | n/a | - | Vendor model naming and defaults |
| REQ-VIS-144 | Price unit: one Resolve Unit equal to $1 of usage | R | n/a | - | Vendor pricing unit |
| REQ-VIS-145 | Published rates are USD list prices excluding tax; lower rate applies when cut | R | n/a | - | Vendor pricing claim |
| REQ-VIS-146 | Standard billing monthly by card with no commitment | R | n/a | - | Vendor commercial terms |
| REQ-VIS-147 | Enterprise and Custom invoiced against an annual commitment | R | n/a | - | Vendor commercial terms |
| REQ-VIS-148 | Purchasable through AWS Marketplace against an existing agreement | R | n/a | - | Vendor channel |
| REQ-VIS-149 | Primary On-call offer: three months free, no auto-renew, until Dec 31, 2026 | R | n/a | - | Vendor promotion |
| REQ-VIS-150 | Primary On-call offer has vendor-set monthly limit and may restrict use | R | n/a | - | Vendor promotion terms |
| REQ-VIS-151 | Omni trial: up to $1,000 of Resolve tokens for 14 days on AWS | R | n/a | - | Vendor trial offer |
| REQ-VIS-152 | Combined AWS trial: $1,000 tokens plus $1,000 CloudWatch credits | R | n/a | - | Vendor trial offer |
| REQ-VIS-153 | Traversal pricing is quote-based after a use-case walkthrough | T | n/a | - | Vendor sales process |
| REQ-VIS-154 | BYOC: customer pays cloud costs; vendor invoices licence and metered usage | T | n/a | - | Vendor commercial model |
| REQ-VIS-155 | Settings page with Usage and Credit controls tabs | R | n/a | - | Billing UI for a commercial model Cinipal does not have |
| REQ-VIS-156 | Investigations do not start while setup checklist is open; Connect per integration | T | missing | P1 | No setup checklist. make preflight (e2e/preflight.py) is a manual check. Add a checklist gate (E11) |
| REQ-VIS-157 | Investigations run with no KB setup; uploaded docs and skills refine them | T | partial | P2 | KB is copied from kb/ at connector start (kb.py). No upload path. Empty-KB behaviour not tested |
| REQ-VIS-158 | Build entities, dependencies and baselines from integrations, no manual topology | T | missing | P2 | Service cards are hand-written (kb/services/*.md). World model is P2 |
| REQ-VIS-159 | Connection health per integration: connected and needs-attention counts | T | partial | P1 | GET /healthz (main.py:115) reports Socket Mode only. preflight checks tokens and scopes once. No per-integration status |
| REQ-VIS-160 | Primary on-call setup starts with paging-tool test and Investigate-only filter | R | missing | P1 | No paging integration. PagerDuty is in the P1 list |
| REQ-VIS-161 | Change to Handle-pages filter stays pending until a person applies it | R | missing | P2 | Depends on REQ-VIS-160 |
| REQ-VIS-162 | Handle-pages filter shows pages handled, closed and escalated over 30 days | R | missing | P2 | Depends on REQ-VIS-011 and REQ-VIS-160 |
| REQ-VIS-163 | Shadow mode records a decision for every alert while rotation runs unchanged | R | partial | P1 | Every standin alert is investigated and posted with no paging (flow.py run_incident). No decision is recorded (REQ-VIS-011) |
| REQ-VIS-164 | Each action starts at Needs approval; Always allow only after review | R | partial | P1 | Every fix needs Approve (flow.py on_click; messages.py FIX_ACTIONS). No Always allow state. Needs P0 policy engine |
| REQ-VIS-165 | Workers deploy into a channel with type selector and instructions up to 5,000 chars | T | missing | P2 | No Workers. Prompts are fixed in agent/prompt-*.md |
| REQ-VIS-166 | Only org admins run a workspace scan or create an auto-deploy rule | T | missing | P2 | No scan, no roles (E2) |
| REQ-VIS-167 | Draft proposed knowledge updates when an integration connects; pending suggestions | R | partial | P2 | Runbook draft with Approve, Edit and Discard is the pattern (runbook.py; main.py:86-103). Source is incidents, not integrations |
| REQ-VIS-168 | GitHub or Confluence knowledge fetched at investigation time, synced on schedule | R | missing | P2 | KB is a static volume from repo kb/ (kb.py). No connector |
| REQ-VIS-169 | Imported documents read-only; edits made in the source system | R | missing | P2 | Depends on REQ-VIS-168 |
| REQ-VIS-170 | Uploaded docs accept Markdown, text, CSV, TSV, JSON, YAML and PDF | T | missing | P2 | No upload path. KB handles Markdown only |
| REQ-VIS-171 | Newly saved doc or memory shows Publishing until usable | T | missing | P3 | Runbook save is immediate (runbook.py). UI status only |
| REQ-VIS-172 | Connection access restricted per connection to named users, groups, service accounts | T | missing | P2 | No per-connection ACL (E2) |
| REQ-VIS-173 | Company page lists each funding round with date, amount, valuation, lead, source | R,T | n/a | - | Vendor company facts. Brief marks them n/a |
| REQ-VIS-174 | Conflicting dates or amounts for one round: both values and sources shown | R,T | n/a | - | Vendor company facts |
| REQ-VIS-175 | Customer metrics state measured, projected or expected, and the baseline | R,T | n/a | - | Vendor marketing claims |
| REQ-VIS-176 | Customer metrics name the customer or state it is anonymised | R,T | n/a | - | Vendor marketing claims |
| REQ-VIS-177 | Launch entries give the printed date and release state | R,T | n/a | - | Vendor launch timeline |
| REQ-VIS-178 | Benchmark results state sample, baseline and measurement date | R,T | n/a | - | Vendor benchmark marketing. Apply the same rule to Cinipal's own eval results in the eval harness (P1) |
| REQ-VIS-179 | Resolve research results labelled separately from GA features | R | n/a | - | Vendor marketing labelling |
| REQ-VIS-180 | Traversal internal benchmarks labelled as vendor-run | T | n/a | - | Vendor marketing labelling |
| REQ-VIS-181 | Competitor statements labelled as vendor characterisation with source | T | n/a | - | Vendor positioning |
| REQ-VIS-182 | Positioning claims marked as vendor claim or measured result | R,T | n/a | - | Vendor positioning |
| REQ-VIS-183 | Write-action list with default policy and approval accompanies read-only claim | R,T | partial | P1 | Cinipal has six write actions in FIX_ACTIONS (connector/app/messages.py:19), each needing Approve. No default-policy field. Applies to Cinipal's own claims, so not n/a |
