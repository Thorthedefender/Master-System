import tempfile
import unittest
from pathlib import Path

from services.projects.msc_project_registry import ProjectRegistry
from services.migrations.msc_learning_thor_project_state import (
    CANDIDATE_SCHEMA,
    materialize_learning_thor_project_state_candidate,
)


class LearningThorProjectStateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.registry = ProjectRegistry(
            Path(self.temp.name) / "projects.sqlite3"
        )
        self.registry.register_project(
            project_id="learning-thor",
            title="Learning Thor",
            project_kind="chatgpt_project_migration",
            source_migration_plan_id="migration-test",
            primary_relation_id="rel-test",
            actor="owner-admin",
        )

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def current_heads_candidate(status="approved"):
        return {
            "candidate_id": "project-candidate-heads",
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
                "schema": CANDIDATE_SCHEMA,
                "project_id": "learning-thor",
                "source_schema": "LT-GE-CURRENT-HEADS-1.1",
                "state_kind": "legacy_current_heads",
                "event_date_from_path": None,
                "data": {
                    "schema": "LT-GE-CURRENT-HEADS-1.1",
                    "as_of_local_date": "2026-09-24",
                    "formal_eod_head": {
                        "date": "2026-09-24",
                        "measurement_architecture": "LT-MUAC-0.3_R6",
                        "state": {
                            "Aff": "98 ±2",
                            "R": [54, 22, 19, 13, 3],
                            "S": [16, 10, 9, 5, 1],
                        },
                    },
                },
                "migration_semantics": {
                    "frozen_historical_reference_only": True,
                    "promoted_to_live_runtime": False,
                },
            },
        }

    def test_approved_current_heads_becomes_frozen_project_history(self):
        result = materialize_learning_thor_project_state_candidate(
            self.current_heads_candidate(),
            project_registry=self.registry,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertEqual(
            result["status"],
            "materialized_frozen_historical_reference",
        )
        self.assertEqual(result["state_kind"], "legacy_current_heads")
        self.assertEqual(result["effective_date"], "2026-09-24")
        self.assertFalse(result["writes"]["relational_wall"])
        self.assertFalse(result["writes"]["calibration_state"])
        self.assertFalse(result["writes"]["live_runtime_heads"])

        project = self.registry.get_project("learning-thor")
        self.assertEqual(project["summary"]["historical_states"], 1)
        state = project["historical_states"][0]
        self.assertEqual(state["status"], "frozen_historical_reference")
        self.assertEqual(
            state["payload"]["formal_eod_head"]["state"]["R"],
            [54, 22, 19, 13, 3],
        )
        self.assertFalse(state["metadata"]["promoted_to_live_runtime"])
        self.assertFalse(state["metadata"]["relational_wall_mutated"])
        self.assertFalse(state["metadata"]["calibration_mutated"])

        again = materialize_learning_thor_project_state_candidate(
            self.current_heads_candidate(),
            project_registry=self.registry,
            actor="owner-admin",
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(
            self.registry.get_project("learning-thor")["summary"][
                "historical_states"
            ],
            1,
        )

    def test_candidate_waits_for_owner_approval(self):
        result = materialize_learning_thor_project_state_candidate(
            self.current_heads_candidate(status="pending"),
            project_registry=self.registry,
            actor="owner-admin",
        )
        self.assertEqual(result["status"], "waiting_owner_approval")
        self.assertFalse(result["materialized"])
        self.assertEqual(
            self.registry.get_project("learning-thor")["summary"][
                "historical_states"
            ],
            0,
        )

    def test_candidate_waits_until_project_record_exists(self):
        other = ProjectRegistry(
            Path(self.temp.name) / "other-projects.sqlite3"
        )
        result = materialize_learning_thor_project_state_candidate(
            self.current_heads_candidate(),
            project_registry=other,
            actor="owner-admin",
        )
        self.assertEqual(result["status"], "waiting_project_registry")
        self.assertFalse(result["materialized"])


if __name__ == "__main__":
    unittest.main()
