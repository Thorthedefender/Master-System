import tempfile
import unittest
from pathlib import Path

from services.relational.msc_local_nonproof_aggregate_absence import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    LocalNonProofAggregateAbsenceEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore


class LocalNonProofAggregateAbsenceEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(Path(self.temp.name) / "relational.sqlite3")
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = self.relation["relation_id"]
        self.engine = LocalNonProofAggregateAbsenceEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def coord(node, value, observability, *, key="value", confidence=0.8):
        return {
            "node_key": node,
            "coordinate_key": key,
            "value": value,
            "live_value": value,
            "confidence": confidence,
            "observability": observability,
            "source_type": "explicit",
            "status": "active",
            "metadata": {"fixture": "local-nonproof"},
        }

    def snapshot(
        self,
        suffix,
        coordinates,
        *,
        relation_id=None,
        architecture="MSC-MUAC-0.3_R6",
        kind="live",
        immutable=False,
    ):
        return self.store.create_snapshot(
            relation_id=relation_id or self.relation_id,
            snapshot_kind=kind,
            as_of_time="2026-09-20T12:38:00-05:00",
            coordinates=coordinates,
            measurement_architecture=architecture,
            immutable=immutable,
            note="LocalNonProof fixture " + suffix,
        )

    def test_local_nonproof_preserves_strong_aggregate_evidence(self):
        local = self.snapshot(
            "local-shadow",
            [
                self.coord("C", 90, "shadow"),
                self.coord("Aff", None, "unknown"),
            ],
        )
        older_a = self.snapshot(
            "agg-known",
            [self.coord("C", 92, "known")],
            kind="baseline",
            immutable=True,
        )
        older_b = self.snapshot(
            "agg-observed",
            [self.coord("Aff", 88, "observed")],
            kind="eod",
            immutable=True,
        )
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            local_snapshot_id=local["snapshot_id"],
            aggregate_snapshot_ids=[older_a["snapshot_id"], older_b["snapshot_id"]],
        )
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "LOCAL_NONPROOF_AGGREGATE_EVIDENCE_PRESERVED",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertTrue(result["local_summary"]["local_nonproof"])
        self.assertTrue(result["aggregate_summary"]["has_aggregate_support"])
        self.assertFalse(result["aggregate_summary"]["aggregate_absence_established"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_local_nonproof_without_aggregate_is_unknown_not_absence(self):
        local = self.snapshot(
            "local-unknown",
            [self.coord("C", None, "unknown")],
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            local_snapshot_id=local["snapshot_id"],
            aggregate_snapshot_ids=[],
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_AGGREGATE_ABSENCE_NOT_ESTABLISHED",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(result["aggregate_summary"]["aggregate_absence_established"])
        self.assertFalse(result["metadata"]["missing_observation_is_negative_evidence"])

    def test_local_direct_support_is_not_classified_as_local_nonproof(self):
        local = self.snapshot(
            "local-direct",
            [self.coord("C", 95, "known")],
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            local_snapshot_id=local["snapshot_id"],
            aggregate_snapshot_ids=[],
        )
        self.assertEqual(result["result_state"], "LOCAL_PACKET_HAS_DIRECT_SUPPORT")
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertFalse(result["local_summary"]["local_nonproof"])

    def test_unknown_local_coverage_never_becomes_aggregate_absence(self):
        local = self.snapshot(
            "unknown-only",
            [
                self.coord("C", None, "unknown"),
                self.coord("Aff", None, "unknown"),
            ],
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            local_snapshot_id=local["snapshot_id"],
            aggregate_snapshot_ids=[],
        )
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["missing_history_mapped_to_absence"])
        self.assertFalse(projection["unknown_history_mapped_to_absence"])
        self.assertFalse(projection["aggregate_absence_inference_applied"])
        self.assertFalse(result["metadata"]["unknown_is_aggregate_absence"])

    def test_shadow_aggregate_history_survives_local_nonproof(self):
        local = self.snapshot("local-empty", [])
        historical = self.snapshot(
            "aggregate-shadow",
            [self.coord("R", 10, "shadow", key="willingness")],
            immutable=True,
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            local_snapshot_id=local["snapshot_id"],
            aggregate_snapshot_ids=[historical["snapshot_id"]],
        )
        self.assertEqual(
            result["result_state"],
            "LOCAL_NONPROOF_AGGREGATE_EVIDENCE_PRESERVED",
        )
        self.assertEqual(result["aggregate_summary"]["tier_counts"]["shadow"], 1)
        self.assertFalse(
            result["source_manifest"]["projection"][
                "shadow_history_erased_by_local_nonproof"
            ]
        )
        self.assertFalse(result["metadata"]["shadow_is_aggregate_absence"])

    def test_legacy_and_r6_history_are_preserved_without_reinterpretation(self):
        local = self.snapshot("r6-local", [])
        legacy = self.snapshot(
            "legacy-history",
            [self.coord("R", 3, "observed", key="selection")],
            architecture="MSC-MUAC-0.2",
            immutable=True,
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            local_snapshot_id=local["snapshot_id"],
            aggregate_snapshot_ids=[legacy["snapshot_id"]],
        )
        aggregate = result["source_manifest"]["aggregate_snapshots"][0]
        self.assertEqual(aggregate["measurement_architecture"], "MSC-MUAC-0.2")
        self.assertEqual(result["aggregate_summary"]["observed_count"] if "observed_count" in result["aggregate_summary"] else result["aggregate_summary"]["tier_counts"]["observed"], 1)
        self.assertFalse(result["snapshot_mutated"])

    def test_duplicate_history_ids_are_deduplicated_and_local_id_is_excluded(self):
        local = self.snapshot("local", [])
        historical = self.snapshot(
            "history",
            [self.coord("C", 90, "known")],
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            local_snapshot_id=local["snapshot_id"],
            aggregate_snapshot_ids=[
                historical["snapshot_id"],
                historical["snapshot_id"],
                local["snapshot_id"],
            ],
        )
        self.assertEqual(result["aggregate_snapshot_ids"], [historical["snapshot_id"]])
        self.assertEqual(result["aggregate_summary"]["snapshot_count"], 1)

    def test_local_snapshot_cannot_cross_relation(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        local = self.snapshot("foreign-local", [], relation_id=other["relation_id"])
        with self.assertRaisesRegex(ValueError, "snapshot does not belong"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                local_snapshot_id=local["snapshot_id"],
                aggregate_snapshot_ids=[],
            )

    def test_aggregate_snapshot_cannot_cross_relation(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        local = self.snapshot("local", [])
        foreign = self.snapshot(
            "foreign-history",
            [self.coord("C", 90, "known")],
            relation_id=other["relation_id"],
        )
        with self.assertRaisesRegex(ValueError, "snapshot does not belong"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                local_snapshot_id=local["snapshot_id"],
                aggregate_snapshot_ids=[foreign["snapshot_id"]],
            )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        local = self.snapshot("dedupe-local", [])
        historical = self.snapshot(
            "dedupe-history",
            [self.coord("C", 90, "known")],
        )
        kwargs = {
            "relation_id": self.relation_id,
            "local_snapshot_id": local["snapshot_id"],
            "aggregate_snapshot_ids": [historical["snapshot_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        second = self.engine.evaluate(**kwargs)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        local = self.snapshot("tamper-local", [])
        historical = self.snapshot(
            "tamper-history",
            [self.coord("C", 90, "known")],
        )
        kwargs = {
            "relation_id": self.relation_id,
            "local_snapshot_id": local["snapshot_id"],
            "aggregate_snapshot_ids": [historical["snapshot_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE local_nonproof_aggregate_absence_evaluations
                SET aggregate_summary_json='{"snapshot_count":999}'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("aggregate_summary_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.engine.evaluate(**kwargs)

    def test_later_aggregate_history_creates_new_receipt_and_preserves_old(self):
        local = self.snapshot("history-local", [])
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            local_snapshot_id=local["snapshot_id"],
            aggregate_snapshot_ids=[],
        )
        historical = self.snapshot(
            "later-history",
            [self.coord("Aff", 88, "observed")],
            kind="eod",
            immutable=True,
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            local_snapshot_id=local["snapshot_id"],
            aggregate_snapshot_ids=[historical["snapshot_id"]],
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["result_state"], "UNKNOWN_AGGREGATE_ABSENCE_NOT_ESTABLISHED")
        self.assertEqual(second["result_state"], "LOCAL_NONPROOF_AGGREGATE_EVIDENCE_PRESERVED")
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])
        self.assertTrue(self.engine.verify_evaluation(second["evaluation_id"])["ok"])

    def test_native_error_identity_is_stable(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                local_snapshot_id="",
                aggregate_snapshot_ids=[],
            )


if __name__ == "__main__":
    unittest.main()
