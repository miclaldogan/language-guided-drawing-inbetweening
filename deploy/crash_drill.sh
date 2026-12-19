#!/usr/bin/env bash
# Crash drill on a running deployment (NFR-03):  deploy/crash_drill.sh
#
# 1. kills the worker in the middle of a job: other jobs go on after the restart, and the lost
#    one is closed with a message and its credits returned (its ten-minute silence is shortened
#    by hand so that the drill does not have to wait);
# 2. restarts the database under the running system: the API answers 503, then recovers.
# Changes only made-up accounts, but do not run it on a system people are using.
set -euo pipefail
cd "$(dirname "$0")/.."
url="$(sed -n 's/^CUE_PUBLIC_URL=//p' deploy/.env)"
dc() { docker compose --env-file deploy/.env "$@"; }
sql() { dc exec -T db psql -U postgres -d cue -qtAc "$1"; }
jar="$(mktemp)"; pic="$(mktemp --suffix=.png)"; trap 'rm -f "$jar" "$pic"' EXIT
api() { curl -sk -b "$jar" -c "$jar" -H "Content-Type: application/json" "$@"; }
field() { python3 -c "import json,sys; print(json.load(sys.stdin)['$1'])"; }
fail() { echo "FAIL: $1"; exit 1; }

python3 - "$pic" <<'PY'
import struct, sys, zlib
w, h = 512, 320
raw = b"".join(b"\0" + bytes(0 if 200 < x < 220 and 60 < y < 280 else 255 for x in range(w)) for y in range(h))
chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
open(sys.argv[1], "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
                              + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
PY
email="drill-$RANDOM$RANDOM@example.test"
api -o /dev/null -d "{\"email\":\"$email\",\"password\":\"$(openssl rand -hex 12)\",\"accept_terms\":true}" "$url/api/auth/register"
upload() { curl -sk -b "$jar" -F "kind=$1" -F "file=@$pic" "$url/api/assets" | field id; }
submit() {
  api -H "Idempotency-Key: $(cat /proc/sys/kernel/random/uuid)" \
    -d "{\"start_asset_id\":\"$(upload start_drawing)\",\"end_asset_id\":\"$(upload end_drawing)\"}" "$url/api/jobs" | field job_id
}
state() { api "$url/api/jobs/$1" | field status; }

echo "1. worker killed in the middle of a job"
dc stop worker >/dev/null 2>&1
lost="$(submit)"
# The state a worker leaves behind when it dies right after claiming the job.
sql "UPDATE animation_job SET status='running', started_at=clock_timestamp(), heartbeat_at=clock_timestamp(),
     locked_by='killed-worker', model_version_id=(SELECT id FROM model_version WHERE is_active) WHERE id='$lost'"
next="$(submit)"
dc start worker >/dev/null 2>&1
for _ in $(seq 60); do [ "$(state "$next")" = done ] && break; sleep 0.5; done
[ "$(state "$next")" = done ] || fail "the next job did not finish"
[ "$(state "$lost")" = running ] || fail "a fresh job was closed too early"
sql "UPDATE animation_job SET started_at=started_at - interval '11 minutes', created_at=created_at - interval '12 minutes',
     heartbeat_at=heartbeat_at - interval '11 minutes' WHERE id='$lost'"
dc exec -T maintenance python -m cue_api.maintenance once >/dev/null 2>&1
api "$url/api/jobs/$lost" | python3 -c "
import json, sys; j = json.load(sys.stdin); print('   lost job:', j['status'], '-', j['error_message']); sys.exit(j['status'] != 'failed')" || fail "the lost job was not closed"
balance="$(api "$url/api/billing" | field balance)"
[ "$balance" = 10 ] || fail "credits after one lost and one finished job: $balance, expected 10"
echo "   next job done, credits of the lost job returned"

echo "2. database restarted under load"
dc stop -t 5 db >/dev/null 2>&1
code="$(api -o /dev/null -w '%{http_code}' "$url/api/jobs")"
[ "$code" = 503 ] || fail "without a database the API answered $code"
dc start db >/dev/null 2>&1
started=$SECONDS
until [ "$(api -o /dev/null -w '%{http_code}' "$url/api/jobs")" = 200 ]; do
  [ $((SECONDS - started)) -lt 60 ] || fail "the API did not recover"; sleep 0.5
done
echo "   answered 503 while away, recovered $((SECONDS - started)) s after the start"
[ "$(state "$next")" = done ] || fail "a finished job changed"
after="$(submit)"  # the worker lost its connection too and must have come back by itself
for _ in $(seq 120); do [ "$(state "$after")" = done ] && break; sleep 0.5; done
[ "$(state "$after")" = done ] || fail "the worker did not come back"
echo "   a new job was generated after the restart"
again="$(api "$url/api/health" | field status)"
[ "$again" = ok ] || fail "health says $again"
echo "All drills passed."
