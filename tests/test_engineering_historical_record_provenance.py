"""CAP-382: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_historical_record_provenance as F


class ContractTests(unittest.TestCase):
    def test_classes_preserved(self):
        for kind in ("DIRECT_ARCHIVAL_RECORD", "RECALLED_RECORD", "DERIVED_RECONSTRUCTION"):
            r = F(record_id="fixture", provenance_class=kind, record_valid=True)
            self.assertEqual(r["provenance_class"], kind)
            self.assertEqual(r["status"], "PROVENANCE_CLASS_DECLARED_NOT_VERIFIED")
            self.assertIs(r["source_promoted"], False)

    def test_unknown(self):
        self.assertEqual(F(record_id="fixture", provenance_class="UNKNOWN",
                           record_valid=True)["status"], "UNKNOWN_NO_DATA")

    def test_blocked(self):
        self.assertEqual(F(record_valid=False)["status"], "DECLARED_RECORD_BLOCKED")

    def test_missing(self):
        self.assertEqual(F(provenance_class="DIRECT_ARCHIVAL_RECORD")["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"provenance_class": "CERTIFIED"}, {"record_id": " "}, {"record_valid": 1}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for k in ("permission_granted", "personal_state_inferred", "consent_inferred",
                  "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
