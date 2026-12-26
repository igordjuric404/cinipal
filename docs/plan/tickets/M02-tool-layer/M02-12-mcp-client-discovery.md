---
id: M02-12
title: MCP client - connect, discovery and health
epic: M02
priority: P1
status: done
size: M
depends_on: [M02-01, M02-05]
reqs: [REQ-MCP-021, REQ-MCP-022, REQ-MCP-027]
---

## Goal

Connect the tool server to an external MCP server over Streamable HTTP or HTTP with SSE, list its tools on connect and periodically, mark the integration unhealthy when the listing fails or is empty, and accept provider-hosted servers only from a trusted allowlist.

## Current state

- No MCP client. The only outbound calls are fixed HTTP calls to `orders-sync` (`connector/app/flow.py` `execute()`) and the telemetry helpers.
- The agent has no MCP configuration. `agent/bin/cinipal-agent` runs `claude -p` with deny rules.

## Scope

- Module `tools/mcp_client.py`: the **single shared outbound MCP client** for Cinipal, built on the **official Python MCP SDK (`mcp`)** (`streamablehttp_client` and `sse_client` transports with `ClientSession`, D25 — do not hand-build MCP JSON-RPC, initialization, or SSE/Streamable HTTP framing). Calls `initialize`, then `tools/list` on first connect, then `tools/list` again every `MCP_REFRESH_S` (default 600 s). Method `tools/call` takes `name` and `arguments` (reused by M02-13, M02-14, M09-08, and M11-11; keep write classification, secret injection, and evidence recording in Cinipal).
- Plugin type `mcp`: a connection whose `config` has `url` and `transport`. Its tools are registered in M02-01 with `kind` decided in M02-13.
- Health: `tools/list` fails (error, non-2xx, timeout) or returns zero tools → connection `status = unhealthy` (REQ-MCP-022), with the reason stored in `connection_health`.
- Allowlist (REQ-MCP-027): table `mcp_provider_allowlist` (`org_id`, `host`, `added_by`, `added_at`). A provider-hosted server URL is accepted only if its host is on the list, which an admin sets; the check runs on save and on each connect (redirects re-checked, as with `destinations` in M02-03).

## Acceptance criteria

- [ ] Against a local stub MCP server, the client connects over Streamable HTTP and over SSE, lists tools, and calls one tool (test for both transports).
- [ ] `tools/list` runs on first connect and again after the refresh interval (test with a mocked clock).
- [ ] A stub that fails `tools/list` makes the connection `unhealthy` with a reason (test).
- [ ] A stub that returns an empty tool list makes the connection `unhealthy` (test).
- [ ] A provider-hosted server whose host is not in the allowlist is refused on save and on connect (test).
- [ ] A redirect to a host not on the list is refused (test).

## Tests

- Unit, `tests/test_mcp_client.py` (new, local stub server on 127.0.0.1, no external network): both transports, refresh, health states, allowlist, redirects.
- No live external MCP server in tests.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-MCP-021 | MCP client: Streamable HTTP or SSE; tools/list on connect and periodically; tools/call. | R |
| REQ-MCP-022 | Mark MCP integration unhealthy when tools/list fails or returns nothing. | R |
| REQ-MCP-027 | Accept provider-hosted MCP servers only from a trusted allowlist. | R |

## Notes

- Classification of MCP tools (read or write) is M02-13. Timeouts and auth are M02-14. Until M02-13 lands, every MCP tool is treated as write.
- Cross-epic: M09 "generic MCP client with read/write hints" (blueprint section 3) builds on this client. M11 exposes the Cinipal MCP server (a different thing).
