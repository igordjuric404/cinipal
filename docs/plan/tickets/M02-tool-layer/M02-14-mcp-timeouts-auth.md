---
id: M02-14
title: MCP timeouts and authentication methods
epic: M02
priority: P1
status: todo
size: M
depends_on: [M02-04, M02-12]
reqs: [REQ-MCP-025, REQ-INT-294, REQ-MCP-026, REQ-MCP-029]
---

## Goal

Time out every MCP tool call at 30000 ms by default and never above 300000 ms. Support the authentication methods of the spec for MCP servers: token, OAuth, OIDC client credentials, custom header and none, with the OAuth authorization-code flow (PKCE and dynamic registration) for the UI.

## Current state

- No MCP client or credential store exists (M02-12, M02-02). Notes: `CLAUDE.md`, Gotchas, and `docs/product/gaps/06-interfaces-apis-gaps.md`.
- Analogues in code: the fix call has a 30 s timeout (`connector/app/flow.py` `execute()`, `timeout=30`); an agent turn has a 300 s limit (`connector/app/agent.py`, `AGENT_TURN_TIMEOUT`, default 300).

## Scope

- Timeout: per-tool and per-connection `timeout_ms` (default 30000, validated 1 to 300000; anything above is rejected on save, not clamped silently). Enforced in the official-SDK-based `tools/mcp_client.py` (M02-12, D25) on `tools/call`.
- Auth methods as a `auth` object in the MCP connection config (wired through the official Python MCP SDK's `httpx` auth hooks and **Authlib** for OAuth2/OIDC client mechanics, D25 — no hand-rolled OAuth/PKCE plumbing): `none`; `token` (Bearer, value in the secret store, placeholder `$.load.<NAME>`, M02-04); `custom_header` (name and a secret placeholder); `oidc_client_credentials` (token URL, client id, client secret in the store, token cached in memory until expiry); `oauth` (authorization code with PKCE and dynamic client registration, token and refresh stored in `secrets` with purpose `mcp_auth`; the browser step runs in the UI, so this part is only the server side of the callback).
- OAuth is for public servers and is started from the UI only (spec wording of REQ-MCP-026). The API refuses to start an OAuth flow from a non-UI caller.
- The tool server injects the auth header per request, and the agent never sees it.

## Acceptance criteria

- [ ] A tool call with no `timeout_ms` times out at 30000 ms (test with a stub that sleeps).
- [ ] `timeout_ms` of 300001 is refused on save; 300000 is accepted (test).
- [ ] The `INT-294` default for a Traversal MCP connection is 30000 ms (test on the default).
- [ ] Token, custom header and none methods each send the right header to a stub server (test); the raw token is absent from logs and events.
- [ ] `oidc_client_credentials` fetches a token once, reuses it until expiry, and fetches again after expiry (test with mocked clock).
- [ ] OAuth start is refused for a non-UI caller (test); with a stub authorization server, the PKCE verifier is used and the dynamic registration is called once (test).

## Tests

- Unit, `tests/test_mcp_auth.py` (new, local stubs, no external network): each auth method, token cache, PKCE values.
- Unit, `tests/test_mcp_timeout.py` (new): default, maximum, refusal.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-MCP-025 | Resolve as an MCP client shall time out a tool call after 30000 ms by default and no later than 300000 ms. | R |
| REQ-INT-294 | A Traversal MCP connection shall allow a tool call timeout of 30,000 ms by default. | T |
| REQ-MCP-026 | Resolve as an MCP client shall support token, OAuth (public servers, UI only), OIDC client credentials, custom header and no-auth methods. | R |
| REQ-MCP-029 | Traversal MCP-server integrations shall offer Bearer token, Client credentials and OAuth 2.0 (authorization code with PKCE and dynamic registration) authentication. | T |

## Notes

- The OAuth UI and the consent screen are M04. This ticket builds the server side. The OAuth part is the largest piece: if the ticket passes 5 days, move OAuth (MCP-029, and the oauth branch of MCP-026) to a follow-up ticket inside M02 and say so in this ticket.
- Question: Is 300 s the right maximum for an MCP tool call when an agent turn is also capped at 300 s (`AGENT_TURN_TIMEOUT`)? Proposal: keep 300 s and note that the turn limit is the outer bound. **Default (applies unless the owner objects):** keep 300 s; the turn limit is the outer bound.
- Cross-epic: M17 moves token holding to the gateway.
