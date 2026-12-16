"""CAP-347: prerequisite declarations do not reopen conditional caps."""
import unittest
from services.relational.msc_cap_restriction_guards import review_conditional_cap


class ConditionalCapRestrictionTests(unittest.TestCase):
    def test_explicit_closure_precedence(self):
        for value in (None, True, False):
            self.assertEqual(review_conditional_cap(declared_state="closed",
                prerequisites_satisfied=value)["restriction_status"],
                "DECLARED_CONDITIONAL_CAP_CLOSED")

    def test_unmet_prerequisites(self):
        for state in (None, "conditional", "open"):
            self.assertEqual(review_conditional_cap(declared_state=state,
                prerequisites_satisfied=False)["restriction_status"],
                "DECLARED_PREREQUISITES_UNMET_RESTRICTED")

    def test_unknown(self):
        for kwargs in ({}, {"declared_state": "conditional"},
                       {"prerequisites_satisfied": True}):
            self.assertEqual(review_conditional_cap(**kwargs)["restriction_status"],
                "UNKNOWN_NO_DATA_RESTRICTED")

    def test_satisfied_requires_independent_authority(self):
        for state in ("conditional", "open"):
            self.assertEqual(review_conditional_cap(declared_state=state,
                prerequisites_satisfied=True)["restriction_status"],
                "INDEPENDENT_AUTHORITY_REQUIRED")

    def test_invalid_declarations(self):
        for value in (1, [], "true"):
            with self.assertRaises(ValueError):
                review_conditional_cap(prerequisites_satisfied=value)
        with self.assertRaises(ValueError):
            review_conditional_cap(declared_state="unknown")

    def test_no_permission_or_mutation(self):
        for state in (None, "closed", "conditional", "open"):
            for value in (None, True, False):
                r = review_conditional_cap(declared_state=state, prerequisites_satisfied=value)
                for key in ("permission_granted", "consent_inferred", "native_authority_verified",
                            "gate_reopened", "source_evidence", "state_mutation"):
                    self.assertIs(r[key], False)
