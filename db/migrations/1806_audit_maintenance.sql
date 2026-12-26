CREATE FUNCTION public.audit_events_prune(cutoff timestamptz) RETURNS SETOF text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    partition_name text;
BEGIN
    IF cutoff IS NULL OR cutoff > statement_timestamp() - interval '720 hours' THEN
        RAISE EXCEPTION 'Audit retention must keep at least 30 days' USING ERRCODE = '22023';
    END IF;
    PERFORM pg_advisory_xact_lock(40607);
    FOR partition_name IN
        SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid
        WHERE i.inhparent = 'public.audit_events'::regclass AND c.relnamespace = 'public'::regnamespace
        ORDER BY c.relname
    LOOP
        IF partition_name !~ '^audit_events_[0-9]{4}_[0-9]{2}_[0-9]{2}$' THEN
            CONTINUE;
        END IF;
        IF ((replace(substring(partition_name FROM 14), '_', '-')::date + 1)::timestamp AT TIME ZONE 'UTC') <= cutoff THEN
            EXECUTE format('ALTER TABLE public.audit_events DETACH PARTITION public.%I', partition_name);
            EXECUTE format('DROP TABLE public.%I', partition_name);
            RETURN NEXT partition_name;
        END IF;
    END LOOP;
END
$$;

ALTER FUNCTION public.audit_events_prune(timestamptz) OWNER TO audit_retention;
REVOKE ALL ON FUNCTION public.audit_events_prune(timestamptz) FROM PUBLIC;
