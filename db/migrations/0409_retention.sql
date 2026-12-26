-- M04-09: retention settings and the summary/raw split of investigation events.

ALTER TABLE org_settings
    ADD COLUMN IF NOT EXISTS session_state_retention_days integer NOT NULL DEFAULT 7
        CHECK (session_state_retention_days >= 1),
    ADD COLUMN IF NOT EXISTS learned_knowledge_retention text NOT NULL DEFAULT 'keep'
        CHECK (learned_knowledge_retention IN ('keep', 'expire_after_days'));

CREATE TABLE IF NOT EXISTS investigation_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    type text NOT NULL,
    payload_kind text NOT NULL CHECK (payload_kind IN ('summary', 'raw')),
    data jsonb NOT NULL DEFAULT '{}'::jsonb,
    data_ciphertext bytea,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_investigation_events_org_investigation
    ON investigation_events (org_id, investigation_id, created_at);
