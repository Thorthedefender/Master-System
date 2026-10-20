import tempfile
import unittest
from pathlib import Path

from services.relational.msc_naughty_test_dependency_resolver import (
    NaughtyTestDependencyResolver,
)
from services.relational.msc_naughty_test_seeded_monte_carlo import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    NaughtyTestSeededMonteCarloEngine,
)
from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_simulator import (
    SEED_POLICY,
)


def lattice(prefix):
    return [
        {
            "level": f"{prefix}{index}",
            "low": max(0.0, index / 11 - 0.035),
            "central": index / 11,
            "high": min(1.0, index / 11 + 0.035),
            "evidence_status": "TEST_FIXTURE",
        }
        for index in range(1, 11)
    ]


def full_payload():
    return {
        "s_lattice": lattice("S"),
        "r_lattice": lattice("R"),
        "s_output_triangular": [0.05, 0.20, 0.45],
        "r_output_triangular": [0.10, 0.35, 0.75],
        "historical_frontiers": {"R": "R10", "S": "S5"},
        "current_frontiers": {"R": "R4", "S": "S1"},
        "gate_snapshot": {"physical_contact": "closed"},
        "initiator_alpha": {
            "ACTOR_A_INIT": 3.25,
            "ACTOR_B_INIT": 0.50,
            "MUTUAL": 0.25,
        },
        "driver_alpha": {
            "ACTOR_A_DRIVER": 3.25,
            "ACTOR_B_DRIVER": 0.50,
            "SHARED_DRIVER": 0.25,
        },
        "primary_initiator": "ACTOR_A_INIT",
        "mechanics_beta": {
            "observable_response": [13, 1],
            "same_domain_reciprocity": [5, 9],
            "voluntary_sustain": [5, 9],
            "independent_reinitiation": [1, 13],
            "self_generated_escalation": [1, 13],
        },
        "directionality_evidence": {
            "raw_current_episode_counts": {
                "ACTOR_A_INIT": 3,
                "ACTOR_B_INIT": 0,
                "MUTUAL": 0,
            },
            "smoothing_prior": 0.25,
            "historical_transfer_weight": 0.25,
            "evidence_status": "TEST_FIXTURE",
        },
        "nt_scenarios": [
            {
                "level": f"NT{index}",
                "scenario_class": f"fixture-{index}",
                "primary_loading": "fixture",
                "required_r_level": min(index, 10),
                "required_s_level": max(0, index - 1),
                "gate_keys": ["physical_contact"] if index >= 6 else [],
                "evidence_classification": "TEST_FIXTURE",
            }
            for index in range(8)
        ],
    }


class NaughtyTestSeededMonteCarloEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = relation["relation_id"]
        self.resolver = NaughtyTestDependencyResolver(self.store)
        self.registry = RelationalCalibrationRegistry(
            self.store,
            dependency_resolver=self.resolver,
        )
        self.engine = NaughtyTestSeededMonteCarloEngine(
            self.store,
            dependency_resolver=self.resolver,
        )
        self.profile = self._create_profile("cal-1")
        self.registry.promote_profile(self.profile["profile_id"])
        self.dependency = self.resolver.resolve(
            relation_id=self.relation_id,
            request_id="deps-1",
            note="fixture",
        )

    def tearDown(self):
        self.temp.cleanup()

    def _create_profile(self, version, payload=None):
        return self.registry.create_profile(
            relation_id=self.relation_id,
            version=version,
            semantic_schema="MSC-RS-ACTION-SEM-1",
            payload=payload if payload is not None else full_payload(),
            source_kind="migration_artifact",
            source_ref=f"calibration:{version}",
            source_tier="tier2",
            evidence_horizon_sequence=0,
        )

    def run_seeded_simulation(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "request_id": "mc-1",
            "dependency_receipt_id": self.dependency["receipt_id"],
            "simulation_count": 250,
            "test_mode": True,
            "note": "Representative C08 seeded run.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.run(**values)

    def test_seeded_run_executes_from_verified_cap200_receipt(self):
        item = self.run_seeded_simulation()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(
            item["dependency_receipt_id"],
            self.dependency["receipt_id"],
        )
        self.assertEqual(item["seed_policy"], SEED_POLICY)
        self.assertEqual(item["simulation_count"], 250)
        self.assertTrue(item["test_mode"])
        self.assertTrue(item["verification"]["ok"])

    def test_result_uses_exact_deterministic_seed(self):
        item = self.run_seeded_simulation()
        self.assertEqual(item["seed"], item["result"]["seed"])
        self.assertEqual(
            item["seed_policy"],
            item["result"]["seed_policy"],
        )

    def test_same_frozen_state_produces_same_seed_across_receipts(self):
        second_dependency = self.resolver.resolve(
            relation_id=self.relation_id,
            request_id="deps-2",
            note="different receipt note",
        )
        first = self.run_seeded_simulation(request_id="mc-state-1")
        second = self.run_seeded_simulation(
            request_id="mc-state-2",
            dependency_receipt_id=second_dependency["receipt_id"],
        )
        self.assertEqual(
            first["state_fingerprint_sha256"],
            second["state_fingerprint_sha256"],
        )
        self.assertEqual(first["seed"], second["seed"])

    def test_request_id_does_not_change_seed(self):
        first = self.run_seeded_simulation(request_id="mc-request-1")
        second = self.run_seeded_simulation(request_id="mc-request-2")
        self.assertEqual(first["seed"], second["seed"])

    def test_note_does_not_change_seed(self):
        first = self.run_seeded_simulation(request_id="mc-note-1", note="first")
        second = self.run_seeded_simulation(request_id="mc-note-2", note="second")
        self.assertEqual(first["seed"], second["seed"])

    def test_draw_count_does_not_change_seed(self):
        first = self.run_seeded_simulation(
            request_id="mc-count-1",
            simulation_count=100,
        )
        second = self.run_seeded_simulation(
            request_id="mc-count-2",
            simulation_count=300,
        )
        self.assertEqual(first["seed"], second["seed"])

    def test_changed_frozen_state_changes_seed(self):
        payload = full_payload()
        payload["initiator_alpha"]["ACTOR_A_INIT"] = 4.25
        second_profile = self._create_profile("cal-2", payload)
        self.registry.promote_profile(second_profile["profile_id"])
        second_dependency = self.resolver.resolve(
            relation_id=self.relation_id,
            request_id="deps-state-2",
        )
        first = self.run_seeded_simulation(request_id="mc-old-state")
        second = self.run_seeded_simulation(
            request_id="mc-new-state",
            dependency_receipt_id=second_dependency["receipt_id"],
        )
        self.assertNotEqual(
            first["state_fingerprint_sha256"],
            second["state_fingerprint_sha256"],
        )
        self.assertNotEqual(first["seed"], second["seed"])

    def test_historical_frozen_dependency_receipt_is_replayable(self):
        old_dependency = self.dependency
        second = self._create_profile("cal-replay-2")
        self.registry.promote_profile(second["profile_id"])
        item = self.run_seeded_simulation(
            request_id="mc-historical-replay",
            dependency_receipt_id=old_dependency["receipt_id"],
        )
        self.assertEqual(
            item["profile_id"],
            self.profile["profile_id"],
        )
        self.assertTrue(item["verification"]["ok"])

    def test_reduced_draw_count_requires_test_mode(self):
        with self.assertRaisesRegex(ValueError, "exactly 1000000 draws"):
            self.run_seeded_simulation(test_mode=False, simulation_count=250)

    def test_positive_draw_count_is_required(self):
        with self.assertRaisesRegex(ValueError, "positive integer"):
            self.run_seeded_simulation(simulation_count=0)

    def test_boolean_draw_count_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "positive integer"):
            self.run_seeded_simulation(simulation_count=True)

    def test_relation_id_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_seeded_simulation(relation_id="")

    def test_request_id_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_seeded_simulation(request_id="")

    def test_dependency_receipt_id_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_seeded_simulation(dependency_receipt_id="")

    def test_unknown_relation_is_rejected(self):
        with self.assertRaises(KeyError):
            self.run_seeded_simulation(relation_id="missing-relation")

    def test_unknown_dependency_receipt_is_rejected(self):
        with self.assertRaises(KeyError):
            self.run_seeded_simulation(dependency_receipt_id="missing-dependency")

    def test_dependency_receipt_from_another_relation_is_rejected(self):
        other = self.store.create_relation(
            person_a_id="person-x",
            person_b_id="person-y",
            label="Other",
        )
        other_registry = RelationalCalibrationRegistry(self.store)
        other_profile = other_registry.create_profile(
            relation_id=other["relation_id"],
            version="other-cal",
            semantic_schema="MSC-RS-ACTION-SEM-1",
            payload=full_payload(),
            source_kind="migration_artifact",
            source_ref="calibration:other",
            source_tier="tier2",
            evidence_horizon_sequence=0,
        )
        other_registry.promote_profile(other_profile["profile_id"])
        other_dep = other_registry.dependency_resolver.resolve(
            relation_id=other["relation_id"],
            request_id="other-deps",
        )
        with self.assertRaisesRegex(ValueError, "another relation"):
            self.run_seeded_simulation(dependency_receipt_id=other_dep["receipt_id"])

    def test_blocked_dependency_receipt_cannot_execute(self):
        other = self.store.create_relation(
            person_a_id="person-u",
            person_b_id="person-v",
            label="No profile",
        )
        blocked = self.resolver.resolve(
            relation_id=other["relation_id"],
            request_id="blocked-deps",
        )
        with self.assertRaisesRegex(ValueError, "not simulation-ready"):
            self.engine.run(
                relation_id=other["relation_id"],
                request_id="blocked-mc",
                dependency_receipt_id=blocked["receipt_id"],
                simulation_count=100,
                test_mode=True,
            )

    def test_tampered_dependency_receipt_cannot_execute(self):
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_dependency_receipts
                SET source_manifest_sha256='tampered'
                WHERE receipt_id=?
                """,
                (self.dependency["receipt_id"],),
            )
        with self.assertRaisesRegex(
            ValueError,
            "failed verification",
        ):
            self.run_seeded_simulation()

    def test_equivalent_request_deduplicates_without_new_run(self):
        first = self.run_seeded_simulation()
        second = self.run_seeded_simulation()
        self.assertEqual(first["run_id"], second["run_id"])
        self.assertTrue(second["deduplicated"])
        with self.store.connect() as con:
            count = con.execute(
                """
                SELECT COUNT(*) AS n
                FROM naughty_test_seeded_monte_carlo_runs
                WHERE relation_id=? AND request_id='mc-1'
                """,
                (self.relation_id,),
            ).fetchone()["n"]
        self.assertEqual(count, 1)

    def test_same_request_changed_draw_count_is_rejected(self):
        self.run_seeded_simulation()
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.run_seeded_simulation(simulation_count=251)

    def test_same_request_changed_note_is_rejected(self):
        self.run_seeded_simulation(note="first")
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.run_seeded_simulation(note="second")

    def test_same_request_changed_dependency_receipt_is_rejected(self):
        self.run_seeded_simulation()
        second_dependency = self.resolver.resolve(
            relation_id=self.relation_id,
            request_id="deps-other",
        )
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.run_seeded_simulation(
                dependency_receipt_id=second_dependency["receipt_id"]
            )

    def test_run_is_persisted_with_result_hash(self):
        item = self.run_seeded_simulation()
        self.assertTrue(item["result_sha256"])
        self.assertEqual(
            item["result_sha256"],
            item["source_manifest"]["result_sha256"],
        )

    def test_latest_and_list_filter_by_dependency_receipt(self):
        first = self.run_seeded_simulation()
        second_dep = self.resolver.resolve(
            relation_id=self.relation_id,
            request_id="deps-filter",
        )
        self.run_seeded_simulation(
            request_id="mc-filter-2",
            dependency_receipt_id=second_dep["receipt_id"],
        )
        latest = self.engine.latest_run(
            self.relation_id,
            dependency_receipt_id=self.dependency["receipt_id"],
        )
        items = self.engine.list_runs(
            self.relation_id,
            dependency_receipt_id=self.dependency["receipt_id"],
        )
        self.assertEqual(latest["run_id"], first["run_id"])
        self.assertEqual(len(items), 1)

    def test_metadata_is_cap201_and_cap202_remains_separate(self):
        metadata = self.run_seeded_simulation()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-201")
        self.assertEqual(metadata["audit_unit"], "LT-AUDIT-MIG-201")
        self.assertFalse(
            metadata["cap_202_million_run_mode_implemented_here"]
        )

    def test_later_simulator_capabilities_are_not_claimed_here(self):
        metadata = self.run_seeded_simulation()["metadata"]
        self.assertFalse(
            metadata["cap_203_full_band_s_lattice_claimed_here"]
        )
        self.assertFalse(
            metadata["cap_204_r_distribution_claimed_here"]
        )
        self.assertFalse(
            metadata["cap_205_s_distribution_claimed_here"]
        )
        self.assertFalse(
            metadata["cap_206_directionality_metrics_claimed_here"]
        )
        self.assertFalse(metadata["cap_207_convergence_claimed_here"])
        self.assertFalse(
            metadata["cap_208_zero_mutation_receipt_claimed_here"]
        )

    def test_output_is_model_derived_not_source_evidence(self):
        item = self.run_seeded_simulation()
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertFalse(
            item["authority"]["monte_carlo_output_is_source_evidence"]
        )

    def test_seeded_core_has_no_relational_authority(self):
        authority = self.run_seeded_simulation()["authority"]
        self.assertFalse(authority["monte_carlo_output_moves_formal_state"])
        self.assertFalse(
            authority["monte_carlo_output_mutates_source_state"]
        )
        self.assertFalse(
            authority["monte_carlo_output_mutates_live_state"]
        )
        self.assertFalse(
            authority["monte_carlo_output_mutates_counterpart_state"]
        )
        self.assertFalse(
            authority["monte_carlo_output_mutates_relationship_state"]
        )
        self.assertFalse(
            authority["monte_carlo_output_mutates_relationship_wall"]
        )
        self.assertFalse(authority["monte_carlo_output_mutates_gates"])
        self.assertFalse(
            authority["monte_carlo_output_mutates_consent"]
        )
        self.assertFalse(
            authority["monte_carlo_output_mutates_calibration"]
        )
        self.assertFalse(authority["monte_carlo_output_promotes_profile"])
        self.assertFalse(authority["monte_carlo_output_executes_behavior"])

    def test_simulation_frequency_not_behavior_or_consent_probability(self):
        authority = self.run_seeded_simulation()["authority"]
        self.assertFalse(
            authority["simulation_frequency_is_behavior_probability"]
        )
        self.assertFalse(
            authority["simulation_frequency_is_consent_probability"]
        )

    def test_readback_detects_seed_tamper(self):
        item = self.run_seeded_simulation()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_seeded_monte_carlo_runs
                SET seed=seed+1 WHERE run_id=?
                """,
                (item["run_id"],),
            )
        verification = self.engine.verify_run(item["run_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("seed_mismatch", verification["errors"])
        self.assertIn(
            "deterministic_seed_mismatch",
            verification["errors"],
        )

    def test_readback_detects_seed_policy_tamper(self):
        item = self.run_seeded_simulation()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_seeded_monte_carlo_runs
                SET seed_policy='RANDOM' WHERE run_id=?
                """,
                (item["run_id"],),
            )
        verification = self.engine.verify_run(item["run_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("seed_policy_mismatch", verification["errors"])
        self.assertIn("unexpected_seed_policy", verification["errors"])

    def test_readback_detects_state_fingerprint_tamper(self):
        item = self.run_seeded_simulation()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_seeded_monte_carlo_runs
                SET state_fingerprint_sha256='tampered'
                WHERE run_id=?
                """,
                (item["run_id"],),
            )
        verification = self.engine.verify_run(item["run_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "state_fingerprint_mismatch",
            verification["errors"],
        )

    def test_readback_detects_result_tamper(self):
        item = self.run_seeded_simulation()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_seeded_monte_carlo_runs
                SET result_json='{}' WHERE run_id=?
                """,
                (item["run_id"],),
            )
        verification = self.engine.verify_run(item["run_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("result_sha256_mismatch", verification["errors"])

    def test_readback_detects_result_hash_tamper(self):
        item = self.run_seeded_simulation()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_seeded_monte_carlo_runs
                SET result_sha256='tampered' WHERE run_id=?
                """,
                (item["run_id"],),
            )
        verification = self.engine.verify_run(item["run_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "result_sha256_manifest_mismatch",
            verification["errors"],
        )

    def test_readback_detects_manifest_hash_tamper(self):
        item = self.run_seeded_simulation()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_seeded_monte_carlo_runs
                SET source_manifest_sha256='tampered'
                WHERE run_id=?
                """,
                (item["run_id"],),
            )
        verification = self.engine.verify_run(item["run_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_readback_detects_test_mode_tamper(self):
        item = self.run_seeded_simulation()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_seeded_monte_carlo_runs
                SET test_mode=0 WHERE run_id=?
                """,
                (item["run_id"],),
            )
        verification = self.engine.verify_run(item["run_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("test_mode_mismatch", verification["errors"])

    def test_no_automatic_feature_registry_entry_is_required(self):
        self.assertFalse(
            self.run_seeded_simulation()["metadata"][
                "automatic_feature_registry_entry_required"
            ]
        )


if __name__ == "__main__":
    unittest.main()
