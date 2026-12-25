-- M06-01: append-only audit events.
-- Writers run as cinipal_app (INSERT and SELECT only). The trigger also refuses changes from the
-- table owner and superusers, because the connector's login role owns the schema.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cinipal_app') THEN
        CREATE ROLE cinipal_app NOLOGIN;
    END IF;
END
$$;

GRANT cinipal_app TO CURRENT_USER;

CREATE TABLE IF NOT EXISTS audit_events (
    event_id uuid PRIMARY KEY,
    org_id uuid NOT NULL REFERENCES orgs(id),
    time timestamptz NOT NULL,
    category text NOT NULL CHECK (category <> ''),
    activity_type text NOT NULL CHECK (activity_type <> ''),
    actor_type text NOT NULL CHECK (actor_type IN ('user', 'agent', 'system')),
    actor_id text,
    actor_surface text CHECK (actor_surface IN ('slack', 'web', 'api')),
    action_id text,
    tool text,
    integration_key text,
    permission text,
    source_kind text CHECK (source_kind IN ('chat', 'issue', 'alert')),
    source_id text,
    team_id text,
    task_id text,
    credential_used text,
    outcome text CHECK (outcome IN ('applied', 'no_op', 'not_applied', 'partially_applied', 'unknown')),
    incident_id text NOT NULL DEFAULT '',
    payload jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_audit_events_org_time
    ON audit_events (org_id, time);

CREATE INDEX IF NOT EXISTS idx_audit_events_org_action
    ON audit_events (org_id, action_id);

CREATE INDEX IF NOT EXISTS idx_audit_events_org_category_activity
    ON audit_events (org_id, category, activity_type);

-- One row per imported legacy file, so rows pruned by retention are not imported again.
CREATE TABLE IF NOT EXISTS audit_imports (
    org_id uuid NOT NULL REFERENCES orgs(id),
    source text NOT NULL,
    imported_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (org_id, source)
);

REVOKE ALL ON audit_events FROM PUBLIC, cinipal_app;
GRANT INSERT, SELECT ON audit_events TO cinipal_app;

CREATE OR REPLACE FUNCTION audit_events_refuse_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_events is append-only: % refused', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END
$$;

DROP TRIGGER IF EXISTS audit_events_append_only ON audit_events;
CREATE TRIGGER audit_events_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_events
    FOR EACH STATEMENT EXECUTE FUNCTION audit_events_refuse_change();
