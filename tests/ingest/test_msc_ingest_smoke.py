import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestSmokeTests(unittest.TestCase):
    def test_file_drop_zip_manifest_dedupe_and_fail_closed_routing(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-smoke-") as td:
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
                    "MSC_INGEST_SCAN_SECONDS": "999",
                }
            )

            script = textwrap.dedent(
                r'''
                import json
                import pathlib
                import zipfile
                import msc_ingest_node as n

                drop = pathlib.Path(n.DROP_DIR)

                (drop / "person__alice__growth.json").write_text(
                    '{"growth": true, "score": 1}', encoding="utf-8"
                )
                first = n.scan_drop()
                assert first["ok"], first
                first_job = n.STORE.get_job(first["processed"][0]["job_id"])
                assert first_job["artifacts"][0]["person_ref"] == "alice"
                assert first_job["artifacts"][0]["domain"] == "growth"
                assert first_job["artifacts"][0]["status"] == "APPROVED"
                assert first_job["artifacts"][0]["disposition"] == "APPROVED_FOR_DOWNSTREAM_IMPORT"

                second = n.scan_drop()
                assert second["processed"][0]["deduplicated"] is True, second

                (drop / "person__alice__photo.jpg").write_bytes(b"not-a-decoded-image-required-for-metadata")
                media_scan = n.scan_drop()
                assert media_scan["ok"], media_scan
                media_job_id = [
                    item["job_id"] for item in media_scan["processed"]
                    if item["source"] == "person__alice__photo.jpg"
                ][0]
                media_job = n.STORE.get_job(media_job_id)
                media_artifact = media_job["artifacts"][0]
                assert media_artifact["domain"] == "multimodal"
                assert media_artifact["status"] == "APPROVED"
                assert media_artifact["disposition"] == "APPROVED_FOR_DOWNSTREAM_IMPORT"
                assert media_artifact["proposed_route"] == "archive/multimodal/alice"
                assert media_artifact["metadata"]["multimodal"]["modality"] == "image"
                assert media_artifact["metadata"]["multimodal"]["extraction"]["model_required"] is True
                assert media_job["summary"]["modality_counts"]["image"] == 1

                manifest = {
                    "schema": "MSC-INGEST-MANIFEST-1.0",
                    "source_project": "Project-X",
                    "artifacts": [
                        {
                            "path": "people/bob/growth.md",
                            "domain": "growth",
                            "person_ref": "bob"
                        },
                        {
                            "path": "calibration/new.json",
                            "domain": "calibration",
                            "person_ref": "bob"
                        }
                    ]
                }
                with zipfile.ZipFile(drop / "export.zip", "w") as zf:
                    zf.writestr("_msc_ingest.json", json.dumps(manifest))
                    zf.writestr("people/bob/growth.md", "# Growth\nsome data")
                    zf.writestr("calibration/new.json", '{"threshold": 0.5}')

                third = n.scan_drop()
                assert third["ok"], third
                zip_job_id = [
                    item["job_id"]
                    for item in third["processed"]
                    if item["source"] == "export.zip"
                ][0]
                zip_job = n.STORE.get_job(zip_job_id)
                assert zip_job["source_project"] == "Project-X"
                assert zip_job["disposition"] == "REVIEW_REQUIRED"
                assert zip_job["summary"]["authoritative_write_performed"] is False
                calibration = [
                    a for a in zip_job["artifacts"] if a["domain"] == "calibration"
                ][0]
                assert calibration["disposition"] == "REVIEW_REQUIRED"
                print("MSC_INGEST_SMOKE_PASS")
                '''
            )

            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertIn("MSC_INGEST_SMOKE_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
