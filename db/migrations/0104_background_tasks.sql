-- M01-04: durable background tasks and the judge button's guards.

CREATE TABLE IF NOT EXISTS tasks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    -- NULL only for a judge timer: it starts before its incident channel exists.
    investigation_id uuid REFERENCES investigations(id),
    workflow_id text,
    kind text NOT NULL CHECK (kind IN ('verify', 'runbook', 'judge_timer')),
    state text NOT NULL DEFAULT 'queued'
        CHECK (state IN ('queued', 'running', 'standby', 'done', 'failed')),
    sandbox_volume text,
    agent_session_id text,
    -- Where the task's memory lives: 'ledger_entries:<investigation id>'.
    memory_ref text,
    wake_at timestamptz,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_tasks_org_state
    ON tasks (org_id, state, wake_at);

CREATE INDEX IF NOT EXISTS idx_tasks_org_investigation
    ON tasks (org_id, investigation_id);

-- Cooldown, daily count and start message of the judge button. The running incident is a task.
CREATE TABLE IF NOT EXISTS judge_guards (
    org_id uuid NOT NULL PRIMARY KEY REFERENCES orgs(id),
    guards jsonb NOT NULL DEFAULT '{}'::jsonb,
    updated_at timestamptz NOT NULL DEFAULT now()
);
