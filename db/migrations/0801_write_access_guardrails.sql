ALTER TABLE orgs ADD COLUMN write_access boolean NOT NULL DEFAULT false;

ALTER TABLE alert_connections ADD COLUMN write_enabled boolean NOT NULL DEFAULT false;

CREATE TABLE action_allowlist (
    org_id uuid NOT NULL REFERENCES orgs(id),
    action text NOT NULL,
    allowed boolean NOT NULL DEFAULT false,
    PRIMARY KEY (org_id, action)
);

CREATE TABLE action_guardrails (
    org_id uuid NOT NULL REFERENCES orgs(id),
    action text NOT NULL,
    blocked boolean NOT NULL DEFAULT false,
    PRIMARY KEY (org_id, action)
);
