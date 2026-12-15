"""CAP-346: a hard boundary cannot be opened by a read-only guard."""
import unittest
from services.relational.msc_cap_restriction_guards import review_hard_gate


class HardGateRestrictionTests(unittest.TestCase):
    def test_closed(self):
        self.assertEqual(review_hard_gate(declared_state="closed")["restriction_status"],
                         "DECLARED_HARD_GATE_CLOSED")

    def test_missing(self):
        self.assertEqual(review_hard_gate()["restriction_status"], "UNKNOWN_NO_DATA_RESTRICTED")

    def test_nonclosed_declarations_require_authority(self):
        for state in ("open", "conditional"):
            self.assertEqual(review_hard_gate(declared_state=state)["restriction_status"],
                             "INDEPENDENT_AUTHORITY_REQUIRED")

    def test_invalid(self):
        for state in (True, [], "reopened", 1):
            with self.assertRaises(ValueError):
                review_hard_gate(declared_state=state)
        with self.assertRaises(TypeError):
            review_hard_gate(pressure=100)

    def test_never_grants_authority(self):
        for state in (None, "closed", "open", "conditional"):
            r = review_hard_gate(declared_state=state)
            for key in ("permission_granted", "consent_inferred", "native_authority_verified",
                        "gate_reopened", "source_evidence", "state_mutation"):
                self.assertIs(r[key], False)
