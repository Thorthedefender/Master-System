#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="${SCRIPT_DIR}/compose.yml"
ENV_FILE="${MSC_ENV_FILE:-${SCRIPT_DIR}/.env}"
ENABLE_REMOTE=false
VALIDATE_ONLY=false

for arg in "$@"; do
  case "$arg" in
    --remote) ENABLE_REMOTE=true ;;
    --validate-only) VALIDATE_ONLY=true ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

need() {
  command -v "$1" >/dev/null 2>&1 || { echo "Required command not found: $1" >&2; exit 1; }
}
need docker

docker compose version >/dev/null 2>&1 || { echo "Docker Compose v2 is required (docker compose)." >&2; exit 1; }

if [[ ! -f "$ENV_FILE" ]]; then
  if $VALIDATE_ONLY; then
    ENV_FILE="${SCRIPT_DIR}/.env.example"
  else
    echo "Missing ${ENV_FILE}. Copy .env.example to .env and edit it first." >&2
    exit 1
  fi
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

MSC_DATA_ROOT="${MSC_DATA_ROOT:-/mnt/user/appdata/msc}"
MSC_DROP_ROOT="${MSC_DROP_ROOT:-/mnt/user/msc/drop}"
MSC_LAN_PORT="${MSC_LAN_PORT:-8010}"
MSC_LAN_BIND_IP="${MSC_LAN_BIND_IP:-0.0.0.0}"
compose=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")
"${compose[@]}" config >/dev/null

echo "MSC Unraid compose validated."
echo "Persistent state root: $MSC_DATA_ROOT"
echo "Ingest drop root:     $MSC_DROP_ROOT"

if $VALIDATE_ONLY; then
  echo "Validate-only mode: no directories or containers were changed."
  exit 0
fi

mkdir -p \
  "$MSC_DATA_ROOT/master" \
  "$MSC_DATA_ROOT/update-state" \
  "$MSC_DATA_ROOT/update-cache" \
  "$MSC_DATA_ROOT/ingest/staging" \
  "$MSC_DATA_ROOT/ingest/data" \
  "$MSC_DATA_ROOT/receipt-sandbox" \
  "$MSC_DATA_ROOT/tailscale" \
  "$MSC_DROP_ROOT"

"${compose[@]}" up -d --build master-system

# Verify health from inside the runtime so validation does not depend on curl,
# wget, or a particular host bind address being available on Unraid.
healthy=false
for _ in $(seq 1 30); do
  if "${compose[@]}" exec -T master-system python -c \
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3).read()" \
    >/dev/null 2>&1; then
    healthy=true
    break
  fi
  sleep 2
done

if [[ "$healthy" != true ]]; then
  echo "MSC runtime did not become healthy." >&2
  "${compose[@]}" ps >&2 || true
  exit 1
fi

if $ENABLE_REMOTE; then
  if [[ -z "${TS_AUTHKEY:-}" && ! -s "$MSC_DATA_ROOT/tailscale/tailscaled.state" ]]; then
    echo "Remote profile needs a first-join TS_AUTHKEY or existing persisted Tailscale state." >&2
    exit 1
  fi
  "${compose[@]}" --profile remote up -d msc-remote-access
  echo "Remote profile started. Verify the node in your Tailscale admin console before removing TS_AUTHKEY from .env."
fi

if [[ "$MSC_LAN_BIND_IP" == "0.0.0.0" ]]; then
  echo "LAN: http://<UNRAID-LAN-IP>:${MSC_LAN_PORT}/msc"
else
  echo "LAN: http://${MSC_LAN_BIND_IP}:${MSC_LAN_PORT}/msc"
fi
if [[ -n "${MSC_REMOTE_ACCESS_URL:-}" ]]; then
  echo "Remote: ${MSC_REMOTE_ACCESS_URL}"
fi

echo "MSC is healthy. No router port-forward is required or configured by this script."
