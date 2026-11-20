#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERIFY_DIR="$SCRIPT_DIR/verify"
SANDBOX_IMAGE="${SANDBOX_IMAGE:-splitarr-dev-splitarr-sandbox:latest}"
RUN_ID="$(date +%s)-$$"
OFF_NAME="splitarr-verify-off-$RUN_ID"
ON_NAME="splitarr-verify-on-$RUN_ID"
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/splitarr-verify.XXXXXX")"
MEDIA_DIR="$WORK_DIR/media"
DATA_OFF="$WORK_DIR/data-off"
DATA_ON="$WORK_DIR/data-on"
OUTPUT_OFF="$WORK_DIR/output-off"
OUTPUT_ON="$WORK_DIR/output-on"

cleanup() {
  local code=$?
  if [ "$code" -ne 0 ]; then
    echo "verify-sandbox: FAILED (exit $code)" >&2
    docker logs "$OFF_NAME" >&2 2>&1 || true
    docker logs "$ON_NAME" >&2 2>&1 || true
  fi
  docker rm -f "$OFF_NAME" "$ON_NAME" >/dev/null 2>&1 || true
  rm -rf "$WORK_DIR"
  exit "$code"
}
trap cleanup EXIT

check_port_free() {
  python3 - "$1" <<'PY'
import socket
import sys

port = int(sys.argv[1])
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
    sock.bind(("127.0.0.1", port))
PY
}

wait_health() {
  local port="$1"
  local name="$2"
  for _ in $(seq 1 30); do
    if curl -fsS "http://127.0.0.1:${port}/api/health" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
  done
  echo "verify-sandbox: health check failed for $name" >&2
  return 1
}

set_setting() {
  local port="$1"
  local key="$2"
  local value="$3"
  curl -fsS -X PUT "http://127.0.0.1:${port}/api/v1/settings/${key}" \
    -H 'Content-Type: application/json' \
    -d "{\"value\": ${value}}" >/dev/null
  curl -fsS "http://127.0.0.1:${port}/api/v1/settings/${key}" |
    python3 -c 'import json, sys; d = json.load(sys.stdin); k = sys.argv[1]; v = json.loads(sys.argv[2]); assert d == {k: {"value": v}}, d' \
      "$key" "$value"
}

start_scan() {
  curl -fsS -X POST "http://127.0.0.1:$1/api/v1/queue/scan" |
    python3 -c 'import json, sys; print(json.load(sys.stdin)["scan_id"])'
}

wait_scan() {
  local port="$1"
  local scan_id="$2"
  local state
  for _ in $(seq 1 30); do
    state="$(curl -fsS "http://127.0.0.1:${port}/api/v1/queue/scans/${scan_id}" |
      python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["status"], d.get("error_message") or "")')"
    case "$state" in
      completed*) return 0 ;;
    esac
    sleep 1
  done
  echo "verify-sandbox: scan $scan_id on port $port did not complete: $state" >&2
  return 1
}

db_scan_count() {
  docker exec "$1" python3 -c 'import sqlite3; c = sqlite3.connect("/app/data/splitarr.db"); print(c.execute("select count(*) from scan_tasks").fetchone()[0])'
}

make_video() {
  local name="$1"
  local seconds="$2"
  docker run --rm --user 1000:1000 \
    -v "$MEDIA_DIR:/media" -w /media "$SANDBOX_IMAGE" \
    sh -c "ffmpeg -hide_banner -loglevel error -f lavfi -i testsrc=size=64x36:rate=5 -t $seconds -c:v mpeg4 -q:v 10 -y '$name'"
}

echo "verify-sandbox: image=$SANDBOX_IMAGE ports=8011/8012"
check_port_free 8011 || { echo "verify-sandbox: port 8011 busy" >&2; exit 1; }
check_port_free 8012 || { echo "verify-sandbox: port 8012 busy" >&2; exit 1; }

mkdir -p "$MEDIA_DIR" "$DATA_OFF" "$DATA_ON" "$OUTPUT_OFF" "$OUTPUT_ON"
chmod 777 "$WORK_DIR" "$MEDIA_DIR" "$DATA_OFF" "$DATA_ON" "$OUTPUT_OFF" "$OUTPUT_ON"
make_video "Show.S01E01E02.mkv" 60
make_video "Show.S02E01.mkv" 10

docker run -d --name "$OFF_NAME" --user 1000:1000 -p 8011:8000 \
  -v "$MEDIA_DIR:/media:ro" -v "$DATA_OFF:/app/data" -v "$OUTPUT_OFF:/output" \
  -e DATA_DIR=/app/data -e OUTPUT_DIR=/output -e SPLITARR_ENABLE_WATCHDOG=0 \
  "$SANDBOX_IMAGE" >/dev/null
docker run -d --name "$ON_NAME" --user 1000:1000 -p 8012:8000 \
  -v "$MEDIA_DIR:/media:ro" -v "$DATA_ON:/app/data" -v "$OUTPUT_ON:/output" \
  -e DATA_DIR=/app/data -e OUTPUT_DIR=/output -e SPLITARR_ENABLE_WATCHDOG=1 \
  "$SANDBOX_IMAGE" >/dev/null
wait_health 8011 "$OFF_NAME"
wait_health 8012 "$ON_NAME"

for name in "$OFF_NAME" "$ON_NAME"; do
  for script in guard_matrix session_ownership observer_check check_scan_db check_watchdog_scan; do
    docker cp "$VERIFY_DIR/$script.py" "$name:/tmp/$script.py" >/dev/null
  done
done

for port in 8011 8012; do
  set_setting "$port" probe_on_scan true
  set_setting "$port" auto_split false
  curl -fsS -X POST "http://127.0.0.1:${port}/api/v1/folders" \
    -H 'Content-Type: application/json' -d '{"path":"/media"}' >/dev/null
  wait_scan "$port" "$(start_scan "$port")"
done

for name in "$OFF_NAME" "$ON_NAME"; do
  docker exec "$name" python3 /tmp/check_scan_db.py
done
docker exec "$OFF_NAME" python3 /tmp/guard_matrix.py
docker exec "$OFF_NAME" python3 /tmp/session_ownership.py
docker exec "$ON_NAME" python3 /tmp/observer_check.py

off_before="$(db_scan_count "$OFF_NAME")"
on_before="$(db_scan_count "$ON_NAME")"
make_video "Show.S03E01.mkv" 5
sleep 8
off_after="$(db_scan_count "$OFF_NAME")"
on_after="$(db_scan_count "$ON_NAME")"
[ "$off_after" -eq "$off_before" ] || {
  echo "verify-sandbox: gate-off scanned without watchdog: $off_before -> $off_after" >&2
  exit 1
}
[ "$on_after" -gt "$on_before" ] || {
  echo "verify-sandbox: gate-on ignored new video: $on_before -> $on_after" >&2
  exit 1
}
docker exec "$ON_NAME" python3 /tmp/check_watchdog_scan.py

echo "verify-sandbox: OK"
