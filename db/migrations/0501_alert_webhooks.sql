-- M05-01: Generic alert webhook connections and normalized alert ingestion table.
-- Every table carries org_id uuid NOT NULL and is indexed on (org_id, ...).

CREATE TABLE IF NOT EXISTS alert_connections (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    name text NOT NULL,
    kind text NOT NULL DEFAULT 'generic'
        CHECK (kind IN ('generic', 'sentry', 'grafana', 'cloudwatch', 'poller')),
    template jsonb NOT NULL DEFAULT '{}'::jsonb,
    token_hash text NOT NULL,
    token_ref uuid REFERENCES secrets(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    disabled_at timestamptz,
    CONSTRAINT alert_connections_org_name_unique UNIQUE (org_id, name)
);

CREATE INDEX IF NOT EXISTS idx_alert_connections_org_kind
    ON alert_connections (org_id, kind);

CREATE INDEX IF NOT EXISTS idx_alert_connections_org_created
    ON alert_connections (org_id, created_at DESC);

CREATE TABLE IF NOT EXISTS alerts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    connection_id uuid NOT NULL REFERENCES alert_connections(id),
    source_id text NOT NULL,
    fingerprint text NOT NULL,
    action text NOT NULL CHECK (action IN ('fire', 'warn', 'resolve')),
    alert_time timestamptz NOT NULL,
    labels jsonb NOT NULL DEFAULT '{}'::jsonb,
    annotations jsonb NOT NULL DEFAULT '{}'::jsonb,
    raw jsonb NOT NULL DEFAULT '{}'::jsonb,
    investigation_id uuid REFERENCES investigations(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT alerts_org_conn_fp_action_time_unique
        UNIQUE (org_id, connection_id, fingerprint, action, alert_time)
);

CREATE INDEX IF NOT EXISTS idx_alerts_org_connection_time
    ON alerts (org_id, connection_id, alert_time DESC);

CREATE INDEX IF NOT EXISTS idx_alerts_org_fingerprint
    ON alerts (org_id, connection_id, fingerprint, alert_time DESC);

CREATE INDEX IF NOT EXISTS idx_alerts_org_investigation
    ON alerts (org_id, investigation_id)
    WHERE investigation_id IS NOT NULL;
