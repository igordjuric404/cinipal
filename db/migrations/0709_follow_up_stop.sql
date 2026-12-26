-- M07-09: durable stop flag and append-only report revisions, including final_findings.

ALTER TABLE investigations
    ADD COLUMN IF NOT EXISTS stop_requested boolean NOT NULL DEFAULT false;

ALTER TABLE investigations
    ADD COLUMN IF NOT EXISTS stop_requested_at timestamptz;

ALTER TABLE investigations
    ADD COLUMN IF NOT EXISTS stop_requested_by text;

CREATE TABLE IF NOT EXISTS report_revisions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    version integer NOT NULL CHECK (version >= 1),
    created_at timestamptz NOT NULL DEFAULT now(),
    section text NOT NULL,
    content jsonb NOT NULL,
    reason text NOT NULL,
    UNIQUE (investigation_id, version)
);

CREATE INDEX IF NOT EXISTS idx_report_revisions_org_inv
    ON report_revisions (org_id, investigation_id, version ASC);

CREATE TABLE IF NOT EXISTS investigation_followups (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    question text NOT NULL,
    asked_by text NOT NULL,
    answer text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_investigation_followups_org_inv
    ON investigation_followups (org_id, investigation_id, created_at ASC);
