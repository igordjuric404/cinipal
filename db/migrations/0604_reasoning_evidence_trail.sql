ALTER TABLE evidence
    ADD COLUMN turn_id text,
    ADD COLUMN action_id text,
    ADD COLUMN result_bytes integer NOT NULL DEFAULT 0;

CREATE INDEX idx_evidence_org_turn ON evidence (org_id, turn_id) WHERE turn_id IS NOT NULL;

CREATE TABLE evidence_replay_payloads (
    evidence_id uuid PRIMARY KEY REFERENCES evidence(id) ON DELETE CASCADE,
    org_id uuid NOT NULL REFERENCES orgs(id),
    body text NOT NULL DEFAULT '',
    body_ciphertext bytea
);

INSERT INTO evidence_replay_payloads (evidence_id, org_id, body, body_ciphertext)
SELECT id, org_id, result_redacted, result_redacted_ciphertext FROM evidence
WHERE result_redacted <> '' OR result_redacted_ciphertext IS NOT NULL;

UPDATE evidence SET result_redacted = '', result_redacted_ciphertext = NULL
WHERE result_redacted <> '' OR result_redacted_ciphertext IS NOT NULL;

UPDATE evidence SET result = result - 'text' WHERE tool <> '' AND result ? 'text';

CREATE TABLE investigation_trail (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    trail_id uuid NOT NULL,
    org_id uuid NOT NULL REFERENCES orgs(id),
    turn_id text NOT NULL,
    incident_id text NOT NULL,
    investigation_id uuid REFERENCES investigations(id) ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('hypothesis', 'evidence', 'ruled_out', 'diagnosis')),
    status text NOT NULL DEFAULT '',
    reason text NOT NULL DEFAULT '',
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    position integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX idx_investigation_trail_org_incident ON investigation_trail (org_id, incident_id, created_at);
CREATE INDEX idx_investigation_trail_org_trail ON investigation_trail (org_id, trail_id);
