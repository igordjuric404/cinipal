-- M02-03: connection model, admin-approved destinations, and health results.
-- Every table is org-scoped. Credential secret values stay in secrets.ciphertext only.

CREATE TABLE IF NOT EXISTS connections (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    name text NOT NULL,
    plugin text NOT NULL,
    environments text[] NOT NULL DEFAULT '{}'::text[],
    config jsonb NOT NULL DEFAULT '{}'::jsonb,
    status text NOT NULL DEFAULT 'unverified'
        CHECK (status IN ('unverified', 'healthy', 'unhealthy', 'credentials_revoked')),
    write_enabled boolean NOT NULL DEFAULT false,
    last_health_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT connections_org_name_unique UNIQUE (org_id, name)
);

CREATE INDEX IF NOT EXISTS idx_connections_org_status
    ON connections (org_id, status, name);

CREATE INDEX IF NOT EXISTS idx_connections_org_plugin
    ON connections (org_id, plugin);

CREATE TABLE IF NOT EXISTS destinations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    connection_id uuid NOT NULL REFERENCES connections(id),
    host text NOT NULL,
    port integer NOT NULL CHECK (port BETWEEN 1 AND 65535),
    scheme text NOT NULL CHECK (scheme IN ('http', 'https')),
    approved_by uuid NOT NULL,
    approved_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT destinations_connection_endpoint_unique UNIQUE (connection_id, host, port, scheme)
);

CREATE INDEX IF NOT EXISTS idx_destinations_org_connection
    ON destinations (org_id, connection_id, host, port, scheme);

CREATE TABLE IF NOT EXISTS connection_health (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    connection_id uuid NOT NULL REFERENCES connections(id),
    checked_at timestamptz NOT NULL DEFAULT now(),
    ok boolean NOT NULL,
    detail_redacted text NOT NULL DEFAULT '',
    latency_ms integer NOT NULL DEFAULT 0 CHECK (latency_ms >= 0)
);

CREATE INDEX IF NOT EXISTS idx_connection_health_org_connection_time
    ON connection_health (org_id, connection_id, checked_at DESC);

-- Upgrades can contain tools or secrets written before this table existed. Preserve
-- those rows by giving their unknown connection ids explicit unverified placeholder
-- connections, then enforce the foreign keys for all later writes.
INSERT INTO connections (id, org_id, name, plugin, environments, config, status, write_enabled)
SELECT DISTINCT
    rows.connection_id,
    rows.org_id,
    'migrated-' || rows.connection_id::text,
    'orders-sync',
    '{}'::text[],
    '{}'::jsonb,
    'unverified',
    false
FROM (
    SELECT org_id, connection_id FROM tools
    UNION
    SELECT org_id, connection_id FROM secrets WHERE connection_id IS NOT NULL
) rows
WHERE rows.connection_id IS NOT NULL
  AND NOT EXISTS (
      SELECT 1 FROM connections existing
      WHERE existing.id = rows.connection_id
  )
ON CONFLICT (id) DO NOTHING;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'tools_connection_id_fkey'
    ) THEN
        ALTER TABLE tools
            ADD CONSTRAINT tools_connection_id_fkey
            FOREIGN KEY (connection_id) REFERENCES connections(id);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'secrets_connection_id_fkey'
    ) THEN
        ALTER TABLE secrets
            ADD CONSTRAINT secrets_connection_id_fkey
            FOREIGN KEY (connection_id) REFERENCES connections(id);
    END IF;
END $$;
