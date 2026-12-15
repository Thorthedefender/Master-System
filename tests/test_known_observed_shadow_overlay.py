import tempfile
import unittest
from pathlib import Path

from services.relational.msc_known_observed_shadow_overlay import (
    AUTHORITY_LAWS,
    ERROR,
    OBSERVABILITY_ORDER,
    PRIMARY_AUTHORITY_LAW,
    KnownObservedShadowOverlayEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class KnownObservedShadowOverlayEngineTests(unittest.TestCase):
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
        self.engine = KnownObservedShadowOverlayEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def epistemic_coordinates():
        return [
            {
                "node_key": "C",
                "coordinate_key": "value",
                "value": 97,
                "live_value": 97,
                "confidence": 0.99,
                "observability": "known",
                "source_type": "explicit",
                "status": "active",
                "metadata": {"basis": "explicit durable connection"},
            },
            {
                "node_key": "F",
                "coordinate_key": "value",
                "value": 91,
                "live_value": 91,
                "confidence": 1.0,
                "observability": "observed",
                "source_type": "calibrated",
                "status": "active",
                "metadata": {"basis": "directly observed pattern"},
            },
            {
                "node_key": "I",
                "coordinate_key": "value",
                "value": 82,
                "live_value": 82,
                "confidence": 0.98,
                "observability": "shadow",
                "source_type": "derived",
                "status": "active",
                "metadata": {"basis": "supported but not directly exposed"},
            },
            {
                "node_key": "CP",
                "coordinate_key": "value",
                "value": 74,
                "live_value": 74,
                "confidence": 0.8,
                "observability": "unknown",
                "source_type": "derived",
                "status": "active",
                "metadata": {"basis": "coverage unresolved"},
            },
        ]

    def snapshot(
        self,
        suffix: str,
        *,
        relation_id: str | None = None,
        coordinates=None,
        snapshot_kind: str = "live",
        immutable: bool = False,
        measurement_architecture: str = "MSC-MUAC-0.3_R6",
    ):
        if coordinates is None:
            coordinates = self.epistemic_coordinates()
        return self.store.create_snapshot(
            relation_id=relation_id or self.relation_id,
            snapshot_kind=snapshot_kind,
            as_of_time="2026-09-20T12:38:00-05:00",
            coordinates=coordinates,
            measurement_architecture=measurement_architecture,
            immutable=immutable,
            note="Known/Observed/Shadow fixture " + suffix,
        )

    def test_exact_overlay_preserves_four_epistemic_tiers_and_records(self):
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
            "KNOWN_OBSERVED_SHADOW_OVERLAY_RESOLVED",
        )
        self.assertEqual(result["status"], "STATE_RESOLVED")
        self.assertEqual(
            result["tier_counts"],
            {"known": 1, "observed": 1, "shadow": 1, "unknown": 1},
        )
        self.assertEqual(
            list(result["tier_records"].keys()),
            list(OBSERVABILITY_ORDER),
        )
        self.assertEqual(
            result["tier_records"]["known"][0]["node_key"],
            "C",
        )
        self.assertEqual(
            result["tier_records"]["observed"][0]["node_key"],
            "F",
        )
        self.assertEqual(
            result["tier_records"]["shadow"][0]["node_key"],
            "I",
        )
        self.assertEqual(
            result["tier_records"]["unknown"][0]["node_key"],
            "CP",
        )
        self.assertEqual(before, after)
        self.assertFalse(result["snapshot_mutated"])
        self.assertFalse(result["snapshot_reinterpreted"])
        self.assertTrue(result["verification"]["ok"])

    def test_unknown_coordinate_is_distinct_from_missing_coverage(self):
        snapshot = self.snapshot(
            "unknown-only",
            coordinates=[
                {
                    "node_key": "C",
                    "coordinate_key": "value",
                    "value": 50,
                    "live_value": 50,
                    "confidence": 0.2,
                    "observability": "unknown",
                    "source_type": "derived",
                    "status": "active",
                }
            ],
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(
            result["result_state"],
            "KNOWN_OBSERVED_SHADOW_OVERLAY_RESOLVED",
        )
        self.assertEqual(result["tier_counts"]["unknown"], 1)
        self.assertEqual(
            result["source_manifest"]["projection"]["coverage_total"],
            1,
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "unknown_mapped_to_shadow"
            ]
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "missing_mapped_to_unknown_coordinate"
            ]
        )

    def test_empty_evidence_stack_is_unknown_not_negative_evidence(self):
        snapshot = self.snapshot(
            "empty",
            coordinates=[],
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_EVIDENCE_STACK",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            result["tier_counts"],
            {"known": 0, "observed": 0, "shadow": 0, "unknown": 0},
        )
        self.assertFalse(
            result["metadata"]["missing_observation_is_negative_evidence"]
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "negative_evidence_inferred_from_missing"
            ]
        )

    def test_high_confidence_does_not_promote_observed_or_shadow(self):
        snapshot = self.snapshot(
            "confidence-no-promotion",
            coordinates=[
                {
                    "node_key": "F",
                    "coordinate_key": "value",
                    "value": 90,
                    "live_value": 90,
                    "confidence": 1.0,
                    "observability": "observed",
                    "source_type": "explicit",
                    "status": "active",
                },
                {
                    "node_key": "I",
                    "coordinate_key": "value",
                    "value": 85,
                    "live_value": 85,
                    "confidence": 1.0,
                    "observability": "shadow",
                    "source_type": "derived",
                    "status": "active",
                },
            ],
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )

        self.assertEqual(result["tier_counts"]["known"], 0)
        self.assertEqual(result["tier_counts"]["observed"], 1)
        self.assertEqual(result["tier_counts"]["shadow"], 1)
        self.assertFalse(
            result["metadata"]["confidence_promotes_observability_tier"]
        )
        self.assertFalse(
            result["source_manifest"]["projection"][
                "confidence_based_promotion_applied"
            ]
        )

    def test_overlay_cannot_override_formal_enactment_gate_or_consent(self):
        coordinates = self.epistemic_coordinates()
        coordinates.extend(
            [
                {
                    "node_key": "REL",
                    "coordinate_key": "formal_selection",
                    "value": 1,
                    "live_value": 1,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "evidence_hard",
                    "status": "active",
                },
                {
                    "node_key": "E",
                    "coordinate_key": "rel",
                    "value": 1,
                    "live_value": 1,
                    "confidence": 1.0,
                    "observability": "known",
                    "source_type": "evidence_hard",
                    "status": "active",
                },
            ]
        )
        snapshot = self.snapshot("authority", coordinates=coordinates)
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.state(self.relation_id)
        metadata = result["metadata"]

        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertFalse(
            metadata["observability_tier_overrides_formal_selection"]
        )
        self.assertFalse(metadata["observability_tier_overrides_enactment"])
        self.assertFalse(metadata["observability_tier_overrides_gate_state"])
        self.assertFalse(metadata["observability_tier_overrides_consent"])
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["formal_selection_inference_applied"])
        self.assertFalse(projection["enactment_inference_applied"])
        self.assertFalse(projection["gate_inference_applied"])
        self.assertFalse(projection["consent_inference_applied"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertEqual(before["snapshots"], after["snapshots"])

    def test_legacy_snapshot_observability_projects_without_schema_reinterpretation(self):
        snapshot = self.snapshot(
            "legacy",
            coordinates=[
                {
                    "node_key": "REL",
                    "coordinate_key": "selection",
                    "value": 3,
                    "live_value": 3,
                    "confidence": 1.0,
                    "observability": "observed",
                    "source_type": "migration_frozen",
                    "status": "historical_frozen",
                },
                {
                    "node_key": "CH",
                    "coordinate_key": "selection",
                    "value": 1,
                    "live_value": 1,
                    "confidence": 0.7,
                    "observability": "shadow",
                    "source_type": "migration_frozen",
                    "status": "historical_frozen",
                },
            ],
            measurement_architecture="MSC-MUAC-0.2",
            snapshot_kind="migration",
            immutable=True,
        )
        before = self.store.get_snapshot(snapshot["snapshot_id"])
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=snapshot["snapshot_id"],
        )
        after = self.store.get_snapshot(snapshot["snapshot_id"])

        self.assertEqual(result["tier_counts"]["observed"], 1)
        self.assertEqual(result["tier_counts"]["shadow"], 1)
        self.assertEqual(
            result["source_manifest"]["snapshot"][
                "measurement_architecture"
            ],
            "MSC-MUAC-0.2",
        )
        self.assertFalse(
            result["metadata"]["old_snapshot_silently_reinterpreted"]
        )
        self.assertEqual(before, after)

    def test_historical_migration_snapshot_projects_without_rewrite(self):
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-historical-kos-overlay",
            source_revision_id="3" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="FORMAL RECALCULATION",
            source_horizon="2026-09-19T23:59:00-05:00",
            source_local_date="2026-09-19",
            measurement_architecture="MSC-MUAC-0.3_R6",
            state_role="historical_recalculation",
            usable_as_current_seed=False,
            coordinates=self.epistemic_coordinates(),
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
        self.assertEqual(result["tier_counts"]["known"], 1)
        self.assertEqual(result["tier_counts"]["observed"], 1)
        self.assertEqual(result["tier_counts"]["shadow"], 1)
        self.assertEqual(result["tier_counts"]["unknown"], 1)
        self.assertEqual(before, after)
        self.assertTrue(
            result["metadata"][
                "historical_projection_requires_explicit_receipt"
            ]
        )
        self.assertFalse(
            result["metadata"]["historical_snapshot_rewritten"]
        )

    def test_current_authoritative_seed_lane_is_preserved(self):
        imported = self.store.import_migration_wall_snapshot(
            relation_id=self.relation_id,
            source_ref="artifact-current-kos-overlay",
            source_revision_id="4" * 64,
            source_kind="learning_thor_wall_or_recalculation",
            source_status="OFFICIAL CURRENT LIVE MASTER WALL",
            source_horizon="2026-09-20T12:38:00-05:00",
            source_local_date="2026-09-20",
            measurement_architecture="MSC-MUAC-0.3_R6",
            state_role="current_authoritative_seed",
            usable_as_current_seed=True,
            coordinates=self.epistemic_coordinates(),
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
        self.assertEqual(
            result["source_manifest"]["projection"]["coverage_total"],
            4,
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
                UPDATE known_observed_shadow_evaluations
                SET tier_counts_json='{"known":999,"observed":1,"shadow":1,"unknown":1}'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("tier_counts_mismatch", verification["errors"])
        with self.assertRaisesRegex(
            RuntimeError,
            "existing state readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_snapshot_creates_new_receipt_and_preserves_old(self):
        first_snapshot = self.snapshot(
            "history-a",
            coordinates=self.epistemic_coordinates()[:2],
        )
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=first_snapshot["snapshot_id"],
        )
        second_snapshot = self.snapshot(
            "history-b",
            coordinates=self.epistemic_coordinates(),
            snapshot_kind="eod",
            immutable=True,
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            snapshot_id=second_snapshot["snapshot_id"],
        )

        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(
            first["tier_counts"],
            {"known": 1, "observed": 1, "shadow": 0, "unknown": 0},
        )
        self.assertEqual(
            second["tier_counts"],
            {"known": 1, "observed": 1, "shadow": 1, "unknown": 1},
        )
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
