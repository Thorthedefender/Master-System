import tempfile
import unittest
from pathlib import Path

from services.migrations.msc_learning_thor_sirius import (
    materialize_learning_thor_sirius_observation,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_growth import RelationalGrowthEngine


class LearningThorSiriusAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = RelationalCalibrationStore(root / "relational.sqlite3")
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )
        self.growth = RelationalGrowthEngine(self.store)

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
    def source():
        return {
            "source_id": "source-sirius-1",
            "source_kind": "ingest_artifact",
            "source_ref": "artifact-sirius-1",
            "metadata": {
                "job_id": "job-learning-thor",
                "domain": "growth",
            },
        }

    @staticmethod
    def policy_candidate():
        return {
            "schema": (
                "MSC-LT-SIRIUS-BEHAVIORAL-ENVELOPE-CANDIDATE-1.0"
            ),
            "candidate_kind": "envelope_policy",
            "status": "candidate_ready",
            "relative_path": (
                "Learning_Thor_Growth_Engine_V2_RC7_Handoff.md"
            ),
            "source_contract": (
                "LT-GROWTH-ENGINE-RC7-BEHAVIORAL-ENVELOPE"
            ),
            "source_date": "2026-09-12",
            "historical_at_import": True,
            "definitions": [
                {
                    "envelope": "B0",
                    "label": "Native",
                    "description": (
                        "ordinary/current/free appropriate behavior."
                    ),
                },
                {
                    "envelope": "B1",
                    "label": "Gentle expansion",
                    "description": (
                        "slightly beyond baseline, low-cost/natural."
                    ),
                },
                {
                    "envelope": "B2",
                    "label": "Measured stretch",
                    "description": (
                        "more vulnerable/direct, reversible, inside gates."
                    ),
                },
                {
                    "envelope": "B3",
                    "label": "Frontier",
                    "description": (
                        "weak/uncertain evidence; observe rather than force."
                    ),
                },
                {
                    "envelope": "B4",
                    "label": "Outside",
                    "description": (
                        "conflicts with gates, unsupported assumptions, "
                        "escalation, or pressure."
                    ),
                },
                {
                    "envelope": "BLOCKED",
                    "label": "Blocked",
                    "description": "hard boundary / consent conflict.",
                },
            ],
            "envelope_count": 6,
            "action_frontier_not_consent": True,
            "live_envelope_logic_mutation": False,
            "missing_required": [],
            "owner_review_required": True,
            "authoritative": False,
        }

    @staticmethod
    def competition_candidate():
        titles = [
            (
                "Hold operating point / measure → match-hold → measure",
                "INTEGRATION",
                19.0,
            ),
            (
                "Epistemic bias lockout / keep desire separate from evidence",
                "MAINTENANCE_INTEGRATION",
                17.0,
            ),
            (
                "Localize new negatives instead of globalizing the system",
                "WATCH_INTEGRATION",
                15.0,
            ),
        ]
        return {
            "schema": (
                "MSC-LT-SIRIUS-BEHAVIORAL-ENVELOPE-CANDIDATE-1.0"
            ),
            "candidate_kind": "historical_competition",
            "status": "candidate_ready",
            "relative_path": (
                "Growth Engine Runtime/Logs/"
                "GE_Cold_Start_Regression_Run_02_2026-09-13.md"
            ),
            "source_contract": (
                "LT-GE-COLD-START-RUN-02-SIRIUS-COMPETITION"
            ),
            "source_date": "2026-09-13",
            "historical_at_import": True,
            "sirius_status": "PASS",
            "sirius_note": (
                "Candidate objectives filtered for independent Thor benefit / "
                "no relationship probing."
            ),
            "candidates": [
                {
                    "title": title,
                    "source_status": status,
                    "source_score": score,
                    "selected": index == 0,
                    "behavioral_envelope": None,
                }
                for index, (title, status, score) in enumerate(titles)
            ],
            "candidate_count": 3,
            "selected_title": titles[0][0],
            "selected_basis": (
                "explicit waking carry-forward with independent Thor value"
            ),
            "behavioral_envelope_assigned": False,
            "automatic_live_promotion": False,
            "owner_review_required": True,
            "authoritative": False,
            "missing_required": [],
        }

    def observation(self, candidate, observation_id):
        return {
            "observation_id": observation_id,
            "source_id": "source-sirius-1",
            "feature_type": (
                "learning_thor.sirius_behavioral_envelope_artifact"
            ),
            "review_state": "approved",
            "value": {
                "relative_path": candidate["relative_path"],
                "sirius_behavioral_envelope_candidate": candidate,
            },
        }

    def test_policy_is_historical_and_does_not_replace_live_logic(self):
        result = materialize_learning_thor_sirius_observation(
            self.observation(
                self.policy_candidate(),
                "observation-sirius-policy",
            ),
            source=self.source(),
            migration_store=self.binding(),
            growth_engine=self.growth,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertFalse(result["live_envelope_logic_mutated"])
        self.assertFalse(result["live_candidate_created"])
        self.assertFalse(result["live_selection_created"])

        state = self.growth.state(self.relation["relation_id"])
        self.assertEqual(
            state["summary"]["historical_envelope_policies"],
            1,
        )
        self.assertEqual(state["summary"]["candidates"], 0)
        self.assertEqual(state["summary"]["selections"], 0)
        policy = state["historical_envelope_policies"][0]
        self.assertEqual(
            {item["envelope"] for item in policy["definitions"]},
            {"B0", "B1", "B2", "B3", "B4", "BLOCKED"},
        )
        self.assertTrue(policy["action_frontier_not_consent"])
        self.assertFalse(
            state["laws"]["historical_policy_replaces_live_envelope_logic"]
        )

    def test_competition_is_history_not_reopened_live_candidate(self):
        observation = self.observation(
            self.competition_candidate(),
            "observation-sirius-competition",
        )
        first = materialize_learning_thor_sirius_observation(
            observation,
            source=self.source(),
            migration_store=self.binding(),
            growth_engine=self.growth,
            actor="owner-admin",
        )
        second = materialize_learning_thor_sirius_observation(
            observation,
            source=self.source(),
            migration_store=self.binding(),
            growth_engine=self.growth,
            actor="owner-admin",
        )
        self.assertTrue(first["materialized"])
        self.assertTrue(second["competition"]["deduplicated"])
        self.assertFalse(first["live_candidate_created"])
        self.assertFalse(first["live_selection_created"])

        state = self.growth.state(self.relation["relation_id"])
        self.assertEqual(state["summary"]["historical_competitions"], 1)
        self.assertEqual(state["summary"]["candidates"], 0)
        self.assertEqual(state["summary"]["selections"], 0)
        competition = state["historical_competitions"][0]
        self.assertEqual(competition["sirius_status"], "PASS")
        self.assertTrue(competition["owner_review_required"])
        self.assertFalse(competition["automatic_live_promotion"])
        self.assertFalse(competition["behavioral_envelope_assigned"])
        self.assertEqual(
            [item["source_score"] for item in competition["candidates"]],
            [19.0, 17.0, 15.0],
        )
        self.assertTrue(competition["candidates"][0]["selected"])
        self.assertIsNone(
            competition["candidates"][0]["behavioral_envelope"]
        )
        self.assertFalse(
            state["laws"]["historical_competition_auto_promotion"]
        )

    def test_missing_source_envelope_is_not_invented(self):
        candidate = self.competition_candidate()
        candidate["candidates"][0]["behavioral_envelope"] = "B0"
        with self.assertRaises(ValueError):
            materialize_learning_thor_sirius_observation(
                self.observation(
                    candidate,
                    "observation-sirius-invalid",
                ),
                source=self.source(),
                migration_store=self.binding(),
                growth_engine=self.growth,
                actor="owner-admin",
            )


if __name__ == "__main__":
    unittest.main()
