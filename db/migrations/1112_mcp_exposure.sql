CREATE TABLE mcp_tool_exposure (
    org_id uuid PRIMARY KEY REFERENCES orgs(id) ON DELETE CASCADE,
    servers jsonb NOT NULL DEFAULT '{}'::jsonb
);
