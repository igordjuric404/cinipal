-- M02-04: a secret has a name that a $.load.<NAME> header placeholder must match exactly.
-- Rows written before this migration get the default name TOKEN (secrets_store DEFAULT_SECRET_NAME).

ALTER TABLE secrets
    ADD COLUMN IF NOT EXISTS name text NOT NULL DEFAULT 'TOKEN'
        CONSTRAINT secrets_name_format CHECK (name ~ '^[A-Za-z_][A-Za-z0-9_]{0,127}$');

-- A name keeps its previous and revoked versions, so only the active row is unique.
CREATE UNIQUE INDEX IF NOT EXISTS idx_secrets_one_active_name
    ON secrets (connection_id, purpose, name)
    WHERE status = 'active';
