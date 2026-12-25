-- M10-13: Thumbs feedback capture on investigations and investigation lineage across re-runs.

CREATE TABLE IF NOT EXISTS investigation_lineage (
    org_id uuid NOT NULL REFERENCES orgs(id),
    parent_id uuid NOT NULL REFERENCES investigations(id),
    child_id uuid NOT NULL REFERENCES investigations(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, parent_id, child_id),
    CONSTRAINT investigation_lineage_not_self CHECK (parent_id <> child_id)
);

CREATE INDEX IF NOT EXISTS idx_investigation_lineage_org_parent
    ON investigation_lineage (org_id, parent_id);

CREATE INDEX IF NOT EXISTS idx_investigation_lineage_org_child
    ON investigation_lineage (org_id, child_id);

CREATE TABLE IF NOT EXISTS feedback (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    session_id uuid REFERENCES sessions(id),
    direction text NOT NULL CHECK (direction IN ('up', 'down')),
    description text,
    user_id text NOT NULL,
    source text NOT NULL CHECK (source IN ('slack_button', 'slack_reaction', 'web', 'mcp')),
    created_at timestamptz NOT NULL DEFAULT now(),
    superseded_by uuid REFERENCES feedback(id),
    CONSTRAINT feedback_description_required_for_down CHECK (
        direction = 'up' OR (description IS NOT NULL AND length(btrim(description)) > 0)
    )
);

CREATE INDEX IF NOT EXISTS idx_feedback_org_investigation
    ON feedback (org_id, investigation_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_feedback_org_user_investigation
    ON feedback (org_id, investigation_id, user_id, created_at DESC);

CREATE UNIQUE INDEX IF NOT EXISTS idx_feedback_org_current_vote
    ON feedback (org_id, investigation_id, user_id)
    WHERE superseded_by IS NULL;
