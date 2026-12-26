-- M11-08: Slack channel settings for incident/alert/change_event/general types, proactive mode, and alert filters (REQ-INT-150, REQ-INT-152, REQ-INT-153).

CREATE TABLE IF NOT EXISTS slack_channel_settings (
    org_id uuid NOT NULL REFERENCES orgs(id),
    channel_id text NOT NULL,
    type text NOT NULL DEFAULT 'general' CHECK (type IN ('incident', 'alert', 'change_event', 'general')),
    proactive boolean NOT NULL DEFAULT false,
    auto_investigate_filter jsonb NOT NULL DEFAULT '{}'::jsonb,
    updated_by text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, channel_id)
);
