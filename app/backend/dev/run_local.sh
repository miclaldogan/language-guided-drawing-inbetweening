#!/usr/bin/env bash
# The whole system on this computer: PostgreSQL (Docker), API, worker and the web studio.
#
#   app/backend/dev/run_local.sh          # http://localhost:5173, stop with Ctrl+C
#
# Passwords are generated once into app/backend/.env (ignored by Git). The database lives in the
# Docker volume cue-local-db and survives restarts. Not a deployment.
set -euo pipefail
cd "$(dirname "$0")/.."
root="$(cd ../.. && pwd)"
python="$root/.venv/bin/python"
image="postgres:18@sha256:edb0c08dc33befd0262ab3b5cf1c4f3f8cfd8b09e88c05b45adee29d6761ddb6"

touch .env && chmod 600 .env
for name in CUE_POSTGRES_PASSWORD CUE_MIGRATOR_PASSWORD CUE_API_PASSWORD CUE_WORKER_PASSWORD CUE_MAINTENANCE_PASSWORD CUE_SECRET_KEY; do
  grep -q "^$name=." .env || { sed -i "/^$name=/d" .env; echo "$name=$(openssl rand -hex 24)" >> .env; }
done
set -a; . ./.env; set +a

if ! docker start cue-local-db >/dev/null 2>&1; then
  docker run -d --name cue-local-db -p 127.0.0.1:54329:5432 --shm-size 128m \
    -e POSTGRES_DB=cue -e POSTGRES_PASSWORD="$CUE_POSTGRES_PASSWORD" \
    -e CUE_MIGRATOR_PASSWORD -e CUE_API_PASSWORD -e CUE_WORKER_PASSWORD \
    -v cue-local-db:/var/lib/postgresql \
    -v "$PWD/dev/01_roles.sh:/docker-entrypoint-initdb.d/01_roles.sh:ro" "$image" >/dev/null
fi
host="127.0.0.1:54329/cue"
export CUE_MIGRATION_DATABASE_URL="postgresql://cue_migrator:$CUE_MIGRATOR_PASSWORD@$host"
export CUE_DATABASE_URL="postgresql://cue_api_login:$CUE_API_PASSWORD@$host"
export CUE_WORKER_DATABASE_URL="postgresql://cue_worker_login:$CUE_WORKER_PASSWORD@$host"
export CUE_MAINTENANCE_DATABASE_URL="postgresql://cue_maintenance_login:$CUE_MAINTENANCE_PASSWORD@$host"
export CUE_COOKIE_SECURE=false CUE_MEDIA_ROOT="$PWD/media" CUE_MAIL_OUTBOX="$PWD/outbox"
for _ in $(seq 60); do
  "$python" -c "import os,psycopg; psycopg.connect(os.environ['CUE_MIGRATION_DATABASE_URL'],connect_timeout=2)" 2>/dev/null && break
  sleep 0.5
done
# The maintenance login came later than the first databases, so it is made here when missing.
docker exec -i cue-local-db psql -q -U postgres -d cue -v ON_ERROR_STOP=1 -v pw="$CUE_MAINTENANCE_PASSWORD" <<'SQL'
SELECT 'CREATE ROLE cue_maintenance_login LOGIN IN ROLE cue_maintenance'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cue_maintenance_login') \gexec
ALTER ROLE cue_maintenance_login PASSWORD :'pw';
GRANT CONNECT ON DATABASE cue TO cue_maintenance_login;
GRANT USAGE ON SCHEMA public TO cue_maintenance_login;
SQL
"$python" -m cue_api.migrate up
"$python" -m cue_api.worker register

trap 'kill $(jobs -p) 2>/dev/null || true' EXIT
"$python" -m uvicorn --factory cue_api.main:create_app --host 127.0.0.1 --port 8000 --no-access-log &  # access lines would hold OAuth codes
"$python" -m cue_api.worker run &
"$python" -m cue_api.maintenance run &
(cd "$root/app/frontend" && npm run dev -- --host localhost --port 5173 --strictPort) &
wait -n
