import tempfile
import unittest
from pathlib import Path

from services.relational.msc_rel_r6_diagnostic import (
    AUTHORITY_LAWS,
    COORDINATE_KEYS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    R6_ARCHITECTURE,
    RELR6DiagnosticEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class RELR6DiagnosticEngineTests(unittest.TestCase):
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
        self.engine = RELR6DiagnosticEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def rel_r6_coordinates(
        values=(6, 5, 4, 3, 3, 0),
        *,
        status="active",
    ):
        items = []
        for key, value in zip(COORDINATE_KEYS, values):
            items.append(
                {
                    "node_key": "REL",
                    "coordinate_key": key,
                    "value": value,
                    "live_value": value,
                    "confidence": 0.94,
                    "observability": "known",
                    "source_type": (
                        "evidence_hard"
                        if key == "formal_selection" and value
                        else "explicit"
                    ),
                    "status": status,
                    "metadata": {
                        "legacy_vector_label": "REL_R6",
                        "numeric_mapping_guessed": False,
                    },
                }
            )
        return items

    @staticmethod
    def rel_legacy_coordinates(values=(6, 5, 4, 3, 0)):
        keys = (
            "traffic",
            "availability",
            "openness",
            "willingness",
            "selection",
        )
        return [
            {
                "node_key": "REL",
                "coordinate_key": key,
                "value": value,
                "live_value": value,
                "confidence": 1.0,
                "observability": "known",
                "source_type": "migration_frozen",
                "status": "historical_frozen",
                "metadata": {
                    "legacy_vector_label": "REL_obs10",
                    "numeric_mapping_guessed": False,
                },
            }
            for key, value in zip(keys, values)
        ]

    def snapshot(
        self,
        suffix: str,
        *,
        relation_id: str | None = None,
        values=(6, 5, 4, 3, 3, 0),
        include_rel: bool = True,
        partial: bool = False,
        snapshot_kind: str = "live",
        immutable: bool = False,
    ):
        if include_rel:
            coordinates = self.rel_r6_coordinates(values)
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
            measurement_architecture=R6_ARCHITECTURE,
            immutable=immutable,
            note="REL R6 diagnostic fixture " + suffix,
        )

    def test_exact_rel_r6_diagnostic_preserves_source_order_and_values(self):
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
            "REL_R6_EXACT_DIAGNOSTIC_RESOLVED",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(result["rel_vector"], [6, 5, 4, 3, 3, 0])
        self.assertEqual(
            list(result["rel_coordinates"].keys()),
            list(COORDINATE_KEYS),
        )
        self.assertEqual(before, after)
        self.assertFalse(result["snapshot_mutated"])
        self.assertFalse(result["snapshot_reinterpreted"])
        self.assertTrue(result["verification"]["ok"])

    def test_missing_rel_r6_vector_is_unknown_not_zero_vector(self):
        snapshot = self.snapshot("missing", include_rel=False)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(result["result_state"], "UNKNOWN_NO_REL_R6_VECTOR")
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["rel_vector"])
        self.assertEqual(result["rel_coordinates"], {})
        self.assertTrue(
            result["metadata"]["missing_rel_r6_vector_is_unknown"]
        )
        self.assertFalse(
            result["metadata"]["missing_rel_r6_vector_is_zero_vector"]
        )

    def test_partial_rel_r6_vector_fails_closed_as_unknown_partial_data(self):
        snapshot = self.snapshot("partial", partial=True)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(
            result["result_state"],
            "UNKNOWN_INCOMPLETE_REL_R6_VECTOR",
        )
        self.assertEqual(result["status"], "UNKNOWN_PARTIAL_DATA")
        self.assertIsNone(result["rel_vector"])
        self.assertEqual(len(result["rel_coordinates"]), 5)
        self.assertFalse(
            result["metadata"]["partial_rel_r6_vector_is_resolved"]
        )

    def test_legacy_rel_obs10_fails_closed_without_r6_reinterpretation(self):
        snapshot = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="migration",
            as_of_time="2026-09-18T18:28:00-05:00",
            coordinates=self.rel_legacy_coordinates(),
            measurement_architecture="MSC-MUAC-0.2",
            immutable=True,
            note="Legacy REL_obs10 fixture",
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
        self.assertIsNone(result["rel_vector"])
        self.assertEqual(
            list(result["rel_coordinates"].keys()),
            ["traffic", "availability", "openness", "willingness"],
        )
        source = result["source_manifest"]["snapshot"]
        self.assertIn("selection", source["rel_source_coordinates"])
        self.assertNotIn(
            "behavioral_selection",
            source["rel_source_coordinates"],
        )
        self.assertNotIn(
            "formal_selection",
            source["rel_source_coordinates"],
        )
        self.assertFalse(
            result["metadata"][
                "legacy_selection_reinterpreted_as_behavioral_selection"
            ]
        )
        self.assertFalse(
            result["metadata"][
                "legacy_selection_reinterpreted_as_formal_selection"
            ]
        )
        self.assertEqual(before, after)

    def test_historical_r6_migration_snapshot_projects_without_rewrite(self):
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-historical-dc-r6",
            source_revision_id="c" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="FORMAL RECALCULATION",
            source_horizon="2026-09-19T23:59:00-05:00",
            source_local_date="2026-09-19",
            measurement_architecture=R6_ARCHITECTURE,
            state_role="historical_recalculation",
            usable_as_current_seed=False,
            coordinates=self.rel_r6_coordinates(
                (4, 4, 3, 2, 3, 0),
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
        self.assertEqual(result["rel_vector"], [4, 4, 3, 2, 3, 0])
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

    def test_current_authoritative_r6_migration_seed_lane_is_preserved(self):
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-current-dc-r6",
            source_revision_id="d" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="OFFICIAL CURRENT LIVE MASTER WALL",
            source_horizon="2026-09-20T12:38:00-05:00",
            source_local_date="2026-09-20",
            measurement_architecture=R6_ARCHITECTURE,
            state_role="current_authoritative_seed",
            usable_as_current_seed=True,
            coordinates=self.rel_r6_coordinates((5, 5, 4, 3, 4, 0)),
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
        self.assertEqual(result["rel_vector"], [5, 5, 4, 3, 4, 0])

    def test_behavioral_selection_does_not_promote_formal_selection(self):
        snapshot = self.snapshot(
            "selection-boundary",
            values=(6, 5, 4, 3, 3, 0),
        )
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.state(self.relation_id)
        metadata = result["metadata"]

        self.assertEqual(
            metadata["primary_authority_law"],
            PRIMARY_AUTHORITY_LAW,
        )
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(
            metadata["coordinate_order"],
            list(COORDINATE_KEYS),
        )
        self.assertTrue(
            metadata[
                "behavioral_selection_distinct_from_formal_selection"
            ]
        )
        self.assertTrue(metadata["formal_selection_is_evidence_hard"])
        self.assertFalse(metadata["diagnostic_derives_formal_selection"])
        self.assertFalse(metadata["diagnostic_derives_behavioral_selection"])
        self.assertEqual(
            result["rel_coordinates"]["behavioral_selection"]["value"],
            4,
        )
        self.assertEqual(
            result["rel_coordinates"]["formal_selection"]["value"],
            0,
        )
        self.assertFalse(metadata["rel_r6_implies_partner_selection"])
        self.assertFalse(metadata["rel_r6_implies_relationship_title"])
        self.assertFalse(metadata["rel_r6_implies_enactment"])
        self.assertFalse(metadata["rel_r6_implies_consent"])
        self.assertFalse(metadata["rel_r6_implies_exclusivity"])
        self.assertFalse(metadata["rel_r6_implies_declared_partner_choice"])
        self.assertFalse(metadata["evaluation_mutates_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_behavioral_selection"])
        self.assertFalse(metadata["evaluation_mutates_enactment"])
        self.assertFalse(metadata["evaluation_mutates_gate_state"])
        self.assertFalse(metadata["evaluation_mutates_consent"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["snapshots"], after["snapshots"])

    def test_evidence_hard_formal_selection_is_preserved_not_derived(self):
        snapshot = self.snapshot(
            "formal-exact",
            values=(6, 6, 5, 4, 5, 1),
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        formal = result["rel_coordinates"]["formal_selection"]
        self.assertEqual(formal["value"], 1)
        self.assertEqual(formal["source_type"], "evidence_hard")
        self.assertEqual(formal["observability"], "known")
        projection = result["source_manifest"]["projection"]
        self.assertFalse(
            projection["behavioral_to_formal_selection_promotion_applied"]
        )
        self.assertFalse(projection["formal_selection_inference_applied"])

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
                UPDATE rel_r6_diagnostic_evaluations
                SET rel_vector_json='[999,5,4,3,3,0]'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("rel_vector_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "existing state readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_snapshot_creates_new_receipt_and_preserves_old(self):
        first_snapshot = self.snapshot(
            "history-a",
            values=(4, 4, 3, 2, 3, 0),
        )
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=first_snapshot["snapshot_id"],
        )
        second_snapshot = self.snapshot(
            "history-b",
            values=(6, 5, 4, 3, 3, 0),
            snapshot_kind="eod",
            immutable=True,
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=second_snapshot["snapshot_id"],
        )

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["rel_vector"], [4, 4, 3, 2, 3, 0])
        self.assertEqual(second["rel_vector"], [6, 5, 4, 3, 3, 0])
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
