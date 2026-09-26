import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "ops" / "auto-update" / "deploy-main.sh"


class UnraidUpdaterPortabilityTests(unittest.TestCase):
    def test_connector_continuity_does_not_require_host_python(self):
        text = DEPLOY.read_text(encoding="utf-8")
        start = text.index("connector_continuity_ok(){")
        end = text.index("\n}\n\nreadiness_ok(){", start) + 2
        block = text[start:end]

        self.assertNotIn('python - "$before" "$after"', block)
        self.assertIn('"${compose[@]}" exec -T msc-secure-connector python -c', block)


if __name__ == "__main__":
    unittest.main()
