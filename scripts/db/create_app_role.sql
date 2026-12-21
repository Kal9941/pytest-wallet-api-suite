-- Creates the restricted application role (idempotent). Run as the database owner:
--   psql -v app_password=<secret> -f create_app_role.sql
-- Table privileges are granted by the Alembic migrations.
SELECT format('CREATE ROLE wallet_app LOGIN PASSWORD %L', :'app_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'wallet_app')\gexec
