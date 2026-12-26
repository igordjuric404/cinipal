-- M11-03: Append-only investigation report versions for REST API (REQ-API-037, REQ-WF-140).

CREATE TABLE IF NOT EXISTS investigation_reports (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL,
    file_path text NOT NULL,
    version_id text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    content jsonb NOT NULL,
    UNIQUE (investigation_id, file_path, version_id)
);

CREATE INDEX IF NOT EXISTS idx_investigation_reports_org_inv
    ON investigation_reports (org_id, investigation_id, created_at ASC);
