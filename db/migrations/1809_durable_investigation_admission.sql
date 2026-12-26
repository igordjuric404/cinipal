ALTER TABLE investigations ADD COLUMN manual_alert_id uuid;
ALTER TABLE investigation_start_requests ADD COLUMN attempts integer NOT NULL DEFAULT 0,
    ADD COLUMN retry_after timestamptz NOT NULL DEFAULT now();
ALTER TABLE investigation_followups ADD COLUMN session_id uuid REFERENCES sessions(id),
    ADD COLUMN attempts integer NOT NULL DEFAULT 0,
    ADD COLUMN retry_after timestamptz NOT NULL DEFAULT now();

UPDATE investigations i SET manual_alert_id = (r.alert_route->>'alert_record_id')::uuid
FROM investigation_start_requests r WHERE r.org_id = i.org_id AND r.investigation_id = i.id
  AND i.trigger_class = 'human' AND i.alert_record_id IS NULL
  AND r.alert_route->>'alert_record_id' ~ '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$';

WITH latest AS (
    SELECT DISTINCT ON (org_id, investigation_id) org_id, investigation_id, status, updated_at
    FROM sessions ORDER BY org_id, investigation_id, updated_at DESC, id DESC
)
UPDATE investigations i SET status = CASE WHEN i.status = 'stopped' THEN 'stopped' ELSE 'failed' END,
    closed_at = GREATEST(i.updated_at, s.updated_at)
FROM latest s WHERE s.org_id = i.org_id AND s.investigation_id = i.id AND i.closed_at IS NULL
  AND (i.status = 'stopped' OR (i.status = 'open' AND s.status = 'failed'))
  AND NOT EXISTS (SELECT 1 FROM sessions a WHERE a.org_id = i.org_id AND a.investigation_id = i.id
                  AND a.status IN ('running','follow_up_running'))
  AND NOT EXISTS (SELECT 1 FROM investigation_leases l WHERE l.org_id = i.org_id AND l.investigation_id = i.id
                  AND l.expires_at > now());

UPDATE investigations i SET closed_at = updated_at
WHERE i.status = 'stopped' AND i.closed_at IS NULL
  AND NOT EXISTS (SELECT 1 FROM sessions a WHERE a.org_id = i.org_id AND a.investigation_id = i.id)
  AND NOT EXISTS (SELECT 1 FROM investigation_leases l WHERE l.org_id = i.org_id AND l.investigation_id = i.id
                  AND l.expires_at > now());
