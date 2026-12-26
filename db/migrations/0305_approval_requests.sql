ALTER TABLE proposals RENAME TO approval_requests;
ALTER TABLE approval_requests RENAME COLUMN investigation_id TO incident_id;
ALTER TABLE approval_requests RENAME COLUMN slack_channel_id TO channel_id;
ALTER TABLE approval_requests RENAME COLUMN slack_ts TO card_ts;
ALTER TABLE approval_requests RENAME COLUMN frozen_permission TO permission_at_request;

ALTER TABLE approval_requests
    ADD COLUMN tool_id text,
    ADD COLUMN connection_id uuid,
    ADD COLUMN args jsonb,
    ADD COLUMN evidence jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN source text,
    ADD COLUMN expected_outcome text,
    ADD COLUMN risk_level text CHECK (risk_level IN ('low', 'medium', 'high')),
    ADD COLUMN duration_estimate text,
    ADD COLUMN revertible boolean,
    ADD COLUMN revert_plan text,
    ADD COLUMN requested_by jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN expires_at timestamptz;

UPDATE approval_requests AS r
SET tool_id = r.action,
    args = jsonb_build_object('action', r.action, 'target', r.target, 'params', r.params),
    source = COALESCE(i.alert_record_id, r.channel_id)
FROM investigations AS i
WHERE i.id = r.incident_id;

ALTER TABLE approval_requests
    ALTER COLUMN tool_id SET NOT NULL,
    ALTER COLUMN args SET NOT NULL,
    ALTER COLUMN source SET NOT NULL,
    DROP COLUMN action,
    DROP COLUMN target,
    DROP COLUMN params;
