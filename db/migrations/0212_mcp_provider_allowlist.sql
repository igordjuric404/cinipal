-- M02-12: hosts of the provider-hosted MCP servers each org trusts (REQ-MCP-027).

CREATE TABLE IF NOT EXISTS mcp_provider_allowlist (
    org_id uuid NOT NULL REFERENCES orgs(id),
    host text NOT NULL,
    added_by uuid NOT NULL,
    added_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, host)
);
