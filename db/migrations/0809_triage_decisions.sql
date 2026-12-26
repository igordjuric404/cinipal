ALTER TABLE investigations
    ADD COLUMN triage_outcome text CHECK (triage_outcome IN ('silence','group','route','deeper')),
    ADD COLUMN triage_reason text;

CREATE TABLE criteria_revisions (
    id uuid PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    text text NOT NULL CHECK (char_length(text) <= 40000),
    author_id text NOT NULL,
    created_at timestamptz NOT NULL,
    restored_from_id uuid REFERENCES criteria_revisions(id)
);
CREATE INDEX criteria_revisions_org_date ON criteria_revisions (org_id, created_at DESC, id DESC);

CREATE TABLE criteria_current (
    org_id uuid PRIMARY KEY REFERENCES orgs(id),
    revision_id uuid NOT NULL REFERENCES criteria_revisions(id)
);

CREATE TABLE escalation_decisions (
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    decided_at timestamptz NOT NULL,
    reason text NOT NULL,
    evidence_refs jsonb NOT NULL,
    fired_at timestamptz,
    seconds_to_decision integer,
    decided_by text NOT NULL,
    PRIMARY KEY (org_id, investigation_id)
);

CREATE TABLE decisions (
    org_id uuid NOT NULL REFERENCES orgs(id),
    id uuid PRIMARY KEY,
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    alert_id text NOT NULL,
    page_id text NOT NULL,
    decision text NOT NULL CHECK (decision IN ('closed','escalated','would_close','would_escalate','none')),
    reason text NOT NULL,
    evidence_ids jsonb NOT NULL,
    criteria_revision_id uuid REFERENCES criteria_revisions(id),
    approval_request_id uuid UNIQUE,
    dispatch_claimed_at timestamptz,
    observed_state text,
    observed_at timestamptz,
    fired_at timestamptz NOT NULL,
    decided_at timestamptz NOT NULL,
    time_to_decision_s integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (org_id, alert_id)
);
CREATE INDEX decisions_org_investigation ON decisions (org_id, investigation_id, decided_at DESC);
