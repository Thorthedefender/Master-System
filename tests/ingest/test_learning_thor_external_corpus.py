import hashlib
import os
import sys
import unittest
import zipfile
from collections import Counter
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_classifier import classify_artifact
from msc_ingest_package import parse_learning_thor_package, verify_manifest_artifact


class LearningThorExternalCorpusTests(unittest.TestCase):
    @unittest.skipUnless(
        os.environ.get("MSC_LT_REGRESSION_ZIP"),
        "set MSC_LT_REGRESSION_ZIP to run the private Learning Thor golden corpus",
    )
    def test_real_package_is_fully_manifest_routable(self):
        path = Path(os.environ["MSC_LT_REGRESSION_ZIP"])
        self.assertTrue(path.is_file(), path)
        with zipfile.ZipFile(path, "r") as zf:
            manifest = parse_learning_thor_package(zf)
            self.assertIsNotNone(manifest)
            package = manifest["package"]

            metadata_only = package.get("metadata_only_members") or []
            self.assertEqual(len(metadata_only), 1)
            control = metadata_only[0]
            control_bytes = zf.read(control["path"])
            self.assertEqual(len(control_bytes), control["size_bytes"])
            self.assertEqual(hashlib.sha256(control_bytes).hexdigest(), control["sha256"])

            declared = [
                item for item in manifest["artifacts"]
                if item.get("artifact_class") != "PACKAGE_CONTROL"
            ]
            for item in declared:
                info = zf.getinfo(item["path"])
                digest = hashlib.sha256()
                with zf.open(info, "r") as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        digest.update(chunk)
                verify_manifest_artifact(
                    item,
                    sha256=digest.hexdigest(),
                    size_bytes=int(info.file_size),
                )

        self.assertIsNotNone(manifest)
        package = manifest["package"]
        self.assertEqual(package["version"], "MSC-LT-INGEST-1.0")
        self.assertEqual(package["raw_project_file_count"], 452)
        self.assertEqual(package["raw_screenshot_count"], 299)

        artifacts = [
            item for item in manifest["artifacts"]
            if item.get("artifact_class") != "PACKAGE_CONTROL"
        ]
        self.assertEqual(len(artifacts), 452)
        classes = Counter(item.get("artifact_class") for item in artifacts)
        self.assertEqual(classes["RAW_SCREENSHOT"], 299)

        unresolved = []
        legacy_auto_stage = []
        canonical_screenshots = 0
        for item in artifacts:
            legacy = classify_artifact(item["path"])
            if legacy.disposition == "AUTO_STAGE":
                legacy_auto_stage.append((item["path"], legacy.domain, legacy.reason))
            classification = classify_artifact(item["path"], hints=item)
            if classification.disposition != "AUTO_STAGE":
                unresolved.append((item["path"], classification.disposition, classification.reason))
            if item.get("artifact_class") == "RAW_SCREENSHOT" and item.get("canonical_decode_available"):
                canonical_screenshots += 1

        self.assertEqual(unresolved, [])
        self.assertEqual(
            legacy_auto_stage,
            [],
            "the real corpus must remain safely recoverable from legacy folder ingest without auto-approved ambiguity",
        )
        self.assertGreaterEqual(
            canonical_screenshots,
            250,
            "real corpus should recover the large majority of historical screenshot decode references",
        )


if __name__ == "__main__":
    unittest.main()
