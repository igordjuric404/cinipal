---
id: M11-02
title: API keys, key scopes and agent identity on actions
epic: M11
priority: P1
status: todo
size: M
depends_on: [M11-01, M03-05, M04-03, M06-01]
reqs: [REQ-GOV-208, REQ-INT-175, REQ-GOV-201]
---

## Goal
Issue and revoke API keys that are shown once and stored only as a hash, with a key kind that decides which surfaces accept it. Record the proposing agent and the approving person on every approved action.

## Current state
- API keys, show-once and SHA-256 storage are created in M04-03 (`api_keys`, Bearer auth). This ticket extends them; it does not create a second key table. Secrets live only in `.env` (Slack and Claude tokens), per CLAUDE.md and the gap map.
- `connector/app/flow.py` keeps pending proposals in memory (`self.proposals`, line ~54). The approver is recorded (Slack user id, `on_click`), but the agent identity is not on the action.
- Any non-bot workspace user can click Approve (CLAUDE.md, Gotchas). No mapping from Slack user to a linked account exists.

## Scope
- Extends `api_keys` created in M04-03 (do not create the table again). Adds `name` and `scopes text[]`; the M04-03 columns (`kind` `personal|mcp`, owner id, `prefix`, `key_hash`, `created_by`, `last_used_at`, `revoked_at`) are kept. Every row has `org_id`.
- Key format and show-once storage extend what M04-03 creates (`nk_<kind>_` there, only the SHA-256 stored, plaintext returned once). This ticket adds no second format. Redaction (M06) covers logs and audit payloads.
- Routes: `POST /api/v1/api-keys` (create, returns the secret once), `GET /api/v1/api-keys` (metadata and prefix only), `POST /api/v1/api-keys/{id}/revoke` (admin only).
- Auth dependency `require_key(surface)`, built on the M04-03 Bearer middleware (`control/auth.py`), used by every REST route. It checks `revoked_at` on every request, so revocation takes effect at the next request with no cache. A revoked key gets 401 `unauthenticated`.
- Surface rule: `kind=mcp` keys are accepted only by `/mcp/v2` (M11-09). They get 401 on every `/api/v1` route. `personal` keys are accepted on `/api/v1` and on the knowledge-file routes.
- Roles: Admin and Member. Members create their own personal and MCP keys. Only admins can revoke a key (403 `permission_denied` otherwise).
- Identity on actions: the action row (M03 proposal, M06 audit) gets `proposed_by_agent` (an agent identity configured per org, default `cinipal-agent`) and `approved_by_user_id` (the linked user for the Slack approver). The executor sends the agent identity to the connector as an `X-Agent-Id` header.

## Acceptance criteria
- [ ] Creating a key returns the plaintext once. A later GET returns only the prefix and metadata.
- [ ] A database test reads the `api_keys` row and finds no plaintext secret, only the SHA-256 hex.
- [ ] After revoke, the next request with that key returns 401 `unauthenticated`. There is no grace period (test with two requests straddling the revoke).
- [ ] Only admins can revoke. A member revoking another person's key gets 403 `permission_denied`.
- [ ] A `kind=mcp` key on any `/api/v1` route gets 401. A `personal` key works on `/api/v1/knowledge/files` (KNW-086).
- [ ] Each approved action row has non-null `proposed_by_agent` and `approved_by_user_id`. A unit test asserts both.
- [ ] The secret never appears in the application log output of a create call (redaction test).

## Tests
- Unit (`tests/test_api_keys.py`): hash-only storage, show-once, immediate revoke, scope matrix (`mcp` vs `rest` vs `knowledge`), role check on revoke.
- Unit (`tests/test_action_identity.py`): an approved action records the agent identity and the approver. A deny does not record an approver.
- No e2e change. The locked suite does not cover keys.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-208 | A Resolve API token shall be shown once and be revocable by an admin at any time. | R |
| REQ-INT-175 | A Traversal MCP key shall work only with the MCP server and shall not authorize the REST API. | T |
| REQ-GOV-201 | Resolve shall identify the agent as its own identity in the customer's system, and shall record an approved action against both the proposing agent and the approving person. | R |

## Notes
- Cross-epic: GOV-201 needs the approval rows from M03 and the audit records from M06. The agent identity is a configuration value per org, so it is the same identity the customer sees in their own system.
- Question: Should a key be scoped to specific REST routes, or only to surfaces (`rest`, `knowledge`, `mcp`)? This ticket builds surface scopes only. **Default (applies unless the owner objects):** surfaces only (`rest`, `knowledge`, `mcp`), as the ticket builds.
- Risk: Slack approval by a linked account depends on the Slack-to-user mapping, which is in M11-06 (asker identity) and M03 (approver rules). Until that exists, the approver is the Slack user id as today.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-KNW-086 | Accept both personal and service-account API keys on knowledge-file endpoints. | T |
