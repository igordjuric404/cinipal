---
id: M17-01
title: AES-256 encryption at rest
epic: M17
priority: P0
status: done
size: M
depends_on: [M01-01, M02-02]
reqs: [REQ-DEP-160]
---

## Goal

Encrypt every stored byte with AES-256: the disk under the Docker volumes and Postgres data, and application-level envelope encryption for the secrets table and any column holding customer text.

## Current state

- Data sits on Docker named volumes: `connector-data` (`events.jsonl`, `runbook-drafts.json`, `judge-state.json`), `cinipal-kb` (knowledge base), `standin-data` (`incidents.json`, `counter.json`), and `cinipal-agent-state-<channel id>` (see `CLAUDE.md`, State section). They are plain files.
- No application-level encryption exists. The credential store (M02) and Postgres (M01) do not exist yet.
- Deployment is `docker compose` on a host (`Makefile`, `docs/deploy.md`).

## Scope

- Host disk: document and script encryption of the Docker data root (LUKS on Linux VMs, or cloud KMS volume encryption) in `docs/deploy.md`, with a check script `scripts/encryption_check.py` (unlocked) that reads `docker info` and the mount source to confirm the data root is on an encrypted device.
- Postgres (M01): encrypt the data directory through the host disk rule above. Reuse M02-02's shared envelope-encryption module (`common/crypto.py`) and `org_keys` table for `secrets.ciphertext` (already encrypted in M02-02) and extend it to any column storing customer/tool text.
- Envelope scheme (D19 / D25 — aligned with M02-02): maintained envelope-encryption primitives (`cryptography` AES-256-GCM + RFC 3394 `aes_key_wrap`/`aes_key_unwrap`, or `tink` `KmsEnvelopeAead`), **one versioned DEK per org** in `org_keys`, wrapped by the KEK from `CINIPAL_KMS_KEY_ID` (KMS) or the local key file `CINIPAL_KEK_FILE` (mode 0600, per D19). Key rotation re-wraps `org_keys.wrapped_dek` in O(1), without re-encrypting stored rows.
- Shared module `common/crypto.py` (introduced in M02-02): `encrypt(org_id, purpose, record_id, plaintext) -> bytes` and `decrypt`. Fresh random nonce per record; `(org_id, purpose, record_id)` as additional authenticated data (AAD). Do not add a second crypto module or a second KEK env var.
- Connector-data files (`events.jsonl`) move into encrypted storage when M01 lands; until then the ticket records the gap and the host-disk rule covers them.

## Acceptance criteria

- [ ] REQ-DEP-160: a secret written to the secrets table is stored as ciphertext (test reads the raw column and finds no plaintext).
- [ ] REQ-DEP-160: the host-disk rule is documented, and `scripts/encryption_check.py` reports the Docker data root as encrypted on a test host.
- [ ] Encryption uses AES-256-GCM with a fresh nonce per record; a unit test checks the nonce is unique over 10,000 encryptions.
- [ ] Decrypting with the wrong org id (AAD) fails.
- [ ] Key rotation re-wraps data keys and keeps old ciphertext readable (test).
- [ ] The KEK is never written to a volume that the agent container can mount (test on compose mounts).

## Tests

- New unit tests `tests/test_crypto.py`: round trip, AAD, nonce uniqueness, rotation, wrong-key failure. No network.
- Compose mount test in `tests/test_compose_mounts.py`: no agent service mounts the KEK path.
- `scripts/encryption_check.py` is a live check, run on a host by the owner. Not in `make test`.

## Requirements covered

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-160 | Resolve shall encrypt data at rest with AES-256. | R |

## Notes

- Blocked on M01 for the Postgres and secrets parts; the host-disk part can start now.
- Decision D19 / D25 ([DECISIONS.md](../../DECISIONS.md)): KEK comes from `CINIPAL_KEK_FILE` (mode 0600, KMS adapter behind the same interface via `CINIPAL_KMS_KEY_ID`). Key model is settled with M02-02 on one versioned DEK per org (`org_keys`) using maintained envelope-encryption primitives in `common/crypto.py`.
- Cross-epic: M06 redaction is separate. Encryption protects stored data, redaction protects what is stored.
- Dependency: M01 and M02 are replaced by M01-01 (Postgres) and M02-02 (secret store). The host-disk part has no dependency and can start now.

## Excluded (enterprise)

Removed on 2026-12-15: the owner does not want enterprise features. Not built.

| REQ id | requirement | R/T |
|---|---|---|
| REQ-DEP-162 | Traversal single-tenant and BYOC shall encrypt data at rest with AES-256. | T |
