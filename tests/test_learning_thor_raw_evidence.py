import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_replay import (
    materialize_learning_thor_replay_candidate,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class LearningThorRawEvidenceBridgeTests(unittest.TestCase):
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
                    "actor_person_id": "person-thor",
                    "counterpart_person_id": "person-ellie",
                    "bound": True,
                }

        return Binding()

    @staticmethod
    def candidate(artifact_class="RAW_SCREENSHOT", credit="eligible_once"):
        return {
            "candidate_id": "candidate-raw",
            "artifact_id": "artifact-raw",
            "job_id": "job-learning-thor",
            "relative_path": (
                "Source Screenshots/2026-09-15 Live/15621.jpg"
            ),
            "artifact_sha256": "a" * 64,
            "status": "approved",
            "updated_at": "2026-09-28T18:30:00-05:00",
            "payload": {
                "schema": (
                    "MSC-LEARNING-THOR-RELATIONAL-REPLAY-CANDIDATE-1.0"
                ),
                "artifact_class": artifact_class,
                "replay_role": "source_evidence",
                "source_tier": "TIER1_RAW_SCREENSHOT",
                "event_date_from_path": "2026-09-15",
                "era": "CURRENT_HOUSE_C_POST_BREAKUP",
                "raw_source": True,
                "evidence_credit": credit,
                "canonical_reference_paths": [],
                "canonical_interaction_decode_available": False,
                "source_person_labels": ["Thor", "Els"],
            },
        }

    def test_raw_screenshot_without_decode_still_becomes_native_evidence(self):
        result = materialize_learning_thor_replay_candidate(
            self.candidate(),
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertEqual(result["event_count"], 1)
        self.assertEqual(result["runtime_eligible_events"], 1)
        with self.store.connect() as c:
            row = c.execute(
                "SELECT * FROM evidence_events WHERE relation_id=?",
                (self.relation["relation_id"],),
            ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["source_tier"], "tier1")
        self.assertEqual(
            row["event_time"],
            "2026-09-15T00:00:00-05:00",
        )
        self.assertTrue(bool(row["runtime_eligible"]))
        self.assertIsNone(row["actor_person_id"])
        self.assertIsNone(row["target_person_id"])

    def test_recovered_and_duplicate_screenshots_do_not_drive_live_runtime(self):
        recovered = self.candidate(
            artifact_class="RAW_SCREENSHOT_CURRENT_RECOVERED"
        )
        result = materialize_learning_thor_replay_candidate(
            recovered,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertEqual(result["runtime_eligible_events"], 0)

        duplicate = self.candidate(credit="zero_additional_credit")
        duplicate["artifact_id"] = "artifact-duplicate"
        duplicate["artifact_sha256"] = "b" * 64
        dup_result = materialize_learning_thor_replay_candidate(
            duplicate,
            migration_store=self.binding(),
            relational_store=self.store,
            actor="owner-admin",
        )
        self.assertEqual(dup_result["runtime_eligible_events"], 0)


if __name__ == "__main__":
    unittest.main()
