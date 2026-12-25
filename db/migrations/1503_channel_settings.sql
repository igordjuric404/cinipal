-- M15-03: Per-channel incident posting controls (proactive_posting, pin_summary).

CREATE TABLE IF NOT EXISTS channel_settings (
    org_id uuid NOT NULL REFERENCES orgs(id),
    channel_id text NOT NULL,
    proactive_posting boolean NOT NULL DEFAULT true,
    pin_summary boolean NOT NULL DEFAULT false,
    updated_by text,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, channel_id)
);

CREATE INDEX IF NOT EXISTS idx_channel_settings_org_channel
    ON channel_settings (org_id, channel_id);
