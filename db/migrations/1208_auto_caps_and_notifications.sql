-- M12-08: Monthly auto cap settings, Block manual work option, and cap threshold notification dedupe.
-- Default thresholds are 80% and 100% (M12-08). Default block_manual_work is false (REQ-VIS-105).

ALTER TABLE orgs
    ADD COLUMN IF NOT EXISTS block_manual_work boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS cap_notify_channel text,
    ADD COLUMN IF NOT EXISTS cap_thresholds integer[] NOT NULL DEFAULT ARRAY[80, 100]::integer[];

CREATE TABLE IF NOT EXISTS cap_notifications (
    org_id uuid NOT NULL REFERENCES orgs(id),
    scope_type text NOT NULL CHECK (scope_type IN ('org', 'member', 'worker')),
    scope_id text NOT NULL,
    trigger_class text NOT NULL CHECK (trigger_class IN ('human', 'auto', 'worker')),
    "window" text NOT NULL CHECK ("window" IN ('day', 'month')),
    window_start timestamptz NOT NULL,
    threshold_pct integer NOT NULL CHECK (threshold_pct >= 1 AND threshold_pct <= 100),
    channel_id text NOT NULL,
    limit_value integer NOT NULL CHECK (limit_value >= 0),
    used_value integer NOT NULL CHECK (used_value >= 0),
    notified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, scope_type, scope_id, trigger_class, "window", window_start, threshold_pct)
);

CREATE INDEX IF NOT EXISTS idx_cap_notifications_org_window
    ON cap_notifications (org_id, trigger_class, "window", window_start DESC);
