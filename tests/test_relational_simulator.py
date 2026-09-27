import copy
import unittest

from services.relational.msc_relational_simulator import (
    DEFAULT_S_LATTICE,
    SEED_POLICY,
    SIMULATION_COUNT_REQUIRED,
    THRESHOLD_SAMPLER,
    evidence_seed,
    run_full_simulation,
)


class RelationalSimulatorTests(unittest.TestCase):
    def test_evidence_seed_is_deterministic_and_namespaced(self):
        first = evidence_seed("artifact:a|artifact:b")
        second = evidence_seed("artifact:a|artifact:b")
        other = evidence_seed("artifact:a|artifact:c")
        self.assertEqual(first, second)
        self.assertNotEqual(first, other)
        self.assertGreaterEqual(first, 0)

    def test_production_full_run_requires_exactly_one_million_draws(self):
        self.assertEqual(SIMULATION_COUNT_REQUIRED, 1_000_000)
        with self.assertRaisesRegex(ValueError, "exactly 1000000 draws"):
            run_full_simulation(
                evidence_fingerprint="fixture",
                simulation_count=10_000,
                test_mode=False,
            )

    def test_test_mode_exercises_full_sampler_contract_without_release_claim(self):
        result = run_full_simulation(
            evidence_fingerprint="fixture-v2.2",
            simulation_count=5_000,
            test_mode=True,
            initiator_alpha={
                "ACTOR_A_INIT": 3.25,
                "ACTOR_B_INIT": 0.50,
                "MUTUAL": 0.25,
            },
            driver_alpha={
                "ACTOR_A_DRIVER": 3.25,
                "ACTOR_B_DRIVER": 0.50,
                "SHARED_DRIVER": 0.25,
            },
            t_init_mechanics_beta={
                "observable_response": [13, 1],
                "same_domain_reciprocity": [5, 9],
                "voluntary_sustain": [5, 9],
                "independent_reinitiation": [1, 13],
                "self_generated_escalation": [1, 13],
            },
            historical_frontiers={"R": "R10", "S": "S5"},
            current_frontiers={"R": "R4", "S": "S1"},
            gate_state={"physical_contact": "closed"},
        )
        self.assertFalse(result["release_valid"])
        self.assertTrue(result["test_mode"])
        self.assertEqual(result["simulation_count_actual"], 5_000)
        self.assertEqual(result["sampler"], THRESHOLD_SAMPLER)
        self.assertEqual(result["seed_policy"], SEED_POLICY)
        self.assertTrue(result["threshold_lattice"]["monotonicity_pass"])
        self.assertEqual(
            result["threshold_lattice"]["monotonic_draws"],
            5_000,
        )

        initiator_total = sum(
            item["count"]
            for item in result["directionality"]["initiator"].values()
        )
        driver_total = sum(
            item["count"]
            for item in result["directionality"]["driver"].values()
        )
        self.assertEqual(initiator_total, 5_000)
        self.assertEqual(driver_total, 5_000)
        self.assertTrue(result["directionality"]["sampled_separately"])

        s_rows = result["rung_achievement"]["s"]
        r_rows = result["rung_achievement"]["r"]
        self.assertEqual(sum(row["exact_highest_count"] for row in s_rows), 5_000)
        self.assertEqual(sum(row["exact_highest_count"] for row in r_rows), 5_000)
        self.assertEqual(result["rung_achievement"]["historical_frontiers"]["S"], "S5")
        self.assertEqual(result["rung_achievement"]["current_frontiers"]["S"], "S1")

        assertions = result["assertions"]
        self.assertFalse(assertions["simulation_frequency_is_behavior_probability"])
        self.assertFalse(assertions["simulation_frequency_is_consent_probability"])
        self.assertFalse(assertions["formal_wall_mutated"])
        self.assertFalse(assertions["source_evidence_mutated"])
        self.assertTrue(assertions["gate_evidence_overrides_model"])
        self.assertTrue(assertions["consent_frontier_independent"])

    def test_simulation_is_reproducible_for_same_evidence_and_config(self):
        kwargs = dict(
            evidence_fingerprint="same-evidence",
            simulation_count=2_000,
            test_mode=True,
            s_output_beta=[2, 8],
            r_output_beta=[4, 4],
        )
        first = run_full_simulation(**kwargs)
        second = run_full_simulation(**kwargs)
        self.assertEqual(first["seed"], second["seed"])
        self.assertEqual(first["directionality"], second["directionality"])
        self.assertEqual(first["rung_achievement"], second["rung_achievement"])
        self.assertEqual(first["threshold_lattice"], second["threshold_lattice"])

    def test_shared_percentile_lattice_preserves_monotonic_semantic_order(self):
        result = run_full_simulation(
            evidence_fingerprint="monotonic-fixture",
            s_lattice=copy.deepcopy(DEFAULT_S_LATTICE),
            simulation_count=3_000,
            test_mode=True,
        )
        rows = result["threshold_lattice"]["s"]
        for key in ("mean", "p05", "median", "p95"):
            values = [row[key] for row in rows]
            self.assertEqual(values, sorted(values), key)

    def test_model_run_does_not_mutate_caller_gate_or_frontier_inputs(self):
        gates = {
            "sexual_activity": {
                "state": "closed",
                "authority": "boundary_consent",
            }
        }
        history = {"S": {"level": "S5", "status": "historical"}}
        current = {"S": {"level": "S1", "status": "current"}}
        originals = copy.deepcopy((gates, history, current))

        run_full_simulation(
            evidence_fingerprint="mutation-fixture",
            gate_state=gates,
            historical_frontiers=history,
            current_frontiers=current,
            simulation_count=1_000,
            test_mode=True,
        )
        self.assertEqual((gates, history, current), originals)


if __name__ == "__main__":
    unittest.main()
