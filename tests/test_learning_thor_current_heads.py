import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_current_heads import (
    SOURCE_SCHEMA,
    decode_learning_thor_current_heads,
    materialize_learning_thor_current_heads,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_runtime import RelationalRuntimeController


class LearningThorCurrentHeadsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.relational = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.relational.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def data():
        return {
            "schema": SOURCE_SCHEMA,
            "as_of_local_date": "2026-09-24",
            "runtime_horizon": "2026-09-24T23:59:59-05:00",
            "formal_eod_head": {
                "date": "2026-09-24",
                "measurement_architecture": "LT-MUAC-0.3_R6",
                "snapshot_id": "legacy-snapshot-2026-09-24",
                "state": {
                    "Aff": "98 ±2",
                    "R": [54, 22, 19, 13, 3],
                    "S": [16, 10, 9, 5, 1],
                },
            },
            "current_timeline_head": {
                "head_id": "legacy-timeline-head",
                "processed_through": "2026-09-24T23:59:59-05:00",
            },
            "current_live_wall_head": {
                "snapshot_id": "legacy-live-wall",
                "status": "FROZEN_SOURCE_REFERENCE",
            },
            "mid_upper_calibration_head": {
                "version": "LT-MUAC-0.3_R6",
                "supersedes_for_current_runtime": "LT-MUAC-0.2",
            },
            "upper_band_architecture_cutover": {
                "version": "LT-MUAC-0.3_R6",
                "effective_horizon": "2026-09-20T12:38:00-05:00",
                "reason": "Install observable BehavioralSelection rung",
                "historical_frozen_heads_mutated": False,
            },
        }

    def candidate(self, status="approved"):
        return {
            "candidate_id": "project-candidate-current-heads",
            "artifact_id": "art-current-heads",
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": (
                "Growth Engine Runtime/State/GE_Current_Heads.json"
            ),
            "artifact_sha256": "a" * 64,
            "confidence": 0.99,
            "status": status,
            "payload": {
                "schema": (
                    "MSC-LEARNING-THOR-PROJECT-STATE-CANDIDATE-1.0"
                ),
                "project_id": "learning-thor",
                "source_schema": SOURCE_SCHEMA,
                "state_kind": "legacy_current_heads",
                "data": self.data(),
            },
        }

    def migration_binding(self):
        relation_id = self.relation["relation_id"]

        class Binding:
            @staticmethod
            def learning_thor_project_binding_for_job(job_id):
                if job_id != "job-learning-thor":
                    return None
                return {
                    "plan_id": "migration-test",
                    "relation_id": relation_id,
                    "actor_person_id": "person-thor",
                    "counterpart_person_id": "person-ellie",
                    "bound": True,
                }

        return Binding()

    def test_exact_current_heads_decodes_safe_native_seed(self):
        decoded = decode_learning_thor_current_heads(self.data())
        self.assertTrue(decoded["ok"])
        self.assertEqual(
            decoded["measurement_architecture"],
            "MSC-MUAC-0.3_R6",
        )
        self.assertEqual(
            decoded["runtime_horizon"],
            "2026-09-24T23:59:59-05:00",
        )
        self.assertEqual(
            decoded["formal_head"]["snapshot_id"],
            "legacy-snapshot-2026-09-24",
        )
        self.assertNotIn("state", decoded["formal_head"])
        self.assertFalse(decoded["legacy_numeric_state_promoted"])
        self.assertTrue(decoded["historical_freeze_preserved"])

    def test_reviewed_current_heads_materializes_native_seed_without_wall_values(self):
        result = materialize_learning_thor_current_heads(
            self.candidate(),
            migration_store=self.migration_binding(),
            relational_store=self.relational,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertEqual(
            result["status"],
            "materialized_native_current_heads_seed",
        )
        self.assertFalse(result["writes"]["live_runtime_heads"])
        self.assertFalse(result["writes"]["relational_wall"])
        self.assertFalse(result["writes"]["calibration_state"])
        self.assertFalse(result["writes"]["snapshot_coordinates"])

        state = self.relational.state(
            self.relation["relation_id"],
            limit=20,
        )
        self.assertEqual(state["summary"]["migration_head_seeds"], 1)
        seed = state["migration_head_seeds"][0]
        self.assertEqual(
            seed["measurement_architecture"],
            "MSC-MUAC-0.3_R6",
        )
        self.assertEqual(
            seed["seed"]["formal_head"]["date"],
            "2026-09-24",
        )
        self.assertNotIn("state", seed["seed"]["formal_head"])
        self.assertFalse(
            seed["seed"]["legacy_numeric_state_promoted"]
        )

        again = materialize_learning_thor_current_heads(
            self.candidate(),
            migration_store=self.migration_binding(),
            relational_store=self.relational,
            actor="owner-admin",
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(
            self.relational.state(
                self.relation["relation_id"],
                limit=20,
            )["summary"]["migration_head_seeds"],
            1,
        )

    def test_native_runtime_head_resolution_sees_migration_seed(self):
        result = materialize_learning_thor_current_heads(
            self.candidate(),
            migration_store=self.migration_binding(),
            relational_store=self.relational,
            actor="owner-admin",
        )
        runtime = RelationalRuntimeController(self.relational)
        heads = runtime._latest_heads(
            self.relation["relation_id"],
            "2026-09-28",
        )
        self.assertEqual(
            heads["migration_head_seed"]["seed_id"],
            result["seed_id"],
        )
        self.assertEqual(
            heads["migration_head_seed"]["runtime_horizon"],
            "2026-09-24T23:59:59-05:00",
        )
        self.assertNotIn(
            "seed_json",
            self.relational.state(
                self.relation["relation_id"],
                limit=20,
            )["migration_head_seeds"][0],
        )

    def test_unbound_project_waits_without_native_write(self):
        class NoBinding:
            @staticmethod
            def learning_thor_project_binding_for_job(job_id):
                return None

        result = materialize_learning_thor_current_heads(
            self.candidate(),
            migration_store=NoBinding(),
            relational_store=self.relational,
            actor="owner-admin",
        )
        self.assertFalse(result["materialized"])
        self.assertEqual(result["status"], "waiting_project_binding")
        self.assertEqual(
            self.relational.state(
                self.relation["relation_id"],
                limit=20,
            )["summary"]["migration_head_seeds"],
            0,
        )

    def test_historical_mutation_claim_is_rejected(self):
        data = self.data()
        data["upper_band_architecture_cutover"][
            "historical_frozen_heads_mutated"
        ] = True
        with self.assertRaises(ValueError):
            decode_learning_thor_current_heads(data)


if __name__ == "__main__":
    unittest.main()
