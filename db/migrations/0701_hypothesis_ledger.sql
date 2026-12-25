-- M07-01: Hypothesis ledger (candidates, status, ruled-out evidence, and timestamped status history).
-- Every table carries org_id uuid NOT NULL and is indexed on (org_id, ...).

DO $$
BEGIN
    CREATE TYPE candidate_component AS ENUM (
        'price-cache',
        'price-import',
        'supplier-sync',
        'database',
        'feature-flags',
        'order-queue',
        'payment-webhook',
        'orders-api'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    CREATE TYPE hypothesis_status AS ENUM (
        'open',
        'confirmed',
        'ruled_out',
        'traced_downstream'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    CREATE TYPE hypothesis_evidence_role AS ENUM (
        'supports',
        'eliminates'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

CREATE TABLE IF NOT EXISTS hypotheses (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    candidate_component candidate_component NOT NULL,
    statement text NOT NULL,
    status hypothesis_status NOT NULL DEFAULT 'open',
    status_reason text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_hypotheses_org_investigation
    ON hypotheses (org_id, investigation_id, created_at);

CREATE INDEX IF NOT EXISTS idx_hypotheses_org_status
    ON hypotheses (org_id, investigation_id, status);

CREATE TABLE IF NOT EXISTS hypothesis_evidence (
    org_id uuid NOT NULL REFERENCES orgs(id),
    hypothesis_id uuid NOT NULL REFERENCES hypotheses(id) ON DELETE CASCADE,
    evidence_id uuid NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,
    role hypothesis_evidence_role NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (hypothesis_id, evidence_id, role)
);

CREATE INDEX IF NOT EXISTS idx_hypothesis_evidence_org_hypothesis
    ON hypothesis_evidence (org_id, hypothesis_id);

CREATE INDEX IF NOT EXISTS idx_hypothesis_evidence_org_evidence
    ON hypothesis_evidence (org_id, evidence_id);

CREATE TABLE IF NOT EXISTS hypothesis_status_history (
    id bigserial PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    hypothesis_id uuid NOT NULL REFERENCES hypotheses(id) ON DELETE CASCADE,
    from_status hypothesis_status,
    to_status hypothesis_status NOT NULL,
    reason text NOT NULL DEFAULT '',
    changed_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_hypothesis_status_history_org_hypothesis
    ON hypothesis_status_history (org_id, hypothesis_id, changed_at, id);
