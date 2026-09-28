import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_runtime_state import (
    SUPPORTED_SCHEMAS,
    decode_learning_thor_runtime_checkpoint,
    materialize_learning_thor_runtime_checkpoint,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_runtime import (
    RelationalRuntimeController,
)


class LearningThorRuntimeStateAdapterTests(unittest.TestCase):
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

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def runtime_data(schema="LT-GE-RUNTIME-STATE-1.4"):
        return {
            "schema": schema,
            "local_date": "2026-09-24",
            "run_id": "lt-run-2026-09-24",
            "runtime_status": "PASS",
            "source_horizon": "2026-09-24T23:59:59-05:00",
            "boot_receipt": {
                "receipt_id": "lt-boot-receipt-2026-09-24",
                "status": "PASS",
            },
            "feature_status": {
                "CROSS_CHANNEL_CONTEXT": {"status": "PASS"},
                "LIVE_CALIBRATION_OVERLAY": {
                    "status": "PARTIAL",
                    "owner": "calibration",
                },
            },
            "current_heads": {
                "current_timeline_head": {
                    "head_id": "lt-timeline-head",
                    "processed_through": "2026-09-24T23:59:59-05:00",
                    "state": {"must_not": "promote"},
                },
                "current_live_wall_head": {
                    "snapshot_id": "lt-live-wall-head",
                    "status": "SOURCE_REFERENCE",
                    "state": {"R": [54, 22, 19, 13, 3]},
                },
            },
            "persistence": {
                "status": "COMMITTED",
                "checkpoint_id": "lt-runtime-checkpoint",
                "processed_through": "2026-09-24T23:59:59-05:00",
            },
        }

    @staticmethod
    def writeback_data(schema="LT-GE-WRITEBACK-STATE-1.4"):
        return {
            "schema": schema,
            "local_date": "2026-09-24",
            "run_id": "lt-run-2026-09-24",
            "writeback_status": "PASS",
            "source_horizon": "2026-09-24T23:59:59-05:00",
            "final_run_receipt": {
                "receipt_id": "lt-final-receipt-2026-09-24",
                "status": "PASS_VERIFIED",
            },
            "persistence": {
                "status": "PASS_VERIFIED",
                "checkpoint_id": "lt-writeback-checkpoint",
                "readback_verified": True,
                "written_at": "2026-09-25T00:01:00-05:00",
            },
            "readback_verification": {
                "status": "PASS_VERIFIED",
                "verified": True,
            },
            "feature_results": [
                {
                    "feature_key": "CROSS_CHANNEL_CONTEXT",
                    "status": "PASS",
                }
            ],
            "heads": {
                "formal_eod_head": {
                    "close_id": "lt-close-2026-09-24",
                    "date": "2026-09-24",
                    "state": {"must_not": "promote"},
                }
            },
        }

    def candidate(self, data, status="approved"):
        return {
            "candidate_id": "candidate-" + data["schema"],
            "artifact_id": "artifact-" + data["schema"],
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": "Growth Engine Runtime/State/state.json",
            "artifact_sha256": "c" * 64,
            "confidence": 0.99,
            "status": status,
            "payload": {
                "schema": (
                    "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"
                ),
                "project_id": "learning-thor",
                "source_schema": data["schema"],
                "data": data,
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

    def test_all_allowlisted_schema_versions_decode(self):
        for schema, kind in SUPPORTED_SCHEMAS.items():
            data = (
                self.runtime_data(schema)
                if kind == "runtime_state"
                else self.writeback_data(schema)
            )
            decoded = decode_learning_thor_runtime_checkpoint(data)
            self.assertTrue(decoded["complete"], schema)
            self.assertEqual(decoded["state_kind"], kind)
        data = self.runtime_data("LT-GE-RUNTIME-STATE-1.5")
        with self.assertRaises(ValueError):
            decode_learning_thor_runtime_checkpoint(data)

    def test_runtime_state_extracts_bounded_lineage_not_wall_payload(self):
        decoded = decode_learning_thor_runtime_checkpoint(
            self.runtime_data()
        )
        self.assertEqual(decoded["legacy_run_id"], "lt-run-2026-09-24")
        self.assertEqual(
            decoded["receipt_refs"]["boot"],
            "lt-boot-receipt-2026-09-24",
        )
        self.assertEqual(len(decoded["feature_status"]), 2)
        self.assertEqual(
            decoded["head_lineage"]["current_live_wall_head"][
                "snapshot_id"
            ],
            "lt-live-wall-head",
        )
        self.assertNotIn(
            "state",
            decoded["head_lineage"]["current_live_wall_head"],
        )
        self.assertFalse(decoded["native_run_claimed"])
        self.assertFalse(decoded["legacy_receipt_claimed_native"])

    def test_verified_writeback_materializes_native_migration_checkpoint(self):
        result = materialize_learning_thor_runtime_checkpoint(
            self.candidate(self.writeback_data()),
            migration_store=self.binding(),
            relational_runtime=self.runtime,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertTrue(result["usable_for_boot"])
        self.assertEqual(result["verification_state"], "VERIFIED")
        self.assertEqual(
            result["receipt_refs"]["writeback"],
            "lt-final-receipt-2026-09-24",
        )
        state = self.runtime.migration_checkpoint_state(
            self.relation["relation_id"]
        )
        self.assertEqual(state["summary"]["checkpoints"], 1)
        self.assertEqual(state["summary"]["verified"], 1)
        checkpoint = state["checkpoints"][0]
        self.assertEqual(
            checkpoint["metadata"]["native_runtime_run_created"],
            False,
        )
        self.assertEqual(
            checkpoint["writeback_receipt_ref"],
            "lt-final-receipt-2026-09-24",
        )

        again = materialize_learning_thor_runtime_checkpoint(
            self.candidate(self.writeback_data()),
            migration_store=self.binding(),
            relational_runtime=self.runtime,
            actor="owner-admin",
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(
            self.runtime.migration_checkpoint_state(
                self.relation["relation_id"]
            )["summary"]["checkpoints"],
            1,
        )

    def test_runtime_checkpoint_is_visible_to_native_head_resolution(self):
        result = materialize_learning_thor_runtime_checkpoint(
            self.candidate(self.runtime_data()),
            migration_store=self.binding(),
            relational_runtime=self.runtime,
            actor="owner-admin",
        )
        heads = self.runtime._latest_heads(
            self.relation["relation_id"],
            "2026-09-28",
        )
        self.assertEqual(
            heads["migration_runtime_checkpoint"]["checkpoint_id"],
            result["checkpoint_id"],
        )
        self.assertEqual(
            heads["migration_runtime_checkpoint"]["legacy_run_id"],
            "lt-run-2026-09-24",
        )

    def test_incomplete_writeback_is_visibly_rejected_without_write(self):
        data = self.writeback_data()
        data.pop("readback_verification")
        data["final_run_receipt"]["status"] = "PASS"
        data["persistence"].pop("readback_verified")
        decoded = decode_learning_thor_runtime_checkpoint(data)
        self.assertFalse(decoded["complete"])
        self.assertIn("verified_readback", decoded["missing_required"])

        result = materialize_learning_thor_runtime_checkpoint(
            self.candidate(data),
            migration_store=self.binding(),
            relational_runtime=self.runtime,
            actor="owner-admin",
        )
        self.assertFalse(result["ok"])
        self.assertFalse(result["materialized"])
        self.assertEqual(
            result["status"],
            "rejected_incomplete_runtime_checkpoint",
        )
        self.assertIn("verified_readback", result["missing_required"])
        self.assertIn("persistence", result["reason"])
        self.assertEqual(
            self.runtime.migration_checkpoint_state(
                self.relation["relation_id"]
            )["summary"]["checkpoints"],
            0,
        )


if __name__ == "__main__":
    unittest.main()
