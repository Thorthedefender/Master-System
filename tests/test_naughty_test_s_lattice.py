import copy
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_naughty_test_s_lattice import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    S_LEVELS,
    NaughtyTestSLatticeEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_simulator import THRESHOLD_SAMPLER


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
                "semantic": f"semantic-S{index}",
            }
        )
    return rows


def summary(rows):
    output = []
    for row in rows:
        low = float(row["low"])
        central = float(row["central"])
        high = float(row["high"])
        output.append(
            {
                "level": row["level"],
                "mean": central,
                "p05": low + (central - low) * 0.10,
                "median": central,
                "p95": central + (high - central) * 0.90,
                "prior": {
                    "low": low,
                    "central": central,
                    "high": high,
                },
                "evidence_status": row.get("evidence_status"),
                "confidence": row.get("confidence"),
                "semantic": row.get("semantic"),
            }
        )
    return output


def gaps(rows):
    result = []
    for index in range(9):
        left = rows[index]
        right = rows[index + 1]
        result.append(
            {
                "gap": f"S{index + 1}→S{index + 2}",
                "mean": right["central"] - left["central"],
                "p05": 0.01,
                "median": right["central"] - left["central"],
                "p95": 0.02,
            }
        )
    return result


class FakeSeededMonteCarlo:
    def __init__(self, relation_id):
        self.verify_ok = True
        lattice = s_lattice()
        self.item = {
            "run_id": "nt-mc-fixture",
            "relation_id": relation_id,
            "request_id": "mc-fixture",
            "dependency_receipt_id": "dep-fixture",
            "profile_id": "profile-fixture",
            "state_fingerprint_sha256": "a" * 64,
            "simulation_count": 250,
            "test_mode": True,
            "run_fingerprint": "b" * 64,
            "source_manifest": {
                "state_basis": {
                    "dependencies": {
                        "s_lattice": lattice,
                    }
                }
            },
            "result": {
                "sampler": THRESHOLD_SAMPLER,
                "simulation_count_actual": 250,
                "test_mode": True,
                "threshold_lattice": {
                    "s": summary(lattice),
                    "s_adjacent_gaps": gaps(lattice),
                    "monotonicity_pass": True,
                    "shared_percentile_per_draw": True,
                },
                "rung_achievement": {
                    "s": [{"level": "S0", "exact_highest_count": 1}],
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


class NaughtyTestSLatticeEngineTests(unittest.TestCase):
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
        self.engine = NaughtyTestSLatticeEngine(
            self.store,
            seeded_monte_carlo=self.seeded,
        )
        self.engine._load_cap201_run = lambda run_id: copy.deepcopy(
            self.seeded.item
        )

    def tearDown(self):
        self.temp.cleanup()

    def run_s_lattice(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "request_id": "s-lattice-1",
            "cap201_run_id": "nt-mc-fixture",
            "note": "Representative C08 lineage S lattice.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.run(**values)

    def test_full_band_receipt_covers_exact_S1_through_S10(self):
        item = self.run_s_lattice()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(
            [row["level"] for row in item["s_lattice"]],
            S_LEVELS,
        )
        self.assertEqual(
            [row["level"] for row in item["s_summary"]],
            S_LEVELS,
        )
        self.assertEqual(len(item["s_gap_summary"]), 9)
        self.assertTrue(item["verification"]["ok"])

    def test_metadata_identifies_cap203_c08_lineage(self):
        item = self.run_s_lattice()
        metadata = item["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-203")
        self.assertEqual(metadata["audit_unit"], "LT-AUDIT-MIG-203")
        self.assertEqual(metadata["source_evidence"], ["C08 lineage"])
        self.assertEqual(metadata["owner"], "Simulator/Outcome Lattice")
        self.assertEqual(metadata["sampler"], THRESHOLD_SAMPLER)

    def test_source_lattice_requires_exactly_ten_rows(self):
        self.seeded.item["source_manifest"]["state_basis"]["dependencies"][
            "s_lattice"
        ] = s_lattice()[:-1]
        with self.assertRaisesRegex(ValueError, "exactly_10"):
            self.run_s_lattice()

    def test_source_lattice_requires_ordered_S1_through_S10(self):
        rows = s_lattice()
        rows[0], rows[1] = rows[1], rows[0]
        self.seeded.item["source_manifest"]["state_basis"]["dependencies"][
            "s_lattice"
        ] = rows
        with self.assertRaisesRegex(ValueError, "exact_S1_S10"):
            self.run_s_lattice()

    def test_source_lattice_rejects_nonmonotonic_central_band(self):
        rows = s_lattice()
        rows[4]["central"] = 0.01
        self.seeded.item["source_manifest"]["state_basis"]["dependencies"][
            "s_lattice"
        ] = rows
        with self.assertRaisesRegex(ValueError, "central_not_monotonic|bounds_invalid"):
            self.run_s_lattice()

    def test_summary_prior_must_match_frozen_source_prior(self):
        self.seeded.item["result"]["threshold_lattice"]["s"][3]["prior"][
            "central"
        ] = 0.99
        with self.assertRaisesRegex(ValueError, "summary_prior_mismatch"):
            self.run_s_lattice()

    def test_summary_requires_all_ten_bands(self):
        self.seeded.item["result"]["threshold_lattice"]["s"].pop()
        with self.assertRaisesRegex(ValueError, "exactly_10"):
            self.run_s_lattice()

    def test_summary_quantiles_must_remain_ordered(self):
        row = self.seeded.item["result"]["threshold_lattice"]["s"][2]
        row["p05"] = 0.9
        with self.assertRaisesRegex(ValueError, "quantiles_invalid"):
            self.run_s_lattice()

    def test_summary_statistics_are_monotonic_across_bands(self):
        self.seeded.item["result"]["threshold_lattice"]["s"][5]["mean"] = 0.01
        with self.assertRaisesRegex(ValueError, "mean_not_monotonic"):
            self.run_s_lattice()

    def test_adjacent_gap_axis_requires_S1_to_S10(self):
        self.seeded.item["result"]["threshold_lattice"][
            "s_adjacent_gaps"
        ][0]["gap"] = "S1→S3"
        with self.assertRaisesRegex(ValueError, "adjacent_S1_S10"):
            self.run_s_lattice()

    def test_shared_percentile_sampler_is_required(self):
        self.seeded.item["result"]["threshold_lattice"][
            "shared_percentile_per_draw"
        ] = False
        with self.assertRaisesRegex(ValueError, "shared_percentile"):
            self.run_s_lattice()

    def test_monotonicity_pass_is_required(self):
        self.seeded.item["result"]["threshold_lattice"][
            "monotonicity_pass"
        ] = False
        with self.assertRaisesRegex(ValueError, "monotonicity_failed"):
            self.run_s_lattice()

    def test_expected_sampler_is_required(self):
        self.seeded.item["result"]["sampler"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "unexpected_threshold_sampler"):
            self.run_s_lattice()

    def test_verified_cap201_run_is_required(self):
        self.seeded.verify_ok = False
        with self.assertRaisesRegex(ValueError, "CAP-201 run failed verification"):
            self.run_s_lattice()

    def test_receipt_propagates_run_count_and_test_mode(self):
        item = self.run_s_lattice()
        self.assertEqual(item["simulation_count"], 250)
        self.assertTrue(item["test_mode"])
        self.assertEqual(item["sampler"], THRESHOLD_SAMPLER)

    def test_rung_achievement_distribution_is_explicitly_out_of_scope(self):
        item = self.run_s_lattice()
        self.assertFalse(item["rung_achievement_distribution_in_scope"])
        self.assertFalse(
            item["metadata"]["cap_205_s_distribution_claimed_here"]
        )
        self.assertNotIn("rung_achievement", item)

    def test_authority_firewall_keeps_lattice_model_derived(self):
        item = self.run_s_lattice()
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        authority = item["authority"]
        self.assertFalse(authority["s_lattice_output_is_source_evidence"])
        self.assertFalse(authority["s_lattice_output_moves_formal_state"])
        self.assertFalse(authority["s_lattice_output_mutates_consent"])
        self.assertFalse(authority["s_lattice_output_executes_behavior"])
        self.assertFalse(
            authority["threshold_position_is_behavior_probability"]
        )
        self.assertFalse(
            authority["threshold_position_is_consent_probability"]
        )

    def test_equivalent_retry_deduplicates(self):
        first = self.run_s_lattice()
        second = self.run_s_lattice()
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])

    def test_changed_run_under_same_request_is_rejected(self):
        self.run_s_lattice()
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_s_lattice(cap201_run_id="nt-mc-other")

    def test_persisted_lattice_tamper_is_detected(self):
        item = self.run_s_lattice()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_s_lattice_receipts
                SET s_lattice_json=?
                WHERE receipt_id=?
                """,
                ("[]", item["receipt_id"]),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("s_lattice_sha256_mismatch", verification["errors"])

    def test_manifest_tamper_is_detected(self):
        item = self.run_s_lattice()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_s_lattice_receipts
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
        item = self.run_s_lattice()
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
            self.run_s_lattice(relation_id="")
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_s_lattice(request_id="")
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_s_lattice(cap201_run_id="")


if __name__ == "__main__":
    unittest.main()
