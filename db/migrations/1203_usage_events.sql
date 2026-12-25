-- M12-03: Usage ledger and per-turn token/cost capture.
-- Org-scoped table storing one row per agent turn, updated live while running
-- and finalized on turn completion (ok, failed, or timeout).

CREATE TABLE IF NOT EXISTS usage_events (
    usage_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid REFERENCES investigations(id),
    incident_id text NOT NULL DEFAULT '',
    turn text NOT NULL,
    billable_action text NOT NULL CHECK (
        billable_action IN ('chat', 'task', 'investigation', 'incident', 'triage')
    ),
    status text NOT NULL DEFAULT 'running' CHECK (
        status IN ('running', 'ok', 'failed', 'timeout')
    ),
    input_tokens bigint NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
    output_tokens bigint NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    cache_read_tokens bigint NOT NULL DEFAULT 0 CHECK (cache_read_tokens >= 0),
    cache_write_tokens bigint NOT NULL DEFAULT 0 CHECK (cache_write_tokens >= 0),
    num_turns integer NOT NULL DEFAULT 0 CHECK (num_turns >= 0),
    duration_ms integer CHECK (duration_ms IS NULL OR duration_ms >= 0),
    model text,
    cost_usd numeric(12, 6),
    cost_basis text NOT NULL DEFAULT 'subscription' CHECK (
        cost_basis IN ('reported', 'subscription')
    ),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_usage_events_org_created
    ON usage_events (org_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_usage_events_org_investigation
    ON usage_events (org_id, investigation_id, created_at ASC)
    WHERE investigation_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_usage_events_org_incident
    ON usage_events (org_id, incident_id, created_at ASC)
    WHERE incident_id <> '';

CREATE INDEX IF NOT EXISTS idx_usage_events_org_action
    ON usage_events (org_id, billable_action, created_at DESC);
