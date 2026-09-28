import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_action_register import (
    materialize_trusted_current_day_action_register,
)
from services.projects.msc_project_registry import ProjectRegistry


class LearningThorActionRegisterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.registry = ProjectRegistry(
            Path(self.temp.name) / "projects.sqlite3"
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_trusted_register_auto_preserves_frozen_history_only(self):
        artifact = {
            "id": "art-action-register",
            "job_id": "job-learning-thor",
            "relative_path": (
                "Growth Engine Runtime/Daily/"
                "GE_Current_Day_Event_Register_2026-09-14.jsonl"
            ),
            "sha256": "a" * 64,
            "metadata": {
                "package": {
                    "trusted_package_manifest": True,
                    "event_date_from_path": "2026-09-14",
                }
            },
        }
        register = {
            "schema": (
                "MSC-LT-CURRENT-DAY-ACTION-REGISTER-CANDIDATE-1.0"
            ),
            "source_schema": "LT-GE-CURRENT-DAY-EVENT-REGISTER-1.1",
            "status": "candidate_ready",
            "date": "2026-09-14",
            "packet_count": 2,
            "complete_packet_count": 1,
            "pending_packet_count": 1,
            "packets": [
                {
                    "event_sequence": 1,
                    "status": "OBSERVED",
                    "channel": "The Squad",
                    "start": "2026-09-14T07:04:00-05:00",
                    "exact_core": [
                        {
                            "time": "07:04",
                            "speaker": "Thor",
                            "text": "First day of training",
                        },
                        {
                            "time": "07:39",
                            "speaker": "Els",
                            "text": "Best of luck",
                        },
                    ],
                    "evidence_eligible_after_owner_review": True,
                },
                {
                    "event_sequence": 2,
                    "status": "PENDING",
                    "channel": "DM",
                    "start": None,
                    "exact_core": [],
                    "evidence_eligible_after_owner_review": False,
                },
            ],
        }
        result = materialize_trusted_current_day_action_register(
            register=register,
            artifact=artifact,
            job={
                "id": "job-learning-thor",
                "source_name": "LearningThor.zip",
                "source_project": "Learning Thor",
            },
            project_registry=self.registry,
            actor="ingest",
        )
        self.assertTrue(result["materialized"])
        self.assertEqual(
            result["status"],
            "auto_preserved_frozen_action_register",
        )
        self.assertTrue(result["writes"]["project_historical_state"])
        self.assertFalse(result["writes"]["relational_event"])
        self.assertFalse(result["writes"]["action_observation"])
        self.assertFalse(result["writes"]["wall_state"])

        project = self.registry.get_project("learning-thor")
        self.assertEqual(project["summary"]["historical_states"], 1)
        state = project["historical_states"][0]
        self.assertEqual(
            state["state_kind"],
            "legacy_current_day_action_register",
        )
        self.assertEqual(state["effective_date"], "2026-09-14")
        self.assertTrue(state["metadata"]["auto_preserved"])
        self.assertFalse(
            state["metadata"]["counterpart_relational_evidence"]
        )
        self.assertFalse(
            state["metadata"]["pending_or_unseen_becomes_evidence"]
        )

        again = materialize_trusted_current_day_action_register(
            register=register,
            artifact=artifact,
            job={
                "id": "job-learning-thor",
                "source_name": "LearningThor.zip",
                "source_project": "Learning Thor",
            },
            project_registry=self.registry,
            actor="ingest",
        )
        self.assertTrue(again["deduplicated"])
        self.assertEqual(
            self.registry.get_project("learning-thor")["summary"][
                "historical_states"
            ],
            1,
        )


if __name__ == "__main__":
    unittest.main()
