import tempfile
import unittest
from pathlib import Path

from services.relational.msc_behavioral_selection_coordinate import (
    AUTHORITY_LAWS,
    COORDINATE_KEY,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    R6_ARCHITECTURE,
    UPPER_BAND_NODES,
    BehavioralSelectionCoordinateEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class BehavioralSelectionCoordinateEngineTests(unittest.TestCase):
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
        self.engine = BehavioralSelectionCoordinateEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def upper_band_coordinates(
        behavioral=(4, 3, 4, 1),
        formal=(0, 0, 0, 0),
        *,
        status="active",
    ):
        items = []
        for node, behavioral_value, formal_value in zip(
            UPPER_BAND_NODES,
            behavioral,
            formal,
        ):
            items.append(
                {
                    "node_key": node,
                    "coordinate_key": "behavioral_selection",
                    "value": behavioral_value,
                    "live_value": behavioral_value,
                    "confidence": 0.94,
                    "observability": "known",
                    "source_type": "explicit",
                    "status": status,
                    "metadata": {
                        "cutover": "2026-09-20",
                        "actor_directionality_evidence": True,
                        "numeric_mapping_guessed": False,
                    },
                }
            )
            items.append(
                {
                    "node_key": node,
                    "coordinate_key": "formal_selection",
                    "value": formal_value,
                    "live_value": formal_value,
                    "confidence": 1.0 if formal_value else 0.94,
                    "observability": "known",
                    "source_type": (
                        "evidence_hard" if formal_value else "explicit"
                    ),
                    "status": status,
                    "metadata": {
                        "cutover": "2026-09-20",
                        "evidence_hard": bool(formal_value),
                        "numeric_mapping_guessed": False,
                    },
                }
            )
        return items

    @staticmethod
    def legacy_upper_selection(values=(4, 3, 4, 1)):
        return [
            {
                "node_key": node,
                "coordinate_key": "selection",
                "value": value,
                "live_value": value,
                "confidence": 1.0,
                "observability": "known",
                "source_type": "migration_frozen",
                "status": "historical_frozen",
                "metadata": {
                    "legacy_vector_label": node + "_obs10",
                    "numeric_mapping_guessed": False,
                },
            }
            for node, value in zip(UPPER_BAND_NODES, values)
        ]

    @staticmethod
    def r_s_coordinates():
        items = []
        keys = (
            "traffic",
            "availability",
            "openness",
            "willingness",
            "selection",
        )
        for node, values in (
            ("R", (53, 21, 18, 12, 3)),
            ("S", (15, 9, 8, 4, 1)),
        ):
            for key, value in zip(keys, values):
                items.append(
                    {
                        "node_key": node,
                        "coordinate_key": key,
                        "value": value,
                        "live_value": value,
                        "confidence": 0.9,
                        "observability": "known",
                        "source_type": "explicit",
                        "status": "active",
                    }
                )
        return items

    def snapshot(
        self,
        suffix: str,
        *,
        relation_id: str | None = None,
        behavioral=(4, 3, 4, 1),
        formal=(0, 0, 0, 0),
        include_behavioral: bool = True,
        partial: bool = False,
        include_r_s: bool = False,
        snapshot_kind: str = "live",
        immutable: bool = False,
    ):
        coordinates = []
        if include_behavioral:
            coordinates = self.upper_band_coordinates(
                behavioral,
                formal,
            )
            if partial:
                coordinates = [
                    item
                    for item in coordinates
                    if not (
                        item["node_key"] == "CH"
                        and item["coordinate_key"] == COORDINATE_KEY
                    )
                ]
        else:
            coordinates = [
                {
                    "node_key": node,
                    "coordinate_key": "formal_selection",
                    "value": value,
                    "live_value": value,
                    "confidence": 0.94,
                    "observability": "known",
                    "source_type": "explicit",
                    "status": "active",
                }
                for node, value in zip(UPPER_BAND_NODES, formal)
            ]
        if include_r_s:
            coordinates.extend(self.r_s_coordinates())
        return self.store.create_snapshot(
            relation_id=relation_id or self.relation_id,
            snapshot_kind=snapshot_kind,
            as_of_time="2026-09-20T12:38:00-05:00",
            coordinates=coordinates,
            measurement_architecture=R6_ARCHITECTURE,
            immutable=immutable,
            note="BehavioralSelection fixture " + suffix,
        )

    def test_exact_coordinate_slice_preserves_node_order_and_values(self):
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
            "BEHAVIORAL_SELECTION_COORDINATE_RESOLVED",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(result["coordinate_values"], [4, 3, 4, 1])
        self.assertEqual(
            list(result["coordinate_records"].keys()),
            list(UPPER_BAND_NODES),
        )
        self.assertEqual(
            [
                result["coordinate_records"][node]["coordinate_key"]
                for node in UPPER_BAND_NODES
            ],
            [COORDINATE_KEY] * 4,
        )
        self.assertEqual(before, after)
        self.assertFalse(result["snapshot_mutated"])
        self.assertFalse(result["snapshot_reinterpreted"])
        self.assertTrue(result["verification"]["ok"])

    def test_missing_coordinate_is_unknown_not_zero(self):
        snapshot = self.snapshot(
            "missing",
            include_behavioral=False,
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_BEHAVIORAL_SELECTION_COORDINATE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["coordinate_values"])
        self.assertEqual(result["coordinate_records"], {})

    def test_partial_coordinate_slice_fails_closed(self):
        snapshot = self.snapshot("partial", partial=True)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(
            result["result_state"],
            "UNKNOWN_INCOMPLETE_BEHAVIORAL_SELECTION_COORDINATE",
        )
        self.assertEqual(result["status"], "UNKNOWN_PARTIAL_DATA")
        self.assertIsNone(result["coordinate_values"])
        self.assertEqual(
            list(result["coordinate_records"].keys()),
            ["DC", "REL", "GI"],
        )

    def test_legacy_selection_is_not_reinterpreted_as_behavioral_selection(self):
        snapshot = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="migration",
            as_of_time="2026-09-18T18:28:00-05:00",
            coordinates=self.legacy_upper_selection(),
            measurement_architecture="MSC-MUAC-0.2",
            immutable=True,
            note="Legacy upper-band selection fixture",
        )
        before = self.store.get_snapshot(snapshot["snapshot_id"])
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.get_snapshot(snapshot["snapshot_id"])

        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NON_R6_ARCHITECTURE",
        )
        self.assertEqual(result["status"], "UNKNOWN_ARCHITECTURE")
        self.assertIsNone(result["coordinate_values"])
        self.assertEqual(result["coordinate_records"], {})
        source = result["source_manifest"]["snapshot"]
        self.assertEqual(
            list(source["legacy_upper_selection_source_records"].keys()),
            list(UPPER_BAND_NODES),
        )
        self.assertFalse(
            result["metadata"][
                "legacy_selection_reinterpreted_as_behavioral_selection"
            ]
        )
        self.assertEqual(before, after)

    def test_historical_r6_migration_snapshot_projects_without_rewrite(self):
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-historical-r6-behavioral-selection",
            source_revision_id="e" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="FORMAL RECALCULATION",
            source_horizon="2026-09-19T23:59:00-05:00",
            source_local_date="2026-09-19",
            measurement_architecture=R6_ARCHITECTURE,
            state_role="historical_recalculation",
            usable_as_current_seed=False,
            coordinates=self.upper_band_coordinates(
                behavioral=(3, 2, 3, 1),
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
        self.assertEqual(result["coordinate_values"], [3, 2, 3, 1])
        self.assertEqual(before, after)
        self.assertTrue(
            result["metadata"][
                "historical_projection_requires_explicit_receipt"
            ]
        )
        self.assertFalse(
            result["metadata"]["historical_snapshot_rewritten"]
        )
        self.assertFalse(
            result["metadata"]["old_snapshot_silently_reinterpreted"]
        )

    def test_current_authoritative_r6_seed_preserves_exact_cutover_values(self):
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-current-r6-behavioral-selection",
            source_revision_id="f" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="OFFICIAL CURRENT LIVE MASTER WALL",
            source_horizon="2026-09-20T12:38:00-05:00",
            source_local_date="2026-09-20",
            measurement_architecture=R6_ARCHITECTURE,
            state_role="current_authoritative_seed",
            usable_as_current_seed=True,
            coordinates=self.upper_band_coordinates(),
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
        self.assertEqual(result["coordinate_values"], [4, 3, 4, 1])

    def test_behavioral_selection_never_promotes_formal_or_other_authorities(self):
        snapshot = self.snapshot(
            "authority",
            behavioral=(5, 4, 5, 2),
            formal=(0, 1, 0, 0),
        )
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.state(self.relation_id)
        metadata = result["metadata"]

        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertTrue(
            metadata["behavioral_selection_distinct_from_formal_selection"]
        )
        self.assertFalse(metadata["behavioral_selection_is_evidence_hard"])
        self.assertTrue(metadata["formal_selection_is_evidence_hard"])
        self.assertFalse(metadata["behavioral_selection_promotes_formal_selection"])
        self.assertFalse(metadata["behavioral_selection_implies_partner_selection"])
        self.assertFalse(metadata["behavioral_selection_implies_relationship_title"])
        self.assertFalse(metadata["behavioral_selection_implies_exclusivity"])
        self.assertFalse(metadata["behavioral_selection_implies_enactment"])
        self.assertFalse(metadata["behavioral_selection_implies_consent"])
        formal = result["source_manifest"]["projection"][
            "formal_selection_records_observed"
        ]
        self.assertEqual(formal["REL"]["value"], 1)
        self.assertEqual(formal["REL"]["source_type"], "evidence_hard")
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["snapshots"], after["snapshots"])

    def test_r_s_selection_and_action_semantics_do_not_infer_coordinate(self):
        snapshot = self.snapshot(
            "no-cross-inference",
            include_behavioral=False,
            include_r_s=True,
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_BEHAVIORAL_SELECTION_COORDINATE",
        )
        self.assertFalse(
            result["metadata"][
                "r_or_s_selection_reinterpreted_as_behavioral_selection"
            ]
        )
        self.assertFalse(
            result["metadata"]["action_rung_reinterpreted_as_behavioral_selection"]
        )
        self.assertFalse(
            result["metadata"]["receive_reinterpreted_as_behavioral_selection"]
        )
        self.assertFalse(
            result["metadata"]["reciprocity_reinterpreted_as_behavioral_selection"]
        )
        self.assertFalse(
            result["metadata"]["coordinate_recomputed_from_action_sensor"]
        )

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
                UPDATE behavioral_selection_coordinate_evaluations
                SET coordinate_values_json='[999,3,4,1]'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("coordinate_values_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "existing state readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_snapshot_creates_new_receipt_and_preserves_old(self):
        first_snapshot = self.snapshot(
            "history-a",
            behavioral=(3, 2, 3, 1),
        )
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=first_snapshot["snapshot_id"],
        )
        second_snapshot = self.snapshot(
            "history-b",
            behavioral=(4, 3, 4, 1),
            snapshot_kind="eod",
            immutable=True,
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=second_snapshot["snapshot_id"],
        )

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["coordinate_values"], [3, 2, 3, 1])
        self.assertEqual(second["coordinate_values"], [4, 3, 4, 1])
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
