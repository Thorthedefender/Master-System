#!/usr/bin/env bash
set -euo pipefail

platform=""
version=""
artifact_path=""
sha256_path=""
signature_path=""
cache_root="\${MSC_UPDATE_CACHE_DIR:-\${MSC_DATA_ROOT:-/mnt/user/appdata/msc}/update-cache}"
validate_only=false

usage() {
  cat <<'EOF'
Usage:
  stage-client-artifact.sh --platform desktop|android --version VERSION \
    --artifact PATH --sha256 PATH [--signature PATH] [--cache-root PATH] [--validate-only]
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --platform) platform="\${2:-}"; shift 2 ;;
    --version) version="\${2:-}"; shift 2 ;;
    --artifact) artifact_path="\${2:-}"; shift 2 ;;
    --sha256) sha256_path="\${2:-}"; shift 2 ;;
    --signature) signature_path="\${2:-}"; shift 2 ;;
    --cache-root) cache_root="\${2:-}"; shift 2 ;;
    --validate-only) validate_only=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 2 ;;
  esac
done

case "$platform" in
  desktop) extension=".exe" ;;
  android) extension=".apk" ;;
  *) echo "--platform must be desktop or android" >&2; exit 2 ;;
esac

[[ -n "$version" ]] || { echo "--version is required" >&2; exit 2; }
[[ -f "$artifact_path" ]] || { echo "Artifact not found: $artifact_path" >&2; exit 1; }
[[ -f "$sha256_path" ]] || { echo "Checksum file not found: $sha256_path" >&2; exit 1; }
if [[ -n "$signature_path" && ! -f "$signature_path" ]]; then
  echo "Signature report not found: $signature_path" >&2
  exit 1
fi

expected="$(awk 'NR==1 {print tolower($1)}' "$sha256_path")"
[[ "$expected" =~ ^[0-9a-f]{64}$ ]] || { echo "Invalid SHA-256 metadata" >&2; exit 1; }
actual="$(sha256sum "$artifact_path" | awk '{print tolower($1)}')"
[[ "$actual" == "$expected" ]] || {
  echo "Artifact checksum mismatch. Expected $expected, got $actual" >&2
  exit 1
}

size_bytes="$(stat -c '%s' "$artifact_path")"
canonical_name="MSC-Control-Center-\${version}\${extension}"
target_dir="\${cache_root%/}/\${platform}"
target_path="\${target_dir}/\${canonical_name}"
latest_path="\${target_dir}/latest.json"

if $validate_only; then
  echo "Client artifact staging preflight OK."
  echo "Platform: $platform"
  echo "Version: $version"
  echo "SHA-256: $actual"
  echo "Cache root: $cache_root"
  exit 0
fi

mkdir -p "$target_dir"
tmp_artifact="\${target_path}.tmp.$$"
tmp_metadata="\${latest_path}.tmp.$$"
trap 'rm -f "$tmp_artifact" "$tmp_metadata"' EXIT

cp "$artifact_path" "$tmp_artifact"
copied="$(sha256sum "$tmp_artifact" | awk '{print tolower($1)}')"
[[ "$copied" == "$actual" ]] || {
  echo "Checksum changed while staging artifact" >&2
  exit 1
}
mv -f "$tmp_artifact" "$target_path"

signature_json="null"
if [[ -n "$signature_path" ]]; then
  cp "$signature_path" "\${target_dir}/signature.txt"
  signature_json='"signature.txt"'
fi

staged_at="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
cat > "$tmp_metadata" <<EOF
{
  "schema": "MSC-CLIENT-UPDATE-1.0",
  "platform": "$platform",
  "version": "$version",
  "filename": "$canonical_name",
  "sha256": "$actual",
  "size_bytes": $size_bytes,
  "staged_at_utc": "$staged_at",
  "signature_report": $signature_json,
  "download_path": "/api/update/download/$platform",
  "prompted_install": true,
  "source": "github-actions-artifact"
}
EOF

mv -f "$tmp_metadata" "$latest_path"
chmod 0644 "$target_path" "$latest_path"
if [[ "$signature_json" != "null" ]]; then
  chmod 0644 "\${target_dir}/signature.txt"
fi
trap - EXIT

echo "Staged $platform client $version"
echo "Artifact: $target_path"
echo "Metadata: $latest_path"
