import tempfile
import unittest
from pathlib import Path

from services.relational.msc_s_five_band_wall import (
    AUTHORITY_LAWS,
    BAND_KEYS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SFiveBandWallEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class SFiveBandWallEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = self.relation["relation_id"]
        self.engine = SFiveBandWallEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def s_coordinates(values=(15, 9, 8, 4, 1), *, status="active"):
        return [
            {
                "node_key": "S",
                "coordinate_key": key,
                "value": value,
                "live_value": value,
                "confidence": 0.94,
                "observability": "known",
                "source_type": "explicit",
                "status": status,
                "metadata": {
                    "legacy_vector_label": "S",
                    "numeric_mapping_guessed": False,
                },
            }
            for key, value in zip(BAND_KEYS, values)
        ]

    def snapshot(
        self,
        suffix: str,
        *,
        relation_id: str | None = None,
        values=(15, 9, 8, 4, 1),
        include_s: bool = True,
        partial: bool = False,
        snapshot_kind: str = "live",
        immutable: bool = False,
    ):
        if include_s:
            coordinates = self.s_coordinates(values)
            if partial:
                coordinates = coordinates[:-1]
        else:
            coordinates = [
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 95,
                    "live_value": 95,
                    "confidence": 0.9,
                    "observability": "known",
                    "source_type": "explicit",
                    "status": "active",
                }
            ]
        return self.store.create_snapshot(
            relation_id=relation_id or self.relation_id,
            snapshot_kind=snapshot_kind,
            as_of_time="2026-09-20T12:38:00-05:00",
            coordinates=coordinates,
            immutable=immutable,
            note="S five-band fixture " + suffix,
        )

    def test_exact_s_five_band_wall_preserves_source_order_and_values(self):
        snapshot = self.snapshot("exact")
        before = self.store.get_snapshot(snapshot["snapshot_id"])
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.get_snapshot(snapshot["snapshot_id"])

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "S_EXACT_FIVE_BAND_WALL_RESOLVED",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(result["s_vector"], [15, 9, 8, 4, 1])
        self.assertEqual(
            list(result["s_coordinates"].keys()),
            list(BAND_KEYS),
        )
        self.assertEqual(before, after)
        self.assertFalse(result["snapshot_mutated"])
        self.assertFalse(result["coordinates_recalibrated"])
        self.assertTrue(result["verification"]["ok"])

    def test_missing_s_wall_is_unknown_not_zero_vector(self):
        snapshot = self.snapshot("missing", include_s=False)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(result["result_state"], "UNKNOWN_NO_S_WALL")
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["s_vector"])
        self.assertEqual(result["s_coordinates"], {})
        self.assertTrue(result["metadata"]["missing_s_wall_is_unknown"])
        self.assertFalse(result["metadata"]["missing_s_wall_is_zero_vector"])

    def test_partial_s_wall_fails_closed_as_unknown_partial_data(self):
        snapshot = self.snapshot("partial", partial=True)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(
            result["result_state"],
            "UNKNOWN_INCOMPLETE_S_FIVE_BAND_WALL",
        )
        self.assertEqual(result["status"], "UNKNOWN_PARTIAL_DATA")
        self.assertIsNone(result["s_vector"])
        self.assertEqual(len(result["s_coordinates"]), 4)
        self.assertFalse(result["metadata"]["partial_s_wall_is_resolved"])

    def test_historical_migration_wall_projects_without_rewrite(self):
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-historical-s-wall",
            source_revision_id="c" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="FORMAL RECALCULATION",
            source_horizon="2025-10-20T19:05:00-05:00",
            source_local_date="2025-10-20",
            measurement_architecture="MSC-MUAC-0.3_R6",
            state_role="historical_recalculation",
            usable_as_current_seed=False,
            coordinates=self.s_coordinates(
                (10, 4, 3, 2, 0),
                status="historical_recalculation",
            ),
            metadata={"source_project": "Learning Thor"},
        )
        snapshot_id = imported["snapshot_id"]
        before = self.store.get_snapshot(snapshot_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot_id,
        )
        after = self.store.get_snapshot(snapshot_id)

        self.assertEqual(
            result["state_lane"],
            "historical_migration_snapshot",
        )
        self.assertEqual(result["s_vector"], [10, 4, 3, 2, 0])
        self.assertEqual(before, after)
        self.assertTrue(
            result["metadata"][
                "historical_projection_requires_explicit_receipt"
            ]
        )
        self.assertFalse(result["metadata"]["historical_snapshot_rewritten"])
        self.assertFalse(
            result["metadata"]["old_snapshot_silently_reinterpreted"]
        )

    def test_current_authoritative_migration_seed_lane_is_preserved(self):
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-current-s-wall",
            source_revision_id="d" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="OFFICIAL CURRENT LIVE MASTER WALL",
            source_horizon="2026-09-20T12:38:00-05:00",
            source_local_date="2026-09-20",
            measurement_architecture="MSC-MUAC-0.3_R6",
            state_role="current_authoritative_seed",
            usable_as_current_seed=True,
            coordinates=self.s_coordinates(
                (15, 9, 8, 4, 1),
                status="current_authoritative_seed",
            ),
            metadata={"source_project": "Learning Thor"},
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=imported["snapshot_id"],
        )
        self.assertEqual(
            result["state_lane"],
            "migration_current_authoritative_seed",
        )
        self.assertEqual(result["s_vector"], [15, 9, 8, 4, 1])

    def test_s_wall_does_not_become_action_ladder_or_formal_state(self):
        snapshot = self.snapshot("authority")
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.state(self.relation_id)
        metadata = result["metadata"]

        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(metadata["band_order"], list(BAND_KEYS))
        self.assertTrue(
            metadata["source_calibrated_values_consumed_as_frozen_state"]
        )
        self.assertFalse(metadata["numeric_s_thresholds_derived_here"])
        self.assertFalse(metadata["numeric_s_recalibration_performed_here"])
        self.assertFalse(metadata["calibration_decision_created_here"])
        self.assertFalse(metadata["s_wall_is_s_action_ladder"])
        self.assertFalse(
            metadata["s_wall_selection_band_is_formal_selection"]
        )
        self.assertFalse(
            metadata["s_wall_selection_band_is_partner_selection"]
        )
        self.assertFalse(metadata["s_wall_implies_relationship_title"])
        self.assertFalse(metadata["s_wall_implies_enactment"])
        self.assertFalse(metadata["s_wall_implies_consent"])
        self.assertFalse(metadata["s_wall_implies_physical_permission"])
        self.assertFalse(metadata["s_wall_implies_exclusivity"])
        self.assertFalse(metadata["s_wall_implies_declared_partner_choice"])
        self.assertFalse(metadata["evaluation_mutates_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_enactment"])
        self.assertFalse(metadata["evaluation_mutates_gate_state"])
        self.assertFalse(metadata["evaluation_mutates_consent"])
        self.assertFalse(metadata["evaluation_mutates_calibration"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["snapshots"], after["snapshots"])

    def test_snapshot_cannot_cross_relation(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        foreign_snapshot = self.snapshot(
            "foreign",
            relation_id=other["relation_id"],
        )
        with self.assertRaisesRegex(ValueError, "snapshot does not belong"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                snapshot_id=foreign_snapshot["snapshot_id"],
            )

    def test_equivalent_projection_deduplicates_after_verification(self):
        snapshot = self.snapshot("dedupe")
        kwargs = {
            "relation_id": self.relation_id,
            "snapshot_id": snapshot["snapshot_id"],
        }
        first = self.engine.evaluate(**kwargs)
        second = self.engine.evaluate(**kwargs)

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        snapshot = self.snapshot("tamper")
        kwargs = {
            "relation_id": self.relation_id,
            "snapshot_id": snapshot["snapshot_id"],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE s_five_band_wall_evaluations
                SET s_vector_json='[999,9,8,4,1]'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("s_vector_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "existing state readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_snapshot_creates_new_receipt_and_preserves_old(self):
        first_snapshot = self.snapshot(
            "history-a",
            values=(10, 4, 3, 2, 0),
        )
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=first_snapshot["snapshot_id"],
        )
        second_snapshot = self.snapshot(
            "history-b",
            values=(15, 9, 8, 4, 1),
            snapshot_kind="eod",
            immutable=True,
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=second_snapshot["snapshot_id"],
        )

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["s_vector"], [10, 4, 3, 2, 0])
        self.assertEqual(second["s_vector"], [15, 9, 8, 4, 1])
        self.assertEqual(second["state_lane"], "native_eod_snapshot")
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_native_error_identity_is_stable(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                snapshot_id="",
            )


if __name__ == "__main__":
    unittest.main()
