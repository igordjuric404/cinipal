-- M17-01: AES-256-GCM envelope-encrypted ciphertext columns for customer/tool text (REQ-DEP-160, D19, D25).
-- Reuses org_keys from 0202_secret_store.sql via common/crypto.py. Plaintext columns stay empty when encrypted.

ALTER TABLE evidence
    ADD COLUMN IF NOT EXISTS query_text_ciphertext bytea,
    ADD COLUMN IF NOT EXISTS result_ciphertext bytea;

ALTER TABLE ledger_entries
    ADD COLUMN IF NOT EXISTS payload_ciphertext bytea,
    ADD COLUMN IF NOT EXISTS payload_aad_id uuid;

ALTER TABLE events
    ADD COLUMN IF NOT EXISTS data_ciphertext bytea;
