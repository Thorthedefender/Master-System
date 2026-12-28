"""Exercise the actual deployment function with a fake Docker interface."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "ops/auto-update/deploy-main.sh"

class PinnedImageTests(unittest.TestCase):
    def call(self, mode, *, mismatch=False, missing=False, up_failure=False):
        script = SCRIPT.read_text()
        start = script.index("deploy_stack(){")
        end = script.index("\ncheckout_ready(){", start)
        fn = script[start:end]
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / "commands"
            env = {**os.environ, "MOCK_LOG": str(log), "MODE": mode,
                   "MISMATCH": str(int(mismatch)), "MISSING": str(int(missing)),
                   "UP_FAILURE": str(int(up_failure))}
            harness = r'''
set -euo pipefail
PROJECT=msc
REMOTE_RUNNING=false
PUBLIC_EDGE_RUNNING=false
CORE_SERVICES=(master-system msc-ingest-node msc-receipt-sandbox msc-secure-connector)
declare -A PREVIOUS_IMAGES TARGET_IMAGES
for service in "${CORE_SERVICES[@]}"; do
  PREVIOUS_IMAGES[$service]="old-$service"
  TARGET_IMAGES[$service]="new-$service"
done
if [[ "$MISSING" == 1 ]]; then unset 'PREVIOUS_IMAGES[master-system]'; fi
mock_compose(){
  printf 'compose %s\n' "$*" >>"$MOCK_LOG"
  if [[ "$1" == up ]]; then
    [[ "$UP_FAILURE" == 0 ]]
  elif [[ "$1" == ps ]]; then
    printf 'cid-%s\n' "$3"
  else
    return 1
  fi
}
compose=(mock_compose)
docker(){
  printf 'docker %s\n' "$*" >>"$MOCK_LOG"
  if [[ "$1" == image && "$2" == tag ]]; then
    return 0
  elif [[ "$1" == inspect ]]; then
    local service="${4#cid-}"
    if [[ "$MISMATCH" == 1 ]]; then
      echo wrong-image
    elif [[ "$MODE" == rollback ]]; then
      echo "old-$service"
    else
      echo "new-$service"
    fi
  else
    return 1
  fi
}
'''
            proc = subprocess.run(["bash", "-c", harness + fn + '\nif deploy_stack "$MODE"; then exit 0; else exit 1; fi\n'],
                                  env=env, capture_output=True, text=True, timeout=10)
            return proc, log.read_text() if log.exists() else ""

    def test_target_uses_prebuilt_images_without_rebuilding(self):
        result, log = self.call("target")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("docker image tag new-master-system msc-master-system:latest", log)
        self.assertIn("compose up -d --no-build --pull never --force-recreate", log)
        self.assertNotIn("docker image tag old-", log)

    def test_rollback_uses_pinned_old_image_ids(self):
        result, log = self.call("rollback")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("docker image tag old-master-system msc-master-system:latest", log)
        self.assertIn("docker image tag old-msc-secure-connector", log)
        self.assertNotIn("docker image tag new-", log)

    def test_container_identity_mismatch_fails(self):
        result, _ = self.call("rollback", mismatch=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Container image identity mismatch", result.stderr)

    def test_missing_pin_refuses_to_start_rollback(self):
        result, log = self.call("rollback", missing=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("compose up", log)

    def test_compose_failure_is_not_reported_success(self):
        result, log = self.call("target", up_failure=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("docker inspect", log)

    def test_prebuild_resolves_isolated_build_tags(self):
        script = SCRIPT.read_text()
        self.assertIn('stage_project="$PROJECT-preflight-$$"', script)
        self.assertIn('docker image inspect --format', script)
        self.assertIn('legacy_relational_probe "$master_image"', script)
        self.assertNotIn('"${staged[@]}" images -q', script)

if __name__ == "__main__":
    unittest.main()
