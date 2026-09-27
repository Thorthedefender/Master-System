import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
SANDBOX_FILE = REPO_ROOT / "services" / "sandbox" / "msc_receipt_sandbox.py"


class LearningThorAutoDeliveryTests(unittest.TestCase):
    def test_trusted_package_auto_approves_and_completes_http_receipts(self):
        with tempfile.TemporaryDirectory(prefix="msc-thor-auto-delivery-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "ingest"
            sandbox_data = root / "sandbox"
            drop.mkdir()
            data.mkdir()
            sandbox_data.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PYTHONPATH": os.pathsep.join(
                        [str(INGEST_DIR), str(REPO_ROOT), env.get("PYTHONPATH", "")]
                    ),
                    "MSC_INGEST_DROP_DIR": str(drop),
                    "MSC_INGEST_DATA_DIR": str(data),
                    "MSC_INGEST_SETTLE_SECONDS": "0",
                    "MSC_INGEST_MAX_ARCHIVE_MEMBERS": "100",
                    "MSC_INGEST_MAX_UNPACKED_BYTES": str(64 * 1024 * 1024),
                    "MSC_INGEST_MAX_FILE_BYTES": str(16 * 1024 * 1024),
                    "MSC_INGEST_DELIVERY_MAX_BYTES": str(16 * 1024 * 1024),
                    "MSC_SANDBOX_DATA_DIR": str(sandbox_data),
                    "MSC_SANDBOX_MAX_BODY_BYTES": str(32 * 1024 * 1024),
                    "MSC_TEST_SANDBOX_FILE": str(SANDBOX_FILE),
                }
            )

            script = textwrap.dedent(
                r"""
                import hashlib
                import importlib.util
                import json
                import os
                import threading
                import zipfile
                from http.server import ThreadingHTTPServer
                from pathlib import Path

                import msc_ingest_node as n
                from msc_ingest_delivery import IngestDelivery
                from msc_ingest_review import IngestReview

                sandbox_file = Path(os.environ["MSC_TEST_SANDBOX_FILE"])
                spec = importlib.util.spec_from_file_location(
                    "msc_receipt_sandbox_thor_roundtrip",
                    sandbox_file,
                )
                sandbox = importlib.util.module_from_spec(spec)
                assert spec and spec.loader
                spec.loader.exec_module(sandbox)

                server = ThreadingHTTPServer(("127.0.0.1", 0), sandbox.Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                port = server.server_address[1]

                os.environ.update(
                    {
                        "MSC_INGEST_PERSON_STORE_URL":
                            f"http://127.0.0.1:{port}/ingest/person-store",
                        "MSC_INGEST_GROWTH_URL":
                            f"http://127.0.0.1:{port}/ingest/growth-engine",
                        "MSC_INGEST_KNOWLEDGE_URL":
                            f"http://127.0.0.1:{port}/ingest/knowledge-fabric",
                        "MSC_INGEST_CALIBRATION_CANDIDATE_URL":
                            f"http://127.0.0.1:{port}/ingest/calibration-candidate-registry",
                        "MSC_INGEST_ARCHIVE_URL":
                            f"http://127.0.0.1:{port}/ingest/project-artifact-archive",
                    }
                )

                package = Path(os.environ["MSC_INGEST_DROP_DIR"]) / "learning-thor.zip"
                root = "MSC_Learning_Thor_Ingest/"
                screenshot_rel = "Source Screenshots/2026-09-15 Live/15621.jpg"
                timeline_rel = "Thor-Ellie Timeline 2026-09-15.md"
                screenshot = b"fake-jpeg-bytes"
                timeline = (
                    b"# Timeline\n"
                    b"Source archive: /Learning Thor/Source Screenshots/2026-09-15 Live/15621.jpg\n"
                )
                rows = [
                    {
                        "relative_path": screenshot_rel,
                        "filename": "15621.jpg",
                        "extension": ".jpg",
                        "size_bytes": len(screenshot),
                        "sha256": hashlib.sha256(screenshot).hexdigest(),
                        "event_date_from_path": "2026-09-15",
                        "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                        "artifact_class": "RAW_SCREENSHOT",
                        "source_tier": "TIER1_RAW_SCREENSHOT",
                        "ellie_side_evidence": True,
                        "thor_growth_evidence": False,
                        "raw_source": True,
                        "notes": "Tier-1 current screenshot.",
                        "duplicate_group_size": 1,
                        "duplicate_paths": "",
                    },
                    {
                        "relative_path": timeline_rel,
                        "filename": timeline_rel,
                        "extension": ".md",
                        "size_bytes": len(timeline),
                        "sha256": hashlib.sha256(timeline).hexdigest(),
                        "event_date_from_path": "2026-09-15",
                        "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                        "artifact_class": "CURRENT_TIMELINE",
                        "source_tier": "TIMELINE_DERIVED_FROM_TIER1",
                        "ellie_side_evidence": True,
                        "thor_growth_evidence": False,
                        "raw_source": False,
                        "notes": "Canonical current timeline.",
                        "duplicate_group_size": 1,
                        "duplicate_paths": "",
                    },
                ]
                with zipfile.ZipFile(package, "w") as zf:
                    zf.writestr(
                        root + "00_MSC_INGEST_README.md",
                        "# MSC Learning Thor Full Ingest Package\n",
                    )
                    zf.writestr(
                        root + "04_PACKAGE_SUMMARY.json",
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
                        root + "01_FILE_MANIFEST.jsonl",
                        "\n".join(json.dumps(row) for row in rows) + "\n",
                    )
                    zf.writestr(
                        root + "raw_project/" + screenshot_rel,
                        screenshot,
                    )
                    zf.writestr(
                        root + "raw_project/" + timeline_rel,
                        timeline,
                    )

                try:
                    result = n.process_source(package, assume_settled=True)
                    assert result["deduplicated"] is False, result
                    job = result["job"]
                    assert job["source_project"] == "Learning Thor", job
                    assert job["status"] == "APPROVED", job
                    assert job["disposition"] == "APPROVED_FOR_DOWNSTREAM_IMPORT", job
                    assert job["summary"]["review_required_count"] == 0, job["summary"]
                    assert job["summary"]["quarantine_count"] == 0, job["summary"]
                    assert job["summary"]["handoff"]["status"] == "DELIVERED", job["summary"]
                    artifact_count = int(job["summary"]["artifact_count"])
                    assert artifact_count == 4, job["summary"]
                    assert job["summary"]["approved_count"] == artifact_count, job["summary"]
                    assert job["summary"]["handoff"]["delivered_count"] == artifact_count, job["summary"]
                    assert job["summary"]["handoff"]["blocked_count"] == 0, job["summary"]

                    delivery = IngestDelivery(n.STORE)
                    attempts = delivery.list_attempts(limit=100)
                    delivered = [row for row in attempts if row["status"] == "DELIVERED"]
                    assert len(delivered) == artifact_count, attempts
                    assert all(row.get("receipt_id") for row in delivered), delivered

                    receipts = sandbox.list_receipts(limit=100)
                    assert len(receipts) == artifact_count, receipts
                    adapters = {row["adapter_id"] for row in receipts}
                    assert "knowledge-fabric" in adapters, adapters

                    review = IngestReview(n.STORE, reconcile_existing=False)
                    for envelope in review.ready_for_promotion(limit=100):
                        assert delivery.is_delivered(envelope), envelope

                    screenshot_artifact = next(
                        item for item in job["artifacts"]
                        if ((item.get("metadata") or {}).get("package") or {}).get("artifact_class")
                        == "RAW_SCREENSHOT"
                    )
                    assert screenshot_artifact["person_ref"] is None, screenshot_artifact
                    assert screenshot_artifact["domain"] == "knowledge", screenshot_artifact

                    print(
                        "MSC_LEARNING_THOR_AUTO_DELIVERY_PASS",
                        artifact_count,
                        len(receipts),
                    )
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)
                """
            )

            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(REPO_ROOT),
                env=env,
                text=True,
                capture_output=True,
                timeout=45,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_LEARNING_THOR_AUTO_DELIVERY_PASS 4 4", result.stdout)


if __name__ == "__main__":
    unittest.main()
