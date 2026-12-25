-- M06-07: 30-day retention of audit events via daily range partitions on time.
-- The audit_retention role owns audit_events and its day partitions, so only audit_retention
-- may detach or drop expired partitions. cinipal_app keeps INSERT and SELECT only.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'audit_retention') THEN
        CREATE ROLE audit_retention NOLOGIN;
    END IF;
END
$$;

GRANT audit_retention TO CURRENT_USER;
GRANT USAGE, CREATE ON SCHEMA public TO audit_retention;
GRANT REFERENCES ON orgs TO audit_retention;

CREATE OR REPLACE FUNCTION audit_events_ensure_partition(p_day date) RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    part_name text := format('audit_events_%s', to_char(p_day, 'YYYY_MM_DD'));
    start_ts timestamptz := (p_day::timestamp AT TIME ZONE 'UTC');
    end_ts timestamptz := ((p_day + 1)::timestamp AT TIME ZONE 'UTC');
BEGIN
    PERFORM pg_advisory_xact_lock(406070, (p_day - DATE '2000-01-01'));
    IF to_regclass(format('public.%I', part_name)) IS NOT NULL THEN
        RETURN part_name;
    END IF;
    EXECUTE format(
        'CREATE TABLE IF NOT EXISTS public.%I PARTITION OF public.audit_events FOR VALUES FROM (%L) TO (%L)',
        part_name, start_ts, end_ts
    );
    EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC, cinipal_app', part_name);
    EXECUTE format('DROP TRIGGER IF EXISTS audit_events_append_only ON public.%I', part_name);
    EXECUTE format(
        'CREATE TRIGGER audit_events_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON public.%I '
        'FOR EACH STATEMENT EXECUTE FUNCTION public.audit_events_refuse_change()',
        part_name
    );
    RETURN part_name;
END
$$;

ALTER FUNCTION audit_events_ensure_partition(date) OWNER TO audit_retention;
REVOKE ALL ON FUNCTION audit_events_ensure_partition(date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION audit_events_ensure_partition(date) TO cinipal_app, audit_retention;

DO $$
DECLARE
    v_relkind "char";
    v_day date;
BEGIN
    SELECT c.relkind
      INTO v_relkind
      FROM pg_class c
      JOIN pg_namespace n ON n.oid = c.relnamespace
     WHERE n.nspname = 'public' AND c.relname = 'audit_events';

    IF v_relkind = 'r' THEN
        DROP TRIGGER IF EXISTS audit_events_append_only ON public.audit_events;
        DROP INDEX IF EXISTS public.idx_audit_events_org_time;
        DROP INDEX IF EXISTS public.idx_audit_events_org_action;
        DROP INDEX IF EXISTS public.idx_audit_events_org_category_activity;
        ALTER TABLE public.audit_events RENAME TO audit_events_legacy_unpartitioned;

        CREATE TABLE public.audit_events (
            event_id uuid NOT NULL,
            org_id uuid NOT NULL REFERENCES public.orgs(id),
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
            payload jsonb NOT NULL DEFAULT '{}'::jsonb,
            PRIMARY KEY (event_id, time)
        ) PARTITION BY RANGE (time);

        CREATE INDEX idx_audit_events_org_time
            ON public.audit_events (org_id, time);
        CREATE INDEX idx_audit_events_org_action
            ON public.audit_events (org_id, action_id);
        CREATE INDEX idx_audit_events_org_category_activity
            ON public.audit_events (org_id, category, activity_type);

        ALTER TABLE public.audit_events OWNER TO audit_retention;

        FOR v_day IN
            SELECT DISTINCT (time AT TIME ZONE 'UTC')::date
              FROM public.audit_events_legacy_unpartitioned
             ORDER BY 1
        LOOP
            PERFORM public.audit_events_ensure_partition(v_day);
        END LOOP;

        INSERT INTO public.audit_events (
            event_id, org_id, time, category, activity_type,
            actor_type, actor_id, actor_surface,
            action_id, tool, integration_key, permission,
            source_kind, source_id, team_id, task_id, credential_used, outcome,
            incident_id, payload
        )
        SELECT
            event_id, org_id, time, category, activity_type,
            actor_type, actor_id, actor_surface,
            action_id, tool, integration_key, permission,
            source_kind, source_id, team_id, task_id, credential_used, outcome,
            incident_id, payload
          FROM public.audit_events_legacy_unpartitioned;

        DROP TABLE public.audit_events_legacy_unpartitioned;
    ELSE
        ALTER TABLE public.audit_events OWNER TO audit_retention;
    END IF;
END
$$;

REVOKE ALL ON public.audit_events FROM PUBLIC, cinipal_app;
GRANT INSERT, SELECT ON public.audit_events TO cinipal_app;

DROP TRIGGER IF EXISTS audit_events_append_only ON public.audit_events;
CREATE TRIGGER audit_events_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON public.audit_events
    FOR EACH STATEMENT EXECUTE FUNCTION public.audit_events_refuse_change();

-- M01-05: also in 0105_action_history.sql, which runs before this file on a new database.
ALTER TABLE public.audit_events
    ADD COLUMN IF NOT EXISTS investigation_id uuid,
    ADD COLUMN IF NOT EXISTS proposal_id text GENERATED ALWAYS AS (action_id) STORED,
    ADD COLUMN IF NOT EXISTS dedupe_key uuid GENERATED ALWAYS AS (event_id) STORED;
