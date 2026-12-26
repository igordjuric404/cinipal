-- M05-04: stable root-cause keys for reuse of earlier findings.

ALTER TABLE investigations
    ADD COLUMN IF NOT EXISTS root_cause_key text;

CREATE INDEX IF NOT EXISTS idx_investigations_org_root_cause_key
    ON investigations (org_id, root_cause_key)
    WHERE root_cause_key IS NOT NULL;
