#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="${SCRIPT_DIR}/compose.yml"
ENV_FILE="${MSC_ENV_FILE:-${SCRIPT_DIR}/.env}"

[[ -f "$ENV_FILE" ]] || { echo "Missing $ENV_FILE" >&2; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "docker is required" >&2; exit 1; }
command -v tar >/dev/null 2>&1 || { echo "tar is required" >&2; exit 1; }

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

MSC_DATA_ROOT="${MSC_DATA_ROOT:-/mnt/user/appdata/msc}"
MSC_BACKUP_ROOT="${MSC_BACKUP_ROOT:-/mnt/user/backups/msc}"
mkdir -p "$MSC_BACKUP_ROOT"
[[ -d "$MSC_DATA_ROOT" ]] || { echo "MSC data root does not exist: $MSC_DATA_ROOT" >&2; exit 1; }

PROJECT="${MSC_COMPOSE_PROJECT:-msc}"
compose=(docker compose --env-file "$ENV_FILE" -p "$PROJECT" -f "$COMPOSE_FILE")
remote_was_running=false
public_edge_was_running=false
if [[ -n "$("${compose[@]}" --profile remote ps -q msc-remote-access 2>/dev/null || true)" ]]; then
  remote_was_running=true
fi
if [[ -n "$("${compose[@]}" --profile public-edge ps -q msc-public-edge 2>/dev/null || true)" ]]; then
  public_edge_was_running=true
fi

stamp="$(date -u +%Y%m%dT%H%M%SZ)"
archive="$MSC_BACKUP_ROOT/msc-state-$stamp.tar.gz"
manifest="$MSC_BACKUP_ROOT/msc-state-$stamp.sha256"

restore_stack() {
  "${compose[@]}" up -d >/dev/null 2>&1 || true
  if $remote_was_running; then
    "${compose[@]}" --profile remote up -d msc-remote-access msc-private-edge >/dev/null 2>&1 || true
  fi
  if $public_edge_was_running; then
    "${compose[@]}" --profile public-edge up -d msc-public-edge >/dev/null 2>&1 || true
  fi
}
trap restore_stack EXIT

# A short stop gives SQLite/WAL files and Tailscale state a consistent snapshot.
# We stop containers, never delete them or their persistent directories.
"${compose[@]}" --profile remote --profile public-edge stop >/dev/null

tar -C "$(dirname "$MSC_DATA_ROOT")" -czf "$archive" "$(basename "$MSC_DATA_ROOT")"
sha256sum "$archive" > "$manifest"

restore_stack
trap - EXIT

echo "Backup complete: $archive"
echo "Checksum:        $manifest"
