#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${MSC_ENV_FILE:-$SCRIPT_DIR/.env}"

usage() {
  cat <<'EOF'
Usage:
  ./learning-thor-migration-source.sh /path/to/MSC_Learning_Thor_Full_Ingest_2026-09-23.zip

Copies one already-reviewed Learning Thor corpus ZIP into MSC's dedicated
migration-source area using an atomic, hash-verified copy. Existing files are
never overwritten. This preserved ZIP is a historical migration source; it is
not the current Learning Thor source-completeness boundary. Current completeness
is governed by the committed Sweep-02 source inventory lock. This script does
not start a migration, touch runtime databases, or invoke GitHub Actions.
EOF
}

if [[ $# -ne 1 ]]; then
  usage >&2
  exit 2
fi

SOURCE="$1"
[[ -f "$SOURCE" ]] || { echo "Learning Thor corpus not found: $SOURCE" >&2; exit 1; }
SOURCE="$(cd -- "$(dirname -- "$SOURCE")" && pwd -P)/$(basename -- "$SOURCE")"
[[ -f "$ENV_FILE" ]] || { echo "Missing $ENV_FILE" >&2; exit 1; }
command -v sha256sum >/dev/null 2>&1 || { echo "sha256sum is required" >&2; exit 1; }

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

DEST_ROOT="${MSC_MIGRATION_SOURCE_ROOT:-/mnt/user/appdata/msc/migration-sources}"
mkdir -p "$DEST_ROOT"
DEST_ROOT="$(cd -- "$DEST_ROOT" && pwd -P)"
DEST="$DEST_ROOT/$(basename -- "$SOURCE")"
SOURCE_SHA="$(sha256sum "$SOURCE" | awk '{print $1}')"

if [[ -e "$DEST" ]]; then
  [[ -f "$DEST" ]] || { echo "Destination exists but is not a regular file: $DEST" >&2; exit 1; }
  DEST_SHA="$(sha256sum "$DEST" | awk '{print $1}')"
  if [[ "$DEST_SHA" == "$SOURCE_SHA" ]]; then
    echo "Learning Thor migration source is already staged."
    echo "Path:   $DEST"
    echo "SHA256: $DEST_SHA"
    exit 0
  fi
  echo "Refusing to overwrite an existing migration source with different bytes:" >&2
  echo "  destination: $DEST" >&2
  echo "  existing:    $DEST_SHA" >&2
  echo "  requested:   $SOURCE_SHA" >&2
  echo "Move/archive the old source explicitly before staging a different corpus." >&2
  exit 1
fi

TMP="$(mktemp "$DEST_ROOT/.learning-thor-stage.XXXXXX")"
cleanup() {
  rm -f -- "$TMP"
}
trap cleanup EXIT

cp -- "$SOURCE" "$TMP"
chmod 0644 "$TMP"
COPIED_SHA="$(sha256sum "$TMP" | awk '{print $1}')"
if [[ "$COPIED_SHA" != "$SOURCE_SHA" ]]; then
  echo "Hash mismatch after staging copy; refusing promotion." >&2
  echo "  source: $SOURCE_SHA" >&2
  echo "  copied: $COPIED_SHA" >&2
  exit 1
fi

mv -- "$TMP" "$DEST"
trap - EXIT

echo "Learning Thor migration source staged."
echo "Path:   $DEST"
echo "SHA256: $SOURCE_SHA"
echo
echo "Next: open Master System → Migrations, choose Discover sources, then"
echo "preview the recognized Learning Thor package before creating a plan."
echo
echo "Note: this ZIP is not the current completeness boundary."
echo "Validate docs/migrations/source-audit/LT_FORENSIC_SWEEP_02_SOURCE_INVENTORY_LOCK.json"
echo "before claiming current-source migration coverage."
