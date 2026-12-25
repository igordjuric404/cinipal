-- M07-02: Parallel hypothesis test child runs linked to parent investigations and M01 durable step runs.
-- Every table carries org_id uuid NOT NULL and is indexed on (org_id, ...).

CREATE TABLE IF NOT EXISTS hypothesis_test_runs (
    child_run_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    parent_investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    hypothesis_id uuid NOT NULL REFERENCES hypotheses(id) ON DELETE CASCADE,
    step_run_id uuid REFERENCES step_runs(id),
    workflow_id text NOT NULL,
    role text NOT NULL DEFAULT 'investigator',
    round integer NOT NULL DEFAULT 1 CHECK (round >= 1),
    status text NOT NULL DEFAULT 'running',
    data_scope jsonb NOT NULL DEFAULT '[]'::jsonb,
    data_sources jsonb NOT NULL DEFAULT '{}'::jsonb,
    result jsonb,
    error text,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_hypothesis_test_runs_org_parent
    ON hypothesis_test_runs (org_id, parent_investigation_id, round, started_at);

CREATE INDEX IF NOT EXISTS idx_hypothesis_test_runs_org_hypothesis
    ON hypothesis_test_runs (org_id, hypothesis_id, started_at);
