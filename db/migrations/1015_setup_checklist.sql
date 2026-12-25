-- M10-15: onboarding setup-checklist state. Connection rows and their health history
-- are owned by M02-03; this table records only whether the org-level gate is open.

CREATE TABLE IF NOT EXISTS setup_checklist (
    org_id uuid NOT NULL PRIMARY KEY REFERENCES orgs(id),
    state text NOT NULL DEFAULT 'open' CHECK (state IN ('open', 'closed')),
    closed_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((state = 'open' AND closed_at IS NULL) OR (state = 'closed' AND closed_at IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS idx_setup_checklist_state
    ON setup_checklist (state, org_id);
