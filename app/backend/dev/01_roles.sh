#!/usr/bin/env bash
# Local development only: creates the group roles and the login accounts the stack uses.
# Runs once, as superuser, when the database volume is first initialised. Order matters: the
# group roles must exist before the migrations run (finding F-08).
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v mig_pw="$CUE_MIGRATOR_PASSWORD" -v api_pw="$CUE_API_PASSWORD" -v wrk_pw="$CUE_WORKER_PASSWORD" -v dbname="$POSTGRES_DB" <<'SQL'
CREATE ROLE cue_api         NOLOGIN;
CREATE ROLE cue_worker      NOLOGIN;
CREATE ROLE cue_maintenance NOLOGIN;
CREATE ROLE cue_migrator  LOGIN PASSWORD :'mig_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE cue_api_login LOGIN PASSWORD :'api_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
    IN ROLE cue_api;
CREATE ROLE cue_worker_login LOGIN PASSWORD :'wrk_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS
    IN ROLE cue_worker;
ALTER DATABASE :"dbname" OWNER TO cue_migrator;
REVOKE ALL ON DATABASE :"dbname" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"dbname" TO cue_migrator, cue_api_login, cue_worker_login;
SQL
