import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class ScreenshotArchiveLinkageTests(unittest.TestCase):
    def test_learning_thor_screenshot_links_to_exact_archive_identity(self):
        with tempfile.TemporaryDirectory(prefix="msc-screenshot-link-") as td:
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
                    "MSC_INGEST_AUTO_SCAN": "false",
                    "MSC_INGEST_SETTLE_SECONDS": "0",
                }
            )

            script = textwrap.dedent(
                r"""
                import hashlib
                import json
                import pathlib
                import zipfile
                import msc_ingest_node as n

                source = pathlib.Path(n.DROP_DIR) / "LearningThor.zip"
                screenshot = b"fake-jpeg-bytes"
                timeline = (
                    b"# Thor-Ellie Timeline 2026-09-15\n"
                    b"**Timezone:** America/Chicago (CDT)\n"
                    b"## 07:39-07:42 - Direct DM / work-life return\n"
                    b"- **07:39 Els:** `Nice`\n"
                    b"### Source archive\n"
                    b"- /Learning Thor/Source Screenshots/2026-09-15 Live/15621.jpg\n"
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
                root = "MSC_Learning_Thor_Ingest/"
                with zipfile.ZipFile(source, "w") as zf:
                    zf.writestr(
                        root + "00_MSC_INGEST_README.md",
                        "# MSC Learning Thor Full Ingest Package",
                    )
                    zf.writestr(
                        root + "04_PACKAGE_SUMMARY.json",
                        json.dumps(
                            {
                                "package_version": "MSC-LT-INGEST-1.0",
                                "raw_project_file_count": 2,
                                "raw_screenshot_count": 1,
                                "historical_raw_screenshot_pixels_present": False,
                            }
                        ),
                    )
                    zf.writestr(
                        root + "01_FILE_MANIFEST.jsonl",
                        "\n".join(json.dumps(row) for row in rows) + "\n",
                    )
                    zf.writestr(
                        root + "raw_project/Source Screenshots/2026-09-15 Live/15621.jpg",
                        screenshot,
                    )
                    zf.writestr(
                        root + "raw_project/Thor-Ellie Timeline 2026-09-15.md",
                        timeline,
                    )

                result = n.process_source(source, assume_settled=True)
                assert result["deduplicated"] is False, result
                screenshot_artifact = next(
                    item for item in result["job"]["artifacts"]
                    if (
                        (item.get("metadata") or {}).get("package") or {}
                    ).get("artifact_class") == "RAW_SCREENSHOT"
                )
                metadata = screenshot_artifact["metadata"]
                link = metadata["screenshot_archive_link"]
                identity = metadata["source_identity"]
                archive = metadata["raw_source_archive"]

                assert link["schema"] == "MSC-SCREENSHOT-ARCHIVE-LINK-1.0"
                assert link["status"] == "linked"
                assert link["artifact_id"] == screenshot_artifact["id"]
                assert link["relative_path"] == screenshot_artifact["relative_path"]
                assert link["source_identity"]["content_identity"] == identity["content_identity"]
                assert link["source_identity"]["occurrence_identity"] == identity["occurrence_identity"]
                assert link["source_identity"]["evidence_anchor_id"] == identity["evidence_anchor_id"]
                assert link["immutable_archive"]["archive_path"] == archive["archive_path"]
                assert link["immutable_archive"]["sha256"] == archive["sha256"]
                assert link["immutable_archive"]["immutable"] is True
                assert link["immutable_archive"]["write_once"] is True
                assert link["filename_only_link_is_authoritative"] is False
                assert link["derived_engines_may_rewrite"] is False

                section = metadata["package"]["canonical_interaction_decode"][0]
                refs = section["linked_screenshot_archive_refs"]
                exact = next(
                    item for item in refs
                    if item.get("requested_filename") == "15621.jpg"
                )
                assert exact["status"] == "linked"
                assert exact["artifact_id"] == screenshot_artifact["id"]
                assert exact["link_basis"] == "unique_job_filename_match"
                assert exact["source_identity"]["content_identity"] == identity["content_identity"]

                duplicate = dict(link)
                duplicate["artifact_id"] = "art_duplicate"
                unresolved = n._resolve_screenshot_archive_refs(
                    ["15621.jpg"],
                    {"15621.jpg": [link, duplicate]},
                )
                assert unresolved == [
                    {
                        "schema": "MSC-SCREENSHOT-ARCHIVE-LINK-1.0",
                        "status": "unresolved_ambiguous_filename",
                        "requested_filename": "15621.jpg",
                        "candidate_artifact_ids": [
                            screenshot_artifact["id"],
                            "art_duplicate",
                        ],
                        "link_authority": "evidence_engine",
                        "source_identity_established": False,
                        "filename_only_link_is_authoritative": False,
                        "derived_engines_may_rewrite": False,
                    }
                ]

                print("MSC_SCREENSHOT_ARCHIVE_LINKAGE_PASS")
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
            self.assertEqual(
                result.returncode,
                0,
                msg=result.stdout + result.stderr,
            )
            self.assertIn(
                "MSC_SCREENSHOT_ARCHIVE_LINKAGE_PASS",
                result.stdout,
            )


if __name__ == "__main__":
    unittest.main()
