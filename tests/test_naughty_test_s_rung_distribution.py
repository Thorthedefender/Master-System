import copy
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_naughty_test_s_rung_distribution import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    S_LEVELS,
    SCHEMA,
    NaughtyTestSRungDistributionEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


def s_lattice():
    rows = []
    for index in range(1, 11):
        central = index / 11
        rows.append(
            {
                "level": f"S{index}",
                "low": max(0.0, central - 0.035),
                "central": central,
                "high": min(1.0, central + 0.035),
                "evidence_status": "TEST_FIXTURE",
                "confidence": "TEST",
            }
        )
    return rows


def distribution(total=100):
    if total != 100:
        exact = [0] * 11
        exact[0] = total
    else:
        exact = [12, 10, 9, 8, 7, 6, 9, 8, 7, 6, 18]
    reached = [0] * 11
    running = 0
    for index in range(10, -1, -1):
        running += exact[index]
        reached[index] = running
    return [
        {
            "level": f"S{index}",
            "exact_highest_count": exact[index],
            "exact_highest_frequency": exact[index] / total,
            "reached_at_least_count": reached[index],
            "reached_at_least_frequency": reached[index] / total,
        }
        for index in range(11)
    ]


class FakeSeededMonteCarlo:
    def __init__(self, relation_id):
        self.verify_ok = True
        self.item = {
            "run_id": "nt-mc-fixture",
            "relation_id": relation_id,
            "request_id": "mc-fixture",
            "dependency_receipt_id": "dep-fixture",
            "profile_id": "profile-fixture",
            "state_fingerprint_sha256": "a" * 64,
            "simulation_count": 100,
            "test_mode": True,
            "run_fingerprint": "b" * 64,
            "source_manifest": {
                "state_basis": {
                    "dependencies": {
                        "s_lattice": s_lattice(),
                        "s_output_triangular": [0.05, 0.20, 0.45],
                    }
                }
            },
            "result": {
                "simulation_count_actual": 100,
                "test_mode": True,
                "threshold_lattice": {
                    "s": [{"level": f"S{i}"} for i in range(1, 11)],
                },
                "rung_achievement": {
                    "s": distribution(),
                    "r": [],
                    "initiator_cross_tab": {
                        "label": "fixture",
                        "s": {"ACTOR_A_INIT": distribution()},
                    },
                },
            },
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


class NaughtyTestSRungDistributionEngineTests(unittest.TestCase):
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
        self.engine = NaughtyTestSRungDistributionEngine(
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
            "request_id": "s-dist-1",
            "cap201_run_id": "nt-mc-fixture",
            "note": "Representative C08 S rung distribution.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.run(**values)

    def test_receipt_covers_exact_S0_through_S10(self):
        item = self.execute()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(
            [row["level"] for row in item["s_distribution"]],
            S_LEVELS,
        )
        self.assertEqual(len(item["s_distribution"]), 11)
        self.assertTrue(item["verification"]["ok"])

    def test_metadata_identifies_cap205_c08(self):
        item = self.execute()
        metadata = item["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-205")
        self.assertEqual(metadata["audit_unit"], "LT-AUDIT-MIG-205")
        self.assertEqual(metadata["source_evidence"], ["C08"])
        self.assertEqual(
            metadata["owner"],
            "Simulator/Distribution Reporter",
        )
        self.assertEqual(
            metadata["s0_semantic"],
            "no S threshold achieved in the draw",
        )

    def test_exact_counts_partition_all_draws(self):
        item = self.execute()
        self.assertEqual(
            sum(
                row["exact_highest_count"]
                for row in item["s_distribution"]
            ),
            item["simulation_count"],
        )

    def test_exact_frequencies_sum_to_one(self):
        item = self.execute()
        self.assertAlmostEqual(
            sum(
                row["exact_highest_frequency"]
                for row in item["s_distribution"]
            ),
            1.0,
            places=12,
        )

    def test_reached_at_least_is_cumulative_tail(self):
        item = self.execute()
        rows = item["s_distribution"]
        exact = [row["exact_highest_count"] for row in rows]
        expected = []
        for index in range(11):
            expected.append(sum(exact[index:]))
        self.assertEqual(
            [row["reached_at_least_count"] for row in rows],
            expected,
        )

    def test_S0_reached_at_least_equals_all_draws(self):
        item = self.execute()
        self.assertEqual(
            item["s_distribution"][0]["reached_at_least_count"],
            item["simulation_count"],
        )
        self.assertEqual(
            item["s_distribution"][0]["reached_at_least_frequency"],
            1.0,
        )

    def test_S10_reached_at_least_equals_S10_exact(self):
        item = self.execute()
        row = item["s_distribution"][10]
        self.assertEqual(
            row["reached_at_least_count"],
            row["exact_highest_count"],
        )

    def test_reached_at_least_counts_are_monotonic_nonincreasing(self):
        item = self.execute()
        counts = [
            row["reached_at_least_count"]
            for row in item["s_distribution"]
        ]
        self.assertEqual(counts, sorted(counts, reverse=True))

    def test_distribution_requires_all_eleven_levels(self):
        self.seeded.item["result"]["rung_achievement"]["s"].pop()
        with self.assertRaisesRegex(ValueError, "exactly_11"):
            self.execute()

    def test_distribution_requires_ordered_S0_through_S10(self):
        rows = self.seeded.item["result"]["rung_achievement"]["s"]
        rows[0], rows[1] = rows[1], rows[0]
        with self.assertRaisesRegex(ValueError, "exact_S0_S10"):
            self.execute()

    def test_distribution_rejects_exact_count_partition_mismatch(self):
        rows = self.seeded.item["result"]["rung_achievement"]["s"]
        rows[3]["exact_highest_count"] += 1
        rows[3]["exact_highest_frequency"] += 0.01
        with self.assertRaisesRegex(ValueError, "partition_draws"):
            self.execute()

    def test_distribution_rejects_frequency_count_mismatch(self):
        self.seeded.item["result"]["rung_achievement"]["s"][2][
            "exact_highest_frequency"
        ] = 0.99
        with self.assertRaisesRegex(ValueError, "frequency_count_mismatch"):
            self.execute()

    def test_distribution_rejects_non_integer_counts(self):
        self.seeded.item["result"]["rung_achievement"]["s"][2][
            "exact_highest_count"
        ] = 9.5
        with self.assertRaisesRegex(ValueError, "counts_must_be_integers"):
            self.execute()

    def test_distribution_rejects_non_cumulative_tail(self):
        self.seeded.item["result"]["rung_achievement"]["s"][4][
            "reached_at_least_count"
        ] -= 1
        self.seeded.item["result"]["rung_achievement"]["s"][4][
            "reached_at_least_frequency"
        ] -= 0.01
        with self.assertRaisesRegex(ValueError, "cumulative_tail"):
            self.execute()

    def test_frozen_S_lattice_is_required(self):
        self.seeded.item["source_manifest"]["state_basis"]["dependencies"][
            "s_lattice"
        ] = s_lattice()[:-1]
        with self.assertRaisesRegex(ValueError, "exactly_10"):
            self.execute()

    def test_frozen_S_lattice_requires_ordered_S1_through_S10(self):
        rows = s_lattice()
        rows[0], rows[1] = rows[1], rows[0]
        self.seeded.item["source_manifest"]["state_basis"]["dependencies"][
            "s_lattice"
        ] = rows
        with self.assertRaisesRegex(ValueError, "exact_S1_S10"):
            self.execute()

    def test_frozen_S_output_envelope_is_required(self):
        self.seeded.item["source_manifest"]["state_basis"]["dependencies"][
            "s_output_triangular"
        ] = [0.1, 0.2]
        with self.assertRaisesRegex(ValueError, "s_output_triangular"):
            self.execute()

    def test_cap201_result_count_must_match_run_count(self):
        self.seeded.item["result"]["simulation_count_actual"] = 99
        with self.assertRaisesRegex(ValueError, "simulation_count_mismatch"):
            self.execute()

    def test_verified_cap201_run_is_required(self):
        self.seeded.verify_ok = False
        with self.assertRaisesRegex(
            ValueError,
            "CAP-201 run failed verification",
        ):
            self.execute()

    def test_scope_excludes_threshold_lattice_and_directionality_cross_tab(self):
        item = self.execute()
        self.assertFalse(item["threshold_lattice_in_scope"])
        self.assertFalse(item["initiator_cross_tab_in_scope"])
        self.assertFalse(
            item["metadata"]["cap_203_threshold_lattice_redefined_here"]
        )
        self.assertFalse(
            item["metadata"]["cap_206_directionality_cross_tab_claimed_here"]
        )
        self.assertNotIn("threshold_lattice", item)
        self.assertNotIn("initiator_cross_tab", item)

    def test_authority_firewall_keeps_distribution_model_derived(self):
        item = self.execute()
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        authority = item["authority"]
        self.assertFalse(authority["s_distribution_is_source_evidence"])
        self.assertFalse(authority["s_distribution_moves_formal_state"])
        self.assertFalse(authority["s_distribution_mutates_consent"])
        self.assertFalse(authority["s_distribution_executes_behavior"])
        self.assertFalse(
            authority["rung_frequency_is_behavior_probability"]
        )
        self.assertFalse(
            authority["rung_frequency_is_consent_probability"]
        )

    def test_equivalent_retry_deduplicates(self):
        first = self.execute()
        second = self.execute()
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])

    def test_changed_run_under_same_request_is_rejected(self):
        self.execute()
        with self.assertRaisesRegex(ValueError, ERROR):
            self.execute(cap201_run_id="nt-mc-other")

    def test_persisted_distribution_tamper_is_detected(self):
        item = self.execute()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_s_rung_distribution_receipts
                SET s_distribution_json=?
                WHERE receipt_id=?
                """,
                ("[]", item["receipt_id"]),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "s_distribution_sha256_mismatch",
            verification["errors"],
        )

    def test_persisted_s_model_input_tamper_is_detected(self):
        item = self.execute()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_s_rung_distribution_receipts
                SET s_model_input_json=?
                WHERE receipt_id=?
                """,
                ("{}", item["receipt_id"]),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "s_model_input_sha256_mismatch",
            verification["errors"],
        )

    def test_manifest_tamper_is_detected(self):
        item = self.execute()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_s_rung_distribution_receipts
                SET source_manifest_json=?
                WHERE receipt_id=?
                """,
                ("{}", item["receipt_id"]),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_list_and_latest_filter_by_cap201_run(self):
        item = self.execute()
        listed = self.engine.list_receipts(
            self.relation_id,
            cap201_run_id="nt-mc-fixture",
        )
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["receipt_id"], item["receipt_id"])
        latest = self.engine.latest_receipt(
            self.relation_id,
            cap201_run_id="nt-mc-fixture",
        )
        self.assertEqual(latest["receipt_id"], item["receipt_id"])

    def test_required_identity_inputs_fail_closed(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.execute(relation_id="")
        with self.assertRaisesRegex(ValueError, ERROR):
            self.execute(request_id="")
        with self.assertRaisesRegex(ValueError, ERROR):
            self.execute(cap201_run_id="")


if __name__ == "__main__":
    unittest.main()
