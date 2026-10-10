import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from services.relational.msc_naughty_test_million_run import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    NaughtyTestMillionRunEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_simulator import (
    SIMULATION_COUNT_REQUIRED,
)


class FakeSeededMonteCarlo:
    def __init__(self, relation_id, dependency_receipt_id="dep-1"):
        self.calls = []
        self.verify_ok = True
        self.item = {
            "run_id": "nt-mc-fixture",
            "relation_id": relation_id,
            "request_id": "cap202-mc-release-1",
            "dependency_receipt_id": dependency_receipt_id,
            "profile_id": "profile-fixture",
            "state_fingerprint_sha256": "a" * 64,
            "simulation_count": SIMULATION_COUNT_REQUIRED,
            "test_mode": False,
            "result": {
                "simulation_count_required": SIMULATION_COUNT_REQUIRED,
                "simulation_count_actual": SIMULATION_COUNT_REQUIRED,
                "test_mode": False,
                "release_valid": True,
            },
            "result_sha256": "b" * 64,
            "run_fingerprint": "c" * 64,
        }

    def run(self, **kwargs):
        self.calls.append(dict(kwargs))
        item = deepcopy(self.item)
        item["request_id"] = kwargs["request_id"]
        item["dependency_receipt_id"] = kwargs["dependency_receipt_id"]
        return item

    def verify_run(self, run_id):
        return {
            "ok": self.verify_ok,
            "schema": "MSC-NAUGHTY-TEST-SEEDED-MONTE-CARLO-1.0",
            "run_id": run_id,
            "errors": [] if self.verify_ok else ["fixture_failure"],
        }

    def list_runs(self, relation_id, *, dependency_receipt_id=None, limit=200):
        item = deepcopy(self.item)
        item["relation_id"] = relation_id
        if dependency_receipt_id is not None:
            item["dependency_receipt_id"] = dependency_receipt_id
        return [item]


class NaughtyTestMillionRunEngineTests(unittest.TestCase):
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
        self.engine = NaughtyTestMillionRunEngine(
            self.store,
            seeded_monte_carlo=self.seeded,
        )
        self.engine._load_cap201_run = lambda run_id: deepcopy(
            self.seeded.item
        )

    def tearDown(self):
        self.temp.cleanup()

    def run_release(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "request_id": "release-1",
            "dependency_receipt_id": "dep-1",
            "cap201_request_id": "cap202-mc-release-1",
            "note": "Representative C08 Sept17 production run.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.run(**values)

    def test_cap202_forces_exact_one_million_production_draws(self):
        item = self.run_release()
        call = self.seeded.calls[-1]
        self.assertEqual(
            call["simulation_count"],
            SIMULATION_COUNT_REQUIRED,
        )
        self.assertEqual(SIMULATION_COUNT_REQUIRED, 1_000_000)
        self.assertFalse(call["test_mode"])
        self.assertEqual(item["simulation_count"], 1_000_000)
        self.assertTrue(item["production_mode"])
        self.assertFalse(item["test_mode"])
        self.assertTrue(item["verification"]["ok"])

    def test_cap202_receipt_identifies_source_contract(self):
        item = self.run_release()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(
            item["metadata"]["source_capability"],
            "CAP-202",
        )
        self.assertEqual(
            item["metadata"]["audit_unit"],
            "LT-AUDIT-MIG-202",
        )
        self.assertEqual(
            item["metadata"]["source_evidence"],
            ["C08 Sept17"],
        )
        self.assertEqual(
            item["metadata"]["execution_mode"],
            "PRODUCTION_EXACTLY_ONE_MILLION_DRAWS",
        )

    def test_cap202_requires_verified_cap201_run(self):
        self.seeded.verify_ok = False
        with self.assertRaisesRegex(RuntimeError, "CAP-202 contract"):
            self.run_release()

    def test_cap202_rejects_non_million_cap201_result(self):
        self.seeded.item["simulation_count"] = 999_999
        self.seeded.item["result"]["simulation_count_actual"] = 999_999
        with self.assertRaisesRegex(RuntimeError, "one_million|one-million"):
            self.run_release()

    def test_cap202_rejects_test_mode_cap201_result(self):
        self.seeded.item["test_mode"] = True
        self.seeded.item["result"]["test_mode"] = True
        with self.assertRaisesRegex(RuntimeError, "test_mode"):
            self.run_release()

    def test_cap202_rejects_non_release_valid_result(self):
        self.seeded.item["result"]["release_valid"] = False
        with self.assertRaisesRegex(RuntimeError, "release_valid"):
            self.run_release()

    def test_equivalent_retry_deduplicates_without_rerun(self):
        first = self.run_release()
        second = self.run_release()
        self.assertEqual(first["receipt_id"], second["receipt_id"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(len(self.seeded.calls), 1)

    def test_changed_dependency_under_same_request_is_rejected(self):
        self.run_release()
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_release(dependency_receipt_id="dep-2")

    def test_changed_note_under_same_request_is_rejected(self):
        self.run_release()
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_release(note="different")

    def test_default_cap201_request_identity_is_stable(self):
        self.engine.run(
            relation_id=self.relation_id,
            request_id="auto-id",
            dependency_receipt_id="dep-1",
        )
        self.assertEqual(
            self.seeded.calls[-1]["request_id"],
            "cap202-mc-auto-id",
        )

    def test_authority_firewall_keeps_output_model_derived(self):
        item = self.run_release()
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        authority = item["authority"]
        self.assertFalse(
            authority["million_run_output_is_source_evidence"]
        )
        self.assertFalse(
            authority["million_run_output_moves_formal_state"]
        )
        self.assertFalse(
            authority["million_run_output_mutates_consent"]
        )
        self.assertFalse(
            authority["million_run_output_executes_behavior"]
        )
        self.assertFalse(
            authority["simulation_frequency_is_behavior_probability"]
        )
        self.assertFalse(
            authority["simulation_frequency_is_consent_probability"]
        )

    def test_scope_does_not_claim_later_simulator_capabilities(self):
        metadata = self.run_release()["metadata"]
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
        self.assertFalse(
            metadata["cap_207_convergence_claimed_here"]
        )
        self.assertFalse(
            metadata["cap_208_zero_mutation_receipt_claimed_here"]
        )

    def test_receipt_readback_detects_persisted_count_tamper(self):
        item = self.run_release()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_million_run_receipts
                SET simulation_count=?
                WHERE receipt_id=?
                """,
                (999_999, item["receipt_id"]),
            )
        verification = self.engine.verify_receipt(item["receipt_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "receipt_not_one_million_draws",
            verification["errors"],
        )

    def test_receipt_readback_detects_manifest_tamper(self):
        item = self.run_release()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE naughty_test_million_run_receipts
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

    def test_list_and_latest_support_dependency_filter(self):
        item = self.run_release()
        listed = self.engine.list_receipts(
            self.relation_id,
            dependency_receipt_id="dep-1",
        )
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["receipt_id"], item["receipt_id"])
        latest = self.engine.latest_receipt(
            self.relation_id,
            dependency_receipt_id="dep-1",
        )
        self.assertEqual(latest["receipt_id"], item["receipt_id"])

    def test_required_identity_inputs_fail_closed(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_release(relation_id="")
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_release(request_id="")
        with self.assertRaisesRegex(ValueError, ERROR):
            self.run_release(dependency_receipt_id="")


if __name__ == "__main__":
    unittest.main()
