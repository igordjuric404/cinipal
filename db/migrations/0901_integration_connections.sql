-- M09-01: Integration connection registry with secret references and environment scoping.
-- REQ-KNW-186, REQ-KNW-175, REQ-KNW-024, REQ-INT-096.

CREATE TABLE IF NOT EXISTS integration_connections (
    id              UUID PRIMARY KEY,
    org_id          UUID NOT NULL,
    type            TEXT NOT NULL CHECK (
        type IN (
            'grafana', 'loki', 'mimir', 'prometheus', 'datadog',
            'elasticsearch', 'sentry', 'kubernetes', 'aws', 'github', 'mcp'
        )
    ),
    create_flag     BOOLEAN NOT NULL DEFAULT TRUE,
    secret_ref      TEXT NOT NULL CHECK (length(trim(secret_ref)) > 0),
    secret_version  INTEGER NOT NULL DEFAULT 1 CHECK (secret_version >= 1),
    connection      JSONB NOT NULL DEFAULT '{}'::jsonb,
    environment     TEXT NOT NULL CHECK (length(trim(environment)) > 0),
    disable_writes  BOOLEAN NOT NULL DEFAULT TRUE,
    status          TEXT NOT NULL DEFAULT 'unknown' CHECK (
        status IN ('connected', 'failed', 'unknown')
    ),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_integration_connections_org_type_env
    ON integration_connections (org_id, type, environment);

CREATE INDEX IF NOT EXISTS idx_integration_connections_org_status
    ON integration_connections (org_id, status);
