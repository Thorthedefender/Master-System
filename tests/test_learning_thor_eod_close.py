import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_eod_close import (
    SOURCE_SCHEMA,
    decode_learning_thor_eod_close,
    materialize_learning_thor_eod_close,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_eod import RelationalEODCoordinator
from services.relational.msc_relational_runtime import (
    RelationalRuntimeController,
)


class LearningThorEODCloseAdapterTests(unittest.TestCase):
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
        self.runtime = RelationalRuntimeController(self.store)
        self.eod = RelationalEODCoordinator(
            self.store,
            runtime=self.runtime,
        )

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def data():
        return {
            "schema": SOURCE_SCHEMA,
            "date": "2026-09-15",
            "close_id": "GE-EOD-2026-09-15",
            "closed_at": "2026-09-15T19:59:00-05:00",
            "source_horizon": "2026-09-15T16:46:00-05:00",
            "timeline_horizon": "2026-09-15T16:46:00-05:00",
            "formal_wall": {
                "C_interface": 98,
                "F": "98 ±2 / OPEN-STABLE",
                "Aff": "91 ±2",
                "R": [51, 19, 16, 10, 3],
                "S": [14, 7, 6, 4, 1],
            },
            "thor_growth_state": {
                "status": "STABLE_AUTONOMOUS_DAILY_LIFE_ACTIVE"
            },
            "weekly_goal_state": {
                "week": "2026-W38",
                "theme": "BAND_CONSOLIDATION",
                "week_status": "ACTIVE",
            },
            "feature_registry_version": (
                "current runtime V2.2 feature registry"
            ),
            "feature_outputs": {
                "AffLocalEscalation": "VALIDATED_SAME_DAY",
                "ConversationInvitation": "ACTIVE",
            },
            "DC_obs10": [3, 3, 3, 2, 0],
            "live_calibration_overlay": {
                "status": "FROZEN_SEPT15_VALIDATION_SNAPSHOT",
                "promotion_effect": "NONE",
            },
            "temporal_learning_updates": {
                "availability_endpoint": "16:45 explicit bedtime closure",
                "new_exact_post_view_sample_at_close": False,
            },
            "forecast_scoring": {
                "status": "NO_NEW_FORECAST_PROMOTION_AT_EOD"
            },
            "floor_ratchet_decisions": {
                "S_Sel_live": 1,
                "S_Sel_structural_floor": 0,
                "floor_delta": "NONE",
            },
            "frontier_updates": {
                "R": "MODEST_TAOW_UP",
                "S": "CENTER_HOLD_POSITIVE_MAINTENANCE",
            },
            "calibration_candidates": {
                "Aff92": "STRENGTHENED_NOT_INSTALLED"
            },
            "unresolved_items": [
                "DC_obs10 exact ordinal cut points remain provisional"
            ],
            "open_cross_day_branches": [],
            "event_ledger_commit_horizon": (
                "2026-09-15T16:46:00-05:00"
            ),
            "timeline_index_commit_horizon": (
                "2026-09-15T16:46:00-05:00"
            ),
            "temporal_learning_commit_horizon": (
                "2026-09-15T16:46:00-05:00"
            ),
            "runtime_state_commit_status": "PASS_VERIFIED",
            "formal_eod_head_promotion": {
                "status": "PASS_VERIFIED",
                "file_id": "file-legacy-formal-wall",
            },
            "next_day_boot_checkpoint": {
                "date": "2026-09-16",
                "status": "PREPARED",
                "prior_formal_eod": "2026-09-15",
            },
            "writeback_verification": (
                "PASS_ALL_REQUIRED_WRITES_VERIFIED_BY_STABLE_LIBRARY_RECORDS"
            ),
            "final_close_receipt": "GE-EOD-2026-09-15-CLOSE-01",
            "control_plane_library_ids": {
                "current_heads": "libfile-current-heads",
                "runtime_state": "libfile-runtime-state",
                "writeback_state": "libfile-writeback-state",
            },
        }

    def candidate(self, status="approved"):
        return {
            "candidate_id": "candidate-eod",
            "artifact_id": "artifact-eod",
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": (
                "Growth Engine Runtime/EOD/GE_EOD_Close_2026-09-15.json"
            ),
            "artifact_sha256": "e" * 64,
            "confidence": 0.99,
            "status": status,
            "payload": {
                "schema": (
                    "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"
                ),
                "project_id": "learning-thor",
                "source_schema": SOURCE_SCHEMA,
                "state_kind": "legacy_eod_close",
                "data": self.data(),
            },
        }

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

    def test_exact_1_2_close_decodes_without_promoting_formal_wall(self):
        decoded = decode_learning_thor_eod_close(self.data())
        self.assertTrue(decoded["complete"])
        self.assertTrue(decoded["usable_for_next_day_boot"])
        self.assertEqual(
            decoded["legacy_close_id"],
            "GE-EOD-2026-09-15",
        )
        self.assertEqual(
            decoded["next_day_boot_checkpoint"]["date"],
            "2026-09-16",
        )
        self.assertTrue(decoded["formal_wall_present"])
        self.assertFalse(decoded["formal_wall_promoted"])
        self.assertNotIn("formal_wall", decoded["historical_summary"])
        self.assertTrue(decoded["writeback_verification"]["verified"])

    def test_reviewed_close_imports_historical_eod_and_boot_checkpoint(self):
        result = materialize_learning_thor_eod_close(
            self.candidate(),
            migration_store=self.binding(),
            relational_eod=self.eod,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertTrue(result["usable_for_next_day_boot"])
        self.assertFalse(result["writes"]["native_eod_close"])
        self.assertFalse(result["writes"]["formal_wall"])
        self.assertFalse(result["writes"]["native_runtime_receipt"])

        state = self.eod.state(self.relation["relation_id"])
        self.assertEqual(len(state["migration_closes"]), 1)
        self.assertEqual(len(state["migration_checkpoints"]), 1)
        imported = state["migration_closes"][0]
        self.assertEqual(
            imported["legacy_close_id"],
            "GE-EOD-2026-09-15",
        )
        self.assertFalse(imported["metadata"]["formal_wall_promoted"])

        with self.store.connect() as c:
            native_close_count = c.execute(
                "SELECT COUNT(*) FROM eod_closes WHERE relation_id=?",
                (self.relation["relation_id"],),
            ).fetchone()[0]
            native_snapshot_count = c.execute(
                "SELECT COUNT(*) FROM snapshots WHERE relation_id=?",
                (self.relation["relation_id"],),
            ).fetchone()[0]
        self.assertEqual(native_close_count, 0)
        self.assertEqual(native_snapshot_count, 0)

        again = materialize_learning_thor_eod_close(
            self.candidate(),
            migration_store=self.binding(),
            relational_eod=self.eod,
            actor="owner-admin",
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(
            len(self.eod.state(self.relation["relation_id"])[
                "migration_closes"
            ]),
            1,
        )

    def test_next_day_native_boot_resolves_migrated_prior_formal_close(self):
        result = materialize_learning_thor_eod_close(
            self.candidate(),
            migration_store=self.binding(),
            relational_eod=self.eod,
            actor="owner-admin",
        )
        heads = self.runtime._latest_heads(
            self.relation["relation_id"],
            "2026-09-16",
        )
        self.assertEqual(
            heads["prior_formal_eod"]["close_id"],
            result["migration_close_id"],
        )
        self.assertEqual(
            heads["prior_formal_eod"]["legacy_close_id"],
            "GE-EOD-2026-09-15",
        )
        self.assertEqual(
            heads["prior_formal_eod"]["source_origin"],
            "migrated_legacy_source",
        )
        self.assertEqual(
            heads["migration_day_checkpoint"]["status"],
            "PREPARED_MIGRATED_REFERENCE",
        )

        run = self.runtime.cold_start(
            self.relation["relation_id"],
            local_date="2026-09-16",
            mode="learning_thor_migration_test",
        )
        stage = next(
            item
            for item in run["stages"]
            if item["stage"] == "RESOLVE_PREVIOUS_FORMAL_EOD"
        )
        self.assertEqual(stage["status"], "PASS")
        self.assertEqual(
            stage["detail"]["prior_formal_eod"]["source_origin"],
            "migrated_legacy_source",
        )
        self.assertFalse(
            stage["detail"]["prior_formal_eod"]["native_eod_close"]
        )
        resolution = stage["detail"]["resolution"]
        self.assertEqual(
            resolution["schema"],
            "MSC-RELATIONAL-PRIOR-FORMAL-EOD-1.0",
        )
        self.assertEqual(resolution["status"], "RESOLVED")
        self.assertEqual(
            resolution["selected_close_id"],
            result["migration_close_id"],
        )
        self.assertEqual(
            resolution["selected_close_date"],
            "2026-09-15",
        )
        self.assertEqual(
            resolution["selected_source_origin"],
            "migrated_legacy_source",
        )
        self.assertFalse(resolution["native_candidate_present"])
        self.assertTrue(resolution["migrated_candidate_present"])
        self.assertTrue(resolution["current_day_close_excluded"])
        self.assertFalse(
            resolution["late_evidence_rewrites_formal_close"]
        )

    def test_failed_writeback_contract_is_rejected_without_import(self):
        data = self.data()
        data["writeback_verification"] = "FAIL_READBACK_MISMATCH"
        candidate = self.candidate()
        candidate["payload"]["data"] = data

        decoded = decode_learning_thor_eod_close(data)
        self.assertFalse(decoded["complete"])
        self.assertIn(
            "writeback_verification",
            decoded["invalid_required"],
        )
        result = materialize_learning_thor_eod_close(
            candidate,
            migration_store=self.binding(),
            relational_eod=self.eod,
            actor="owner-admin",
        )
        self.assertFalse(result["ok"])
        self.assertFalse(result["materialized"])
        self.assertEqual(result["status"], "rejected_incomplete_eod_close")
        self.assertEqual(
            len(self.eod.state(self.relation["relation_id"])[
                "migration_closes"
            ]),
            0,
        )


if __name__ == "__main__":
    unittest.main()
