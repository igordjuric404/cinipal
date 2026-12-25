-- M10-01: versioned org-wide knowledge documents.

CREATE TABLE IF NOT EXISTS knowledge_documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    kind text NOT NULL CHECK (kind IN ('runbook', 'doc', 'skill', 'guidance', 'memory', 'upload')),
    path text NOT NULL,
    title text,
    content_type text,
    size_bytes integer,
    sha256 char(64),
    etag text,
    source text,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'publishing')),
    version integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT knowledge_documents_org_path_unique UNIQUE (org_id, path)
);

CREATE INDEX IF NOT EXISTS idx_knowledge_documents_org_path
    ON knowledge_documents (org_id, path);

CREATE INDEX IF NOT EXISTS idx_knowledge_documents_org_kind
    ON knowledge_documents (org_id, kind, path);

CREATE TABLE IF NOT EXISTS knowledge_versions (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    document_id uuid NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    version integer NOT NULL,
    sha256 char(64) NOT NULL,
    body text NOT NULL,
    created_by text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT knowledge_versions_document_version_unique UNIQUE (document_id, version)
);

CREATE INDEX IF NOT EXISTS idx_knowledge_versions_org_document
    ON knowledge_versions (org_id, document_id, version DESC);
