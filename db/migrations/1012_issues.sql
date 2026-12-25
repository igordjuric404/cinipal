-- M10-12: issue records and investigation links.
-- Issues are org-scoped. A link says that one investigation found evidence for one issue.

CREATE TABLE IF NOT EXISTS issues (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    title text,
    component text,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'fix_in_progress', 'resolved')),
    root_cause_summary text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_issues_org_status_component
    ON issues (org_id, status, component, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_issues_org_created
    ON issues (org_id, created_at DESC);

CREATE TABLE IF NOT EXISTS issue_links (
    org_id uuid NOT NULL REFERENCES orgs(id),
    issue_id uuid NOT NULL REFERENCES issues(id) ON DELETE CASCADE,
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    match_reason text,
    linked_by text NOT NULL CHECK (linked_by IN ('agent', 'person')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (issue_id, investigation_id)
);

CREATE INDEX IF NOT EXISTS idx_issue_links_org_investigation
    ON issue_links (org_id, investigation_id);

CREATE INDEX IF NOT EXISTS idx_issue_links_org_issue
    ON issue_links (org_id, issue_id);
