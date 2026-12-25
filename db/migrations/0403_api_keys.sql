-- M04-03: API keys (personal and mcp) for Bearer authentication.
-- Every table carries org_id uuid NOT NULL. Only the SHA-256 hash is stored.

CREATE TABLE IF NOT EXISTS api_keys (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    kind text NOT NULL CHECK (kind IN ('personal', 'mcp')),
    owner_user_id uuid NOT NULL REFERENCES users(id),
    prefix text NOT NULL,
    key_hash text NOT NULL UNIQUE,
    created_by uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    last_used_at timestamptz,
    revoked_at timestamptz,
    revoked_by uuid REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_api_keys_org_owner
    ON api_keys (org_id, owner_user_id, created_at ASC);

CREATE INDEX IF NOT EXISTS idx_api_keys_org_hash
    ON api_keys (org_id, key_hash)
    WHERE revoked_at IS NULL;
