ALTER TABLE investigations ADD COLUMN alert_record_uuid uuid GENERATED ALWAYS AS (
    CASE WHEN alert_record_id ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
         THEN alert_record_id::uuid END
) STORED;

CREATE INDEX idx_investigations_org_started_id ON investigations (org_id, started_at, id);
