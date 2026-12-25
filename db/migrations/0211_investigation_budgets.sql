-- M02-11: Investigation budgets and limits (triage and deep hourly/daily windows).
-- Every table carries org_id uuid NOT NULL and is indexed on (org_id, ...).

CREATE TABLE IF NOT EXISTS org_settings (
    org_id uuid NOT NULL PRIMARY KEY REFERENCES orgs(id) ON DELETE CASCADE,
    usage_limits jsonb NOT NULL DEFAULT '{"triage": {"hour": 250, "day": 750}, "deep": {"hour": 30, "day": 100}}'::jsonb,
    updated_by text,
    updated_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO org_settings (org_id)
VALUES ('00000000-0000-4000-8000-000000000001')
ON CONFLICT (org_id) DO NOTHING;

CREATE TABLE IF NOT EXISTS investigation_budget_counters (
    org_id uuid NOT NULL REFERENCES orgs(id) ON DELETE CASCADE,
    class text NOT NULL CHECK (class IN ('triage', 'deep')),
    "window" text NOT NULL CHECK ("window" IN ('hour', 'day')),
    window_start timestamptz NOT NULL,
    count integer NOT NULL DEFAULT 0 CHECK (count >= 0),
    PRIMARY KEY (org_id, class, "window", window_start)
);

CREATE INDEX IF NOT EXISTS idx_investigation_budget_counters_org_class_window
    ON investigation_budget_counters (org_id, class, "window", window_start DESC);
