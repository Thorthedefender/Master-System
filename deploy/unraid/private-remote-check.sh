#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
envfile="${MSC_ENV_FILE:-.env}"
[[ -f "$envfile" ]] || { echo "Missing host-local .env" >&2; exit 1; }
set -a
source "$envfile"
set +a
compose=(docker compose --env-file "$envfile" -p "${MSC_COMPOSE_PROJECT:-msc}" -f compose.yml --profile remote)
[[ "${MSC_REMOTE_ACCESS_MODE:-}" == tailscale && "${MSC_REMOTE_PUBLIC:-false}" == false ]] || { echo "Private remote mode not configured" >&2; exit 1; }
# The public edge must not be running when claiming private-only access.
public_id=$("${compose[@]}" --profile public-edge ps --status running -q msc-public-edge)
[[ -z "$public_id" ]] || { echo "Public edge also running; private-only check held" >&2; exit 1; }
"${compose[@]}" exec -T msc-remote-access wget -qO /dev/null http://127.0.0.1:9002/readyz
dns_name=$("${compose[@]}" exec -T msc-remote-access tailscale status --json | "${compose[@]}" exec -T msc-secure-connector python -c '
import json,sys
s=json.load(sys.stdin)
if s.get("BackendState")!="Running" or not s.get("Self",{}).get("Online"):
    sys.exit("Tailnet node not online")
name=s.get("Self",{}).get("DNSName","").rstrip(".")
if not name.endswith(".ts.net"):
    sys.exit("Tailnet HTTPS DNS name unavailable")
print(name)
')
"${compose[@]}" exec -T msc-remote-access tailscale serve status --json | "${compose[@]}" exec -T msc-secure-connector python -c '
import json,sys,re
s=json.load(sys.stdin)
if any(s.get("AllowFunnel",{}).values()): sys.exit("Public Funnel detected")
web=s.get("Web",{})
if len(web)!=1: sys.exit("Expected one private HTTPS endpoint")
host,conf=next(iter(web.items()))
if not re.fullmatch(r"[a-z0-9.-]+\.ts\.net:443",host) or host!=sys.argv[1]+":443": sys.exit("Unexpected HTTPS hostname")
if s.get("TCP")!={"443":{"HTTPS":True}} or conf.get("Handlers")!={"/":{"Proxy":"http://127.0.0.1:8080"}}:
    sys.exit("Unexpected Serve route")
' "$dns_name"
"${compose[@]}" exec -T msc-remote-access wget -qO- http://127.0.0.1:8080/api/connector/meta | "${compose[@]}" exec -T msc-secure-connector python -c '
import json,sys
m=json.load(sys.stdin)
if not (m.get("remote_edge") is True and m.get("remote_transport")=="private-overlay" and
        m.get("device_authentication")=="required" and m.get("remote_enrollment_allowed") is False):
    sys.exit("Private gateway boundary invalid")
'
for spec in "/internal/status:404" "/api/connector/me:401"; do
  path="${spec%:*}"; expected="${spec##*:}"
  if response=$("${compose[@]}" exec -T msc-remote-access wget -S -O /dev/null "http://127.0.0.1:8080$path" 2>&1); then
    echo "Unexpected unauthenticated success: $path" >&2; exit 1
  fi
  grep -Eq "HTTP/[0-9.]+ $expected([[:space:]]|$)" <<< "$response" || { echo "Unexpected boundary response: $path" >&2; exit 1; }
done
echo "Private gateway and connector boundary checks passed."
printf 'Private MSC URL: https://%s/msc\n' "$dns_name"
echo "Local checks only. Verify the HTTPS URL on an enrolled phone with Wi-Fi OFF."
