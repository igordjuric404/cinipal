CREATE TABLE investigation_start_requests (
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    question text NOT NULL DEFAULT '',
    alert_route jsonb NOT NULL DEFAULT '{}',
    session_id uuid REFERENCES sessions(id) ON DELETE SET NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    dispatched_at timestamptz,
    PRIMARY KEY (org_id, investigation_id)
);

CREATE INDEX idx_investigation_start_pending
    ON investigation_start_requests (org_id, created_at, investigation_id)
    WHERE dispatched_at IS NULL;

INSERT INTO investigation_start_requests (org_id, investigation_id)
SELECT i.org_id, i.id
FROM investigations i
WHERE i.origin = 'api' AND i.trigger_source = 'alert'
    AND i.status = 'open' AND i.slack_channel_id IS NULL
    AND i.alert_record_id IS NOT NULL
    AND NOT EXISTS (
        SELECT 1 FROM sessions s WHERE s.org_id = i.org_id AND s.investigation_id = i.id
    );
