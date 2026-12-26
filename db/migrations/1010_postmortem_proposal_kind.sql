-- M10-10: a postmortem draft is a knowledge proposal of its own kind.

ALTER TABLE knowledge_proposals
    DROP CONSTRAINT IF EXISTS knowledge_proposals_kind_check;

ALTER TABLE knowledge_proposals
    ADD CONSTRAINT knowledge_proposals_kind_check
    CHECK (kind IN ('runbook_draft', 'doc_edit', 'memory', 'guidance_edit', 'postmortem'));
