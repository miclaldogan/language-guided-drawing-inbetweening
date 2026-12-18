#!/usr/bin/env bash
# Start the whole system with one command:  deploy/up.sh
#
# Creates deploy/.env with random passwords the first time (ignored by Git, readable only by
# you), builds the images and waits until the site answers. Extra arguments go to
# "docker compose up". Stop with:  docker compose --env-file deploy/.env down
set -euo pipefail
cd "$(dirname "$0")/.."
env=deploy/.env
[ -f "$env" ] || { cp deploy/.env.example "$env"; chmod 600 "$env"; }
for name in CUE_POSTGRES_PASSWORD CUE_MIGRATOR_PASSWORD CUE_API_PASSWORD CUE_WORKER_PASSWORD \
            CUE_MAINTENANCE_PASSWORD CUE_SECRET_KEY; do
  if ! grep -q "^$name=." "$env"; then
    sed -i "/^$name=/d" "$env"
    echo "$name=$(openssl rand -hex 24)" >> "$env"
  fi
done
docker compose --env-file "$env" up --build --detach --wait "$@"
echo "Cue is running at $(sed -n 's/^CUE_PUBLIC_URL=//p' "$env")"
