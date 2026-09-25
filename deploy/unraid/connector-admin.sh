#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${MSC_ENV_FILE:-${SCRIPT_DIR}/.env}"
COMPOSE_FILE="${SCRIPT_DIR}/compose.yml"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE. Run bootstrap.sh first." >&2
  exit 1
fi

action="${1:-}"
shift || true
case "$action" in
  issue)
    role="${1:-owner_admin}"
    label="${2:-MSC owner device}"
    extra=( -e MSC_ADMIN_ROLE="$role" -e MSC_ADMIN_LABEL="$label" )
    ;;
  list)
    extra=()
    ;;
  approve)
    [[ -n "${1:-}" ]] || { echo "Usage: $0 approve DEVICE_ID [ROLE]" >&2; exit 2; }
    device_id="$1"; role="${2:-owner_admin}"
    extra=( -e MSC_ADMIN_DEVICE_ID="$device_id" -e MSC_ADMIN_ROLE="$role" )
    ;;
  revoke)
    [[ -n "${1:-}" ]] || { echo "Usage: $0 revoke DEVICE_ID" >&2; exit 2; }
    extra=( -e MSC_ADMIN_DEVICE_ID="$1" )
    ;;
  bind-person)
    [[ -n "${1:-}" && -n "${2:-}" ]] || { echo "Usage: $0 bind-person DEVICE_ID PERSON_ID" >&2; exit 2; }
    extra=( -e MSC_ADMIN_DEVICE_ID="$1" -e MSC_ADMIN_PERSON_ID="$2" )
    ;;
  clear-person)
    [[ -n "${1:-}" ]] || { echo "Usage: $0 clear-person DEVICE_ID" >&2; exit 2; }
    extra=( -e MSC_ADMIN_DEVICE_ID="$1" )
    ;;
  *)
    cat >&2 <<EOF
Usage:
  $0 issue [owner_admin|owner_mobile|viewer] [label]
  $0 list
  $0 approve DEVICE_ID [owner_admin|owner_mobile|viewer]
  $0 revoke DEVICE_ID
  $0 bind-person DEVICE_ID PERSON_ID
  $0 clear-person DEVICE_ID
EOF
    exit 2
    ;;
esac

compose=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")
"${compose[@]}" exec -T -e MSC_ADMIN_ACTION="$action" "${extra[@]}" msc-secure-connector python - <<'PY'
import json, os, urllib.error, urllib.request

action = os.environ['MSC_ADMIN_ACTION']
base = 'http://127.0.0.1:8443'
token = os.environ.get('MSC_CONNECTOR_INTERNAL_TOKEN', '')
if not token:
    raise SystemExit('Connector internal token is not available inside the container')

if action == 'issue':
    path = '/internal/enrollments'; method = 'POST'
    body = {'label': os.environ.get('MSC_ADMIN_LABEL', 'MSC owner device'),
            'requested_role': os.environ.get('MSC_ADMIN_ROLE', 'owner_admin')}
elif action == 'list':
    path = '/internal/status'; method = 'GET'; body = None
elif action == 'approve':
    did = os.environ['MSC_ADMIN_DEVICE_ID']; path = f'/internal/devices/{did}/approve'; method = 'POST'
    body = {'role': os.environ.get('MSC_ADMIN_ROLE', 'owner_admin')}
elif action == 'revoke':
    did = os.environ['MSC_ADMIN_DEVICE_ID']; path = f'/internal/devices/{did}/revoke'; method = 'POST'; body = {}
elif action == 'bind-person':
    did = os.environ['MSC_ADMIN_DEVICE_ID']; path = f'/internal/devices/{did}/bind-person'; method = 'POST'
    body = {'person_id': os.environ['MSC_ADMIN_PERSON_ID']}
elif action == 'clear-person':
    did = os.environ['MSC_ADMIN_DEVICE_ID']; path = f'/internal/devices/{did}/clear-person'; method = 'POST'; body = {}
else:
    raise SystemExit('unsupported action')

raw = None if body is None else json.dumps(body).encode()
request = urllib.request.Request(base + path, data=raw, method=method,
    headers={'Accept':'application/json','Content-Type':'application/json','X-MSC-Internal-Token':token})
try:
    with urllib.request.urlopen(request, timeout=5) as response:
        print(response.read().decode())
except urllib.error.HTTPError as exc:
    print(exc.read().decode(), file=__import__('sys').stderr)
    raise SystemExit(exc.code)
PY
