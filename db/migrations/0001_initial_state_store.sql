-- M01-01: Org-scoped Postgres state store and durable step ledger.
-- Every table except schema_migrations carries org_id uuid NOT NULL and is indexed on (org_id, ...).

CREATE EXTENSION IF NOT EXISTS pgcrypto;

DO $$
BEGIN
    CREATE TYPE session_status AS ENUM (
        'running',
        'idle',
        'follow_up_running',
        'failed',
        'cancelled'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    CREATE TYPE ledger_kind AS ENUM (
        'message',
        'evidence',
        'analysis',
        'sandbox'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

CREATE TABLE IF NOT EXISTS orgs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL,
    name text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT orgs_org_id_matches_id CHECK (org_id = id)
);

CREATE INDEX IF NOT EXISTS idx_orgs_org_id ON orgs (org_id);

INSERT INTO orgs (id, org_id, name)
VALUES (
    '00000000-0000-4000-8000-000000000001',
    '00000000-0000-4000-8000-000000000001',
    'default'
)
ON CONFLICT (name) DO NOTHING;

CREATE TABLE IF NOT EXISTS investigations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    owner_id text,
    status text NOT NULL DEFAULT 'open',
    slack_channel_id text,
    thread_ts text,
    alert_record_id text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    closed_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_investigations_org_created
    ON investigations (org_id, created_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_investigations_org_slack_thread
    ON investigations (org_id, slack_channel_id, thread_ts)
    WHERE slack_channel_id IS NOT NULL AND thread_ts IS NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_investigations_org_alert
    ON investigations (org_id, alert_record_id)
    WHERE alert_record_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS sessions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    agent_session_id text NOT NULL DEFAULT '',
    status session_status NOT NULL DEFAULT 'running',
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_sessions_org_investigation
    ON sessions (org_id, investigation_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS proposals (
    id text PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    slack_channel_id text NOT NULL,
    slack_ts text NOT NULL,
    action text NOT NULL,
    target text NOT NULL,
    params jsonb NOT NULL DEFAULT '{}'::jsonb,
    reason text NOT NULL DEFAULT '',
    state text NOT NULL DEFAULT 'pending',
    created_at timestamptz NOT NULL DEFAULT now(),
    decided_by text,
    decided_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_proposals_org_investigation
    ON proposals (org_id, investigation_id);

CREATE INDEX IF NOT EXISTS idx_proposals_org_state
    ON proposals (org_id, state);

CREATE INDEX IF NOT EXISTS idx_proposals_org_channel
    ON proposals (org_id, slack_channel_id);

CREATE TABLE IF NOT EXISTS events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid REFERENCES investigations(id),
    incident_id text NOT NULL DEFAULT '',
    step_run_id uuid,
    ts timestamptz NOT NULL DEFAULT now(),
    type text NOT NULL,
    data jsonb NOT NULL DEFAULT '{}'::jsonb,
    seq bigserial NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_org_incident
    ON events (org_id, incident_id, seq);

CREATE INDEX IF NOT EXISTS idx_events_org_investigation
    ON events (org_id, investigation_id, seq);

CREATE INDEX IF NOT EXISTS idx_events_org_step_run
    ON events (org_id, step_run_id)
    WHERE step_run_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS ledger_entries (
    id bigserial PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    step_run_id uuid,
    kind ledger_kind NOT NULL,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ledger_entries_org_investigation
    ON ledger_entries (org_id, investigation_id, id);

CREATE INDEX IF NOT EXISTS idx_ledger_entries_org_kind
    ON ledger_entries (org_id, investigation_id, kind, id);

CREATE INDEX IF NOT EXISTS idx_ledger_entries_org_step_run
    ON ledger_entries (org_id, step_run_id)
    WHERE step_run_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS evidence (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    source text NOT NULL,
    query_text text NOT NULL DEFAULT '',
    range_start timestamptz,
    range_end timestamptz,
    result_hash text NOT NULL DEFAULT '',
    result jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_evidence_org_investigation
    ON evidence (org_id, investigation_id, created_at);

CREATE INDEX IF NOT EXISTS idx_evidence_org_source
    ON evidence (org_id, source, created_at DESC);

CREATE TABLE IF NOT EXISTS sandboxes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    volume_name text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_sandboxes_org_investigation
    ON sandboxes (org_id, investigation_id);
