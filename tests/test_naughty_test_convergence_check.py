import copy
import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_naughty_test_convergence_check import (
    ERROR,
    HISTOGRAM_BINS,
    METHOD,
    OUTPUT_SOURCE_TIER,
    QUANTILES,
    SCHEMA,
    NaughtyTestConvergenceCheckEngine,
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
        "historical_frontiers": {"R": 4, "S": 5},
        "current_frontiers": {"R": 6, "S": 7},
        "gate_snapshot": {"consent": "unknown"},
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
        result = run_full_simulation(
            evidence_fingerprint="cap207-fixture",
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
        self.item = {
            "run_id": "nt-mc-cap207-fixture",
            "relation_id": relation_id,
            "request_id": "mc-cap207-fixture",
            "dependency_receipt_id": "dep-cap207-fixture",
            "profile_id": "profile-cap207-fixture",
            "state_fingerprint_sha256": "a" * 64,
            "simulation_count": simulation_count,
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


class NaughtyTestConvergenceCheckEngineTests(unittest.TestCase):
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
        self.engine = NaughtyTestConvergenceCheckEngine(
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
            "request_id": "convergence-1",
            "cap201_run_id": "nt-mc-cap207-fixture",
            "note": "Representative C08 convergence diagnostic.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.run(**values)

    def test_receipt_identifies_cap207_and_c08(self):
        item = self.execute()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertEqual(item["metadata"]["source_capability"], "CAP-207")
        self.assertEqual(item["metadata"]["audit_unit"], "LT-AUDIT-MIG-207")
        self.assertEqual(item["metadata"]["source_evidence"], ["C08"])
        self.assertTrue(item["verification"]["ok"])

    def test_method_and_histogram_contract_are_exact(self):
        item = self.execute()
        diagnostic = item["convergence_diagnostic"]
        self.assertEqual(diagnostic["method"], METHOD)
        self.assertEqual(diagnostic["histogram_bins"], HISTOGRAM_BINS)

    def test_checkpoint_rule_matches_generic_simulator(self):
        item = self.execute()
        self.assertEqual(
            item["convergence_diagnostic"]["checkpoint_draws"],
            100,
        )

    def test_short_run_checkpoint_falls_back_to_full_run_count(self):
        self.seeded = FakeSeededMonteCarlo(
            self.relation_id,
            simulation_count=50,
        )
        self.engine.seeded_monte_carlo = self.seeded
        self.engine._load_cap201_run = lambda run_id: copy.deepcopy(
            self.seeded.item
        )
        item = self.execute()
        self.assertEqual(
            item["convergence_diagnostic"]["checkpoint_draws"],
            50,
        )

    def test_convergence_has_exactly_sixty_detail_rows(self):
        item = self.execute()
        self.assertEqual(
            len(item["convergence_diagnostic"]["details"]),
            60,
        )

    def test_detail_axis_is_S_then_R_across_three_quantiles(self):
        item = self.execute()
        rows = item["convergence_diagnostic"]["details"]
        expected = [
            (domain, f"{domain}{level}", quantile)
            for domain in ("S", "R")
            for quantile in QUANTILES
            for level in range(1, 11)
        ]
        actual = [
            (row["domain"], row["level"], row["quantile"])
            for row in rows
        ]
        self.assertEqual(actual, expected)

    def test_each_detail_difference_is_absolute_checkpoint_full_delta(self):
        item = self.execute()
        for row in item["convergence_diagnostic"]["details"]:
            self.assertAlmostEqual(
                row["abs_difference"],
                abs(row["checkpoint"] - row["full"]),
                places=12,
            )

    def test_maximum_difference_is_recomputed_from_details(self):
        item = self.execute()
        diagnostic = item["convergence_diagnostic"]
        expected = max(
            row["abs_difference"]
            for row in diagnostic["details"]
        )
        self.assertAlmostEqual(
            diagnostic[
                "max_absolute_threshold_quantile_difference"
            ],
            expected,
            places=12,
        )

    def test_detail_values_stay_inside_frozen_prior_ranges(self):
        item = self.execute()
        frozen = item["convergence_input"]
        prior_map = {}
        for domain, key in (("S", "s_lattice"), ("R", "r_lattice")):
            for prior in frozen[key]:
                prior_map[(domain, prior["level"])] = prior
        for row in item["convergence_diagnostic"]["details"]:
            prior = prior_map[(row["domain"], row["level"])]
            self.assertGreaterEqual(row["checkpoint"], prior["low"])
            self.assertLessEqual(row["checkpoint"], prior["high"])
            self.assertGreaterEqual(row["full"], prior["low"])
            self.assertLessEqual(row["full"], prior["high"])

    def test_numeric_acceptance_threshold_is_not_invented(self):
        item = self.execute()
        self.assertIsNone(
            item["convergence_input"]["numeric_acceptance_threshold"]
        )
        self.assertEqual(
            item["numeric_threshold_policy"],
            "UNSPECIFIED_BY_SOURCE",
        )
        self.assertEqual(
            item["pass_fail_without_source_threshold"],
            "NOT_APPLICABLE",
        )
        self.assertFalse(
            item["metadata"][
                "numeric_acceptance_threshold_defined_by_source"
            ]
        )

    def test_rejects_wrong_method(self):
        self.seeded.item["result"]["convergence"]["method"] = "wrong"
        with self.assertRaisesRegex(ValueError, "convergence_method_mismatch"):
            self.execute()

    def test_rejects_wrong_checkpoint_draw_count(self):
        self.seeded.item["result"]["convergence"]["checkpoint_draws"] = 99
        with self.assertRaisesRegex(ValueError, "checkpoint_draw_count_mismatch"):
            self.execute()

    def test_rejects_wrong_histogram_bin_count(self):
        self.seeded.item["result"]["convergence"]["histogram_bins"] = 1000
        with self.assertRaisesRegex(ValueError, "histogram_bins_mismatch"):
            self.execute()

    def test_rejects_missing_detail_row(self):
        self.seeded.item["result"]["convergence"]["details"].pop()
        with self.assertRaisesRegex(ValueError, "exactly_60_rows"):
            self.execute()

    def test_rejects_detail_axis_reordering(self):
        rows = self.seeded.item["result"]["convergence"]["details"]
        rows[0], rows[1] = rows[1], rows[0]
        with self.assertRaisesRegex(ValueError, "axis_or_order_mismatch"):
            self.execute()

    def test_rejects_detail_difference_tamper(self):
        self.seeded.item["result"]["convergence"]["details"][0][
            "abs_difference"
        ] += 0.1
        with self.assertRaisesRegex(ValueError, "abs_difference_mismatch"):
            self.execute()

    def test_rejects_maximum_difference_tamper(self):
        self.seeded.item["result"]["convergence"][
            "max_absolute_threshold_quantile_difference"
        ] += 0.1
        with self.assertRaisesRegex(ValueError, "max_difference_mismatch"):
            self.execute()

    def test_same_request_is_idempotent(self):
        first = self.execute()
        second = self.execute()
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])

    def test_same_request_rejects_changed_note(self):
        self.execute()
        with self.assertRaisesRegex(ValueError, "different convergence receipt"):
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

    def test_persisted_diagnostic_tamper_fails_verification(self):
        item = self.execute()
        altered = copy.deepcopy(item["convergence_diagnostic"])
        altered["checkpoint_draws"] = 99
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_convergence_receipts
                SET convergence_diagnostic_json=?
                WHERE receipt_id=?
                """,
                (json.dumps(altered, sort_keys=True), item["receipt_id"]),
            )
        check = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn(
            "convergence_diagnostic_sha256_mismatch",
            check["errors"],
        )

    def test_persisted_manifest_threshold_tamper_fails_verification(self):
        item = self.execute()
        manifest = copy.deepcopy(item["source_manifest"])
        manifest["numeric_acceptance_threshold"] = 0.01
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_convergence_receipts
                SET source_manifest_json=?
                WHERE receipt_id=?
                """,
                (json.dumps(manifest, sort_keys=True), item["receipt_id"]),
            )
        check = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(check["ok"])
        self.assertIn(
            "manifest_invented_numeric_acceptance_threshold",
            check["errors"],
        )
        self.assertIn("source_manifest_sha256_mismatch", check["errors"])

    def test_authority_firewall_is_explicit(self):
        item = self.execute()
        authority = item["authority"]
        self.assertFalse(authority["diagnostic_is_source_evidence"])
        self.assertFalse(authority["diagnostic_mutates_live_state"])
        self.assertFalse(authority["diagnostic_mutates_relationship_state"])
        self.assertFalse(authority["diagnostic_mutates_consent"])
        self.assertFalse(authority["diagnostic_executes_behavior"])

    def test_transaction_217_remains_out_of_scope(self):
        item = self.execute()
        self.assertFalse(item["zero_mutation_receipt_in_scope"])
        self.assertFalse(
            item["metadata"]["cap_208_zero_mutation_receipt_claimed_here"]
        )


if __name__ == "__main__":
    unittest.main()
