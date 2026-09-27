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

The reset helper runs with the Master container's Python. Host Python is not
required; Tower only needs Docker + Docker Compose.

Apply mode:
  1. Runs the normal full MSC backup first.
  2. Stops Master, Connector, Ingest, and receipt sandbox.
  3. Runs the scoped reset helper in a one-shot Master container.
  4. Quarantines ingest-owned runtime state.
  5. Purges only ingest-derived Learning/Memory/Identity/System state.
  6. Recreates empty runtime directories with expected ownership.
  7. Restarts the core stack and runs readiness.

The ingest drop directory and unrelated authoritative MSC databases are preserved.
EOF
      exit 0
      ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

[[ -f "$ENV_FILE" ]] || { echo "Missing $ENV_FILE" >&2; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "docker is required" >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required" >&2; exit 1; }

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
[[ -d "$MSC_DATA_ROOT" ]] || { echo "MSC data root does not exist: $MSC_DATA_ROOT" >&2; exit 1; }

PROJECT="${MSC_COMPOSE_PROJECT:-msc}"
compose=(docker compose --env-file "$ENV_FILE" -p "$PROJECT" -f "$COMPOSE_FILE")
RESET_DATA_MODE="ro"
$APPLY && RESET_DATA_MODE="rw"

container_quarantine=""
extra_reset_mount=()
case "$RESET_QUARANTINE_ROOT" in
  "$MSC_DATA_ROOT")
    container_quarantine="/msc-data"
    ;;
  "$MSC_DATA_ROOT"/*)
    relative_quarantine="${RESET_QUARANTINE_ROOT#"$MSC_DATA_ROOT"/}"
    container_quarantine="/msc-data/$relative_quarantine"
    ;;
  *)
    if [[ ! -d "$RESET_QUARANTINE_ROOT" ]]; then
      if $APPLY; then
        mkdir -p "$RESET_QUARANTINE_ROOT"
      else
        echo "Custom quarantine root must already exist for dry-run: $RESET_QUARANTINE_ROOT" >&2
        echo "Default quarantine under MSC_DATA_ROOT does not require this." >&2
        exit 1
      fi
    fi
    container_quarantine="/msc-reset-quarantine"
    extra_reset_mount=(-v "$RESET_QUARANTINE_ROOT:/msc-reset-quarantine:$RESET_DATA_MODE")
    ;;
esac

run_reset_helper() {
  local args=(
    run --rm --no-deps
    -e PYTHONPATH=/msc-code
    -v "$ROOT:/msc-code:ro"
    -v "$MSC_DATA_ROOT:/msc-data:$RESET_DATA_MODE"
    -v "$MSC_DATA_ROOT/master:/data:$RESET_DATA_MODE"
  )
  if [[ ${#extra_reset_mount[@]} -gt 0 ]]; then
    args+=("${extra_reset_mount[@]}")
  fi
  args+=(
    master-system
    python /msc-code/ops/maintenance/reset_ingest_state.py
    --data-root /msc-data
    --quarantine-root "$container_quarantine"
    --stamp "$STAMP"
  )
  "${compose[@]}" "${args[@]}" "$@"
}

if ! $APPLY; then
  exec 3>&1
  run_reset_helper >&3
  exit $?
fi

if [[ "$CONFIRM" != "RESET-INGEST" ]]; then
  echo "Refusing destructive reset." >&2
  echo "Re-run with: ./reset-ingest.sh --apply --confirm RESET-INGEST" >&2
  exit 2
fi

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
run_reset_helper --apply --confirm RESET-INGEST

# Runtime containers use fixed non-root UIDs.
chown -R 10001:10001 "$MSC_DATA_ROOT/ingest/data"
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
