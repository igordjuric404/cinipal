---
id: M03-04
title: Connection write access and write credential isolation
epic: M03
priority: P0
status: done
size: M
depends_on: [M02-02, M02-03, M03-02]
reqs: [REQ-GOV-061, REQ-WF-097, REQ-GOV-028, REQ-INT-069, REQ-INT-049]
---

## Goal

A write runs only through a connection that has write access and an enabled policy, and the write credential is held encrypted by the execution engine, never by the agent and never in a plaintext `.env` read by the connector.

## Current state

- The write target is hard-coded: `ORDERS_SYNC_URL` in `connector/app/flow.py` and the paths in `connector/app/messages.py` `FIX_ACTIONS`.
- Secrets are in a plaintext `.env` read at `connector/app/main.py:21` (`_SECRET_KEYS` in `messages.py:34` redacts them in Slack output).
- The agent container gets only `CLAUDE_CODE_OAUTH_TOKEN` (`connector/app/agent.py:35`). The agent must keep having no write credential.
- No connection model, no access level, no write-scoped credential.

## Scope

- Postgres table `connections` (from M01/M02): `org_id`, `id`, `kind`, `name`, `access_level` (`read_only` | `read_write`), `created_by`, `created_at`.
- `access_level` default is `read_only`. Write tools are blocked while it is `read_only` (GOV-028). Setting it to `read_write` is an admin action and is audited (M03-09).
- A connection exposes write capability only if `access_level=read_write` with a write-scoped credential, or if an MCP tool can change systems (INT-069). Checked in `policy.check` (M03-03).
- Write credentials: encrypted store from M02 (AES-GCM, key from an env var or KMS outside the DB). Only the execution engine (`execute`) decrypts, only after approval. The agent container never receives it. Store in table `credentials` with `org_id`, `connection_id`, `ciphertext`, `key_id`.
- `execute` loads the connection and its credential at run time, not at filing time.
- Shared versus user identity (INT-049): an action with `always_allow` runs with the connection's shared credential. The record in M03-09 stores `identity` = `shared` or `user`.
- The `.env` secrets for orders-sync (`ORDERS_SYNC_URL`, write token if any) move into the store in this ticket. Keep `.env` working for the local demo through a migration step.

## Acceptance criteria

- [ ] A write with `access_level=read_only` is refused before any HTTP call, and records `write_refused` with the reason (GOV-028).
- [ ] A connection with `read_write` and no write-scoped credential exposes no write tools (INT-069).
- [ ] Credentials are stored as ciphertext with a `key_id`; a DB dump shows no plaintext (GOV-061).
- [ ] No code path puts a write credential into the agent container's environment or prompt. A test inspects the environment built by `connector/app/agent.py` and asserts that only `CLAUDE_CODE_OAUTH_TOKEN` is set (GOV-061).
- [ ] A write runs only through a connection that has `read_write` and an enabled policy (WF-097). The `ORDERS_SYNC_URL` target is found through a connection row, not a constant.
- [ ] The credential is decrypted only in `execute`, after the run-stage check in M03-03 (GOV-061).
- [ ] An action with `always_allow` uses the shared credential and records `identity=shared` (INT-049).
- [ ] Redaction (`messages.redact`) still removes all secret forms from Slack output.

## Tests

- Unit, `tests/test_connections.py` (new): access level refusal, write capability rules, encrypt/decrypt round-trip, key rotation id, no plaintext in stored row.
- Unit: agent env builder only exposes the OAuth token.
- Unit: `execute` target comes from the connection row (fake store).
- No network. Use a fixed test key in the test only.
- Live: existing `e2e` tests (locked) must still pass. The demo `orders-sync` URL stays the same.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-GOV-061 | Write credentials shall be stored encrypted and used only by the execution engine after approval; they shall never be passed to the agent. | R |
| REQ-WF-097 | Traversal runs a write only through a connection with write access and an enabled policy. | T |
| REQ-GOV-028 | Each integration with write capability shall have an access level of Read only or Read and write, and write tools shall not run while the level is Read only. | T |
| REQ-INT-069 | A Traversal connection shall expose write capability only when it has write access set to Read and write or a write-scoped credential, or when an MCP tool can change systems. | T |
| REQ-INT-049 | An action with permission Always allow shall run under the shared integration credentials. | R |

## Notes

- Cross-epic: M02 owns the encrypted credential store and the connector interface; M17 moves credentials behind the outbound-only gateway. This ticket uses the M02 store. If M02 is late, the DB table can hold ciphertext for orders-sync only.
- Cross-epic: the key for encryption must be outside the DB (WF-091 says the same for GitHub tokens, M03-15).
- Risk: changing where `ORDERS_SYNC_URL` lives touches `make up` and `demo/`. Changes in `demo/` must keep the fault API that the locked tests use.
- Team level excluded (no enterprise features).
- Question: Who is allowed to set a connection to `read_write`? Proposed: admin role only (M04). Until M04 exists, only the connector owner via config. **Default (applies unless the owner objects):** Admin role only; until M04 exists, the connector owner via config.
