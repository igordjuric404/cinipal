-- M01-06: Redacted legacy state import cut-over tracking and event deduplication.

ALTER TABLE events
    ADD COLUMN IF NOT EXISTS legacy_key text;

CREATE UNIQUE INDEX IF NOT EXISTS idx_events_org_legacy_key
    ON events (org_id, legacy_key)
    WHERE legacy_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS legacy_state_imports (
    org_id uuid NOT NULL REFERENCES orgs(id),
    source text NOT NULL,
    expected_count integer NOT NULL DEFAULT 0,
    imported_count integer NOT NULL DEFAULT 0,
    skipped_count integer NOT NULL DEFAULT 0,
    duplicate_count integer NOT NULL DEFAULT 0,
    completed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, source)
);

CREATE INDEX IF NOT EXISTS idx_legacy_state_imports_org
    ON legacy_state_imports (org_id, completed_at DESC);
