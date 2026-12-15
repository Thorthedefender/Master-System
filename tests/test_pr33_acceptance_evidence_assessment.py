"""Synthetic GAP-022 claims are not acceptance evidence."""
import unittest

from services.migrations.msc_pr33_acceptance_evidence_assessment import (
    GATES, MANIFEST_SCHEMA, assess_pr33_acceptance_evidence,
)

BUILD = "a"*40
LOCK = "b"*64


def claim(gate="TX313_REAL_CORPUS", **overrides):
    return dict(gate_id=gate, tested_build_commit=BUILD, source_lock_sha256=LOCK,
                reported_result="PASS", receipt_ref="local-receipt",
                receipt_sha256="c"*64) | overrides


def assess(*records, supplied=True, **overrides):
    manifest = dict(schema=MANIFEST_SCHEMA, project_id="Learning Thor", records=list(records)) | overrides
    return assess_pr33_acceptance_evidence(expected_build_commit=BUILD,
        expected_source_lock_sha256=LOCK, manifest=manifest if supplied else None)


class AcceptanceEvidenceTests(unittest.TestCase):
    def test_missing_manifest_is_not_pass(self):
        report = assess(supplied=False)
        self.assertIsNone(report["supplied_gate_count"])
        self.assertFalse(report["release_authorized"])

    def test_empty_manifest_distinct_from_unavailable(self):
        report = assess()
        self.assertEqual(report["supplied_gate_count"], 0)
        self.assertTrue(all(g["issues"] == ["NO_GATE_EVIDENCE_SUPPLIED"] for g in report["gates"]))

    def test_all_twelve_pat_domains_and_unit_parity_required(self):
        self.assertEqual({k for k in GATES if "_PAT_" in k},
                         {f"TX{298+i}_PAT_{v}" for i,v in enumerate("ABCDEFGHIJKL")})
        self.assertIn("UNIT_PARITY", GATES)
        self.assertEqual(len(GATES), 18)

    def test_prior_build_pass_not_current_build_evidence(self):
        report = assess(claim(tested_build_commit="d"*40))
        row = next(g for g in report["gates"] if g["claim"])
        self.assertIn("TESTED_BUILD_MISMATCH", row["issues"])
        self.assertEqual(report["matching_pass_claim_count"], 0)

    def test_stale_source_lock_detected(self):
        report = assess(claim(source_lock_sha256="d"*64))
        self.assertIn("SOURCE_LOCK_MISMATCH", next(g for g in report["gates"] if g["claim"])["issues"])

    def test_failure_partial_blocked_unknown_and_not_run_not_pass(self):
        for outcome in ("FAIL","PARTIAL","BLOCKED","UNKNOWN","NOT_RUN"):
            with self.subTest(outcome=outcome):
                report = assess(claim(reported_result=outcome))
                self.assertIn("REPORTED_"+outcome, next(g for g in report["gates"] if g["claim"])["issues"])

    def test_pass_without_receipt_is_unsuitable(self):
        report = assess(claim(receipt_ref=None, receipt_sha256=None))
        self.assertIn("NO_RECEIPT_REFERENCE_AND_DIGEST", next(g for g in report["gates"] if g["claim"])["issues"])

    def test_matching_pass_claim_requires_independent_review(self):
        report = assess(claim())
        self.assertEqual(report["matching_pass_claim_count"], 1)
        row = next(g for g in report["gates"] if g["claim"])
        self.assertEqual(row["status"], "MATCHING_PASS_CLAIM_REQUIRES_INDEPENDENT_REVIEW")
        self.assertFalse(row["receipt_bytes_verified"])
        self.assertFalse(row["acceptance_granted"])

    def test_all_matching_claims_never_grant_cutover(self):
        report = assess(*(claim(key) for key in GATES))
        self.assertTrue(report["all_gate_slots_have_matching_pass_claims"])
        for flag in ("unit_level_fixture_coverage_verified","pat_execution_verified",
                     "native_end_to_end_execution_verified","real_corpus_bytes_verified",
                     "owner_acceptance_granted","release_authorized","runtime_execution_performed",
                     "source_state_mutated"):
            self.assertFalse(report[flag])
        self.assertEqual(report["gap_status"], "OPEN_END_TO_END_EXECUTION_BLOCKER")

    def test_duplicate_or_unknown_gate_rejected(self):
        for rows in ([claim(),claim()], [claim("UNRECOGNIZED")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                assess(*rows)

    def test_bad_hash_and_unpaired_receipt_rejected(self):
        for row in (claim(tested_build_commit="bad"),claim(receipt_sha256="bad"),
                    claim(receipt_ref=None), claim(source_lock_sha256="bad")):
            with self.subTest(row=row), self.assertRaises(ValueError):
                assess(row)

    def test_other_project_and_raw_receipt_payload_rejected(self):
        with self.assertRaises(ValueError):
            assess(claim(), project_id="other")
        with self.assertRaises(ValueError):
            assess(claim(raw_receipt="private"))

    def test_locked_inventory_not_corpus_byte_verification(self):
        from services.migrations.msc_learning_thor_source_inventory import load_source_inventory_lock
        lock = load_source_inventory_lock()
        report = assess_pr33_acceptance_evidence(expected_build_commit=BUILD,
            expected_source_lock_sha256=lock["identity_lock"]["digest"])
        self.assertEqual(len(lock["records"]),569)
        self.assertFalse(report["real_corpus_bytes_verified"])
        self.assertEqual(report["source_lock_scope"],"INVENTORY_IDENTITY_NOT_CORPUS_BYTE_VERIFICATION")


if __name__ == "__main__":
    unittest.main()
