"""CAP-344: non-mutating equipment/software test stage review."""
import unittest
from services.relational.msc_instrumentation_quality import review_sensor_test_stage


class SensorTestStageTests(unittest.TestCase):
    def test_adjacent_review(self):
        for current, requested in (("TRACE", "VAPOR_DENSE"), ("VAPOR_DENSE", "SENSOR_WETTED"),
                                   ("SENSOR_WETTED", "CALIBRATABLE")):
            r = review_sensor_test_stage(current_stage=current, requested_stage=requested,
                                         stage_review_accepted=True)
            self.assertEqual(r["transition_status"], "DECLARED_ADJACENT_CANDIDATE")
            self.assertEqual(r["candidate_stage"], requested)
            self.assertEqual(r["current_stage"], current)

    def test_no_review(self):
        for accepted, status in ((None, "UNKNOWN_NO_DATA"), (False, "REVIEW_NOT_ACCEPTED")):
            r = review_sensor_test_stage(current_stage="TRACE", requested_stage="VAPOR_DENSE",
                                         stage_review_accepted=accepted)
            self.assertEqual(r["transition_status"], status)
            self.assertIsNone(r["candidate_stage"])

    def test_skip_reverse_and_same(self):
        for current, requested, status in (
            ("TRACE", "CALIBRATABLE", "NONADJACENT_OR_REVERSE_BLOCKED"),
            ("CALIBRATABLE", "TRACE", "NONADJACENT_OR_REVERSE_BLOCKED"),
            ("TRACE", "TRACE", "NO_CHANGE_REQUESTED")):
            r = review_sensor_test_stage(current_stage=current, requested_stage=requested,
                                         stage_review_accepted=True)
            self.assertEqual(r["transition_status"], status)
            self.assertIsNone(r["candidate_stage"])

    def test_authority_boundary(self):
        for current, requested in (("CALIBRATABLE", "SELECTED"), ("SELECTED", "ENACTED"),
                                   ("ENACTED", "TRACE"), ("TRACE", "ENACTED")):
            r = review_sensor_test_stage(current_stage=current, requested_stage=requested,
                                         stage_review_accepted=True)
            self.assertEqual(r["transition_status"], "OUTSIDE_DIAGNOSTIC_AUTHORITY")
            self.assertIsNone(r["candidate_stage"])

    def test_missing_and_invalid(self):
        self.assertEqual(review_sensor_test_stage()["transition_status"], "UNKNOWN_NO_DATA")
        with self.assertRaises(ValueError):
            review_sensor_test_stage(current_stage="other")
        with self.assertRaises(ValueError):
            review_sensor_test_stage(stage_review_accepted=1)

    def test_no_mutation_or_authority(self):
        r = review_sensor_test_stage(current_stage="TRACE", requested_stage="VAPOR_DENSE",
                                     stage_review_accepted=True)
        for key in ("automatic_progression", "authorization_inferred", "deployment_inferred",
                    "independent_verification", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
