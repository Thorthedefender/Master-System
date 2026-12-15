import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_naughty_test_zero_mutation_receipt import (
    ERROR,
    MUTATION_ASSERTION_KEYS,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    STATUS,
    NaughtyTestZeroMutationReceiptEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_simulator import run_full_simulation


def lattice(prefix):
    rows = []
    for index in range(1, 11):
        central = index / 11
        rows.append(
            {
                "level": f"{prefix}{index}",
                "low": max(0.0, central - 0.03),
                "central": central,
                "high": min(1.0, central + 0.03),
                "evidence_status": "TEST_FIXTURE",
                "confidence": "TEST",
            }
        )
    return rows


def dependencies():
    mechanics = {
        "observable_response": [5.0, 2.0],
        "same_domain_reciprocity": [4.0, 3.0],
        "voluntary_sustain": [6.0, 2.0],
        "independent_reinitiation": [3.0, 4.0],
        "self_generated_escalation": [2.0, 5.0],
    }
    return {
        "s_lattice": lattice("S"),
        "r_lattice": lattice("R"),
        "s_output_triangular": [0.10, 0.55, 0.92],
        "r_output_triangular": [0.08, 0.48, 0.90],
        "initiator_alpha": {
            "THOR_INIT": 4.0,
            "ELS_INIT": 3.0,
        },
        "driver_alpha": {
            "THOR_CONTROL": 2.0,
            "ELS_CONTROL": 5.0,
        },
        "primary_initiator": "ELS_INIT",
        "mechanics_beta": mechanics,
        "historical_frontiers": {
            "r": {"level": "R4", "source": "fixture-history"},
            "s": {"level": "S5", "source": "fixture-history"},
        },
        "current_frontiers": {
            "r": {"level": "R6", "source": "fixture-current"},
            "s": {"level": "S7", "source": "fixture-current"},
        },
        "gate_snapshot": {
            "consent": {"state": "unknown"},
            "relationship_wall": {"state": "closed"},
        },
        "directionality_evidence": {
            "raw_current_episode_counts": {
                "THOR_INIT": 12,
                "ELS_INIT": 10,
            },
            "smoothing_prior": "dirichlet_fixture",
            "historical_transfer_weight": 0.25,
            "evidence_status": "TEST_FIXTURE",
            "mechanics_evidence_status": {
                key: "TEST_FIXTURE" for key in mechanics
            },
        },
        "nt_scenarios": [],
    }


class FakeSeededMonteCarlo:
    def __init__(self, relation_id, simulation_count=200):
        self.verify_ok = True
        deps = dependencies()
        seed_material = "cap208-fixture-frozen-seed-material"
        result = run_full_simulation(
            evidence_fingerprint=seed_material,
            s_lattice=deps["s_lattice"],
            r_lattice=deps["r_lattice"],
            s_output_triangular=deps["s_output_triangular"],
            r_output_triangular=deps["r_output_triangular"],
            initiator_alpha=deps["initiator_alpha"],
            driver_alpha=deps["driver_alpha"],
            primary_initiator=deps["primary_initiator"],
            mechanics_beta=deps["mechanics_beta"],
            historical_frontiers=deps["historical_frontiers"],
            current_frontiers=deps["current_frontiers"],
            gate_state=deps["gate_snapshot"],
            directionality_evidence=deps["directionality_evidence"],
            nt_scenarios=deps["nt_scenarios"],
            simulation_count=simulation_count,
            test_mode=True,
        )
        state_fingerprint = "a" * 64
        self.item = {
            "run_id": "nt-mc-cap208-fixture",
            "relation_id": relation_id,
            "request_id": "mc-cap208-fixture",
            "dependency_receipt_id": "dep-cap208-fixture",
            "profile_id": "profile-cap208-fixture",
            "state_fingerprint_sha256": state_fingerprint,
            "simulation_count": simulation_count,
            "test_mode": True,
            "run_fingerprint": "b" * 64,
            "source_manifest": {
                "state_basis": {
                    "profile_id": "profile-cap208-fixture",
                    "profile_version": "fixture-v1",
                    "semantic_schema": "fixture-schema-v1",
                    "evidence_horizon_sequence": 42,
                    "evidence_fingerprint": "e" * 64,
                    "dependencies": deps,
                },
                "state_fingerprint_sha256": state_fingerprint,
                "seed_material_sha256": hashlib.sha256(
                    seed_material.encode("utf-8")
                ).hexdigest(),
            },
            "result": result,
        }

    def verify_run(self, run_id):
        return {
            "ok": self.verify_ok,
            "schema": "MSC-NAUGHTY-TEST-SEEDED-MONTE-CARLO-1.0",
            "run_id": run_id,
            "errors": [] if self.verify_ok else ["fixture_failure"],
        }

    def list_runs(self, relation_id, *, dependency_receipt_id=None, limit=200):
        return [copy.deepcopy(self.item)]


class NaughtyTestZeroMutationReceiptEngineTests(unittest.TestCase):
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
        self.seeded = FakeSeededMonteCarlo(self.relation_id)
        self.engine = NaughtyTestZeroMutationReceiptEngine(
            self.store,
            seeded_monte_carlo=self.seeded,
        )
        self.engine._load_cap201_run = lambda run_id: copy.deepcopy(
            self.seeded.item
        )

    def tearDown(self):
        self.temp.cleanup()

    def execute(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "request_id": "zero-mutation-1",
            "cap201_run_id": "nt-mc-cap208-fixture",
            "note": "Representative C08 sandbox zero-mutation receipt.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.run(**values)

    def test_receipt_identifies_cap208_and_c08(self):
        item = self.execute()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertEqual(item["metadata"]["source_capability"], "CAP-208")
        self.assertEqual(item["metadata"]["audit_unit"], "LT-AUDIT-MIG-208")
        self.assertEqual(item["metadata"]["source_evidence"], ["C08"])
        self.assertEqual(item["zero_mutation_status"], STATUS)
        self.assertTrue(item["zero_mutation_verified"])
        self.assertTrue(item["verification"]["ok"])

    def test_all_five_mutation_assertions_are_false(self):
        item = self.execute()
        self.assertEqual(
            set(item["mutation_assertions"]),
            set(MUTATION_ASSERTION_KEYS),
        )
        for key in MUTATION_ASSERTION_KEYS:
            self.assertIs(item["mutation_assertions"][key], False)

    def test_frozen_gate_state_is_echoed_exactly(self):
        item = self.execute()
        self.assertEqual(
            item["output_authority_echo"]["gate_state"],
            item["frozen_authority_snapshot"]["gate_state"],
        )

    def test_frozen_historical_frontiers_are_echoed_exactly(self):
        item = self.execute()
        self.assertEqual(
            item["output_authority_echo"]["historical_frontiers"],
            item["frozen_authority_snapshot"]["historical_frontiers"],
        )

    def test_frozen_current_frontiers_are_echoed_exactly(self):
        item = self.execute()
        self.assertEqual(
            item["output_authority_echo"]["current_frontiers"],
            item["frozen_authority_snapshot"]["current_frontiers"],
        )

    def test_seed_material_echo_binds_result_to_cap201(self):
        item = self.execute()
        self.assertEqual(
            item["output_authority_echo"]["seed_material_sha256"],
            self.seeded.item["source_manifest"]["seed_material_sha256"],
        )

    def test_proof_scope_is_explicit_and_bounded(self):
        item = self.execute()
        self.assertEqual(
            item["proof_scope"],
            "SIMULATOR_VISIBLE_FROZEN_AUTHORITY_STATE",
        )
        self.assertFalse(
            item["metadata"][
                "unrelated_external_writes_after_frozen_horizon_claimed"
            ]
        )
        self.assertFalse(
            item["source_manifest"]["execution_contract"][
                "unrelated_external_writes_after_horizon_claimed"
            ]
        )

    def test_rejects_source_evidence_mutation_true(self):
        self.seeded.item["result"]["assertions"][
            "source_evidence_mutated"
        ] = True
        with self.assertRaisesRegex(
            ValueError,
            "source_evidence_mutated_must_be_false",
        ):
            self.execute()

    def test_rejects_gate_state_mutation_true(self):
        self.seeded.item["result"]["assertions"][
            "gate_state_mutated"
        ] = True
        with self.assertRaisesRegex(
            ValueError,
            "gate_state_mutated_must_be_false",
        ):
            self.execute()

    def test_rejects_formal_wall_mutation_true(self):
        self.seeded.item["result"]["assertions"][
            "formal_wall_mutated"
        ] = True
        with self.assertRaisesRegex(
            ValueError,
            "formal_wall_mutated_must_be_false",
        ):
            self.execute()

    def test_rejects_historical_frontier_mutation_true(self):
        self.seeded.item["result"]["assertions"][
            "historical_frontier_mutated"
        ] = True
        with self.assertRaisesRegex(
            ValueError,
            "historical_frontier_mutated_must_be_false",
        ):
            self.execute()

    def test_rejects_current_frontier_mutation_true(self):
        self.seeded.item["result"]["assertions"][
            "current_frontier_mutated"
        ] = True
        with self.assertRaisesRegex(
            ValueError,
            "current_frontier_mutated_must_be_false",
        ):
            self.execute()

    def test_rejects_missing_mutation_assertion(self):
        del self.seeded.item["result"]["assertions"][
            "formal_wall_mutated"
        ]
        with self.assertRaisesRegex(
            ValueError,
            "formal_wall_mutated_assertion_missing",
        ):
            self.execute()

    def test_rejects_gate_state_echo_drift(self):
        self.seeded.item["result"]["gate_state"] = {
            "consent": {"state": "open"}
        }
        with self.assertRaisesRegex(
            ValueError,
            "gate_state_echo_mismatch",
        ):
            self.execute()

    def test_rejects_historical_frontier_echo_drift(self):
        self.seeded.item["result"]["rung_achievement"][
            "historical_frontiers"
        ] = {"changed": True}
        with self.assertRaisesRegex(
            ValueError,
            "historical_frontier_echo_mismatch",
        ):
            self.execute()

    def test_rejects_current_frontier_echo_drift(self):
        self.seeded.item["result"]["rung_achievement"][
            "current_frontiers"
        ] = {"changed": True}
        with self.assertRaisesRegex(
            ValueError,
            "current_frontier_echo_mismatch",
        ):
            self.execute()

    def test_rejects_seed_material_echo_drift(self):
        self.seeded.item["result"][
            "evidence_fingerprint_sha256"
        ] = "0" * 64
        with self.assertRaisesRegex(
            ValueError,
            "seed_material_echo_mismatch",
        ):
            self.execute()

    def test_requires_gate_evidence_to_override_model(self):
        self.seeded.item["result"]["assertions"][
            "gate_evidence_overrides_model"
        ] = False
        with self.assertRaisesRegex(
            ValueError,
            "gate_evidence_override_assertion_missing",
        ):
            self.execute()

    def test_requires_consent_frontier_independence(self):
        self.seeded.item["result"]["assertions"][
            "consent_frontier_independent"
        ] = False
        with self.assertRaisesRegex(
            ValueError,
            "consent_frontier_independent_assertion_missing",
        ):
            self.execute()

    def test_requires_action_and_consent_frontier_separation(self):
        self.seeded.item["result"]["assertions"][
            "action_frontier_equals_consent_frontier"
        ] = True
        with self.assertRaisesRegex(
            ValueError,
            "action_consent_frontier_separation_assertion_invalid",
        ):
            self.execute()

    def test_same_request_is_idempotent(self):
        first = self.execute()
        second = self.execute()
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])

    def test_same_request_rejects_changed_note(self):
        self.execute()
        with self.assertRaisesRegex(
            ValueError,
            "different zero-mutation receipt",
        ):
            self.execute(note="changed")

    def test_cap201_verification_failure_blocks_receipt(self):
        self.seeded.verify_ok = False
        with self.assertRaisesRegex(
            ValueError,
            "CAP-201 run failed verification",
        ):
            self.execute()

    def test_relation_mismatch_blocks_receipt(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="other",
        )
        with self.assertRaisesRegex(
            ValueError,
            "belongs to another relation",
        ):
            self.execute(relation_id=other["relation_id"])

    def test_list_receipts_filters_by_cap201_run(self):
        item = self.execute()
        rows = self.engine.list_receipts(
            self.relation_id,
            cap201_run_id=item["cap201_run_id"],
        )
        self.assertEqual(
            [row["receipt_id"] for row in rows],
            [item["receipt_id"]],
        )
        self.assertEqual(
            self.engine.list_receipts(
                self.relation_id,
                cap201_run_id="missing-run",
            ),
            [],
        )

    def test_persisted_assertion_tamper_fails_verification(self):
        item = self.execute()
        altered = copy.deepcopy(item["mutation_assertions"])
        altered["gate_state_mutated"] = True
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_zero_mutation_receipts
                SET mutation_assertions_json=?
                WHERE receipt_id=?
                """,
                (json.dumps(altered, sort_keys=True), item["receipt_id"]),
            )
        check = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn(
            "mutation_assertions_sha256_mismatch",
            check["errors"],
        )
        self.assertIn(
            "gate_state_mutated_persisted_assertion_invalid",
            check["errors"],
        )

    def test_persisted_manifest_external_scope_overclaim_fails(self):
        item = self.execute()
        manifest = copy.deepcopy(item["source_manifest"])
        manifest["execution_contract"][
            "unrelated_external_writes_after_horizon_claimed"
        ] = True
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_zero_mutation_receipts
                SET source_manifest_json=?
                WHERE receipt_id=?
                """,
                (json.dumps(manifest, sort_keys=True), item["receipt_id"]),
            )
        check = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn("external_write_scope_overclaimed", check["errors"])
        self.assertIn("source_manifest_sha256_mismatch", check["errors"])

    def test_authority_firewall_is_explicit(self):
        item = self.execute()
        authority = item["authority"]
        self.assertFalse(authority["receipt_is_source_evidence"])
        self.assertFalse(authority["receipt_mutates_live_state"])
        self.assertFalse(authority["receipt_mutates_relationship_state"])
        self.assertFalse(authority["receipt_mutates_gates"])
        self.assertFalse(authority["receipt_mutates_consent"])
        self.assertFalse(authority["receipt_executes_behavior"])
        self.assertFalse(
            authority["simulation_output_can_advance_frontiers"]
        )

    def test_transaction_218_remains_out_of_scope(self):
        item = self.execute()
        self.assertFalse(
            item["metadata"]["cap_209_hydraulic_pressure_claimed_here"]
        )


if __name__ == "__main__":
    unittest.main()
