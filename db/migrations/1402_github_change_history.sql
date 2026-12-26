-- M14-02 (REQ-ENG-157): Code and change history ingestion from GitHub.
-- Every table carries org_id uuid NOT NULL for strict tenant isolation.

CREATE TABLE IF NOT EXISTS repo_sources (
    id TEXT PRIMARY KEY,
    org_id uuid NOT NULL,
    connection_id TEXT NOT NULL,
    owner TEXT NOT NULL,
    repo TEXT NOT NULL,
    default_branch TEXT NOT NULL DEFAULT 'main',
    paths JSONB NOT NULL DEFAULT '[]'::jsonb,
    cursor_merged_at TIMESTAMPTZ NULL,
    cursor_sha TEXT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_repo_sources_org_enabled
    ON repo_sources (org_id, enabled);

CREATE TABLE IF NOT EXISTS change_events (
    id TEXT PRIMARY KEY,
    org_id uuid NOT NULL,
    repo_source_id TEXT NOT NULL REFERENCES repo_sources(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('pr_merged', 'commit')),
    ref TEXT NOT NULL,
    merged_at TIMESTAMPTZ NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    files JSONB NOT NULL DEFAULT '[]'::jsonb,
    summary TEXT NOT NULL DEFAULT '' CHECK (char_length(summary) <= 500),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (repo_source_id, kind, ref)
);

CREATE INDEX IF NOT EXISTS idx_change_events_org_merged_at
    ON change_events (org_id, merged_at DESC);

CREATE TABLE IF NOT EXISTS code_index (
    id TEXT PRIMARY KEY,
    org_id uuid NOT NULL,
    repo_source_id TEXT NOT NULL REFERENCES repo_sources(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    blob_sha TEXT NOT NULL,
    symbols JSONB NOT NULL DEFAULT '[]'::jsonb,
    snippet TEXT NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (repo_source_id, path, blob_sha)
);

CREATE INDEX IF NOT EXISTS idx_code_index_org_source
    ON code_index (org_id, repo_source_id);
