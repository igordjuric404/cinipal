-- M12-05: Usage limit model with scopes, windows, org timezone, and usage counters.
-- Default org timezone is UTC (D14). Changing a limit never writes usage_counters.

ALTER TABLE orgs
    ADD COLUMN IF NOT EXISTS timezone text NOT NULL DEFAULT 'UTC';

CREATE TABLE IF NOT EXISTS limits (
    org_id uuid NOT NULL REFERENCES orgs(id),
    scope_type text NOT NULL CHECK (scope_type IN ('org', 'member', 'worker')),
    scope_id text NOT NULL,
    trigger_class text NOT NULL CHECK (trigger_class IN ('human', 'auto', 'worker')),
    "window" text NOT NULL CHECK ("window" IN ('day', 'month')),
    value integer CHECK (value IS NULL OR value >= 0),
    updated_by text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, scope_type, scope_id, trigger_class, "window")
);

CREATE INDEX IF NOT EXISTS idx_limits_org_scope_class
    ON limits (org_id, scope_type, scope_id, trigger_class);

CREATE TABLE IF NOT EXISTS usage_counters (
    org_id uuid NOT NULL REFERENCES orgs(id),
    scope_type text NOT NULL CHECK (scope_type IN ('org', 'member', 'worker')),
    scope_id text NOT NULL,
    trigger_class text NOT NULL CHECK (trigger_class IN ('human', 'auto', 'worker')),
    "window" text NOT NULL CHECK ("window" IN ('day', 'month')),
    window_start timestamptz NOT NULL,
    used integer NOT NULL DEFAULT 0 CHECK (used >= 0),
    PRIMARY KEY (org_id, scope_type, scope_id, trigger_class, "window", window_start)
);

CREATE INDEX IF NOT EXISTS idx_usage_counters_org_scope_class_window
    ON usage_counters (org_id, scope_type, scope_id, trigger_class, "window", window_start DESC);
