ALTER TABLE action_history
    ADD COLUMN action_id text GENERATED ALWAYS AS (proposal_id) STORED,
    ADD COLUMN requested_by_person text,
    ADD COLUMN requested_by_agent jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN proposing_agent text,
    ADD COLUMN approver text,
    ADD COLUMN decision text CHECK (decision IN ('approved', 'rejected', 'expired', 'dismissed')),
    ADD COLUMN permission_applied text NOT NULL DEFAULT 'needs_approval',
    ADD COLUMN identity text NOT NULL DEFAULT 'shared' CHECK (identity IN ('shared', 'user')),
    ADD COLUMN outcome text,
    ADD COLUMN reasoning text NOT NULL DEFAULT '',
    ADD COLUMN evidence_refs jsonb NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN source jsonb NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN decided_at timestamptz,
    ADD COLUMN executed_at timestamptz;

-- Legacy execution entries can contain repeated proposal IDs. Keep them readable while
-- enforcing uniqueness for lifecycle records.
CREATE UNIQUE INDEX idx_action_history_lifecycle
    ON action_history (org_id, action_id) WHERE outcome IS NOT NULL;
