-- M02-02: Envelope-encrypted org credential store.
-- secrets.connection_id is intentionally without a foreign key until M02-03 creates connections.

CREATE TABLE IF NOT EXISTS org_keys (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    version integer NOT NULL CHECK (version > 0),
    wrapped_dek bytea NOT NULL CHECK (octet_length(wrapped_dek) > 0),
    kek_id text NOT NULL,
    status text NOT NULL CHECK (status IN ('active', 'previous', 'retired')),
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT org_keys_org_version_unique UNIQUE (org_id, version)
);

CREATE INDEX IF NOT EXISTS idx_org_keys_org_status
    ON org_keys (org_id, status, version DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_org_keys_one_active_per_org
    ON org_keys (org_id)
    WHERE status = 'active';

CREATE TABLE IF NOT EXISTS secrets (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    connection_id uuid,
    purpose text NOT NULL CHECK (purpose IN ('read', 'write', 'mcp_auth')),
    version integer NOT NULL CHECK (version > 0),
    ciphertext bytea NOT NULL,
    key_id uuid NOT NULL REFERENCES org_keys(id),
    status text NOT NULL CHECK (status IN ('active', 'previous', 'revoked')),
    created_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz,
    CONSTRAINT secrets_connection_purpose_version_unique UNIQUE (connection_id, purpose, version)
);

CREATE INDEX IF NOT EXISTS idx_secrets_org_connection
    ON secrets (org_id, connection_id, purpose, version DESC);

CREATE INDEX IF NOT EXISTS idx_secrets_org_status
    ON secrets (org_id, status);

CREATE UNIQUE INDEX IF NOT EXISTS idx_secrets_one_active_per_connection_purpose
    ON secrets (connection_id, purpose)
    WHERE status = 'active' AND connection_id IS NOT NULL;
