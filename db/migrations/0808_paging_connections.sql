-- M08-08: per-org paging-tool connection, held pages, and digest settings.
-- Connection is per org (D14). Live routing stays off until M08-10.

CREATE TABLE IF NOT EXISTS paging_connections (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    provider text NOT NULL CHECK (provider IN ('pagerduty', 'opsgenie', 'incidentio')),
    write_enabled boolean NOT NULL DEFAULT false,
    live_enabled boolean NOT NULL DEFAULT false,
    token_ref uuid REFERENCES secrets(id),
    status text NOT NULL DEFAULT 'unverified'
        CHECK (status IN ('unverified', 'healthy', 'unhealthy')),
    last_test_at timestamptz,
    base_url text NOT NULL DEFAULT '',
    service_id text,
    alert_connection_id uuid REFERENCES alert_connections(id),
    digest_hour integer NOT NULL DEFAULT 9 CHECK (digest_hour BETWEEN 0 AND 23),
    digest_timezone text NOT NULL DEFAULT 'America/Los_Angeles',
    digest_channels text[] NOT NULL DEFAULT '{}'::text[],
    on_call_channel text,
    last_digest_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT paging_connections_org_unique UNIQUE (org_id),
    CONSTRAINT paging_connections_digest_channels_cap CHECK (cardinality(digest_channels) <= 10)
);

CREATE INDEX IF NOT EXISTS idx_paging_connections_org_status
    ON paging_connections (org_id, status);

CREATE TABLE IF NOT EXISTS paging_holds (
    org_id uuid NOT NULL REFERENCES orgs(id),
    page_id text NOT NULL,
    connection_id uuid NOT NULL REFERENCES paging_connections(id) ON DELETE CASCADE,
    held_at timestamptz NOT NULL DEFAULT now(),
    timeout_at timestamptz,
    decision text CHECK (decision IN ('close', 'escalate', 'timeout')),
    decided_at timestamptz,
    PRIMARY KEY (org_id, page_id)
);

CREATE INDEX IF NOT EXISTS idx_paging_holds_org_held
    ON paging_holds (org_id, held_at DESC);
