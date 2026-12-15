---
id: M11
title: Surfaces: REST, SSE, MCP, Slack v2
phase: 2
priority: P1
status: todo
depends_on: [M02, M03, M04, M05, M06, M07, M08, M09, M10]
---

## Goal
Ship the public surfaces of Cinipal on top of the investigation core (M07): a versioned REST API with API keys, investigation and session endpoints, the knowledge-file API, an MCP server for agents and IDEs, an outbound MCP client for external tool servers, and the Slack v2 behaviours (mentions in any joined channel, /rca, chats, alert and incident channel rules). This epic is the one place where an outside caller can start, follow and read an investigation.

## Why
- Gap map `docs/product/gaps/06-interfaces-apis-gaps.md`, epics E1 (keys), E5 (investigation API and MCP server), E7 (Slack chat surfaces). The REST and MCP items are the top gaps 1, 6 and 15 in that file.
- Gap map `docs/product/gaps/04-workflows-gaps.md` E11 (chats, REST and MCP surface).
- Gap map `docs/product/gaps/05-knowledge-learning-gaps.md` E5 (knowledge-file REST API).
- Gap map `docs/product/gaps/01-integrations-gaps.md` for the MCP client items (INT-163 to INT-172), which the blueprint places in M09.
- Blueprint `docs/product/gap-blueprint.md` section 3, M11 row: `/api/v1` with API keys and OpenAPI, SSE run stream, MCP server, Slack slash commands, DMs, alert channels, pinned living summary, feedback buttons.

## Child tickets
Grouped by surface, in build order. The REST API comes first (01 to 04). API keys (02) gate every surface, so they are built early. Slack (05 to 08) and the MCP server (09 and 10) depend on the REST investigation service (03). The MCP client (11 and 12) and the knowledge-file API (13 and 14) are independent of Slack. The knowledge-file API is last because it waits on the M10 store.

| id | title | priority | size | depends_on | req count | build order |
|---|---|---|---|---|---|---|
| M11-01 | REST base path, error envelope and Retry-After | P1 | S | [] | 4 | 1 |
| M11-02 | API keys, key scopes and agent identity on actions | P1 | M | [M11-01, M03-05, M04-03, M06-01] | 3 | 2 |
| M11-03 | Investigations REST: start, list, get, report content | P1 | M | [M11-01, M11-02, M05-01, M07-07, M01-02] | 7 | 3 |
| M11-04 | Sessions REST: idempotent create, follow-ups, concurrency cap and timeout | P1 | M | [M11-02, M01-04, M07-09] | 7 | 4 |
| M11-05 | Slack app: fixed scopes, channels:join default and connected-state health | P1 | S | [M02-03] | 4 | 5 |
| M11-06 | Slack mentions: thread replies, thread context, links and asker identity | P1 | M | [M11-03, M11-05, M07-09] | 11 | 6 |
| M11-07 | Slack /rca command and standalone chats with escalation | P1 | S | [M11-03, M11-05, M05-01, M04-02, M01-01] | 3 | 7 |
| M11-08 | Incident and alert channels: follow-ups without mention, proactive findings, alert progress | P1 | M | [M05-03, M07-09, M11-03, M11-05] | 3 | 8 |
| M11-09 | MCP server: stateless Streamable HTTP at /mcp/v2 with the tool registry | P1 | M | [M11-02, M11-03] | 5 | 9 |
| M11-10 | MCP investigation tools: investigate, wait, follow-up, read and ui_url | P1 | M | [M11-03, M11-04, M11-09] | 8 | 10 |
| M11-11 | MCP client: connect, tools/list health, timeouts and auth methods | P1 | M | [M02-14] | 5 | 11 |
| M11-12 | MCP client: tool exposure limits, description rules and Blocked list | P1 | S | [M11-11, M02-01] | 3 | 12 |
| M11-13 | Knowledge files REST: roots, path rules, formats, sizes and list | P1 | M | [M11-01, M11-02, M10-01] | 11 | 13 |
| M11-14 | Knowledge files REST: create, replace, delete and download with HTTP semantics | P1 | M | [M11-13, M10-01] | 7 | 14 |

Surface groups: REST API: 01, 03, 04, 13, 14. API keys: 02. Slack: 05, 06, 07, 08. MCP server: 09, 10. MCP client: 11, 12. SSE: no ticket (see Out of scope). Total requirements: 81, all P1, each in exactly one ticket.

## Exit criteria
- [ ] Every ticket M11-01 to M11-14 is done, and every REQ id in the input (83) has its acceptance criteria met or a recorded owner decision for each QUESTION.
- [ ] `curl` against `/api/v1` with a personal key can create an investigation, follow a session, list and read investigations, and read a knowledge file. Every error uses the envelope.
- [ ] An MCP client connected with an MCP key lists the approved tools and can run `investigate` and `get_investigation` end to end.
- [ ] Slack: a mention in a joined channel gets a threaded reply with a link; `/rca` works in an alert thread; proactive incident channels and alert channels behave as specified.
- [ ] `make test` and `make lint` pass. The locked suite is unchanged (`shasum -a 256 -c e2e/LOCK.sha256` passes) and `make e2e-strict` still passes on the current build.
- [ ] Every new route and tool records an audit event (M06) with org_id.

## Out of scope
- SSE: REQ-API-014 to REQ-API-017 (status events, keepalive, close on terminal status, reconnect) are P2 and are not in this input. The epic's 'SSE run stream' is therefore not ticketed here. Add them under a later epic or ask for them to be added to M11.
- Session messages endpoint (REQ-API-013, 202 or 409) and thinking mode headers (REQ-API-018, 019): P2.
- Knowledge upload with raw bytes (REQ-API-020 to 022) and its size and encoding rules beyond what M11-13 and M11-14 cover: P2.
- Slash commands other than `/rca`, DMs, pinned living summary and feedback buttons: named in the epic's delivers list but not in this input. Not ticketed.
- Microsoft Teams (REQ-GEN-001 Teams part, TMS items): M18 and the Teams area of M11 (E8). Only the Slack half of GEN-001 is in M11-06.
- Generic MCP client in full (the blueprint's M09): this epic only has the items in M11-11 and M11-12.
- Depth modes triage, deep and auto and per-turn model choice: M13.
- Real causal chain, hypotheses and parallel sub-agents: M07.
- Enterprise features (owner decision 2026-12-15): service-account API keys and their access (the service-account part of REQ-KNW-086, excluded in M11-02) and the single-tenant MCP URL (REQ-MCP-009).

## Risks and open questions
- QUESTION Q1 (blocks M11-09 and M11-10): which MCP tool names are public. Three sets are in the inputs (the epic's six, REQ-MCP-003's eleven Resolve names, REQ-WF-146's eleven Traversal names). See M11-09 Notes.
- Waits on decision D12 ([DECISIONS.md](../../DECISIONS.md)): API base path and public origin: `/api/v1` (this epic) or `/v1` with `/v0` for event logs (REQ-API-001). See M11-01 Notes.
- Waits on decision D13 ([DECISIONS.md](../../DECISIONS.md)): Naming of `canvasId` and `canvasUrl` (Resolve's product term). See M11-03 Notes.
- Waits on decision D8 ([DECISIONS.md](../../DECISIONS.md)): Bot scope count, 15 in the repo manifest and 29 in the spec. See M11-05 Notes.
- Waits on decision D7 ([DECISIONS.md](../../DECISIONS.md)): Ownership of the generic MCP client (M09 or M11). See M11-11 Notes.
- Waits on decision D5 ([DECISIONS.md](../../DECISIONS.md)): Locked replay fixture `agent/fixtures/replay-investigate.jsonl` and the schema change for WF-140. Decide the lock change first. Do not run `make lock`. See M11-03 Notes.
- Dependency risk: this epic pulls in M08 (for INT-150 alert filters), M09 (MCP client), M10 (knowledge store) and M02 (credential store). Those are XL or L epics. If they slip, move M11-08, M11-11, M11-12, M11-13 and M11-14 to a later release, and keep M11-01 to M11-07 and M11-09 and M11-10 here.
- Security risk: API keys and the MCP surface are new attack paths. Redaction (M06) and key revocation (M11-02) must be done before any key is issued outside the test workspace.
- Test workspace only: every Slack check uses the test Slack workspace and synthetic data (CLAUDE.md, Kortix workspace rules). Nothing here commits, pushes or deploys.

