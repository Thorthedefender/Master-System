#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TARGET_SHA="${GITHUB_SHA:-}"
VALIDATE_ONLY=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target-sha) TARGET_SHA="${2:-}"; shift 2 ;;
    --validate-only) VALIDATE_ONLY=true; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

need(){ command -v "$1" >/dev/null 2>&1 || { echo "Required command not found: $1" >&2; exit 1; }; }
need git

if $VALIDATE_ONLY; then
  echo "Linux auto-update deploy script syntax/preflight loaded successfully."
  echo "Runtime deployment is intentionally skipped in validate-only mode."
  exit 0
fi

need docker
docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required." >&2; exit 1; }

ROOT="${MSC_DEPLOY_ROOT:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
STATE_ROOT="${MSC_UPDATE_STATE_DIR:-${MSC_DATA_ROOT:-/mnt/user/appdata/msc}/update-state}"
COMPOSE_FILE="${MSC_DEPLOY_COMPOSE_FILE:-$ROOT/deploy/unraid/compose.yml}"
ENV_FILE="${MSC_DEPLOY_ENV_FILE:-$ROOT/deploy/unraid/.env}"
PROJECT="${MSC_DEPLOY_PROJECT:-msc}"
mkdir -p "$STATE_ROOT"

[[ -d "$ROOT/.git" ]] || { echo "Deployment root is not a Git checkout: $ROOT" >&2; exit 1; }
[[ -f "$COMPOSE_FILE" ]] || { echo "Compose file does not exist: $COMPOSE_FILE" >&2; exit 1; }
[[ -f "$ENV_FILE" ]] || { echo "Deployment env file does not exist: $ENV_FILE" >&2; exit 1; }

compose=(docker compose --env-file "$ENV_FILE" -p "$PROJECT" -f "$COMPOSE_FILE")

write_state(){
  local sha="$1" compose_file="$2" status="$3"
  cat >"$STATE_ROOT/deploy-state.json" <<EOF
{
  "deployed_sha": "$sha",
  "deployed_at_utc": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "compose_file": "$compose_file",
  "health_url": "container://master-system/api/health",
  "auto_update_channel": "deploy-approved",
  "host_adapter": "linux-unraid",
  "status": "$status"
}
EOF
}

health_ok(){
  local attempts="${1:-45}"
  for _ in $(seq 1 "$attempts"); do
    if "${compose[@]}" exec -T master-system python -c \
      "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3).read()" \
      >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  return 1
}

cd "$ROOT"
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Auto-update refused: deployment checkout has uncommitted changes." >&2
  exit 1
fi

PREVIOUS_SHA="$(git rev-parse HEAD)"
git fetch --prune origin main deploy-approved
REMOTE_MAIN_SHA="$(git rev-parse origin/main)"
APPROVED_SHA="$(git rev-parse origin/deploy-approved)"
TARGET="${TARGET_SHA:-$APPROVED_SHA}"

[[ "$TARGET" == "$APPROVED_SHA" ]] || { echo "Refusing deploy: target $TARGET is not current CI-approved commit $APPROVED_SHA." >&2; exit 1; }
git merge-base --is-ancestor "$TARGET" origin/main || { echo "Refusing deploy: approved commit is not contained in origin/main." >&2; exit 1; }

REMOTE_RUNNING=false
if [[ -n "$("${compose[@]}" --profile remote ps -q msc-remote-access 2>/dev/null || true)" ]]; then
  REMOTE_RUNNING=true
fi

deploy_stack(){
  if $REMOTE_RUNNING; then
    "${compose[@]}" --profile remote up -d --build
  else
    "${compose[@]}" up -d --build
  fi
}

git checkout main
git reset --hard "$TARGET"
[[ "$(git rev-parse HEAD)" == "$TARGET" ]] || { echo "Deployment checkout does not match approved target." >&2; exit 1; }

"${compose[@]}" config >/dev/null

echo "Deploying CI-approved MSC commit $TARGET"
echo "origin/main: $REMOTE_MAIN_SHA"
echo "Compose: $COMPOSE_FILE"

if deploy_stack && health_ok 45; then
  write_state "$TARGET" "$COMPOSE_FILE" "CURRENT"
  echo "MSC Linux auto-update complete: $TARGET"
  exit 0
fi

DEPLOY_ERROR="deployment or health check failed"
echo "Deployment failed; rolling back to $PREVIOUS_SHA" >&2
git reset --hard "$PREVIOUS_SHA"
"${compose[@]}" config >/dev/null

if deploy_stack && health_ok 45; then
  write_state "$PREVIOUS_SHA" "$COMPOSE_FILE" "ROLLED_BACK"
  echo "Deployment failed; previous version restored successfully: $PREVIOUS_SHA" >&2
  exit 1
fi

write_state "$PREVIOUS_SHA" "$COMPOSE_FILE" "ROLLBACK_UNHEALTHY"
echo "CRITICAL: $DEPLOY_ERROR and rollback did not restore health." >&2
exit 2
