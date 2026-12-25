-- M01-05: action history, split from the audit log.
-- action_history holds what audit_events must not: what was sent to the tool, what came back and
-- the reason (REQ-VIS-051). Only admins may read it (REQ-VIS-042).

CREATE TABLE IF NOT EXISTS action_history (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    proposal_id text NOT NULL CHECK (proposal_id <> ''),
    investigation_id uuid REFERENCES investigations(id),
    content jsonb NOT NULL DEFAULT '{}'::jsonb,
    reason text NOT NULL DEFAULT '',
    result jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_action_history_org_proposal
    ON action_history (org_id, proposal_id);

CREATE INDEX IF NOT EXISTS idx_action_history_org_created
    ON action_history (org_id, created_at);

-- On a new database this file runs before 0601 creates audit_events, so 0607 adds the same columns
-- at its end. Here they are added to a database that already has the table.
DO $$
BEGIN
    IF to_regclass('public.audit_events') IS NOT NULL THEN
        ALTER TABLE public.audit_events
            ADD COLUMN IF NOT EXISTS investigation_id uuid,
            ADD COLUMN IF NOT EXISTS proposal_id text GENERATED ALWAYS AS (action_id) STORED,
            ADD COLUMN IF NOT EXISTS dedupe_key uuid GENERATED ALWAYS AS (event_id) STORED;
    END IF;
END
$$;
