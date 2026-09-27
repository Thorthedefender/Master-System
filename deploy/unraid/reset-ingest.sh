#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$HERE/../.." && pwd)"
DATA_ROOT="${MSC_DATA_ROOT:-/mnt/user/appdata/msc}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
APPLY=false
CONFIRM=""

usage() {
  cat <<'EOF'
Usage:
  bash reset-ingest.sh
  bash reset-ingest.sh --apply --confirm RESET-INGEST

Default mode is dry-run and does not stop services or change data.

Apply mode:
  1. stops master-system and msc-ingest-node;
  2. runs the backup-first ingest reset;
  3. restarts msc-ingest-node and master-system.

The watched drop is not deleted. Identity, Memory, Medical, Connector and other
authoritative MSC stores are outside the reset scope.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply)
      APPLY=true
      shift
      ;;
    --confirm)
      CONFIRM="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

RESET_SCRIPT="$REPO_ROOT/ops/ingest/reset_ingest_state.py"

if [[ "$APPLY" != "true" ]]; then
  exec "$PYTHON_BIN" "$RESET_SCRIPT" --data-root "$DATA_ROOT"
fi

if [[ "$CONFIRM" != "RESET-INGEST" ]]; then
  echo "Refusing destructive reset: --confirm RESET-INGEST is required." >&2
  exit 2
fi

cd "$HERE"

restart_services() {
  docker compose -f compose.yml up -d msc-ingest-node master-system >/dev/null || true
}
trap restart_services EXIT

echo "Stopping ingest writers..."
docker compose -f compose.yml stop master-system msc-ingest-node

echo "Applying backup-first ingest reset..."
"$PYTHON_BIN" "$RESET_SCRIPT" \
  --data-root "$DATA_ROOT" \
  --apply \
  --confirm "$CONFIRM"

echo "Starting clean ingest/runtime services..."
docker compose -f compose.yml up -d msc-ingest-node master-system
trap - EXIT

echo "Reset complete. Run ingest preflight before re-ingesting the acceptance corpus."
