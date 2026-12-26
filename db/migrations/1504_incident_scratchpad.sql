-- M15-04: Incident scratchpad with citations (REQ-WF-055).
-- Minimal workers table (used by M15-04 and M15-05) and per-incident incident_state table.

CREATE TABLE IF NOT EXISTS workers (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    role text NOT NULL DEFAULT 'incident' CHECK (role IN ('incident')),
    channel_id text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, role, channel_id)
);

CREATE INDEX IF NOT EXISTS idx_workers_org_channel
    ON workers (org_id, channel_id);

CREATE TABLE IF NOT EXISTS incident_state (
    incident_id text NOT NULL,
    org_id uuid NOT NULL REFERENCES orgs(id),
    worker_id uuid NOT NULL REFERENCES workers(id),
    updated_at timestamptz NOT NULL DEFAULT now(),
    impact text NOT NULL DEFAULT '',
    conclusions jsonb NOT NULL DEFAULT '[]'::jsonb,
    mitigation_status text NOT NULL DEFAULT 'none'
        CHECK (mitigation_status IN ('none', 'proposed', 'approved', 'applied', 'verified', 'failed')),
    mitigation_citations jsonb NOT NULL DEFAULT '[]'::jsonb,
    remaining_risk jsonb NOT NULL DEFAULT '[]'::jsonb,
    evidence jsonb NOT NULL DEFAULT '[]'::jsonb,
    PRIMARY KEY (org_id, incident_id)
);

CREATE INDEX IF NOT EXISTS idx_incident_state_org_updated
    ON incident_state (org_id, updated_at DESC);
