import io
import json
import sys
import unittest
import zipfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_classifier import classify_artifact
from msc_ingest_package import parse_learning_thor_package, verify_manifest_artifact


class LearningThorPackageTests(unittest.TestCase):
    def _package(self) -> io.BytesIO:
        out = io.BytesIO()
        screenshot = b"fake-jpeg-bytes"
        timeline = (
            b"# Thor-Ellie Timeline 2026-09-15\n"
            b"**Timezone:** America/Chicago (CDT)\n"
            b"## 07:39-07:42 - Direct DM / work-life return\n"
            b"- **07:39 Els:** `Nice`\n"
            b"**07:40 Els** (formal reply to Thor): "
            b"`Meeting with friends and family`\n"
            b"**07:42 Thor - formal reply to Els**  \n"
            b"`Oooo sounds hella funn`\n"
            b"### Decode\n"
            b"`R = [999,999,999,999,999]` must never cross the raw bridge.\n"
            b"### Source archive\n"
            b"- /Learning Thor/Source Screenshots/2026-09-15 Live/15621.jpg\n"
        )
        recovered_current = b"recovered-current"
        recovered_historical = b"recovered-historical"
        rows = [
            {
                "relative_path": "Source Screenshots/2026-09-15 Live/15621.jpg",
                "filename": "15621.jpg",
                "extension": ".jpg",
                "size_bytes": len(screenshot),
                "sha256": __import__("hashlib").sha256(screenshot).hexdigest(),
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
                "relative_path": "CURRENT_RECOVERED_UNSORTED/late.jpg",
                "filename": "late.jpg",
                "extension": ".jpg",
                "size_bytes": len(recovered_current),
                "sha256": __import__("hashlib").sha256(recovered_current).hexdigest(),
                "event_date_from_path": "2026-09-27",
                "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                "artifact_class": "RAW_SCREENSHOT_CURRENT_RECOVERED",
                "source_tier": "TIER1_RAW_SCREENSHOT_RECOVERED",
                "ellie_side_evidence": True,
                "thor_growth_evidence": False,
                "raw_source": True,
                "notes": "Recovered current screenshot; review before live mutation.",
                "duplicate_group_size": 1,
                "duplicate_paths": "",
            },
            {
                "relative_path": "HISTORICAL_RAW_SCREENSHOTS/2025-10-20/old.jpg",
                "filename": "old.jpg",
                "extension": ".jpg",
                "size_bytes": len(recovered_historical),
                "sha256": __import__("hashlib").sha256(recovered_historical).hexdigest(),
                "event_date_from_path": "2025-10-20",
                "era": "HISTORICAL_PRE_2026_RAW",
                "artifact_class": "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
                "source_tier": "TIER1_RAW_SCREENSHOT_RECOVERED",
                "ellie_side_evidence": True,
                "thor_growth_evidence": False,
                "raw_source": True,
                "notes": "Recovered historical screenshot.",
                "duplicate_group_size": 1,
                "duplicate_paths": "",
            },
            {
                "relative_path": "Thor-Ellie Timeline 2026-09-15.md",
                "filename": "Thor-Ellie Timeline 2026-09-15.md",
                "extension": ".md",
                "size_bytes": len(timeline),
                "sha256": __import__("hashlib").sha256(timeline).hexdigest(),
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
        with zipfile.ZipFile(out, "w") as zf:
            zf.writestr(root + "00_MSC_INGEST_README.md", "# MSC Learning Thor Full Ingest Package")
            zf.writestr(
                root + "05_Growth_Fix_Repair_Conversation_Supplement.md",
                (
                    "# Growth repair conversation supplement\n\n"
                    "Recovered from project conversation history because the "
                    "original standalone tracker artifact is not present.\n"
                ),
            )
            zf.writestr(
                root + "04_PACKAGE_SUMMARY.json",
                json.dumps(
                    {
                        "package_version": "MSC-LT-INGEST-1.0",
                        "raw_project_file_count": 4,
                        "raw_screenshot_count": 3,
                        "historical_raw_screenshot_pixels_present": False,
                    }
                ),
            )
            zf.writestr(
                root + "01_FILE_MANIFEST.jsonl",
                "\n".join(json.dumps(row) for row in rows) + "\n",
            )
            zf.writestr(root + "raw_project/Source Screenshots/2026-09-15 Live/15621.jpg", screenshot)
            zf.writestr(root + "raw_project/CURRENT_RECOVERED_UNSORTED/late.jpg", recovered_current)
            zf.writestr(root + "raw_project/HISTORICAL_RAW_SCREENSHOTS/2025-10-20/old.jpg", recovered_historical)
            zf.writestr(root + "raw_project/Thor-Ellie Timeline 2026-09-15.md", timeline)
        out.seek(0)
        return out

    def test_package_manifest_restores_provenance_and_canonical_reference(self):
        with zipfile.ZipFile(self._package(), "r") as zf:
            manifest = parse_learning_thor_package(zf)

        self.assertIsNotNone(manifest)
        self.assertEqual(manifest["source_project"], "Learning Thor")
        screenshot = next(
            item for item in manifest["artifacts"]
            if item.get("artifact_class") == "RAW_SCREENSHOT"
        )
        self.assertEqual(screenshot["domain"], "knowledge")
        self.assertEqual(screenshot["event_date_from_path"], "2026-09-15")
        self.assertEqual(screenshot["related_person_refs"], ["Thor", "Els"])
        self.assertTrue(screenshot["canonical_decode_available"])
        self.assertEqual(
            screenshot["canonical_reference_paths"],
            ["Thor-Ellie Timeline 2026-09-15.md"],
        )

        self.assertTrue(
            screenshot["canonical_interaction_decode_available"]
        )
        decode = screenshot["canonical_interaction_decode"][0]
        self.assertEqual(decode["channel"], "direct_dm")
        self.assertEqual(decode["channel_type"], "direct_dm")
        self.assertEqual(
            decode["channel_source_confidence"],
            "canonical_reference_heading",
        )
        self.assertEqual(
            decode["source_timezone"],
            "America/Chicago (CDT)",
        )
        self.assertEqual(len(decode["messages"]), 3)
        self.assertEqual(decode["messages"][0]["text"], "Nice")
        self.assertEqual(
            decode["messages"][1]["target_label"],
            "Thor",
        )
        self.assertTrue(decode["messages"][1]["formal_reply"])
        reply = decode["messages"][1]["reply_target_metadata"]
        self.assertEqual(
            reply["schema"],
            "MSC-LT-TELEGRAM-REPLY-METADATA-1.0",
        )
        self.assertTrue(reply["explicit_reply_metadata"])
        self.assertEqual(reply["target_label"], "Thor")
        self.assertIsNone(reply["target_message_key"])
        self.assertEqual(
            reply["raw_reply_descriptor"],
            "(formal reply to Thor)",
        )
        self.assertFalse(reply["adjacency_inferred"])
        self.assertEqual(
            reply["source_confidence"],
            "canonical_reference_explicit_reply_metadata",
        )
        self.assertFalse(decode["ocr_performed"])
        self.assertFalse(decode["image_semantics_inferred"])

        classification = classify_artifact(
            screenshot["path"],
            hints=screenshot,
        )
        self.assertEqual(classification.disposition, "REVIEW_REQUIRED")
        self.assertEqual(classification.domain, "knowledge")
        self.assertIsNone(classification.person_ref)

        recovered = {
            item["artifact_class"]: item
            for item in manifest["artifacts"]
            if item.get("artifact_class") in {
                "RAW_SCREENSHOT_CURRENT_RECOVERED",
                "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
            }
        }
        self.assertEqual(
            recovered["RAW_SCREENSHOT_CURRENT_RECOVERED"]["domain"],
            "knowledge",
        )
        self.assertIn(
            "recovered-current-screenshots",
            recovered["RAW_SCREENSHOT_CURRENT_RECOVERED"]["destination"],
        )
        self.assertEqual(
            recovered["RAW_SCREENSHOT_CURRENT_RECOVERED"][
                "event_date_from_path"
            ],
            "2026-09-27",
        )
        self.assertIn(
            "recovered-historical-screenshots",
            recovered["RAW_SCREENSHOT_HISTORICAL_RECOVERED"]["destination"],
        )
        self.assertEqual(
            recovered["RAW_SCREENSHOT_HISTORICAL_RECOVERED"][
                "event_date_from_path"
            ],
            "2025-10-20",
        )

        supplement = next(
            item for item in manifest["artifacts"]
            if item.get("artifact_class")
            == "CONVERSATION_DERIVED_SUPPLEMENT"
        )
        self.assertEqual(
            supplement["artifact_type"],
            "conversation_derived_supplement",
        )
        self.assertEqual(
            supplement["destination"],
            "project/learning-thor/conversation-recovery",
        )
        self.assertEqual(
            supplement["source_tier"],
            "CONVERSATION_DERIVED_SUPPLEMENT",
        )
        self.assertEqual(supplement["evidence_credit"], "none")
        self.assertFalse(supplement["raw_source"])
        recovery = supplement["conversation_recovery"]
        self.assertEqual(
            recovery["schema"],
            "MSC-LT-CONVERSATION-RECOVERY-1.0",
        )
        self.assertEqual(
            recovery["canonical_source_label"],
            "Growth_Repair_Conversation_Supplement_2026-09-27",
        )
        self.assertEqual(recovery["recovery_scope"], "growth_repair")
        self.assertTrue(recovery["conversation_derived"])
        self.assertFalse(
            recovery["original_standalone_artifact_present"]
        )
        self.assertFalse(
            recovery["original_standalone_artifact_identity_established"]
        )
        self.assertTrue(
            recovery["supplement_bytes_are_not_original_artifact_bytes"]
        )
        self.assertEqual(
            recovery["source_identity_applies_to"],
            "supplement_bytes_only",
        )
        self.assertFalse(
            recovery["may_masquerade_as_original_artifact"]
        )
        self.assertFalse(
            recovery["may_create_direct_evidence_by_provenance_alone"]
        )

    def test_gap014_growth_repair_supplement_stays_reviewable_not_original(self):
        with zipfile.ZipFile(self._package(), "r") as zf:
            manifest = parse_learning_thor_package(zf)
            supplements = [
                item for item in manifest["artifacts"]
                if item.get("artifact_class") == "CONVERSATION_DERIVED_SUPPLEMENT"
            ]
            self.assertEqual(len(supplements), 1)
            supplement = supplements[0]
            self.assertIn(b"Recovered from project conversation history",
                          zf.read(supplement["path"]))
        self.assertEqual(supplement["source_kind"], "conversation_recovery_supplement")
        self.assertEqual(supplement["content_origin"], "conversation_derived_recovery")
        self.assertTrue(supplement["project_scoped"])
        self.assertFalse(supplement["raw_source"])
        self.assertEqual(supplement["evidence_credit"], "none")
        recovery = supplement["conversation_recovery"]
        self.assertEqual(recovery["recovery_scope"], "growth_repair")
        self.assertTrue(recovery["semantic_promotion_requires_owner_review"])
        for key in (
            "original_standalone_artifact_identity_established",
            "may_claim_original_artifact_hash",
            "may_claim_original_artifact_timestamp",
            "may_create_direct_evidence_by_provenance_alone",
            "derived_engines_may_relabel_as_original",
        ):
            with self.subTest(key=key):
                self.assertIs(recovery[key], False)

    def test_sweep02_cross_era_manifest_recovery_cannot_claim_raw_authority(self):
        import hashlib

        root = "MSC_Learning_Thor_Ingest/"
        rel = "06_Cross_Era_Conversation_Supplement.md"
        payload = (b"# Recovered discussion\n"
                   b"## 07:39-07:42 - alleged direct DM\n"
                   b"- **07:39 Els:** `Synthetic recovered quotation`\n"
                   b"### Source archive\n"
                   b"- /Learning Thor/Source Screenshots/2026-09-15 Live/15621.jpg\n")
        digest = hashlib.sha256(payload).hexdigest()
        out = io.BytesIO()
        with zipfile.ZipFile(self._package()) as original, zipfile.ZipFile(out, "w") as changed:
            for name in original.namelist():
                data = original.read(name)
                if name.endswith("04_PACKAGE_SUMMARY.json"):
                    summary = json.loads(data)
                    summary["raw_project_file_count"] += 1
                    data = json.dumps(summary).encode()
                elif name.endswith("01_FILE_MANIFEST.jsonl"):
                    row = {
                        "relative_path": rel, "filename": rel,
                        "artifact_class": "CURRENT_TIMELINE", "source_tier": "tier1",
                        "raw_source": True, "ellie_side_evidence": True,
                        "event_date_from_path": "2026-09-15",
                        "sha256": digest, "size_bytes": len(payload),
                    }
                    data += (json.dumps(row) + "\n").encode()
                changed.writestr(name, data)
            changed.writestr(root + "raw_project/" + rel, payload)
        with zipfile.ZipFile(out) as package:
            manifest = parse_learning_thor_package(package)
            row = next(item for item in manifest["artifacts"] if item["path"].endswith(rel))
            self.assertEqual(package.read(row["path"]), payload)
        verify_manifest_artifact(row, sha256=digest, size_bytes=len(payload))
        self.assertEqual(row["expected_sha256"], digest)
        self.assertEqual(row["conversation_recovery"]["recovery_scope"], "cross_era")
        self.assertEqual(row["artifact_class"], "CONVERSATION_DERIVED_SUPPLEMENT")
        self.assertEqual(row["source_tier"], "CONVERSATION_DERIVED_SUPPLEMENT")
        self.assertEqual(row["domain"], "archive")
        self.assertFalse(row["raw_source"])
        self.assertFalse(row["ellie_side_evidence"])
        self.assertEqual(row["event_date_from_path"], "")
        self.assertEqual(row["evidence_credit"], "none")
        self.assertFalse(row["conversation_recovery"]["may_claim_original_artifact_hash"])
        screenshot = next(item for item in manifest["artifacts"]
                          if item["path"].endswith("/15621.jpg"))
        self.assertNotIn(rel, str(screenshot["canonical_reference_paths"]))
        self.assertNotIn("Synthetic recovered quotation",
                         str(screenshot["canonical_interaction_decode"]))

    def test_trusted_manifest_hash_mismatch_fails_closed(self):
        with zipfile.ZipFile(self._package(), "r") as zf:
            manifest = parse_learning_thor_package(zf)
        screenshot = next(
            item for item in manifest["artifacts"]
            if item.get("artifact_class") == "RAW_SCREENSHOT"
        )
        with self.assertRaises(ValueError):
            verify_manifest_artifact(
                screenshot,
                sha256="0" * 64,
                size_bytes=screenshot["manifest_size_bytes"],
            )


if __name__ == "__main__":
    unittest.main()
