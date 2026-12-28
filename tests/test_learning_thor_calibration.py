import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_calibration import (
    decode_learning_thor_calibration_state,
    decode_learning_thor_r6_measurement_calibration,
    materialize_learning_thor_calibration_candidate,
    materialize_learning_thor_r6_calibration_overlays,
)
from services.relational.msc_relational_calibration_overlay import (
    RelationalCalibrationOverlay,
)
from services.relational.msc_relational_calibration_registry import (
    RelationalCalibrationRegistry,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class LearningThorCalibrationAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )
        self.registry = RelationalCalibrationRegistry(self.store)
        self.overlay = RelationalCalibrationOverlay(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def binding(self):
        relation_id = self.relation["relation_id"]

        class Binding:
            @staticmethod
            def learning_thor_project_binding_for_job(job_id):
                if job_id != "job-learning-thor":
                    return None
                return {
                    "plan_id": "migration-test",
                    "relation_id": relation_id,
                    "bound": True,
                }

        return Binding()

    @staticmethod
    def calibration_data():
        return {
            "schema": "LT-GE-CALIBRATION-STATE-1.0",
            "status": "ACTIVE_VALIDATED_BASELINE_WITH_LIVE_VALIDATION_OVERLAY",
            "promotion_policy": (
                "PreviousValidatedCalibration -> FreshTimelineRecalibration -> "
                "DifferenceAudit -> HistoricalReplay -> ValidationDecision"
            ),
            "active_action_threshold_calibration": {
                "name": "Learning_Thor_RS_Action_Threshold_Calibration_v0.8.md",
                "file_id": "file-calibration-v08",
                "status": "VALIDATED_AND_PROMOTED",
                "version": "LT-RS-CAL-0.8",
                "semantic_schema": "LT-RS-ACTION-SEM-0.1",
                "timeline_horizon": "2026-09-12T15:57:00-05:00",
                "formal_wall": "Master Wall EOD v8",
                "includes_prior_layers": [
                    "v0.7 natural-mix directionality calibration",
                    "v0.8 level-achievement distribution",
                ],
            },
            "known_frontiers": {
                "S_current_requalified_frontier": "S1",
                "S_historical_demonstrated_frontier": "S5",
                "R_low_cost_calibration": ["R2", "R4"],
            },
            "validation": {
                "historical_replay": "PASS",
                "monotonic_S_lattice": "PASS",
                "promotion_status": "VALIDATED_AND_PROMOTED",
            },
            "write_rules": {
                "never_overwrite_previous_version": True,
                "promote_only_after_validation": True,
            },
            "calibration_version": "LT-RS-CAL-0.8",
            "calibration_horizon": "2026-09-12T15:57:00-05:00",
        }

    @staticmethod
    def current_heads_data():
        return {
            "schema": "LT-GE-CURRENT-HEADS-1.1",
            "as_of_local_date": "2026-09-24",
            "formal_eod_head": {
                "date": "2026-09-24",
                "measurement_architecture": "LT-MUAC-0.3_R6",
            },
            "mid_upper_calibration_head": {
                "version": "LT-MUAC-0.3_R6",
                "status": "ACTIVE_CANONICAL_OFFICIAL_MEASUREMENT_CUTOVER",
                "default_tolerance": (
                    "±5 descriptive mid/upper coordinates; "
                    "BehavioralSelection DC/REL/GI ±2, CH ±1; "
                    "evidence-hard FormalSelection/Enactment excluded"
                ),
                "supersedes_for_current_runtime": "LT-MUAC-0.2",
            },
            "upper_band_architecture_cutover": {
                "version": "LT-MUAC-0.3_R6",
                "effective_horizon": "2026-09-20T12:38:00-05:00",
                "historical_frozen_heads_mutated": False,
            },
            "current_live_state": {
                "upper_band_r6_schema": [
                    "Traffic",
                    "Availability",
                    "Openness",
                    "Willingness",
                    "BehavioralSelection",
                    "FormalSelection",
                ],
                "DC_obs10_R6": [5, 5, 4, 3, 4, 0],
                "REL_obs10_R6": [6, 5, 4, 3, 4, 0],
                "GI_obs10_R6": [7, 6, 6, 5, 4, 0],
                "CH_obs10_R6": [3, 3, 2, 1, 1, 0],
            },
        }

    def candidate(self, data, artifact_id, sha_char):
        return {
            "candidate_id": "candidate-" + artifact_id,
            "artifact_id": artifact_id,
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": "Growth Engine Runtime/State/source.json",
            "artifact_sha256": sha_char * 64,
            "status": "approved",
            "payload": {
                "schema": (
                    "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"
                ),
                "project_id": "learning-thor",
                "source_schema": data["schema"],
                "data": data,
            },
        }

    def test_promoted_legacy_calibration_imports_as_lineage_not_profile(self):
        decoded = decode_learning_thor_calibration_state(
            self.calibration_data()
        )
        self.assertTrue(decoded["legacy_promoted"])
        self.assertFalse(decoded["runnable_profile_complete"])

        result = materialize_learning_thor_calibration_candidate(
            self.candidate(
                self.calibration_data(),
                "artifact-calibration-state",
                "a",
            ),
            migration_store=self.binding(),
            calibration_registry=self.registry,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertFalse(result["runnable_profile_created"])
        self.assertIsNone(
            self.registry.current_profile(self.relation["relation_id"])
        )
        lineage = self.registry.source_calibrations(
            self.relation["relation_id"]
        )
        self.assertEqual(len(lineage), 1)
        self.assertEqual(lineage[0]["version"], "LT-RS-CAL-0.8")
        self.assertTrue(lineage[0]["legacy_promoted"])
        self.assertFalse(lineage[0]["runnable_profile_created"])
        self.assertIn(
            "complete numeric R1-R10 lattice",
            lineage[0]["payload"]["incomplete_profile_reason"],
        )

        again = materialize_learning_thor_calibration_candidate(
            self.candidate(
                self.calibration_data(),
                "artifact-calibration-state",
                "a",
            ),
            migration_store=self.binding(),
            calibration_registry=self.registry,
            actor="owner-admin",
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(
            len(
                self.registry.source_calibrations(
                    self.relation["relation_id"]
                )
            ),
            1,
        )

    def test_exact_r6_measurement_calibration_creates_native_overlays(self):
        decoded = decode_learning_thor_r6_measurement_calibration(
            self.current_heads_data()
        )
        self.assertEqual(decoded["overlay_count"], 24)
        result = materialize_learning_thor_r6_calibration_overlays(
            self.candidate(
                self.current_heads_data(),
                "artifact-current-heads",
                "b",
            ),
            migration_store=self.binding(),
            calibration_overlay=self.overlay,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertEqual(result["overlay_count_created"], 24)
        state = self.overlay.state(self.relation["relation_id"])
        self.assertEqual(len(state["overlays"]), 24)
        by_key = {
            (item["node_key"], item["coordinate_key"]): item
            for item in state["overlays"]
        }
        self.assertEqual(
            by_key[("DC", "behavioral_selection")][
                "calibration_tolerance"
            ],
            2.0,
        )
        self.assertEqual(
            by_key[("CH", "behavioral_selection")][
                "calibration_tolerance"
            ],
            1.0,
        )
        self.assertEqual(
            by_key[("REL", "formal_selection")][
                "calibration_tolerance"
            ],
            0.0,
        )
        self.assertTrue(
            by_key[("REL", "formal_selection")]["evidence_hard"]
        )
        self.assertEqual(
            self.store.state(
                self.relation["relation_id"]
            )["summary"]["snapshots"],
            0,
        )

        again = materialize_learning_thor_r6_calibration_overlays(
            self.candidate(
                self.current_heads_data(),
                "artifact-current-heads",
                "b",
            ),
            migration_store=self.binding(),
            calibration_overlay=self.overlay,
            actor="owner-admin",
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(again["overlay_count_created"], 0)
        self.assertEqual(
            len(self.overlay.state(self.relation["relation_id"])["overlays"]),
            24,
        )

    def test_changed_or_missing_r6_tolerance_contract_fails_closed(self):
        data = self.current_heads_data()
        data["mid_upper_calibration_head"]["default_tolerance"] = (
            "unknown tolerance policy"
        )
        with self.assertRaises(ValueError):
            decode_learning_thor_r6_measurement_calibration(data)


if __name__ == "__main__":
    unittest.main()
