import tempfile
import unittest
from pathlib import Path

from services.relational.msc_aff_affection_state import (
    AUTHORITY_LAWS,
    ERROR,
    AffectionStateEngine,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class AffectionStateEngineTests(unittest.TestCase):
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
        self.engine = AffectionStateEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def snapshot(
        self,
        suffix: str,
        *,
        relation_id: str | None = None,
        value=74,
        include_aff: bool = True,
        snapshot_kind: str = "live",
        immutable: bool = False,
    ):
        coordinates = []
        if include_aff:
            coordinates.append(
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": value,
                    "live_value": value if isinstance(value, (int, float)) else None,
                    "confidence": 0.92,
                    "observability": "known",
                    "source_type": "explicit",
                    "status": "active",
                    "metadata": {
                        "source_fixture": suffix,
                        "numeric_mapping_guessed": False,
                    },
                }
            )
        else:
            coordinates.append(
                {
                    "node_key": "F",
                    "coordinate_key": "value",
                    "value": 21,
                    "live_value": 21,
                    "confidence": 0.7,
                    "observability": "observed",
                    "source_type": "explicit",
                    "status": "active",
                }
            )
        return self.store.create_snapshot(
            relation_id=relation_id or self.relation_id,
            snapshot_kind=snapshot_kind,
            as_of_time="2026-09-13T11:00:00-05:00",
            coordinates=coordinates,
            immutable=immutable,
            note="Aff state fixture " + suffix,
        )

    def test_exact_aff_coordinate_becomes_first_class_affection_state_without_mutation(self):
        snapshot = self.snapshot("exact", value=74)
        before = self.store.get_snapshot(snapshot["snapshot_id"])
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.get_snapshot(snapshot["snapshot_id"])

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "AFF_EXACT_AFFECTION_STATE_RESOLVED",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(result["aff_value"], 74)
        self.assertEqual(result["aff_live_value"], 74)
        self.assertEqual(result["aff_observability"], "known")
        self.assertEqual(result["state_lane"], "native_live_snapshot")
        self.assertEqual(before, after)
        self.assertFalse(result["snapshot_mutated"])
        self.assertFalse(result["coordinate_recalibrated"])
        self.assertTrue(result["verification"]["ok"])

    def test_missing_aff_coordinate_is_unknown_not_zero(self):
        snapshot = self.snapshot("missing", include_aff=False)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(result["result_state"], "UNKNOWN_NO_AFF_COORDINATE")
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["aff_value"])
        self.assertIsNone(result["aff_live_value"])
        self.assertTrue(result["metadata"]["missing_aff_coordinate_is_unknown"])
        self.assertFalse(result["metadata"]["missing_aff_coordinate_is_zero"])

    def test_historical_migration_snapshot_projects_explicitly_without_rewrite(self):
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-historical-aff",
            source_revision_id="c" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="FORMAL RECALCULATION",
            source_horizon="2025-10-20T19:05:00-05:00",
            source_local_date="2025-10-20",
            measurement_architecture="MSC-MUAC-0.3_R6",
            state_role="historical_recalculation",
            usable_as_current_seed=False,
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 63,
                    "live_value": 63,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "migration_frozen",
                    "status": "historical_recalculation",
                    "metadata": {"numeric_mapping_guessed": False},
                }
            ],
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
        self.assertEqual(result["aff_value"], 63)
        self.assertEqual(before, after)
        self.assertTrue(
            result["metadata"]["historical_projection_requires_explicit_receipt"]
        )
        self.assertFalse(result["metadata"]["historical_snapshot_rewritten"])
        self.assertFalse(result["metadata"]["old_snapshot_silently_reinterpreted"])

    def test_current_authoritative_migration_seed_lane_is_preserved(self):
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-current-aff",
            source_revision_id="d" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="OFFICIAL CURRENT LIVE MASTER WALL",
            source_horizon="2026-09-27T12:00:00-05:00",
            source_local_date="2026-09-27",
            measurement_architecture="MSC-MUAC-0.3_R6",
            state_role="current_authoritative_seed",
            usable_as_current_seed=True,
            coordinates=[
                {
                    "node_key": "Aff",
                    "coordinate_key": "value",
                    "value": 84,
                    "live_value": 84,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "migration_frozen",
                    "status": "current_authoritative_seed",
                }
            ],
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
        self.assertEqual(result["aff_value"], 84)

    def test_affection_state_is_threshold_free_and_does_not_infer_other_domains(self):
        snapshot = self.snapshot("authority", value=88)
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.state(self.relation_id)
        metadata = result["metadata"]

        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertFalse(metadata["numeric_aff_thresholds_defined_here"])
        self.assertFalse(metadata["numeric_aff_recalibration_performed_here"])
        self.assertFalse(metadata["affection_state_is_relationship_title"])
        self.assertFalse(metadata["affection_state_is_friendship_state"])
        self.assertFalse(metadata["affection_state_is_intimacy_state"])
        self.assertFalse(metadata["affection_state_is_exclusivity"])
        self.assertFalse(metadata["affection_state_is_declared_partner_choice"])
        self.assertFalse(metadata["affection_state_is_romantic_state"])
        self.assertFalse(metadata["affection_state_is_formal_selection"])
        self.assertFalse(metadata["affection_state_is_enactment"])
        self.assertFalse(metadata["affection_state_is_consent"])
        self.assertFalse(metadata["affection_state_implies_partner_selection"])
        self.assertFalse(metadata["affection_state_implies_reciprocity"])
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
                UPDATE aff_affection_state_evaluations
                SET aff_confidence=0.01
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("aff_confidence_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "existing state readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_snapshot_creates_new_receipt_and_preserves_old(self):
        first_snapshot = self.snapshot("history-a", value=70)
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=first_snapshot["snapshot_id"],
        )
        second_snapshot = self.snapshot(
            "history-b",
            value=77,
            snapshot_kind="eod",
            immutable=True,
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=second_snapshot["snapshot_id"],
        )

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["aff_value"], 70)
        self.assertEqual(second["aff_value"], 77)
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
