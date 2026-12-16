import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class LearningThorSplitPackageRepairTests(unittest.TestCase):
    def test_verified_split_package_rebuilds_trusted_job_and_supersedes_raw_review_copy(self):
        with tempfile.TemporaryDirectory(prefix="msc-lt-split-repair-") as td:
            root = Path(td)
            (root / "drop").mkdir()
            (root / "data").mkdir()
            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(root / "drop"),
                "MSC_INGEST_DATA_DIR": str(root / "data"),
                "MSC_INGEST_SETTLE_SECONDS": "0",
                "MSC_INGEST_SCAN_SECONDS": "999",
            })
            script = textwrap.dedent(r"""
                import hashlib
                import json
                import zipfile
                from pathlib import Path

                import msc_ingest_node as runtime
                from msc_ingest_package_repair import (
                    inspect_learning_thor_split,
                    repair_learning_thor_split,
                )

                work = runtime.DATA_DIR.parent / "fixture"
                work.mkdir(parents=True, exist_ok=True)
                rel = "Source Screenshots/2026-09-15 Live/15621.jpg"
                payload = b"fake-jpeg-learning-thor"
                row = {
                    "relative_path": rel,
                    "filename": "15621.jpg",
                    "extension": ".jpg",
                    "size_bytes": len(payload),
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "event_date_from_path": "2026-09-15",
                    "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                    "artifact_class": "RAW_SCREENSHOT",
                    "source_tier": "TIER1_RAW_SCREENSHOT",
                    "ellie_side_evidence": True,
                    "thor_growth_evidence": False,
                    "raw_source": True,
                    "notes": "fixture",
                    "duplicate_group_size": 1,
                    "duplicate_paths": "",
                }

                raw_zip = work / "raw_project.folder.zip"
                with zipfile.ZipFile(raw_zip, "w") as zf:
                    zf.writestr("raw_project/" + rel, payload)

                manifest = work / "01_FILE_MANIFEST.jsonl"
                manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
                summary = work / "04_PACKAGE_SUMMARY.json"
                summary.write_text(json.dumps({
                    "package_version": "MSC-LT-INGEST-1.0",
                    "raw_project_file_count": 1,
                    "raw_screenshot_count": 1,
                    "historical_raw_screenshot_pixels_present": True,
                }), encoding="utf-8")
                supplement = (
                    work
                    / "05_Growth_Fix_Repair_Conversation_Supplement.md"
                )
                supplement.write_text(
                    "# Growth repair conversation supplement\n\n"
                    "Recovered from conversation history. The original "
                    "standalone source artifact is not present.\n",
                    encoding="utf-8",
                )

                raw_result = runtime.process_source(raw_zip, assume_settled=True)
                raw_job = runtime.STORE.get_job(raw_result["job"]["id"], include_artifacts=True)
                assert raw_job["summary"]["review_required_count"] == 1, raw_job
                old_artifact = raw_job["artifacts"][0]
                assert old_artifact["status"] == "STAGED", old_artifact

                runtime.process_source(manifest, assume_settled=True)
                runtime.process_source(summary, assume_settled=True)
                runtime.process_source(supplement, assume_settled=True)

                # Split-package discovery must not depend on the generic
                # list_jobs() view, which is deliberately capped at 500 rows.
                original_list_jobs = runtime.STORE.list_jobs
                runtime.STORE.list_jobs = lambda **_kwargs: (_ for _ in ()).throw(
                    AssertionError("split repair used capped list_jobs")
                )
                try:
                    inspection = inspect_learning_thor_split(runtime)
                    assert inspection["verified"] is True, inspection
                    assert inspection["expected_raw_files"] == 1, inspection
                    assert inspection["actual_raw_files"] == 1, inspection
                    assert (
                        "05_growth_fix_repair_conversation_supplement.md"
                        in inspection["control_jobs"]
                    ), inspection

                    repaired = repair_learning_thor_split(runtime)
                finally:
                    runtime.STORE.list_jobs = original_list_jobs
                assert repaired["ok"] is True, repaired
                job = repaired["job"]
                assert job["source_project"] == "Learning Thor", job
                assert job["summary"]["review_required_count"] == 3, job["summary"]
                assert job["summary"]["quarantine_count"] == 0, job["summary"]

                corrected = runtime.STORE.get_job(job["id"], include_artifacts=True)
                trusted = next(
                    item for item in corrected["artifacts"]
                    if ((item.get("metadata") or {}).get("package") or {}).get("artifact_class")
                    == "RAW_SCREENSHOT"
                )
                assert trusted["status"] == "STAGED", trusted
                assert trusted["disposition"] == "REVIEW_REQUIRED", trusted
                assert trusted["domain"] == "knowledge", trusted
                assert trusted["metadata"]["package"]["trusted_package_manifest"] is True, trusted

                recovered_supplement = next(
                    item for item in corrected["artifacts"]
                    if (
                        ((item.get("metadata") or {}).get("package") or {}).get(
                            "artifact_class"
                        )
                        == "CONVERSATION_DERIVED_SUPPLEMENT"
                    )
                )
                supplement_package = recovered_supplement["metadata"]["package"]
                recovery = supplement_package["conversation_recovery"]
                assert supplement_package["evidence_credit"] == "none"
                assert supplement_package["raw_source"] is False
                assert recovery["schema"] == (
                    "MSC-LT-CONVERSATION-RECOVERY-1.0"
                )
                assert recovery["conversation_derived"] is True
                assert recovery[
                    "original_standalone_artifact_present"
                ] is False
                assert recovery[
                    "may_masquerade_as_original_artifact"
                ] is False
                assert recovery["source_identity_applies_to"] == (
                    "supplement_bytes_only"
                )
                tier = recovered_supplement["metadata"][
                    "source_tier_assignment"
                ]
                assert tier["normalized_tier"] == "tier3", tier
                assert tier["basis"] == "derived_or_model_source", tier
                source_identity = recovered_supplement["metadata"][
                    "source_identity"
                ]
                assert source_identity["content_sha256"] == (
                    recovered_supplement["sha256"]
                )
                assert recovery[
                    "original_standalone_artifact_identity_established"
                ] is False

                raw_after = runtime.STORE.get_job(raw_job["id"], include_artifacts=True)
                prior = raw_after["artifacts"][0]
                assert prior["status"] == "SUPERSEDED", prior
                assert prior["disposition"] == "SUPERSEDED_BY_TRUSTED_PACKAGE", prior
                assert raw_after["summary"]["review_required_count"] == 0, raw_after["summary"]
                print("MSC_LT_SPLIT_PACKAGE_REPAIR_PASS")
            """)
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_LT_SPLIT_PACKAGE_REPAIR_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
