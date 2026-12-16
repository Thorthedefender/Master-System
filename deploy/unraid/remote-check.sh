#!/usr/bin/env bash
# Verify the real hostname and certificate against the local published edge.
# This deliberately does not claim WAN reachability or use insecure TLS.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $# == 0 ]] || { echo "Usage: bash remote-check.sh" >&2; exit 2; }
source ./direct-common.sh
direct_load
direct_no_overlay
edge_id=$("${compose[@]}" ps --status running -q msc-public-edge)
[[ -n "$edge_id" ]] || { echo "Direct HTTPS edge is not running" >&2; exit 1; }
probe() {
  curl -q --noproxy '*' --proto '=https' --connect-timeout 4 --max-time 8 --max-filesize 65536 \
    --connect-to "$host:443:127.0.0.1:$https_port" --silent --show-error "$@"
}
metadata=$(probe --fail "https://$host/api/connector/meta")
printf '%s' "$metadata" | "${compose[@]}" exec -T msc-secure-connector python -c '
import json,sys
m=json.load(sys.stdin)
if not (m.get("schema")=="MSC-SECURE-CONNECTOR-1.0" and m.get("auth_schema")=="MSC-DEVICE-AUTH-1.0" and m.get("device_authentication")=="required" and m.get("remote_edge") is True and m.get("remote_transport")=="public-https" and m.get("remote_enrollment_allowed") is False):
    sys.exit("Direct HTTPS Connector boundary invalid")
'
for spec in "/internal/status:404" "/api/connector/me:401" "/msc:401"; do
  path="${spec%:*}"; expected="${spec##*:}"
  status=$(probe -o /dev/null -w '%{http_code}' "https://$host$path")
  [[ "$status" == "$expected" ]] || { echo "Unexpected unauthenticated response: $path" >&2; exit 1; }
done
status=$(probe -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' --data '{}' "https://$host/api/connector/enroll/request")
[[ "$status" == 403 ]] || { echo "Remote enrollment denial not verified" >&2; exit 1; }
echo "Direct TLS certificate and Connector boundary checks passed."
printf 'MSC server URL: https://%s/msc\n' "$host"
echo "Local checks only. On an enrolled phone, disable Wi-Fi and connect with no VPN; verify device authentication and permitted operations."
