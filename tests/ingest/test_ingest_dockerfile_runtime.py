import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
DOCKERFILE = REPO_ROOT / "docker" / "msc-ingest" / "Dockerfile"


class IngestDockerfileRuntimeTests(unittest.TestCase):
    def test_all_ingest_runtime_modules_are_copied_into_image(self):
        dockerfile = DOCKERFILE.read_text(encoding="utf-8")
        copied = set(
            re.findall(
                r"^COPY\s+services/ingest/(msc_[A-Za-z0-9_]+\.py)\s+\./",
                dockerfile,
                flags=re.MULTILINE,
            )
        )
        modules = {path.name for path in INGEST_DIR.glob("msc_*.py")}
        self.assertEqual(
            modules,
            copied,
            msg=f"MSC ingest Docker image module mismatch; missing={sorted(modules-copied)} extra={sorted(copied-modules)}",
        )


if __name__ == "__main__":
    unittest.main()
