-- M04-01: users, web sessions and OIDC login state for the web app (control/).
-- Numbered from 0401 so M04 migrations do not collide with other epics' numbers.

CREATE TABLE IF NOT EXISTS users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    email text NOT NULL,
    oidc_issuer text,
    oidc_subject text,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_org_oidc
    ON users (org_id, oidc_issuer, oidc_subject);

CREATE TABLE IF NOT EXISTS web_sessions (
    id uuid PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    user_id uuid NOT NULL REFERENCES users(id),
    token_hash text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL,
    last_seen_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    refresh_token_enc bytea,
    refresh_due_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_web_sessions_org_user
    ON web_sessions (org_id, user_id);

CREATE INDEX IF NOT EXISTS idx_web_sessions_refresh_due
    ON web_sessions (refresh_due_at)
    WHERE refresh_due_at IS NOT NULL AND revoked_at IS NULL;

CREATE TABLE IF NOT EXISTS oidc_login_state (
    state text PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    nonce text NOT NULL,
    code_verifier text NOT NULL,
    browser_hash text NOT NULL,
    return_to text NOT NULL,
    expires_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_oidc_login_state_org_expires
    ON oidc_login_state (org_id, expires_at);
