#!/bin/bash
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

mkdir -p data logs

PID_FILE="logs/server.pid"
LOG_FILE="logs/server.log"
FINGERPRINT_FILE="logs/server.fingerprint"
OPEN_CMD="${OPEN_CMD:-open}"

PORT="$(python3 - <<'PY'
import json
from pathlib import Path

cfg = json.loads(Path("config.json").read_text(encoding="utf-8"))
print(int(cfg.get("port", 8787)))
PY
)"

HOST="${HOST:-127.0.0.1}"
URL="http://${HOST}:${PORT}/funding-dashboard"

current_fingerprint() {
  python3 - <<'PY'
import hashlib
from pathlib import Path

roots = [Path("src"), Path("dashboard")]
files = [Path("config.json"), Path("启动.command")]
for root in roots:
    if root.exists():
        files.extend(p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts)

h = hashlib.sha256()
for path in sorted(files):
    h.update(str(path).encode("utf-8"))
    h.update(b"\0")
    h.update(path.read_bytes())
    h.update(b"\0")
print(h.hexdigest())
PY
}

CURRENT_FINGERPRINT="$(current_fingerprint)"

open_browser() {
  "$OPEN_CMD" "$URL"
}

server_ready() {
  python3 - "$HOST" "$PORT" <<'PY'
import json
import sys
import urllib.request

host, port = sys.argv[1], sys.argv[2]
try:
    url = f"http://{host}:{port}/api/catalog"
    with urllib.request.urlopen(url, timeout=1) as response:
        payload = json.loads(response.read().decode("utf-8"))
    catalog_ok = bool(payload.get("ok")) and "asset-relation" in payload.get("pages", [])
    page_url = f"http://{host}:{port}/asset-relation"
    with urllib.request.urlopen(page_url, timeout=1) as response:
        page_ok = response.status == 200
    ok = catalog_ok and page_ok
except Exception:
    ok = False
sys.exit(0 if ok else 1)
PY
}

is_running_pid() {
  local pid="$1"
  [ -n "${pid:-}" ] && ps -p "$pid" >/dev/null 2>&1
}

is_project_server_pid() {
  local pid="$1"
  local args

  if ! is_running_pid "$pid"; then
    return 1
  fi

  args="$(ps -ww -p "$pid" -o args= 2>/dev/null || true)"
  [[ "$args" == *"-m src.server"* ]]
}

find_listener_pid() {
  lsof -nP -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null | head -n 1
}

save_pid() {
  local pid="$1"
  printf '%s\n' "$pid" >"$PID_FILE"
  printf '%s\n' "$CURRENT_FINGERPRINT" >"$FINGERPRINT_FILE"
}

cleanup_stale_pid() {
  rm -f "$PID_FILE" "$FINGERPRINT_FILE"
}

fingerprint_matches() {
  [ -f "$FINGERPRINT_FILE" ] && [ "$(cat "$FINGERPRINT_FILE" 2>/dev/null || true)" = "$CURRENT_FINGERPRINT" ]
}

stop_project_server() {
  local pid="$1"
  if ! is_project_server_pid "$pid"; then
    return 0
  fi
  kill "$pid" 2>/dev/null || true
  for _ in 1 2 3 4 5; do
    if ! is_running_pid "$pid"; then
      return 0
    fi
    sleep 1
  done
}

if [ -f "$PID_FILE" ]; then
  OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  if is_project_server_pid "${OLD_PID:-}"; then
    if fingerprint_matches && server_ready; then
      open_browser
      exit 0
    fi
    stop_project_server "$OLD_PID"
  fi
  cleanup_stale_pid
fi

LISTENER_PID="$(find_listener_pid || true)"
if is_project_server_pid "${LISTENER_PID:-}"; then
  if fingerprint_matches && server_ready; then
    save_pid "$LISTENER_PID"
    open_browser
    exit 0
  fi
  stop_project_server "$LISTENER_PID"
  cleanup_stale_pid
  LISTENER_PID="$(find_listener_pid || true)"
fi

if [ -n "${LISTENER_PID:-}" ]; then
  echo "启动失败：端口 ${PORT} 已被其他程序占用，请先释放端口。"
  exit 1
fi

NEW_PID="$(python3 - "$LOG_FILE" <<'PY'
import os
import subprocess
import sys

log_path = sys.argv[1]
devnull = open(os.devnull, "rb")
log_file = open(log_path, "ab", buffering=0)
proc = subprocess.Popen(
    [sys.executable, "-B", "-m", "src.server"],
    cwd=os.getcwd(),
    stdin=devnull,
    stdout=log_file,
    stderr=subprocess.STDOUT,
    start_new_session=True,
    close_fds=True,
)
print(proc.pid)
PY
)"
save_pid "$NEW_PID"

for _ in 1 2 3 4 5 6 7 8 9 10; do
  sleep 1
  LISTENER_PID="$(find_listener_pid || true)"
  if is_project_server_pid "${LISTENER_PID:-}" && server_ready; then
    save_pid "$LISTENER_PID"
    open_browser
    exit 0
  fi
  if ! is_running_pid "$NEW_PID"; then
    break
  fi
done

cleanup_stale_pid

echo "启动失败，请查看 logs/server.log"
exit 1
