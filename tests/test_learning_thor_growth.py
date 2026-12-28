import tempfile
import unittest
from pathlib import Path

from services.fabric.msc_homeostasis_fabric import HomeostasisResourceStore
from services.fabric.msc_skill_fabric import SkillSelectionStore
from services.migrations.msc_learning_thor_growth import (
    materialize_learning_thor_growth_observation,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_relational_growth import RelationalGrowthEngine


class _Memory:
    def __init__(self):
        self.count = 0

    def encode(self, **kwargs):
        self.count += 1
        return {"memory": {"memory_id": f"memory-{self.count}", **kwargs}}


class LearningThorGrowthAdapterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.relational = RelationalCalibrationStore(
            root / "relational.sqlite3"
        )
        self.relation = self.relational.create_relation(
            person_a_id="person-thor",
            person_b_id="person-ellie",
            label="Learning Thor",
            actor="owner-admin",
        )
        self.homeostasis = HomeostasisResourceStore(
            root / "homeostasis.sqlite3"
        )
        self.skills = SkillSelectionStore(
            root / "skills.sqlite3",
            _Memory(),
        )
        self.growth = RelationalGrowthEngine(
            self.relational,
            skill_store=self.skills,
            homeostasis_store=self.homeostasis,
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
    def candidate():
        telemetry = {
            "activation_magnitude": (
                "low-to-moderate compared with historical episodes"
            ),
            "propagation_breadth": "much narrower",
            "recovery_latency": "short / largely self-contained",
            "connection_security_availability": "remained online",
            "self_worth_insulation": "substantially improved",
        }
        return {
            "schema": "MSC-LT-GROWTH-TELEMETRY-CANDIDATE-1.0",
            "status": "candidate_ready",
            "relative_path": "Daily Growth Tracker 2026-09-12.md",
            "source_date": "2026-09-12",
            "observed_at": "2026-09-12",
            "observed_at_precision": "date",
            "source_scope_end": "~21:35 CDT",
            "historical_at_import": True,
            "source_contract": "LT-DAILY-GROWTH-TRACKER-2026-09-12",
            "growth_status": "INTEGRATION",
            "overall_classification": (
                "MAJOR INTEGRATION / ARCHITECTURE-VALIDATION / "
                "FAULT-CONTAINMENT DAY"
            ),
            "regulation_telemetry": telemetry,
            "growth_classifications": {
                "Correct-attribution skill": "HIGH and accelerating",
                "Branch-specific containment": "STRONG",
                "Automaticity": "emerging, not complete",
            },
            "historical_skill": {
                "name": "Correct attribution and local diagnostic routing",
                "source_level": "HIGH and accelerating",
                "procedure": [
                    "Inspect the signal.",
                    "Route it to the correct subsystem.",
                    "Resolve the correct layer.",
                    "Apply only the local update.",
                    "Observe the next return.",
                ],
            },
            "homeostasis_resource": {
                "resource_id": "thor-regulation",
                "resource_kind": "actor_regulation",
                "state": {
                    **telemetry,
                    "historical": True,
                    "source_date": "2026-09-12",
                },
            },
            "missing_required": [],
            "owner_review_required": True,
            "authoritative": False,
            "current_telemetry_observed": False,
            "counterpart_state_mutation": False,
            "ellie_state_inference_allowed": False,
        }

    def observation(self):
        return {
            "observation_id": "observation-growth-1",
            "source_id": "source-growth-1",
            "feature_type": "learning_thor.growth_telemetry_artifact",
            "review_state": "approved",
            "value": {
                "relative_path": "Daily Growth Tracker 2026-09-12.md",
                "growth_telemetry_candidate": self.candidate(),
            },
        }

    @staticmethod
    def source():
        return {
            "source_id": "source-growth-1",
            "source_kind": "ingest_artifact",
            "source_ref": "artifact-growth-1",
            "person_id": "person-thor",
            "metadata": {
                "job_id": "job-learning-thor",
                "domain": "growth",
            },
        }

    def test_historical_growth_materializes_without_becoming_live(self):
        result = materialize_learning_thor_growth_observation(
            self.observation(),
            source=self.source(),
            migration_store=self.binding(),
            growth_engine=self.growth,
            actor="owner-admin",
        )
        self.assertTrue(result["materialized"])
        self.assertTrue(result["historical_at_import"])
        self.assertFalse(result["current_telemetry_observed"])
        self.assertFalse(result["counterpart_state_mutation"])
        self.assertFalse(result["writes"]["homeostasis_current"])
        opportunity = self.growth.state(
            self.relation["relation_id"]
        )["opportunities"][0]
        self.assertEqual(
            opportunity["evidence"]["observed_at_precision"],
            "date",
        )
        self.assertEqual(
            opportunity["evidence"]["source_scope_end"],
            "~21:35 CDT",
        )
        self.assertFalse(result["writes"]["skill_active"])

        growth = self.growth.state(self.relation["relation_id"])
        self.assertEqual(growth["summary"]["opportunities"], 1)
        opportunity = growth["opportunities"][0]
        self.assertEqual(opportunity["status"], "INTEGRATION")
        self.assertFalse(opportunity["current_telemetry_observed"])
        self.assertTrue(opportunity["evidence"]["historical_at_import"])
        self.assertIsNone(opportunity["evidence"]["candidate_metrics"])

        homeostasis = self.homeostasis.state()
        self.assertEqual(homeostasis["summary"]["resources_observed"], 0)
        self.assertEqual(homeostasis["summary"]["historical_resources"], 1)
        self.assertTrue(homeostasis["summary"]["resource_telemetry_unknown"])
        self.assertFalse(
            homeostasis["safety"][
                "historical_resources_affect_current_regulation"
            ]
        )

        skills = self.skills.state()
        self.assertEqual(skills["summary"]["active"], 0)
        self.assertEqual(skills["summary"]["historical_skills"], 1)
        self.assertEqual(len(skills["historical_skills"]), 1)
        self.assertFalse(
            skills["safety"]["historical_skills_are_matchable"]
        )

    def test_repeated_materialization_deduplicates_historical_fabrics(self):
        first = materialize_learning_thor_growth_observation(
            self.observation(),
            source=self.source(),
            migration_store=self.binding(),
            growth_engine=self.growth,
            actor="owner-admin",
        )
        second = materialize_learning_thor_growth_observation(
            self.observation(),
            source=self.source(),
            migration_store=self.binding(),
            growth_engine=self.growth,
            actor="owner-admin",
        )
        self.assertTrue(first["materialized"])
        self.assertTrue(second["materialized"])
        self.assertTrue(second["homeostasis"]["deduplicated"])
        self.assertTrue(second["skill"]["deduplicated"])
        self.assertEqual(
            self.growth.state(self.relation["relation_id"])["summary"][
                "opportunities"
            ],
            1,
        )
        self.assertEqual(
            self.homeostasis.state()["summary"]["historical_resources"],
            1,
        )
        self.assertEqual(
            self.skills.state()["summary"]["historical_skills"],
            1,
        )

    def test_candidate_cannot_claim_current_or_counterpart_state(self):
        observation = self.observation()
        observation["value"]["growth_telemetry_candidate"][
            "current_telemetry_observed"
        ] = True
        with self.assertRaises(ValueError):
            materialize_learning_thor_growth_observation(
                observation,
                source=self.source(),
                migration_store=self.binding(),
                growth_engine=self.growth,
                actor="owner-admin",
            )

        observation = self.observation()
        observation["value"]["growth_telemetry_candidate"][
            "counterpart_state_mutation"
        ] = True
        with self.assertRaises(ValueError):
            materialize_learning_thor_growth_observation(
                observation,
                source=self.source(),
                migration_store=self.binding(),
                growth_engine=self.growth,
                actor="owner-admin",
            )


if __name__ == "__main__":
    unittest.main()
