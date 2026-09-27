#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_IF_BEHIND=false
RETRY_FAILED_TARGET=false
VALIDATE_ONLY=false
APPROVED_REF="origin/deploy-approved"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --deploy-if-behind) DEPLOY_IF_BEHIND=true; shift ;;
    --retry-failed-target) RETRY_FAILED_TARGET=true; shift ;;
    --validate-only) VALIDATE_ONLY=true; shift ;;
    --approved-ref) APPROVED_REF="${2:-}"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

need(){ command -v "$1" >/dev/null 2>&1 || { echo "Required command not found: $1" >&2; exit 1; }; }
need git

ROOT="${MSC_DEPLOY_ROOT:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
git_root(){
  git -c safe.directory="$ROOT" -C "$ROOT" "$@"
}
configure_git_ssh(){
  local origin
  origin="$(git_root remote get-url origin 2>/dev/null || true)"
  if [[ "$origin" == git@* || "$origin" == ssh://* ]]; then
    local command="${MSC_UPDATE_GIT_SSH_COMMAND:-${GIT_SSH_COMMAND:-ssh}}"
    if [[ "$command" != *"UpdateHostKeys="* ]]; then
      command="$command -o UpdateHostKeys=no"
    fi
    export GIT_SSH_COMMAND="$command"
  fi
}
STATE_ROOT="${MSC_UPDATE_STATE_DIR:-${MSC_DATA_ROOT:-/mnt/user/appdata/msc}/update-state}"
FAILED_TARGET_FILE="$STATE_ROOT/failed-target.sha"

if $VALIDATE_ONLY; then
  echo "Linux pull-checker syntax/preflight loaded successfully."
  echo "State directory: $STATE_ROOT"
  echo "No directories, fetches, state files, or deployments are changed in validate-only mode."
  exit 0
fi

mkdir -p "$STATE_ROOT"

UPDATE_LOCK_FILE="${MSC_UPDATE_LOCK_FILE:-$STATE_ROOT/update.lock}"
UPDATE_LOCK_DIR="${UPDATE_LOCK_FILE}.d"
UPDATE_LOCK_FALLBACK=false

release_update_lock(){
  if [[ "$UPDATE_LOCK_FALLBACK" == "true" ]]; then
    rm -rf "$UPDATE_LOCK_DIR"
  fi
}

acquire_update_lock(){
  if [[ "${MSC_UPDATE_LOCK_HELD:-}" == "1" ]]; then
    return 0
  fi

  if command -v flock >/dev/null 2>&1; then
    exec 9>"$UPDATE_LOCK_FILE"
    if ! flock -n 9; then
      echo "MSC update skipped: another updater operation is already running."
      exit 0
    fi
  else
    if ! mkdir "$UPDATE_LOCK_DIR" 2>/dev/null; then
      lock_pid=""
      [[ -f "$UPDATE_LOCK_DIR/pid" ]] && read -r lock_pid <"$UPDATE_LOCK_DIR/pid" || true
      if [[ "$lock_pid" =~ ^[0-9]+$ ]] && kill -0 "$lock_pid" 2>/dev/null; then
        echo "MSC update skipped: another updater operation is already running."
        exit 0
      fi
      rm -rf "$UPDATE_LOCK_DIR"
      mkdir "$UPDATE_LOCK_DIR" || {
        echo "Unable to acquire MSC updater lock: $UPDATE_LOCK_DIR" >&2
        exit 1
      }
    fi
    printf '%s\n' "$$" >"$UPDATE_LOCK_DIR/pid"
    UPDATE_LOCK_FALLBACK=true
    trap release_update_lock EXIT
  fi

  export MSC_UPDATE_LOCK_HELD=1
}

acquire_update_lock

write_state(){
  local status="$1" local_sha="$2" approved_sha="$3" requested="$4" detail="$5"
  cat >"$STATE_ROOT/update-status.json" <<EOF
{
  "checked_at_utc": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "channel": "deploy-approved",
  "status": "$status",
  "local_sha": "$local_sha",
  "approved_sha": "$approved_sha",
  "deploy_requested": $requested,
  "detail": "$detail",
  "host_adapter": "linux-unraid"
}
EOF
}

[[ -d "$ROOT/.git" ]] || { echo "Deployment root is not a Git checkout: $ROOT" >&2; exit 1; }
cd "$ROOT"
configure_git_ssh

LOCAL_SHA="$(git_root rev-parse HEAD 2>/dev/null || true)"
if ! git_root fetch --prune origin main deploy-approved; then
  write_state "FETCH_ERROR" "$LOCAL_SHA" "" false "Unable to fetch the private MSC update refs from origin."
  cat "$STATE_ROOT/update-status.json"
  exit 4
fi
LOCAL_SHA="$(git_root rev-parse HEAD)"
APPROVED_SHA="$(git_root rev-parse "$APPROVED_REF")"

FAILED_TARGET="$(cat "$FAILED_TARGET_FILE" 2>/dev/null || true)"
if [[ -n "$FAILED_TARGET" && "$FAILED_TARGET" != "$APPROVED_SHA" ]]; then
  rm -f "$FAILED_TARGET_FILE"
  FAILED_TARGET=""
fi
if [[ "$FAILED_TARGET" == "$APPROVED_SHA" && "$RETRY_FAILED_TARGET" != "true" ]]; then
  write_state "FAILED_TARGET_QUARANTINED" "$LOCAL_SHA" "$APPROVED_SHA" false     "This approved target already failed deployment once. Automatic retry is suppressed until deploy-approved changes or an explicit retry is requested."
  cat "$STATE_ROOT/update-status.json"
  exit 6
fi

if [[ "$LOCAL_SHA" == "$APPROVED_SHA" ]]; then
  write_state "CURRENT" "$LOCAL_SHA" "$APPROVED_SHA" false "Local deployment already matches the latest CI-approved commit."
  cat "$STATE_ROOT/update-status.json"
  exit 0
fi

if ! git_root merge-base --is-ancestor "$LOCAL_SHA" "$APPROVED_SHA"; then
  write_state "DIVERGED" "$LOCAL_SHA" "$APPROVED_SHA" false "Local deployment is not an ancestor of deploy-approved. Automatic pull deployment refused."
  cat "$STATE_ROOT/update-status.json"
  exit 2
fi

if ! $DEPLOY_IF_BEHIND; then
  write_state "UPDATE_AVAILABLE" "$LOCAL_SHA" "$APPROVED_SHA" false "A newer CI-approved MSC commit is available."
  cat "$STATE_ROOT/update-status.json"
  exit 0
fi

if [[ -n "$(git_root status --porcelain)" ]]; then
  write_state "BLOCKED_DIRTY" "$LOCAL_SHA" "$APPROVED_SHA" false "Automatic pull deployment refused because the deployment checkout has uncommitted changes."
  cat "$STATE_ROOT/update-status.json"
  exit 3
fi

TARGET_DEPLOY_SCRIPT="$(mktemp "$STATE_ROOT/deploy-main.XXXXXX.sh")"
cleanup_target_engine(){ rm -f "$TARGET_DEPLOY_SCRIPT"; }
trap cleanup_target_engine EXIT
if ! git_root show "${APPROVED_SHA}:ops/auto-update/deploy-main.sh" >"$TARGET_DEPLOY_SCRIPT" \
  || ! bash -n "$TARGET_DEPLOY_SCRIPT"; then
  write_state "ENGINE_ERROR" "$LOCAL_SHA" "$APPROVED_SHA" false "Unable to load the deployment engine from the CI-approved commit."
  cat "$STATE_ROOT/update-status.json"
  exit 5
fi
write_state "DEPLOYING" "$LOCAL_SHA" "$APPROVED_SHA" true "Pull safety-net found a newer CI-approved commit and started the approved Linux deployment engine."

DEPLOY_ARGS=(--target-sha "$APPROVED_SHA" --recover-unhealthy)
if [[ "$RETRY_FAILED_TARGET" == "true" ]]; then
  DEPLOY_ARGS+=(--retry-failed-target)
fi
if MSC_DEPLOY_ROOT="$ROOT" bash "$TARGET_DEPLOY_SCRIPT" "${DEPLOY_ARGS[@]}"; then
  NEW_SHA="$(git_root rev-parse HEAD)"
  write_state "CURRENT" "$NEW_SHA" "$APPROVED_SHA" true "Pull safety-net deployment completed successfully."
  cat "$STATE_ROOT/update-status.json"
  exit 0
fi

CURRENT_SHA="$(git_root rev-parse HEAD 2>/dev/null || true)"
write_state "ERROR" "$CURRENT_SHA" "$APPROVED_SHA" true "Pull safety-net deployment failed; inspect deployment state and container health."
cat "$STATE_ROOT/update-status.json"
exit 1
