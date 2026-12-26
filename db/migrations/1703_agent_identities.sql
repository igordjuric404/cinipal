-- M17-03: Per-worker agent identities (org-scoped, read-only by default).

CREATE TABLE IF NOT EXISTS agent_identities (
    id TEXT PRIMARY KEY,
    org_id uuid NOT NULL,
    worker_id TEXT NOT NULL,
    turn_kind TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'read_only' CHECK (role IN ('read_only', 'write')),
    connection_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at TIMESTAMPTZ NULL
);

CREATE INDEX IF NOT EXISTS idx_agent_identities_org_worker
    ON agent_identities (org_id, worker_id);
