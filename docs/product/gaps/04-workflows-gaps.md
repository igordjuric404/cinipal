# Gap map: End-user workflows (spec 04, Part D)

Source: `docs/product/spec/04-workflows.md`, Part D, REQ-WF-001 to REQ-WF-183 (183 requirements). Tags R (Resolve), T (Traversal), R,T (both) come from the spec. Status and notes were checked against the code: `connector/app/flow.py`, `runbook.py`, `judge.py`, `messages.py`, `main.py`, `kb.py`, `standin/app.py`, `agent/`.

Overall: Cinipal covers the single-alert investigate, fix-approval, verify and runbook loop. Almost everything else in Part D (alert triage and paging, schedules, postmortems, issues, change risk, chat, apps, skills, limits) is missing.

## Summary

| Status | P0 | P1 | P2 | P3 | None (have or n/a) | Total |
|---|---:|---:|---:|---:|---:|---:|
| have | 0 | 0 | 0 | 0 | 4 | 4 |
| partial | 6 | 27 | 12 | 0 | 0 | 45 |
| missing | 1 | 51 | 72 | 8 | 0 | 132 |
| n/a | 0 | 0 | 0 | 0 | 2 | 2 |
| **Total** | **7** | **78** | **84** | **8** | **6** | **183** |

Have (4): 065, 066, 105, 106. n/a (2): 150 (vendor SaaS/self-hosted image split), 157 (pricing claim).

## Top gaps

Build order. Each item lists what to build here and the REQs it unlocks.

1. **Postgres state layer (P0).** Add `connector/app/store.py` with a Postgres connection. Move `events.jsonl` (`eventlog.py`), the in-memory `Flow.proposals` dict (`flow.py`), `runbook-drafts.json` and `standin/app.py` `incidents.json` into tables: `incidents`, `proposals` (requester, approver, state, expires_at, policy), `audit_events`, `decisions`. Unlocks 008, 055, 086, 092, 094. Keep `GET :8070/events` working for the e2e tests.
2. **Web app shell with auth and roles (P0 shell, P1 roles).** New `web/` service in front of the connector: users, roles (org admin, criteria editor, member, read-only), service accounts. Unlocks 022, 071, 081, 087, 093, 117, 144, 155.
3. **Job queue and scheduler (P0 base).** A Postgres-backed queue with `SKIP LOCKED` and interval or cron rows, in `connector/app/scheduler.py`. Used by schedules, the daily digest, the 96-hour idle check, deploy watch and issue re-checks. Unlocks 020, 050, 059, 124, 134.
4. **Policy engine (P0).** New `connector/app/policy.py`. Each action registry entry gets a default of Blocked, Needs approval or Always allow. Precedence is task, team, org, tool default. Unknown tools are blocked; new tools default to Needs approval. Replace the implicit policy in `messages.py` `FIX_ACTIONS`. Covers 079, 080, 082, 083, 096.
5. **Durable approvals (P0).** Store each proposal with `expires_at` (1 hour), `requester` and `permission_checked_at`. Re-check permission in `flow.py` `on_click` and again just before `execute()`. Reject service accounts. Add bulk approve and dismiss. Covers 084 to 089.
6. **Connector tool layer and credentials (P0).** New `connector/app/tools/` registry: each tool declares read or write, parameter schema and connection id. Credentials stay in the connector; the agent container (`agent/bin/cinipal-agent`) keeps none. Replace the hard-coded `ORDERS_SYNC_URL` and FIX_ACTIONS paths with registry entries. Covers 091, 097, 090.
7. **Authenticated generic alert intake (P0).** Replace the unauthenticated `standin/app.py` `POST /alert` with a token-checked `POST /v1/alerts/{source}`. Accept Grafana and generic JSON, and a channelId from the tool. Show the token once. Move fingerprint dedupe (`open_incident`) into the DB. Covers 043, 044, 027.
8. **Alert filters and decision records (P1).** Tables `alert_filters` and `decisions`. Add a `decision` field (would_close, would_escalate, none) to `agent/schema-investigate.json`. Shadow mode writes the decision but no paging call. Covers 001, 002, 008, 009, 013.
9. **Incident state and channel controls (P1).** Table `incident_state` (scratchpad with citations, proactive switch, mute, pause, last activity). `flow.py` `post()` checks it before every proactive message. Quiet and resume phrases go through a small classifier turn. Covers 047, 048, 050 to 053, 055.
10. **Structured investigation output (P1).** Add verdict (Address Now, Address Soon, Alert Needs Update), timeline, next steps, anomalies and an `alert_rule` link to `agent/schema-investigate.json` and `messages.py` `root_cause_message`. Remove the 20000-character read cap in `kb.py` `_read` for linked runbooks. Covers 025, 026, 036, 140.
11. **Criteria store (P1).** `criteria_revisions` table with author, text and Restore. Each decision stores the revision id it used. Covers 015, 016, 019.
12. **Paging adapter with Handle-pages routing (P1).** `connector/app/paging/pagerduty.py`. A Review and apply step shows the exact changes. Pages route to Resolve first and escalate on timeout. Depends on items 4 and 8. Covers 003, 004, 007, 012, 024.
13. **Audit log and Activity view (P1).** `audit_events` with requester, approver, policy applied, outcome and originating alert, plus a status Unknown for timeouts (`execute()` currently reports every exception as "did not reach orders-sync"). CSV export and an admin-only history view. Covers 092 to 095.
14. **Metering and limits (P1).** `usage_events` tagged by trigger type (human, auto, alert, worker) and a `limits` table. Generalise the judge.py pre-start check into a limit check before each investigation. Covers 011, 114, 115, 159, 178 to 183.
15. **Skills loader (P1).** `connector/app/skills.py` reads `kb/skills/<name>/SKILL.md`, body only, with name and description validation (1 to 64 characters, no doubled hyphens; description up to 1024). Feeds the investigate and ask prompts. Covers 162 to 164, 168, 076.
16. **Postmortem turn (P1).** New `agent/prompt-postmortem.md` and schema, built from the events log (root_cause_posted, fix events). Reconcile against the initial analysis. Save drafts the way `runbook.py` does (Approve, Edit, Discard). Covers 069 to 075, 077.
17. **REST and MCP surface (P1).** New `connector/app/api.py` (or a separate service). Expose investigate, read_investigation, list_investigations, telemetry query and a caller-auth check. Covers 138, 145, 146, 151, 152.
18. **Chats and per-user access (P1).** Chats table, per-user session fork (`flow.py` `sessions` is per channel today), member roles checked in `on_mention`, and per-user rate limits (REQ 139). Covers 137, 138, 141 to 143, 144.
19. **Issues model (P2).** `issues` and `issue_links` tables. Match on root-cause summary and component. Daily re-check through item 3. Covers 122 to 126, 128.
20. **Feedback and Right or Wrong call buttons (P2).** Feedback table linked to decisions and criteria revisions. Two buttons added in `messages.py` and handled in `main.py`. Covers 017, 018.
21. **GitHub App integration and PR review (P2).** GitHub connector via item 6, with App permissions as in REQ 133. PR review turn and a fix-PR path. Covers 129 to 133, 166, 099.
22. **Deploy watch and rollback action (P2).** Deploy events, checks at 5 and 15 minutes through item 3, and a `rollback` entry in FIX_ACTIONS under the policy engine. Covers 103, 104, 134 to 136.

## Epics

| # | Epic | Goal | REQ ids | Depends on | Size |
|---|---|---|---|---|---|
| E1 | Platform base: roles, audit, metering, limits | Users and roles, audit trail, usage metering and limit checks | 011, 081, 087, 092, 093, 094, 095, 114, 115, 117, 139, 144, 157, 178 to 183 | none (Top gaps 1 to 3) | L |
| E2 | Policy engine, approvals and connectors | Blocked, Needs approval, Always allow; durable approvals; credential-holding tool layer | 068, 079, 080, 082 to 086, 088 to 091, 096, 097, 101, 103, 105, 106, 133 | E1 | XL |
| E3 | Alert intake, filters and paging | Authenticated intake, alert filters, Handle-pages routing, paging adapter | 001 to 004, 007, 012, 014, 022 to 024, 027, 034, 041 to 045 | E1, E2 | L |
| E4 | Triage decisions and reporting | Decision records, shadow mode, verdicts, digest, alert-thread replies | 005, 006, 008 to 010, 013, 020, 021, 025, 026, 033, 035 to 040 | E3, E1 | L |
| E5 | Criteria, feedback and tuning | Escalation criteria with revisions, feedback capture, alert tuning drafts | 015 to 019, 028 to 032, 119 | E4 | M |
| E6 | Knowledge, skills, memory, custom workers | SKILL.md loader, memory proposals, custom mission workers | 160 to 170 | E1 | M |
| E7 | Incident co-pilot and worker fleet | Scratchpad, quiet and mute controls, private chat, stop and restart, fleet view | 046 to 058, 062 to 067, 171 to 177 | E1, E8 | L |
| E8 | Scheduled work, triggers and background tasks | Schedules, expiry, task lifecycle, triggers, channel-context runs | 059 to 061, 107 to 113, 116, 118, 120, 121, 127 | E1 | M |
| E9 | Postmortems and issues | Postmortem turn with template and reconcile; Issues linked to investigations | 069 to 078, 122 to 126, 128 | E4, E1 | M |
| E10 | Change risk and self-healing | PR review, fix PRs, deploy watch, rollback, scoped autonomy | 098, 099, 100, 102, 104, 129 to 132, 134 to 136 | E2, E3, E8 | XL |
| E11 | Chat, API/MCP, visuals and apps | Chats, REST and MCP surface, visuals, apps, analytics | 137, 138, 140 to 143, 145 to 156, 158, 159 | E1, E4, E2 | L |

## Full table

| REQ id | requirement (short) | R/T | status | prio | notes / Cinipal file or what to build |
|---|---|---|---|---|---|
| REQ-WF-001 | Alert filter from condition set with live 24-hour match count | R | missing | P1 | No filter model. Alerts go straight to standin/app.py POST /alert, deduped only by fingerprint. Add filters table (Postgres) and a match counter over stored alert history. |
| REQ-WF-002 | Three filter levels: Off, Investigate, Handle pages | R | missing | P1 | Only an implicit rule exists: every inc- channel is investigated (flow.py on_channel_created). Needs filter store and a paging integration. |
| REQ-WF-003 | Filter change to or from Handle pages pending until admin Review and apply | R | missing | P1 | No roles or admins anywhere in connector/. Needs roles (see 081) and a two-step config change. |
| REQ-WF-004 | Review and apply shows paging-tool changes or manual steps | R | missing | P1 | No paging integration. Depends on the paging adapter (see 007). |
| REQ-WF-005 | Handle-pages filter always runs deep investigation, no mode choice | R | partial | P1 | Every alert runs the single investigate turn (flow.py run_incident, agent/prompt-investigate.md). No filter levels, no Handle-pages setting. |
| REQ-WF-006 | Investigate filter offers Adaptive, Triage, Always deep | R | missing | P1 | One fixed investigate depth. Add a per-filter mode field and a triage prompt (agent/prompt-triage.md) next to prompt-investigate.md. |
| REQ-WF-007 | Pages route to Resolve first; engineer paged only on escalation or timeout | R | missing | P1 | No paging tool code (no PagerDuty or Opsgenie client in the repo). Add connector/app/paging/ adapter behind the policy engine (see 079). |
| REQ-WF-008 | Each paging alert records exactly one decision state | R | missing | P1 | No decision record. events.jsonl has no decision type. Add decisions table: one row per page, enum Closed, Escalated, Would close, Would escalate, none. |
| REQ-WF-009 | Decision shows plain reason, cited evidence, time-to-decision | R | partial | P1 | Root cause post shows summary, evidence and ruled_out (messages.py root_cause_message). standin/app.py incident_outcome gives rc_secs and resolve time. No decision reason field, no time-to-decision stored per page. |
| REQ-WF-010 | Close allowed only with cited evidence; unconfirmed close escalates | R | missing | P1 | Nothing closes a page. verify turn (agent/prompt-verify.md, schema-verify.json) confirms only fix recovery. Grafana resolve closes the channel in standin/app.py resolve_incident. |
| REQ-WF-011 | Escalate immediately when credit limit is reached | R | missing | P1 | No credit or usage counter. Needs metering (see 183). judge.py daily cap is demo-only. |
| REQ-WF-012 | Page acknowledged, resolved or reassigned by a person is left unchanged | R | missing | P1 | No paging integration to read page state. Depends on 007. |
| REQ-WF-013 | Investigate mode records Would close and Would escalate without changing paging | R | missing | P1 | No shadow decision. Add decision field to agent/schema-investigate.json; record it in decisions with no paging write. |
| REQ-WF-014 | Admin chooses close method: Resolve alert group or Acknowledge only | R | missing | P2 | No paging integration and no admin setting. Depends on 007 and 003. |
| REQ-WF-015 | Escalation criteria as free text up to 40,000 characters, with revisions and Restore | R | missing | P1 | No criteria store. Add criteria_revisions table (author, text, created_at) and a Restore action in the web app. |
| REQ-WF-016 | Criteria change applies to next page only, not to earlier investigations | R | missing | P1 | Depends on 015. Decision rows must store the criteria revision id they used. |
| REQ-WF-017 | Feedback on a decision: looks-right or needs-work, should-have-paged, comment | R | missing | P2 | No feedback capture anywhere in the repo. Add feedback table linked to decision and criteria revision. |
| REQ-WF-018 | Slack Right call and Wrong call buttons on each decision | R | missing | P2 | Button pattern exists (messages.py fix_proposal_message, main.py @app.action). Add two actions and handlers that write feedback rows. |
| REQ-WF-019 | Slack criteria proposal: Approve (new revision), Adjust, Reject, with role check | R | missing | P2 | Needs roles (081) and criteria revisions (015). Reuse the approve-button pattern in flow.py on_click. |
| REQ-WF-020 | Daily digest at 09:00 Pacific to primary on-call, covering 24 hours | R | missing | P1 | No scheduler and no on-call roster. Needs the durable scheduler (see 059) and an on-call source from the paging adapter. |
| REQ-WF-021 | Digest can also post to up to 10 extra channels | R | missing | P1 | Depends on 020. Slack post helper exists (flow.py post). |
| REQ-WF-022 | On-call and Investigations page filters by decision and exports CSV with decisions | R | missing | P2 | No web app and no decision data. Depends on the web shell (Top gap 2) and 008. |
| REQ-WF-023 | Optional note with decision and reason posted to paging tool, off by default | R | missing | P2 | Depends on 007 and 008. Default off, one setting per team. |
| REQ-WF-024 | If Resolve cannot close a page in the paging tool, it escalates instead | R | missing | P1 | Depends on 007 and 010. |
| REQ-WF-025 | Alert Workers reply in the alert thread with one verdict label | T | partial | P1 | Status and root cause are posted in the incident channel top level (flow.py post), not in a thread on the alert. No verdict label. Verdict enum goes in agent/schema-investigate.json. |
| REQ-WF-026 | Verdict derived from telemetry, prior investigations, tickets and discussion | T | partial | P1 | Telemetry (cinipal-logs, cinipal-metrics) and prior notes (kb.py seen_before) feed the investigation (agent/prompt-investigate.md). No verdict field, no ticket or team-discussion input. |
| REQ-WF-027 | Duplicate fire of an investigated alert gets one response; duplicates link to it | T | partial | P1 | standin/app.py ignores a firing alert whose fingerprint is still open (one channel). No link record for duplicates after the incident closes. |
| REQ-WF-028 | User corrects a verdict by @mention; Worker re-investigates when context changes | T | missing | P1 | Mention turn only answers (flow.py _handle_mention, agent/prompt-ask.md). No re-investigate path. |
| REQ-WF-029 | Alert-handling policy as plain-language custom instructions, no regex | T | missing | P2 | Prompts are fixed files baked into the agent image (agent/prompt-*.md). Add a channel-instructions store read into the prompt input. |
| REQ-WF-030 | Alert Intelligence switchable per channel with per-channel instructions | T | missing | P2 | No per-channel settings table. Depends on 029. |
| REQ-WF-031 | /traversal alert-summary period report classifying fires | T | missing | P2 | No slash commands (slack/cinipal.manifest.yaml has none). Needs alert history store and a report turn. |
| REQ-WF-032 | Tune Alert Definition drafts an updated alert rule for review and apply | T | missing | P2 | No alert-rule writer. Grafana rules are YAML in demo/grafana/alerting/. A draft would be a diff saved like runbook.py drafts. |
| REQ-WF-033 | Alert sharing a root cause with an investigated alert reuses its finding | T | partial | P1 | kb.py seen_before counts runbook notes; the investigate prompt reads runbooks/ and incidents/ (agent/prompt-investigate.md). No finding reuse keyed on root cause. |
| REQ-WF-034 | Alert channels typed Alert, Change event or General; only Alert auto-investigates | R | partial | P1 | Only the name prefix decides (flow.py on_channel_created, PREFIX from INCIDENT_CHANNEL_PREFIX). No channel type table. |
| REQ-WF-035 | Investigation reads every knowledge item tied to the alert and its teams | R | partial | P1 | Investigate prompt reads runbooks/ and incidents/ matched by name (agent/prompt-investigate.md). KB is a read-only volume (kb.py). No team or structured alert links. |
| REQ-WF-036 | Runbook linked to an alert rule is used in full whenever it fires | R | partial | P1 | Link is prose only: kb/runbooks/stale-prices.md says "Alert: StalePrices". kb.py _read caps reads at 20000 characters. Needs alert_rule front matter and an uncapped read. |
| REQ-WF-037 | Resolve replies in the alert thread for every investigated alert | R | partial | P1 | Replies go to the incident channel (flow.py post, reply), not the alert message thread. Same gap as 025. |
| REQ-WF-038 | Adaptive mode weighs impact, runbook findings and past engagement | R | missing | P2 | No engagement signals stored (views, reactions, clicks). Depends on 006 and a signal capture table. |
| REQ-WF-039 | Continue Investigation escalates a Triage to deep investigation at any time | R | missing | P1 | No Triage mode exists (see 006). |
| REQ-WF-040 | Replying "go deeper" in a Triage thread continues as chat, not a deep run | R | missing | P2 | No Triage thread. Mention handling (flow.py _handle_mention) answers in place only. Depends on 006 and 151. |
| REQ-WF-041 | No paging or routing change without write access and an enabled policy | T | partial | P1 | Cinipal never pages or changes routing (no such code). Fix writes need a person's click (flow.py on_click). No per-connection write-access setting. |
| REQ-WF-042 | Worker without write access gives verdict and recommendation only | T | partial | P1 | Agent container is read-only (agent/bin/cinipal-agent, dontAsk and deny rules). Fix buttons still appear. No per-connection write-access flag. |
| REQ-WF-043 | Joins incident channel from authenticated webhook with channelId; token shown once | R | partial | P1 | Join is driven by the Slack channel_created event (main.py, flow.py join). standin/app.py POST /alert has no token and ignores any channel id from the tool. Add authenticated intake. |
| REQ-WF-044 | Invited to a channel matching a wildcard pattern starts investigation | R | partial | P1 | flow.py on_channel_created matches a literal prefix (startswith), with no pattern list. The bot joins by itself (conversations_join), not by invite. |
| REQ-WF-045 | Auto-deploy only into public channels whose name matches a rule | T | partial | P2 | Prefix match only. No check of channel visibility (flow.py on_channel_created). Add a conversations_info is_private check. |
| REQ-WF-046 | Answer every @mention in an incident channel regardless of quiet settings | R,T | partial | P1 | Mentions are answered in inc- channels that have an investigate session (flow.py answer_question). Without a session the bot says so. Outside inc- channels it refuses (_handle_mention). |
| REQ-WF-047 | Proactive posting switch: when off, only agent summary and mention replies | R | missing | P1 | No switch. Every milestone is posted (flow.py run_incident, update and post calls). Add a per-channel setting checked in post(). |
| REQ-WF-048 | One agent summary message updated in place, pinned when the setting is on | R | partial | P1 | The status message is updated in place (flow.py status_ts and update). Nothing is pinned for incidents: pins_add is used only by judge.py. Add pin setting. |
| REQ-WF-049 | New joiner gets a private catch-up summary when the setting is on | R | missing | P2 | member_joined_channel is received and ignored (main.py on_member_joined). Needs chat.postEphemeral and a catch-up turn. |
| REQ-WF-050 | Stop reading an incident channel after 96 hours without messages; Resume button | R | missing | P2 | No idle tracking per channel. Needs last-activity timestamps and the scheduler (see 059). |
| REQ-WF-051 | @mention resumes a paused channel and catches it up on missed messages | R | missing | P2 | Depends on 050. Mentions are answered (flow.py) but no catch-up of missed messages exists. |
| REQ-WF-052 | A channel member mutes proactive updates for everyone; mentions still answered | R | missing | P2 | No mute state. Depends on 047. |
| REQ-WF-053 | Natural-language quiet and resume commands last for the incident | R | missing | P2 | No command parsing. judge.py on_message reads messages for the judge only. Add a classifier turn for quiet and resume phrases. |
| REQ-WF-054 | Incident Worker speaks only when it has something worth the room's attention | T | partial | P2 | Cinipal speaks at fixed milestones only (flow.py), so it stays quiet on chatter by design. No importance judgement exists for proactive posts. |
| REQ-WF-055 | Scratchpad holds impact, conclusions, mitigation, remaining risk and evidence, cited | T | missing | P1 | No scratchpad store. Investigate result (agent/schema-investigate.json) carries root cause and evidence only. Add incident_state table updated per turn. |
| REQ-WF-056 | User pulls a highlighted scratchpad line into private chat as context | T | missing | P2 | Depends on 055 and 057. |
| REQ-WF-057 | Private chat messages never appear in the shared channel | T | missing | P2 | No private chat. Needs a per-user thread store and a turn that takes user context. |
| REQ-WF-058 | Typing in a Worker web activity feed does not post to the channel | T | missing | P2 | No web activity feed. Depends on the web shell (Top gap 2). |
| REQ-WF-059 | User creates, lists, edits and deletes the Worker's own schedules; asks when ambiguous | T | missing | P1 | No schedules. Needs schedule table and a durable scheduler (Top gap 3). Ambiguity prompt goes in a new schedule turn. |
| REQ-WF-060 | Recurring schedule above daily expires 12 hours to 3 days after first run | T | missing | P2 | Depends on 059. Expiry rule belongs in the scheduler. |
| REQ-WF-061 | Worker warns before a schedule expires; any edit restarts its lifetime | T | missing | P2 | Depends on 059 and 060. |
| REQ-WF-062 | Stopping a Worker halts proactive work, clears schedules, keeps history and @ answers | T | missing | P2 | No worker status. judge.py ends only its own run. Add worker status field and a stop action. |
| REQ-WF-063 | Anyone in the channel can stop the Worker; the stop message names who stopped it | T | missing | P2 | No stop action. Reuse the button pattern in flow.py on_click, and post the stopper's name. |
| REQ-WF-064 | Restarting a stopped Worker restores its previous type and instructions in the form | T | missing | P3 | No start form, no worker type or instruction store. Depends on 062 and the web app. |
| REQ-WF-065 | Verifies recovery against live telemetry and reports whether service is recovering | R,T | have | - | verify turn (agent/prompt-verify.md, schema-verify.json recovered) then recovery_message (messages.py), flow.py execute. |
| REQ-WF-066 | A deployed fix is not treated as recovery | T | have | - | flow.py execute runs verify on live metrics after the fix call. An HTTP 2xx alone does not count as recovery. Deploy-specific checks are missing (see 134). |
| REQ-WF-067 | When the root cause is known at arrival, effort goes to impact and verification | T | missing | P2 | No known-cause fast path. Investigate always runs the full prompt (agent/prompt-investigate.md), even when a runbook matches (kb.py seen_before). |
| REQ-WF-068 | Write mitigation proposed in an incident waits for approval; only enabled write tools | R | partial | P0 | Fix waits for an Approve click (flow.py on_click). The enabled write set is the fixed six-entry FIX_ACTIONS table (messages.py). No per-tool policy (see 079). |
| REQ-WF-069 | Worker posts a draft postmortem once the room agrees the incident is resolved | T | missing | P1 | No postmortem turn. runbook.py drafts a runbook after recovered (runbook.py draft). No consensus signal. |
| REQ-WF-070 | User requests a postmortem by mention after resolution, with optional steering text | T | missing | P1 | Mention turn only answers questions (flow.py answer_question). Needs a postmortem turn type. |
| REQ-WF-071 | Postmortem requested in web app from description, channel link or both | T | missing | P1 | No web app. Depends on the web shell and 069. |
| REQ-WF-072 | Postmortem reconciles the initial investigation with the channel record | T | missing | P1 | Data exists: events.jsonl root_cause_posted and fix events. No reconciling turn or markup of correct, off or unseen points. |
| REQ-WF-073 | Postmortem sections: Summary, Timeline, 5 Whys, initial analysis, suggested alerts and tests | T | partial | P1 | runbook.py note_body writes an incident note with root cause, fix and recovery (plain code). No timeline, 5 Whys or suggested alerts. |
| REQ-WF-074 | Postmortem includes a candid self-evaluation of the Worker | T | missing | P2 | Depends on 069. No self-evaluation in any prompt. |
| REQ-WF-075 | User edits a postmortem by follow-ups in thread or web app; result is a draft | T | missing | P1 | No postmortem thread. runbook.py draft and decide pattern could be reused. |
| REQ-WF-076 | Resolve postmortems follow the team template, which can be stored as a skill | R | missing | P1 | No templates or skills. kb/ holds only services, runbooks and incidents. Depends on 162. |
| REQ-WF-077 | Resolve postmortem: impact, timestamped timeline, root cause, went well and not, action items | R | partial | P1 | Same base as 073: incident note has root cause and fix only. No impact, timeline or action-item sections. |
| REQ-WF-078 | Postmortem draft attached to a chat or task output as a shareable artifact | R | missing | P2 | No artifact store. Depends on 069 and 137. |
| REQ-WF-079 | Each write action has one organization-level policy: Blocked, Needs approval, Always allow | R,T | partial | P0 | Every fix needs an Approve click (flow.py on_click). No policy setting and no Blocked or Always-allow value. Add policy table; FIX_ACTIONS entries (messages.py) get a policy field. |
| REQ-WF-080 | Team or task policy overrides organization policy; most specific applies | R | missing | P1 | No teams, tasks or policy hierarchy. Depends on 079 and roles (081). |
| REQ-WF-081 | Only an organization admin can make a task less strict than the levels above | R,T | missing | P1 | No roles or admin concept in connector/ or standin/. Needs a users and roles table (see Top gap 2). |
| REQ-WF-082 | New Resolve tool starts at Needs approval; unrecognised tool is blocked | R | partial | P0 | An action not in FIX_ACTIONS gets no buttons (messages.py fix_plan, why_not). Default for new tools is a code change, not a policy default. |
| REQ-WF-083 | MCP tool treated as a write tool unless it can be confirmed read-only | R | missing | P1 | No MCP client. Depends on the connector tool layer (see 097). |
| REQ-WF-084 | Approval request shows the exact tool and arguments fixed at filing, reason and evidence | R,T | partial | P0 | fix_proposal_message shows action, parameter, target and reason, and the plan is stored at filing (flow.py proposals). Evidence sits in the earlier root-cause post, not on the approval card. |
| REQ-WF-085 | Approved action runs exactly as proposed; permission re-checked at approval and before run | R,T | partial | P0 | execute() runs the stored plan (flow.py), so it matches the proposal. No permission check: only is_bot and USLACKBOT are rejected at click (flow.py on_click). |
| REQ-WF-086 | Approval request expires after one hour; expired action must be proposed again | T | missing | P1 | Pending proposals never expire (flow.py self.proposals, in memory only). Add expires_at to the proposal record. |
| REQ-WF-087 | Service accounts cannot approve actions | T | partial | P1 | Bot users and USLACKBOT are rejected at click (flow.py on_click). Any non-bot Slack user can approve (CLAUDE.md gotcha). No service-account concept. |
| REQ-WF-088 | Requester can approve own request when they can use the needed connection | T | missing | P2 | No requester identity on proposals; the alert is the only origin. Add requester field and connection check. |
| REQ-WF-089 | Several pending approvals approved or dismissed at once, each with its own outcome | T | missing | P2 | One proposal, one message, two buttons (messages.py fix_proposal_message). Needs a bulk view in the web app. |
| REQ-WF-090 | GitHub action runs as the approver's own identity; no fallback to shared credentials | R | missing | P1 | No GitHub integration. Depends on the credential layer (see 091) and the tool layer (see 097). |
| REQ-WF-091 | Approver's GitHub user token stored encrypted for at most 8 hours, not refreshed | R | missing | P1 | No credential store. Secrets live only in .env (CLAUDE.md, README). Needs encrypted token table with a key outside the DB and an expiry job. |
| REQ-WF-092 | Every action recorded with requester, approver, policy applied, outcome and originating alert | R,T | partial | P0 | events.jsonl records fix_proposed, fix_approved (user_id), fix_executed (http_status) and proposal_id (flow.py). No requester, policy or alert id field. Move to an audit table in Postgres. |
| REQ-WF-093 | Activity tab: Time, Integration, Action, Investigation, Requester, Status; 90 days; CSV | T | missing | P1 | No tab or CSV. orders-sync GET /admin/audit lists demo fix calls only. Depends on the web shell and 092. |
| REQ-WF-094 | Action History is admin-only and links each proposal ID to its audit events | R | partial | P1 | proposal_id is on every fix event (flow.py events.add) and in orders-sync audit. No admin-only view and no roles. |
| REQ-WF-095 | Action with unknown outcome after timeout is marked Unknown and not retried | R | partial | P1 | execute() uses a 30 s timeout. It does not retry (good), but every exception is reported as "did not reach orders-sync", and there is no Unknown status. |
| REQ-WF-096 | PagerDuty action from a Worker or service account always needs approval | T | missing | P2 | No PagerDuty client. Depends on 007 and 079. |
| REQ-WF-097 | Traversal runs a write only through a connection with write access and an enabled policy | T | missing | P0 | No connection model. The write target is hard-coded: ORDERS_SYNC_URL in flow.py, paths in messages.py FIX_ACTIONS. Build a connector layer that holds credentials outside the agent. |
| REQ-WF-098 | Self-healing fix applied only after evidence supports it, is validated, applied and verified | T | partial | P2 | Investigate requires evidence (agent/prompt-investigate.md). Verify runs after the fix (flow.py execute). No validation stage before apply. |
| REQ-WF-099 | Self-healing sequence: plan, branch, draft PR, validation checks, apply and verify | T | missing | P2 | No code-change pipeline. Depends on the GitHub integration (see 132). |
| REQ-WF-100 | User grants scoped autonomy in chat for named fix types and services; scope confirmed back | T | missing | P2 | No autonomy settings. Needs scoped rules in the policy engine (see 079) and a chat confirmation step. |
| REQ-WF-101 | Action Plans run only after every owner approves and every access grant is in place | R | missing | P2 | No multi-step plans. Depends on 079, 086 and 089. |
| REQ-WF-102 | Recovery and expected version verified before closing the related Issue | R | partial | P2 | verify turn checks recovery (agent/prompt-verify.md) but not the deployed version. No Issue to close (see 122). |
| REQ-WF-103 | Roll-back is a policy-permitted action, recorded like any other action | R | missing | P2 | FIX_ACTIONS has no rollback entry (messages.py). Add a rollback action and a deploy endpoint in orders-sync, under the policy engine. |
| REQ-WF-104 | Deployment Worker rolls back a failed deploy before proposing a fix | T | missing | P2 | No deploy events in the connector. Depends on 134 and 103. |
| REQ-WF-105 | An agent cannot approve its own proposed action or change its own policy | R,T | have | - | Agent container is read-only with no Slack token and no policy access (agent/bin/cinipal-agent). Approval is a Slack click handled in flow.py on_click, and fix headers come from the connector. |
| REQ-WF-106 | A Needs-approval action waits in the approval card until a person approves or rejects | R | have | - | flow.py on_click keeps the proposal pending until a non-bot user clicks Approve or Deny (messages.py buttons). Expiry is missing (see 086). |
| REQ-WF-107 | Background task created in plain language from chat, Slack thread or web UI | R | missing | P2 | No tasks. Depends on the task store (see 110 and 112) and the web shell. |
| REQ-WF-108 | Task creation confirms post channel and schedule before the task is created | R | missing | P2 | Depends on 107. |
| REQ-WF-109 | Task triggers: schedule (interval or cron), event (channel watch or deploy) and on-demand | R | partial | P2 | Event trigger: channel_created (flow.py on_channel_created) and Grafana webhook (standin). On-demand: judge button (judge.py). No schedule trigger, no task object. |
| REQ-WF-110 | Task has one reporting destination: channel or thread, DM, Teams or task page | R | partial | P2 | Reports go to the incident channel only (flow.py post). One fixed destination, not configurable per task. |
| REQ-WF-111 | Personal agents deliver privately by default and post publicly only if allowed | R | missing | P2 | No personal agents. Depends on 107. |
| REQ-WF-112 | Task lifecycle: active, paused, done, canceled; one run does not end a recurring task | R | missing | P2 | No task lifecycle. Depends on 107 and the scheduler (see 059). |
| REQ-WF-113 | A running task can file its own follow-up tasks | R | missing | P3 | Depends on 107 and 112. |
| REQ-WF-114 | Credit caps pause scheduled runs; Run now continues unless Block manual work is set | R | missing | P1 | No credit model. judge.py daily start cap (JUDGE_DAILY_CAP) is demo-only and does not pause runs. Needs metering (see 183). |
| REQ-WF-115 | Traversal scheduled investigations are metered as Auto-triggered | T | missing | P1 | No metering. Depends on the metering model (see 179). |
| REQ-WF-116 | Channel-join trigger matches channel name, topic or description | T | partial | P2 | Name prefix only (flow.py on_channel_created). No topic or description match. |
| REQ-WF-117 | Only organization admins register, view or delete Slack triggers | T | missing | P1 | No triggers and no roles. Depends on 081. |
| REQ-WF-118 | Trigger conditions case-sensitive; show-channel-triggers lists active triggers | T | partial | P2 | Match is case-sensitive (Python startswith). No inspect command or listing. |
| REQ-WF-119 | A channel's custom instruction applies to every future investigation until changed | T | missing | P2 | No channel instructions (see 029). Investigate prompt is fixed (agent/prompt-investigate.md). |
| REQ-WF-120 | A Worker's schedule runs with the Worker's full channel context | T | missing | P2 | No schedules (see 059). Investigate gets channel_name and alert_text only (flow.py run_incident). |
| REQ-WF-121 | A Worker wakes on channel signals and on its timers even when otherwise dormant | T | partial | P2 | Wakes on Slack events (main.py: channel_created, app_mention, message) and on Grafana webhooks (standin). No timers. Depends on 059. |
| REQ-WF-122 | Resolve links an investigation to an existing Issue or creates one for a new problem | R | missing | P1 | No issue model. Add issues and issue_links tables; use the root-cause summary and component (agent/schema-investigate.json) as the match key. |
| REQ-WF-123 | Resolve merges duplicate Issues and reopens a resolved Issue when the problem returns | R | missing | P2 | Depends on 122. |
| REQ-WF-124 | Resolve re-checks open Issues daily and updates status and next steps | R | missing | P2 | Depends on 122 and the scheduler (see 059). Re-check turn would read live telemetry. |
| REQ-WF-125 | User tracks any investigation as an Issue and unlinks a wrong one | R | missing | P2 | Depends on 122. Needs web app or Slack action. |
| REQ-WF-126 | Issue shows current status, timeline of linked investigations and fix progress | R | missing | P2 | Depends on 122 and the audit table (see 092). |
| REQ-WF-127 | An Issue Workflow Task runs on a schedule across open Issues | R | missing | P3 | Depends on 107 (tasks) and 124. |
| REQ-WF-128 | Root causes from closed pages are tracked as Issues so Resolve can drive remediation | R | missing | P2 | Depends on 122 and 010. Nearest today: kb/incidents notes read by kb.py. |
| REQ-WF-129 | PR-review Worker replies in the PR thread with a risk verdict and cited evidence | T | missing | P2 | No PR review. Depends on the GitHub integration (see 133) and a review turn. |
| REQ-WF-130 | Traversal verdicts use the labels Risky, Caution and Safe to merge | T | missing | P2 | Depends on 129. |
| REQ-WF-131 | PR-check comment shows affected services, why it breaks, precedent and a fix | T | missing | P2 | Depends on 129. Service notes exist in kb/services/ but there is no dependency graph. |
| REQ-WF-132 | Resolve opens fix PRs in the customer repository with evidence; customer merges | R | missing | P2 | No GitHub write path. Depends on the connector tool layer (see 097) and credentials (see 091). |
| REQ-WF-133 | App for GitHub write tools requires Read and write on Contents, Pull requests, Actions | R | missing | P1 | No GitHub App. Record the required permissions in the connector config when the integration is added. |
| REQ-WF-134 | Deploy watch runs post-deploy checks at 5 and 15 minutes and posts findings | R | missing | P2 | No deploy events and no scheduler. Depends on 059 and a deploy event source. |
| REQ-WF-135 | Deploy watch compares system behaviour before and after each deploy | T | missing | P2 | Depends on 134 and a baseline store (world model, P2). |
| REQ-WF-136 | A bad-deploy alert on a Deployment Worker triggers rollback before any code fix | T | missing | P2 | Depends on 103 and 134. |
| REQ-WF-137 | Resolve chats owned by Me or Organization; shareable by link or pinned to a team | R | missing | P1 | No chat object. Q&A exists only as Slack threads (flow.py answer_question). Needs chats table and web app. |
| REQ-WF-138 | Resolve escalates a standalone chat to deep investigation via Deep Investigation or /rca | R | missing | P1 | No standalone chat and no slash commands (slack/cinipal.manifest.yaml). Depends on 137 and 151. |
| REQ-WF-139 | Chat rate limits per user, bot and organization per second and minute | R | missing | P2 | No user or org rate limits. flow.py RETRY_DELAYS retries model 429s only. Add a token-bucket limiter at the intake layer. |
| REQ-WF-140 | Investigation returns root cause with High, Medium or Low confidence, citations, anomalies, timeline, next steps | T | partial | P1 | Root cause, confidence (high, medium, low), timestamped evidence and ruled_out exist (messages.py root_cause_message, schema-investigate.json). No anomalies, timeline or next steps fields. |
| REQ-WF-141 | Follow-up reuses the same session; changing the time window needs a new investigation | T | partial | P1 | Ask reuses the channel's investigate session (flow.py answer_question, sessions dict). No analysis time-window concept and no rule that a window change starts a new investigation. |
| REQ-WF-142 | Follow-up to another person's investigation runs in the asker's own copy (Send in new session) | T | missing | P2 | One session per channel (flow.py sessions). Needs per-user session fork. |
| REQ-WF-143 | Slack investigation runs under the asker's access and posts where it started | T | partial | P1 | Answers post in the mention thread (flow.py reply). The agent uses one shared read-only access to Loki and Prometheus, not the asker's identity. |
| REQ-WF-144 | Read-only Traversal members cannot start investigations from Slack or Teams | T | missing | P1 | No member roles. Any Slack user can mention the bot and start an answer (flow.py on_mention). Depends on roles (081). |
| REQ-WF-145 | MCP investigate call defaults to lightning depth; mode default runs full depth | T | missing | P2 | No MCP and no depth modes (see 006). |
| REQ-WF-146 | Traversal MCP server exposes the 11 listed investigation, knowledge and worker tools | T | missing | P1 | No MCP server. Add an MCP surface beside the REST API (see Top gap 17). |
| REQ-WF-147 | send_to_worker writes to the Worker's web activity feed, not its Slack channel | T | missing | P2 | No web activity feed. Depends on 058. |
| REQ-WF-148 | Traversal visuals are static and expand in the web app; Escape returns to the answer | T | missing | P2 | No visuals. Depends on the web shell. |
| REQ-WF-149 | Visual types: health board, trend card, comparison board, timeline report, topology map, noise board | T | missing | P2 | No visual rendering. Grafana dashboards exist (demo/grafana/dashboards); they are not in-chat visuals. |
| REQ-WF-150 | Traversal images in Slack and Teams are available on SaaS only | T | n/a | - | Vendor hosting split (SaaS versus self-hosted). Cinipal is a self-hosted single tenant, so the split does not apply. The visuals are covered by 148 and 149. |
| REQ-WF-151 | Resolve MCP and API expose investigation, telemetry queries and investigation retrieval | R | missing | P1 | Telemetry helpers cinipal-logs and cinipal-metrics run only inside the agent container (agent/bin). Only GET :8070/events is served (main.py). No public API. |
| REQ-WF-152 | Resolve custom agents authenticate with the caller's existing auth and permissions | R | missing | P2 | No custom agents and no caller identity. Depends on 151 and roles (081). |
| REQ-WF-153 | Resolve app published from any chat after title and owners are confirmed | R | missing | P2 | No apps. Depends on the web shell and 137. |
| REQ-WF-154 | Each app update creates a version; owners can roll back to any earlier version | R | missing | P2 | No apps. Depends on 153. |
| REQ-WF-155 | Only app owners publish, roll back, rename, relabel or delete; others view and comment | R | missing | P2 | No apps and no roles. Depends on 153 and 081. |
| REQ-WF-156 | Live app data loads with the viewer's own access; build-time data visible to all | R | missing | P2 | No apps. Depends on 153 and 151. |
| REQ-WF-157 | Users pay only for chats used to build and interact with an app | R | n/a | - | Pricing claim, not a product behaviour requirement for Cinipal. Revisit only if billing is added (P3). |
| REQ-WF-158 | Analytics exports charts as CSV or PNG; keeps filters and dates in URL | T | missing | P2 | No analytics UI. Grafana already exports panels as PNG and CSV, but Cinipal has no own analytics. Depends on the web shell. |
| REQ-WF-159 | Analytics shows sessions, active users and new users over 7, 30, 90 days | T | missing | P2 | No usage data beyond events.jsonl. Depends on metering events (see 179) and the web shell. |
| REQ-WF-160 | Custom Worker takes a required plain-language mission at deploy time, up to 5000 characters | T | missing | P2 | No custom worker type. Investigate prompt is fixed (agent/prompt-investigate.md). Add mission field to a workers table. |
| REQ-WF-161 | Worker type is Incident, Alerts or Custom; default Incident | T | partial | P2 | One built-in type: the incident flow (flow.py run_incident). No type field and no Alerts or Custom types. |
| REQ-WF-162 | A skill loads its SKILL.md body only; bundled scripts and assets are not executed | R | missing | P1 | No skills. KB is Markdown read by the agent from a read-only volume (kb.py). Add a skills loader that reads only the body. |
| REQ-WF-163 | Skill name is 1 to 64 characters of lowercase letters, digits and single hyphens | R | missing | P1 | No skills. Validate with a regex in the new skills module. |
| REQ-WF-164 | Skill description is up to 1,024 characters and is used for discovery | R | missing | P1 | No skills. Depends on 162. |
| REQ-WF-165 | A skill is a slash command in chats and tasks; command name equals skill name | R | missing | P2 | No slash commands (manifest has none). Depends on 162 and a Slack command handler. |
| REQ-WF-166 | Skill imported from a team GitHub source, folder-filtered, fetched at activation | R | missing | P2 | No GitHub import. Depends on the GitHub integration (see 133) and roles (see 081). |
| REQ-WF-167 | Imported documents are read-only in Resolve and overwritten at the next sync | R | partial | P2 | kb.py seed() refreshes files nobody edited and never overwrites edited ones: the reverse policy. KB files are writable by the connector (runbook.py save). Add a read-only source flag. |
| REQ-WF-168 | Traversal skill is Markdown up to 10 MB stored as skill-name/SKILL.md; used next investigation | T | partial | P1 | KB Markdown is read by the agent at each investigation (kb.py, 20000-character read cap). No skill folder layout and no size rule. |
| REQ-WF-169 | A memory is proposed by the system and kept only after a person approves it | T | partial | P1 | Runbook drafts already follow propose then approve (runbook.py: Approve, Edit, Discard). No memory type or memory store. |
| REQ-WF-170 | Worker instructions editable on the Edit Worker page and in chat | T | missing | P2 | No instruction store. Prompts are baked into the agent image (agent/prompt-*.md). |
| REQ-WF-171 | Every Worker has scratchpad, activity feed, private chat, schedules and custom instructions | T | missing | P2 | None of these exist yet (see 055 to 059, 170). |
| REQ-WF-172 | Only one Worker per channel; a second start attempt shows the existing type | T | partial | P2 | seen_channels set stops a second start in the same channel (flow.py on_channel_created). Silent: it does not show the existing type. |
| REQ-WF-173 | Worker deleted only after typing its name; auto-deploy rules stay intact | T | missing | P3 | No worker delete. Depends on the worker model (see 160). |
| REQ-WF-174 | Worker pinned to the sidebar with a live status beacon and platform badge | T | missing | P3 | No sidebar. Depends on the web shell and 175. |
| REQ-WF-175 | Worker status is Urgent, Attention or Stable, set by the Worker and re-evaluated | T | missing | P2 | No status concept. Standin keeps open or resolved state per incident (standin/app.py incidents.json) and could seed it. |
| REQ-WF-176 | Stopped Workers are hidden from the fleet list unless requested | T | missing | P3 | No fleet list. Depends on 062 and the web shell. |
| REQ-WF-177 | Workers in Teams group or private channels visible only to chat members (email match) | T | missing | P3 | No Teams integration and no identity mapping. Depends on Teams support. |
| REQ-WF-178 | A Worker runs only while its daily and cycle limits both have usage available | T | missing | P1 | No limits. Depends on the metering model (see 179). |
| REQ-WF-179 | Investigation limits checked before start against org and member or Worker limits | T | partial | P1 | judge.py decide() checks a cooldown and a daily cap for judge-started incidents only. No org, member or Worker limits. |
| REQ-WF-180 | Reaching the auto-triggered limit does not stop a person whose human-triggered limit has usage | T | missing | P1 | No trigger-type split. Depends on 179. |
| REQ-WF-181 | A per-member limit counts only investigations with that person behind them | T | missing | P1 | Investigations carry no member identity. Depends on roles (081) and 179. |
| REQ-WF-182 | Worker Impact shows engineering hours saved and downtime averted, month over month | T | missing | P3 | No impact metrics. standin/app.py incident_outcome has raw times (rc_secs, resolve seconds) that could feed it. Fixed assumptions would be needed. |
| REQ-WF-183 | Changing a limit does not reset current usage | T | missing | P1 | No limits or usage counters. judge.py resets its daily count per UTC day (utc_day), which is a different rule. Depends on 179. |
