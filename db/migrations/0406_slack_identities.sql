-- M04-06: Slack actor identities, one-time explicit link codes, org allowed email domains, and session ownership.
-- Every table carries org_id uuid NOT NULL.

ALTER TABLE orgs
    ADD COLUMN IF NOT EXISTS slack_allowed_email_domains text[] NOT NULL DEFAULT '{}'::text[];

ALTER TABLE sessions
    ADD COLUMN IF NOT EXISTS owner_user_id text;

CREATE TABLE IF NOT EXISTS slack_identities (
    org_id uuid NOT NULL REFERENCES orgs(id),
    slack_team_id text NOT NULL,
    slack_user_id text NOT NULL,
    user_id uuid NOT NULL REFERENCES users(id),
    linked_by text NOT NULL CHECK (linked_by IN ('email_match', 'explicit_link', 'admin')),
    linked_at timestamptz NOT NULL DEFAULT now(),
    verified_email text,
    slack_confirmed_at timestamptz,
    PRIMARY KEY (org_id, slack_team_id, slack_user_id)
);

CREATE INDEX IF NOT EXISTS idx_slack_identities_org_user
    ON slack_identities (org_id, user_id);

CREATE TABLE IF NOT EXISTS slack_link_codes (
    code_hash text PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    user_id uuid NOT NULL REFERENCES users(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    used_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_slack_link_codes_org_user
    ON slack_link_codes (org_id, user_id);

CREATE INDEX IF NOT EXISTS idx_slack_link_codes_org_expires
    ON slack_link_codes (org_id, expires_at);
