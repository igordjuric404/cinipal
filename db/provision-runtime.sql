-- Run as the migration owner against the application database after migrating.
-- Pass the name of an existing non-owner login with psql -v runtime_role=cinipal_runtime.
-- Optionally pass -v maintenance_role=cinipal_audit_maintenance (a separate login).
\set ON_ERROR_STOP on
BEGIN;
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', current_database(), :'runtime_role') \gexec
SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'runtime_role') \gexec
SELECT format('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO %I', :'runtime_role') \gexec
SELECT format('GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO %I', :'runtime_role') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO %I', :'runtime_role') \gexec
SELECT format('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO %I', :'runtime_role') \gexec
SELECT format('REVOKE INSERT, UPDATE, DELETE ON TABLE schema_migrations FROM %I', :'runtime_role') \gexec
SELECT format('REVOKE UPDATE, DELETE ON TABLE public.audit_events FROM %I', :'runtime_role') \gexec
SELECT format('REVOKE ALL ON TABLE %s FROM %I', inhrelid::regclass, :'runtime_role')
  FROM pg_inherits WHERE inhparent = 'public.audit_events'::regclass \gexec
SELECT format('GRANT cinipal_app TO %I WITH INHERIT FALSE, SET TRUE', :'runtime_role') \gexec
\if :{?maintenance_role}
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', current_database(), :'maintenance_role') \gexec
SELECT format('GRANT USAGE ON SCHEMA public TO %I', :'maintenance_role') \gexec
SELECT format('GRANT EXECUTE ON FUNCTION public.audit_events_prune(timestamptz) TO %I', :'maintenance_role') \gexec
\endif
COMMIT;
