#!/usr/bin/env bash
# Sourced by direct HTTPS activation and diagnostics. Host-local settings only.
direct_config() {
  local label
  [[ "${MSC_REMOTE_ACCESS_MODE:-}" == direct-https && "${MSC_REMOTE_PUBLIC:-false}" == true ]] || { echo "Direct HTTPS requires MSC_REMOTE_ACCESS_MODE=direct-https and MSC_REMOTE_PUBLIC=true" >&2; return 1; }
  [[ "${MSC_CONNECTOR_ALLOW_REMOTE_ENROLLMENT:-false}" == false ]] || { echo "Keep remote enrollment disabled" >&2; return 1; }
  host="${MSC_PUBLIC_HOSTNAME:-}"
  [[ ${#host} -le 253 && "$host" =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]([a-z0-9-]{0,61}[a-z0-9])?$ ]] || { echo "Set a real lowercase public DNS hostname (no scheme, path, or port)" >&2; return 1; }
  case "$host" in
    example.com|*.example.com|example.net|*.example.net|example.org|*.example.org|*.example|*.invalid|*.test|*.localhost|*.local|*.internal|*.lan|*.home.arpa|*.ts.net) echo "Use a real public DNS hostname, not a placeholder or overlay address" >&2; return 1 ;;
  esac
  [[ "${MSC_REMOTE_HOSTNAME:-}" == "$host" && "${MSC_REMOTE_ACCESS_URL:-}" == "https://$host/msc" ]] || { echo "Set MSC_REMOTE_HOSTNAME and MSC_REMOTE_ACCESS_URL to the matching direct HTTPS address" >&2; return 1; }
  http_port="${MSC_PUBLIC_HTTP_PORT:-80}"
  https_port="${MSC_PUBLIC_HTTPS_PORT:-443}"
  for label in "$http_port" "$https_port"; do
    [[ "$label" =~ ^[1-9][0-9]{0,4}$ ]] && (( label <= 65535 )) || { echo "Invalid host port" >&2; return 1; }
  done
  [[ "$http_port" != "$https_port" ]] || { echo "HTTP and HTTPS host ports must differ" >&2; return 1; }
  for label in "$http_port" "$https_port"; do
    [[ "$label" != "${MSC_LAN_PORT:-8010}" && "$label" != 8000 && "$label" != 8443 && "$label" != 8085 && "$label" != 8090 ]] || { echo "Public edge port conflicts with a protected MSC service" >&2; return 1; }
  done
}
direct_load() {
  envfile="${MSC_ENV_FILE:-.env}"
  [[ -f "$envfile" ]] || { echo "Missing host-local .env" >&2; return 1; }
  set -a
  source "$envfile"
  set +a
  export MSC_ENV_FILE="$envfile"
  direct_config
  [[ "${MSC_CONNECTOR_EDGE_TOKEN:-}" =~ ^[a-fA-F0-9]{64}$ ]] || { echo "Missing generated edge token; deploy the approved upgrade first" >&2; return 1; }
  for cmd in docker curl timeout sha256sum; do
    command -v "$cmd" >/dev/null || { echo "Required command unavailable: $cmd" >&2; return 1; }
  done
  compose=(docker compose --env-file "$envfile" -p "${MSC_COMPOSE_PROJECT:-msc}" -f compose.yml --profile public-edge --profile remote)
}
direct_no_overlay() {
  local service id
  for service in msc-remote-access msc-private-edge; do
    id=$("${compose[@]}" ps --status running -q "$service") || return 1
    [[ -z "$id" ]] || { echo "Legacy overlay is running; stop it explicitly before direct activation" >&2; return 1; }
  done
}
