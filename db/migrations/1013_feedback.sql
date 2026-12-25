-- M10-13: thumbs feedback on investigations.
-- A person has at most one current signal per investigation. A changed vote inserts a
-- new row and points the earlier current row at it through superseded_by, so the vote
-- history stays append-only.

CREATE TABLE IF NOT EXISTS feedback (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    session_id uuid REFERENCES sessions(id),
    direction text NOT NULL CHECK (direction IN ('up', 'down')),
    description text,
    user_id text NOT NULL,
    source text NOT NULL CHECK (source IN ('slack_button', 'slack_reaction', 'web', 'mcp')),
    created_at timestamptz NOT NULL DEFAULT now(),
    superseded_by uuid,
    CONSTRAINT feedback_down_needs_description
        CHECK (direction = 'up' OR (description IS NOT NULL AND length(description) > 0))
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_feedback_one_current_per_user
    ON feedback (org_id, investigation_id, user_id)
    WHERE superseded_by IS NULL;

CREATE INDEX IF NOT EXISTS idx_feedback_org_investigation
    ON feedback (org_id, investigation_id, created_at);

CREATE INDEX IF NOT EXISTS idx_feedback_org_user
    ON feedback (org_id, user_id, created_at DESC);
