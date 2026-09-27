import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_node import _manifest_hints, _persistable_manifest  # noqa: E402


class IngestManifestIndexTests(unittest.TestCase):
    def test_manifest_lookup_is_cached_first_match_and_private_index_is_not_persisted(self):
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

        first = _manifest_hints(manifest, "folder/item.json")
        self.assertEqual(first["source_project"], "Large Project")
        self.assertEqual(first["domain"], "knowledge")
        self.assertEqual(first["destination"], "knowledge/first")
        self.assertIn("_artifact_index", manifest)
        self.assertEqual(len(manifest["_artifact_index"]), 2)

        # Prove subsequent lookup uses the prepared index instead of rescanning
        # the artifact list.
        manifest["artifacts"] = []
        cached = _manifest_hints(manifest, "folder/item.json")
        self.assertEqual(cached["domain"], "knowledge")
        self.assertEqual(cached["destination"], "knowledge/first")

        persisted = _persistable_manifest(manifest)
        self.assertNotIn("_artifact_index", persisted)
        self.assertEqual(persisted["schema"], "MSC-INGEST-MANIFEST-1.0")


if __name__ == "__main__":
    unittest.main()
