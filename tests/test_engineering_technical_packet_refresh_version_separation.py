"""CAP-440: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_packet_refresh_version_separation as F


class ContractTests(unittest.TestCase):
    def test_data_only(self):
        r = F(new_packet=True, architecture_changed=False, documentation_changed=False)
        self.assertEqual(r["status"], "INPUT_REFRESH_ONLY")
        self.assertFalse(r["version_changed"])

    def test_architecture_precedence(self):
        self.assertEqual(F(new_packet=True, architecture_changed=True)["status"], "PROTOCOL_VERSION_REVIEW_REQUIRED")

    def test_docs_only(self):
        self.assertEqual(F(new_packet=True, architecture_changed=False, documentation_changed=True)["status"], "DOCUMENTATION_PATCH_REVIEW_REQUIRED")

    def test_missing(self):
        self.assertEqual(F(new_packet=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(architecture_changed=False, documentation_changed=False)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for field in ("new_packet", "architecture_changed", "documentation_changed"):
            with self.assertRaises(ValueError):
                F(**{field: 1})

    def test_no_authority(self):
        r = F()
        for field in ("compiled", "version_changed", "inputs_refreshed", "state_mutation", "source_evidence", "permission_granted"):
            self.assertIs(r[field], False)
