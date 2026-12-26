WITH completed AS (
    SELECT s.org_id, s.investigation_id, max(s.finished_at) AS finished_at
    FROM step_runs s
    WHERE s.step_name = 'propose_fix' AND s.status = 'done' AND s.finished_at IS NOT NULL
      AND EXISTS (SELECT 1 FROM report_revisions r WHERE r.org_id = s.org_id
                  AND r.investigation_id = s.investigation_id AND r.section = 'report' AND r.reason = 'initial')
    GROUP BY s.org_id, s.investigation_id
)
UPDATE investigations i SET status = 'closed', closed_at = c.finished_at
FROM completed c
WHERE i.org_id = c.org_id AND i.id = c.investigation_id AND i.slack_channel_id IS NULL
  AND i.status = 'open' AND NOT i.stop_requested AND i.closed_at IS NULL;
