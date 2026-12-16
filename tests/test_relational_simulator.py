import copy
import unittest

from services.relational.msc_relational_simulator import (
    SEED_POLICY,
    SIMULATION_COUNT_REQUIRED,
    THRESHOLD_SAMPLER,
    evidence_seed,
    run_full_simulation,
)


def lattice(prefix):
    rows = []
    for index in range(1, 11):
        central = index / 11
        rows.append(
            {
                "level": f"{prefix}{index}",
                "low": max(0.0, central - 0.035),
                "central": central,
                "high": min(1.0, central + 0.035),
                "evidence_status": "TEST_FIXTURE",
                "confidence": "TEST",
            }
        )
    return rows


def nt_scenarios():
    return [
        {
            "level": f"NT{index}",
            "scenario_class": f"test-{index}",
            "primary_loading": "fixture",
            "required_r_level": min(index, 10),
            "required_s_level": max(0, index - 1),
            "gate_keys": ["physical_contact"] if index >= 6 else [],
            "evidence_classification": "TEST_FIXTURE",
        }
        for index in range(8)
    ]


def kwargs(**overrides):
    base = dict(
        evidence_fingerprint="fixture-v2.2",
        s_lattice=lattice("S"),
        r_lattice=lattice("R"),
        s_output_triangular=[0.05, 0.20, 0.45],
        r_output_triangular=[0.10, 0.35, 0.75],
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
        primary_initiator="ACTOR_A_INIT",
        mechanics_beta={
            "observable_response": [13, 1],
            "same_domain_reciprocity": [5, 9],
            "voluntary_sustain": [5, 9],
            "independent_reinitiation": [1, 13],
            "self_generated_escalation": [1, 13],
        },
        historical_frontiers={"R": "R10", "S": "S5"},
        current_frontiers={"R": "R4", "S": "S1"},
        gate_state={"physical_contact": "closed"},
        directionality_evidence={
            "raw_current_episode_counts": {
                "ACTOR_A_INIT": 3,
                "ACTOR_B_INIT": 0,
                "MUTUAL": 0,
            },
            "smoothing_prior": 0.25,
            "evidence_status": "TEST_FIXTURE",
            "mechanics_evidence_status": {
                "independent_reinitiation": "NOT_DEMONSTRATED",
                "self_generated_escalation": "NOT_DEMONSTRATED",
            },
        },
        nt_scenarios=nt_scenarios(),
    )
    base.update(overrides)
    return base


class RelationalSimulatorTests(unittest.TestCase):
    def test_evidence_seed_is_deterministic_and_namespaced(self):
        first = evidence_seed("artifact:a|artifact:b")
        second = evidence_seed("artifact:a|artifact:b")
        other = evidence_seed("artifact:a|artifact:c")
        self.assertEqual(first, second)
        self.assertNotEqual(first, other)

    def test_production_full_run_requires_exactly_one_million_draws(self):
        self.assertEqual(SIMULATION_COUNT_REQUIRED, 1_000_000)
        with self.assertRaisesRegex(ValueError, "exactly 1000000 draws"):
            run_full_simulation(
                **kwargs(simulation_count=10_000, test_mode=False)
            )

    def test_test_mode_exercises_full_v22_contract_without_release_claim(self):
        result = run_full_simulation(
            **kwargs(simulation_count=5_000, test_mode=True)
        )
        self.assertFalse(result["release_valid"])
        self.assertEqual(result["release_requirements_missing"], [])
        self.assertEqual(result["simulation_count_actual"], 5_000)
        self.assertEqual(result["sampler"], THRESHOLD_SAMPLER)
        self.assertEqual(result["seed_policy"], SEED_POLICY)
        self.assertTrue(result["threshold_lattice"]["monotonicity_pass"])
        self.assertEqual(result["threshold_lattice"]["monotonic_draws"], 5_000)
        self.assertEqual(len(result["threshold_lattice"]["s_adjacent_gaps"]), 9)
        self.assertEqual(len(result["threshold_lattice"]["r_adjacent_gaps"]), 9)
        self.assertGreaterEqual(
            result["convergence"]["max_absolute_threshold_quantile_difference"],
            0.0,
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
        self.assertEqual(
            result["rung_achievement"]["initiator_cross_tab"]["label"],
            "GLOBAL-DIRECTIONALITY × LEVEL-ACHIEVEMENT / NOT RUNG-CONDITIONED",
        )
        self.assertEqual(len(result["naughty_test"]["scenarios"]), 8)
        self.assertTrue(result["naughty_test"]["scenarios"][6]["gate_blocked"])

        assertions = result["assertions"]
        self.assertFalse(assertions["simulation_frequency_is_behavior_probability"])
        self.assertFalse(assertions["simulation_frequency_is_consent_probability"])
        self.assertFalse(assertions["formal_wall_mutated"])
        self.assertFalse(assertions["source_evidence_mutated"])
        self.assertTrue(assertions["gate_evidence_overrides_model"])

    def test_production_release_remains_blocked_without_native_transfer_validation(self):
        from unittest.mock import patch

        with patch("services.relational.msc_relational_simulator.SIMULATION_COUNT_REQUIRED", 100):
            result = run_full_simulation(**kwargs(simulation_count=100, test_mode=False))
        self.assertFalse(result["release_valid"])
        self.assertIn("native_historical_transfer_validation", result["release_requirements_missing"])

    def test_simulation_is_reproducible_for_same_evidence_and_config(self):
        config = kwargs(
            evidence_fingerprint="same-evidence",
            simulation_count=2_000,
            test_mode=True,
        )
        first = run_full_simulation(**config)
        second = run_full_simulation(**config)
        self.assertEqual(first["seed"], second["seed"])
        self.assertEqual(first["directionality"], second["directionality"])
        self.assertEqual(first["rung_achievement"], second["rung_achievement"])
        self.assertEqual(first["threshold_lattice"], second["threshold_lattice"])
        self.assertEqual(first["convergence"], second["convergence"])

    def test_relation_specific_lattices_are_required(self):
        config = kwargs(simulation_count=100, test_mode=True)
        config.pop("s_lattice")
        with self.assertRaises(TypeError):
            run_full_simulation(**config)

    def test_shared_rank_lattice_preserves_monotonic_semantic_order(self):
        result = run_full_simulation(
            **kwargs(simulation_count=3_000, test_mode=True)
        )
        for domain in ("s", "r"):
            rows = result["threshold_lattice"][domain]
            for key in ("mean", "p05", "median", "p95"):
                values = [row[key] for row in rows]
                self.assertEqual(values, sorted(values), (domain, key))

    def test_model_run_does_not_mutate_caller_inputs(self):
        gates = {
            "physical_contact": {
                "state": "closed",
                "authority": "boundary_consent",
            }
        }
        history = {"S": {"level": "S5", "status": "historical"}}
        current = {"S": {"level": "S1", "status": "current"}}
        originals = copy.deepcopy((gates, history, current))

        run_full_simulation(
            **kwargs(
                gate_state=gates,
                historical_frontiers=history,
                current_frontiers=current,
                simulation_count=1_000,
                test_mode=True,
            )
        )
        self.assertEqual((gates, history, current), originals)


if __name__ == "__main__":
    unittest.main()
