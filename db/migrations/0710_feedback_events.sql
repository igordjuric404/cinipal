-- M07-10: append-only history of investigation feedback votes.
-- The current vote stays on `feedback` (M10-13). A later vote by the same user
-- writes the previous vote here before the current row is replaced.

CREATE TABLE IF NOT EXISTS feedback_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id),
    feedback_id uuid REFERENCES feedback(id),
    user_id text NOT NULL,
    vote text NOT NULL CHECK (vote IN ('up', 'down')),
    comment text,
    previous_vote text CHECK (previous_vote IS NULL OR previous_vote IN ('up', 'down')),
    previous_comment text,
    source text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_feedback_events_org_investigation
    ON feedback_events (org_id, investigation_id, created_at ASC);

CREATE INDEX IF NOT EXISTS idx_feedback_events_org_user
    ON feedback_events (org_id, investigation_id, user_id, created_at ASC);
