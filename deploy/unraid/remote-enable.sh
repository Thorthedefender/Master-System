#!/usr/bin/env bash
# Owner-enabled direct public HTTPS, without a VPN, relay or core rebuild.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $# == 0 ]] || { echo "Usage: bash remote-enable.sh" >&2; exit 2; }
source ./direct-common.sh
direct_load
"${compose[@]}" config --quiet
direct_no_overlay
"${compose[@]}" exec -T master-system python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=4).read()" >/dev/null
# Compare configured secret to the running Connector without printing or passing the secret as an argument.
expected=$(printf '%s' "$MSC_CONNECTOR_EDGE_TOKEN" | sha256sum)
actual=$("${compose[@]}" exec -T msc-secure-connector python -c '
import hashlib,json,os,sys,urllib.request
secret=os.environ.get("MSC_CONNECTOR_EDGE_TOKEN","")
if not secret: sys.exit("Running Connector lacks edge token")
req=urllib.request.Request("http://127.0.0.1:8443/api/connector/meta",headers={"X-MSC-Remote-Edge":"public-https","X-MSC-Edge-Token":secret,"X-Forwarded-Proto":"https"})
with urllib.request.urlopen(req,timeout=4) as r: m=json.load(r)
if not (m.get("remote_edge") is True and m.get("remote_transport")=="public-https" and m.get("device_authentication")=="required" and m.get("remote_enrollment_allowed") is False):
    sys.exit("Running Connector is not direct-HTTPS ready")
print(hashlib.sha256(secret.encode()).hexdigest())
')
[[ "$actual" == "${expected%% *}" ]] || { echo "Running Connector edge token differs from .env; apply the approved deployment first" >&2; exit 1; }
edge_id=$("${compose[@]}" ps --status running -q msc-public-edge)
if [[ -n "$edge_id" ]]; then
  exec timeout 30 bash remote-check.sh
fi
mkdir -p "${MSC_DATA_ROOT:-/mnt/user/appdata/msc}/caddy/data" "${MSC_DATA_ROOT:-/mnt/user/appdata/msc}/caddy/config"
started=false
cleanup() {
  rc=$?
  if [[ "$rc" != 0 && "$started" == true ]]; then
    "${compose[@]}" stop msc-public-edge >/dev/null 2>&1 || echo "Public edge cleanup failed; stop it manually" >&2
    echo "Direct activation did not pass; core LAN services and persistent certificate data were left intact." >&2
  fi
}
trap cleanup EXIT
started=true
"${compose[@]}" up -d --no-deps --no-build msc-public-edge
for attempt in {1..15}; do
  if result=$(timeout 30 bash remote-check.sh 2>&1); then
    printf '%s\n' "$result"
    started=false
    exit 0
  fi
  sleep 4
done
echo "Direct HTTPS did not pass local certificate/Connector checks. Check DNS, router forwarding, ISP public IP, and port availability." >&2
exit 1
