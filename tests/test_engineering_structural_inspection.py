"""CAP-356: structural findings do not establish operator readiness."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_structural_inspection


class StructuralInspectionTests(unittest.TestCase):
    def test_positive_finding(self):
        for key in ("foundation_defect", "wiring_defect", "routing_defect",
                    "access_control_defect", "safety_defect"):
            r = describe_structural_inspection(**{key: True})
            self.assertEqual(r["inspection_status"], "DECLARED_STRUCTURAL_DEFECT")

    def test_partial_unknown(self):
        r = describe_structural_inspection(wiring_defect=False)
        self.assertEqual(r["inspection_status"], "UNKNOWN_NO_DATA")
        self.assertEqual(r["findings"]["safety_defect"], "UNKNOWN_NO_DATA")

    def test_negative_not_clearance(self):
        r = describe_structural_inspection(foundation_defect=False, wiring_defect=False,
            routing_defect=False, access_control_defect=False, safety_defect=False)
        self.assertEqual(r["inspection_status"], "NO_DEFECT_REPORTED_NOT_CLEARANCE")
        self.assertIs(r["structural_safety_verified"], False)

    def test_invalid(self):
        for value in (1, "false", [], 0):
            with self.assertRaises(ValueError):
                describe_structural_inspection(safety_defect=value)

    def test_no_operator_or_authority_inference(self):
        for value in (None, False, True):
            r = describe_structural_inspection(safety_defect=value)
            for key in ("operator_readiness_inferred", "structural_safety_verified",
                        "personal_state_inferred", "permission_granted", "consent_inferred",
                        "independent_verification", "source_evidence", "state_mutation"):
                self.assertIs(r[key], False)
