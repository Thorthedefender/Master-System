import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_naughty_test_dependency_resolver import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    NaughtyTestDependencyResolver,
)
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
                "primary_loading": "fixture",
                "required_r_level": min(index, 10),
                "required_s_level": max(0, index - 1),
                "gate_keys": ["physical_contact"] if index >= 6 else [],
                "evidence_classification": "TEST_FIXTURE",
            }
            for index in range(8)
        ],
    }


class NaughtyTestDependencyResolverTests(unittest.TestCase):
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
        self.registry = RelationalCalibrationRegistry(self.store)
        self.engine = NaughtyTestDependencyResolver(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def add_event(self, suffix="1"):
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

    def create_profile(
        self,
        version="cal-1",
        *,
        horizon=0,
        payload=None,
        promote=True,
    ):
        item = self.registry.create_profile(
            relation_id=self.relation_id,
            version=version,
            semantic_schema="MSC-RS-ACTION-SEM-1",
            payload=payload if payload is not None else full_payload(),
            source_kind="migration_artifact",
            source_ref=f"calibration:{version}",
            source_tier="tier2",
            evidence_horizon_sequence=horizon,
        )
        if promote:
            item = self.registry.promote_profile(item["profile_id"])
        return item

    def resolve(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "request_id": "nt-deps-req-1",
            "note": "Representative C08 dependency resolution.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.resolve(**values)

    def test_current_promoted_complete_profile_resolves(self):
        event = self.add_event()
        profile = self.create_profile(
            horizon=event["ingest_sequence"],
        )
        item = self.resolve()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(
            item["dependency_status"],
            "RESOLVED_CURRENT_COMPATIBLE_HEADS",
        )
        self.assertTrue(item["ready_for_simulation"])
        self.assertEqual(item["profile_id"], profile["profile_id"])
        self.assertEqual(item["missing_dependencies"], [])
        self.assertEqual(item["incompatible_dependencies"], [])
        self.assertTrue(item["verification"]["ok"])

    def test_source_capability_metadata_is_cap200(self):
        self.create_profile()
        metadata = self.resolve()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-200")
        self.assertEqual(metadata["audit_unit"], "LT-AUDIT-MIG-200")
        self.assertEqual(
            metadata["input_contract"],
            "CURRENT_COMPATIBLE_HEADS",
        )

    def test_dependency_snapshot_contains_required_current_heads(self):
        self.create_profile()
        dependencies = self.resolve()["dependencies"]
        self.assertEqual(
            set(dependencies),
            {
                "s_lattice",
                "r_lattice",
                "s_output_triangular",
                "r_output_triangular",
                "initiator_alpha",
                "driver_alpha",
                "primary_initiator",
                "mechanics_beta",
                "historical_frontiers",
                "current_frontiers",
                "gate_snapshot",
                "directionality_evidence",
                "nt_scenarios",
            },
        )

    def test_evidence_fingerprint_is_frozen_to_profile_horizon(self):
        first = self.add_event("1")
        profile = self.create_profile(
            horizon=first["ingest_sequence"],
        )
        self.add_event("2")
        item = self.resolve()
        self.assertEqual(
            item["evidence_horizon_sequence"],
            profile["evidence_horizon_sequence"],
        )
        self.assertEqual(
            item["source_manifest"]["evidence"]["event_count"],
            1,
        )
        self.assertEqual(
            item["source_manifest"]["evidence"][
                "current_evidence_horizon_sequence"
            ],
            2,
        )

    def test_zero_horizon_is_valid_current_dependency_head(self):
        self.add_event()
        self.create_profile(horizon=0)
        item = self.resolve()
        self.assertTrue(item["ready_for_simulation"])
        self.assertEqual(item["evidence_horizon_sequence"], 0)
        self.assertEqual(
            item["source_manifest"]["evidence"]["event_count"],
            0,
        )

    def test_no_promoted_profile_persists_blocked_receipt(self):
        item = self.resolve()
        self.assertEqual(
            item["dependency_status"],
            "BLOCKED_NO_CURRENT_CALIBRATION_HEAD",
        )
        self.assertFalse(item["ready_for_simulation"])
        self.assertIsNone(item["profile_id"])
        self.assertTrue(item["verification"]["ok"])

    def test_candidate_profile_is_not_fallback(self):
        candidate = self.create_profile(
            version="candidate",
            promote=False,
        )
        item = self.resolve(profile_id=candidate["profile_id"])
        self.assertEqual(
            item["dependency_status"],
            "BLOCKED_NO_CURRENT_CALIBRATION_HEAD",
        )
        self.assertFalse(item["ready_for_simulation"])
        self.assertFalse(
            item["metadata"]["candidate_profile_fallback_allowed"]
        )

    def test_stale_explicit_profile_is_blocked(self):
        first = self.create_profile(version="cal-1")
        second = self.create_profile(version="cal-2")
        item = self.resolve(profile_id=first["profile_id"])
        self.assertEqual(
            item["dependency_status"],
            "BLOCKED_NOT_CURRENT_PROMOTED_HEAD",
        )
        self.assertFalse(item["ready_for_simulation"])
        self.assertEqual(
            self.registry.current_profile(self.relation_id)["profile_id"],
            second["profile_id"],
        )

    def test_current_explicit_profile_is_allowed(self):
        current = self.create_profile()
        item = self.resolve(profile_id=current["profile_id"])
        self.assertTrue(item["ready_for_simulation"])
        self.assertEqual(item["profile_id"], current["profile_id"])

    def test_unknown_explicit_profile_is_blocked(self):
        self.create_profile()
        item = self.resolve(profile_id="missing-profile")
        self.assertEqual(
            item["dependency_status"],
            "BLOCKED_UNKNOWN_PROFILE",
        )
        self.assertFalse(item["ready_for_simulation"])

    def test_profile_horizon_ahead_of_current_evidence_is_blocked(self):
        self.create_profile(horizon=5)
        item = self.resolve()
        self.assertEqual(
            item["dependency_status"],
            "BLOCKED_INCOMPATIBLE_DEPENDENCIES",
        )
        self.assertIn(
            "evidence_horizon_sequence:ahead_of_current_evidence",
            item["incompatible_dependencies"],
        )
        self.assertIn(
            "evidence_horizon_sequence:fingerprint_horizon_mismatch",
            item["incompatible_dependencies"],
        )

    def test_missing_lattice_is_not_invented(self):
        profile = self.create_profile()
        payload = full_payload()
        payload.pop("s_lattice")
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calibration_profiles
                SET payload_json=? WHERE profile_id=?
                """,
                (json.dumps(payload), profile["profile_id"]),
            )
        item = self.resolve()
        self.assertEqual(
            item["dependency_status"],
            "BLOCKED_MISSING_DEPENDENCIES",
        )
        self.assertIn("s_lattice", item["missing_dependencies"])
        self.assertFalse(
            item["metadata"]["missing_dependency_invented"]
        )

    def test_incomplete_nt_axis_is_blocked(self):
        profile = self.create_profile()
        payload = full_payload()
        payload["nt_scenarios"] = payload["nt_scenarios"][:-1]
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calibration_profiles
                SET payload_json=? WHERE profile_id=?
                """,
                (json.dumps(payload), profile["profile_id"]),
            )
        item = self.resolve()
        self.assertEqual(
            item["dependency_status"],
            "BLOCKED_INCOMPATIBLE_DEPENDENCIES",
        )
        self.assertIn(
            "nt_scenarios:requires_exact_NT0_NT7_axis",
            item["incompatible_dependencies"],
        )

    def test_missing_directionality_evidence_keys_are_blocked(self):
        profile = self.create_profile()
        payload = full_payload()
        payload["directionality_evidence"].pop("evidence_status")
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calibration_profiles
                SET payload_json=? WHERE profile_id=?
                """,
                (json.dumps(payload), profile["profile_id"]),
            )
        item = self.resolve()
        self.assertEqual(
            item["dependency_status"],
            "BLOCKED_MISSING_DEPENDENCIES",
        )
        self.assertIn(
            "directionality_evidence.evidence_status",
            item["missing_dependencies"],
        )

    def test_empty_current_frontiers_are_blocked(self):
        profile = self.create_profile()
        payload = full_payload()
        payload["current_frontiers"] = {}
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calibration_profiles
                SET payload_json=? WHERE profile_id=?
                """,
                (json.dumps(payload), profile["profile_id"]),
            )
        item = self.resolve()
        self.assertIn(
            "current_frontiers:requires_nonempty_object",
            item["incompatible_dependencies"],
        )

    def test_empty_historical_frontiers_are_blocked(self):
        profile = self.create_profile()
        payload = full_payload()
        payload["historical_frontiers"] = {}
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calibration_profiles
                SET payload_json=? WHERE profile_id=?
                """,
                (json.dumps(payload), profile["profile_id"]),
            )
        item = self.resolve()
        self.assertIn(
            "historical_frontiers:requires_nonempty_object",
            item["incompatible_dependencies"],
        )

    def test_mechanics_key_mismatch_is_blocked(self):
        profile = self.create_profile()
        payload = full_payload()
        payload["mechanics_beta"].pop("self_generated_escalation")
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calibration_profiles
                SET payload_json=? WHERE profile_id=?
                """,
                (json.dumps(payload), profile["profile_id"]),
            )
        item = self.resolve()
        self.assertIn(
            "mechanics_beta:required_mechanics_mismatch",
            item["incompatible_dependencies"],
        )

    def test_primary_initiator_must_exist_in_initiator_head(self):
        profile = self.create_profile()
        payload = full_payload()
        payload["primary_initiator"] = "UNKNOWN"
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calibration_profiles
                SET payload_json=? WHERE profile_id=?
                """,
                (json.dumps(payload), profile["profile_id"]),
            )
        item = self.resolve()
        self.assertIn(
            "primary_initiator:not_in_initiator_alpha",
            item["incompatible_dependencies"],
        )

    def test_dependency_resolution_does_not_generate_seed(self):
        self.create_profile()
        item = self.resolve()
        self.assertFalse(item["seed_generated"])
        self.assertFalse(item["metadata"]["seed_generated_here"])

    def test_dependency_resolution_does_not_execute_monte_carlo(self):
        self.create_profile()
        item = self.resolve()
        self.assertFalse(item["monte_carlo_executed"])
        self.assertFalse(item["simulation_run_created"])
        self.assertFalse(item["metadata"]["monte_carlo_executed_here"])

    def test_cap201_and_cap202_remain_separate(self):
        self.create_profile()
        metadata = self.resolve()["metadata"]
        self.assertFalse(
            metadata["cap_201_seeded_monte_carlo_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_202_million_run_mode_implemented_here"]
        )

    def test_output_is_model_derived_not_source_evidence(self):
        self.create_profile()
        item = self.resolve()
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertFalse(
            item["authority"]["dependency_receipt_is_source_evidence"]
        )

    def test_resolver_does_not_mutate_relational_authorities(self):
        self.create_profile()
        authority = self.resolve()["authority"]
        self.assertFalse(authority["dependency_receipt_moves_formal_state"])
        self.assertFalse(
            authority["dependency_receipt_mutates_source_state"]
        )
        self.assertFalse(
            authority["dependency_receipt_mutates_live_state"]
        )
        self.assertFalse(
            authority["dependency_receipt_mutates_counterpart_state"]
        )
        self.assertFalse(
            authority["dependency_receipt_mutates_relationship_state"]
        )
        self.assertFalse(
            authority["dependency_receipt_mutates_relationship_wall"]
        )
        self.assertFalse(authority["dependency_receipt_mutates_gates"])
        self.assertFalse(authority["dependency_receipt_mutates_consent"])
        self.assertFalse(
            authority["dependency_receipt_mutates_calibration"]
        )
        self.assertFalse(authority["dependency_receipt_promotes_profile"])
        self.assertFalse(
            authority["dependency_receipt_executes_simulation"]
        )
        self.assertFalse(
            authority["dependency_receipt_executes_behavior"]
        )

    def test_equivalent_request_deduplicates(self):
        self.create_profile()
        first = self.resolve()
        second = self.resolve()
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])

    def test_same_request_changed_note_is_rejected(self):
        self.create_profile()
        self.resolve(note="first")
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.resolve(note="second")

    def test_same_request_changed_profile_is_rejected(self):
        first = self.create_profile(version="one")
        self.resolve(profile_id=first["profile_id"])
        second = self.create_profile(version="two")
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.resolve(profile_id=second["profile_id"])

    def test_historical_ready_receipt_survives_head_supersession(self):
        first = self.create_profile(version="one")
        item = self.resolve(profile_id=first["profile_id"])
        self.create_profile(version="two")
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertTrue(verification["ok"])

    def test_profile_dependency_payload_tamper_is_detected(self):
        profile = self.create_profile()
        item = self.resolve()
        payload = full_payload()
        payload["current_frontiers"] = {"R": "R1", "S": "S1"}
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calibration_profiles
                SET payload_json=? WHERE profile_id=?
                """,
                (json.dumps(payload), profile["profile_id"]),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "dependency_payload_changed",
            verification["errors"],
        )

    def test_latest_and_filter_by_dependency_status(self):
        self.resolve(request_id="blocked")
        self.create_profile()
        ready = self.resolve(request_id="ready")
        latest = self.engine.latest_receipt(
            self.relation_id,
            dependency_status="RESOLVED_CURRENT_COMPATIBLE_HEADS",
        )
        items = self.engine.list_receipts(
            self.relation_id,
            dependency_status="RESOLVED_CURRENT_COMPATIBLE_HEADS",
        )
        self.assertEqual(latest["receipt_id"], ready["receipt_id"])
        self.assertEqual(len(items), 1)

    def test_readback_detects_status_tamper(self):
        self.create_profile()
        item = self.resolve()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_dependency_receipts
                SET dependency_status='BYPASS'
                WHERE receipt_id=?
                """,
                (item["receipt_id"],),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "dependency_status_mismatch",
            verification["errors"],
        )

    def test_readback_detects_ready_flag_tamper(self):
        self.create_profile()
        item = self.resolve()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_dependency_receipts
                SET ready_for_simulation=0
                WHERE receipt_id=?
                """,
                (item["receipt_id"],),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "ready_for_simulation_mismatch",
            verification["errors"],
        )

    def test_readback_detects_manifest_hash_tamper(self):
        self.create_profile()
        item = self.resolve()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_dependency_receipts
                SET source_manifest_sha256='tampered'
                WHERE receipt_id=?
                """,
                (item["receipt_id"],),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_registry_simulation_uses_cap200_receipt(self):
        self.create_profile()
        result = self.registry.run_simulation(
            self.relation_id,
            simulation_count=100,
            test_mode=True,
            dependency_request_id="integrated-run",
        )
        receipt = result["dependency_resolution"]
        self.assertEqual(receipt["request_id"], "integrated-run")
        self.assertTrue(receipt["ready_for_simulation"])
        self.assertEqual(
            receipt["dependency_status"],
            "RESOLVED_CURRENT_COMPATIBLE_HEADS",
        )

    def test_registry_rejects_stale_explicit_profile_before_run(self):
        first = self.create_profile(version="first")
        self.create_profile(version="second")
        with self.assertRaisesRegex(
            ValueError,
            "BLOCKED_NOT_CURRENT_PROMOTED_HEAD",
        ):
            self.registry.run_simulation(
                self.relation_id,
                profile_id=first["profile_id"],
                simulation_count=100,
                test_mode=True,
                dependency_request_id="stale-run",
            )
        self.assertEqual(
            self.registry.simulation_runs(self.relation_id),
            [],
        )

    def test_registry_blocks_missing_dependency_before_run(self):
        profile = self.create_profile()
        payload = full_payload()
        payload.pop("r_lattice")
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE relational_calibration_profiles
                SET payload_json=? WHERE profile_id=?
                """,
                (json.dumps(payload), profile["profile_id"]),
            )
        with self.assertRaisesRegex(
            ValueError,
            "BLOCKED_MISSING_DEPENDENCIES",
        ):
            self.registry.run_simulation(
                self.relation_id,
                simulation_count=100,
                test_mode=True,
                dependency_request_id="missing-run",
            )
        self.assertEqual(
            self.registry.simulation_runs(self.relation_id),
            [],
        )

    def test_resolver_alone_never_creates_simulation_run(self):
        self.create_profile()
        self.resolve()
        self.assertEqual(
            self.registry.simulation_runs(self.relation_id),
            [],
        )

    def test_relation_id_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.resolve(relation_id="")

    def test_request_id_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.resolve(request_id="")

    def test_unknown_relation_is_rejected(self):
        with self.assertRaises(KeyError):
            self.resolve(relation_id="missing-relation")

    def test_no_automatic_feature_registry_entry_is_required(self):
        self.create_profile()
        self.assertFalse(
            self.resolve()["metadata"][
                "automatic_feature_registry_entry_required"
            ]
        )


if __name__ == "__main__":
    unittest.main()
