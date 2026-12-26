UPDATE approval_requests
SET state = CASE state
        WHEN 'pending' THEN 'needs_approval'
        WHEN 'approved' THEN 'running'
        WHEN 'denied' THEN 'rejected'
        WHEN 'ended' THEN 'expired'
        WHEN 'unknown' THEN 'failed'
        ELSE state
    END,
    expires_at = created_at + interval '1 hour';

ALTER TABLE approval_requests
    ADD COLUMN card_state text,
    ALTER COLUMN state SET DEFAULT 'needs_approval',
    ALTER COLUMN expires_at SET NOT NULL,
    ADD CONSTRAINT approval_requests_state_check CHECK (state IN (
        'needs_approval', 'running', 'executed', 'failed', 'blocked', 'dismissed', 'expired', 'rejected'
    ));

CREATE INDEX idx_approval_requests_expiry ON approval_requests (org_id, expires_at)
    WHERE state = 'needs_approval';
