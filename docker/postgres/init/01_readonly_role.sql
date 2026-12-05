-- Dedicated least-privilege role for the LLM SQL tools.
-- Table-level SELECT grants are applied by the backend after create_all(),
-- because the entrypoint scripts run before the application tables exist.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'llm_readonly') THEN
    CREATE ROLE llm_readonly LOGIN PASSWORD 'llm_readonly_pw';
  END IF;
END
$$;

ALTER ROLE llm_readonly SET default_transaction_read_only = on;
REVOKE ALL ON SCHEMA public FROM llm_readonly;
GRANT USAGE ON SCHEMA public TO llm_readonly;
