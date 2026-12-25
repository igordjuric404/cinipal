-- M05-02: Webhook setup metadata (token prefix/timestamp, health check status, channel auto-join kind).
-- Keeps org_id scoping on alert_connections from migration 0501.

ALTER TABLE alert_connections
    ADD COLUMN IF NOT EXISTS token_prefix text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS token_created_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'custom',
    ADD COLUMN IF NOT EXISTS auto_investigate boolean NOT NULL DEFAULT true,
    ADD COLUMN IF NOT EXISTS min_severity text NOT NULL DEFAULT 'warning',
    ADD COLUMN IF NOT EXISTS last_health_status text,
    ADD COLUMN IF NOT EXISTS last_health_at timestamptz,
    ADD COLUMN IF NOT EXISTS last_health_errors jsonb NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE alert_connections
    DROP CONSTRAINT IF EXISTS alert_connections_kind_check;

ALTER TABLE alert_connections
    ADD CONSTRAINT alert_connections_kind_check
    CHECK (kind IN ('generic', 'sentry', 'grafana', 'cloudwatch', 'poller', 'channel'));

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'alert_connections_min_severity_check'
    ) THEN
        ALTER TABLE alert_connections
            ADD CONSTRAINT alert_connections_min_severity_check
            CHECK (min_severity IN ('critical', 'warning', 'info'));
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'alert_connections_last_health_status_check'
    ) THEN
        ALTER TABLE alert_connections
            ADD CONSTRAINT alert_connections_last_health_status_check
            CHECK (last_health_status IS NULL OR last_health_status IN ('healthy', 'unhealthy'));
    END IF;
END $$;
