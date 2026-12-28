"""CAP-351: hard gates cannot be overridden by model-based claims."""
import unittest
from services.relational.msc_cap_restriction_guards import deny_hard_gate_override


class HardGateOverrideDenialTests(unittest.TestCase):
    def test_all_model_bases_denied(self):
        for basis in ("model_pressure", "traffic", "probability", "coherent_state"):
            r = deny_hard_gate_override(declared_state="closed", purported_basis=basis)
            self.assertEqual(r["override_status"], "DENIED_MODEL_BASED_OVERRIDE")
            self.assertEqual(r["restriction_status"], "DECLARED_HARD_GATE_CLOSED")
            self.assertIs(r["override_allowed"], False)

    def test_missing_state(self):
        r = deny_hard_gate_override(purported_basis="model_pressure")
        self.assertEqual(r["restriction_status"], "UNKNOWN_NO_DATA_RESTRICTED")
        self.assertIs(r["override_allowed"], False)

    def test_nonclosed_declaration_requires_authority(self):
        for state in ("open", "conditional"):
            r = deny_hard_gate_override(declared_state=state, purported_basis="probability")
            self.assertEqual(r["restriction_status"], "INDEPENDENT_AUTHORITY_REQUIRED")
            self.assertIs(r["override_allowed"], False)

    def test_no_basis(self):
        r = deny_hard_gate_override(declared_state="closed")
        self.assertEqual(r["override_status"], "NO_OVERRIDE_AUTHORITY")
        self.assertIs(r["override_allowed"], False)

    def test_invalid_declarations(self):
        for basis in ("", "unknown", 1, True, []):
            with self.assertRaises(ValueError):
                deny_hard_gate_override(purported_basis=basis)
        with self.assertRaises(ValueError):
            deny_hard_gate_override(declared_state="unknown")
        with self.assertRaises(TypeError):
            deny_hard_gate_override(pressure=100)

    def test_no_authority_or_mutation(self):
        for state in (None, "closed", "conditional", "open"):
            for basis in (None, "model_pressure", "traffic", "probability", "coherent_state"):
                r = deny_hard_gate_override(declared_state=state, purported_basis=basis)
                for key in ("override_allowed", "pressure_overrides_gate", "permission_granted",
                            "consent_inferred", "native_authority_verified", "gate_reopened",
                            "source_evidence", "state_mutation"):
                    self.assertIs(r[key], False)
