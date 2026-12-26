-- M11-11: external MCP servers. Credential values stay in secrets.ciphertext; this row holds a reference.

CREATE TABLE IF NOT EXISTS mcp_servers (
    org_id uuid NOT NULL REFERENCES orgs(id),
    id uuid PRIMARY KEY,
    url text NOT NULL,
    auth_type text NOT NULL DEFAULT 'token'
        CHECK (auth_type IN ('token', 'oauth', 'oidc', 'custom', 'none')),
    tool_call_timeout_ms integer NOT NULL DEFAULT 30000
        CHECK (tool_call_timeout_ms BETWEEN 1 AND 300000),
    health text NOT NULL DEFAULT 'unhealthy'
        CHECK (health IN ('healthy', 'unhealthy')),
    last_tools_list_at timestamptz,
    last_error text,
    credential_ref text
);

CREATE INDEX IF NOT EXISTS idx_mcp_servers_org_health
    ON mcp_servers (org_id, health);
