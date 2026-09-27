#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DEFAULT_ROOT="$(cd "$SCRIPT_DIR/../.." 2>/dev/null && pwd || true)"
ROOT="${MSC_DEPLOY_ROOT:-$DEFAULT_ROOT}"
BASELINE_SHA="${MSC_INSTALLED_BASELINE_SHA:-}"
REMOTE_URL="${MSC_UPDATE_REMOTE_URL:-https://github.com/Thorthedefender/Master-System.git}"
VALIDATE_ONLY=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --root) ROOT="${2:-}"; shift 2 ;;
    --baseline-sha) BASELINE_SHA="${2:-}"; shift 2 ;;
    --remote-url) REMOTE_URL="${2:-}"; shift 2 ;;
    --validate-only) VALIDATE_ONLY=true; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

need(){ command -v "$1" >/dev/null 2>&1 || { echo "Required command not found: $1" >&2; exit 1; }; }
need git

git_root(){
  git -c safe.directory="$ROOT" -C "$ROOT" "$@"
}

configure_git_ssh(){
  if [[ "$REMOTE_URL" == git@* || "$REMOTE_URL" == ssh://* ]]; then
    local command="${MSC_UPDATE_GIT_SSH_COMMAND:-${GIT_SSH_COMMAND:-ssh}}"
    if [[ "$command" != *"UpdateHostKeys="* ]]; then
      command="$command -o UpdateHostKeys=no"
    fi
    export GIT_SSH_COMMAND="$command"
  fi
}

if $VALIDATE_ONLY; then
  bash -n "$0"
  echo "MSC updater bootstrap syntax/preflight loaded successfully."
  echo "No Git metadata, credentials, files, or runtime state were changed."
  exit 0
fi

if [[ -z "$ROOT" || ! -d "$ROOT" ]]; then
  echo "Deployment root does not exist. Pass --root /path/to/MSC or set MSC_DEPLOY_ROOT." >&2
  exit 1
fi
ROOT="$(cd "$ROOT" && pwd)"
configure_git_ssh

if [[ -d "$ROOT/.git" ]]; then
  if git_root rev-parse --verify HEAD >/dev/null 2>&1; then
    echo "Deployment root is already a Git checkout: $ROOT"
    echo "HEAD: $(git_root rev-parse HEAD)"
    if git_root remote get-url origin >/dev/null 2>&1; then
      echo "origin: $(git_root remote get-url origin)"
    fi
    exit 0
  fi

  refs="$(git_root for-each-ref --format='%(refname)' refs/heads refs/tags 2>/dev/null || true)"
  if [[ -n "$refs" ]]; then
    echo "Git metadata exists but HEAD is invalid and repository refs are present; refusing automatic repair." >&2
    echo "Inspect $ROOT/.git manually before retrying updater bootstrap." >&2
    exit 1
  fi
  echo "Incomplete Git metadata detected at $ROOT/.git; rebuilding updater metadata."
  rm -rf "$ROOT/.git"
fi

if [[ -z "$BASELINE_SHA" && -f "$ROOT/INSTALL-UNRAID.txt" ]]; then
  BASELINE_SHA="$(sed -nE 's/^Source baseline: main @ ([0-9a-fA-F]{40})$/\1/p' "$ROOT/INSTALL-UNRAID.txt" | head -n 1)"
fi
if [[ ! "$BASELINE_SHA" =~ ^[0-9a-fA-F]{40}$ ]]; then
  echo "Cannot establish the installed source baseline." >&2
  echo "Pass --baseline-sha <40-char commit> or set MSC_INSTALLED_BASELINE_SHA." >&2
  exit 1
fi
if [[ -z "$REMOTE_URL" ]]; then
  echo "MSC_UPDATE_REMOTE_URL / --remote-url is required." >&2
  exit 1
fi

created_git=false
cleanup_on_failure(){
  code=$?
  if [[ $code -ne 0 && "$created_git" == true && -d "$ROOT/.git" ]]; then
    rm -rf "$ROOT/.git"
    echo "Updater bootstrap failed; temporary Git metadata was removed." >&2
  fi
  exit "$code"
}
trap cleanup_on_failure EXIT

cd "$ROOT"
git_root init -q
created_git=true
git_root config core.fileMode false
git_root remote add origin "$REMOTE_URL"

# Package-only and host-local files are intentionally outside the tracked tree.
mkdir -p .git/info
cat >>.git/info/exclude <<'EOF'
/deploy/unraid/.env
/runtime/
/INSTALL-UNRAID.txt
/SHA256SUMS.txt
/SOURCE-COMMIT.txt
EOF

echo "Fetching private MSC update refs from origin..."
if ! git_root fetch --prune origin main deploy-approved; then
  cat >&2 <<EOF
Unable to read the MSC repository from:
  $REMOTE_URL

The package install itself is intact. Configure read-only Git credentials for
the private repository (credential helper, SSH deploy key, or equivalent),
then run updater-bootstrap.sh again. No credential is stored by this script.
EOF
  exit 1
fi

git_root cat-file -e "${BASELINE_SHA}^{commit}" 2>/dev/null || {
  echo "Installed baseline commit is not available from the configured repository: $BASELINE_SHA" >&2
  exit 1
}
git_root merge-base --is-ancestor "$BASELINE_SHA" origin/main || {
  echo "Installed baseline is not an ancestor of origin/main; refusing conversion." >&2
  exit 1
}

# Populate the index from the known package baseline without overwriting files.
git_root reset --mixed "$BASELINE_SHA" >/dev/null
dirty="$(git_root status --porcelain --untracked-files=all)"
if [[ -n "$dirty" ]]; then
  echo "Package contents do not match the claimed baseline; updater bootstrap refused." >&2
  echo "$dirty" >&2
  exit 1
fi

git_root checkout -q -B main "$BASELINE_SHA"
git_root branch --set-upstream-to=origin/main main >/dev/null 2>&1 || true
[[ "$(git_root rev-parse HEAD)" == "$BASELINE_SHA" ]] || { echo "Git bootstrap HEAD mismatch." >&2; exit 1; }
[[ -z "$(git_root status --porcelain --untracked-files=all)" ]] || { echo "Git bootstrap did not finish cleanly." >&2; exit 1; }

APPROVED_SHA="$(git_root rev-parse origin/deploy-approved)"
trap - EXIT
created_git=false

echo "MSC updater bootstrap complete."
echo "Installed baseline: $BASELINE_SHA"
echo "CI-approved ref:   $APPROVED_SHA"
echo "Deployment root:   $ROOT"
echo "Next updater check: $ROOT/deploy/unraid/update-check.sh"
