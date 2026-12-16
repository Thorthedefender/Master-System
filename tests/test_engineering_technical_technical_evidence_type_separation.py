"""CAP-411: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_evidence_type_separation as F


class ContractTests(unittest.TestCase):
    def test_documentation_only(self):
        r = F(documentation_available=True, measurement_reported=False,
              replication_reported=False, matching_test_scope=True)
        self.assertEqual(r["status"], "EVIDENCE_DECLARATIONS_NOT_VERIFIED")
        self.assertEqual(r["declarations"]["measurement_reported"], "DECLARED_ABSENT")

    def test_independent_fields(self):
        r = F(replication_reported=True)
        self.assertEqual(r["declarations"]["measurement_reported"], "UNKNOWN_NO_DATA")
        self.assertIsNone(r["evidence_weight"])
        self.assertIs(r["evidence_promoted"], False)

    def test_blocked(self):
        self.assertEqual(F(matching_test_scope=False)["status"], "EVIDENCE_SCOPE_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(matching_test_scope=True)["status"], "UNKNOWN_NO_DATA")
        self.assertIs(F()["weight_computed"], False)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            F(replication_reported=1)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
