#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

DATA_ROOT="${MSC_DATA_ROOT:-/mnt/user/appdata/msc}"
APPLY=false
CONFIRM=""
BACKUP_PAYLOAD=false
KEEP_RECEIPTS=false

usage() {
  cat <<'EOF'
Usage:
  ./ingest-reset.sh
  ./ingest-reset.sh --apply --confirm RESET-INGEST [--backup-payload] [--keep-receipt-sandbox]

Default behavior is preview-only.

The apply path:
  1. stops master-system, msc-ingest-node, and msc-receipt-sandbox;
  2. snapshots ingest/Learning/receipt SQLite state;
  3. wipes ingest-owned database/staging/archive/temp state;
  4. removes only Learning sources whose source_kind is ingest_artifact;
  5. clears the non-authoritative receipt sandbox unless explicitly preserved;
  6. restarts the stopped services and verifies health.

The watched drop source directory is never deleted.
EOF
}

while (($#)); do
  case "$1" in
    --apply)
      APPLY=true
      shift
      ;;
    --confirm)
      CONFIRM="${2:-}"
      shift 2
      ;;
    --backup-payload)
      BACKUP_PAYLOAD=true
      shift
      ;;
    --keep-receipt-sandbox)
      KEEP_RECEIPTS=true
      shift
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

if [[ "$APPLY" == "true" && "$CONFIRM" != "RESET-INGEST" ]]; then
  echo "Refusing destructive reset. Use: --apply --confirm RESET-INGEST" >&2
  exit 2
fi

run_maintenance() {
  local args=(python /app/ops/maintenance/msc_ingest_reset.py --data-root /msc-data)
  if [[ "$APPLY" == "true" ]]; then
    args+=(--apply --confirm RESET-INGEST)
  fi
  if [[ "$BACKUP_PAYLOAD" == "true" ]]; then
    args+=(--backup-payload)
  fi
  if [[ "$KEEP_RECEIPTS" == "true" ]]; then
    args+=(--keep-receipt-sandbox)
  fi

  docker compose run --rm --no-deps     -v "$DATA_ROOT:/msc-data"     master-system "${args[@]}"
}

if [[ "$APPLY" != "true" ]]; then
  echo "MSC ingest reset preview · data root: $DATA_ROOT"
  run_maintenance
  exit 0
fi

echo "MSC ingest CLEAN RESET requested."
echo "Data root: $DATA_ROOT"
echo "Watched drop will be preserved."
echo "A database/inventory backup will be written under:"
echo "  $DATA_ROOT/round-backups/"
if [[ "$BACKUP_PAYLOAD" != "true" ]]; then
  echo "Payload bytes will NOT be duplicated into the backup (use --backup-payload if desired)."
fi

stopped=false
cleanup() {
  if [[ "$stopped" == "true" ]]; then
    echo "Restarting MSC services after reset attempt..."
    docker compose up -d master-system msc-ingest-node msc-receipt-sandbox
  fi
}
trap cleanup EXIT

docker compose stop master-system msc-ingest-node msc-receipt-sandbox
stopped=true

run_maintenance

echo "Reset completed. Starting services..."
docker compose up -d master-system msc-ingest-node msc-receipt-sandbox
stopped=false

echo "Waiting for compose health checks..."
for _ in $(seq 1 60); do
  ingest_status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "${MSC_COMPOSE_PROJECT:-msc}-msc-ingest-node-1" 2>/dev/null || true)"
  master_status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "${MSC_COMPOSE_PROJECT:-msc}-master-system-1" 2>/dev/null || true)"
  sandbox_status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "${MSC_COMPOSE_PROJECT:-msc}-msc-receipt-sandbox-1" 2>/dev/null || true)"
  if [[ "$ingest_status" == "healthy" && "$master_status" == "healthy" && "$sandbox_status" == "healthy" ]]; then
    echo "MSC ingest reset complete · ingest/master/sandbox healthy."
    exit 0
  fi
  sleep 2
done

echo "Reset data operation completed, but health did not converge within the verification window." >&2
docker compose ps >&2 || true
exit 1
