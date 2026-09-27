import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestManifestIndexTests(unittest.TestCase):
    def test_manifest_lookup_is_cached_first_match_and_private_index_is_not_persisted(self):
        with tempfile.TemporaryDirectory(prefix="msc-manifest-index-") as td:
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
                    "MSC_INGEST_SCAN_SECONDS": "999",
                }
            )
            script = textwrap.dedent(
                r"""
                import msc_ingest_node as n

                manifest = {
                    "schema": "MSC-INGEST-MANIFEST-1.0",
                    "defaults": {"source_project": "Large Project"},
                    "artifacts": [
                        {
                            "path": "folder/item.json",
                            "domain": "knowledge",
                            "destination": "knowledge/first",
                        },
                        {
                            "path": "folder/item.json",
                            "domain": "archive",
                            "destination": "project/duplicate-last",
                        },
                        {
                            "path": "folder/other.json",
                            "domain": "archive",
                            "destination": "project/other",
                        },
                    ],
                }

                first = n._manifest_hints(manifest, "folder/item.json")
                assert first["source_project"] == "Large Project", first
                assert first["domain"] == "knowledge", first
                assert first["destination"] == "knowledge/first", first
                assert "_artifact_index" in manifest, manifest
                assert len(manifest["_artifact_index"]) == 2, manifest["_artifact_index"]

                # Prove subsequent lookup uses the prepared index instead of
                # rescanning the artifact list.
                manifest["artifacts"] = []
                cached = n._manifest_hints(manifest, "folder/item.json")
                assert cached["domain"] == "knowledge", cached
                assert cached["destination"] == "knowledge/first", cached

                persisted = n._persistable_manifest(manifest)
                assert "_artifact_index" not in persisted, persisted
                assert persisted["schema"] == "MSC-INGEST-MANIFEST-1.0", persisted
                print("MSC_MANIFEST_INDEX_PASS")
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
            self.assertIn("MSC_MANIFEST_INDEX_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
