#!/bin/sh
# docker-entrypoint-initdb.d hook: creates the restricted role with the password from the environment.
set -eu
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -v app_password="$APP_DB_PASSWORD" -f /scripts/create_app_role.sql
