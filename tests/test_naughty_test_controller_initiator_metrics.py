import copy
import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_naughty_test_controller_initiator_metrics import (
    CROSS_TAB_LABEL,
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    NaughtyTestControllerInitiatorMetricsEngine,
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
            "OTHER_INIT": 1.0,
        },
        "driver_alpha": {
            "THOR_CONTROL": 2.0,
            "ELS_CONTROL": 5.0,
            "SHARED_CONTROL": 2.0,
        },
        "primary_initiator": "ELS_INIT",
        "mechanics_beta": mechanics,
        "historical_frontiers": {"R": 4, "S": 5},
        "current_frontiers": {"R": 6, "S": 7},
        "gate_snapshot": {"consent": "unknown"},
        "directionality_evidence": {
            "raw_current_episode_counts": {
                "THOR_INIT": 12,
                "ELS_INIT": 10,
                "OTHER_INIT": 3,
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
    def __init__(self, relation_id):
        self.verify_ok = True
        deps = dependencies()
        result = run_full_simulation(
            evidence_fingerprint="cap206-fixture",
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
            simulation_count=100,
            test_mode=True,
        )
        self.item = {
            "run_id": "nt-mc-cap206-fixture",
            "relation_id": relation_id,
            "request_id": "mc-cap206-fixture",
            "dependency_receipt_id": "dep-cap206-fixture",
            "profile_id": "profile-cap206-fixture",
            "state_fingerprint_sha256": "a" * 64,
            "simulation_count": 100,
            "test_mode": True,
            "run_fingerprint": "b" * 64,
            "source_manifest": {
                "state_basis": {
                    "dependencies": deps,
                }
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


class NaughtyTestControllerInitiatorMetricsEngineTests(unittest.TestCase):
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
        self.engine = NaughtyTestControllerInitiatorMetricsEngine(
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
            "request_id": "directionality-1",
            "cap201_run_id": "nt-mc-cap206-fixture",
            "note": "Representative C08/C07 controller initiator metrics.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.run(**values)

    def test_receipt_identifies_cap206_and_source_evidence(self):
        item = self.execute()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertEqual(item["metadata"]["source_capability"], "CAP-206")
        self.assertEqual(item["metadata"]["audit_unit"], "LT-AUDIT-MIG-206")
        self.assertEqual(item["metadata"]["source_evidence"], ["C08", "C07"])
        self.assertTrue(item["verification"]["ok"])

    def test_initiator_counts_partition_every_draw(self):
        item = self.execute()
        rows = item["initiator_metrics"]
        self.assertEqual(
            sum(row["count"] for row in rows.values()),
            item["simulation_count"],
        )
        self.assertAlmostEqual(
            sum(row["model_frequency"] for row in rows.values()),
            1.0,
            places=12,
        )

    def test_controller_metrics_preserve_driver_source_alias(self):
        item = self.execute()
        self.assertEqual(item["controller_source_alias"], "driver")
        self.assertEqual(
            item["directionality_input"]["controller_source_field"],
            "driver_alpha",
        )
        self.assertEqual(
            sum(row["count"] for row in item["controller_metrics"].values()),
            item["simulation_count"],
        )

    def test_primary_mechanics_draws_match_primary_initiator_count(self):
        item = self.execute()
        primary = item["directionality_input"]["primary_initiator"]
        expected = item["initiator_metrics"][primary]["count"]
        self.assertEqual(
            item["primary_initiator_mechanics"]["draws"],
            expected,
        )

    def test_primary_mechanics_frequency_is_conditional_on_primary_draws(self):
        item = self.execute()
        mechanics = item["primary_initiator_mechanics"]
        draws = mechanics["draws"]
        for row in mechanics["metrics"].values():
            expected = row["count"] / draws if draws else 0.0
            self.assertAlmostEqual(
                row["conditional_model_frequency"],
                expected,
                places=12,
            )

    def test_cross_tab_uses_recovered_global_directionality_label(self):
        item = self.execute()
        self.assertEqual(
            item["initiator_cross_tab"]["label"],
            CROSS_TAB_LABEL,
        )

    def test_each_cross_tab_actor_partitions_its_initiator_draws(self):
        item = self.execute()
        for domain in ("s", "r"):
            for actor, rows in item["initiator_cross_tab"][domain].items():
                self.assertEqual(
                    sum(row["exact_highest_count"] for row in rows),
                    item["initiator_metrics"][actor]["count"],
                )

    def test_cross_tab_actor_counts_reconcile_to_global_distributions(self):
        source = self.seeded.item["result"]["rung_achievement"]
        item = self.execute()
        for domain in ("s", "r"):
            aggregated = [0] * 11
            for rows in item["initiator_cross_tab"][domain].values():
                for index, row in enumerate(rows):
                    aggregated[index] += row["exact_highest_count"]
            self.assertEqual(
                aggregated,
                [
                    row["exact_highest_count"]
                    for row in source[domain]
                ],
            )

    def test_rejects_initiator_count_partition_tamper(self):
        self.seeded.item["result"]["directionality"]["initiator"][
            "THOR_INIT"
        ]["count"] += 1
        with self.assertRaisesRegex(ValueError, "initiator_counts_do_not_partition"):
            self.execute()

    def test_rejects_controller_posterior_tamper(self):
        self.seeded.item["result"]["directionality"]["driver"][
            "ELS_CONTROL"
        ]["posterior_mean"] = 0.99
        with self.assertRaisesRegex(ValueError, "controller_ELS_CONTROL_posterior_mean"):
            self.execute()

    def test_rejects_directionality_evidence_basis_drift(self):
        self.seeded.item["result"]["directionality"]["evidence_basis"][
            "historical_transfer_weight"
        ] = 0.9
        with self.assertRaisesRegex(ValueError, "evidence_basis_mismatch"):
            self.execute()

    def test_rejects_cross_tab_label_drift(self):
        self.seeded.item["result"]["rung_achievement"]["initiator_cross_tab"][
            "label"
        ] = "RUNG-CONDITIONED"
        with self.assertRaisesRegex(ValueError, "cross_tab_label_mismatch"):
            self.execute()

    def test_rejects_cross_tab_actor_key_drift(self):
        del self.seeded.item["result"]["rung_achievement"][
            "initiator_cross_tab"
        ]["s"]["OTHER_INIT"]
        with self.assertRaisesRegex(ValueError, "actor_keys_mismatch"):
            self.execute()

    def test_rejects_cross_tab_global_distribution_mismatch(self):
        row = self.seeded.item["result"]["rung_achievement"][
            "initiator_cross_tab"
        ]["r"]["THOR_INIT"][0]
        row["exact_highest_count"] += 1
        row["reached_at_least_count"] += 1
        row["exact_highest_frequency"] += 0.01
        row["reached_at_least_frequency"] += 0.01
        with self.assertRaisesRegex(ValueError, "global_distribution"):
            self.execute()

    def test_rejects_primary_mechanics_draw_count_drift(self):
        self.seeded.item["result"]["primary_initiator_mechanics"][
            "draws"
        ] += 1
        with self.assertRaisesRegex(ValueError, "draws_not_primary"):
            self.execute()

    def test_rejects_primary_mechanics_evidence_status_drift(self):
        key = "observable_response"
        self.seeded.item["result"]["primary_initiator_mechanics"][
            "metrics"
        ][key]["evidence_status"] = "WRONG"
        with self.assertRaisesRegex(ValueError, "evidence_status_mismatch"):
            self.execute()

    def test_same_request_is_idempotent(self):
        first = self.execute()
        second = self.execute()
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])

    def test_same_request_rejects_changed_note(self):
        self.execute()
        with self.assertRaisesRegex(ValueError, "different controller/initiator"):
            self.execute(note="changed")

    def test_cap201_verification_failure_blocks_receipt(self):
        self.seeded.verify_ok = False
        with self.assertRaisesRegex(ValueError, "CAP-201 run failed verification"):
            self.execute()

    def test_relation_mismatch_blocks_receipt(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="other",
        )
        with self.assertRaisesRegex(ValueError, "belongs to another relation"):
            self.execute(relation_id=other["relation_id"])

    def test_list_receipts_filters_by_cap201_run(self):
        item = self.execute()
        rows = self.engine.list_receipts(
            self.relation_id,
            cap201_run_id=item["cap201_run_id"],
        )
        self.assertEqual([row["receipt_id"] for row in rows], [item["receipt_id"]])
        self.assertEqual(
            self.engine.list_receipts(
                self.relation_id,
                cap201_run_id="missing-run",
            ),
            [],
        )

    def test_persisted_controller_metrics_tamper_fails_verification(self):
        item = self.execute()
        altered = copy.deepcopy(item["controller_metrics"])
        actor = next(iter(altered))
        altered[actor]["count"] += 1
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_controller_initiator_metrics_receipts
                SET controller_metrics_json=?
                WHERE receipt_id=?
                """,
                (json.dumps(altered, sort_keys=True), item["receipt_id"]),
            )
        check = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn(
            "controller_metrics_sha256_mismatch",
            check["errors"],
        )

    def test_persisted_manifest_tamper_fails_verification(self):
        item = self.execute()
        manifest = copy.deepcopy(item["source_manifest"])
        manifest["simulation_count"] = 99
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_controller_initiator_metrics_receipts
                SET source_manifest_json=?
                WHERE receipt_id=?
                """,
                (json.dumps(manifest, sort_keys=True), item["receipt_id"]),
            )
        check = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn("simulation_count_mismatch", check["errors"])
        self.assertIn("source_manifest_sha256_mismatch", check["errors"])

    def test_authority_firewall_is_explicit(self):
        item = self.execute()
        authority = item["authority"]
        self.assertFalse(authority["metrics_are_source_evidence"])
        self.assertFalse(authority["metrics_mutate_live_state"])
        self.assertFalse(authority["metrics_mutate_relationship_state"])
        self.assertFalse(authority["metrics_mutate_consent"])
        self.assertFalse(authority["metrics_execute_behavior"])
        self.assertFalse(authority["model_frequency_is_behavior_probability"])
        self.assertFalse(authority["model_frequency_is_consent_probability"])

    def test_transaction_216_and_217_remain_out_of_scope(self):
        item = self.execute()
        self.assertFalse(item["convergence_in_scope"])
        self.assertFalse(item["zero_mutation_receipt_in_scope"])
        self.assertFalse(
            item["metadata"]["cap_207_convergence_claimed_here"]
        )
        self.assertFalse(
            item["metadata"]["cap_208_zero_mutation_receipt_claimed_here"]
        )


if __name__ == "__main__":
    unittest.main()
