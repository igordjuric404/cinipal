ALTER TABLE investigation_start_requests ADD COLUMN intent_ciphertext bytea;
ALTER TABLE investigation_followups ADD COLUMN question_ciphertext bytea,
    ADD COLUMN answer_ciphertext bytea, ADD COLUMN transcript_expired_at timestamptz;

UPDATE investigation_start_requests SET question = '', alert_route = '{}'
WHERE dispatched_at IS NOT NULL;

CREATE INDEX idx_followup_transcript_expiry ON investigation_followups (org_id, created_at, id)
WHERE transcript_expired_at IS NULL AND state IS DISTINCT FROM 'queued';
