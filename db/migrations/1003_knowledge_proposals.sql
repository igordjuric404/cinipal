-- M10-03: knowledge proposal lifecycle with review, diff, stale and publish states.
-- Every knowledge change (runbook draft, doc edit, memory, guidance edit) moves through
-- proposed -> approved -> publishing -> published (or rejected / stale), and no row can
-- reach publishing or published without an explicit human approval (decided_by + decided_at).

ALTER TABLE knowledge_documents
    DROP CONSTRAINT IF EXISTS knowledge_documents_status_check;

ALTER TABLE knowledge_documents
    ADD CONSTRAINT knowledge_documents_status_check
    CHECK (status IN ('active', 'publishing', 'published'));

CREATE TABLE IF NOT EXISTS knowledge_proposals (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    document_id uuid REFERENCES knowledge_documents(id) ON DELETE SET NULL,
    legacy_draft_id text,
    kind text NOT NULL CHECK (kind IN ('runbook_draft', 'doc_edit', 'memory', 'guidance_edit')),
    source text NOT NULL CHECK (source IN ('investigation', 'chat', 'integration')),
    investigation_id uuid REFERENCES investigations(id) ON DELETE SET NULL,
    slack_channel_id text,
    slack_ts text,
    target_path text NOT NULL,
    title text,
    base_sha256 char(64),
    body text NOT NULL,
    diff text,
    state text NOT NULL DEFAULT 'proposed'
        CHECK (state IN ('proposed', 'approved', 'rejected', 'publishing', 'published', 'stale')),
    decided_by text,
    decided_at timestamptz,
    published_at timestamptz,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT knowledge_proposals_approval_required
        CHECK (
            state NOT IN ('approved', 'publishing', 'published')
            OR (decided_by IS NOT NULL AND length(btrim(decided_by)) > 0 AND decided_at IS NOT NULL)
        ),
    CONSTRAINT knowledge_proposals_published_at_required
        CHECK (state <> 'published' OR published_at IS NOT NULL),
    CONSTRAINT knowledge_proposals_base_sha256_hex
        CHECK (base_sha256 IS NULL OR base_sha256 ~ '^[0-9a-f]{64}$')
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_knowledge_proposals_org_legacy_draft
    ON knowledge_proposals (org_id, legacy_draft_id)
    WHERE legacy_draft_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_knowledge_proposals_org_state
    ON knowledge_proposals (org_id, state, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_knowledge_proposals_org_kind_state
    ON knowledge_proposals (org_id, kind, state);

CREATE INDEX IF NOT EXISTS idx_knowledge_proposals_org_target_path
    ON knowledge_proposals (org_id, target_path);

CREATE INDEX IF NOT EXISTS idx_knowledge_proposals_org_investigation
    ON knowledge_proposals (org_id, investigation_id);

CREATE OR REPLACE FUNCTION enforce_knowledge_proposal_transition()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.state IN ('publishing', 'published') THEN
            RAISE EXCEPTION 'knowledge_proposals cannot be inserted directly in state % without approval', NEW.state
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.state = OLD.state THEN
        RETURN NEW;
    END IF;

    IF OLD.state = 'proposed' AND NEW.state IN ('approved', 'rejected', 'stale') THEN
        RETURN NEW;
    ELSIF OLD.state = 'approved' AND NEW.state IN ('publishing', 'stale') THEN
        IF NEW.decided_by IS NULL OR length(btrim(NEW.decided_by)) = 0 OR NEW.decided_at IS NULL THEN
            RAISE EXCEPTION 'knowledge_proposals requires decided_by and decided_at to publish'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    ELSIF OLD.state = 'publishing' AND NEW.state IN ('published', 'approved', 'stale') THEN
        IF NEW.state = 'published' AND (NEW.decided_by IS NULL OR length(btrim(NEW.decided_by)) = 0 OR NEW.decided_at IS NULL OR NEW.published_at IS NULL) THEN
            RAISE EXCEPTION 'knowledge_proposals requires approval and published_at to reach published'
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NEW;
    END IF;

    RAISE EXCEPTION 'invalid knowledge_proposals state transition: % -> %', OLD.state, NEW.state
        USING ERRCODE = 'check_violation';
END;
$$;

DROP TRIGGER IF EXISTS trg_knowledge_proposals_transition ON knowledge_proposals;
CREATE TRIGGER trg_knowledge_proposals_transition
    BEFORE INSERT OR UPDATE ON knowledge_proposals
    FOR EACH ROW
    EXECUTE FUNCTION enforce_knowledge_proposal_transition();
