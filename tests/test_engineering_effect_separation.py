"""CAP-355: independent engineering test effects."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_test_effects


class TestEffectSeparationTests(unittest.TestCase):
    def test_simultaneous_effects(self):
        r = describe_test_effects(fresh_input=True, live_flow=True, vapor_generation=True)
        for key in ("fresh_input", "live_flow", "vapor_generation"):
            self.assertEqual(r["effects"][key], "DECLARED_PRESENT")

    def test_mixed_declarations(self):
        r = describe_test_effects(deposition=False, constraint_telemetry=True)
        self.assertEqual(r["effects"]["deposition"], "DECLARED_ABSENT")
        self.assertEqual(r["effects"]["constraint_telemetry"], "DECLARED_PRESENT")

    def test_unknown_fields_not_filled(self):
        r = describe_test_effects(sensor_test_coverage=True)
        self.assertEqual(len(r["effects"]), 6)
        self.assertEqual(sum(v == "UNKNOWN_NO_DATA" for v in r["effects"].values()), 5)
        self.assertTrue(all(v == "UNKNOWN_NO_DATA" for v in describe_test_effects()["effects"].values()))

    def test_invalid(self):
        for value in (0, 1, "true", []):
            with self.assertRaises(ValueError):
                describe_test_effects(fresh_input=value)

    def test_no_authority(self):
        r = describe_test_effects(fresh_input=True)
        for key in ("effects_inferred", "independent_verification", "personal_state_inferred",
                    "consent_inferred", "permission_granted", "source_evidence", "state_mutation"):
            self.assertIs(r[key], False)
