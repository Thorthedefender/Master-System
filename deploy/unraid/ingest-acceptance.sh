#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

DATA_ROOT="${MSC_DATA_ROOT:-/mnt/user/appdata/msc}"
PROJECT="Learning Thor"
EXTRA_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project)
      PROJECT="${2:-}"
      shift 2
      ;;
    --require-external|--require-receipts|--no-learning|--no-receipts|--allow-auto-stage)
      EXTRA_ARGS+=("$1")
      shift
      ;;
    --help|-h)
      cat <<'EOF'
Usage:
  ./ingest-acceptance.sh
  ./ingest-acceptance.sh "Learning Thor"
  ./ingest-acceptance.sh --project "Learning Thor" [--require-external] [--require-receipts]
  ./ingest-acceptance.sh --project "Generic Import" --allow-auto-stage

Native Evidence + Learning + provenance Memory + drained ingest workflow are the
primary acceptance gate. Strict all-approved behavior is the default.
--allow-auto-stage accepts deterministic AUTO_STAGE artifacts only after their
workflow is verified complete. External adapters are optional unless explicitly required.
EOF
      exit 0
      ;;
    --*)
      echo "Unknown argument: $1" >&2
      exit 2
      ;;
    *)
      PROJECT="$1"
      shift
      ;;
  esac
done

docker compose run --rm --no-deps \
  -v "$DATA_ROOT:/msc-data:ro" \
  master-system \
  python /app/ops/maintenance/msc_ingest_acceptance.py \
    --data-root /msc-data \
    --project "$PROJECT" \
    "${EXTRA_ARGS[@]}"
