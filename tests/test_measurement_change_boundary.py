"""CAP-350: equipment/software measurement change cannot authorize a boundary change."""
import unittest
from services.relational.msc_instrumentation_quality import describe_measurement_change


class MeasurementChangeBoundaryTests(unittest.TestCase):
    def test_reviewed_declarations(self):
        for improved, expected in ((True, "DECLARED_MEASUREMENT_IMPROVEMENT"),
                                   (False, "DECLARED_NO_MEASUREMENT_IMPROVEMENT")):
            r = describe_measurement_change(comparable_test_conditions=True,
                review_accepted=True, improvement_declared=improved)
            self.assertEqual(r["measurement_change_status"], expected)

    def test_incomparable(self):
        r = describe_measurement_change(comparable_test_conditions=False,
            review_accepted=True, improvement_declared=True)
        self.assertEqual(r["measurement_change_status"], "INCOMPARABLE_TEST_CONDITIONS")

    def test_review_rejected(self):
        r = describe_measurement_change(comparable_test_conditions=True,
            review_accepted=False, improvement_declared=True)
        self.assertEqual(r["measurement_change_status"], "REVIEW_NOT_ACCEPTED")

    def test_missing(self):
        for kwargs in ({}, {"comparable_test_conditions": True, "review_accepted": True},
                       {"review_accepted": True, "improvement_declared": True}):
            self.assertEqual(describe_measurement_change(**kwargs)["measurement_change_status"],
                             "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for value in (1, "true", [], 0):
            with self.assertRaises(ValueError):
                describe_measurement_change(improvement_declared=value)

    def test_no_gate_authority(self):
        for comparable in (None, False, True):
            for accepted in (None, False, True):
                for improved in (None, False, True):
                    r = describe_measurement_change(comparable_test_conditions=comparable,
                        review_accepted=accepted, improvement_declared=improved)
                    self.assertEqual(r["gate_status"], "UNKNOWN_NO_DATA")
                    for key in ("gate_transition_authorized", "gate_reopened", "consent_inferred",
                                "permission_granted", "independent_verification",
                                "source_evidence", "state_mutation"):
                        self.assertIs(r[key], False)
