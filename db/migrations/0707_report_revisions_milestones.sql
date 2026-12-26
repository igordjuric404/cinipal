-- M07-07: Append-only report revisions, derived milestones, and re-run lineage.

ALTER TABLE investigations
    ADD COLUMN IF NOT EXISTS parent_id uuid REFERENCES investigations(id),
    ADD COLUMN IF NOT EXISTS reinvestigation_of uuid REFERENCES investigations(id);

CREATE INDEX IF NOT EXISTS idx_investigations_org_parent_id
    ON investigations (org_id, parent_id)
    WHERE parent_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_investigations_org_reinvestigation_of
    ON investigations (org_id, reinvestigation_of)
    WHERE reinvestigation_of IS NOT NULL;

CREATE TABLE IF NOT EXISTS milestones (
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    kind text NOT NULL,
    at timestamptz NOT NULL,
    elapsed_seconds integer NOT NULL,
    excluded_wait_seconds integer NOT NULL DEFAULT 0,
    measured boolean NOT NULL,
    CONSTRAINT milestones_kind_check
        CHECK (kind IN ('first_hypothesis', 'converged_root_cause', 'investigation_end')),
    PRIMARY KEY (org_id, investigation_id, kind)
);

CREATE INDEX IF NOT EXISTS idx_milestones_org_inv
    ON milestones (org_id, investigation_id);
