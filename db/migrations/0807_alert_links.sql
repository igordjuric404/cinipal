CREATE TABLE alert_links (
    org_id uuid NOT NULL REFERENCES orgs(id),
    duplicate_alert_id uuid NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
    answer_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    link_kind text NOT NULL CHECK (link_kind IN ('duplicate', 'shared_root_cause')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, duplicate_alert_id)
);
