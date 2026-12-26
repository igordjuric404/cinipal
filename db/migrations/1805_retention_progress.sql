ALTER TABLE investigations ADD COLUMN raw_purged_at timestamptz;
CREATE INDEX idx_investigations_pending_raw_purge
    ON investigations (org_id, closed_at, id) WHERE closed_at IS NOT NULL AND raw_purged_at IS NULL;
CREATE INDEX idx_investigations_volume_group
    ON investigations (org_id, (COALESCE(slack_channel_id, id::text)));

CREATE TABLE retention_work (
    org_id uuid NOT NULL REFERENCES orgs(id),
    kind text NOT NULL CHECK (kind IN ('volume', 'workflow')),
    target text NOT NULL,
    last_activity timestamptz NOT NULL,
    retry_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, kind, target)
);
CREATE INDEX idx_retention_work_retry ON retention_work (org_id, retry_at);

CREATE TABLE retention_volume_watermarks (
    org_id uuid NOT NULL REFERENCES orgs(id),
    target text NOT NULL,
    last_activity timestamptz NOT NULL,
    PRIMARY KEY (org_id, target)
);

ALTER TABLE alerts ADD COLUMN privacy_applied boolean NOT NULL DEFAULT false,
    ADD COLUMN raw_expired boolean NOT NULL DEFAULT false;
CREATE INDEX idx_alerts_retention_raw ON alerts (org_id, created_at, id) WHERE NOT raw_expired;
CREATE INDEX idx_alerts_legacy_privacy ON alerts (org_id, id) WHERE NOT privacy_applied;
