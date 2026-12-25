-- M10-12: Issues, the investigations linked to them, and proposals for new issues (REQ-WF-122).
-- M15 extends `issues` with the full lifecycle. A row in `issues` exists only after a person approved it.

CREATE TABLE IF NOT EXISTS issues (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    title text NOT NULL,
    component text NOT NULL,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'fix_in_progress', 'resolved')),
    root_cause_summary text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, id)
);

CREATE INDEX IF NOT EXISTS idx_issues_org_component_status
    ON issues (org_id, component, status);

CREATE TABLE IF NOT EXISTS issue_links (
    org_id uuid NOT NULL REFERENCES orgs(id),
    issue_id uuid NOT NULL,
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    match_reason text NOT NULL,
    linked_by text NOT NULL CHECK (linked_by IN ('agent', 'person')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (issue_id, investigation_id),
    FOREIGN KEY (org_id, issue_id) REFERENCES issues (org_id, id)
);

CREATE INDEX IF NOT EXISTS idx_issue_links_org_investigation
    ON issue_links (org_id, investigation_id);

CREATE TABLE IF NOT EXISTS issue_proposals (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    kind text NOT NULL DEFAULT 'issue_create' CHECK (kind = 'issue_create'),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    slack_channel_id text NOT NULL,
    slack_ts text NOT NULL DEFAULT '',
    root_cause_ts text NOT NULL DEFAULT '',
    title text NOT NULL,
    component text NOT NULL,
    root_cause_summary text NOT NULL,
    state text NOT NULL DEFAULT 'proposed' CHECK (state IN ('proposed', 'approved', 'rejected')),
    issue_id uuid,
    decided_by text,
    decided_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (org_id, issue_id) REFERENCES issues (org_id, id),
    CHECK (state = 'proposed' OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)),
    CHECK ((state = 'approved') = (issue_id IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS idx_issue_proposals_org_state
    ON issue_proposals (org_id, state);

CREATE INDEX IF NOT EXISTS idx_issue_proposals_org_investigation
    ON issue_proposals (org_id, investigation_id);
