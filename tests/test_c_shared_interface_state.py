import tempfile
import unittest
from pathlib import Path

from services.relational.msc_c_shared_interface_state import (
    AUTHORITY_LAWS,
    CSharedInterfaceStateEngine,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_shared_interface_ontology import (
    SharedInterfaceOntologyEngine,
)


class CSharedInterfaceStateEngineTests(unittest.TestCase):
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
        self.ontology = SharedInterfaceOntologyEngine(self.store)
        self.engine = CSharedInterfaceStateEngine(
            self.store,
            ontology_engine=self.ontology,
        )

    def tearDown(self):
        self.temp.cleanup()

    def c_event(
        self,
        suffix: str,
        *,
        relation_id: str | None = None,
        source_tier: str = "tier1",
        runtime_eligible: bool = True,
    ):
        return self.store.record_event(
            relation_id=relation_id or self.relation_id,
            source_kind="telegram",
            source_ref="c-state:" + suffix,
            source_revision_id="rev-1",
            evidence_unit_id="c-state-unit:" + suffix,
            event_time="2026-09-13T10:40:00-05:00",
            available_to_engine_at="2026-09-13T10:41:00-05:00",
            source_tier=source_tier,
            modality="message",
            summary="governed shared-interface evidence",
            runtime_eligible=runtime_eligible,
            channel="direct_dm",
            metadata={
                "c_interface_evidence": True,
                "c_interface_scope": "shared_dyad",
                "source_ontology": "Sept13-C_TE",
            },
        )

    def ontology_receipt(self, suffix: str = "ontology"):
        event = self.c_event(suffix)
        return self.ontology.evaluate(
            relation_id=self.relation_id,
            evidence_event_ids=[event["event_id"]],
        )

    def snapshot(
        self,
        suffix: str,
        *,
        relation_id: str | None = None,
        value=73,
        include_c: bool = True,
        snapshot_kind: str = "live",
        immutable: bool = False,
    ):
        coordinates = []
        if include_c:
            coordinates.append(
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": value,
                    "live_value": value if isinstance(value, (int, float)) else None,
                    "confidence": 0.91,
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
                    "value": "friendship-present",
                    "confidence": 0.8,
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
            note="C state fixture " + suffix,
        )

    def test_exact_c_coordinate_becomes_first_class_c_te_state_without_mutation(self):
        ontology = self.ontology_receipt("exact")
        snapshot = self.snapshot("exact", value=73)
        before = self.store.get_snapshot(snapshot["snapshot_id"])
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            ontology_evaluation_id=ontology["evaluation_id"],
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.get_snapshot(snapshot["snapshot_id"])

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["result_state"], "C_TE_EXACT_STATE_RESOLVED")
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(result["c_value"], 73)
        self.assertEqual(result["c_live_value"], 73)
        self.assertEqual(result["c_observability"], "known")
        self.assertEqual(result["state_lane"], "native_live_snapshot")
        self.assertEqual(before, after)
        self.assertFalse(result["snapshot_mutated"])
        self.assertFalse(result["coordinate_recalibrated"])
        self.assertTrue(result["verification"]["ok"])

    def test_missing_c_coordinate_is_unknown_not_zero(self):
        ontology = self.ontology_receipt("missing")
        snapshot = self.snapshot("missing", include_c=False)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            ontology_evaluation_id=ontology["evaluation_id"],
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(result["result_state"], "UNKNOWN_NO_C_COORDINATE")
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertIsNone(result["c_value"])
        self.assertIsNone(result["c_live_value"])
        self.assertTrue(result["metadata"]["missing_c_coordinate_is_unknown"])
        self.assertFalse(result["metadata"]["missing_c_coordinate_is_zero"])

    def test_historical_migration_snapshot_projects_explicitly_without_rewrite(self):
        ontology = self.ontology_receipt("historical")
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-historical-c",
            source_revision_id="a" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="FORMAL RECALCULATION",
            source_horizon="2025-10-20T19:05:00-05:00",
            source_local_date="2025-10-20",
            measurement_architecture="MSC-MUAC-0.3_R6",
            state_role="historical_recalculation",
            usable_as_current_seed=False,
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": 61,
                    "live_value": 61,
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
            ontology_evaluation_id=ontology["evaluation_id"],
            snapshot_id=snapshot_id,
        )
        after = self.store.get_snapshot(snapshot_id)

        self.assertEqual(
            result["state_lane"],
            "historical_migration_snapshot",
        )
        self.assertEqual(result["c_value"], 61)
        self.assertEqual(before, after)
        self.assertTrue(
            result["metadata"]["historical_projection_requires_explicit_receipt"]
        )
        self.assertFalse(result["metadata"]["historical_snapshot_rewritten"])
        self.assertFalse(result["metadata"]["old_snapshot_silently_reinterpreted"])

    def test_current_authoritative_migration_seed_lane_is_preserved(self):
        ontology = self.ontology_receipt("seed")
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-current-c",
            source_revision_id="b" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="OFFICIAL CURRENT LIVE MASTER WALL",
            source_horizon="2026-09-27T12:00:00-05:00",
            source_local_date="2026-09-27",
            measurement_architecture="MSC-MUAC-0.3_R6",
            state_role="current_authoritative_seed",
            usable_as_current_seed=True,
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": 82,
                    "live_value": 82,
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
            ontology_evaluation_id=ontology["evaluation_id"],
            snapshot_id=imported["snapshot_id"],
        )
        self.assertEqual(
            result["state_lane"],
            "migration_current_authoritative_seed",
        )
        self.assertEqual(result["c_value"], 82)

    def test_state_is_threshold_free_title_free_and_non_calibrating(self):
        ontology = self.ontology_receipt("authority")
        snapshot = self.snapshot("authority", value=88)
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            ontology_evaluation_id=ontology["evaluation_id"],
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.state(self.relation_id)
        metadata = result["metadata"]

        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertFalse(metadata["numeric_c_thresholds_defined_here"])
        self.assertFalse(metadata["numeric_c_recalibration_performed_here"])
        self.assertFalse(metadata["c_state_is_relationship_title"])
        self.assertFalse(metadata["relationship_title_is_c_state"])
        self.assertFalse(metadata["legacy_rel_off_severs_c_interface"])
        self.assertFalse(
            metadata["downstream_service_contraction_severs_c_interface"]
        )
        self.assertFalse(metadata["evaluation_mutates_formal_selection"])
        self.assertFalse(metadata["evaluation_mutates_enactment"])
        self.assertFalse(metadata["evaluation_mutates_gate_state"])
        self.assertFalse(metadata["evaluation_mutates_consent"])
        self.assertFalse(metadata["evaluation_mutates_calibration"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["snapshots"], after["snapshots"])

    def test_unresolved_ontology_receipt_is_rejected(self):
        unresolved = self.ontology.evaluate(relation_id=self.relation_id)
        snapshot = self.snapshot("unresolved")
        with self.assertRaisesRegex(ValueError, "requires resolved C_TE ontology"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                ontology_evaluation_id=unresolved["evaluation_id"],
                snapshot_id=snapshot["snapshot_id"],
            )

    def test_snapshot_or_ontology_cannot_cross_relation(self):
        ontology = self.ontology_receipt("cross")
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
                ontology_evaluation_id=ontology["evaluation_id"],
                snapshot_id=foreign_snapshot["snapshot_id"],
            )

        foreign_event = self.c_event(
            "foreign-ontology",
            relation_id=other["relation_id"],
        )
        foreign_ontology = self.ontology.evaluate(
            relation_id=other["relation_id"],
            evidence_event_ids=[foreign_event["event_id"]],
        )
        local_snapshot = self.snapshot("local")
        with self.assertRaisesRegex(ValueError, "does not belong to relation"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                ontology_evaluation_id=foreign_ontology["evaluation_id"],
                snapshot_id=local_snapshot["snapshot_id"],
            )

    def test_equivalent_projection_deduplicates_after_verification(self):
        ontology = self.ontology_receipt("dedupe")
        snapshot = self.snapshot("dedupe")
        kwargs = {
            "relation_id": self.relation_id,
            "ontology_evaluation_id": ontology["evaluation_id"],
            "snapshot_id": snapshot["snapshot_id"],
        }
        first = self.engine.evaluate(**kwargs)
        second = self.engine.evaluate(**kwargs)

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        ontology = self.ontology_receipt("tamper")
        snapshot = self.snapshot("tamper", value=70)
        kwargs = {
            "relation_id": self.relation_id,
            "ontology_evaluation_id": ontology["evaluation_id"],
            "snapshot_id": snapshot["snapshot_id"],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE c_shared_interface_state_evaluations
                SET c_value_json='999'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("c_value_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing state readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_snapshot_creates_new_receipt_without_invalidating_old(self):
        ontology = self.ontology_receipt("later")
        first_snapshot = self.snapshot("first", value=64)
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            ontology_evaluation_id=ontology["evaluation_id"],
            snapshot_id=first_snapshot["snapshot_id"],
        )
        second_snapshot = self.store.create_snapshot(
            relation_id=self.relation_id,
            snapshot_kind="post_event",
            as_of_time="2026-09-13T12:00:00-05:00",
            parent_snapshot_id=first_snapshot["snapshot_id"],
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": 67,
                    "live_value": 67,
                    "confidence": 0.93,
                    "observability": "known",
                    "source_type": "explicit",
                    "status": "active",
                }
            ],
            note="later explicit C state",
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            ontology_evaluation_id=ontology["evaluation_id"],
            snapshot_id=second_snapshot["snapshot_id"],
        )

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["c_value"], 64)
        self.assertEqual(second["c_value"], 67)
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])
        self.assertTrue(self.engine.verify_evaluation(second["evaluation_id"])["ok"])

    def test_tampered_ontology_receipt_blocks_state_projection(self):
        ontology = self.ontology_receipt("ontology-tamper")
        snapshot = self.snapshot("ontology-tamper")
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE shared_interface_ontology_evaluations
                SET evidence_count=77
                WHERE evaluation_id=?
                """,
                (ontology["evaluation_id"],),
            )
        with self.assertRaisesRegex(ValueError, "failed readback verification"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                ontology_evaluation_id=ontology["evaluation_id"],
                snapshot_id=snapshot["snapshot_id"],
            )

    def test_native_error_identity_is_stable(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                ontology_evaluation_id="",
                snapshot_id="",
            )


if __name__ == "__main__":
    unittest.main()
