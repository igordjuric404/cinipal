CREATE TABLE service_accounts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    name text NOT NULL CHECK (length(trim(name)) > 0),
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    created_at timestamptz NOT NULL DEFAULT now(),
    disabled_at timestamptz,
    UNIQUE (org_id, id),
    CHECK ((status = 'disabled') = (disabled_at IS NOT NULL))
);

-- Public api_keys belongs to M04-03 and contains personal and MCP keys.
CREATE SCHEMA service_account_auth;

CREATE TABLE service_account_auth.api_keys (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL,
    service_account_id uuid NOT NULL,
    prefix text NOT NULL CHECK (length(prefix) = 8),
    key_hash text NOT NULL UNIQUE CHECK (key_hash ~ '^[0-9a-f]{64}$'),
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'revoked')),
    created_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz,
    FOREIGN KEY (org_id, service_account_id) REFERENCES service_accounts (org_id, id),
    CHECK ((status = 'revoked') = (revoked_at IS NOT NULL))
);

CREATE INDEX idx_service_account_keys_account
    ON service_account_auth.api_keys (org_id, service_account_id, created_at, id);

CREATE FUNCTION service_account_auth.keep_key_revoked() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status = 'revoked' AND NEW.status <> 'revoked' THEN
        RAISE check_violation USING MESSAGE = 'Revoked service-account keys cannot be reactivated';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER keep_key_revoked
    BEFORE UPDATE ON service_account_auth.api_keys
    FOR EACH ROW EXECUTE FUNCTION service_account_auth.keep_key_revoked();
