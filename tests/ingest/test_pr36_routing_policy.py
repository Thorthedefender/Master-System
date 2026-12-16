import unittest
from services.ingest.msc_ingest_classifier import classify_artifact, classification_reason_fields
from services.ingest.msc_ingest_threshold_policy import ACTIVE_POLICY, ThresholdPolicy, apply_threshold
from ops.maintenance.msc_ingest_confidence_calibration import calibration_report


class RoutingPolicyTests(unittest.TestCase):
    def test_report_is_deterministic_and_counts_every_fixture(self):
        report = calibration_report()
        self.assertEqual(report, calibration_report())
        self.assertEqual(sum(b["count"] for b in report["bins"]), report["sample_count"])
        self.assertEqual(len(report["fixtures"]), report["sample_count"])
        self.assertFalse(report["production_calibration_claimed"])
        self.assertFalse(report["policy_changed"])
        self.assertGreater(report["outcomes"]["unexpected_auto_stage"], 0)
        self.assertTrue(0 <= report["illustrative_brier_score"] <= 1)

    def test_threshold_is_monotone_and_versioned(self):
        self.assertEqual(apply_threshold("AUTO_STAGE", .70), ("AUTO_STAGE", False))
        self.assertEqual(apply_threshold("AUTO_STAGE", .699), ("REVIEW_REQUIRED", True))
        self.assertEqual(apply_threshold("AUTO_STAGE", float("nan")), ("REVIEW_REQUIRED", True))
        stricter = ThresholdPolicy("synthetic-stricter", .9)
        self.assertEqual(apply_threshold("AUTO_STAGE", .82, stricter), ("REVIEW_REQUIRED", True))
        for lane in ("REVIEW_REQUIRED", "QUARANTINE"):
            self.assertEqual(apply_threshold(lane, 1), (lane, False))
        with self.assertRaises(ValueError):
            ThresholdPolicy("invalid", 1.1)
        receipt = classify_artifact("people/fixture/growth.json").receipt()
        self.assertEqual(receipt["threshold_policy_version"], ACTIVE_POLICY.version)
        self.assertEqual(receipt["auto_stage_min_score"], .70)
        self.assertEqual(receipt["score_kind"], "heuristic_not_calibrated_probability")
        legacy = {"schema": "MSC-INGEST-CLASSIFICATION-1.1", "reason_schema": "MSC-INGEST-REVIEW-REASON-1.2",
                  "reason_code": "explicit_review_request"}
        fields = classification_reason_fields({"classification_receipt": legacy}, "", "REVIEW_REQUIRED")
        self.assertEqual(fields["reason_schema"], legacy["reason_schema"])
        self.assertEqual(fields["reason_code"], legacy["reason_code"])
        self.assertNotIn("threshold_policy_version", legacy)

    def test_conflicts_are_explicit_and_protected_gates_survive(self):
        cases = (
            ("people/fixture/growth_notes.txt", {}, "", "routing_conflict"),
            ("people/fixture/growth.json", {}, "financial", "protected_native_domain"),
            ("people/fixture/calibration.json", {"domain": "growth"}, "", "protected_calibration"),
            ("people/fixture/growth.json", {"destination": "growth/fixture",
                 "proposed_route": "knowledge/fixture"}, "", "routing_conflict"),
            ("people/fixture/growth.json", {"destination": "medical/fixture"}, "", "routing_conflict"),
            ("people/fixture/growth.json", {"person_ref": "other"}, "", "routing_conflict"),
        )
        for path, hints, sample, code in cases:
            with self.subTest(path=path, hints=hints):
                result = classify_artifact(path, hints=hints, sample_text=sample)
                self.assertEqual(result.routing_status, "unresolved_conflict")
                self.assertEqual(result.proposed_route, "review/routing-conflict")
                self.assertEqual(result.disposition, "REVIEW_REQUIRED")
                self.assertEqual(result.receipt()["reason_code"], code)
                self.assertEqual(result, classify_artifact(path, hints=dict(reversed(list(hints.items()))), sample_text=sample))
        conflicting_person = classify_artifact("people/fixture/growth.json",
                                             hints={"person_ref": "other"})
        self.assertIsNone(conflicting_person.person_ref)
        clean = classify_artifact("people/fixture/daily_growth.json")
        self.assertEqual(clean.routing_status, "resolved")
        self.assertEqual(clean.disposition, "AUTO_STAGE")


if __name__ == "__main__":
    unittest.main()
