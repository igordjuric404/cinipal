ALTER TABLE alert_filters
    ADD COLUMN level text CHECK (level IN ('off', 'investigate', 'handle_pages')),
    ADD COLUMN pending_level text CHECK (pending_level IN ('off', 'investigate', 'handle_pages')),
    ADD COLUMN name text NOT NULL DEFAULT 'Alert filter',
    ADD COLUMN conditions jsonb CHECK (jsonb_typeof(conditions) = 'object'),
    ADD COLUMN created_by uuid,
    ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();

UPDATE alert_filters
SET level = CASE WHEN auto_investigate THEN 'investigate' ELSE 'off' END,
    updated_at = created_at;

ALTER TABLE alert_filters
    ALTER COLUMN level SET NOT NULL,
    ALTER COLUMN level SET DEFAULT 'investigate';

CREATE TABLE alert_filter_matches (
    org_id uuid NOT NULL REFERENCES orgs(id),
    filter_id uuid NOT NULL REFERENCES alert_filters(id) ON DELETE CASCADE,
    alert_id uuid NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
    matched_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (filter_id, alert_id)
);

CREATE INDEX idx_alert_filter_matches_filter_time
    ON alert_filter_matches (org_id, filter_id, matched_at);

ALTER TABLE alerts ADD COLUMN dropped boolean NOT NULL DEFAULT false;
