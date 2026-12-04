-- Run as the Neon database owner after migrations. Use psql with ON_ERROR_STOP=1.
BEGIN;

DO $$
BEGIN
    IF current_database() <> 'skillion_db' THEN
        RAISE EXCEPTION 'Connect to skillion_db before granting runtime access.';
    END IF;
    IF pg_has_role('skillion_app', 'neon_superuser', 'MEMBER') OR EXISTS (
        SELECT 1 FROM pg_roles WHERE rolname = 'skillion_app'
          AND (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
    ) OR EXISTS (
        SELECT 1 FROM pg_database
        WHERE datname = current_database() AND datdba = 'skillion_app'::regrole
    ) THEN
        RAISE EXCEPTION 'skillion_app must be a restricted login and cannot own the database.';
    END IF;
END
$$;

REVOKE CONNECT, CREATE, TEMPORARY ON DATABASE skillion_db FROM PUBLIC;
REVOKE CREATE, TEMPORARY ON DATABASE skillion_db FROM skillion_app;
GRANT CONNECT ON DATABASE skillion_db TO skillion_app;

REVOKE CREATE ON SCHEMA public FROM PUBLIC, skillion_app;
GRANT USAGE ON SCHEMA public TO skillion_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO skillion_app;
REVOKE INSERT, UPDATE, DELETE ON public.alembic_version FROM skillion_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO skillion_app;

COMMIT;
