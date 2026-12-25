-- M12-01: Action audit record fields on audit_events.
-- Adds requester_id, approver_id, policy_applied, origin, alert_id, and generated actor,
-- and extends outcome to include 'failed' (connection refused before sending; REQ-WF-095).
-- No tool payloads, results, or secrets are stored here (M06 / D11).

ALTER TABLE public.audit_events
    ADD COLUMN IF NOT EXISTS requester_id text,
    ADD COLUMN IF NOT EXISTS approver_id text,
    ADD COLUMN IF NOT EXISTS policy_applied text,
    ADD COLUMN IF NOT EXISTS origin text,
    ADD COLUMN IF NOT EXISTS alert_id text,
    ADD COLUMN IF NOT EXISTS actor text GENERATED ALWAYS AS (COALESCE(actor_id, actor_type)) STORED;

DO $$
BEGIN
    ALTER TABLE public.audit_events
        ADD CONSTRAINT audit_events_origin_check
        CHECK (origin IN ('slack', 'web', 'api', 'mcp'));
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
DECLARE
    v_conname text;
BEGIN
    FOR v_conname IN
        SELECT con.conname
          FROM pg_constraint con
          JOIN pg_class rel ON rel.oid = con.conrelid
          JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
         WHERE nsp.nspname = 'public'
           AND rel.relname = 'audit_events'
           AND con.contype = 'c'
           AND pg_get_constraintdef(con.oid) LIKE '%outcome%'
    LOOP
        EXECUTE format('ALTER TABLE public.audit_events DROP CONSTRAINT IF EXISTS %I', v_conname);
    END LOOP;

    ALTER TABLE public.audit_events
        ADD CONSTRAINT audit_events_outcome_check
        CHECK (outcome IN ('applied', 'no_op', 'not_applied', 'partially_applied', 'unknown', 'failed'));
END $$;
