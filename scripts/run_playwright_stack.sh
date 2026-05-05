#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

RUN_ROOT="${MYROLL_E2E_RUN_ROOT:-$PROJECT_ROOT/artifacts/e2e/playwright-stack}"
DEV_BACKEND_PORT="${MYROLL_E2E_DEV_BACKEND_PORT:-18182}"
DEV_FRONTEND_PORT="${MYROLL_E2E_DEV_FRONTEND_PORT:-15175}"
DEMO_BACKEND_PORT="${MYROLL_E2E_DEMO_BACKEND_PORT:-18183}"
DEMO_FRONTEND_PORT="${MYROLL_E2E_DEMO_FRONTEND_PORT:-15176}"

BACKEND_PID=""
FRONTEND_PID=""

cleanup() {
  if [ -n "$FRONTEND_PID" ] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
    kill "$FRONTEND_PID" 2>/dev/null || true
    wait "$FRONTEND_PID" 2>/dev/null || true
  fi
  if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi
  BACKEND_PID=""
  FRONTEND_PID=""
}

wait_for_url() {
  local url="$1"
  local label="$2"
  local attempts=90
  local attempt=1
  while [ "$attempt" -le "$attempts" ]; do
    if curl -fsS "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
    attempt=$((attempt + 1))
  done
  echo "$label did not become ready at $url" >&2
  return 1
}

start_stack() {
  local phase="$1"
  local data_dir="$2"
  local backend_port="$3"
  local frontend_port="$4"
  local seed_mode="$5"
  local backend_url="http://127.0.0.1:$backend_port"
  local frontend_url="http://127.0.0.1:$frontend_port"
  local log_dir="$RUN_ROOT/$phase/logs"
  mkdir -p "$data_dir/assets" "$data_dir/backups" "$data_dir/exports" "$log_dir"

  MYROLL_DATA_DIR="$data_dir" \
  MYROLL_DB_PATH="$data_dir/myroll.e2e.sqlite3" \
  MYROLL_ASSET_DIR="$data_dir/assets" \
  MYROLL_BACKUP_DIR="$data_dir/backups" \
  MYROLL_EXPORT_DIR="$data_dir/exports" \
  MYROLL_SEED_MODE="$seed_mode" \
  MYROLL_HOST="127.0.0.1" \
  MYROLL_PORT="$backend_port" \
  MYROLL_ALLOWED_ORIGINS="$frontend_url,http://127.0.0.1:5173,http://localhost:5173" \
    "$PROJECT_ROOT/scripts/start_backend.sh" >"$log_dir/backend.log" 2>&1 &
  BACKEND_PID="$!"
  wait_for_url "$backend_url/health" "$phase backend"

  MYROLL_BACKEND_URL="$backend_url" \
  MYROLL_FRONTEND_PORT="$frontend_port" \
    npm --prefix "$PROJECT_ROOT/frontend" run dev -- --host 127.0.0.1 --port "$frontend_port" >"$log_dir/frontend.log" 2>&1 &
  FRONTEND_PID="$!"
  wait_for_url "$frontend_url" "$phase frontend"
}

run_playwright() {
  local backend_port="$1"
  local frontend_port="$2"
  shift 2
  PLAYWRIGHT_BASE_URL="http://127.0.0.1:$frontend_port" \
  MYROLL_E2E_API_BASE="http://127.0.0.1:$backend_port" \
  MYROLL_E2E_DATA_DIR="${MYROLL_E2E_DATA_DIR:-}" \
    npm --prefix "$PROJECT_ROOT/frontend" run test:e2e -- "$@"
}

case "$RUN_ROOT" in
  "$PROJECT_ROOT"/artifacts/*) ;;
  *)
    echo "Refusing to use run root outside artifacts/: $RUN_ROOT" >&2
    exit 2
    ;;
esac

trap cleanup EXIT INT TERM

rm -rf "$RUN_ROOT"
mkdir -p "$RUN_ROOT"

start_stack "dev" "$RUN_ROOT/dev/data" "$DEV_BACKEND_PORT" "$DEV_FRONTEND_PORT" "dev"
run_playwright "$DEV_BACKEND_PORT" "$DEV_FRONTEND_PORT" \
  gm.spec.ts product-qa.spec.ts scribe-proposals.spec.ts scribe-player-safe.spec.ts
cleanup

DEMO_DATA_DIR="$RUN_ROOT/demo/data"
MYROLL_DEMO_DATA_DIR="$DEMO_DATA_DIR" \
MYROLL_DB_PATH="$DEMO_DATA_DIR/myroll.e2e.sqlite3" \
MYROLL_ASSET_DIR="$DEMO_DATA_DIR/assets" \
MYROLL_BACKUP_DIR="$DEMO_DATA_DIR/backups" \
MYROLL_EXPORT_DIR="$DEMO_DATA_DIR/exports" \
MYROLL_DEMO_ALLOW_UNSAFE_RESET="1" \
  "$PROJECT_ROOT/scripts/reset_demo.sh"
start_stack "demo" "$DEMO_DATA_DIR" "$DEMO_BACKEND_PORT" "$DEMO_FRONTEND_PORT" "none"
MYROLL_E2E_DATA_DIR="$DEMO_DATA_DIR" run_playwright "$DEMO_BACKEND_PORT" "$DEMO_FRONTEND_PORT" demo.spec.ts
cleanup

echo "Playwright stack reports/logs: $RUN_ROOT"
