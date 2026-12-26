-- M08-04: depth modes per alert filter, and investigation metering fields.

ALTER TABLE alert_filters
    ADD COLUMN IF NOT EXISTS mode text NOT NULL DEFAULT 'adaptive';

ALTER TABLE alert_filters
    DROP CONSTRAINT IF EXISTS alert_filters_mode_check;

ALTER TABLE alert_filters
    ADD CONSTRAINT alert_filters_mode_check
    CHECK (mode IN ('triage', 'adaptive', 'always_deep'));

UPDATE alert_filters
SET mode = 'always_deep'
WHERE level = 'handle_pages';

ALTER TABLE investigations
    ADD COLUMN IF NOT EXISTS investigation_mode text;

ALTER TABLE investigations
    ADD COLUMN IF NOT EXISTS metered_as text;

ALTER TABLE investigations
    DROP CONSTRAINT IF EXISTS investigations_investigation_mode_check;

ALTER TABLE investigations
    ADD CONSTRAINT investigations_investigation_mode_check
    CHECK (
        investigation_mode IS NULL
        OR investigation_mode IN ('triage', 'adaptive', 'always_deep')
    );

ALTER TABLE investigations
    DROP CONSTRAINT IF EXISTS investigations_metered_as_check;

ALTER TABLE investigations
    ADD CONSTRAINT investigations_metered_as_check
    CHECK (metered_as IS NULL OR metered_as IN ('triage', 'investigation'));
