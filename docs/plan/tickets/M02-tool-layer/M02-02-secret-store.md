---
id: M02-02
title: Encrypted secret store
epic: M02
priority: P0
status: done
size: M
depends_on: [M01-01]
reqs: [REQ-DEP-093, REQ-DEP-083, REQ-DEP-100]
---

## Goal

Store every integration credential in an encrypted Postgres table with envelope encryption, so no secret sits in a plain `.env` or in a plain DB column. Let a customer revoke every credential at any time from the product.

## Current state

- Secrets are in `.env` (gitignored; `.env.example` is the template). Compose injects them as env: the `environment` block of `connector/compose.yml` for `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`, `CLAUDE_CODE_OAUTH_TOKEN`.
- `connector/app/messages.py` `_SECRET_KEYS` lists the four secret env names that `redact()` scrubs.
- No encrypted store, no revocation. Revoking today means rotating the Slack app tokens and the Claude subscription token outside the product (gap file `docs/product/gaps/02-deployment-data-security-gaps.md`).

## Scope

- Postgres tables:
  - `org_keys`: `id`, `org_id`, `version` (int), `wrapped_dek` (bytea), `kek_id` (text), `status` (`active` | `previous` | `retired`), `created_at`. `unique (org_id, version)`.
  - `secrets`: `id`, `org_id`, `connection_id` (FK, from M02-03; nullable until then), `purpose` (`read` | `write` | `mcp_auth`), `version` (int), `ciphertext` (bytea), `key_id` (FK to `org_keys.id`), `status` (`active` | `previous` | `revoked`), `created_at`, `revoked_at`. `unique (connection_id, purpose, version)`.
- Envelope encryption (D19 / D25 — shared with M17-01): **one versioned DEK per org** in `org_keys`, wrapped by the KEK using maintained envelope-encryption primitives (`cryptography` AES-256-GCM + RFC 3394 `aes_key_wrap`/`aes_key_unwrap`, or `tink` `KmsEnvelopeAead`) rather than hand-rolled key wrapping. Each secret row is encrypted with the active org DEK using AES-256-GCM, a fresh random nonce per encryption, and `(org_id, "secret", secret_id)` as AAD. The KEK comes from a KMS when `CINIPAL_KMS_KEY_ID` is set, otherwise from the local key file `CINIPAL_KEK_FILE` (mode 0600, created on first start, path in `.env.example`, per D19). KEK rotation re-wraps `org_keys.wrapped_dek` in O(1) without re-encrypting secret rows.
- Shared crypto module `common/crypto.py` (used here by `secrets_store/` and reused by M17-01 for general encrypted columns so there is only one envelope-encryption implementation).
- Module `secrets_store/` with `put(org, connection, purpose, value) -> version`, `get_for_use(secret_id, caller) -> bytes`, `activate(version)`, `rollback(connection, purpose)`, `revoke_all(connection)`.
- `get_for_use` is only callable by an allowed caller list: the tool server for `read`, the action executor for `write` (enforced in M02-04).
- Revocation: `revoke_all(connection)` sets every secret of that connection to `revoked`, zeroes `ciphertext`, and marks the connection `credentials_revoked` (leaving `org_keys` and other connections' secrets untouched). There is no un-revoke: a new credential needs a new `version`.
- API route `POST /connections/{id}/credentials/revoke` (admin only; the UI button is M04).
- Never log or return a plaintext value. Error text goes through `redact()` (`connector/app/messages.py`) or an equivalent in `secrets_store/`.

## Acceptance criteria

- [ ] A stored value is not readable from the DB by a plain `SELECT` (only `ciphertext` and `key_id` are stored on `secrets`; `wrapped_dek` is stored on `org_keys`).
- [ ] `put` then `get_for_use` returns the original bytes; a wrong `key_id`, wrong `org_id`/AAD, or a flipped byte raises (GCM tag check).
- [ ] With `CINIPAL_KMS_KEY_ID` unset, the local key file is used; with it set, the KMS client is called (test with a fake KMS).
- [ ] `revoke_all` makes every later `get_for_use` fail, and no `status = active` row remains for the connection.
- [ ] A revoked secret cannot be re-activated: `activate` on a revoked version raises.
- [ ] Revoking one connection does not change the secrets of another connection of the same org.
- [ ] Plaintext never appears in logs or in exception text (test: a value with a known marker, grep the captured output).

## Tests

- Unit, `tests/test_secret_store.py` (new, no network): round trip, tag check, revoke, re-activate refusal, redaction of exception text. Use a fake KMS object.
- Unit: key file permissions are 0600 when created.
- DB test (after M01): migration and the `unique` constraint.
- No change to `e2e/` or `agent/fixtures/` (locked).

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-093 | Integration API keys that Resolve stores (for example the Temporal Cloud key) shall be stored encrypted. | R |
| REQ-DEP-083 | Production ingest tokens shall be stored in a Kubernetes Secret or an external secret manager, not inline in values. | R |
| REQ-DEP-100 | Customers shall be able to revoke every integration credential given to Traversal at any time. | R,T |

## Notes

- REQ-DEP-083 is partly done here: the KMS option covers "external secret manager". A Kubernetes Secret source is part of the Helm work in M17. The Slack and Claude tokens stay in `.env` for now (they are the bot's own tokens, not connection credentials); Waits on decision D19 ([DECISIONS.md](../../DECISIONS.md)): should they move into `secrets` too?
- Revocation of the Slack app tokens and the Claude subscription token is still done in the Slack and Anthropic consoles. This ticket covers connection credentials only.
- M02-04 uses this store for injection. Do not add a second store.
- Key model settled with M17-01 (D19 / D25): one versioned DEK per org (`org_keys`) via maintained envelope-encryption primitives in `common/crypto.py`, using `CINIPAL_KEK_FILE` / `CINIPAL_KMS_KEY_ID`. M17-01 reuses this exact module and key table for general encrypted columns.
- Cross-epic: M06 redaction and M17 encryption at rest build on this.
