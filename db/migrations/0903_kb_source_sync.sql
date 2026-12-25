-- M09-03: Knowledge source sync engine tables (org-scoped).

CREATE TABLE IF NOT EXISTS kb_sources (
    id TEXT PRIMARY KEY,
    org_id uuid NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('local_seed', 'github')),
    connection_id TEXT NULL,
    root_path TEXT NOT NULL,
    include JSONB NOT NULL DEFAULT '["*.md"]'::jsonb,
    exclude JSONB NOT NULL DEFAULT '[]'::jsonb,
    team_id TEXT NULL,
    interval_s INTEGER NOT NULL DEFAULT 900,
    last_success_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_kb_sources_org ON kb_sources (org_id);

CREATE TABLE IF NOT EXISTS kb_sync_runs (
    id TEXT PRIMARY KEY,
    org_id uuid NOT NULL,
    source_id TEXT NOT NULL REFERENCES kb_sources(id) ON DELETE CASCADE,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ NULL,
    status TEXT NOT NULL CHECK (status IN ('ok', 'partial', 'failed')),
    added INTEGER NOT NULL DEFAULT 0,
    updated INTEGER NOT NULL DEFAULT 0,
    removed INTEGER NOT NULL DEFAULT 0,
    skipped_non_md INTEGER NOT NULL DEFAULT 0,
    error TEXT NULL
);

CREATE INDEX IF NOT EXISTS idx_kb_sync_runs_source ON kb_sync_runs (source_id, started_at DESC);

CREATE TABLE IF NOT EXISTS kb_documents (
    id TEXT PRIMARY KEY,
    org_id uuid NOT NULL,
    source_id TEXT NOT NULL REFERENCES kb_sources(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN ('imported', 'edited')),
    deleted_at TIMESTAMPTZ NULL,
    last_seen_run_id TEXT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_kb_documents_source_path ON kb_documents (source_id, path);
