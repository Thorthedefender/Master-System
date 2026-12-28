"""CAP-357: first-person support declarations only, never readiness scoring."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_self_reflection


class SelfReflectionTests(unittest.TestCase):
    def test_multiple_requests(self):
        r = describe_self_reflection(follow_through_support_requested=True,
            planning_support_requested=True)
        self.assertEqual(r["support_requests"]["follow_through_support_requested"], "DECLARED_PRESENT")
        self.assertEqual(r["support_requests"]["planning_support_requested"], "DECLARED_PRESENT")

    def test_missing(self):
        self.assertTrue(all(v == "UNKNOWN_NO_DATA" for v in
            describe_self_reflection()["support_requests"].values()))

    def test_negative_is_not_readiness(self):
        r = describe_self_reflection(follow_through_support_requested=False,
            planning_support_requested=False, maintenance_support_requested=False,
            self_regulation_support_requested=False)
        self.assertEqual(r["readiness_status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(r["readiness_score"])

    def test_invalid_and_no_third_party_input(self):
        for v in (1, [], "true"):
            with self.assertRaises(ValueError):
                describe_self_reflection(planning_support_requested=v)
        with self.assertRaises(TypeError):
            describe_self_reflection(counterpart_feedback="example")

    def test_no_inference(self):
        for v in (None, True, False):
            r = describe_self_reflection(self_regulation_support_requested=v)
            self.assertEqual(r["inspection_class"], "FIRST_PERSON_REFLECTION")
            for key in ("inspector_role_inferred", "structural_state_inferred",
                        "personal_state_inferred", "consent_inferred", "permission_granted",
                        "independent_verification", "source_evidence", "state_mutation"):
                self.assertIs(r[key], False)
