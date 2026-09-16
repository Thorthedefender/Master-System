#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="${SCRIPT_DIR}/compose.yml"
ENV_FILE="${MSC_ENV_FILE:-${SCRIPT_DIR}/.env}"
ENABLE_TAILSCALE=false
ENABLE_PUBLIC_EDGE=false
VALIDATE_ONLY=false

for arg in "$@"; do
  case "$arg" in
    --remote) ENABLE_TAILSCALE=true ;;
    --public-edge) ENABLE_PUBLIC_EDGE=true ;;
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

if $VALIDATE_ONLY; then
  "${compose[@]}" config >/dev/null
  echo "MSC Unraid compose validated."
  echo "Validate-only mode: no directories, secrets, ownership, or containers were changed."
  exit 0
fi

# The Connector's internal admin token is host-local secret material. Generate
# it on first boot if the untracked .env intentionally left it blank.
if [[ -z "${MSC_CONNECTOR_INTERNAL_TOKEN:-}" ]]; then
  token="$(dd if=/dev/urandom bs=32 count=1 2>/dev/null | od -An -tx1 | tr -d ' \n')"
  if [[ ${#token} -lt 64 ]]; then
    echo "Unable to generate Connector internal token." >&2
    exit 1
  fi
  if grep -q '^MSC_CONNECTOR_INTERNAL_TOKEN=' "$ENV_FILE"; then
    sed -i "s|^MSC_CONNECTOR_INTERNAL_TOKEN=.*$|MSC_CONNECTOR_INTERNAL_TOKEN=${token}|" "$ENV_FILE"
  else
    printf '\nMSC_CONNECTOR_INTERNAL_TOKEN=%s\n' "$token" >> "$ENV_FILE"
  fi
  export MSC_CONNECTOR_INTERNAL_TOKEN="$token"
  chmod 600 "$ENV_FILE" 2>/dev/null || true
  echo "Generated Connector internal token in the local .env."
fi

"${compose[@]}" config >/dev/null

echo "MSC Unraid compose validated."
echo "Persistent state root: $MSC_DATA_ROOT"
echo "Ingest drop root:     $MSC_DROP_ROOT"

mkdir -p \
  "$MSC_DATA_ROOT/master" \
  "$MSC_DATA_ROOT/update-state" \
  "$MSC_DATA_ROOT/update-cache" \
  "$MSC_DATA_ROOT/ingest/staging" \
  "$MSC_DATA_ROOT/ingest/data" \
  "$MSC_DATA_ROOT/receipt-sandbox" \
  "$MSC_DATA_ROOT/connector" \
  "$MSC_DATA_ROOT/caddy/data" \
  "$MSC_DATA_ROOT/caddy/config" \
  "$MSC_DATA_ROOT/tailscale" \
  "$MSC_DROP_ROOT"

# Secure Connector runs as a dedicated non-root UID. Explicitly prepare only
# its isolated state directory; do not loosen permissions on the rest of MSC.
chown -R 11001:11001 "$MSC_DATA_ROOT/connector"
chmod 700 "$MSC_DATA_ROOT/connector"

"${compose[@]}" up -d --build master-system msc-secure-connector

master_healthy=false
connector_healthy=false
for _ in $(seq 1 40); do
  if ! $master_healthy && "${compose[@]}" exec -T master-system python -c \
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3).read()" \
    >/dev/null 2>&1; then
    master_healthy=true
  fi
  if ! $connector_healthy && "${compose[@]}" exec -T msc-secure-connector python -c \
    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8443/health',timeout=3).read()" \
    >/dev/null 2>&1; then
    connector_healthy=true
  fi
  if $master_healthy && $connector_healthy; then break; fi
  sleep 2
done

if [[ "$master_healthy" != true || "$connector_healthy" != true ]]; then
  echo "MSC runtime or Secure Connector did not become healthy." >&2
  "${compose[@]}" ps >&2 || true
  exit 1
fi

if $ENABLE_PUBLIC_EDGE; then
  if [[ "${MSC_REMOTE_PUBLIC:-false}" != "true" ]]; then
    echo "Refusing public edge: set MSC_REMOTE_PUBLIC=true explicitly after LAN device enrollment is proven." >&2
    exit 1
  fi
  if [[ -z "${MSC_PUBLIC_HOSTNAME:-}" || "${MSC_PUBLIC_HOSTNAME}" == "msc.example.com" ]]; then
    echo "Set MSC_PUBLIC_HOSTNAME to the real DNS name before enabling the public HTTPS edge." >&2
    exit 1
  fi
  "${compose[@]}" --profile public-edge up -d msc-public-edge
  echo "Direct HTTPS edge started for ${MSC_PUBLIC_HOSTNAME}."
  echo "DNS and router/NAT forwarding are intentionally not modified by this script."
fi

if $ENABLE_TAILSCALE; then
  if [[ -z "${TS_AUTHKEY:-}" && ! -s "$MSC_DATA_ROOT/tailscale/tailscaled.state" ]]; then
    echo "Tailscale profile needs a first-join TS_AUTHKEY or existing persisted state." >&2
    exit 1
  fi
  "${compose[@]}" --profile remote up -d msc-remote-access
  echo "Optional Tailscale profile started."
fi

if [[ "$MSC_LAN_BIND_IP" == "0.0.0.0" ]]; then
  echo "LAN Connector: http://<UNRAID-LAN-IP>:${MSC_LAN_PORT}/msc"
else
  echo "LAN Connector: http://${MSC_LAN_BIND_IP}:${MSC_LAN_PORT}/msc"
fi
if $ENABLE_PUBLIC_EDGE; then
  echo "Remote Connector: https://${MSC_PUBLIC_HOSTNAME}/msc"
elif [[ -n "${MSC_REMOTE_ACCESS_URL:-}" ]]; then
  echo "Configured remote target: ${MSC_REMOTE_ACCESS_URL}"
fi

echo "MSC + Secure Connector are healthy. Device enrollment is required before /msc can be opened through the Connector."
