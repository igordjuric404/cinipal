-- M02-01: Org-scoped tool registry and permission model.
-- connection_id is a uuid now; the foreign key to connections is added by M02-03
-- once that table exists.

CREATE TABLE IF NOT EXISTS tools (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    connection_id uuid NOT NULL,
    name text NOT NULL,
    kind text NOT NULL,
    permission text NOT NULL,
    classified_by text NOT NULL DEFAULT 'default',
    classified_at timestamptz NOT NULL DEFAULT now(),
    input_schema_sha256 text,
    CONSTRAINT tools_kind_check CHECK (kind IN ('read', 'write')),
    CONSTRAINT tools_permission_check CHECK (permission IN ('blocked', 'needs_approval', 'always_allow')),
    CONSTRAINT tools_classified_by_check CHECK (classified_by IN ('plugin', 'admin', 'mcp_hint', 'default')),
    CONSTRAINT tools_org_connection_name_unique UNIQUE (org_id, connection_id, name)
);

CREATE INDEX IF NOT EXISTS idx_tools_org_connection
    ON tools (org_id, connection_id, name);

CREATE INDEX IF NOT EXISTS idx_tools_org_permission
    ON tools (org_id, permission);
