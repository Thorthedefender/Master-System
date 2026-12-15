"""CAP-434: non-personal technical contract regression."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_engineering_technical_model_frequency_separation as F


class ContractTests(unittest.TestCase):
    def test_positive(self):
        r = F(matching_draws=3, total_draws=4, model_only_declared=True, real_world_probability_claimed=False)
        self.assertEqual(r["status"], "MODEL_FREQUENCY_FROM_DECLARED_COUNTS")
        self.assertEqual(r["model_draw_fraction"], 0.75)
        self.assertIsNone(r["real_world_probability"])

    def test_blocked(self):
        for args in ({"model_only_declared": False}, {"real_world_probability_claimed": True, "model_only_declared": True}):
            r = F(matching_draws=3, total_draws=4, **args)
            self.assertEqual(r["status"], "MODEL_FREQUENCY_LABEL_BLOCKED")
            self.assertIsNone(r["model_draw_fraction"])

    def test_unknown(self):
        self.assertEqual(F(total_draws=4, model_only_declared=True, real_world_probability_claimed=False)["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(F(matching_draws=1, total_draws=4, model_only_declared=True)["status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for args in ({"matching_draws": True}, {"total_draws": 0}, {"matching_draws": 3, "total_draws": 2}, {"model_only_declared": 1}, {"real_world_probability_claimed": "no"}):
            with self.assertRaises(ValueError):
                F(**args)

    def test_independence(self):
        r = F(matching_draws=0, total_draws=4, model_only_declared=True, real_world_probability_claimed=False)
        self.assertEqual(r["model_draw_fraction"], 0)
        self.assertIsNone(r["real_world_probability"])
        self.assertIs(r["draws_verified"], False)

    def test_no_authority(self):
        r = F()
        for k in ("real_world_probability_inferred", "draws_verified", "simulation_executed", "permission_granted", "personal_state_inferred", "consent_inferred", "source_evidence", "state_mutation", "independent_verification"):
            self.assertIs(r[k], False)
