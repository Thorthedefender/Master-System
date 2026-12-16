import tempfile
import unittest
from pathlib import Path

from services.relational.msc_floor_confidence import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    FloorConfidenceEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class FloorConfidenceEngineTests(unittest.TestCase):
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
        self.engine = FloorConfidenceEngine(self.store)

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
        metadata=None,
    ):
        return {
            "node_key": node,
            "coordinate_key": key,
            "value": value,
            "live_value": live_value,
            "floor_value": floor_value,
            "confidence": 0.8,
            "observability": "observed",
            "source_type": "calibrated",
            "status": "active",
            "floor_confidence": floor_confidence,
            "metadata": metadata or {"fixture": "floor-confidence"},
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
            note="Floor confidence fixture " + suffix,
        )

    def evaluate(self, snapshots, *, node="R", coordinate="willingness"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            node_key=node,
            coordinate_key=coordinate,
            history_snapshot_ids=[item["snapshot_id"] for item in snapshots],
        )

    def test_explicit_confidence_for_installed_floor_resolves(self):
        snap = self.snapshot(
            "installed",
            [
                self.coord(
                    floor_value=4,
                    floor_confidence=0.65,
                )
            ],
            as_of_time="2026-09-17T18:00:00-05:00",
            kind="eod",
            immutable=True,
        )
        before = self.store.state(self.relation_id)
        result = self.evaluate([snap])
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["installed_floor"], 4)
        self.assertEqual(result["floor_confidence"], 0.65)
        self.assertEqual(result["result_state"], "FLOOR_CONFIDENCE_RESOLVED")
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_cross_day_confidence_can_strengthen_without_floor_delta(self):
        installed = self.snapshot(
            "installed-low-confidence",
            [self.coord(floor_value=4, floor_confidence=0.45)],
            as_of_time="2026-09-18T18:00:00-05:00",
            kind="eod",
            immutable=True,
        )
        cross_day = self.snapshot(
            "cross-day-durability",
            [
                self.coord(
                    value=5,
                    live_value=5,
                    floor_value=None,
                    floor_confidence=0.55,
                    metadata={
                        "cross_day_direct_return": True,
                        "durability": "strengthened",
                        "floor_delta": 0,
                    },
                )
            ],
            as_of_time="2026-09-19T08:30:00-05:00",
        )
        result = self.evaluate([installed, cross_day])

        self.assertEqual(result["installed_floor"], 4)
        self.assertEqual(result["floor_confidence"], 0.55)
        projection = result["source_manifest"]["projection"]
        self.assertTrue(
            projection["same_floor_confidence_can_update_without_floor_delta"]
        )
        self.assertFalse(projection["floor_level_movement_applied"])
        self.assertEqual(
            result["confidence_snapshot_id"],
            cross_day["snapshot_id"],
        )

    def test_new_floor_resets_prior_floor_confidence(self):
        old_floor = self.snapshot(
            "old-floor",
            [self.coord(floor_value=4, floor_confidence=0.8)],
            as_of_time="2026-09-17T18:00:00-05:00",
            kind="eod",
            immutable=True,
        )
        new_floor = self.snapshot(
            "new-floor",
            [self.coord(floor_value=5, floor_confidence=None)],
            as_of_time="2026-09-20T18:00:00-05:00",
            kind="eod",
            immutable=True,
        )
        result = self.evaluate([old_floor, new_floor])

        self.assertEqual(result["installed_floor"], 5)
        self.assertIsNone(result["floor_confidence"])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_FLOOR_CONFIDENCE",
        )
        self.assertEqual(
            result["floor_snapshot_id"],
            new_floor["snapshot_id"],
        )
        self.assertIsNone(result["confidence_snapshot_id"])

    def test_new_floor_with_explicit_confidence_resolves_new_lineage(self):
        old_floor = self.snapshot(
            "old",
            [self.coord(floor_value=4, floor_confidence=0.8)],
            as_of_time="2026-09-17T18:00:00-05:00",
        )
        new_floor = self.snapshot(
            "new",
            [self.coord(floor_value=5, floor_confidence=0.3)],
            as_of_time="2026-09-20T18:00:00-05:00",
        )
        result = self.evaluate([old_floor, new_floor])

        self.assertEqual(result["installed_floor"], 5)
        self.assertEqual(result["floor_confidence"], 0.3)
        self.assertEqual(result["result_state"], "FLOOR_CONFIDENCE_RESOLVED")
        self.assertEqual(
            result["confidence_snapshot_id"],
            new_floor["snapshot_id"],
        )

    def test_empty_history_is_unknown_without_floor(self):
        result = self.evaluate([])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_INSTALLED_STRUCTURAL_FLOOR",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["installed_floor"])
        self.assertIsNone(result["floor_confidence"])

    def test_installed_floor_without_confidence_is_unknown_confidence(self):
        snap = self.snapshot(
            "floor-only",
            [self.coord(floor_value=4, floor_confidence=None)],
            as_of_time="2026-09-17T18:00:00-05:00",
        )
        result = self.evaluate([snap])
        self.assertEqual(result["installed_floor"], 4)
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_FLOOR_CONFIDENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_confidence_before_any_floor_is_unbound_and_not_carried(self):
        unbound = self.snapshot(
            "unbound",
            [self.coord(floor_value=None, floor_confidence=0.9)],
            as_of_time="2026-09-16T18:00:00-05:00",
        )
        installed = self.snapshot(
            "later-floor",
            [self.coord(floor_value=4, floor_confidence=None)],
            as_of_time="2026-09-17T18:00:00-05:00",
        )
        result = self.evaluate([unbound, installed])

        self.assertEqual(result["installed_floor"], 4)
        self.assertIsNone(result["floor_confidence"])
        self.assertEqual(
            result["source_manifest"]["projection"][
                "unbound_confidence_record_count"
            ],
            1,
        )

    def test_same_day_excursion_does_not_infer_missing_confidence(self):
        installed = self.snapshot(
            "installed",
            [self.coord(floor_value=4, floor_confidence=None)],
            as_of_time="2026-09-17T08:00:00-05:00",
        )
        excursion = self.snapshot(
            "excursion",
            [
                self.coord(
                    value=9,
                    live_value=9,
                    floor_value=None,
                    floor_confidence=None,
                    metadata={
                        "single_large_event": True,
                        "same_day_excursion": True,
                    },
                )
            ],
            as_of_time="2026-09-17T16:18:00-05:00",
        )
        result = self.evaluate([installed, excursion])

        self.assertIsNone(result["floor_confidence"])
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["live_value_used_to_infer_confidence"])
        self.assertFalse(
            projection["same_day_excursion_used_to_infer_confidence"]
        )
        self.assertFalse(projection["single_event_used_to_infer_confidence"])

    def test_settlement_density_does_not_infer_floor_confidence(self):
        installed = self.snapshot(
            "installed-density",
            [self.coord(floor_value=4, floor_confidence=None)],
            as_of_time="2026-09-17T08:00:00-05:00",
        )
        dense = self.snapshot(
            "dense",
            [
                self.coord(
                    floor_value=None,
                    floor_confidence=None,
                    metadata={
                        "settlement_density": "HIGH",
                        "floor_delta": 0,
                    },
                )
            ],
            as_of_time="2026-09-17T16:18:00-05:00",
        )
        result = self.evaluate([installed, dense])

        self.assertIsNone(result["floor_confidence"])
        self.assertFalse(
            result["source_manifest"]["projection"][
                "settlement_density_used_to_infer_confidence"
            ]
        )
        self.assertFalse(
            result["metadata"]["settlement_density_automatically_moves_floor"]
        )

    def test_projection_is_target_coordinate_specific(self):
        snap = self.snapshot(
            "multi-coordinate",
            [
                self.coord(
                    key="willingness",
                    floor_value=4,
                    floor_confidence=0.7,
                ),
                self.coord(
                    key="traffic",
                    value=8,
                    live_value=8,
                    floor_value=6,
                    floor_confidence=0.5,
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

        self.assertEqual(willingness["installed_floor"], 4)
        self.assertEqual(willingness["floor_confidence"], 0.7)
        self.assertEqual(traffic["installed_floor"], 6)
        self.assertEqual(traffic["floor_confidence"], 0.5)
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
            [self.coord(floor_value=4, floor_confidence=0.6)],
            relation_id=other["relation_id"],
            as_of_time="2026-09-17T12:00:00-05:00",
        )
        with self.assertRaisesRegex(ValueError, "snapshot does not belong"):
            self.evaluate([foreign])

    def test_duplicate_and_reordered_history_deduplicates(self):
        older = self.snapshot(
            "older",
            [self.coord(floor_value=4, floor_confidence=0.4)],
            as_of_time="2026-09-18T12:00:00-05:00",
        )
        newer = self.snapshot(
            "newer",
            [
                self.coord(
                    floor_value=None,
                    floor_confidence=0.6,
                    metadata={"cross_day_recurrence": True},
                )
            ],
            as_of_time="2026-09-19T12:00:00-05:00",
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
        self.assertEqual(first["floor_confidence"], 0.6)
        self.assertEqual(
            first["history_snapshot_ids"],
            [older["snapshot_id"], newer["snapshot_id"]],
        )

    def test_legacy_and_r6_history_are_preserved_without_reinterpretation(self):
        legacy = self.snapshot(
            "legacy",
            [self.coord(floor_value=4, floor_confidence=0.35)],
            as_of_time="2026-09-18T12:00:00-05:00",
            architecture="MSC-MUAC-0.2",
            immutable=True,
        )
        r6 = self.snapshot(
            "r6",
            [
                self.coord(
                    floor_value=None,
                    floor_confidence=0.55,
                    metadata={"cross_day_durability": True},
                )
            ],
            as_of_time="2026-09-19T12:00:00-05:00",
            architecture="MSC-MUAC-0.3_R6",
        )
        result = self.evaluate([r6, legacy])
        history = result["source_manifest"]["state_history"]

        self.assertEqual(history[0]["measurement_architecture"], "MSC-MUAC-0.2")
        self.assertEqual(history[1]["measurement_architecture"], "MSC-MUAC-0.3_R6")
        self.assertEqual(result["installed_floor"], 4)
        self.assertEqual(result["floor_confidence"], 0.55)
        self.assertFalse(result["snapshot_mutated"])
        self.assertFalse(result["metadata"]["historical_snapshot_rewritten"])

    def test_invalid_explicit_confidence_fails_closed(self):
        snap = self.snapshot(
            "invalid-confidence",
            [self.coord(floor_value=4, floor_confidence=1.5)],
            as_of_time="2026-09-17T12:00:00-05:00",
        )
        with self.assertRaisesRegex(ValueError, "within 0..1"):
            self.evaluate([snap])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        snap = self.snapshot(
            "tamper",
            [self.coord(floor_value=4, floor_confidence=0.6)],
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
                UPDATE floor_confidence_evaluations
                SET floor_confidence_json='0.99'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("floor_confidence_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.engine.evaluate(**kwargs)

    def test_later_confidence_creates_new_receipt_and_prior_remains_verifiable(self):
        installed = self.snapshot(
            "first-confidence",
            [self.coord(floor_value=4, floor_confidence=0.4)],
            as_of_time="2026-09-18T12:00:00-05:00",
            immutable=True,
        )
        first = self.evaluate([installed])
        later = self.snapshot(
            "later-confidence",
            [
                self.coord(
                    floor_value=None,
                    floor_confidence=0.6,
                    metadata={"cross_day_recurrence": True},
                )
            ],
            as_of_time="2026-09-19T12:00:00-05:00",
        )
        second = self.evaluate([installed, later])

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["floor_confidence"], 0.4)
        self.assertEqual(second["floor_confidence"], 0.6)
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_authority_and_native_error_identity_are_stable(self):
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-023")
        self.assertIn("AUTH-021", AUTHORITY_LAWS)
        self.assertIn("AUTH-023", AUTHORITY_LAWS)
        snap = self.snapshot(
            "authority",
            [self.coord(floor_value=4, floor_confidence=0.6)],
            as_of_time="2026-09-17T12:00:00-05:00",
        )
        result = self.evaluate([snap])
        self.assertFalse(
            result["metadata"]["floor_confidence_automatically_moves_floor"]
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
