-- M11-05: Stored Slack connection status and health check metadata (REQ-INT-089).

CREATE TABLE IF NOT EXISTS slack_connections (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    team_id text NOT NULL,
    bot_user_id text NOT NULL DEFAULT '',
    scopes text[] NOT NULL DEFAULT '{}',
    status text NOT NULL DEFAULT 'not_connected'
        CHECK (status IN ('connected', 'unhealthy', 'not_connected')),
    last_health_at timestamptz NULL,
    last_error text NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, team_id)
);

CREATE INDEX IF NOT EXISTS idx_slack_connections_org_status
    ON slack_connections (org_id, status);
