-- M02-11: Org-scoped investigation turn budgets and admin-editable limits.
-- The table is named usage_budget_counters so it does not collide with the scoped
-- org/member/worker usage_counters table added by M12-05.

-- Local databases that ran the first M02-11 draft may already have its counters in
-- a table named usage_counters. Move that old shape out of the way before M12-05
-- creates its scoped org/member/worker usage_counters table. Rows are preserved.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'usage_counters'
    ) AND EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'usage_counters' AND column_name = 'class'
    ) AND NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'usage_counters' AND column_name = 'scope_type'
    ) THEN
        IF EXISTS (
            SELECT 1 FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = 'usage_budget_counters'
        ) THEN
            RAISE EXCEPTION 'legacy M02 usage_counters and usage_budget_counters both exist; manual migration required';
        END IF;
        EXECUTE 'ALTER TABLE usage_counters RENAME TO usage_budget_counters';
        EXECUTE 'ALTER INDEX IF EXISTS idx_usage_counters_org_class_window RENAME TO idx_usage_budget_counters_org_class_window';
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS org_settings (
    org_id uuid NOT NULL PRIMARY KEY REFERENCES orgs(id),
    usage_limits jsonb NOT NULL DEFAULT '{"triage":{"hour":250,"day":750},"deep":{"hour":30,"day":100}}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS usage_budget_counters (
    org_id uuid NOT NULL REFERENCES orgs(id),
    "class" text NOT NULL,
    "window" text NOT NULL,
    window_start timestamptz NOT NULL,
    count integer NOT NULL DEFAULT 0,
    CONSTRAINT usage_budget_counters_class_check CHECK ("class" IN ('triage', 'deep')),
    CONSTRAINT usage_budget_counters_window_check CHECK ("window" IN ('hour', 'day')),
    CONSTRAINT usage_budget_counters_count_check CHECK (count >= 0),
    CONSTRAINT usage_budget_counters_unique UNIQUE (org_id, "class", "window", window_start)
);

CREATE INDEX IF NOT EXISTS idx_usage_budget_counters_org_class_window
    ON usage_budget_counters (org_id, "class", "window", window_start);
