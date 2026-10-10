import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_prediction import (
    CANDIDATE_SCHEMA,
    materialize_learning_thor_predictions,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_prediction_register import (
    RelationalPredictionRegister,
)


class LearningThorPredictionMigrationTests(unittest.TestCase):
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
        self.predictions = RelationalPredictionRegister(self.relational)

    def tearDown(self):
        self.temp.cleanup()

    def candidate(self):
        return {
            "candidate_id": "rel-prediction-candidate",
            "artifact_id": "art-prediction-register",
            "job_id": "job-learning-thor",
            "source_name": "Learning Thor.zip",
            "source_project": "Learning Thor",
            "relative_path": (
                "Predictions/"
                "Learning_Thor_Prediction_Register_2026-09-17.md"
            ),
            "artifact_sha256": "a" * 64,
            "status": "approved",
            "payload": {
                "schema": CANDIDATE_SCHEMA,
                "project_id": "learning-thor",
                "prediction_register": {
                    "schema": CANDIDATE_SCHEMA,
                    "status": "candidate_ready",
                    "evidence_cutoff": (
                        "Sept. 17 live interaction through 16:18 CDT"
                    ),
                    "naturalistic_only": True,
                    "complete_prediction_count": 2,
                    "incomplete_prediction_count": 1,
                    "predictions": [
                        {
                            "code": "P1",
                            "title": "Post-correction normalization",
                            "prediction_text": (
                                "Ordinary direct contact resumes naturally."
                            ),
                            "evidence_cutoff": (
                                "Sept. 17 live interaction through 16:18 CDT"
                            ),
                            "hit_conditions": [
                                "ordinary direct interaction resumes naturally",
                                "no repair conversation is required first",
                            ],
                            "miss_conditions": [
                                "sustained reduction in access",
                                "explicit distancing occurs first",
                            ],
                            "naturalistic_only": True,
                        },
                        {
                            "code": "P2",
                            "title": "Implementation observation",
                            "prediction_text": (
                                "Implementation and follow-through are checked."
                            ),
                            "evidence_cutoff": (
                                "Sept. 17 live interaction through 16:18 CDT"
                            ),
                            "hit_conditions": [
                                "implementation is independently checked"
                            ],
                            "miss_conditions": [
                                "discussion remains purely hypothetical"
                            ],
                            "naturalistic_only": True,
                        },
                    ],
                    "incomplete_entries": [
                        {
                            "code": "LT-PRED-INCOMPLETE",
                            "missing_required_fields": [
                                "hit_conditions",
                                "miss_conditions",
                            ],
                        }
                    ],
                },
            },
        }

    def binding(self):
        relation_id = self.relation["relation_id"]

        class MigrationBinding:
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

        return MigrationBinding()

    def test_approved_predictions_register_natively_without_state_mutation(self):
        result = materialize_learning_thor_predictions(
            self.candidate(),
            migration_store=self.binding(),
            prediction_register=self.predictions,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertEqual(result["status"], "materialized_predictions")
        self.assertEqual(result["prediction_count"], 2)
        self.assertEqual(result["incomplete_source_entries_ignored"], 1)
        self.assertTrue(result["writes"]["prediction_register"])
        self.assertFalse(result["writes"]["relational_evidence"])
        self.assertFalse(result["writes"]["wall_state"])
        self.assertFalse(result["writes"]["gate_state"])
        self.assertFalse(result["writes"]["consent_state"])

        state = self.predictions.state(self.relation["relation_id"])
        self.assertEqual(len(state["predictions"]), 2)
        by_code = {item["code"]: item for item in state["predictions"]}
        # Migration provenance remains attached to each immutable native entry.
        self.assertEqual(
            by_code["P1"]["source_ref"],
            self.candidate()["relative_path"],
        )
        self.assertEqual(
            by_code["P2"]["source_ref"],
            self.candidate()["relative_path"],
        )
        self.assertTrue(by_code["P1"]["naturalistic_only"])
        self.assertEqual(
            by_code["P1"]["hit_conditions"][0],
            "ordinary direct interaction resumes naturally",
        )
        # Source provenance is part of the immutable preregistration definition.
        with self.assertRaisesRegex(ValueError, "different frozen definition"):
            self.predictions.register(
                relation_id=self.relation["relation_id"],
                code="P1",
                title=by_code["P1"]["title"],
                prediction_text=by_code["P1"]["prediction_text"],
                evidence_cutoff=by_code["P1"]["evidence_cutoff"],
                hit_conditions=by_code["P1"]["hit_conditions"],
                miss_conditions=by_code["P1"]["miss_conditions"],
                observation_window=by_code["P1"]["observation_window"],
                source_ref="a-different-source-artifact",
            )
        relational = self.relational.state(
            self.relation["relation_id"],
            limit=20,
        )
        self.assertEqual(relational["summary"]["events"], 0)
        self.assertEqual(relational["summary"]["snapshots"], 0)

        again = materialize_learning_thor_predictions(
            self.candidate(),
            migration_store=self.binding(),
            prediction_register=self.predictions,
            actor="owner-admin",
        )
        self.assertEqual(again["prediction_count"], 2)
        self.assertTrue(
            all(item["deduplicated"] for item in again["predictions"])
        )
        self.assertEqual(
            len(
                self.predictions.state(
                    self.relation["relation_id"]
                )["predictions"]
            ),
            2,
        )

    def test_prediction_waits_for_project_binding(self):
        class NoBinding:
            @staticmethod
            def learning_thor_project_binding_for_job(job_id):
                return None

        result = materialize_learning_thor_predictions(
            self.candidate(),
            migration_store=NoBinding(),
            prediction_register=self.predictions,
            actor="owner-admin",
        )
        self.assertEqual(result["status"], "waiting_project_binding")
        self.assertFalse(result["materialized"])


if __name__ == "__main__":
    unittest.main()
