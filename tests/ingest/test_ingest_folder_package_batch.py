import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class FolderPackageBatchTests(unittest.TestCase):
    def test_learning_thor_folder_keeps_package_context_and_avoids_review_flood(self):
        with tempfile.TemporaryDirectory(prefix="msc-folder-package-") as td:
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
                    "MSC_INGEST_MAX_UPLOAD_BYTES": str(16 * 1024 * 1024),
                    "MSC_INGEST_MAX_ARCHIVE_MEMBERS": "100",
                    "MSC_INGEST_MAX_UNPACKED_BYTES": str(64 * 1024 * 1024),
                }
            )

            script = textwrap.dedent(
                r"""
                import hashlib
                import io
                import json
                from pathlib import Path

                import msc_ingest_node as n
                from msc_ingest_upload import (
                    finalize_folder_batch,
                    receive_upload,
                    start_folder_batch,
                )

                package_root = "MSC_Learning_Thor_Ingest"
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
                summary = json.dumps(
                    {
                        "package_version": "MSC-LT-INGEST-1.0",
                        "raw_project_file_count": 2,
                        "raw_screenshot_count": 1,
                        "historical_raw_screenshot_pixels_present": True,
                    }
                ).encode("utf-8")
                manifest = ("\n".join(json.dumps(row) for row in rows) + "\n").encode("utf-8")
                files = {
                    f"{package_root}/00_MSC_INGEST_README.md": b"# MSC Learning Thor Full Ingest Package\n",
                    f"{package_root}/04_PACKAGE_SUMMARY.json": summary,
                    f"{package_root}/01_FILE_MANIFEST.jsonl": manifest,
                    f"{package_root}/raw_project/{screenshot_rel}": screenshot,
                    f"{package_root}/raw_project/{timeline_rel}": timeline,
                }

                # Reproduce the real failure mode first: the screenshot arrives
                # without its package context and becomes a generic multimodal
                # review item.
                legacy_source = n.DATA_DIR.parent / "legacy-15621.jpg"
                legacy_source.write_bytes(screenshot)
                legacy = n.process_source(
                    legacy_source,
                    assume_settled=True,
                    relative_path=screenshot_rel,
                )
                legacy_job = legacy["job"]
                assert legacy_job["disposition"] == "REVIEW_REQUIRED", legacy_job
                legacy_detail = n.STORE.get_job(legacy_job["id"], include_artifacts=True)
                assert legacy_detail["summary"]["review_required_count"] == 1, legacy_detail
                legacy_artifact = legacy_detail["artifacts"][0]
                assert legacy_artifact["status"] == "STAGED", legacy_artifact
                assert legacy_artifact["domain"] == "multimodal", legacy_artifact
                legacy_artifact_id = legacy_artifact["id"]

                batch = start_folder_batch(
                    n,
                    root_name=package_root,
                    expected_files=len(files),
                    expected_bytes=sum(len(payload) for payload in files.values()),
                )
                for relative_path, payload in files.items():
                    result = receive_upload(
                        n,
                        io.BytesIO(payload),
                        content_length=len(payload),
                        filename=relative_path.rsplit("/", 1)[-1],
                        relative_path=relative_path,
                        batch_id=batch["batch_id"],
                    )
                    assert result["received"] is True, result
                    assert result["finalized"] is False, result

                projection_queue_states = []
                original_queue_projection = n.STORE.queue_projection_job

                def queue_projection_after_job_is_durable(job_id, **kwargs):
                    snapshot = n.STORE.get_job(job_id, include_artifacts=False)
                    projection_queue_states.append(
                        {
                            "job_id": job_id,
                            "status": snapshot.get("status") if snapshot else None,
                            "reason": kwargs.get("reason"),
                        }
                    )
                    return original_queue_projection(job_id, **kwargs)

                n.STORE.queue_projection_job = queue_projection_after_job_is_durable
                try:
                    finalized = finalize_folder_batch(n, batch["batch_id"])
                finally:
                    n.STORE.queue_projection_job = original_queue_projection
                assert finalized["ok"] is True, finalized
                job = finalized["job"]
                assert job["source_project"] == "Learning Thor", job
                assert job["summary"]["review_required_count"] == 4, job["summary"]
                assert job["summary"]["quarantine_count"] == 0, job["summary"]
                assert job["summary"]["approved_count"] == 0, job["summary"]
                assert job["summary"]["staged_count"] == 4, job["summary"]

                artifacts = n.STORE.get_job(job["id"], include_artifacts=True)["artifacts"]
                screenshot_artifact = next(
                    item for item in artifacts
                    if ((item.get("metadata") or {}).get("package") or {}).get("artifact_class")
                    == "RAW_SCREENSHOT"
                )
                assert screenshot_artifact["domain"] == "knowledge", screenshot_artifact
                assert screenshot_artifact["artifact_type"] == "raw_evidence", screenshot_artifact
                assert screenshot_artifact["person_ref"] is None, screenshot_artifact
                assert screenshot_artifact["confidence"] >= 0.99, screenshot_artifact
                package = screenshot_artifact["metadata"]["package"]
                assert package["trusted_package_manifest"] is True, package
                assert package["canonical_decode_available"] is True, package
                assert package["canonical_reference_paths"] == [timeline_rel], package
                assert legacy_artifact_id in (
                    screenshot_artifact["metadata"].get("superseded_prior_artifact_ids") or []
                ), screenshot_artifact["metadata"]
                package_queue_states = [
                    item for item in projection_queue_states
                    if item["job_id"] == job["id"]
                ]
                assert package_queue_states, projection_queue_states
                assert all(
                    item["status"] != "PROCESSING"
                    for item in package_queue_states
                ), package_queue_states

                # The corrected trusted ingest must retire the stale review item,
                # not merely add a second better-classified copy beside it.
                legacy_after = n.STORE.get_job(legacy_job["id"], include_artifacts=True)
                assert legacy_after["status"] == "SUPERSEDED", legacy_after
                assert legacy_after["disposition"] == "SUPERSEDED_BY_TRUSTED_PACKAGE", legacy_after
                assert legacy_after["summary"]["review_required_count"] == 0, legacy_after["summary"]
                assert legacy_after["summary"]["superseded_count"] == 1, legacy_after["summary"]
                old_artifact = legacy_after["artifacts"][0]
                assert old_artifact["status"] == "SUPERSEDED", old_artifact
                assert old_artifact["disposition"] == "SUPERSEDED_BY_TRUSTED_PACKAGE", old_artifact
                queue = n.STORE.queue_counts()
                assert queue.get("artifacts_review_required", 0) == 4, queue

                # Payload bytes are removed after durable finalization; the
                # small receipt is retained so a retry returns the same job.
                batch_root = n.DATA_DIR / "incoming-folder-batches" / batch["batch_id"]
                from msc_ingest_upload import _read_batch_meta, _BATCH_META
                receipt_root, receipt = _read_batch_meta(n, batch["batch_id"])
                assert receipt_root == batch_root
                assert receipt["state"] == "FINALIZED", receipt
                assert receipt["job_id"] == job["id"], receipt
                assert {p.name for p in batch_root.iterdir()} == {_BATCH_META}, batch_root
                assert Path(job["summary"]["source_archive"]).is_file(), job["summary"]
                repeated = finalize_folder_batch(n, batch["batch_id"])
                assert repeated["ok"] and repeated["deduplicated"], repeated
                assert repeated["job"]["id"] == job["id"], repeated
                print("MSC_FOLDER_PACKAGE_BATCH_PASS")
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
            self.assertIn("MSC_FOLDER_PACKAGE_BATCH_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
