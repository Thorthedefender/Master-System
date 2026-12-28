#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
TARGET_SHA="${GITHUB_SHA:-}"
VALIDATE_ONLY=false
EXERCISE_ROLLBACK=false
RETRY_FAILED_TARGET=false
RECOVER_UNHEALTHY="${MSC_UPDATE_RECOVER_UNHEALTHY:-false}"
# The pull checker from an older deployed runtime exports MSC_UPDATE_LOCK_HELD=1
# before loading this deployment engine from the newly approved commit. Treat
# that inherited lock as an intentional pull-safety-net recovery context unless
# the operator explicitly set MSC_UPDATE_RECOVER_UNHEALTHY.
if [[ "${MSC_UPDATE_LOCK_HELD:-}" == "1" && -z "${MSC_UPDATE_RECOVER_UNHEALTHY+x}" ]]; then
  RECOVER_UNHEALTHY=true
fi

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target-sha) TARGET_SHA="${2:-}"; shift 2 ;;
    --exercise-rollback) EXERCISE_ROLLBACK=true; shift ;;
    --recover-unhealthy) RECOVER_UNHEALTHY=true; shift ;;
    --retry-failed-target) RETRY_FAILED_TARGET=true; shift ;;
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
need tar
docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required." >&2; exit 1; }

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
FAILURE_DIAGNOSTICS="$STATE_ROOT/deploy-failure-diagnostics.log"
COMPOSE_FILE="${MSC_DEPLOY_COMPOSE_FILE:-$ROOT/deploy/unraid/compose.yml}"
ENV_FILE="${MSC_DEPLOY_ENV_FILE:-$ROOT/deploy/unraid/.env}"
PROJECT="${MSC_DEPLOY_PROJECT:-msc}"
BACKUP_BEFORE_DEPLOY="${MSC_UPDATE_BACKUP_BEFORE_DEPLOY:-true}"
READINESS_AFTER_DEPLOY="${MSC_UPDATE_REQUIRE_READINESS:-true}"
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
      echo "MSC deployment refused: another updater operation is already running." >&2
      exit 6
    fi
  else
    if ! mkdir "$UPDATE_LOCK_DIR" 2>/dev/null; then
      lock_pid=""
      [[ -f "$UPDATE_LOCK_DIR/pid" ]] && read -r lock_pid <"$UPDATE_LOCK_DIR/pid" || true
      if [[ "$lock_pid" =~ ^[0-9]+$ ]] && kill -0 "$lock_pid" 2>/dev/null; then
        echo "MSC deployment refused: another updater operation is already running." >&2
        exit 6
      fi
      rm -rf "$UPDATE_LOCK_DIR"
      mkdir "$UPDATE_LOCK_DIR" || {
        echo "Unable to acquire MSC updater lock: $UPDATE_LOCK_DIR" >&2
        exit 6
      }
    fi
    printf '%s\n' "$$" >"$UPDATE_LOCK_DIR/pid"
    UPDATE_LOCK_FALLBACK=true
    trap release_update_lock EXIT
  fi

  export MSC_UPDATE_LOCK_HELD=1
}

acquire_update_lock

[[ -d "$ROOT/.git" ]] || { echo "Deployment root is not a Git checkout: $ROOT" >&2; exit 1; }
[[ -f "$COMPOSE_FILE" ]] || { echo "Compose file does not exist: $COMPOSE_FILE" >&2; exit 1; }
[[ -f "$ENV_FILE" ]] || { echo "Deployment env file does not exist: $ENV_FILE" >&2; exit 1; }

compose=(docker compose --env-file "$ENV_FILE" -p "$PROJECT" -f "$COMPOSE_FILE")
configure_git_ssh

write_state(){
  local sha="$1" compose_file="$2" status="$3"
  local failure_phase="${4:-}" detail="${5:-}"
  local attempted_sha="${6:-}" rollback_sha="${7:-}"
  cat >"$STATE_ROOT/deploy-state.json" <<EOF
{
  "deployed_sha": "$sha",
  "deployed_at_utc": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "compose_file": "$compose_file",
  "health_url": "container://master-system/api/health",
  "auto_update_channel": "deploy-approved",
  "host_adapter": "linux-unraid",
  "status": "$status",
  "failure_phase": "$failure_phase",
  "detail": "$detail",
  "attempted_sha": "$attempted_sha",
  "rollback_sha": "$rollback_sha"
}
EOF
}

health_ok(){
  local attempts="${1:-45}"
  for _ in $(seq 1 "$attempts"); do
    if "${compose[@]}" exec -T master-system python -c \
      "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3).read()" \
      >/dev/null 2>&1 \
      && "${compose[@]}" exec -T msc-secure-connector python -c \
      "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8443/health',timeout=3).read()" \
      >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  return 1
}

connector_snapshot(){
  local output="$1"
  if ! "${compose[@]}" exec -T msc-secure-connector python - <<'PY' >"$output.tmp" 2>/dev/null
import json, os, sqlite3, urllib.request
token=os.environ.get("MSC_CONNECTOR_INTERNAL_TOKEN","")
if not token:
    raise SystemExit(2)
req=urllib.request.Request(
    "http://127.0.0.1:8443/internal/status",
    headers={"X-MSC-Internal-Token": token},
)
with urllib.request.urlopen(req, timeout=5) as response:
    state=json.load(response)

# v1.4 stores person bindings in an additive side table so a v1.3 code rollback
# leaves the legacy devices table untouched. Read the side table directly when
# present because a v1.3 Connector status response does not know how to expose it.
bindings={}
db_path=os.environ.get("MSC_CONNECTOR_DB","/data/connector.sqlite3")
try:
    con=sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        exists=con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='device_person_bindings'"
        ).fetchone()
        if exists:
            bindings={str(device_id): str(person_id) for device_id,person_id in con.execute(
                "SELECT device_id,person_id FROM device_person_bindings"
            ).fetchall()}
    finally:
        con.close()
except Exception:
    bindings={}

devices=[]
for d in state.get("devices",[]):
    if d.get("status") != "active":
        continue
    devices.append({
        "device_id": d.get("device_id"),
        "fingerprint_sha256": d.get("fingerprint_sha256"),
        "role": d.get("role"),
        "device_class": d.get("device_class"),
        "person_id": d.get("person_id") or bindings.get(str(d.get("device_id") or "")),
    })
devices.sort(key=lambda x: (x.get("device_id") or ""))
print(json.dumps({
    "schema":"MSC-UPDATE-CONNECTOR-SNAPSHOT-1.1",
    "active_devices":devices,
    "active_device_count":len(devices),
}, sort_keys=True))
PY
  then
    rm -f "$output.tmp"
    return 1
  fi
  mv "$output.tmp" "$output"
}

connector_continuity_ok(){
  local before="$1" after="$2"
  {
    cat "$before"
    printf '\n'
    cat "$after"
  } | "${compose[@]}" exec -T msc-secure-connector python -c '
import json, sys
text=sys.stdin.read()
decoder=json.JSONDecoder()
before, offset=decoder.raw_decode(text.lstrip())
consumed=len(text)-len(text.lstrip())+offset
after_text=text[consumed:].lstrip()
after,_=decoder.raw_decode(after_text)
def key(item):
    return (
        item.get("device_id"),
        item.get("fingerprint_sha256"),
        item.get("role"),
        item.get("person_id"),
    )
before_set={key(item) for item in before.get("active_devices",[])}
after_set={key(item) for item in after.get("active_devices",[])}
missing=sorted(before_set-after_set)
result={
    "ok": not missing,
    "before_active": len(before_set),
    "after_active": len(after_set),
    "missing": missing,
    "person_bindings_checked": True,
}
print(json.dumps(result, sort_keys=True))
raise SystemExit(0 if not missing else 1)
'
}

readiness_ok(){
  if [[ "$READINESS_AFTER_DEPLOY" != "true" ]]; then
    return 0
  fi
  MSC_ENV_FILE="$ENV_FILE" bash "$ROOT/deploy/unraid/readiness.sh" >/dev/null
}

capture_failure_diagnostics(){
  local phase="${1:-unknown}" detail="${2:-deployment failure}"
  {
    echo "MSC deployment failure diagnostics"
    echo "captured_at_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "attempted_sha=${TARGET:-unknown}"
    echo "rollback_sha=${PREVIOUS_SHA:-unknown}"
    echo "failure_phase=$phase"
    echo "detail=$detail"
    echo
    echo "== docker compose ps -a =="
    "${compose[@]}" ps -a || true
    echo
    echo "== readiness =="
    MSC_ENV_FILE="$ENV_FILE" bash "$ROOT/deploy/unraid/readiness.sh" || true
    echo
    for service in master-system msc-ingest-node msc-secure-connector msc-receipt-sandbox; do
      echo "== docker state: $service =="
      cid="$("${compose[@]}" ps -q "$service" 2>/dev/null || true)"
      if [[ -n "$cid" ]]; then
        docker inspect --format '{{json .State}}' "$cid" 2>&1 || true
      else
        echo "container not created"
      fi
      echo
      echo "== logs: $service =="
      "${compose[@]}" logs --no-color --tail 250 "$service" 2>&1 || true
      echo
    done
  } >"$FAILURE_DIAGNOSTICS" 2>&1
}

cd "$ROOT"
if [[ -n "$(git_root status --porcelain)" ]]; then
  echo "Auto-update refused: deployment checkout has uncommitted changes." >&2
  exit 1
fi

PREVIOUS_SHA="$(git_root rev-parse HEAD)"
PRE_CONNECTOR_SNAPSHOT="$STATE_ROOT/pre-update-connector.json"
POST_CONNECTOR_SNAPSHOT="$STATE_ROOT/post-update-connector.json"
ROLLBACK_CONNECTOR_SNAPSHOT="$STATE_ROOT/rollback-test-connector.json"
BACKUP_RECEIPT="$STATE_ROOT/pre-update-backup.txt"

PRE_STACK_HEALTHY=false
if health_ok 5; then
  PRE_STACK_HEALTHY=true
  connector_snapshot "$PRE_CONNECTOR_SNAPSHOT" || {
    echo "Auto-update refused: unable to capture pre-update Connector device state." >&2
    exit 1
  }
elif [[ "$RECOVER_UNHEALTHY" == "true" ]]; then
  echo "RECOVERY MODE: current Master/Connector stack is unhealthy; proceeding without a pre-update Connector snapshot." >&2
  rm -f "$PRE_CONNECTOR_SNAPSHOT"
else
  echo "Auto-update refused: current Master/Connector stack is not healthy before update." >&2
  echo "Use --recover-unhealthy (or MSC_UPDATE_RECOVER_UNHEALTHY=true) only for an intentional recovery deployment." >&2
  exit 1
fi

if [[ "$BACKUP_BEFORE_DEPLOY" == "true" && "$PRE_STACK_HEALTHY" == "true" ]]; then
  echo "Creating consistent pre-update state backup..."
  MSC_ENV_FILE="$ENV_FILE" bash "$ROOT/deploy/unraid/backup.sh" | tee "$BACKUP_RECEIPT"
  health_ok 30 || {
    echo "Auto-update refused: stack did not recover after pre-update backup." >&2
    exit 1
  }
elif [[ "$BACKUP_BEFORE_DEPLOY" == "true" ]]; then
  echo "RECOVERY MODE: skipping service-coordinated pre-update backup because the current stack is already unhealthy." >&2
fi

git_root fetch --prune origin main deploy-approved
REMOTE_MAIN_SHA="$(git_root rev-parse origin/main)"
APPROVED_SHA="$(git_root rev-parse origin/deploy-approved)"
TARGET="${TARGET_SHA:-$APPROVED_SHA}"

[[ "$TARGET" == "$APPROVED_SHA" ]] || { echo "Refusing deploy: target $TARGET is not current CI-approved commit $APPROVED_SHA." >&2; exit 1; }
git_root merge-base --is-ancestor "$TARGET" origin/main || { echo "Refusing deploy: approved commit is not contained in origin/main." >&2; exit 1; }

FAILED_TARGET="$(cat "$FAILED_TARGET_FILE" 2>/dev/null || true)"
if [[ -n "$FAILED_TARGET" && "$FAILED_TARGET" != "$TARGET" ]]; then
  rm -f "$FAILED_TARGET_FILE"
  FAILED_TARGET=""
fi
if [[ "$FAILED_TARGET" == "$TARGET" && "$RETRY_FAILED_TARGET" != "true" ]]; then
  write_state "$PREVIOUS_SHA" "$COMPOSE_FILE" "FAILED_TARGET_QUARANTINED"     "retry_guard"     "Approved target already failed deployment once; automatic retry suppressed until deploy-approved changes or an explicit retry is requested."     "$TARGET" "$PREVIOUS_SHA"
  echo "Deployment suppressed: approved target $TARGET already failed and is quarantined from automatic retry." >&2
  echo "Use --retry-failed-target only after inspecting $FAILURE_DIAGNOSTICS." >&2
  exit 6
fi
if $EXERCISE_ROLLBACK && [[ "$TARGET" == "$PREVIOUS_SHA" ]]; then
  echo "Rollback exercise refused: approved target is already the deployed SHA." >&2
  exit 1
fi

PREBUILD_LOG="$STATE_ROOT/prebuild.log"
PREBUILD_FAILURE_PHASE=""
CORE_SERVICES=(master-system msc-ingest-node msc-receipt-sandbox msc-secure-connector)
declare -A PREVIOUS_IMAGES TARGET_IMAGES
# The source checkout SHA is not proof of a running container image.
# Preserve actual image IDs and pin them against retagging/pruning.
for service in "${CORE_SERVICES[@]}"; do
  cid="$("${compose[@]}" ps -q "$service")"
  if [[ -n "$cid" ]]; then
    PREVIOUS_IMAGES[$service]="$(docker inspect --format '{{.Image}}' "$cid")"
    docker image tag "${PREVIOUS_IMAGES[$service]}" "$PROJECT-rollback-$service:${PREVIOUS_SHA}"
  elif [[ "$PRE_STACK_HEALTHY" == "true" ]]; then
    echo "Missing previous core container: $service; refusing update." >&2
    exit 1
  fi
done
{
  printf 'checkout_sha=%s\n' "$PREVIOUS_SHA"
  for service in "${CORE_SERVICES[@]}"; do
    printf '%s=%s\n' "$service" "${PREVIOUS_IMAGES[$service]:-unavailable}"
  done
} >"$STATE_ROOT/pre-update-images.txt"

# Only read a consistent copy of the affected database from the running
# container. Never mount live production state into a candidate container.
legacy_relational_probe(){
  local target_image="$1" scratch="$2" previous_image="${PREVIOUS_IMAGES[master-system]:-}"
  mkdir -m 700 -p "$scratch" || return 1
  if ! "${compose[@]}" exec -T master-system python - <<'PY' >"$scratch/relational-calibration.sqlite3"
import os, shutil, sqlite3, sys, tempfile
from contextlib import closing
from pathlib import Path
source = Path(os.environ.get("MASTER_DATA_DIR", "/data")) / "relational-calibration.sqlite3"
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / "copy.sqlite3"
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src, closing(sqlite3.connect(copy)) as dst:
        src.backup(dst)
        if dst.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError("Relational snapshot integrity check failed")
    with copy.open("rb") as handle:
        shutil.copyfileobj(handle, sys.stdout.buffer)
PY
  then
    return 1
  fi
  # Isolated copy: test startup using the candidate, then the actual previous
  # image on the migrated copy. Nothing here starts migration or contacts peers.
  for image in "$target_image" "$previous_image"; do
    [[ -n "$image" ]] || return 1
    docker run --rm --network none -v "$scratch:/data" \
      -e MASTER_DATA_DIR=/data -e MASTER_INGEST_URL=http://127.0.0.1:9 \
      "$image" python -c "import server_runtime; print('MSC_PERSISTED_RELATIONAL_IMPORT_OK')" || return 1
  done
}

prebuild_target(){
  local build_root
  if ! build_root="$(mktemp -d "$STATE_ROOT/prebuild.XXXXXX")"; then
    PREBUILD_FAILURE_PHASE="scratch_directory"
    return 1
  fi
  : >"$PREBUILD_LOG"
  if ! git_root archive "$TARGET" | tar -x -C "$build_root" 2>>"$PREBUILD_LOG"; then
    PREBUILD_FAILURE_PHASE="archive"
    rm -rf "$build_root"
    return 1
  fi
  local staged_compose="$build_root/deploy/unraid/compose.yml"
  local stage_project="$PROJECT-preflight-$$"
  local staged=(docker compose --env-file "$ENV_FILE" -p "$stage_project" -f "$staged_compose")
  if ! "${staged[@]}" config >/dev/null 2>>"$PREBUILD_LOG"; then
    PREBUILD_FAILURE_PHASE="compose_config"
    rm -rf "$build_root"
    return 1
  fi
  if ! "${staged[@]}" build --progress plain >>"$PREBUILD_LOG" 2>&1; then
    PREBUILD_FAILURE_PHASE="image_build"
    rm -rf "$build_root"
    return 1
  fi

  local master_image ingest_image service
  for service in "${CORE_SERVICES[@]}"; do
    # Compose images -q describes containers, not necessarily the build.
    if ! TARGET_IMAGES[$service]="$(docker image inspect --format '{{.Id}}' "$stage_project-$service" 2>>"$PREBUILD_LOG")"; then
      PREBUILD_FAILURE_PHASE="candidate_image_resolution"
      rm -rf "$build_root"
      return 1
    fi
  done
  master_image="${TARGET_IMAGES[master-system]}"
  ingest_image="${TARGET_IMAGES[msc-ingest-node]}"
  if [[ -z "$master_image" ]]; then
    PREBUILD_FAILURE_PHASE="master_image_resolution"
    echo "Unable to resolve freshly built master-system image." >>"$PREBUILD_LOG"
    rm -rf "$build_root"
    return 1
  fi
  if ! docker run --rm       -e MASTER_DATA_DIR=/tmp/msc-master-smoke       -e MASTER_INGEST_URL=http://127.0.0.1:9       "$master_image"       python -c "import server_runtime; print('MSC_MASTER_IMPORT_SMOKE_OK')"       >>"$PREBUILD_LOG" 2>&1; then
    PREBUILD_FAILURE_PHASE="master_runtime_import"
    rm -rf "$build_root"
    return 1
  fi

  if [[ -z "$ingest_image" ]]; then
    PREBUILD_FAILURE_PHASE="ingest_image_resolution"
    echo "Unable to resolve freshly built msc-ingest-node image." >>"$PREBUILD_LOG"
    rm -rf "$build_root"
    return 1
  fi
  if ! docker run --rm       -e MSC_INGEST_DATA_DIR=/tmp/msc-ingest-smoke/data       -e MSC_INGEST_DROP_DIR=/tmp/msc-ingest-smoke/drop       -e MSC_INGEST_AUTO_SCAN=false       "$ingest_image"       python -c "import msc_ingest_api; print('MSC_INGEST_IMPORT_SMOKE_OK')"       >>"$PREBUILD_LOG" 2>&1; then
    PREBUILD_FAILURE_PHASE="ingest_runtime_import"
    rm -rf "$build_root"
    return 1
  fi

  if [[ "$PRE_STACK_HEALTHY" == "true" ]]; then
    if ! legacy_relational_probe "$master_image" "$build_root/legacy-probe" >>"$PREBUILD_LOG" 2>&1; then
      PREBUILD_FAILURE_PHASE="persisted_relational_upgrade_or_rollback"
      rm -rf "$build_root"
      return 1
    fi
  fi
  rm -rf "$build_root"
}

echo "Prebuilding approved target before touching the live deployment checkout..."
if ! prebuild_target; then
  PREBUILD_DETAIL="approved target failed during ${PREBUILD_FAILURE_PHASE:-prebuild}; live checkout and running containers were not changed"
  printf '%s\n' "$TARGET" >"$FAILED_TARGET_FILE"
  write_state "$PREVIOUS_SHA" "$COMPOSE_FILE" "PREBUILD_FAILED" "${PREBUILD_FAILURE_PHASE:-prebuild}" "$PREBUILD_DETAIL" "$TARGET" "$PREVIOUS_SHA"
  echo "Deployment refused: $PREBUILD_DETAIL." >&2
  echo "Target $TARGET is quarantined from automatic retry until deploy-approved changes or an explicit retry is requested." >&2
  echo "Prebuild log: $PREBUILD_LOG" >&2
  tail -n 80 "$PREBUILD_LOG" >&2 || true
  exit 1
fi

REMOTE_RUNNING=false
PUBLIC_EDGE_RUNNING=false
if [[ -n "$("${compose[@]}" --profile remote ps -q msc-remote-access 2>/dev/null || true)" ]]; then
  REMOTE_RUNNING=true
fi
if [[ -n "$("${compose[@]}" --profile public-edge ps -q msc-public-edge 2>/dev/null || true)" ]]; then
  PUBLIC_EDGE_RUNNING=true
fi

deploy_stack(){
  local mode="${1:-target}" service expected cid actual
  local -a profiles=()
  if $REMOTE_RUNNING; then profiles+=(--profile remote); fi
  if $PUBLIC_EDGE_RUNNING; then profiles+=(--profile public-edge); fi
  for service in "${CORE_SERVICES[@]}"; do
    if [[ "$mode" == "rollback" ]]; then
      expected="${PREVIOUS_IMAGES[$service]:-}"
    else
      expected="${TARGET_IMAGES[$service]:-}"
    fi
    [[ -n "$expected" ]] || return 1
    docker image tag "$expected" "$PROJECT-$service:latest" || return 1
  done
  "${compose[@]}" "${profiles[@]}" up -d --no-build --pull never --force-recreate || return 1
  for service in "${CORE_SERVICES[@]}"; do
    cid="$("${compose[@]}" ps -q "$service")" || return 1
    [[ -n "$cid" ]] || return 1
    actual="$(docker inspect --format '{{.Image}}' "$cid")" || return 1
    if [[ "$mode" == "rollback" ]]; then
      expected="${PREVIOUS_IMAGES[$service]}"
    else
      expected="${TARGET_IMAGES[$service]}"
    fi
    if [[ "$actual" != "$expected" ]]; then
      echo "Container image identity mismatch: $service" >&2
      return 1
    fi
  done
}

checkout_ready(){
  git_root checkout main &&
    git_root reset --hard "$1" &&
    [[ "$(git_root rev-parse HEAD)" == "$1" ]] &&
    "${compose[@]}" config >/dev/null
}

echo "Deploying CI-approved MSC commit $TARGET"
echo "origin/main: $REMOTE_MAIN_SHA"
echo "Compose: $COMPOSE_FILE"

DEPLOY_READY=false
DEPLOY_FAILURE_PHASE="checkout_or_config"
DEPLOY_FAILURE_DETAIL="target checkout or Compose validation failed"
if checkout_ready "$TARGET"; then
  DEPLOY_FAILURE_PHASE="compose_up"
  DEPLOY_FAILURE_DETAIL="docker compose up or image identity verification failed"
fi
if [[ "$DEPLOY_FAILURE_PHASE" == "compose_up" ]] && deploy_stack; then
  DEPLOY_FAILURE_PHASE="health"
  DEPLOY_FAILURE_DETAIL="Master or Secure Connector health check failed"
  if health_ok 45; then
    DEPLOY_FAILURE_PHASE="readiness"
    DEPLOY_FAILURE_DETAIL="Unraid post-deploy readiness check failed"
    if readiness_ok; then
      DEPLOY_READY=true
      DEPLOY_FAILURE_PHASE=""
      DEPLOY_FAILURE_DETAIL=""
    fi
  fi
fi

if $DEPLOY_READY; then
  if ! connector_snapshot "$POST_CONNECTOR_SNAPSHOT"; then
    DEPLOY_FAILURE_PHASE="connector_snapshot"
    DEPLOY_FAILURE_DETAIL="unable to capture post-update Connector device state"
    echo "Deployment failed: $DEPLOY_FAILURE_DETAIL." >&2
  elif [[ "$PRE_STACK_HEALTHY" != "true" ]]; then
    rm -f "$FAILED_TARGET_FILE" "$FAILURE_DIAGNOSTICS"
    write_state "$TARGET" "$COMPOSE_FILE" "CURRENT_RECOVERED_UNHEALTHY" "" "" "$TARGET" ""
    echo "MSC recovery deployment complete: $TARGET"
    echo "Stack is healthy again. Pre-update Connector continuity could not be compared because the prior runtime was unavailable." >&2
    exit 0
  elif connector_continuity_ok "$PRE_CONNECTOR_SNAPSHOT" "$POST_CONNECTOR_SNAPSHOT" >"$STATE_ROOT/connector-continuity.json"; then
    if $EXERCISE_ROLLBACK; then
      write_state "$TARGET" "$COMPOSE_FILE" "ROLLBACK_TEST_TARGET_VALIDATED"
      echo "Approved target is healthy and continuity passed. Exercising explicit rollback to $PREVIOUS_SHA..."
      checkout_ready "$PREVIOUS_SHA" || {
        write_state "$TARGET" "$COMPOSE_FILE" "ROLLBACK_TEST_CHECKOUT_FAILED"
        echo "CRITICAL: rollback exercise could not restore previous code SHA." >&2
        exit 2
      }
      if deploy_stack rollback && health_ok 45 && readiness_ok \
        && connector_snapshot "$ROLLBACK_CONNECTOR_SNAPSHOT" \
        && connector_continuity_ok "$PRE_CONNECTOR_SNAPSHOT" "$ROLLBACK_CONNECTOR_SNAPSHOT" >"$STATE_ROOT/rollback-test-continuity.json"; then
        write_state "$PREVIOUS_SHA" "$COMPOSE_FILE" "ROLLBACK_TEST_PASSED"
        echo "MSC rollback exercise passed: $TARGET -> $PREVIOUS_SHA"
        echo "Existing enrolled-device continuity verified after rollback."
        echo "The previous runtime is intentionally left active. Run the normal updater again to advance to $TARGET."
        exit 0
      fi
      write_state "$PREVIOUS_SHA" "$COMPOSE_FILE" "ROLLBACK_TEST_FAILED"
      echo "CRITICAL: approved target validated, but explicit rollback exercise did not return the previous runtime healthy." >&2
      exit 2
    fi
    write_state "$TARGET" "$COMPOSE_FILE" "CURRENT"
    echo "MSC Linux auto-update complete: $TARGET"
    echo "Connector enrollment continuity verified."
    exit 0
  else
    DEPLOY_FAILURE_PHASE="connector_continuity"
    DEPLOY_FAILURE_DETAIL="Connector enrollment continuity check failed"
    echo "Deployment failed: $DEPLOY_FAILURE_DETAIL." >&2
  fi
fi

DEPLOY_ERROR="${DEPLOY_FAILURE_DETAIL:-deployment or health check failed}"
capture_failure_diagnostics "${DEPLOY_FAILURE_PHASE:-unknown}" "$DEPLOY_ERROR"
printf '%s\n' "$TARGET" >"$FAILED_TARGET_FILE"
write_state "$TARGET" "$COMPOSE_FILE" "DEPLOY_FAILED" "${DEPLOY_FAILURE_PHASE:-unknown}" "$DEPLOY_ERROR" "$TARGET" "$PREVIOUS_SHA"
echo "Deployment failed during ${DEPLOY_FAILURE_PHASE:-unknown}; rolling back to $PREVIOUS_SHA" >&2
echo "Failure diagnostics captured at $FAILURE_DIAGNOSTICS" >&2
if checkout_ready "$PREVIOUS_SHA" && deploy_stack rollback && health_ok 45 && readiness_ok \
  && connector_snapshot "$ROLLBACK_CONNECTOR_SNAPSHOT" \
  && [[ "$PRE_STACK_HEALTHY" == "true" ]] \
  && connector_continuity_ok "$PRE_CONNECTOR_SNAPSHOT" "$ROLLBACK_CONNECTOR_SNAPSHOT" >"$STATE_ROOT/rollback-continuity.json"; then
  write_state "$PREVIOUS_SHA" "$COMPOSE_FILE" "ROLLED_BACK" "${DEPLOY_FAILURE_PHASE:-unknown}" "$DEPLOY_ERROR" "$TARGET" "$PREVIOUS_SHA"
  echo "Deployment failed; previous version restored successfully: $PREVIOUS_SHA" >&2
  if [[ -f "$BACKUP_RECEIPT" ]]; then
    echo "Pre-update backup receipt: $BACKUP_RECEIPT" >&2
  fi
  exit 1
fi

# Keep both failure captures, not only the target's logs.
cp "$FAILURE_DIAGNOSTICS" "$STATE_ROOT/target-deploy-failure-diagnostics.log" || true
capture_failure_diagnostics "rollback" "Pinned-image rollback or readiness/continuity failed"
write_state "$PREVIOUS_SHA" "$COMPOSE_FILE" "ROLLBACK_UNHEALTHY" "${DEPLOY_FAILURE_PHASE:-unknown}" "$DEPLOY_ERROR; rollback did not restore health" "$TARGET" "$PREVIOUS_SHA"
echo "CRITICAL: $DEPLOY_ERROR and rollback did not restore health." >&2
exit 2
