ALTER TABLE approval_requests
    ADD COLUMN outcome text CHECK (outcome IN ('applied', 'no_op', 'not_applied', 'partially_applied', 'unknown'));

ALTER TABLE action_dispatches
    ADD COLUMN response_hash text CHECK (response_hash ~ '^[0-9a-f]{64}$'),
    ADD COLUMN request_not_sent boolean NOT NULL DEFAULT false;

CREATE INDEX approval_requests_retry_idx ON approval_requests (org_id, args_hash, created_at DESC);
