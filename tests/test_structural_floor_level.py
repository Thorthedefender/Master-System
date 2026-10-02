import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_structural_floor_level import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    StructuralFloorLevelEngine,
)


class StructuralFloorLevelEngineTests(unittest.TestCase):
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
        self.engine = StructuralFloorLevelEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def coord(
        node="R",
        key="willingness",
        *,
        value=5,
        live_value=5,
        floor_value=None,
        floor_confidence=None,
        observability="observed",
        metadata=None,
    ):
        return {
            "node_key": node,
            "coordinate_key": key,
            "value": value,
            "live_value": live_value,
            "floor_value": floor_value,
            "confidence": 0.8,
            "observability": observability,
            "source_type": "calibrated",
            "status": "active",
            "floor_confidence": floor_confidence,
            "metadata": metadata or {"fixture": "structural-floor"},
        }

    def snapshot(
        self,
        suffix,
        coordinates,
        *,
        as_of_time,
        relation_id=None,
        architecture="MSC-MUAC-0.3_R6",
        kind="live",
        immutable=False,
    ):
        return self.store.create_snapshot(
            relation_id=relation_id or self.relation_id,
            snapshot_kind=kind,
            as_of_time=as_of_time,
            coordinates=coordinates,
            measurement_architecture=architecture,
            immutable=immutable,
            note="Structural floor fixture " + suffix,
        )

    def evaluate(self, snapshots, *, node="R", coordinate="willingness"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            node_key=node,
            coordinate_key=coordinate,
            history_snapshot_ids=[item["snapshot_id"] for item in snapshots],
        )

    def test_latest_explicit_floor_is_installed_structural_floor(self):
        older = self.snapshot(
            "older",
            [self.coord(value=5, live_value=6, floor_value=4)],
            as_of_time="2026-09-16T18:00:00-05:00",
            kind="eod",
            immutable=True,
        )
        newer = self.snapshot(
            "newer",
            [self.coord(value=7, live_value=8, floor_value=5)],
            as_of_time="2026-09-17T18:00:00-05:00",
            kind="eod",
            immutable=True,
        )
        before = self.store.state(self.relation_id)
        result = self.evaluate([older, newer])
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "STRUCTURAL_FLOOR_LEVEL_RESOLVED",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(result["floor_level"], 5)
        self.assertEqual(
            result["selected_snapshot_id"],
            newer["snapshot_id"],
        )
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_later_live_only_excursion_does_not_move_or_erase_floor(self):
        installed = self.snapshot(
            "installed",
            [self.coord(value=5, live_value=5, floor_value=4)],
            as_of_time="2026-09-17T08:00:00-05:00",
            kind="baseline",
            immutable=True,
        )
        excursion = self.snapshot(
            "same-day-excursion",
            [self.coord(value=9, live_value=9, floor_value=None)],
            as_of_time="2026-09-17T16:18:00-05:00",
            kind="live",
        )
        result = self.evaluate([installed, excursion])

        self.assertEqual(result["floor_level"], 4)
        projection = result["source_manifest"]["projection"]
        self.assertTrue(
            projection[
                "prior_installed_floor_carried_across_later_missing_floor"
            ]
        )
        self.assertFalse(projection["live_value_used_to_calculate_floor"])
        self.assertFalse(
            projection["same_day_excursion_floor_promotion_applied"]
        )
        self.assertFalse(
            result["metadata"]["same_day_excursion_automatically_moves_floor"]
        )

    def test_floor_confidence_is_separate_from_floor_level(self):
        installed = self.snapshot(
            "confidence-low",
            [
                self.coord(
                    value=5,
                    live_value=5,
                    floor_value=4,
                    floor_confidence=0.3,
                )
            ],
            as_of_time="2026-09-16T18:00:00-05:00",
            immutable=True,
        )
        later = self.snapshot(
            "confidence-high",
            [
                self.coord(
                    value=6,
                    live_value=6,
                    floor_value=None,
                    floor_confidence=0.95,
                )
            ],
            as_of_time="2026-09-17T18:00:00-05:00",
        )
        result = self.evaluate([installed, later])

        self.assertEqual(result["floor_level"], 4)
        self.assertFalse(
            result["source_manifest"]["projection"][
                "floor_confidence_used_to_calculate_floor"
            ]
        )
        self.assertFalse(
            result["metadata"]["floor_level_equals_floor_confidence"]
        )

    def test_settlement_density_metadata_does_not_move_floor(self):
        installed = self.snapshot(
            "settled",
            [self.coord(floor_value=4)],
            as_of_time="2026-09-16T18:00:00-05:00",
            immutable=True,
        )
        dense = self.snapshot(
            "density",
            [
                self.coord(
                    value=8,
                    live_value=8,
                    floor_value=None,
                    metadata={
                        "settlement_density": "HIGH",
                        "floor_delta": 0,
                    },
                )
            ],
            as_of_time="2026-09-17T16:18:00-05:00",
        )
        result = self.evaluate([installed, dense])

        self.assertEqual(result["floor_level"], 4)
        self.assertFalse(
            result["source_manifest"]["projection"][
                "settlement_density_used_to_calculate_floor"
            ]
        )
        self.assertFalse(
            result["metadata"]["settlement_density_promotes_floor_level"]
        )

    def test_empty_history_is_explicit_unknown(self):
        result = self.evaluate([])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_INSTALLED_STRUCTURAL_FLOOR",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["floor_level"])
        self.assertIsNone(result["selected_snapshot_id"])

    def test_history_without_explicit_floor_is_unknown(self):
        snap = self.snapshot(
            "no-floor",
            [self.coord(value=8, live_value=8, floor_value=None)],
            as_of_time="2026-09-17T16:18:00-05:00",
        )
        result = self.evaluate([snap])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_INSTALLED_STRUCTURAL_FLOOR",
        )
        self.assertIsNone(result["floor_level"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "floor_level_from_explicit_floor_value"
            ]
        )

    def test_zero_is_a_valid_explicit_structural_floor(self):
        snap = self.snapshot(
            "zero-floor",
            [self.coord(value=2, live_value=2, floor_value=0)],
            as_of_time="2026-09-17T12:00:00-05:00",
        )
        result = self.evaluate([snap])
        self.assertEqual(
            result["result_state"],
            "STRUCTURAL_FLOOR_LEVEL_RESOLVED",
        )
        self.assertEqual(result["floor_level"], 0)

    def test_floor_projection_is_target_coordinate_specific(self):
        snap = self.snapshot(
            "multi-coordinate",
            [
                self.coord(
                    node="R",
                    key="willingness",
                    value=7,
                    live_value=7,
                    floor_value=4,
                ),
                self.coord(
                    node="R",
                    key="traffic",
                    value=9,
                    live_value=9,
                    floor_value=8,
                ),
            ],
            as_of_time="2026-09-17T12:00:00-05:00",
        )
        willingness = self.evaluate(
            [snap],
            node="R",
            coordinate="willingness",
        )
        traffic = self.evaluate(
            [snap],
            node="R",
            coordinate="traffic",
        )
        self.assertEqual(willingness["floor_level"], 4)
        self.assertEqual(traffic["floor_level"], 8)
        self.assertNotEqual(
            willingness["evaluation_id"],
            traffic["evaluation_id"],
        )

    def test_history_snapshot_cannot_cross_relation(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        foreign = self.snapshot(
            "foreign",
            [self.coord(floor_value=4)],
            relation_id=other["relation_id"],
            as_of_time="2026-09-17T12:00:00-05:00",
        )
        with self.assertRaisesRegex(ValueError, "snapshot does not belong"):
            self.evaluate([foreign])

    def test_duplicate_and_reordered_history_normalize_deterministically(self):
        older = self.snapshot(
            "older-order",
            [self.coord(floor_value=3)],
            as_of_time="2026-09-16T12:00:00-05:00",
        )
        newer = self.snapshot(
            "newer-order",
            [self.coord(floor_value=4)],
            as_of_time="2026-09-17T12:00:00-05:00",
        )
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            node_key="R",
            coordinate_key="willingness",
            history_snapshot_ids=[
                newer["snapshot_id"],
                older["snapshot_id"],
                newer["snapshot_id"],
            ],
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            node_key="R",
            coordinate_key="willingness",
            history_snapshot_ids=[
                older["snapshot_id"],
                newer["snapshot_id"],
            ],
        )
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(
            first["history_snapshot_ids"],
            [older["snapshot_id"], newer["snapshot_id"]],
        )
        self.assertEqual(first["floor_level"], 4)

    def test_legacy_and_r6_history_are_preserved_without_reinterpretation(self):
        legacy = self.snapshot(
            "legacy",
            [self.coord(floor_value=3)],
            as_of_time="2026-09-16T12:00:00-05:00",
            architecture="MSC-MUAC-0.2",
            immutable=True,
        )
        r6 = self.snapshot(
            "r6",
            [self.coord(value=8, live_value=8, floor_value=None)],
            as_of_time="2026-09-17T12:00:00-05:00",
            architecture="MSC-MUAC-0.3_R6",
        )
        result = self.evaluate([r6, legacy])

        history = result["source_manifest"]["state_history"]
        self.assertEqual(history[0]["measurement_architecture"], "MSC-MUAC-0.2")
        self.assertEqual(history[1]["measurement_architecture"], "MSC-MUAC-0.3_R6")
        self.assertEqual(result["floor_level"], 3)
        self.assertFalse(result["snapshot_mutated"])
        self.assertFalse(result["metadata"]["historical_snapshot_rewritten"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        snap = self.snapshot(
            "tamper",
            [self.coord(floor_value=4)],
            as_of_time="2026-09-17T12:00:00-05:00",
        )
        kwargs = {
            "relation_id": self.relation_id,
            "node_key": "R",
            "coordinate_key": "willingness",
            "history_snapshot_ids": [snap["snapshot_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE structural_floor_level_evaluations
                SET floor_level_json='99'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("floor_level_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.engine.evaluate(**kwargs)

    def test_later_explicit_floor_creates_new_receipt_and_preserves_prior(self):
        first_snap = self.snapshot(
            "first-install",
            [self.coord(floor_value=3)],
            as_of_time="2026-09-16T12:00:00-05:00",
            immutable=True,
        )
        first = self.evaluate([first_snap])
        second_snap = self.snapshot(
            "second-install",
            [self.coord(floor_value=4)],
            as_of_time="2026-09-18T12:00:00-05:00",
            immutable=True,
        )
        second = self.evaluate([first_snap, second_snap])

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["floor_level"], 3)
        self.assertEqual(second["floor_level"], 4)
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_and_native_error_identity_are_stable(self):
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-023")
        self.assertIn("AUTH-023", AUTHORITY_LAWS)
        snap = self.snapshot(
            "authority",
            [self.coord(floor_value=4)],
            as_of_time="2026-09-17T12:00:00-05:00",
        )
        result = self.evaluate([snap])
        self.assertFalse(
            result["metadata"]["single_large_event_automatically_moves_floor"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_formal_selection"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_consent"]
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                node_key="",
                coordinate_key="",
                history_snapshot_ids=[],
            )


if __name__ == "__main__":
    unittest.main()
