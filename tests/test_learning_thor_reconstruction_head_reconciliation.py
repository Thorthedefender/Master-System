import hashlib
import json
import unittest

from services.migrations.msc_learning_thor_reconstruction_head_reconciliation import (
    CURRENT_PATH, POINTER_PATH, assess_historical_reconstruction_head,
)


class HistoricalReconstructionHeadReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.pointer = json.dumps({
            "artifact": "Thor-Els Historical Reconstruction Current Head",
            "updated_through": {"complete_through": "2025-01-01 EOD",
                                "visible_through": "2025-01-02 ~00:00 boundary",
                                "next_ingest": "2025-01-02"},
            "historical_wall": {"private_payload": "never returned"},
        }).encode()
        self.current = (
            "# Reconstruction\nCanonical historical horizon: older header\n"
            "# 1. Updated reconstruction cursor\n```text\n"
            "Historical reconstruction complete through: 2024-12-31 EOD\n"
            "Historical reconstruction visible through: 2025-01-01 ~01:00 PARTIAL\n"
            "Next ingest date: 2025-01-01 continuation\n```\n"
            "# 2. Updated reconstruction cursor\n```text\n"
            "Historical reconstruction complete through: 2025-01-01 EOD\n"
            "Historical reconstruction visible through: 2025-01-02 ~11:42 PARTIAL\n"
            "Next ingest date: 2025-01-02 continuation\n"
            "Private narrative: never returned\n```\n"
        ).encode()
        self.pi = {"path": POINTER_PATH, "file_id": "pointer", "version_id": "5"}
        self.ci = {"path": CURRENT_PATH, "file_id": "current", "version_id": "8"}
        self.lock = {"source_project": "Learning Thor", "records": [
            {**self.pi, "size_bytes": len(self.pointer)},
            {**self.ci, "size_bytes": len(self.current)},
        ]}

    def assess(self, **overrides):
        args = dict(inventory_lock=self.lock, pointer_bytes=self.pointer,
                    pointer_identity=self.pi, current_bytes=self.current, current_identity=self.ci)
        args.update(overrides)
        return assess_historical_reconstruction_head(**args)

    def test_last_explicit_cursor_not_header_or_earlier_section(self):
        r = self.assess()
        self.assertEqual(r["observed_divergence"], "POINTER_BEHIND_DECLARED_CURRENT_CURSOR")
        self.assertEqual(r["current"]["cursor"]["visible_through"], "2025-01-02 ~11:42 PARTIAL")
        self.assertEqual(r["current"]["cursor"]["next_ingest"], "2025-01-02 continuation")
        self.assertEqual(r["status"], "LOCK_METADATA_MATCH_BYTE_IDENTITY_UNVERIFIED")
        self.assertNotIn("never returned", repr(r))

    def test_different_version_cannot_establish_locked_identity(self):
        r = self.assess(current_identity={**self.ci, "version_id": "1"})
        self.assertEqual(r["status"], "SOURCE_VERSION_OR_SIZE_MISMATCH")
        self.assertFalse(r["current"]["lock_identity_match"])
        self.assertFalse(r["native_cursor_promotion_permitted"])

    def test_supplied_hash_match_still_requires_review(self):
        for record, data in zip(self.lock["records"], (self.pointer, self.current)):
            record["sha256"] = hashlib.sha256(data).hexdigest()
        r = self.assess()
        self.assertEqual(r["status"], "SUPPLIED_LOCK_BYTES_MATCH_REVIEW_REQUIRED")
        self.assertTrue(r["owner_review_required"])
        self.assertFalse(r["source_parity_verified"])
        self.assertIsNone(r["selected_native_head"])
        for key in ("historical_state_mutated", "live_state_mutated", "source_evidence_mutated", "later_completeness_inferred"):
            self.assertFalse(r[key])

    def test_digest_mismatch_visible(self):
        self.lock["records"][0]["sha256"] = "0" * 64
        self.assertEqual(self.assess()["status"], "SOURCE_DIGEST_MISMATCH")

    def test_missing_source_unknown(self):
        r = self.assess(current_bytes=None)
        self.assertEqual(r["status"], "SOURCE_RECOVERY_PENDING")
        self.assertEqual(r["observed_divergence"], "UNKNOWN_MISSING_SOURCE")
        self.assertIsNone(r["current"]["cursor"])

    def test_invalid_final_section_never_falls_back(self):
        with self.assertRaisesRegex(ValueError, "missing final cursor block"):
            self.assess(current_bytes=self.current + b"# 3. Updated reconstruction cursor\nNot recovered\n")

    def test_duplicate_final_field_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate final cursor field"):
            self.assess(current_bytes=self.current.replace(b"Private narrative:", b"Next ingest date:"))

    def test_partial_cannot_skip_next_ingest_day(self):
        with self.assertRaisesRegex(ValueError, "partial cursor"):
            self.assess(current_bytes=self.current.replace(b"2025-01-02 continuation", b"2025-01-03"))

    def test_pointer_ahead_conflict_is_not_promotion(self):
        raw = self.pointer.replace(b"~00:00", b"~20:00")
        r = self.assess(pointer_bytes=raw)
        self.assertEqual(r["observed_divergence"], "POINTER_AHEAD_CONFLICT")
        self.assertFalse(r["native_cursor_promotion_permitted"])

    def test_duplicate_lock_path_rejected(self):
        self.lock["records"].append(dict(self.lock["records"][0]))
        with self.assertRaisesRegex(ValueError, "exactly one record"):
            self.assess()

    def test_wrong_path_rejected(self):
        with self.assertRaisesRegex(ValueError, "path missing/mismatched"):
            self.assess(current_identity={**self.ci, "path": POINTER_PATH})


if __name__ == "__main__":
    unittest.main()
