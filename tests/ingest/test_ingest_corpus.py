import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_corpus import (  # noqa: E402
    detect_corpus_package,
    entry_hints,
    existing_match_paths,
    package_summary,
    reprocess_existing,
)
from msc_ingest_store import IngestStore  # noqa: E402


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def make_package(path: Path) -> tuple[bytes, bytes]:
    image_a = b"fake-image-a"
    image_b = image_a
    calibration = b'{"threshold": 0.5}'
    timeline = (
        "# Thor-Ellie Timeline\n"
        "### Source archive\n"
        "- /Learning Thor/Source Screenshots/2026-09-15 Live/15621.jpg\n"
    ).encode()
    rows = [
        {
            "relative_path": "Source Screenshots/2026-09-15 Live/15621.jpg",
            "filename": "15621.jpg",
            "extension": ".jpg",
            "size_bytes": len(image_a),
            "sha256": sha(image_a),
            "event_date_from_path": "2026-09-15",
            "era": "CURRENT_HOUSE_C_POST_BREAKUP",
            "artifact_class": "RAW_SCREENSHOT",
            "source_tier": "TIER_1",
            "ellie_side_evidence": True,
            "thor_growth_evidence": False,
            "raw_source": True,
            "notes": "",
        },
        {
            "relative_path": "Source Screenshots/2026-09-15 Live/15621-copy.jpg",
            "filename": "15621-copy.jpg",
            "extension": ".jpg",
            "size_bytes": len(image_b),
            "sha256": sha(image_b),
            "event_date_from_path": "2026-09-15",
            "era": "CURRENT_HOUSE_C_POST_BREAKUP",
            "artifact_class": "RAW_SCREENSHOT",
            "source_tier": "TIER_1",
            "ellie_side_evidence": True,
            "thor_growth_evidence": False,
            "raw_source": True,
            "notes": "duplicate",
        },
        {
            "relative_path": "Thor-Ellie Timeline 2026-09-15.md",
            "filename": "Thor-Ellie Timeline 2026-09-15.md",
            "extension": ".md",
            "size_bytes": len(timeline),
            "sha256": sha(timeline),
            "event_date_from_path": "2026-09-15",
            "era": "CURRENT_HOUSE_C_POST_BREAKUP",
            "artifact_class": "CURRENT_TIMELINE",
            "source_tier": "TIER_2",
            "ellie_side_evidence": True,
            "thor_growth_evidence": False,
            "raw_source": False,
            "notes": "",
        },
        {
            "relative_path": "Calibration State.json",
            "filename": "Calibration State.json",
            "extension": ".json",
            "size_bytes": len(calibration),
            "sha256": sha(calibration),
            "event_date_from_path": "",
            "era": "CROSS_ERA_OR_MODEL",
            "artifact_class": "CALIBRATION",
            "source_tier": "MODEL",
            "ellie_side_evidence": False,
            "thor_growth_evidence": False,
            "raw_source": False,
            "notes": "candidate only",
        },
    ]
    root = "MSC_Learning_Thor_Ingest"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(root + "/01_FILE_MANIFEST.jsonl", "\n".join(json.dumps(x) for x in rows))
        zf.writestr(root + "/04_PACKAGE_SUMMARY.json", json.dumps({
            "package_version": "MSC-LT-INGEST-1.0",
            "raw_project_file_count": 4,
        }))
        prefix = root + "/raw_project/"
        zf.writestr(prefix + rows[0]["relative_path"], image_a)
        zf.writestr(prefix + rows[1]["relative_path"], image_b)
        zf.writestr(prefix + rows[2]["relative_path"], timeline)
        zf.writestr(prefix + rows[3]["relative_path"], calibration)
    return image_a, image_b


class IngestCorpusTests(unittest.TestCase):
    def test_detects_decoder_links_duplicates_and_safe_calibration(self):
        with tempfile.TemporaryDirectory() as td:
            zpath = Path(td) / "corpus.zip"
            make_package(zpath)
            with zipfile.ZipFile(zpath) as zf:
                package = detect_corpus_package(zf)
            self.assertIsNotNone(package)
            assert package is not None
            summary = package_summary(package)
            self.assertEqual(summary["project_name"], "Learning Thor")
            self.assertEqual(summary["project_ref"], "learning-thor")
            self.assertEqual(summary["control_entry_count"], 2)
            controls = package["control_entries"]
            self.assertTrue(all(x["artifact_class"] == "INGEST_PACKAGE_CONTROL" for x in controls))
            self.assertTrue(entry_hints(controls[0], package)["destination"].startswith("project/learning-thor/"))
            shots = [x for x in package["entries"] if x["artifact_class"] == "RAW_SCREENSHOT"]
            first = next(x for x in shots if x["filename"] == "15621.jpg")
            duplicate = next(x for x in shots if x["filename"] == "15621-copy.jpg")
            self.assertEqual(first["decoder"]["status"], "linked_prior_canonical_decode")
            self.assertEqual(duplicate["decoder"]["status"], "linked_prior_decode_via_duplicate_sha")
            self.assertTrue(duplicate["duplicate"]["zero_additional_evidence_credit"])
            calibration = next(x for x in package["entries"] if x["artifact_class"] == "CALIBRATION")
            hints = entry_hints(calibration, package)
            self.assertTrue(hints["candidate_only"])
            self.assertTrue(hints["auto_stage"])
            self.assertTrue(hints["destination"].startswith("calibration/candidates/"))

    def test_reconciles_flattened_staged_artifact_by_verified_sha(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            zpath = root / "corpus.zip"
            image, _ = make_package(zpath)
            with zipfile.ZipFile(zpath) as zf:
                package = detect_corpus_package(zf)
            assert package is not None

            store = IngestStore(root / "ingest.sqlite3")
            store.create_job(
                job_id="ing-old",
                source_name="15621.jpg",
                source_path="/old/15621.jpg",
                source_sha256="f" * 64,
                size_bytes=len(image),
                source_project=None,
            )
            store.add_artifact({
                "id": "art-old",
                "job_id": "ing-old",
                "relative_path": "15621.jpg",
                "sha256": sha(image),
                "size_bytes": len(image),
                "media_type": "image/jpeg",
                "artifact_type": "image_media",
                "domain": "multimodal",
                "person_ref": None,
                "confidence": 0.95,
                "proposed_route": "multimodal/unassigned",
                "disposition": "REVIEW_REQUIRED",
                "status": "STAGED",
                "staged_path": "/staging/15621.jpg",
                "reason": "old multimodal gate",
                "metadata": {},
            })
            store.finish_job(
                "ing-old",
                status="STAGED",
                disposition="REVIEW_REQUIRED",
                summary={"artifact_count": 1},
            )
            planned = existing_match_paths(store, package)
            self.assertIn("Source Screenshots/2026-09-15 Live/15621.jpg", planned)

            result = reprocess_existing(store, package)
            self.assertEqual(result["reconciled_artifacts"], 1)
            artifact = store.get_job("ing-old")["artifacts"][0]
            self.assertEqual(artifact["relative_path"], "Source Screenshots/2026-09-15 Live/15621.jpg")
            self.assertEqual(artifact["domain"], "archive")
            self.assertEqual(artifact["artifact_type"], "raw_screenshot")
            self.assertEqual(artifact["disposition"], "AUTO_STAGE")
            self.assertEqual(artifact["metadata"]["decoder"]["status"], "linked_prior_canonical_decode")
            self.assertTrue(artifact["metadata"]["corpus"]["manifest_sha_verified"])


if __name__ == "__main__":
    unittest.main()
