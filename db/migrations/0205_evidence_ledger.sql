-- M02-05: Tool server evidence ledger columns on the shared evidence table.
-- Extends the M01-01 evidence table in place so existing readers and M17-01 encryption remain compatible.

ALTER TABLE evidence
    ADD COLUMN IF NOT EXISTS connection_id uuid,
    ADD COLUMN IF NOT EXISTS tool text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS result_sha256 text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS result_redacted text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS result_redacted_ciphertext bytea,
    ADD COLUMN IF NOT EXISTS row_count integer NOT NULL DEFAULT 0;

CREATE INDEX IF NOT EXISTS idx_evidence_org_connection_tool
    ON evidence (org_id, connection_id, tool, created_at DESC)
    WHERE connection_id IS NOT NULL;
