#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
ENV_FILE="${MSC_ENV_FILE:-$SCRIPT_DIR/.env}"

[[ -f "$ENV_FILE" ]] || { echo "Missing deployment env file: $ENV_FILE" >&2; exit 1; }

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

export MSC_DEPLOY_ROOT="${MSC_DEPLOY_ROOT:-$ROOT}"
export MSC_DEPLOY_COMPOSE_FILE="${MSC_DEPLOY_COMPOSE_FILE:-$SCRIPT_DIR/compose.yml}"
export MSC_DEPLOY_ENV_FILE="$ENV_FILE"
export MSC_DEPLOY_PROJECT="${MSC_DEPLOY_PROJECT:-${MSC_COMPOSE_PROJECT:-msc}}"
export MSC_UPDATE_STATE_DIR="${MSC_UPDATE_STATE_DIR:-${MSC_DATA_ROOT:-/mnt/user/appdata/msc}/update-state}"

exec bash "$ROOT/ops/auto-update/check-main.sh" --deploy-if-behind
