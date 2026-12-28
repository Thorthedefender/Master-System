"""Fixed, manual-only local fault classification; no runners or execution."""
import unittest
from services.system.msc_local_fault_router import (
    FAULT_KINDS, SAFETY_KINDS, OWNER_ROUTES, TAXONOMY_SCHEMA, route_local_fault,
)


class LocalFaultTaxonomyTests(unittest.TestCase):
    def classify(self,subsystem="RUNTIME",fault="PERSISTENCE_FAILURE",reproduction="UNCONFIRMED"):
        return route_local_fault({"subsystem":subsystem,"fault_kind":fault,"reproduction":reproduction})

    def test_every_known_fixed_kind_has_a_classification_not_a_grant(self):
        for kind in FAULT_KINDS:
            item=self.classify(fault=kind)
            c=item["fault_classification"]
            self.assertEqual(c["schema"],TAXONOMY_SCHEMA)
            self.assertNotEqual(c["category"],"unclassified")
            self.assertEqual(c["declared_affected_subsystem"],"RUNTIME")
            self.assertFalse(c["impact_verified"])
            self.assertFalse(c["automatic_retry_eligible"])
            self.assertFalse(c["recovery_execution_authorized"])
            if kind in SAFETY_KINDS:
                self.assertEqual(c["provisional_severity"],"urgent_review")
                self.assertEqual(item["status"],"SAFETY_REVIEW_REQUIRED")

    def test_unknown_report_is_manual_triage_even_claimed_reproduced(self):
        for subsystem,kind in (("UNRECOGNIZED","PERSISTENCE_FAILURE"),("RUNTIME","UNRECOGNIZED")):
            item=self.classify(subsystem,kind,"REPRODUCED")
            c=item["fault_classification"]
            self.assertEqual(item["status"],"MANUAL_TRIAGE_REQUIRED")
            self.assertEqual(c["category"],"unclassified")
            self.assertIsNone(c["declared_affected_subsystem"])
            self.assertEqual(c["recovery_eligibility"],"unclassified_manual_triage")
            self.assertFalse(c["automatic_retry_eligible"])
            self.assertNotIn("UNRECOGNIZED",str(c))

    def test_reported_reproduction_does_not_certify_impact_or_authority(self):
        for subsystem in OWNER_ROUTES:
            for state in ("REPRODUCED","NOT_REPRODUCED","UNCONFIRMED"):
                item=self.classify(subsystem,"REGRESSION_FAILURE",state)
                c=item["fault_classification"]
                self.assertEqual(c["report_state"],state)
                self.assertFalse(c["impact_verified"])
                self.assertTrue(item["owner_review_required"])
                self.assertFalse(c["recovery_execution_authorized"])
                self.assertFalse(item["repair_executed"])
