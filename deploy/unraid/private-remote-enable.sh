#!/usr/bin/env bash
# Activate the optional private overlay on an already deployed, healthy stack.
# No core rebuild, router changes, public exposure, enrollment or appdata removal.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
envfile="${MSC_ENV_FILE:-.env}"
[[ $# == 0 ]] || { echo "Usage: bash private-remote-enable.sh" >&2; exit 2; }
[[ -f "$envfile" ]] || { echo "Missing host-local .env" >&2; exit 1; }
set -a
source "$envfile"
set +a
export MSC_ENV_FILE="$envfile"
compose=(docker compose --env-file "$envfile" -p "${MSC_COMPOSE_PROJECT:-msc}" -f compose.yml --profile remote --profile public-edge)
[[ "${MSC_REMOTE_ACCESS_MODE:-}" == tailscale && "${MSC_REMOTE_PUBLIC:-false}" == false ]] || { echo "Set MSC_REMOTE_ACCESS_MODE=tailscale and MSC_REMOTE_PUBLIC=false in the existing .env" >&2; exit 1; }
[[ "${MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT:-false}" == false ]] || { echo "Remote enrollment must be disabled" >&2; exit 1; }
[[ "${MSC_CONNECTOR_EDGE_TOKEN:-}" =~ ^[a-fA-F0-9]{64}$ ]] || { echo "Missing generated 64-hex edge token; use the normal approved deployment/bootstrap first" >&2; exit 1; }
command -v docker >/dev/null || { echo "Docker is required" >&2; exit 1; }
command -v timeout >/dev/null || { echo "timeout is required for bounded diagnostics" >&2; exit 1; }
"${compose[@]}" config --quiet
# Do not treat a failed Docker inspection as proof a service is absent.
public_id=$("${compose[@]}" ps --status running -q msc-public-edge)
[[ -z "$public_id" ]] || { echo "Public edge is running; stop it explicitly before private activation" >&2; exit 1; }
"${compose[@]}" exec -T master-system python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=4).read()" >/dev/null
# Prove the currently running Connector supports the private marker and exact
# configured secret before starting either optional service. Do not print it.
"${compose[@]}" exec -T msc-secure-connector python -c '
import json,os,sys,urllib.request
secret=os.environ.get("MSC_CONNECTOR_EDGE_TOKEN","")
if not secret: sys.exit("Running Connector lacks edge token")
req=urllib.request.Request("http://127.0.0.1:8443/api/connector/meta",headers={"X-MSC-Remote-Edge":"private-overlay","X-MSC-Edge-Token":secret,"X-Forwarded-Proto":"https"})
with urllib.request.urlopen(req,timeout=4) as r: m=json.load(r)
if not (m.get("remote_edge") is True and m.get("remote_transport")=="private-overlay" and m.get("device_authentication")=="required" and m.get("remote_enrollment_allowed") is False):
    sys.exit("Running Connector is not private-overlay ready; deploy approved upgrade first")
'
# Both active: verify rather than recreate. A half-running pair is ambiguous;
# leave it untouched and let the operator explicitly stop the optional pair.
remote_id=$("${compose[@]}" ps --status running -q msc-remote-access)
edge_id=$("${compose[@]}" ps --status running -q msc-private-edge)
if [[ -n "$remote_id" && -n "$edge_id" ]]; then
  exec timeout 20 bash private-remote-check.sh
fi
[[ -z "$remote_id" && -z "$edge_id" ]] || { echo "Partial remote stack; inspect or explicitly stop both optional services before retrying" >&2; exit 1; }
state_dir="${MSC_DATA_ROOT:-/mnt/user/appdata/msc}/tailscale"
[[ -n "${TS_AUTHKEY:-}" || -s "$state_dir/tailscaled.state" ]] || { echo "First join requires a host-local TS_AUTHKEY; enable MagicDNS and HTTPS first" >&2; exit 1; }
mkdir -p "$state_dir"
chmod 700 "$state_dir"
# Cleanup is restricted to services this invocation attempted to start.
started=false
cleanup() {
  rc=$?
  if [[ "$rc" != 0 && "$started" == true ]]; then
    "${compose[@]}" stop msc-private-edge msc-remote-access >/dev/null 2>&1 || echo "Optional service cleanup failed; stop the remote pair manually" >&2
    echo "Private activation did not pass; core LAN services and persistent state were left intact." >&2
  fi
}
trap cleanup EXIT
started=true
"${compose[@]}" up -d --no-deps --no-build --force-recreate msc-remote-access msc-private-edge
for attempt in {1..15}; do
  if result=$(timeout 20 bash private-remote-check.sh 2>&1); then
    printf '%s\n' "$result"
    started=false
    echo "Private route enabled. Record the reported HTTPS URL in your existing .env and MSC client. Cellular acceptance is still required."
    exit 0
  fi
  sleep 4
done
echo "Private route did not pass the bounded readiness checks; verify tailnet approval, HTTPS and MagicDNS." >&2
# Do not echo raw container logs or first-join URLs.
exit 1
