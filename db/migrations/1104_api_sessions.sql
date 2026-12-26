-- M11-04: REST sessions with idempotency keys, follow-ups, concurrency cap, and timeout (REQ-API-007..012).

CREATE TABLE IF NOT EXISTS api_sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NULL,
    title text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'running',
    idempotency_key text NOT NULL,
    created_by_key_id text NOT NULL,
    time_window jsonb NULL,
    thinking_mode text NOT NULL DEFAULT 'default',
    agent_session_id text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, created_by_key_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_api_sessions_org_status
    ON api_sessions (org_id, status, updated_at DESC);
