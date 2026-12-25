-- M02-02: Encrypted secret store and unified versioned per-org DEKs (D19, D25).
-- Shared with M17-01 via common/crypto.py. Every table carries org_id uuid NOT NULL.

CREATE TABLE IF NOT EXISTS org_keys (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    version integer NOT NULL CHECK (version > 0),
    wrapped_dek bytea NOT NULL,
    kek_id text NOT NULL,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'previous', 'retired')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, version)
);

CREATE INDEX IF NOT EXISTS idx_org_keys_org_status
    ON org_keys (org_id, status);

CREATE UNIQUE INDEX IF NOT EXISTS idx_org_keys_one_active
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
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'previous', 'revoked')),
    created_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz,
    UNIQUE (connection_id, purpose, version)
);

CREATE INDEX IF NOT EXISTS idx_secrets_org_connection
    ON secrets (org_id, connection_id, purpose, status);

CREATE INDEX IF NOT EXISTS idx_secrets_org_key
    ON secrets (org_id, key_id);
