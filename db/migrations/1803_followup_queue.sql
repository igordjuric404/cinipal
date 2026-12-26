ALTER TABLE investigation_followups
    ADD COLUMN request_key uuid,
    ADD COLUMN state text CHECK (state IN ('queued', 'answered', 'failed')),
    ADD COLUMN dispatched_at timestamptz;

CREATE UNIQUE INDEX idx_followups_request_key
    ON investigation_followups (org_id, investigation_id, asked_by, request_key);

CREATE INDEX idx_followups_dispatch
    ON investigation_followups (org_id, created_at, id)
    WHERE state = 'queued' AND dispatched_at IS NULL;
