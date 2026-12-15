---
id: M02-15
title: Service-account API keys
epic: M02
priority: P1
status: dropped
size: S
depends_on: [M01-01]
reqs: []
---

## Goal

Issue service-account API keys that are shown in full once, store only a hash, and revoke them permanently. Disabling an account is reversible without restoring revoked keys.

## Current state

- No API keys or service accounts exist (`docs/product/gaps/02-deployment-data-security-gaps.md`). The REST surface is M11.
- Slack and Claude tokens are the only credentials, and they are in `.env`.

## Scope

- Postgres table `service_accounts`: `id`, `org_id`, `name`, `status` (`active` | `disabled`), `created_at`, `disabled_at`.
- Postgres table `api_keys`: `id`, `org_id`, `service_account_id`, `prefix` (first 8 characters, shown in lists), `key_hash` (SHA-256 of the full key, with a server pepper), `status` (`active` | `revoked`), `created_at`, `revoked_at`. Never reuse a key id; a revoked row is never set back to `active`.
- Key creation returns the full key once in the response; later reads return only `prefix`.
- Revocation: `POST /service-accounts/{id}/keys/{key_id}/revoke` sets `revoked`, permanently. Check on every request: `status = active` and the account `status = active`.
- Disable: `POST /service-accounts/{id}/disable` and `.../enable` change only the account. Keys stay `active` but do not authenticate while the account is disabled; enabling restores use of the still-active keys and never revived revoked keys.
- The auth check function `auth.check_key(raw) -> principal | None` is used by M11 REST and M19.

## Acceptance criteria

- [ ] Key creation returns the full key once; a later `GET` returns only the prefix (test).
- [ ] The DB stores no plaintext key (test: the hash column does not contain the key).
- [ ] A revoked key fails authentication, and a later `enable` of the account does not make it work again (test).
- [ ] Disabling the account makes its active keys fail; `enable` restores the active keys only (test).
- [ ] A new key never repeats an earlier key id or hash (test over 1000 creations).
- [ ] Key comparison is constant-time (test by code review in the ticket notes; the hash lookup uses an index on `key_hash`).

## Tests

- Unit, `tests/test_api_keys.py` (new, in-memory store): create, one-time display, hash, revoke, disable and enable, uniqueness.
- DB test (after M01): constraints and index.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|

## Notes

Dropped 2026-12-15: enterprise scope (owner decision). Not built.
- The issue and revoke screens and the `/api/v1` routes are M11 (API keys and OpenAPI). Service-account groups and SSO identity are M19. This ticket builds the storage and the auth check; M11 and M19 call it.
- Question: Should this ticket move to M11 (surfaces) because it is only used by the REST surface? It is in M2 in the master epic input; kept here as the owner decided. **Default (applies unless the owner objects):** keep it in M02, as the owner already decided.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-098 | Service-account API keys shall be shown in full only once at creation. | T |
| REQ-DEP-099 | A revoked Traversal service-account key shall stop working permanently; disabling an account shall be reversible without restoring revoked keys. | T |
