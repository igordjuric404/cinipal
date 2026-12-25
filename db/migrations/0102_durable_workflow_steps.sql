-- M01-02: Durable investigation workflow step ledger, action dispatches, and investigation leases.
-- Every table carries org_id uuid NOT NULL and is indexed on (org_id, ...).

ALTER TABLE proposals
    ADD COLUMN IF NOT EXISTS step_run_id uuid;

CREATE INDEX IF NOT EXISTS idx_proposals_org_step_run
    ON proposals (org_id, step_run_id)
    WHERE step_run_id IS NOT NULL;

ALTER TABLE evidence
    ADD COLUMN IF NOT EXISTS step_run_id uuid;

CREATE INDEX IF NOT EXISTS idx_evidence_org_step_run
    ON evidence (org_id, step_run_id)
    WHERE step_run_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS step_runs (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    workflow_id text NOT NULL,
    step_name text NOT NULL,
    attempt integer NOT NULL CHECK (attempt >= 1),
    status text NOT NULL DEFAULT 'running',
    worker_id text NOT NULL DEFAULT '',
    container_name text,
    is_safe boolean NOT NULL DEFAULT true,
    result jsonb,
    error text,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    CONSTRAINT step_runs_unique_attempt UNIQUE (org_id, workflow_id, step_name, attempt)
);

CREATE INDEX IF NOT EXISTS idx_step_runs_org_investigation
    ON step_runs (org_id, investigation_id, started_at);

CREATE INDEX IF NOT EXISTS idx_step_runs_org_workflow_step
    ON step_runs (org_id, workflow_id, step_name, attempt);

CREATE TABLE IF NOT EXISTS action_dispatches (
    action_id text PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    workflow_id text NOT NULL,
    step_run_id uuid REFERENCES step_runs(id),
    worker_id text NOT NULL,
    lease_epoch bigint NOT NULL DEFAULT 1,
    status text NOT NULL DEFAULT 'dispatched',
    http_status integer,
    outcome_detail text,
    dispatched_at timestamptz NOT NULL DEFAULT now(),
    recorded_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_action_dispatches_org_investigation
    ON action_dispatches (org_id, investigation_id, dispatched_at);

CREATE INDEX IF NOT EXISTS idx_action_dispatches_org_status
    ON action_dispatches (org_id, status);

CREATE TABLE IF NOT EXISTS investigation_leases (
    investigation_id uuid PRIMARY KEY REFERENCES investigations(id),
    org_id uuid NOT NULL REFERENCES orgs(id),
    worker_id text NOT NULL,
    workflow_id text NOT NULL,
    lease_epoch bigint NOT NULL DEFAULT 1,
    leased_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_investigation_leases_org_expires
    ON investigation_leases (org_id, expires_at);
