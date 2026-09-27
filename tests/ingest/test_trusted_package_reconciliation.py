import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class TrustedPackageReconciliationTests(unittest.TestCase):
    def test_trusted_package_retires_prior_generic_review_copy_with_receipt(self):
        with tempfile.TemporaryDirectory(prefix="msc-package-reconcile-") as td:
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
                r"""
                import hashlib
                import json
                import zipfile
                from pathlib import Path

                import msc_ingest_node as n

                root = Path(n.DATA_DIR).parent
                raw = root / "15621.jpg"
                screenshot = b"fake-jpeg-bytes"
                raw.write_bytes(screenshot)

                prior = n.process_source(raw, assume_settled=True)
                prior_job = prior["job"]
                prior_artifact = prior_job["artifacts"][0]
                assert prior_artifact["domain"] == "multimodal", prior_artifact
                assert prior_artifact["status"] == "STAGED", prior_artifact
                assert prior_artifact["disposition"] == "REVIEW_REQUIRED", prior_artifact
                assert prior_job["source_project"] is None, prior_job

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
                        "relative_path": "Thor-Ellie Timeline 2026-09-15.md",
                        "filename": "Thor-Ellie Timeline 2026-09-15.md",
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

                package = root / "learning-thor.zip"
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

                corrected = n.process_source(package, assume_settled=True)
                corrected_job = corrected["job"]
                assert corrected_job["source_project"] == "Learning Thor", corrected_job
                assert corrected_job["summary"]["review_required_count"] == 0, corrected_job["summary"]
                assert corrected_job["summary"]["quarantine_count"] == 0, corrected_job["summary"]
                assert corrected_job["summary"]["superseded_prior_artifact_count"] == 1, corrected_job["summary"]
                assert corrected_job["summary"]["trusted_manifest_verified_count"] == 2, corrected_job["summary"]
                assert corrected_job["summary"]["canonical_reference_artifact_count"] == 1, corrected_job["summary"]
                trusted = corrected_job["summary"]["trusted_package"]
                assert trusted["kind"] == "learning-thor-full-ingest", trusted
                assert trusted["version"] == "MSC-LT-INGEST-1.0", trusted
                assert trusted["raw_project_file_count"] == 2, trusted

                retired_job = n.STORE.get_job(prior_job["id"], include_artifacts=True)
                retired_artifact = retired_job["artifacts"][0]
                assert retired_artifact["status"] == "SUPERSEDED", retired_artifact
                assert retired_artifact["disposition"] == "SUPERSEDED_BY_TRUSTED_PACKAGE", retired_artifact
                assert retired_job["status"] == "SUPERSEDED", retired_job
                assert retired_job["summary"]["superseded_count"] == 1, retired_job["summary"]
                assert retired_job["summary"]["review_required_count"] == 0, retired_job["summary"]

                prior_events = n.STORE.list_events(job_id=prior_job["id"], limit=50)
                assert any(
                    event["event_type"] == "ARTIFACT_SUPERSEDED"
                    and event["artifact_id"] == prior_artifact["id"]
                    for event in prior_events
                ), prior_events

                persisted_job = n.STORE.get_job(corrected_job["id"], include_artifacts=True)
                trusted_artifact = next(
                    artifact for artifact in persisted_job["artifacts"]
                    if ((artifact.get("metadata") or {}).get("package") or {}).get("artifact_class")
                    == "RAW_SCREENSHOT"
                )
                persisted_package = trusted_artifact["metadata"]["package"]
                self_ids = persisted_package.get("superseded_prior_artifact_ids") or []
                assert self_ids == [prior_artifact["id"]], persisted_package
                _, resumed_summary = n._summarize_artifacts(persisted_job["artifacts"])
                assert resumed_summary["superseded_prior_artifact_count"] == 1, resumed_summary

                corrected_events = n.STORE.list_events(job_id=corrected_job["id"], limit=100)
                assert any(
                    event["event_type"] == "ARTIFACT_RECONCILIATION_EVIDENCE_PERSISTED"
                    for event in corrected_events
                ), corrected_events
                receipt = next(
                    event for event in corrected_events
                    if event["event_type"] == "TRUSTED_PACKAGE_RECONCILED"
                )
                assert receipt["detail"]["superseded_prior_artifact_count"] == 1, receipt
                assert receipt["detail"]["source_project"] == "Learning Thor", receipt

                queue = n.STORE.queue_counts()
                assert queue.get("artifacts_review_required", 0) == 0, queue
                assert queue.get("artifacts_superseded_by_trusted_package", 0) == 1, queue
                print("MSC_TRUSTED_PACKAGE_RECONCILIATION_PASS")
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
            self.assertIn("MSC_TRUSTED_PACKAGE_RECONCILIATION_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
