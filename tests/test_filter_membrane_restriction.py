"""CAP-348: scope matching never conveys permission or crosses restrictions."""
import unittest
from services.relational.msc_cap_restriction_guards import review_filter_membrane


class FilterMembraneRestrictionTests(unittest.TestCase):
    def test_scope_match_requires_authority(self):
        r = review_filter_membrane(requested_scope="scope_a", declared_in_scope=("scope_a",))
        self.assertEqual(r["restriction_status"], "DECLARED_SCOPE_MATCH_AUTHORITY_REQUIRED")

    def test_blocked_precedence(self):
        r = review_filter_membrane(requested_scope="scope_a",
            declared_in_scope=("scope_a",), declared_blocked_scopes=("scope_a",))
        self.assertEqual(r["restriction_status"], "DECLARED_SCOPE_BLOCKED")

    def test_no_scope_transfer(self):
        for scope in ("scope_b", "scope_a_extra", "SCOPE_A"):
            r = review_filter_membrane(requested_scope=scope, declared_in_scope=("scope_a",))
            self.assertEqual(r["restriction_status"], "UNDECLARED_SCOPE_RESTRICTED")

    def test_missing(self):
        self.assertEqual(review_filter_membrane()["restriction_status"],
                         "UNKNOWN_NO_DATA_RESTRICTED")

    def test_invalid(self):
        for value in ("", " ", " scope_a", True, 1):
            with self.assertRaises(ValueError):
                review_filter_membrane(requested_scope=value)
        for value in ("scope_a", ["scope_a"], (1,), ("",)):
            with self.assertRaises(ValueError):
                review_filter_membrane(declared_in_scope=value)

    def test_no_permission_or_mutation(self):
        for scope in (None, "scope_a", "scope_b", "scope_c"):
            r = review_filter_membrane(requested_scope=scope,
                declared_in_scope=("scope_a",), declared_blocked_scopes=("scope_b",))
            for key in ("permission_granted", "consent_inferred", "native_authority_verified",
                        "gate_reopened", "source_evidence", "state_mutation"):
                self.assertIs(r[key], False)
