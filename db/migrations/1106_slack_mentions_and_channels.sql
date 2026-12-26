-- M11-06: Slack channel join state and @mention records (REQ-SLK-003, REQ-SLK-011, REQ-SLK-045).

CREATE TABLE IF NOT EXISTS slack_channels (
    org_id uuid NOT NULL REFERENCES orgs(id),
    channel_id text NOT NULL,
    is_private boolean NOT NULL DEFAULT false,
    joined boolean NOT NULL DEFAULT false,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, channel_id)
);

CREATE TABLE IF NOT EXISTS slack_mentions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    channel_id text NOT NULL,
    thread_ts text NOT NULL,
    message_ts text NOT NULL,
    asker_slack_user_id text NOT NULL,
    linked_user_id text NULL,
    session_id text NULL,
    investigation_id text NULL,
    status text NOT NULL DEFAULT 'replied',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_slack_mentions_org_thread
    ON slack_mentions (org_id, channel_id, thread_ts, created_at DESC);
