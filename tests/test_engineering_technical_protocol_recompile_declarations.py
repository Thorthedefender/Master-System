"""CAP-439: non-personal technical declaration regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_protocol_recompile_declarations as F


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.unchanged = {"tracking_changed": False, "display_changed": False, "axis_changed": False, "dependency_changed": False, "new_plane": False, "redesign_requested": False, "documentation_changed": False, "ordinary_data_changed": False}

    def test_architecture_changes(self):
        for field in ["tracking_changed","display_changed","axis_changed","dependency_changed","new_plane","redesign_requested"]:
            self.assertEqual(F(**{**self.unchanged, field: True})["status"], "PROTOCOL_VERSION_REVIEW_REQUIRED")

    def test_data_only(self):
        self.assertEqual(F(**{**self.unchanged, "ordinary_data_changed": True})["status"], "NO_PROTOCOL_RECOMPILE_DECLARED")

    def test_documentation_only(self):
        self.assertEqual(F(**{**self.unchanged, "documentation_changed": True})["status"], "DOCUMENTATION_PATCH_REVIEW_REQUIRED")

    def test_missing_and_precedence(self):
        self.assertEqual(F(ordinary_data_changed=True)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(tracking_changed=True)["status"], "PROTOCOL_VERSION_REVIEW_REQUIRED")

    def test_invalid(self):
        for field in self.unchanged:
            with self.assertRaises(ValueError):
                F(**{field: 1})

    def test_no_authority(self):
        for k in ("compiled", "version_changed", "test_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(F(**self.unchanged)[k], False)
