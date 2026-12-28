"""CAP-404: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_test_source_horizon as F


class ContractTests(unittest.TestCase):
    def test_complete(self):
        r = F(archive_revision=5, configuration_revision=4, packet_revision=5,
              report_through_revision=5, matching_revision_scope=True)
        self.assertEqual(r["status"], "HORIZON_DECLARED_NOT_VERIFIED")
        self.assertIs(r["lock_installed"], False)

    def test_partial(self):
        r = F(archive_revision=5, configuration_revision=4, packet_revision=4,
              report_through_revision=3, matching_revision_scope=True)
        self.assertEqual(r["status"], "TECHNICAL_CONTEXT_PARTIAL")

    def test_inconsistent(self):
        r = F(archive_revision=5, configuration_revision=4, packet_revision=3,
              report_through_revision=4, matching_revision_scope=True)
        self.assertEqual(r["status"], "HORIZON_INCONSISTENT")

    def test_blocked_or_unknown(self):
        self.assertEqual(F(matching_revision_scope=False)["status"], "HORIZON_SCOPE_BLOCKED")
        self.assertEqual(F(matching_revision_scope=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"archive_revision": True}, {"packet_revision": -1}, {"report_through_revision": 1.5}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_no_authority(self):
        r = F()
        for key in ("permission_granted", "personal_state_inferred", "consent_inferred",
                    "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[key], False)
