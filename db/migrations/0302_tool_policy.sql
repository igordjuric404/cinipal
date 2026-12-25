-- M03-02: Policy table for org-level and task-level tool and action permissions.
-- Canonical permission values (used everywhere in code and SQL):
--   "Blocked" / "never run"        = blocked
--   "Needs approval" / "Ask first" = needs_approval
--   "Always allow" / "run"         = always_allow
--
-- `tool_id` is text so both registered tool UUIDs and FIX_ACTIONS keys share one table
-- (one row per fix action). `worker_id` is reserved for M15 Worker-scoped rules (REQ-DEP-202).

CREATE TABLE IF NOT EXISTS tool_policy (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id uuid NOT NULL REFERENCES orgs(id),
    tool_id text NOT NULL,
    scope text NOT NULL,
    scope_id text,
    permission text NOT NULL,
    worker_id text,
    set_by text,
    set_at timestamptz NOT NULL DEFAULT now(),
    reason text NOT NULL DEFAULT '',
    CONSTRAINT tool_policy_scope_check CHECK (scope IN ('org', 'task')),
    CONSTRAINT tool_policy_scope_id_check CHECK (
        (scope = 'org' AND scope_id IS NULL)
        OR (scope = 'task' AND scope_id IS NOT NULL AND length(trim(scope_id)) > 0)
    ),
    CONSTRAINT tool_policy_permission_check CHECK (
        permission IN ('blocked', 'needs_approval', 'always_allow')
    ),
    CONSTRAINT tool_policy_unique UNIQUE NULLS NOT DISTINCT (org_id, tool_id, scope, scope_id)
);

CREATE INDEX IF NOT EXISTS idx_tool_policy_org_tool
    ON tool_policy (org_id, tool_id);

CREATE INDEX IF NOT EXISTS idx_tool_policy_org_scope
    ON tool_policy (org_id, scope, scope_id);

CREATE INDEX IF NOT EXISTS idx_tool_policy_org_worker
    ON tool_policy (org_id, worker_id)
    WHERE worker_id IS NOT NULL;

ALTER TABLE proposals
    ADD COLUMN IF NOT EXISTS frozen_permission text;

DO $$
BEGIN
    ALTER TABLE proposals
        ADD CONSTRAINT proposals_frozen_permission_check CHECK (
            frozen_permission IS NULL
            OR frozen_permission IN ('blocked', 'needs_approval', 'always_allow')
        );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;
