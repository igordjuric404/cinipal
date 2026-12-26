-- M15-05: Worker schedules store and durable single-fire ledger (REQ-WF-059).

CREATE TABLE IF NOT EXISTS schedules (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    worker_id uuid NOT NULL REFERENCES workers(id),
    channel_id text NOT NULL,
    created_by text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('once', 'recurring')),
    run_at timestamptz NULL,
    every integer NULL CHECK (every IS NULL OR every > 0),
    unit text NULL CHECK (unit IS NULL OR unit IN ('hour', 'day')),
    timezone text NOT NULL,
    instructions text NOT NULL,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'deleted')),
    next_run_at timestamptz NULL,
    last_run_at timestamptz NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_schedules_org_due
    ON schedules (org_id, status, next_run_at);

CREATE INDEX IF NOT EXISTS idx_schedules_org_worker
    ON schedules (org_id, worker_id);

CREATE TABLE IF NOT EXISTS schedule_fires (
    idempotency_key text PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    schedule_id uuid NOT NULL REFERENCES schedules(id) ON DELETE CASCADE,
    fired_for timestamptz NOT NULL,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'cancelled')),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_schedule_fires_org_schedule
    ON schedule_fires (org_id, schedule_id, status);
