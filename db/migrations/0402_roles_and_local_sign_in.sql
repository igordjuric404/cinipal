-- M04-02: org sign-in flags, user roles, local password hashes, and local sign-in lockout log.
-- Every table carries org_id uuid NOT NULL.

ALTER TABLE orgs
    ADD COLUMN IF NOT EXISTS local_sign_in_enabled boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS oidc_enabled boolean NOT NULL DEFAULT true;

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS role text NOT NULL DEFAULT 'member' CHECK (role IN ('admin', 'member')),
    ADD COLUMN IF NOT EXISTS password_hash text,
    ADD COLUMN IF NOT EXISTS last_sign_in_at timestamptz;

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_org_email
    ON users (org_id, lower(email));

CREATE INDEX IF NOT EXISTS idx_users_org_role
    ON users (org_id, role);

CREATE TABLE IF NOT EXISTS local_login_attempts (
    id bigserial PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    email_norm text NOT NULL,
    attempted_at timestamptz NOT NULL,
    succeeded boolean NOT NULL DEFAULT false
);

CREATE INDEX IF NOT EXISTS idx_local_login_attempts_org_email_time
    ON local_login_attempts (org_id, email_norm, attempted_at DESC);
