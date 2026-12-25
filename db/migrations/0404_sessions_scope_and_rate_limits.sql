-- M04-04: Session scoping (api_version, creator, first views), web session auth_method, and rate limit hits.
-- Every table carries org_id uuid NOT NULL.

ALTER TABLE web_sessions
    ADD COLUMN IF NOT EXISTS auth_method text NOT NULL DEFAULT 'oidc' CHECK (auth_method IN ('oidc', 'local'));

ALTER TABLE sessions
    ADD COLUMN IF NOT EXISTS api_version text NOT NULL DEFAULT 'v1' CHECK (api_version IN ('v1', 'v2')),
    ADD COLUMN IF NOT EXISTS created_by_user_id uuid REFERENCES users(id),
    ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();

CREATE INDEX IF NOT EXISTS idx_sessions_org_api_version_created
    ON sessions (org_id, api_version, created_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS session_views (
    org_id uuid NOT NULL REFERENCES orgs(id),
    session_id uuid NOT NULL REFERENCES sessions(id),
    user_id uuid NOT NULL REFERENCES users(id),
    first_viewed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, session_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_session_views_org_user
    ON session_views (org_id, user_id, session_id);

CREATE TABLE IF NOT EXISTS rate_limit_hits (
    id bigserial PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    token_id text NOT NULL,
    hit_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rate_limit_hits_org_token_time
    ON rate_limit_hits (org_id, token_id, hit_at ASC);
