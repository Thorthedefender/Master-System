#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
COMPOSE_FILE="$SCRIPT_DIR/compose.yml"
ENV_FILE="${MSC_ENV_FILE:-$SCRIPT_DIR/.env}"

usage() {
  cat <<'EOF'
Usage:
  ./learning-thor-corpus-preflight.sh /path/to/MSC_Learning_Thor_Full_Ingest_2026-09-23.zip

Runs the Learning Thor source-inventory-lock validation, migration lifecycle
regression, and private golden-corpus parser/routing regression in a one-shot
Master container. The ZIP, repository, and Master runtime state are mounted
read-only. The historical ZIP remains a migration source but is not treated as
the current Learning Thor completeness boundary. No MSC runtime database is
reset or mutated and no GitHub Actions workflow is invoked.
EOF
}

if [[ $# -ne 1 ]]; then
  usage >&2
  exit 2
fi

ZIP_PATH="$1"
[[ -f "$ZIP_PATH" ]] || { echo "Learning Thor corpus not found: $ZIP_PATH" >&2; exit 1; }
ZIP_PATH="$(cd -- "$(dirname -- "$ZIP_PATH")" && pwd -P)/$(basename -- "$ZIP_PATH")"
[[ -f "$ENV_FILE" ]] || { echo "Missing $ENV_FILE" >&2; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "docker is required" >&2; exit 1; }
docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required" >&2; exit 1; }

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

MSC_DATA_ROOT="${MSC_DATA_ROOT:-/mnt/user/appdata/msc}"
[[ -d "$MSC_DATA_ROOT/master" ]] || { echo "Master state root does not exist: $MSC_DATA_ROOT/master" >&2; exit 1; }
PROJECT="${MSC_COMPOSE_PROJECT:-msc}"
compose=(docker compose --env-file "$ENV_FILE" -p "$PROJECT" -f "$COMPOSE_FILE")
preflight_args=(
  run --rm --no-deps
  -e PYTHONPATH=/msc-code
  -e MSC_LT_REGRESSION_ZIP=/private-corpus/learning-thor.zip
  -v "$ROOT:/msc-code:ro"
  -v "$MSC_DATA_ROOT/master:/data:ro"
  -v "$ZIP_PATH:/private-corpus/learning-thor.zip:ro"
  master-system
  python -m unittest
  tests.test_learning_thor_source_inventory
  tests.test_learning_thor_migration
  tests.ingest.test_learning_thor_external_corpus
  -v
)

echo "== Learning Thor private corpus preflight =="
echo "Corpus: $ZIP_PATH"
echo "Mode:   read-only source lock + migration + parser/routing regression"
echo

"${compose[@]}" "${preflight_args[@]}"

echo
echo "Learning Thor corpus preflight passed."
echo "This does not replace the post-reset cross-store acceptance run."
