#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
COMPOSE_FILE="$SCRIPT_DIR/compose.yml"
ENV_FILE="${MSC_ENV_FILE:-$SCRIPT_DIR/.env}"
APPLY=false
CONFIRM=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apply) APPLY=true; shift ;;
    --confirm) CONFIRM="${2:-}"; shift 2 ;;
    --help|-h)
      cat <<'EOF'
Usage:
  ./reset-ingest.sh
  ./reset-ingest.sh --apply --confirm RESET-INGEST

Without --apply, prints a read-only reset plan.

Apply mode:
  1. Runs the normal full MSC backup first.
  2. Stops Master, Connector, Ingest, and receipt sandbox.
  3. Quarantines ingest-owned runtime state.
  4. Purges only ingest_artifact-derived Learning Fabric rows.
  5. Recreates empty runtime directories with expected ownership.
  6. Restarts the core stack.

The ingest drop directory and unrelated authoritative MSC databases are preserved.
EOF
      exit 0
      ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

[[ -f "$ENV_FILE" ]] || { echo "Missing $ENV_FILE" >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 is required" >&2; exit 1; }

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

MSC_DATA_ROOT="${MSC_DATA_ROOT:-/mnt/user/appdata/msc}"
MSC_BACKUP_ROOT="${MSC_BACKUP_ROOT:-/mnt/user/backups/msc}"
RESET_QUARANTINE_ROOT="${MSC_INGEST_RESET_QUARANTINE_ROOT:-$MSC_DATA_ROOT/reset-quarantine/ingest}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
HELPER="$ROOT/ops/maintenance/reset_ingest_state.py"

[[ -f "$HELPER" ]] || { echo "Missing reset helper: $HELPER" >&2; exit 1; }

if ! $APPLY; then
  exec python3 "$HELPER" \
    --data-root "$MSC_DATA_ROOT" \
    --quarantine-root "$RESET_QUARANTINE_ROOT" \
    --stamp "$STAMP"
fi

if [[ "$CONFIRM" != "RESET-INGEST" ]]; then
  echo "Refusing destructive reset." >&2
  echo "Re-run with: ./reset-ingest.sh --apply --confirm RESET-INGEST" >&2
  exit 2
fi

command -v docker >/dev/null 2>&1 || { echo "docker is required for apply mode" >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required" >&2; exit 1; }

PROJECT="${MSC_COMPOSE_PROJECT:-msc}"
compose=(docker compose --env-file "$ENV_FILE" -p "$PROJECT" -f "$COMPOSE_FILE")

echo "== MSC ingest reset: pre-reset full backup =="
MSC_ENV_FILE="$ENV_FILE" "$SCRIPT_DIR/backup.sh"

echo
echo "== Stopping ingest-dependent core services =="
"${compose[@]}" stop msc-secure-connector master-system msc-ingest-node msc-receipt-sandbox

restart_core() {
  echo
  echo "== Restarting MSC core services =="
  "${compose[@]}" up -d msc-ingest-node msc-receipt-sandbox master-system msc-secure-connector >/dev/null 2>&1 || true
}
trap restart_core EXIT

echo
echo "== Applying scoped ingest reset =="
python3 "$HELPER" \
  --data-root "$MSC_DATA_ROOT" \
  --quarantine-root "$RESET_QUARANTINE_ROOT" \
  --stamp "$STAMP" \
  --apply \
  --confirm RESET-INGEST

# Runtime containers use fixed non-root UIDs.
chown -R 10001:10001 "$MSC_DATA_ROOT/ingest/data" "$MSC_DATA_ROOT/ingest/staging"
chown -R 10002:10002 "$MSC_DATA_ROOT/receipt-sandbox"

restart_core
trap - EXIT

echo
echo "== Post-reset readiness =="
"$SCRIPT_DIR/readiness.sh"

echo
echo "Ingest reset complete."
echo "Quarantine: $RESET_QUARANTINE_ROOT/$STAMP"
echo "Drop source files were not modified."
