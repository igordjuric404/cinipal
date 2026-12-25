-- M12-10: Analytics origin, investigation name, and started_at on investigations.
-- Existing rows default to origin = 'slack' and started_at = created_at.

ALTER TABLE investigations
    ADD COLUMN IF NOT EXISTS origin text NOT NULL DEFAULT 'slack',
    ADD COLUMN IF NOT EXISTS name text NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS started_at timestamptz;

UPDATE investigations
SET started_at = created_at
WHERE started_at IS NULL;

ALTER TABLE investigations
    ALTER COLUMN started_at SET DEFAULT now(),
    ALTER COLUMN started_at SET NOT NULL;

DO $$
BEGIN
    ALTER TABLE investigations
        ADD CONSTRAINT investigations_origin_check
        CHECK (origin IN ('slack', 'web', 'api', 'mcp'));
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

CREATE INDEX IF NOT EXISTS idx_investigations_org_started
    ON investigations (org_id, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_investigations_org_origin_started
    ON investigations (org_id, origin, started_at DESC);

CREATE INDEX IF NOT EXISTS idx_investigations_org_channel_started
    ON investigations (org_id, slack_channel_id, started_at DESC)
    WHERE slack_channel_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_investigations_org_starter_started
    ON investigations (org_id, starter_id, started_at DESC)
    WHERE starter_id IS NOT NULL;
