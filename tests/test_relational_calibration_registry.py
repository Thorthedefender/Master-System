import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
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
                "required_r_level": min(index, 10),
                "required_s_level": max(0, index - 1),
                "gate_keys": ["physical_contact"] if index >= 6 else [],
                "evidence_classification": "TEST_FIXTURE",
            }
            for index in range(8)
        ],
    }


class RelationalCalibrationRegistryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="A ↔ B",
        )
        self.relation_id = relation["relation_id"]
        self.registry = RelationalCalibrationRegistry(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def add_event(self, suffix):
        return self.store.record_event(
            relation_id=self.relation_id,
            source_kind="ingest_artifact",
            source_ref=f"artifact-{suffix}",
            source_revision_id=f"sha-{suffix}",
            evidence_unit_id=f"message-{suffix}",
            event_time=f"2026-09-15T12:0{suffix}:00-05:00",
            available_to_engine_at=f"2026-09-15T12:0{suffix}:00-05:00",
            source_tier="tier1",
            modality="message",
            summary=f"event {suffix}",
        )

    def create_profile(self, version="cal-1", horizon=0, payload=None):
        return self.registry.create_profile(
            relation_id=self.relation_id,
            version=version,
            semantic_schema="MSC-RS-ACTION-SEM-1",
            payload=payload if payload is not None else full_payload(),
            source_kind="migration_artifact",
            source_ref=f"calibration:{version}",
            source_tier="tier2",
            evidence_horizon_sequence=horizon,
        )

    def test_profile_requires_explicit_promotion_and_supersedes_prior(self):
        first = self.create_profile("cal-1")
        self.assertEqual(first["status"], "candidate")
        self.assertIsNone(self.registry.current_profile(self.relation_id))

        promoted = self.registry.promote_profile(first["profile_id"])
        self.assertEqual(promoted["status"], "promoted")
        self.assertEqual(
            self.registry.current_profile(self.relation_id)["profile_id"],
            first["profile_id"],
        )

        second = self.create_profile("cal-2")
        self.registry.promote_profile(second["profile_id"])
        current = self.registry.current_profile(self.relation_id)
        self.assertEqual(current["profile_id"], second["profile_id"])

        with self.store.connect() as con:
            previous = con.execute(
                """
                SELECT status FROM relational_calibration_profiles
                WHERE profile_id=?
                """,
                (first["profile_id"],),
            ).fetchone()
        self.assertEqual(previous["status"], "superseded")

    def test_profile_cannot_silently_inherit_another_relations_lattice(self):
        payload = full_payload()
        payload.pop("s_lattice")
        with self.assertRaisesRegex(ValueError, "relation-specific s_lattice"):
            self.create_profile(payload=payload)

        payload = full_payload()
        payload.pop("r_lattice")
        with self.assertRaisesRegex(ValueError, "relation-specific r_lattice"):
            self.create_profile(version="missing-r", payload=payload)

    def test_invalid_nonmonotonic_lattice_is_rejected(self):
        payload = full_payload()
        payload["s_lattice"][4]["central"] = 0.01
        with self.assertRaisesRegex(ValueError, "invalid|monotonic"):
            self.create_profile(payload=payload)

    def test_evidence_fingerprint_tracks_immutable_source_horizon(self):
        first = self.add_event("1")
        fp1 = self.registry.evidence_fingerprint(self.relation_id)
        self.assertEqual(fp1["event_count"], 1)
        self.assertEqual(fp1["horizon_sequence"], first["ingest_sequence"])

        self.add_event("2")
        fp2 = self.registry.evidence_fingerprint(self.relation_id)
        self.assertEqual(fp2["event_count"], 2)
        self.assertNotEqual(fp1["sha256"], fp2["sha256"])

        frozen = self.registry.evidence_fingerprint(
            self.relation_id,
            through_sequence=first["ingest_sequence"],
        )
        self.assertEqual(frozen["sha256"], fp1["sha256"])

    def test_profile_horizon_zero_does_not_leak_later_evidence(self):
        self.add_event("1")
        profile = self.create_profile("empty-horizon", horizon=0)
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=200,
            test_mode=True,
        )
        self.assertEqual(result["evidence"]["event_count"], 0)
        self.assertEqual(result["evidence"]["horizon_sequence"], 0)

    def test_simulation_is_persisted_as_model_output_not_evidence(self):
        event = self.add_event("1")
        profile = self.create_profile(
            "cal-sim",
            horizon=event["ingest_sequence"],
        )
        self.registry.promote_profile(profile["profile_id"])

        before = self.store.state(self.relation_id)["summary"]
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=2_000,
            test_mode=True,
        )
        after = self.store.state(self.relation_id)["summary"]

        self.assertTrue(result["ok"])
        self.assertFalse(result["result"]["release_valid"])
        self.assertEqual(result["mutations"]["evidence"], False)
        self.assertEqual(result["mutations"]["gates"], False)
        self.assertEqual(result["mutations"]["wall"], False)
        self.assertEqual(result["mutations"]["profile_promoted"], False)
        self.assertEqual(before["events"], after["events"])
        self.assertEqual(before["gates"], after["gates"])
        self.assertEqual(before["snapshots"], after["snapshots"])

        runs = self.registry.simulation_runs(self.relation_id)
        self.assertEqual(len(runs), 1)
        self.assertEqual(
            runs[0]["simulation_run_id"],
            result["simulation_run_id"],
        )
        self.assertFalse(runs[0]["release_valid"])

    def test_simulation_requires_promoted_profile(self):
        self.create_profile("candidate-only")
        with self.assertRaisesRegex(ValueError, "no promoted calibration profile"):
            self.registry.run_simulation(
                self.relation_id,
                simulation_count=100,
                test_mode=True,
            )


    def test_simulation_runtime_returns_cap201_seeded_run(self):
        profile = self.create_profile("cap201-runtime")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=200,
            test_mode=True,
            dependency_request_id="cap201-runtime-deps",
            monte_carlo_request_id="cap201-runtime-mc",
        )
        seeded = result["seeded_monte_carlo"]
        self.assertEqual(
            seeded["schema"],
            "MSC-NAUGHTY-TEST-SEEDED-MONTE-CARLO-1.0",
        )
        self.assertEqual(
            seeded["dependency_receipt_id"],
            result["dependency_resolution"]["receipt_id"],
        )
        self.assertEqual(seeded["result"], result["result"])
        self.assertTrue(seeded["verification"]["ok"])

    def test_simulation_runtime_retry_deduplicates_cap201_run(self):
        profile = self.create_profile("cap201-retry")
        self.registry.promote_profile(profile["profile_id"])
        kwargs = {
            "simulation_count": 150,
            "test_mode": True,
            "dependency_request_id": "cap201-retry-deps",
            "monte_carlo_request_id": "cap201-retry-mc",
        }
        first = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        second = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        self.assertEqual(
            first["seeded_monte_carlo"]["run_id"],
            second["seeded_monte_carlo"]["run_id"],
        )
        self.assertTrue(
            second["seeded_monte_carlo"]["deduplicated"]
        )

    def test_simulation_runtime_same_state_keeps_same_cap201_seed(self):
        profile = self.create_profile("cap201-seed")
        self.registry.promote_profile(profile["profile_id"])
        first = self.registry.run_simulation(
            self.relation_id,
            simulation_count=100,
            test_mode=True,
            dependency_request_id="cap201-seed-deps-1",
            monte_carlo_request_id="cap201-seed-mc-1",
        )
        second = self.registry.run_simulation(
            self.relation_id,
            simulation_count=250,
            test_mode=True,
            dependency_request_id="cap201-seed-deps-2",
            monte_carlo_request_id="cap201-seed-mc-2",
        )
        self.assertEqual(
            first["seeded_monte_carlo"]["seed"],
            second["seeded_monte_carlo"]["seed"],
        )
        self.assertNotEqual(
            first["seeded_monte_carlo"]["simulation_count"],
            second["seeded_monte_carlo"]["simulation_count"],
        )


    def test_simulation_runtime_returns_cap203_s_lattice_receipt(self):
        profile = self.create_profile("cap203-runtime")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=200,
            test_mode=True,
            dependency_request_id="cap203-runtime-deps",
            monte_carlo_request_id="cap203-runtime-mc",
            s_lattice_request_id="cap203-runtime-s-lattice",
        )
        receipt = result["s_lattice"]
        self.assertEqual(
            receipt["schema"],
            "MSC-NAUGHTY-TEST-S-LATTICE-1.0",
        )
        self.assertEqual(
            receipt["cap201_run_id"],
            result["seeded_monte_carlo"]["run_id"],
        )
        self.assertEqual(
            [row["level"] for row in receipt["s_lattice"]],
            [f"S{i}" for i in range(1, 11)],
        )
        self.assertEqual(
            [row["level"] for row in receipt["s_summary"]],
            [f"S{i}" for i in range(1, 11)],
        )
        self.assertTrue(receipt["verification"]["ok"])
        self.assertFalse(
            receipt["rung_achievement_distribution_in_scope"]
        )

    def test_simulation_runtime_retry_deduplicates_cap203_receipt(self):
        profile = self.create_profile("cap203-retry")
        self.registry.promote_profile(profile["profile_id"])
        kwargs = {
            "simulation_count": 150,
            "test_mode": True,
            "dependency_request_id": "cap203-retry-deps",
            "monte_carlo_request_id": "cap203-retry-mc",
            "s_lattice_request_id": "cap203-retry-s-lattice",
        }
        first = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        second = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        self.assertEqual(
            first["s_lattice"]["receipt_id"],
            second["s_lattice"]["receipt_id"],
        )
        self.assertTrue(second["s_lattice"]["deduplicated"])

    def test_cap203_receipt_is_threshold_lattice_not_s_rung_distribution(self):
        profile = self.create_profile("cap203-scope")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=100,
            test_mode=True,
            dependency_request_id="cap203-scope-deps",
            monte_carlo_request_id="cap203-scope-mc",
            s_lattice_request_id="cap203-scope-s-lattice",
        )
        receipt = result["s_lattice"]
        self.assertIn("s_summary", receipt)
        self.assertIn("s_gap_summary", receipt)
        self.assertNotIn("rung_achievement", receipt)
        self.assertFalse(
            receipt["metadata"]["cap_205_s_distribution_claimed_here"]
        )


    def test_simulation_runtime_returns_cap204_r_distribution_receipt(self):
        profile = self.create_profile("cap204-runtime")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=200,
            test_mode=True,
            dependency_request_id="cap204-runtime-deps",
            monte_carlo_request_id="cap204-runtime-mc",
            s_lattice_request_id="cap204-runtime-s-lattice",
            r_rung_distribution_request_id="cap204-runtime-r-dist",
        )
        receipt = result["r_rung_distribution"]
        self.assertEqual(
            receipt["schema"],
            "MSC-NAUGHTY-TEST-R-RUNG-DISTRIBUTION-1.0",
        )
        self.assertEqual(
            receipt["cap201_run_id"],
            result["seeded_monte_carlo"]["run_id"],
        )
        self.assertEqual(
            [row["level"] for row in receipt["r_distribution"]],
            [f"R{i}" for i in range(11)],
        )
        self.assertEqual(
            sum(
                row["exact_highest_count"]
                for row in receipt["r_distribution"]
            ),
            200,
        )
        self.assertTrue(receipt["verification"]["ok"])

    def test_simulation_runtime_retry_deduplicates_cap204_receipt(self):
        profile = self.create_profile("cap204-retry")
        self.registry.promote_profile(profile["profile_id"])
        kwargs = {
            "simulation_count": 150,
            "test_mode": True,
            "dependency_request_id": "cap204-retry-deps",
            "monte_carlo_request_id": "cap204-retry-mc",
            "s_lattice_request_id": "cap204-retry-s-lattice",
            "r_rung_distribution_request_id": "cap204-retry-r-dist",
        }
        first = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        second = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        self.assertEqual(
            first["r_rung_distribution"]["receipt_id"],
            second["r_rung_distribution"]["receipt_id"],
        )
        self.assertTrue(
            second["r_rung_distribution"]["deduplicated"]
        )

    def test_cap204_receipt_excludes_cap205_and_cap206_outputs(self):
        profile = self.create_profile("cap204-scope")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=100,
            test_mode=True,
            dependency_request_id="cap204-scope-deps",
            monte_carlo_request_id="cap204-scope-mc",
            s_lattice_request_id="cap204-scope-s-lattice",
            r_rung_distribution_request_id="cap204-scope-r-dist",
        )
        receipt = result["r_rung_distribution"]
        self.assertIn("r_distribution", receipt)
        self.assertNotIn("s_distribution", receipt)
        self.assertNotIn("initiator_cross_tab", receipt)
        self.assertFalse(receipt["s_distribution_in_scope"])
        self.assertFalse(receipt["initiator_cross_tab_in_scope"])


    def test_simulation_runtime_returns_cap205_s_distribution_receipt(self):
        profile = self.create_profile("cap205-runtime")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=200,
            test_mode=True,
            dependency_request_id="cap205-runtime-deps",
            monte_carlo_request_id="cap205-runtime-mc",
            s_lattice_request_id="cap205-runtime-s-lattice",
            r_rung_distribution_request_id="cap205-runtime-r-dist",
            s_rung_distribution_request_id="cap205-runtime-s-dist",
        )
        receipt = result["s_rung_distribution"]
        self.assertEqual(
            receipt["schema"],
            "MSC-NAUGHTY-TEST-S-RUNG-DISTRIBUTION-1.0",
        )
        self.assertEqual(
            receipt["cap201_run_id"],
            result["seeded_monte_carlo"]["run_id"],
        )
        self.assertEqual(
            [row["level"] for row in receipt["s_distribution"]],
            [f"S{i}" for i in range(11)],
        )
        self.assertEqual(
            sum(
                row["exact_highest_count"]
                for row in receipt["s_distribution"]
            ),
            200,
        )
        self.assertTrue(receipt["verification"]["ok"])

    def test_simulation_runtime_retry_deduplicates_cap205_receipt(self):
        profile = self.create_profile("cap205-retry")
        self.registry.promote_profile(profile["profile_id"])
        kwargs = {
            "simulation_count": 150,
            "test_mode": True,
            "dependency_request_id": "cap205-retry-deps",
            "monte_carlo_request_id": "cap205-retry-mc",
            "s_lattice_request_id": "cap205-retry-s-lattice",
            "r_rung_distribution_request_id": "cap205-retry-r-dist",
            "s_rung_distribution_request_id": "cap205-retry-s-dist",
        }
        first = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        second = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        self.assertEqual(
            first["s_rung_distribution"]["receipt_id"],
            second["s_rung_distribution"]["receipt_id"],
        )
        self.assertTrue(
            second["s_rung_distribution"]["deduplicated"]
        )

    def test_cap205_receipt_excludes_cap203_and_cap206_outputs(self):
        profile = self.create_profile("cap205-scope")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=100,
            test_mode=True,
            dependency_request_id="cap205-scope-deps",
            monte_carlo_request_id="cap205-scope-mc",
            s_lattice_request_id="cap205-scope-s-lattice",
            r_rung_distribution_request_id="cap205-scope-r-dist",
            s_rung_distribution_request_id="cap205-scope-s-dist",
        )
        receipt = result["s_rung_distribution"]
        self.assertIn("s_distribution", receipt)
        self.assertNotIn("threshold_lattice", receipt)
        self.assertNotIn("initiator_cross_tab", receipt)
        self.assertFalse(receipt["threshold_lattice_in_scope"])
        self.assertFalse(receipt["initiator_cross_tab_in_scope"])


    def test_simulation_runtime_returns_cap206_directionality_receipt(self):
        profile = self.create_profile("cap206-runtime")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=200,
            test_mode=True,
            dependency_request_id="cap206-runtime-deps",
            monte_carlo_request_id="cap206-runtime-mc",
            s_lattice_request_id="cap206-runtime-s-lattice",
            r_rung_distribution_request_id="cap206-runtime-r-dist",
            s_rung_distribution_request_id="cap206-runtime-s-dist",
            controller_initiator_metrics_request_id=(
                "cap206-runtime-directionality"
            ),
        )
        receipt = result["controller_initiator_metrics"]
        self.assertEqual(
            receipt["schema"],
            "MSC-NAUGHTY-TEST-CONTROLLER-INITIATOR-METRICS-1.0",
        )
        self.assertEqual(
            receipt["cap201_run_id"],
            result["seeded_monte_carlo"]["run_id"],
        )
        self.assertEqual(
            sum(
                row["count"]
                for row in receipt["initiator_metrics"].values()
            ),
            200,
        )
        self.assertEqual(
            sum(
                row["count"]
                for row in receipt["controller_metrics"].values()
            ),
            200,
        )
        self.assertTrue(receipt["verification"]["ok"])

    def test_simulation_runtime_retry_deduplicates_cap206_receipt(self):
        profile = self.create_profile("cap206-retry")
        self.registry.promote_profile(profile["profile_id"])
        kwargs = {
            "simulation_count": 150,
            "test_mode": True,
            "dependency_request_id": "cap206-retry-deps",
            "monte_carlo_request_id": "cap206-retry-mc",
            "s_lattice_request_id": "cap206-retry-s-lattice",
            "r_rung_distribution_request_id": "cap206-retry-r-dist",
            "s_rung_distribution_request_id": "cap206-retry-s-dist",
            "controller_initiator_metrics_request_id": (
                "cap206-retry-directionality"
            ),
        }
        first = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        second = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        self.assertEqual(
            first["controller_initiator_metrics"]["receipt_id"],
            second["controller_initiator_metrics"]["receipt_id"],
        )
        self.assertTrue(
            second["controller_initiator_metrics"]["deduplicated"]
        )

    def test_cap206_receipt_keeps_convergence_and_zero_mutation_out_of_scope(self):
        profile = self.create_profile("cap206-scope")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=100,
            test_mode=True,
            dependency_request_id="cap206-scope-deps",
            monte_carlo_request_id="cap206-scope-mc",
            s_lattice_request_id="cap206-scope-s-lattice",
            r_rung_distribution_request_id="cap206-scope-r-dist",
            s_rung_distribution_request_id="cap206-scope-s-dist",
            controller_initiator_metrics_request_id=(
                "cap206-scope-directionality"
            ),
        )
        receipt = result["controller_initiator_metrics"]
        self.assertIn("initiator_metrics", receipt)
        self.assertIn("controller_metrics", receipt)
        self.assertIn("initiator_cross_tab", receipt)
        self.assertFalse(receipt["convergence_in_scope"])
        self.assertFalse(receipt["zero_mutation_receipt_in_scope"])


    def test_simulation_runtime_returns_cap207_convergence_receipt(self):
        profile = self.create_profile("cap207-runtime")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=200,
            test_mode=True,
            dependency_request_id="cap207-runtime-deps",
            monte_carlo_request_id="cap207-runtime-mc",
            s_lattice_request_id="cap207-runtime-s-lattice",
            r_rung_distribution_request_id="cap207-runtime-r-dist",
            s_rung_distribution_request_id="cap207-runtime-s-dist",
            controller_initiator_metrics_request_id=(
                "cap207-runtime-directionality"
            ),
            convergence_check_request_id="cap207-runtime-convergence",
        )
        receipt = result["convergence_check"]
        self.assertEqual(
            receipt["schema"],
            "MSC-NAUGHTY-TEST-CONVERGENCE-CHECK-1.0",
        )
        self.assertEqual(
            receipt["cap201_run_id"],
            result["seeded_monte_carlo"]["run_id"],
        )
        self.assertEqual(
            len(receipt["convergence_diagnostic"]["details"]),
            60,
        )
        self.assertEqual(
            receipt["numeric_threshold_policy"],
            "UNSPECIFIED_BY_SOURCE",
        )
        self.assertTrue(receipt["verification"]["ok"])

    def test_simulation_runtime_retry_deduplicates_cap207_receipt(self):
        profile = self.create_profile("cap207-retry")
        self.registry.promote_profile(profile["profile_id"])
        kwargs = {
            "simulation_count": 150,
            "test_mode": True,
            "dependency_request_id": "cap207-retry-deps",
            "monte_carlo_request_id": "cap207-retry-mc",
            "s_lattice_request_id": "cap207-retry-s-lattice",
            "r_rung_distribution_request_id": "cap207-retry-r-dist",
            "s_rung_distribution_request_id": "cap207-retry-s-dist",
            "controller_initiator_metrics_request_id": (
                "cap207-retry-directionality"
            ),
            "convergence_check_request_id": "cap207-retry-convergence",
        }
        first = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        second = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        self.assertEqual(
            first["convergence_check"]["receipt_id"],
            second["convergence_check"]["receipt_id"],
        )
        self.assertTrue(second["convergence_check"]["deduplicated"])

    def test_cap207_receipt_keeps_cap208_out_of_scope(self):
        profile = self.create_profile("cap207-scope")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=100,
            test_mode=True,
            dependency_request_id="cap207-scope-deps",
            monte_carlo_request_id="cap207-scope-mc",
            s_lattice_request_id="cap207-scope-s-lattice",
            r_rung_distribution_request_id="cap207-scope-r-dist",
            s_rung_distribution_request_id="cap207-scope-s-dist",
            controller_initiator_metrics_request_id=(
                "cap207-scope-directionality"
            ),
            convergence_check_request_id="cap207-scope-convergence",
        )
        receipt = result["convergence_check"]
        self.assertIn("convergence_diagnostic", receipt)
        self.assertFalse(receipt["zero_mutation_receipt_in_scope"])
        self.assertEqual(
            receipt["pass_fail_without_source_threshold"],
            "NOT_APPLICABLE",
        )


    def test_simulation_runtime_returns_cap208_zero_mutation_receipt(self):
        profile = self.create_profile("cap208-runtime")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=200,
            test_mode=True,
            dependency_request_id="cap208-runtime-deps",
            monte_carlo_request_id="cap208-runtime-mc",
            s_lattice_request_id="cap208-runtime-s-lattice",
            r_rung_distribution_request_id="cap208-runtime-r-dist",
            s_rung_distribution_request_id="cap208-runtime-s-dist",
            controller_initiator_metrics_request_id=(
                "cap208-runtime-directionality"
            ),
            convergence_check_request_id="cap208-runtime-convergence",
            zero_mutation_request_id="cap208-runtime-zero-mutation",
        )
        receipt = result["zero_mutation_receipt"]
        self.assertEqual(
            receipt["schema"],
            "MSC-NAUGHTY-TEST-ZERO-MUTATION-RECEIPT-1.0",
        )
        self.assertEqual(
            receipt["cap201_run_id"],
            result["seeded_monte_carlo"]["run_id"],
        )
        self.assertTrue(receipt["zero_mutation_verified"])
        self.assertTrue(receipt["verification"]["ok"])
        self.assertEqual(
            receipt["frozen_authority_snapshot"]["gate_state"],
            receipt["output_authority_echo"]["gate_state"],
        )
        self.assertEqual(
            result["mutations"],
            {
                "evidence": False,
                "gates": False,
                "wall": False,
                "profile_promoted": False,
            },
        )

    def test_simulation_runtime_retry_deduplicates_cap208_receipt(self):
        profile = self.create_profile("cap208-retry")
        self.registry.promote_profile(profile["profile_id"])
        kwargs = {
            "simulation_count": 150,
            "test_mode": True,
            "dependency_request_id": "cap208-retry-deps",
            "monte_carlo_request_id": "cap208-retry-mc",
            "s_lattice_request_id": "cap208-retry-s-lattice",
            "r_rung_distribution_request_id": "cap208-retry-r-dist",
            "s_rung_distribution_request_id": "cap208-retry-s-dist",
            "controller_initiator_metrics_request_id": (
                "cap208-retry-directionality"
            ),
            "convergence_check_request_id": "cap208-retry-convergence",
            "zero_mutation_request_id": "cap208-retry-zero-mutation",
        }
        first = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        second = self.registry.run_simulation(
            self.relation_id,
            **kwargs,
        )
        self.assertEqual(
            first["zero_mutation_receipt"]["receipt_id"],
            second["zero_mutation_receipt"]["receipt_id"],
        )
        self.assertTrue(
            second["zero_mutation_receipt"]["deduplicated"]
        )

    def test_cap208_receipt_keeps_cap209_out_of_scope(self):
        profile = self.create_profile("cap208-scope")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=100,
            test_mode=True,
            dependency_request_id="cap208-scope-deps",
            monte_carlo_request_id="cap208-scope-mc",
            s_lattice_request_id="cap208-scope-s-lattice",
            r_rung_distribution_request_id="cap208-scope-r-dist",
            s_rung_distribution_request_id="cap208-scope-s-dist",
            controller_initiator_metrics_request_id=(
                "cap208-scope-directionality"
            ),
            convergence_check_request_id="cap208-scope-convergence",
            zero_mutation_request_id="cap208-scope-zero-mutation",
        )
        receipt = result["zero_mutation_receipt"]
        self.assertFalse(
            receipt["metadata"]["cap_209_hydraulic_pressure_claimed_here"]
        )
        self.assertEqual(
            receipt["proof_scope"],
            "SIMULATOR_VISIBLE_FROZEN_AUTHORITY_STATE",
        )


    def test_registry_exposes_cap209_hydraulic_pressure_engine(self):
        receipt = self.registry.hydraulic_pressure.run(
            relation_id=self.relation_id,
            request_id="cap209-registry-pressure",
            note="registry CAP-209 historical replay",
            actor="owner-admin",
        )
        self.assertEqual(
            receipt["schema"],
            "MSC-HYDRAULIC-PRESSURE-1.0",
        )
        self.assertEqual(
            receipt["metadata"]["source_capability"],
            "CAP-209",
        )
        self.assertTrue(receipt["historical_replay_only"])
        self.assertFalse(receipt["live_pressure_recomputed"])
        self.assertTrue(receipt["verification"]["ok"])

    def test_parent_simulation_does_not_auto_materialize_cap209(self):
        profile = self.create_profile("cap209-parent-scope")
        self.registry.promote_profile(profile["profile_id"])
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=100,
            test_mode=True,
            dependency_request_id="cap209-parent-deps",
            monte_carlo_request_id="cap209-parent-mc",
            s_lattice_request_id="cap209-parent-s-lattice",
            r_rung_distribution_request_id="cap209-parent-r-dist",
            s_rung_distribution_request_id="cap209-parent-s-dist",
            controller_initiator_metrics_request_id=(
                "cap209-parent-directionality"
            ),
            convergence_check_request_id="cap209-parent-convergence",
            zero_mutation_request_id="cap209-parent-zero-mutation",
        )
        self.assertNotIn("hydraulic_pressure", result)

    def test_cap209_registry_scope_keeps_cap210_out_of_scope(self):
        receipt = self.registry.hydraulic_pressure.run(
            relation_id=self.relation_id,
            request_id="cap209-registry-scope",
            note="CAP-209 scope boundary",
            actor="owner-admin",
        )
        self.assertFalse(
            receipt["metadata"]["cap_210_diameter_claimed_here"]
        )
        self.assertFalse(
            receipt["metadata"]["automatic_parent_simulation_materialization"]
        )



    def test_registry_exposes_cap210_hydraulic_diameter_engine(self):
        receipt = self.registry.hydraulic_diameter.run(
            relation_id=self.relation_id,
            request_id="cap210-registry-diameter",
            note="registry CAP-210 historical replay",
            actor="owner-admin",
        )
        self.assertEqual(
            receipt["schema"],
            "MSC-HYDRAULIC-DIAMETER-1.0",
        )
        self.assertEqual(receipt["metadata"]["source_capability"], "CAP-210")
        self.assertEqual(receipt["r_start_diameter"], 328)
        self.assertEqual(receipt["r_end_diameter"], 654)
        self.assertEqual(receipt["s_start_diameter"], 289)
        self.assertEqual(receipt["s_end_diameter"], 572)
        self.assertTrue(receipt["historical_replay_only"])
        self.assertFalse(receipt["live_diameter_recomputed"])
        self.assertTrue(receipt["verification"]["ok"])

    def test_cap210_remains_explicit_only_and_separate_from_cap209(self):
        receipt = self.registry.hydraulic_diameter.run(
            relation_id=self.relation_id,
            request_id="cap210-registry-scope",
        )
        self.assertFalse(
            receipt["metadata"]["automatic_parent_simulation_materialization"]
        )
        self.assertFalse(receipt["metadata"]["cap_209_pressure_claimed_here"])
        self.assertFalse(receipt["metadata"]["cap_211_strength_claimed_here"])



    def test_registry_exposes_cap211_hydraulic_strength(self):
        receipt = self.registry.hydraulic_strength.run(
            relation_id=self.relation_id,
            request_id="cap211-registry-strength",
            note="CAP-211 historical replay",
            actor="owner-admin",
        )
        self.assertEqual(receipt["schema"], "MSC-HYDRAULIC-STRENGTH-1.0")
        self.assertEqual(receipt["metadata"]["source_capability"], "CAP-211")
        self.assertEqual(receipt["metadata"]["audit_unit"], "LT-AUDIT-MIG-211")
        self.assertEqual(
            (
                receipt["r_start_strength"], receipt["r_end_strength"],
                receipt["s_start_strength"], receipt["s_end_strength"],
            ),
            (423, 750, 400, 701),
        )
        self.assertTrue(receipt["verification"]["ok"])
        self.assertTrue(receipt["historical_replay_only"])
        self.assertFalse(receipt["live_strength_recomputed"])

    def test_cap211_registry_scope_avoids_parent_auto_run_and_other_hydraulics(self):
        receipt = self.registry.hydraulic_strength.run(
            relation_id=self.relation_id,
            request_id="cap211-strength-scope",
        )
        metadata = receipt["metadata"]
        self.assertFalse(metadata["automatic_parent_simulation_materialization"])
        self.assertFalse(metadata["cap_209_pressure_claimed_here"])
        self.assertFalse(metadata["cap_210_diameter_claimed_here"])
        self.assertFalse(metadata["cap_212_qualified_flow_claimed_here"])
        self.assertFalse(metadata["cap_213_uncertainty_envelope_claimed_here"])
        self.assertFalse(receipt["authority"]["strength_mutates_master_wall"])
        self.assertFalse(receipt["authority"]["strength_mutates_consent"])



    def test_registry_exposes_cap212_qualified_flow_historical_adapter(self):
        receipt = self.registry.hydraulic_qualified_flow.run(
            relation_id=self.relation_id, request_id="cap212-registry",
            note="recovered historical source replay", actor="owner-admin",
        )
        self.assertEqual(receipt["schema"], "MSC-HYDRAULIC-QUALIFIED-FLOW-1.0")
        self.assertEqual(receipt["metadata"]["source_capability"], "CAP-212")
        self.assertEqual(receipt["metadata"]["audit_unit"], "LT-AUDIT-MIG-212")
        self.assertEqual(
            (receipt["r_start_qualified_flow"], receipt["r_end_qualified_flow"],
             receipt["s_start_qualified_flow"], receipt["s_end_qualified_flow"]),
            (134, 565, 68, 249),
        )
        self.assertTrue(receipt["verification"]["ok"])
        self.assertFalse(receipt["live_qualified_flow_recomputed"])

    def test_cap212_parent_simulation_never_automaterializes_recovered_flow(self):
        receipt = self.registry.hydraulic_qualified_flow.run(
            relation_id=self.relation_id, request_id="cap212-scope",
        )
        self.assertFalse(receipt["metadata"]["automatic_parent_simulation_materialization"])
        self.assertFalse(receipt["metadata"]["cap_209_pressure_claimed_here"])
        self.assertFalse(receipt["metadata"]["cap_210_diameter_claimed_here"])
        self.assertFalse(receipt["metadata"]["cap_211_strength_claimed_here"])
        self.assertFalse(receipt["metadata"]["cap_213_uncertainty_envelope_claimed_here"])
        self.assertFalse(receipt["authority"]["qualified_flow_mutates_master_wall"])
        self.assertFalse(receipt["authority"]["qualified_flow_mutates_consent"])



    def test_registry_exposes_cap213_hydraulic_uncertainty_envelope(self):
        receipt = self.registry.hydraulic_uncertainty_envelope.run(
            relation_id=self.relation_id,
            request_id="cap213-registry-uncertainty",
            note="source uncertainty working annotation",
            actor="owner-admin",
        )
        self.assertEqual(receipt["schema"], "MSC-HYDRAULIC-UNCERTAINTY-ENVELOPE-1.0")
        self.assertEqual(receipt["metadata"]["source_capability"], "CAP-213")
        self.assertEqual(receipt["metadata"]["audit_unit"], "LT-AUDIT-MIG-213")
        self.assertTrue(receipt["verification"]["ok"])
        self.assertEqual(receipt["uncertainty_plus_minus"], 80)
        self.assertEqual(
            (receipt["r_start_uncertainty_envelope"],
             receipt["r_end_uncertainty_envelope"],
             receipt["s_start_uncertainty_envelope"],
             receipt["s_end_uncertainty_envelope"]),
            (80, 80, 80, 80),
        )
        self.assertFalse(receipt["live_uncertainty_envelope_recomputed"])

    def test_cap213_registry_never_auto_materializes_probabilistic_predictions(self):
        receipt = self.registry.hydraulic_uncertainty_envelope.run(
            relation_id=self.relation_id, request_id="cap213-registry-scope",
        )
        metadata = receipt["metadata"]
        self.assertFalse(metadata["automatic_parent_simulation_materialization"])
        self.assertFalse(metadata["distribution_or_coverage_recovered"])
        self.assertFalse(metadata["cap_209_pressure_claimed_here"])
        self.assertFalse(metadata["cap_210_diameter_claimed_here"])
        self.assertFalse(metadata["cap_211_strength_claimed_here"])
        self.assertFalse(metadata["cap_212_qualified_flow_claimed_here"])
        self.assertFalse(receipt["authority"]["uncertainty_envelope_mutates_master_wall"])
        self.assertFalse(receipt["authority"]["uncertainty_envelope_mutates_consent"])


if __name__ == "__main__":
    unittest.main()
