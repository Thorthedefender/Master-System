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
    def _run(self, script: str) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory(prefix="msc-trusted-reconcile-") as td:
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
                    "MSC_INGEST_MAX_FILE_BYTES": str(16 * 1024 * 1024),
                    "MSC_INGEST_MAX_UPLOAD_BYTES": str(16 * 1024 * 1024),
                    "MSC_INGEST_MAX_ARCHIVE_MEMBERS": "100",
                    "MSC_INGEST_MAX_UNPACKED_BYTES": str(64 * 1024 * 1024),
                }
            )
            return subprocess.run(
                [sys.executable, "-c", textwrap.dedent(script)],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )

    def test_successful_trusted_package_retires_stale_payload_and_manifest_staging(self):
        result = self._run(
            r"""
            import hashlib
            import json
            import pathlib
            import zipfile

            import msc_ingest_node as n

            root = pathlib.Path(n.DATA_DIR).parent
            package_path = root / "learning-thor.zip"
            screenshot = b"trusted-screenshot"
            timeline = (
                b"# Timeline\n"
                b"Source archive: /Learning Thor/Source Screenshots/2026-09-15 Live/15621.jpg\n"
            )
            screenshot_rel = "Source Screenshots/2026-09-15 Live/15621.jpg"
            timeline_rel = "Thor-Ellie Timeline 2026-09-15.md"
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
            manifest_bytes = ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
            package_root = "MSC_Learning_Thor_Ingest/"
            with zipfile.ZipFile(package_path, "w") as zf:
                zf.writestr(package_root + "00_MSC_INGEST_README.md", "# MSC Learning Thor Full Ingest Package")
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
                zf.writestr(package_root + "01_FILE_MANIFEST.jsonl", manifest_bytes)
                zf.writestr(package_root + "raw_project/" + screenshot_rel, screenshot)
                zf.writestr(package_root + "raw_project/" + timeline_rel, timeline)

            old_job = "ing_legacy_folder"
            n.STORE.create_job(
                job_id=old_job,
                source_name="legacy-folder-upload",
                source_path="/legacy/folder",
                source_sha256=hashlib.sha256(b"legacy-folder-source").hexdigest(),
                size_bytes=len(screenshot) + len(manifest_bytes),
                source_project=None,
            )
            legacy_archive = n.SOURCE_ARCHIVE_DIR / old_job / "legacy-folder-source.bin"
            legacy_archive.parent.mkdir(parents=True, exist_ok=True)
            legacy_archive.write_bytes(b"preserve-me")

            def add_legacy(artifact_id, relative_path, payload, disposition, domain, media_type):
                staged = n.STAGE_DIR / old_job / "legacy" / pathlib.Path(relative_path).name
                staged.parent.mkdir(parents=True, exist_ok=True)
                staged.write_bytes(payload)
                n.STORE.add_artifact(
                    {
                        "id": artifact_id,
                        "job_id": old_job,
                        "relative_path": relative_path,
                        "sha256": hashlib.sha256(payload).hexdigest(),
                        "size_bytes": len(payload),
                        "media_type": media_type,
                        "artifact_type": "image_media" if domain == "multimodal" else "unknown_artifact",
                        "domain": domain,
                        "person_ref": None,
                        "confidence": 0.2,
                        "proposed_route": "review/unclassified",
                        "disposition": disposition,
                        "status": "STAGED",
                        "staged_path": str(staged),
                        "reason": "legacy folder ingest lost package context",
                        "metadata": {},
                    }
                )
                return staged

            screenshot_stage = add_legacy(
                "art_legacy_screenshot",
                screenshot_rel,
                screenshot,
                "REVIEW_REQUIRED",
                "multimodal",
                "image/jpeg",
            )
            manifest_stage = add_legacy(
                "art_legacy_manifest",
                package_root + "01_FILE_MANIFEST.jsonl",
                manifest_bytes,
                "QUARANTINE",
                "unclassified",
                "application/octet-stream",
            )
            n.STORE.finish_job(
                old_job,
                status="STAGED",
                disposition="QUARANTINE",
                summary={"authoritative_write_performed": False},
            )

            outcome = n.process_source(package_path, assume_settled=True)
            job = outcome["job"]
            assert job["source_project"] == "Learning Thor", job
            assert job["summary"]["review_required_count"] == 0, job["summary"]
            assert job["summary"]["quarantine_count"] == 0, job["summary"]
            assert job["summary"]["approved_count"] == 4, job["summary"]

            legacy = n.STORE.get_job(old_job, include_artifacts=True)
            assert legacy["status"] == "SUPERSEDED", legacy
            assert legacy["disposition"] == "SUPERSEDED_BY_TRUSTED_PACKAGE", legacy
            assert legacy["summary"]["superseded_count"] == 2, legacy["summary"]
            for artifact in legacy["artifacts"]:
                assert artifact["status"] == "SUPERSEDED", artifact
                assert artifact["disposition"] == "SUPERSEDED_BY_TRUSTED_PACKAGE", artifact
                assert artifact["staged_path"] is None, artifact

            assert not screenshot_stage.exists(), screenshot_stage
            assert not manifest_stage.exists(), manifest_stage
            assert legacy_archive.is_file(), legacy_archive
            assert legacy_archive.read_bytes() == b"preserve-me"

            events = n.STORE.list_events(job_id=job["id"], limit=100)
            reconciled = next(
                event for event in events
                if event["event_type"] == "TRUSTED_PACKAGE_RECONCILIATION_COMPLETED"
            )
            assert reconciled["detail"]["superseded"] == 2, reconciled
            assert reconciled["detail"]["legacy_jobs_reconciled"] == 1, reconciled
            assert reconciled["detail"]["staging_release"]["released"] == 2, reconciled
            assert reconciled["detail"]["staging_release"]["affected_job_ids"] == [old_job], reconciled
            assert reconciled["detail"]["source_archive_retained"] is True, reconciled
            print("MSC_TRUSTED_PACKAGE_RECONCILE_PASS")
            """
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("MSC_TRUSTED_PACKAGE_RECONCILE_PASS", result.stdout)

    def test_startup_cleanup_reclaims_existing_superseded_staging_only(self):
        result = self._run(
            r"""
            import hashlib
            import pathlib

            import msc_ingest_node as n

            job_id = "ing_historical_superseded"
            n.STORE.create_job(
                job_id=job_id,
                source_name="legacy.jpg",
                source_path="/legacy/legacy.jpg",
                source_sha256=hashlib.sha256(b"historical-source").hexdigest(),
                size_bytes=12,
                source_project=None,
            )
            staged = n.STAGE_DIR / job_id / "legacy" / "legacy.jpg"
            staged.parent.mkdir(parents=True, exist_ok=True)
            staged.write_bytes(b"duplicate-bytes")

            archive = n.SOURCE_ARCHIVE_DIR / job_id / "legacy.jpg"
            archive.parent.mkdir(parents=True, exist_ok=True)
            archive.write_bytes(b"immutable-source-archive")

            n.STORE.add_artifact(
                {
                    "id": "art_historical_superseded",
                    "job_id": job_id,
                    "relative_path": "legacy.jpg",
                    "sha256": hashlib.sha256(b"duplicate-bytes").hexdigest(),
                    "size_bytes": len(b"duplicate-bytes"),
                    "media_type": "image/jpeg",
                    "artifact_type": "image_media",
                    "domain": "multimodal",
                    "person_ref": None,
                    "confidence": 0.95,
                    "proposed_route": "multimodal/unassigned",
                    "disposition": "SUPERSEDED_BY_TRUSTED_PACKAGE",
                    "status": "SUPERSEDED",
                    "staged_path": str(staged),
                    "reason": "already superseded before cleanup feature existed",
                    "metadata": {},
                }
            )
            n.STORE.finish_job(
                job_id,
                status="SUPERSEDED",
                disposition="SUPERSEDED_BY_TRUSTED_PACKAGE",
                summary={"authoritative_write_performed": False},
            )

            cleanup = n.cleanup_superseded_staging()
            assert cleanup["candidates"] == 1, cleanup
            assert cleanup["released"] == 1, cleanup
            assert cleanup["errors"] == 0, cleanup
            artifact = n.STORE.get_artifact("art_historical_superseded")
            assert artifact["status"] == "SUPERSEDED", artifact
            assert artifact["staged_path"] is None, artifact
            assert not staged.exists(), staged
            assert archive.is_file(), archive
            assert archive.read_bytes() == b"immutable-source-archive"
            print("MSC_SUPERSEDED_STARTUP_CLEANUP_PASS")
            """
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("MSC_SUPERSEDED_STARTUP_CLEANUP_PASS", result.stdout)

    def test_failed_trusted_package_does_not_retire_existing_review_artifact(self):
        result = self._run(
            r"""
            import hashlib
            import json
            import pathlib
            import zipfile

            import msc_ingest_node as n

            root = pathlib.Path(n.DATA_DIR).parent
            package_path = root / "learning-thor-bad.zip"
            screenshot = b"trusted-screenshot"
            timeline = b"# Timeline\nthis member will fail expected hash verification\n"
            screenshot_rel = "Source Screenshots/2026-09-15 Live/15621.jpg"
            timeline_rel = "Thor-Ellie Timeline 2026-09-15.md"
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
                    "sha256": "0" * 64,
                    "event_date_from_path": "2026-09-15",
                    "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                    "artifact_class": "CURRENT_TIMELINE",
                    "source_tier": "TIMELINE_DERIVED_FROM_TIER1",
                    "ellie_side_evidence": True,
                    "thor_growth_evidence": False,
                    "raw_source": False,
                    "notes": "Intentionally invalid expected hash.",
                    "duplicate_group_size": 1,
                    "duplicate_paths": "",
                },
            ]
            manifest_bytes = ("\n".join(json.dumps(row) for row in rows) + "\n").encode()
            package_root = "MSC_Learning_Thor_Ingest/"
            with zipfile.ZipFile(package_path, "w") as zf:
                zf.writestr(package_root + "00_MSC_INGEST_README.md", "# MSC Learning Thor Full Ingest Package")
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
                zf.writestr(package_root + "01_FILE_MANIFEST.jsonl", manifest_bytes)
                zf.writestr(package_root + "raw_project/" + screenshot_rel, screenshot)
                zf.writestr(package_root + "raw_project/" + timeline_rel, timeline)

            old_job = "ing_existing_review"
            n.STORE.create_job(
                job_id=old_job,
                source_name="legacy-screenshot.jpg",
                source_path="/legacy/15621.jpg",
                source_sha256=hashlib.sha256(b"legacy-source-two").hexdigest(),
                size_bytes=len(screenshot),
                source_project=None,
            )
            staged = n.STAGE_DIR / old_job / "legacy" / "15621.jpg"
            staged.parent.mkdir(parents=True, exist_ok=True)
            staged.write_bytes(screenshot)
            n.STORE.add_artifact(
                {
                    "id": "art_existing_review",
                    "job_id": old_job,
                    "relative_path": screenshot_rel,
                    "sha256": hashlib.sha256(screenshot).hexdigest(),
                    "size_bytes": len(screenshot),
                    "media_type": "image/jpeg",
                    "artifact_type": "image_media",
                    "domain": "multimodal",
                    "person_ref": None,
                    "confidence": 0.95,
                    "proposed_route": "multimodal/unassigned",
                    "disposition": "REVIEW_REQUIRED",
                    "status": "STAGED",
                    "staged_path": str(staged),
                    "reason": "existing unresolved review artifact",
                    "metadata": {},
                }
            )
            n.STORE.finish_job(
                old_job,
                status="STAGED",
                disposition="REVIEW_REQUIRED",
                summary={"authoritative_write_performed": False},
            )

            try:
                n.process_source(package_path, assume_settled=True)
            except ValueError as exc:
                assert "trusted package sha256 mismatch" in str(exc), exc
            else:
                raise AssertionError("invalid package unexpectedly succeeded")

            existing = n.STORE.get_artifact("art_existing_review")
            assert existing["status"] == "STAGED", existing
            assert existing["disposition"] == "REVIEW_REQUIRED", existing
            assert existing["staged_path"] == str(staged), existing
            assert staged.is_file(), staged

            legacy = n.STORE.get_job(old_job, include_artifacts=True)
            assert legacy["status"] == "STAGED", legacy
            assert legacy["disposition"] == "REVIEW_REQUIRED", legacy
            print("MSC_TRUSTED_PACKAGE_FAILURE_ISOLATION_PASS")
            """
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("MSC_TRUSTED_PACKAGE_FAILURE_ISOLATION_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
