-- The dashboard account reads the mart zone and nothing else.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bi_reader') THEN CREATE ROLE bi_reader LOGIN; END IF;
END $$;
ALTER ROLE bi_reader SET default_transaction_read_only = on;
ALTER ROLE bi_reader SET statement_timeout = '15s';
REVOKE ALL ON SCHEMA raw, core, public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA raw, core FROM bi_reader;
GRANT USAGE ON SCHEMA mart TO bi_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA mart TO bi_reader;
