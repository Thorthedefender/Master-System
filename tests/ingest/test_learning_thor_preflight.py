import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class LearningThorPreflightTests(unittest.TestCase):
    def test_preflight_identifies_trusted_learning_thor_package_without_staging(self):
        with tempfile.TemporaryDirectory(prefix="msc-lt-preflight-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PYTHONPATH": str(INGEST_DIR),
                    "MSC_INGEST_DROP_DIR": str(drop),
                    "MSC_INGEST_DATA_DIR": str(data),
                    "MSC_INGEST_SETTLE_SECONDS": "0",
                    "MSC_INGEST_MAX_FILE_BYTES": str(16 * 1024 * 1024),
                    "MSC_INGEST_MAX_ARCHIVE_MEMBERS": "100",
                    "MSC_INGEST_MAX_UNPACKED_BYTES": str(64 * 1024 * 1024),
                }
            )

            script = textwrap.dedent(
                r"""
                import hashlib
                import json
                import zipfile
                from pathlib import Path

                import msc_ingest_node as n

                screenshot = b"fake-jpeg-bytes"
                timeline = (
                    b"# Timeline\n"
                    b"Source archive: /Learning Thor/Source Screenshots/2026-09-15 Live/15621.jpg\n"
                )
                rows = [
                    {
                        "relative_path": "Source Screenshots/2026-09-15 Live/15621.jpg",
                        "filename": "15621.jpg",
                        "extension": ".jpg",
                        "size_bytes": len(screenshot),
                        "sha256": hashlib.sha256(screenshot).hexdigest(),
                        "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                        "artifact_class": "RAW_SCREENSHOT",
                        "source_tier": "TIER1_RAW_SCREENSHOT",
                        "ellie_side_evidence": True,
                        "thor_growth_evidence": False,
                        "raw_source": True,
                        "duplicate_group_size": 1,
                        "duplicate_paths": "",
                    },
                    {
                        "relative_path": "Thor-Ellie Timeline 2026-09-15.md",
                        "filename": "Thor-Ellie Timeline 2026-09-15.md",
                        "extension": ".md",
                        "size_bytes": len(timeline),
                        "sha256": hashlib.sha256(timeline).hexdigest(),
                        "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                        "artifact_class": "CURRENT_TIMELINE",
                        "source_tier": "TIMELINE_DERIVED_FROM_TIER1",
                        "ellie_side_evidence": True,
                        "thor_growth_evidence": False,
                        "raw_source": False,
                        "duplicate_group_size": 1,
                        "duplicate_paths": "",
                    },
                ]

                package = Path(n.DROP_DIR) / "learning-thor.zip"
                package_root = "MSC_Learning_Thor_Ingest/"
                with zipfile.ZipFile(package, "w") as zf:
                    zf.writestr(
                        package_root + "00_MSC_INGEST_README.md",
                        "# MSC Learning Thor Full Ingest Package",
                    )
                    zf.writestr(
                        package_root + "04_PACKAGE_SUMMARY.json",
                        json.dumps(
                            {
                                "package_version": "MSC-LT-INGEST-1.0",
                                "raw_project_file_count": 2,
                                "raw_screenshot_count": 1,
                                "historical_raw_screenshot_pixels_present": True,
                            }
                        ),
                    )
                    zf.writestr(
                        package_root + "01_FILE_MANIFEST.jsonl",
                        "\n".join(json.dumps(row) for row in rows) + "\n",
                    )
                    zf.writestr(
                        package_root + "raw_project/Source Screenshots/2026-09-15 Live/15621.jpg",
                        screenshot,
                    )
                    zf.writestr(
                        package_root + "raw_project/Thor-Ellie Timeline 2026-09-15.md",
                        timeline,
                    )

                before = n.STORE.queue_counts()
                item = n.preflight_drop("learning-thor.zip")["sources"][0]
                after = n.STORE.queue_counts()

                assert item["accepted"] is True, item
                assert item["manifest"]["present"] is True, item["manifest"]
                assert item["manifest"]["parseable"] is True, item["manifest"]
                assert item["manifest"]["kind"] == "curated-package", item["manifest"]
                assert item["manifest"]["source_project"] == "Learning Thor", item["manifest"]
                package_info = item["package"]
                assert package_info["kind"] == "learning-thor-full-ingest", package_info
                assert package_info["source_project"] == "Learning Thor", package_info
                assert package_info["version"] == "MSC-LT-INGEST-1.0", package_info
                assert package_info["raw_project_file_count"] == 2, package_info
                assert package_info["raw_screenshot_count"] == 1, package_info
                assert package_info["trusted_package_manifest"] is True, package_info

                assert before == after
                assert item["side_effects"]["source_hashed"] is False
                assert item["side_effects"]["archive_extracted"] is False
                assert item["side_effects"]["staging_written"] is False
                assert item["side_effects"]["database_written"] is False
                assert not list(n.STAGE_DIR.glob("ing_*"))
                print("MSC_LEARNING_THOR_PREFLIGHT_PASS")
                """
            )

            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_LEARNING_THOR_PREFLIGHT_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
