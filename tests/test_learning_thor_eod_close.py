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


    def gap012_candidate(self, day, *, valid=True):
        """Synthetic full close contract; not the recovered Markdown artifact."""
        from datetime import date, timedelta

        candidate = self.candidate()
        original = "2026-09-15"
        next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()

        def replace_dates(value):
            if isinstance(value, str):
                return value.replace("2026-09-16", next_day).replace(original, day)
            if isinstance(value, dict):
                return {k: replace_dates(v) for k, v in value.items()}
            if isinstance(value, list):
                return [replace_dates(v) for v in value]
            return value

        candidate = replace_dates(candidate)
        candidate["candidate_id"] = "synthetic-gap012-" + day
        candidate["artifact_id"] = "synthetic-gap012-artifact-" + day
        candidate["payload"]["data"]["formal_eod_head_promotion"]["file_id"] = (
            "synthetic-formal-wall-" + day
        )
        if not valid:
            candidate["payload"]["data"]["writeback_verification"] = "FAIL_READBACK_MISMATCH"
        return candidate

    def gap012_import(self, day, *, valid=True):
        return materialize_learning_thor_eod_close(
            self.gap012_candidate(day, valid=valid),
            migration_store=self.binding(),
            relational_eod=self.eod,
            actor="owner-admin",
        )

    def test_gap012_locked_source_metadata_not_verified_bytes(self):
        from services.migrations.msc_learning_thor_source_inventory import (
            load_source_inventory_lock,
        )

        lock = load_source_inventory_lock()
        expected = {
            "2026-09-24": ("file_000000005b5c822fa9d02f0dd4269b8d", 2645),
            "2026-09-25": ("file_00000000c19c81f5b5218bcc7e6a8153", 1503),
            "2026-09-26": ("file_000000003f2881f5b81bb0cbf8562496", 1861),
        }
        records = {r["path"]: r for r in lock["records"]}
        for day, (file_id, size) in expected.items():
            item = records["/Learning Thor/Master Wall Formal EOD " + day + ".md"]
            self.assertEqual(item["file_id"], file_id)
            self.assertEqual(item["size_bytes"], size)

    def test_gap012_migrated_stale_head_heals_to_latest_formal_reference(self):
        relation_id = self.relation["relation_id"]
        close24 = self.gap012_import("2026-09-24")
        self.assertTrue(close24["materialized"])
        first = self.runtime.cold_start(relation_id, local_date="2026-09-24")
        self.assertEqual(first["run"]["metadata"]["canonical_heads"]["heads"]
                         ["formal_eod"]["head_id"], close24["migration_close_id"])
        close25 = self.gap012_import("2026-09-25")
        close26 = self.gap012_import("2026-09-26")
        for close in (close25, close26):
            self.assertTrue(close["materialized"])
            self.assertFalse(close["writes"]["native_eod_close"])
            self.assertFalse(close["writes"]["native_snapshot"])
            self.assertFalse(close["writes"]["formal_wall"])
        second = self.runtime.cold_start(relation_id, local_date="2026-09-27")
        metadata = second["run"]["metadata"]
        heal = metadata["stale_runtime_head_self_heal"]
        self.assertEqual(heal["status"], "HEALED")
        self.assertEqual(heal["pointer_before"], close24["migration_close_id"])
        self.assertEqual(heal["pointer_after"], close26["migration_close_id"])
        self.assertEqual(heal["pointer_after_date"], "2026-09-26")
        self.assertEqual(heal["authoritative_source_origin"], "migrated_legacy_source")
        for field in ("absence_inferred_from_stale_pointer", "local_date_rewritten",
                      "timeline_pointer_rewritten", "live_wall_pointer_rewritten",
                      "master_wall_pointer_rewritten"):
            self.assertFalse(heal[field])
        formal = metadata["canonical_heads"]["heads"]["formal_eod"]
        self.assertEqual(formal["head_id"], close26["migration_close_id"])
        supersession = next(r for r in metadata["canonical_heads"]
                            ["supersession_tracking"]["supersessions"]
                            if r["head_key"] == "formal_eod")
        self.assertEqual(supersession["superseded_head_id"], close24["migration_close_id"])
        self.assertEqual(supersession["superseding_head_id"], close26["migration_close_id"])
        self.assertTrue(second["verification"]["ok"])
        third = self.runtime.cold_start(relation_id, local_date="2026-09-27")
        self.assertEqual(third["run"]["metadata"]["stale_runtime_head_self_heal"]
                         ["status"], "CURRENT")
        with self.store.connect() as con:
            pointer = con.execute(
                "SELECT formal_eod_close_id FROM relational_runtime_heads WHERE relation_id=?",
                (relation_id,),
            ).fetchone()[0]
            repairs = con.execute(
                "SELECT COUNT(*) FROM relational_runtime_head_repairs WHERE relation_id=?",
                (relation_id,),
            ).fetchone()[0]
        self.assertEqual(pointer, close26["migration_close_id"])
        self.assertEqual(repairs, 1)
        self.assertEqual(len(self.eod.state(relation_id)["migration_closes"]), 3)

    def test_gap012_rejected_later_close_cannot_supersede_valid_reference(self):
        relation_id = self.relation["relation_id"]
        close24 = self.gap012_import("2026-09-24")
        self.runtime.cold_start(relation_id, local_date="2026-09-24")
        close25 = self.gap012_import("2026-09-25")
        rejected = self.gap012_import("2026-09-26", valid=False)
        self.assertFalse(rejected["materialized"])
        self.assertEqual(rejected["status"], "rejected_incomplete_eod_close")
        result = self.runtime.cold_start(relation_id, local_date="2026-09-27")
        heal = result["run"]["metadata"]["stale_runtime_head_self_heal"]
        self.assertEqual(heal["pointer_before"], close24["migration_close_id"])
        self.assertEqual(heal["pointer_after"], close25["migration_close_id"])
        self.assertEqual(heal["pointer_after_date"], "2026-09-25")
        self.assertEqual(len(self.eod.state(relation_id)["migration_closes"]), 2)


if __name__ == "__main__":
    unittest.main()
