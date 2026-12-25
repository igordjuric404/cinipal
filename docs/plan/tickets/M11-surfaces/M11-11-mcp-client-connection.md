---
id: M11-11
title: MCP client: connect, tools/list health, timeouts and auth methods
epic: M11
priority: P1
status: todo
size: M
depends_on: [M02-14]
reqs: [REQ-INT-163, REQ-INT-164, REQ-INT-165, REQ-INT-171, REQ-INT-172]
---

## Goal
Connect Cinipal to external MCP servers as a tool source: list tools on connect and on a schedule, mark the server unhealthy when the list is empty or fails, enforce a per-call timeout, support token, OAuth, OIDC, custom and no-auth methods, and store OAuth tokens encrypted.

## Current state
- The MCP client is created in M02-14 (transport, auth methods, timeouts). This ticket extends it with the connect flow and `tools/list` health; it does not build a second client. The connector calls only Slack and the Claude agent.
- Only `AGENT_TURN_TIMEOUT` exists (`connector/app/agent.py`, default 300 s, whole turn).
- No OAuth or credential store. Credentials are in `.env` only (M02 adds the encrypted store).

## Scope
- Table `mcp_servers` (org_id, id, url, auth_type `token|oauth|oidc|custom|none`, tool_call_timeout_ms, health `healthy|unhealthy`, last_tools_list_at, last_error, credential_ref). Credentials are references to the M02 encrypted store, never inline.
- Config validation: `auth_type` defaults to `token`. Unknown values are rejected. `tool_call_timeout_ms` defaults to 30000 and is rejected above 300000.
- Connect flow (reuses the single shared official Python MCP SDK outbound client in `tools/mcp_client.py` from M02-12 / M02-14, D25 — do not build a second MCP transport or initialization stack): `tools/list` on connect and every `MCP_TOOLS_REFRESH_S` seconds (default 900). An empty list or a transport error sets `unhealthy` and stores the error. A later successful list sets `healthy`.
- Per-call timeout: a `tools/call` longer than `tool_call_timeout_ms` is cancelled and returns a timeout error result.
- Auth: `token` sends `Authorization: Bearer <token>`. `oauth` uses the authorization-code flow for public servers and client credentials where configured. `oidc` uses client credentials against the configured token endpoint. `custom` sets one header (name and value from the credential). `none` sends nothing. OAuth and OIDC fetch a fresh token when the old one is within 60 s of expiry.
- HTTPS only: authorization and token endpoints must be `https://`, checked at save time (INT-172).
- OAuth tokens (access and refresh) are stored encrypted with the M02 credential key. Only ciphertext is in the row.

## Acceptance criteria
- [ ] A config without `auth_type` is stored as `token`. An unknown `auth_type` is rejected with `invalid_argument`.
- [ ] `tool_call_timeout_ms` defaults to 30000. 300001 is rejected. A fake server that sleeps past the limit gets a timeout result.
- [ ] `tools/list` runs on connect. An empty list or a transport error sets `unhealthy`. The next successful refresh sets `healthy` (fake clock and fake server).
- [ ] An OAuth token within 60 s of expiry is refreshed before the next call (fake clock counts token requests).
- [ ] The `mcp_servers` row and the token store hold ciphertext only (test reads the raw row).
- [ ] An `http://` authorization or token endpoint is rejected at save time.

## Tests
- Unit (`tests/test_mcp_client.py`): fake MCP server in process (no network). Covers list health, timeout, each auth method header, refresh timing, https validator.
- Unit (`tests/test_credential_encryption.py`): encrypt and decrypt round trip, ciphertext-only storage.
- No e2e change.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-INT-163 | A Resolve MCP integration shall call `tools/list` on connect and periodically thereafter, and an empty or failed list shall mark the integration unhealthy. | R |
| REQ-INT-164 | A Resolve MCP integration tool call shall time out after 30,000 ms by default, with a maximum configurable value of 300,000 ms. | R |
| REQ-INT-165 | A Resolve MCP integration shall support the authentication methods token, oauth, oidc, custom and none, with token as the default. | R |
| REQ-INT-171 | A Traversal MCP Server integration shall fetch a fresh OAuth or client-credentials token when needed and shall store OAuth tokens encrypted. | T |
| REQ-INT-172 | A Traversal MCP OAuth endpoint shall use HTTPS for authorization and token endpoints. | T |

## Notes
- Waits on decision D7 ([DECISIONS.md](../../DECISIONS.md)): Ownership. The blueprint assigns the generic MCP client to M09 (core integrations: 'generic MCP client with read/write hints'). This ticket is in M11 because the input assigns INT-163 to INT-172 here. Confirm whether M11 owns it or M09 does, and whether M11 depends on M09 or the other way round.
- Waits on decision D7 ([DECISIONS.md](../../DECISIONS.md)): `oidc` and `custom` semantics. The spec (A.2.1) describes a Satellite that refreshes OIDC tokens. Cinipal has no Satellite. Confirm the in-process refresh.
- Risk: the `token` method stores a long-lived secret. Until M02's encrypted store exists, this ticket cannot ship.
- Soft link: M09-08 (generic MCP client with classification and blocked_tools, which overlaps this ticket); until then every tool is treated as write and none is blocked by name.
