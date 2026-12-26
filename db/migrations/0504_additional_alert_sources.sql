-- M05-05: additional alert sources (Sentry, pulled alerts, CloudWatch).
-- Pull connections carry their schedule, connector/tool configuration and last cursor
-- on alert_connections. The durable worker queue accepts alert_poll tasks.
ALTER TABLE alert_connections
    ADD COLUMN IF NOT EXISTS poll_every_s integer,
    ADD COLUMN IF NOT EXISTS poll_cursor jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS poll_config jsonb NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE alert_connections
    DROP CONSTRAINT IF EXISTS alert_connections_poll_every_s_positive;
ALTER TABLE alert_connections
    ADD CONSTRAINT alert_connections_poll_every_s_positive
    CHECK (poll_every_s IS NULL OR poll_every_s > 0);

-- The tasks table was introduced before the alert poller job kind existed.
ALTER TABLE tasks DROP CONSTRAINT IF EXISTS tasks_kind_check;
ALTER TABLE tasks ADD CONSTRAINT tasks_kind_check
    CHECK (kind IN ('verify', 'runbook', 'judge_timer', 'alert_poll'));
