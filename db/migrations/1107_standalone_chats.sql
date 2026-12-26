-- M11-07: Standalone chats owned by 'me' or 'organization' with share token and escalation (REQ-WF-137, REQ-WF-138).

CREATE TABLE IF NOT EXISTS chats (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    owner_type text NOT NULL CHECK (owner_type IN ('me', 'organization')),
    owner_user_id text NULL,
    share_token text NULL UNIQUE,
    title text NOT NULL DEFAULT '',
    origin text NOT NULL DEFAULT 'web' CHECK (origin IN ('slack', 'web', 'api', 'mcp')),
    investigation_id uuid NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_chats_org_owner
    ON chats (org_id, owner_type, owner_user_id, created_at DESC);
