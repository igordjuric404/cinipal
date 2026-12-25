-- M12-04: Investigation trigger classes, starter attribution, follow-up linkage, and unit counting.
-- Service-account classes are excluded as Enterprise features (EPIC.md owner decision 2026-12-15).

ALTER TABLE investigations
    ADD COLUMN IF NOT EXISTS trigger_class text NOT NULL DEFAULT 'auto',
    ADD COLUMN IF NOT EXISTS trigger_source text NOT NULL DEFAULT 'alert',
    ADD COLUMN IF NOT EXISTS starter_id text,
    ADD COLUMN IF NOT EXISTS parent_investigation_id uuid REFERENCES investigations(id),
    ADD COLUMN IF NOT EXISTS metered boolean NOT NULL DEFAULT false;

DO $$
BEGIN
    ALTER TABLE investigations
        ADD CONSTRAINT investigations_trigger_class_check
        CHECK (trigger_class IN ('human', 'auto', 'worker'));
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    ALTER TABLE investigations
        ADD CONSTRAINT investigations_trigger_source_check
        CHECK (trigger_source IN (
            'slack_mention', 'slack_dm', 'web', 'api_user',
            'alert', 'schedule', 'worker', 'judge'
        ));
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    ALTER TABLE investigations
        ADD CONSTRAINT investigations_starter_only_human
        CHECK (trigger_class = 'human' OR starter_id IS NULL);
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

CREATE INDEX IF NOT EXISTS idx_investigations_org_starter
    ON investigations (org_id, starter_id, created_at DESC)
    WHERE starter_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_investigations_org_parent
    ON investigations (org_id, parent_investigation_id)
    WHERE parent_investigation_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS investigation_units (
    unit_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    trigger_class text NOT NULL CHECK (
        trigger_class IN ('human', 'auto', 'worker')
    ),
    trigger_source text NOT NULL CHECK (
        trigger_source IN (
            'slack_mention', 'slack_dm', 'web', 'api_user',
            'alert', 'schedule', 'worker', 'judge'
        )
    ),
    starter_id text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT investigation_units_unique_investigation UNIQUE (investigation_id),
    CONSTRAINT investigation_units_starter_only_human CHECK (
        trigger_class = 'human' OR starter_id IS NULL
    )
);

CREATE INDEX IF NOT EXISTS idx_investigation_units_org_created
    ON investigation_units (org_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_investigation_units_org_class
    ON investigation_units (org_id, trigger_class, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_investigation_units_org_starter
    ON investigation_units (org_id, starter_id, created_at DESC)
    WHERE starter_id IS NOT NULL;
