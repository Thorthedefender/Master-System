import hashlib
import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_pr33_parallel_run import (
    PLAN_SCHEMA, EVIDENCE_SCHEMA, review_parallel_run,
)


class ParallelRunReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.build = "a"*40
        self.lock = "b"*64
        self.input = "c"*64
        self.plan = {"schema": PLAN_SCHEMA, "project_id": "Learning Thor",
                     "source_build_id": "source-v2", "destination_build_commit": self.build,
                     "source_lock_sha256": self.lock, "fixtures": [
                         {"fixture_id": "chain", "fixture_input_sha256": self.input,
                          "behavior": "ENGINE_CHAIN", "capability_ids": ["CAP-001", "CAP-262", "CAP-483"],
                          "pat_ids": ["PAT-001"]}]}
        self.evidence = {"schema": EVIDENCE_SCHEMA, "project_id": "Learning Thor",
                         "source_lock_sha256": self.lock, "command_misses": None, "pairs": [
                             {"fixture_id": "chain", "source_trace": self.trace(True),
                              "destination_trace": self.trace(False)}]}

    def trace(self, source):
        ref = "source.json" if source else "dest.json"
        content = ref.encode()
        (self.root / ref).write_bytes(content)
        return {"schema": "MSC-INTERACTIVE-WORKFLOW-TRACE-1.0",
                "role": "SOURCE_PROJECT" if source else "DESTINATION_MSC",
                "project_id": "Learning Thor", "fixture_id": "chain",
                "build_id": "source-v2" if source else self.build,
                "capture_ref": ref, "capture_sha256": hashlib.sha256(content).hexdigest(),
                "fixture_input_sha256": self.input,
                "steps": [{"step_key": "start", "trigger_mode": "USER_EXPLICIT", "depends_on": [],
                           "context_sha256": "d"*64, "outcome": "COMPLETED",
                           "receipt_contract_sha256": "e"*64},
                          {"step_key": "chain", "trigger_mode": "AUTOMATIC_CHAIN", "depends_on": ["start"],
                           "context_sha256": "d"*64, "outcome": "COMPLETED",
                           "receipt_contract_sha256": "e"*64}]}

    def review(self):
        return review_parallel_run(plan=self.plan, evidence=self.evidence,
                                   capture_root=self.root, expected_build_commit=self.build,
                                   expected_source_lock_sha256=self.lock)

    def test_match_does_not_grant_acceptance(self):
        result = self.review()
        self.assertTrue(result["all_planned_fixture_metadata_and_capture_bytes_match"])
        self.assertFalse(result["behavioral_acceptance_granted"])
        self.assertEqual(len(result["unmapped_capability_ids"]), 480)
        self.assertEqual(result["matching_fixture_capability_mappings_by_original_number_range"],
                         {"audit_1": 1, "sweep_02_new": 1, "sweep_03_new": 1})

    def test_missing_capture_is_not_pass(self):
        self.evidence["pairs"] = []
        self.assertEqual(self.review()["fixtures"][0]["issues"], ["MISSING_PAIRED_CAPTURE"])

    def test_hash_mismatch_blocks_match(self):
        (self.root / "dest.json").write_bytes(b"changed")
        result = self.review()
        self.assertFalse(result["all_planned_fixture_metadata_and_capture_bytes_match"])
        self.assertEqual(result["fixtures"][0]["issues"], ["CAPTURE_BYTES_NOT_VERIFIED"])

    def test_automatic_to_manual_is_next_sweep_candidate(self):
        self.evidence["pairs"][0]["destination_trace"]["steps"][1]["trigger_mode"] = "USER_EXPLICIT"
        result = self.review()
        self.assertEqual(result["next_sweep_review_candidates"][0]["kind"], "TRACE_DIFFERENCE_REVIEW")
        self.assertFalse(result["registry_mutated"])

    def test_stale_build_rejected(self):
        self.evidence["pairs"][0]["destination_trace"]["build_id"] = "f"*40
        with self.assertRaises(ValueError):
            self.review()

    def test_wrong_inventory_rejected(self):
        self.evidence["source_lock_sha256"] = "f"*64
        with self.assertRaises(ValueError):
            self.review()

    def test_no_inferred_planned_behavior(self):
        self.plan["fixtures"][0]["behavior"] = "CONTEXT_REUSE"
        self.assertIn("PLANNED_TRIGGER_NOT_OBSERVED", self.review()["fixtures"][0]["issues"])

    def test_duplicate_fixture_rejected(self):
        self.evidence["pairs"] *= 2
        with self.assertRaises(ValueError):
            self.review()

    def test_symlink_capture_rejected(self):
        (self.root / "dest.json").unlink()
        (self.root / "dest.json").symlink_to(self.root / "source.json")
        self.assertIn("CAPTURE_BYTES_NOT_VERIFIED", self.review()["fixtures"][0]["issues"])

    def test_command_miss_preserves_guard_and_requires_review(self):
        self.evidence["command_misses"] = {
            "schema": "MSC-HISTORICAL-COMMAND-MISS-MANIFEST-1.0",
            "project_id": "Learning Thor", "destination_build": self.build,
            "phrase_digest_scope": "EXACT_UTF8_NO_NORMALIZATION",
            "observations": [
                {"observation_id": key, "observed_at": "2026-12-15T12:00:00+00:00",
                 "phrase_sha256": "a"*64, "outcome": outcome,
                 "observation_ref": "local", "observation_sha256": "d"*64,
                 "historical_evidence": None}
                for key, outcome in (("miss", "UNRECOGNIZED"), ("guard", "GUARD_REJECTED"))]}
        result = self.review()
        self.assertEqual([r["observation_id"] for r in result["next_sweep_review_candidates"]], ["miss"])
        self.assertFalse(result["behavioral_acceptance_granted"])


if __name__ == "__main__":
    unittest.main()
