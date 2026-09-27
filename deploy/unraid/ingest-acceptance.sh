#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

DATA_ROOT="${MSC_DATA_ROOT:-/mnt/user/appdata/msc}"
PROJECT="${1:-Learning Thor}"

docker compose run --rm --no-deps   -v "$DATA_ROOT:/msc-data:ro"   master-system   python /app/ops/maintenance/msc_ingest_acceptance.py     --data-root /msc-data     --project "$PROJECT"
