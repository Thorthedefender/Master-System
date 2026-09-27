#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

echo "NOTE: ingest-reset.sh is a compatibility alias; canonical command is reset-ingest.sh." >&2
exec "$SCRIPT_DIR/reset-ingest.sh" "$@"
