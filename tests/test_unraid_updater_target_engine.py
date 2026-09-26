import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "ops" / "auto-update" / "check-main.sh"


class UnraidUpdaterTargetEngineTests(unittest.TestCase):
    def test_pull_checker_executes_deploy_engine_from_approved_commit(self):
        text = CHECK.read_text(encoding="utf-8")
        self.assertIn('git_root show "${APPROVED_SHA}:ops/auto-update/deploy-main.sh"', text)
        self.assertIn('MSC_DEPLOY_ROOT="$ROOT" bash "$TARGET_DEPLOY_SCRIPT" --target-sha "$APPROVED_SHA"', text)
        self.assertNotIn('bash "$SCRIPT_DIR/deploy-main.sh" --target-sha "$APPROVED_SHA"', text)


if __name__ == "__main__":
    unittest.main()
