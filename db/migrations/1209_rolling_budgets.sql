CREATE TABLE investigation_budget_charges (
    org_id uuid NOT NULL REFERENCES orgs(id),
    class text NOT NULL CHECK (class IN ('triage', 'deep')),
    charged_at timestamptz NOT NULL
);
CREATE INDEX investigation_budget_charges_window ON investigation_budget_charges (org_id, class, charged_at);

CREATE TABLE spend_limits (
    org_id uuid PRIMARY KEY REFERENCES orgs(id),
    spend_cap_run numeric CHECK (spend_cap_run >= 0),
    spend_cap_org numeric CHECK (spend_cap_org >= 0)
);

CREATE TABLE spend_reviews (
    org_id uuid NOT NULL REFERENCES orgs(id),
    investigation_id uuid NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
    state text NOT NULL CHECK (state IN ('pending', 'approved', 'rejected')),
    spend_usd numeric NOT NULL,
    decided_by text,
    PRIMARY KEY (org_id, investigation_id)
);
