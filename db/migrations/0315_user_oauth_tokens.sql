-- M03-15: per-person GitHub user tokens for write identity (REQ-WF-091, REQ-ADM-017).
-- Tokens are ciphertext plus key_id; the key itself is never stored in the database.
-- One row per (org, person, provider). Never a shared credential row.

CREATE TABLE IF NOT EXISTS user_oauth_tokens (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    person_id text NOT NULL CHECK (length(trim(person_id)) > 0),
    provider text NOT NULL CHECK (provider IN ('github')),
    ciphertext bytea NOT NULL,
    key_id uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, person_id, provider)
);

CREATE INDEX IF NOT EXISTS idx_user_oauth_tokens_org_expires
    ON user_oauth_tokens (org_id, expires_at);

CREATE INDEX IF NOT EXISTS idx_user_oauth_tokens_org_person
    ON user_oauth_tokens (org_id, person_id, provider);
