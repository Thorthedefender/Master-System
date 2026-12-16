import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "ops" / "auto-update" / "check-main.sh"
DEPLOY = ROOT / "ops" / "auto-update" / "deploy-main.sh"


class UnraidUpdaterLockTests(unittest.TestCase):
    def test_check_main_acquires_lock_and_marks_it_held_for_child_engine(self):
        text = CHECK.read_text(encoding="utf-8")
        self.assertIn('UPDATE_LOCK_FILE="${MSC_UPDATE_LOCK_FILE:-$STATE_ROOT/update.lock}"', text)
        self.assertIn('flock -n 9', text)
        self.assertIn('export MSC_UPDATE_LOCK_HELD=1', text)
        self.assertIn('DEPLOY_ARGS=(--target-sha "$APPROVED_SHA" --recover-unhealthy)', text)
        self.assertIn('MSC_DEPLOY_ROOT="$ROOT" bash "$TARGET_DEPLOY_SCRIPT" "${DEPLOY_ARGS[@]}"', text)

    def test_direct_deploy_refuses_parallel_update(self):
        text = DEPLOY.read_text(encoding="utf-8")
        self.assertIn('if [[ "${MSC_UPDATE_LOCK_HELD:-}" == "1" ]]; then', text)
        self.assertIn('flock -n 9', text)
        self.assertIn('MSC deployment refused: another updater operation is already running.', text)


if __name__ == "__main__":
    unittest.main()
