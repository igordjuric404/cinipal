-- M10-02: alert-linked runbooks and relevance retrieval over knowledge metadata.

ALTER TABLE knowledge_documents
    ADD COLUMN IF NOT EXISTS summary text NOT NULL DEFAULT '';

-- The retrieval index covers only the title, path and one-line summary. Document
-- bodies stay outside the index on purpose: unlinked knowledge is retrieved by
-- relevance and returned as snippets, not as whole files.
CREATE INDEX IF NOT EXISTS idx_knowledge_documents_search
    ON knowledge_documents USING GIN (
        to_tsvector(
            'simple',
            coalesce(title, '') || ' ' || path || ' ' || coalesce(summary, '') || ' ' ||
            regexp_replace(
                regexp_replace(
                    coalesce(title, '') || ' ' || path || ' ' || coalesce(summary, ''),
                    '([a-z0-9])([A-Z])', '\1 \2', 'g'
                ),
                '[^A-Za-z0-9]+', ' ', 'g'
            )
        )
    );

CREATE TABLE IF NOT EXISTS knowledge_alert_links (
    org_id uuid NOT NULL,
    alert_rule text NOT NULL,
    document_id uuid NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    PRIMARY KEY (org_id, alert_rule)
);

CREATE INDEX IF NOT EXISTS idx_knowledge_alert_links_document
    ON knowledge_alert_links (org_id, document_id);
