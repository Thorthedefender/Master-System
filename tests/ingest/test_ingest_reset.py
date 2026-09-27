import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "ops" / "maintenance" / "msc_ingest_reset.py"
SHELL_ALIAS = REPO_ROOT / "deploy" / "unraid" / "ingest-reset.sh"


class LegacyIngestResetCompatibilityTests(unittest.TestCase):
    def test_preview_delegates_to_canonical_reset_plan_without_mutation(self):
        with tempfile.TemporaryDirectory(prefix="msc-reset-compat-") as td:
            root = Path(td) / "msc"
            ingest_data = root / "ingest" / "data"
            ingest_data.mkdir(parents=True)
            marker = ingest_data / "preserve-during-preview.bin"
            marker.write_bytes(b"preview-must-not-mutate")

            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--data-root", str(root)],
                cwd=str(REPO_ROOT),
                text=True,
                capture_output=True,
                timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["applied"])
            self.assertTrue(payload["compatibility_entrypoint"])
            self.assertEqual(
                payload["canonical_helper"],
                "ops/maintenance/reset_ingest_state.py",
            )
            self.assertEqual(payload["schema"], "MSC-INGEST-RESET-PLAN-1.0")
            self.assertTrue(marker.is_file())
            self.assertEqual(marker.read_bytes(), b"preview-must-not-mutate")

    def test_apply_still_requires_canonical_confirmation_phrase(self):
        with tempfile.TemporaryDirectory(prefix="msc-reset-compat-") as td:
            root = Path(td) / "msc"
            (root / "ingest" / "data").mkdir(parents=True)

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--data-root",
                    str(root),
                    "--apply",
                    "--confirm",
                    "WRONG",
                ],
                cwd=str(REPO_ROOT),
                text=True,
                capture_output=True,
                timeout=20,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("RESET-INGEST", result.stdout + result.stderr)

    def test_weaker_keep_receipt_mode_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="msc-reset-compat-") as td:
            root = Path(td) / "msc"
            (root / "ingest" / "data").mkdir(parents=True)

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--data-root",
                    str(root),
                    "--keep-receipt-sandbox",
                ],
                cwd=str(REPO_ROOT),
                text=True,
                capture_output=True,
                timeout=20,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(
                "not supported by the canonical clean reset",
                result.stdout + result.stderr,
            )

    def test_shell_alias_executes_canonical_reset_command(self):
        text = SHELL_ALIAS.read_text(encoding="utf-8")
        self.assertIn("compatibility alias", text)
        self.assertIn('exec "$SCRIPT_DIR/reset-ingest.sh" "$@"', text)
        self.assertNotIn("msc_ingest_reset.py", text)


if __name__ == "__main__":
    unittest.main()
