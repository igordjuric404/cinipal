-- M02-08: Task overrides for registered tools.
ALTER TABLE tools ADD CONSTRAINT tools_org_id_id_unique UNIQUE (org_id, id);

CREATE TABLE tool_overrides (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    tool_id uuid NOT NULL,
    scope text NOT NULL DEFAULT 'task' CHECK (scope = 'task'),
    scope_id text NOT NULL CHECK (length(trim(scope_id)) > 0),
    permission text NOT NULL CHECK (permission IN ('blocked', 'needs_approval', 'always_allow')),
    set_by uuid NOT NULL,
    set_by_role text NOT NULL CHECK (set_by_role IN ('admin', 'member')),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (org_id, tool_id) REFERENCES tools (org_id, id) ON DELETE CASCADE,
    UNIQUE (tool_id, scope, scope_id)
);
