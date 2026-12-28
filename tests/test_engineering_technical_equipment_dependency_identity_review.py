"""CAP-466: non-personal technical regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_equipment_dependency_identity_review as F


class ContractTests(unittest.TestCase):
    def test_match(self):
        r = F(used_head="a", expected_head="a", used_schema="v1", expected_schema="v1",
              used_cutoff="2030-01-01", expected_cutoff="2030-01-01")
        self.assertEqual(r["status"], "DECLARED_IDENTITIES_MATCH_NOT_VERIFIED")

    def test_mismatch(self):
        r = F(used_head="a", expected_head="b", used_cutoff="2030-01-01", expected_cutoff="2030-01-02")
        self.assertEqual(r["status"], "DEPENDENCY_MISMATCH_BLOCKED")
        self.assertEqual(r["mismatches"], ("head", "cutoff"))

    def test_missing(self):
        self.assertEqual(F(used_head="a")["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for kwargs in ({"used_head": " "}, {"used_schema": 1}, {"used_cutoff": "20300101"}):
            with self.assertRaises(ValueError):
                F(**kwargs)

    def test_no_authority(self):
        r = F()
        for key in ("forecast_generated", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
