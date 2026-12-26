-- M05-03: Ordered alert filters and on-demand investigability.
-- The first matching filter decides whether an alert is auto-investigated; alerts without
-- an auto-investigating match stay stored for `@Cinipal /rca` on demand.

CREATE TABLE IF NOT EXISTS alert_filters (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    connection_id uuid NOT NULL REFERENCES alert_connections(id),
    position integer NOT NULL DEFAULT 1000,
    match jsonb NOT NULL DEFAULT '{}'::jsonb,
    auto_investigate boolean NOT NULL DEFAULT true,
    slack_channel_pattern text NOT NULL DEFAULT 'inc-*',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_alert_filters_org_connection_position
    ON alert_filters (org_id, connection_id, position, created_at);

ALTER TABLE alerts
    ADD COLUMN IF NOT EXISTS investigable boolean NOT NULL DEFAULT false;

CREATE INDEX IF NOT EXISTS idx_alerts_org_investigable
    ON alerts (org_id, investigable)
    WHERE investigable;
