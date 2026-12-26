ALTER TABLE knowledge_documents
    ADD COLUMN source_investigation_id uuid REFERENCES investigations(id) ON DELETE SET NULL,
    ADD COLUMN source_session_url text;
