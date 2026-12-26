---
id: M04-03
title: API keys and Bearer authentication
epic: M04
priority: P0
status: done
size: M
depends_on: [M01-01, M04-02]
reqs: [REQ-API-071, REQ-API-004, REQ-API-006, REQ-MCP-002, REQ-MCP-012, REQ-GOV-204]
---

## Goal

Make every REST call authenticate with a Bearer key over HTTPS. Keys come in two kinds (personal and MCP, both held by a person), are shown once, are stored only as hashes, and stop working the moment they are revoked. Revoked or
missing keys get 401, an insufficient role gets 403, and the 401 and 405 responses carry the required headers.

## Current state

- No REST auth. The connector API (`connector/app/main.py`, port 8070) and the demo app (`demo/app/main.py`) accept
  any caller on `127.0.0.1`.
- `POST /admin/fix/{path}` in `demo/app/main.py` (line 153) checks only that `X-Approved-By` and `X-Proposal-Id`
  are present (`demo/app/faults.py` line 588 returns 400). That is the demo fix path, not the product API.
- No API keys or key table. `docs/product/gaps/07-governance-identity-gaps.md` E7 (keys) is
  part of the wider gap; only the auth path is built here.

## Scope

- Postgres table `api_keys` (`id`, `org_id`, `kind` in `personal` | `mcp`,
  `owner_user_id`, `prefix` (first 8 chars, shown in lists), `key_hash`
  (SHA-256, the only stored form), `created_by`, `created_at`, `last_used_at`, `revoked_at`, `revoked_by`).
- Key format `nk_<kind>_<random 32 bytes base64url>`. Shown once at creation; the response is the only place the
  plain key appears. Logs and the audit trail never carry it (M06 redaction also applies).
- Bearer middleware in `control/auth.py`: reads `Authorization: Bearer <key>`, looks up the hash, rejects revoked
  rows at once (no cache beyond the request), and sets `request.state.principal` (user, role, key kind).
- Responses: 401 with `WWW-Authenticate: Bearer` on missing, malformed, unknown, or revoked keys; 403 when the role
  is too low (uses `require()` from M04-02); 405 responses from the API router include `Allow`.
- Plain HTTP is refused on the public API: the app returns 421 for requests that arrive without
  `X-Forwarded-Proto: https` when `CINIPAL_PUBLIC_URL` is https. Local dev may set `CINIPAL_DEV_INSECURE_COOKIES=1` only.
- Key endpoints (JSON): `POST /api/v1/keys` (create, returns plain key once), `GET /api/v1/keys` (prefix and metadata only),
  `POST /api/v1/keys/{id}/revoke`. Personal keys are created by the owner; MCP keys
  only from Settings → MCP (UI in M04-14), and rejected by REST: an MCP key used against `/api/v1/*` gets 401.
- MCP keys are validated here as a bearer type; the MCP server itself (M11) reads the same key table.
- Revocation: `revoked_at` is set; the next request returns 401. Test covers a revocation racing an in-flight request (the request already past auth may finish; the next one does not).

## Acceptance criteria

- [ ] A request to any `/api/v1/*` route with no `Authorization` header returns 401 with `WWW-Authenticate: Bearer`.
- [ ] A 405 from the router includes an `Allow` header listing the allowed methods.
- [ ] A personal and an MCP-kind key each authenticate; an MCP key sent to a REST route returns 401.
- [ ] The key table stores only `key_hash`; a test asserts no column holds the plain key.
- [ ] Creating a key returns the plain value once; `GET /api/v1/keys` never returns it.
- [ ] After `POST /api/v1/keys/{id}/revoke`, the next request with that key returns 401; `revoked_at` and `revoked_by` are set.
- [ ] A Member key on an Admin-only route returns 403; the same route with an Admin key returns 200.
- [ ] Every key row carries `org_id`; a key from org A is rejected on org B.
- [ ] Traffic on plain HTTP to the public API is refused when `CINIPAL_PUBLIC_URL` is https.
- [ ] No plain key is written to `events.jsonl`, logs or the audit table (test greps the captured logs).

## Tests

- Unit tests in `tests/`: key format and hash, WWW-Authenticate and Allow headers on 401/405, role-to-status mapping,
  revocation in the next request (fake clock), and the "no plain key stored" check. No network.
- Integration check in `control/tests/test_keys.py` (new folder, not locked `e2e/`): create, use, revoke each key kind.
- The existing demo fix endpoint keeps its header check; it is not part of the product API and is not changed here.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-API-071 | Both products shall authenticate REST calls with a Bearer token over HTTPS. | R/T |
| REQ-API-004 | Traversal API 401 responses shall include `WWW-Authenticate: Bearer`, and 405 responses shall include `Allow`. | T |
| REQ-API-006 | Traversal key revocation shall take effect immediately, and later requests shall return 401. | T |
| REQ-MCP-002 | Resolve MCP shall accept OAuth sign-in and a bearer token (personal or organization) in the `Authorization` header. | R |
| REQ-MCP-012 | Traversal MCP keys shall be created under Settings → MCP, shown once, and shall be rejected by the REST API. | T |
| REQ-GOV-204 | A Traversal request with a revoked or missing key shall return 401, and an insufficient role shall return 403. | T |

## Notes

- Priority P0 comes from REQ-API-071 only; the others are P1. The ticket is P0 because the epic's P0 item sits here.
- Cross-epic: the OAuth sign-in half of REQ-MCP-002 and the MCP tool server are M11 (Surfaces). This ticket
  accepts the bearer half. REQ-MCP-012 needs the Settings → MCP screen, which lands in M04-14.
- Cross-epic: the key lifecycle (hashing, prefixes) overlaps E7 of the gap map.
- REQ-API-033 (per-token rate limit) and REQ-API-011 (session list scoping) are in M04-04.
- Dependency note: M04-02 is P1 and this P0 ticket depends on it because `require()` and the role model are defined there; unavoidable for the 403 rule.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-API-005 | Traversal API shall accept personal, service-account and MCP keys in `Authorization: Bearer` and apply the role rule per endpoint. | T |
