CREATE TABLE intake_rules (
    org_id uuid NOT NULL REFERENCES orgs(id),
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    pattern text NOT NULL,
    channel_type text NOT NULL CHECK (channel_type IN ('alert', 'change_event', 'general')),
    action text NOT NULL CHECK (action IN ('investigate', 'none')),
    auto_deploy boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX intake_rules_org_created_idx ON intake_rules (org_id, created_at);

CREATE TABLE intake_join_tokens (
    org_id uuid NOT NULL REFERENCES orgs(id),
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    token_hash text NOT NULL UNIQUE,
    label text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz
);
