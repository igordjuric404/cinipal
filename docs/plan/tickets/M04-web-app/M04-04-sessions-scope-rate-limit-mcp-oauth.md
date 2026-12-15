---
id: M04-04
title: Sessions API scoping, token rate limit and MCP OAuth entry
epic: M04
priority: P1
status: todo
size: M
depends_on: [M04-01, M04-03]
reqs: [REQ-API-011, REQ-API-033, REQ-MCP-010, REQ-MCP-011, REQ-MCP-018]
---

## Goal

Scope what an authenticated caller can see and how often: `GET /api/v1/sessions` returns only V1 API sessions filtered
by role and key kind, each token gets 120 requests per minute with `Retry-After`, and the MCP entry point starts
browser sign-in when no Authorization header is sent. The MCP `list_investigations` tool lists every investigation
only for an Org admin signed in through OAuth.

## Current state

- No session list endpoint and no per-token limits (`connector/app/main.py` has no limiter).
- Investigations exist only as Slack channels and `events.jsonl` in the connector (`connector/app/flow.py`).
  The V1 API session model comes from M1 (sessions table) and M07.
- No MCP server (`docs/product/gap-blueprint.md` section 2, item 9).

## Scope

- `GET /api/v1/sessions` (`control/api/sessions.py`): filters on `api_version = 'v1'` and on the caller:
  admin keys (or Admin users) see all; member personal keys see sessions they created or viewed (`session_views` table,
  one row per first view). Other callers get 403.
  Pagination by cursor, default 50.
- Rate limiter in `control/ratelimit.py`: sliding window of 60 s per token id, 120 requests, stored in Postgres or
  Redis-free in-process store (single-instance default; the Postgres variant is the target for multi-instance). On
  breach: 429 with `Retry-After` (seconds until the oldest request leaves the window).
- MCP OAuth entry at `/mcp`: a request with no `Authorization` header receives 401 with a `WWW-Authenticate` that
  points at the OAuth authorization server metadata (RFC 9728), starting browser sign-in. The sign-in reuses
  M04-01 OIDC; the MCP server (`ask`, `list_investigations`, ...) itself is M11.
- Organization sign-in gate: after the OAuth sign-in completes, if `orgs.oidc_enabled` is false for the
  caller's org, return 403 with a message that names the sign-in setting (not the org's secrets).
- `list_investigations` MCP tool: rejects every caller except an Admin signed in through OAuth (a key-authenticated
  caller gets 403, even if it is an Admin key). Returns every investigation in the org, paged.

## Acceptance criteria

- [ ] `GET /api/v1/sessions` with an Admin key returns every V1 session of the org and no V2 session.
- [ ] A member personal key sees only sessions it created or first viewed.
- [ ] A caller with an unknown key type gets 403 (no fallback to all sessions).
- [ ] The 121st request in 60 s from one token returns 429 with an integer `Retry-After` between 1 and 60.
- [ ] Two tokens do not share a window: each gets its own 120.
- [ ] `/mcp` without `Authorization` returns 401 with a `WWW-Authenticate` that names the OAuth metadata URL.
- [ ] A signed-in user of an org with `oidc_enabled = false` gets 403 at the MCP entry.
- [ ] `list_investigations` returns 403 for a member, for an Admin key, and returns the full org list for an Admin signed in through OAuth.
- [ ] Every query filters on `org_id`; a cross-org probe returns an empty list.

## Tests

- Unit tests in `tests/`: sessions filter logic per role and key kind (table-driven), sliding-window limiter with a fake
  clock (boundary at 60 s, two tokens), `Retry-After` value, MCP 401 header text, OAuth-only admin check. No network.
- Integration test in `control/tests/test_sessions_limits.py` (new folder): real key per kind, burst of 121 calls.
- No change to any locked test; the existing unauthenticated connector routes are not touched here.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-API-011 | Traversal `GET /v1/sessions` shall return only V1 API sessions and shall scope them by role: admin keys all, member personal keys created or viewed, member service-account keys created by that account. | T |
| REQ-API-033 | Resolve REST shall rate-limit each token to 120 requests per minute and return 429 with `Retry-After`. | R |
| REQ-MCP-010 | Traversal MCP shall accept a connection with no `Authorization` header and start an OAuth sign-in in the browser. | T |
| REQ-MCP-011 | Traversal MCP shall return 403 after sign-in when sign-in is not enabled for the organization. | T |
| REQ-MCP-018 | Traversal MCP `list_investigations` shall list every organization investigation only for an Org admin signed in through OAuth. | T |

## Notes

- Cross-epic: the MCP server and its tools are M11 (Surfaces: REST, SSE, MCP, Slack v2). This ticket builds the
  auth entry and the `list_investigations` access rule only. M11 owns the other MCP tools.
- Cross-epic: the rate limit is also a usage limit in M12 (Metering). M12 adds usage caps; this ticket only adds the per-token request window.
- Question: The `Retry-After` window: a fixed window per minute or a sliding window? This ticket picks sliding. Confirm. **Default (applies unless the owner objects):** sliding, as the ticket picks.
- Question: Should `session_views` be written on first view only (the spec wording "created or viewed") or on every view? **Default (applies unless the owner objects):** first view per session per user, to limit write volume.
- Note: the Sessions API itself (create, get, SSE) is M11; this ticket adds only the list endpoint.
