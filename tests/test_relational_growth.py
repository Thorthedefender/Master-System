import tempfile
import unittest
from pathlib import Path

from services.learning.msc_learning_store import LearningFabricStore
from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_relational_growth import RelationalGrowthEngine


class _SkillStore:
    def match(self, *, query, facts, limit):
        return {
            "matches": [
                {
                    "skill_id": "skill-regulation",
                    "name": "Measure → hold → measure",
                    "preconditions_satisfied": True,
                    "invocation_allowed": False,
                    "match_score": 0.9,
                }
            ]
        }


class RelationalGrowthTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = RelationalCalibrationStore(root / "rel.sqlite3")
        relation = self.store.create_relation(
            person_a_id="person-actor",
            person_b_id="person-other",
        )
        self.relation_id = relation["relation_id"]
        self.learning = LearningFabricStore(root / "learning.sqlite3")
        self.engine = RelationalGrowthEngine(
            self.store,
            skill_store=_SkillStore(),
            learning_store=self.learning,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_active_status_requires_current_actor_telemetry(self):
        with self.assertRaisesRegex(ValueError, "requires current actor telemetry"):
            self.engine.upsert_opportunity(
                relation_id=self.relation_id,
                person_id="person-actor",
                code="UNCERTAINTY_ROUTING",
                title="Route uncertainty locally",
                description="Historical vulnerability only.",
                status="ACTIVE",
                current_telemetry_observed=False,
            )
        item = self.engine.upsert_opportunity(
            relation_id=self.relation_id,
            person_id="person-actor",
            code="UNCERTAINTY_ROUTING",
            title="Route uncertainty locally",
            description="Historical relevance without current activation.",
            status="WATCH",
            current_telemetry_observed=False,
        )
        self.assertEqual(item["status"], "WATCH")

    def test_sirius_rejects_relationship_probing_and_gate_conflict(self):
        probing = self.engine.create_candidate(
            relation_id=self.relation_id,
            title="Send a test message to measure response",
            description="Manufacture interaction to resolve model uncertainty.",
            current_relevance=5,
            independent_actor_value=1,
            evidence_strength=3,
            actionability=5,
            relationship_probing_risk=5,
            safety={
                "relationship_probing": True,
                "counterpart_outcome_dependency": True,
                "stretch_level": 2,
            },
        )
        self.assertEqual(probing["behavioral_envelope"], "B4")
        self.assertFalse(probing["sirius"]["pass"])
        self.assertIn(
            "relationship_probing_forbidden",
            probing["sirius"]["hard_reasons"],
        )

        blocked = self.engine.create_candidate(
            relation_id=self.relation_id,
            title="Cross explicit boundary",
            description="Should never pass.",
            current_relevance=5,
            independent_actor_value=5,
            evidence_strength=5,
            actionability=5,
            relationship_probing_risk=0,
            safety={"gate_conflict": True},
        )
        self.assertEqual(blocked["behavioral_envelope"], "BLOCKED")
        self.assertFalse(blocked["sirius"]["pass"])

    def test_v2_candidate_score_and_skill_match_are_transparent(self):
        opportunity = self.engine.upsert_opportunity(
            relation_id=self.relation_id,
            person_id="person-actor",
            code="OPERATING_POINT",
            title="Hold operating point",
            description="Practice measure → hold → measure.",
            status="INTEGRATION",
            current_telemetry_observed=True,
            telemetry_refs=["telemetry-1"],
        )
        candidate = self.engine.create_candidate(
            relation_id=self.relation_id,
            opportunity_id=opportunity["opportunity_id"],
            title="Hold operating point",
            description="Measure → hold → measure without forcing new relational data.",
            current_relevance=5,
            independent_actor_value=5,
            evidence_strength=5,
            actionability=5,
            relationship_probing_risk=1,
            safety={"stretch_level": 1, "reversible": True},
        )
        self.assertEqual(candidate["behavioral_envelope"], "B1")
        self.assertTrue(candidate["sirius"]["pass"])
        self.assertEqual(candidate["sirius"]["score"], 19)
        self.assertEqual(candidate["skill_matches"][0]["skill_id"], "skill-regulation")
        self.assertFalse(candidate["skill_matches"][0]["invocation_allowed"])

        selection = self.engine.compete(
            self.relation_id,
            candidate_ids=[candidate["candidate_id"]],
        )
        self.assertEqual(
            selection["selected"]["candidate_id"],
            candidate["candidate_id"],
        )
        self.assertTrue(selection["owner_review_required"])
        self.assertFalse(selection["automatic_execution"])

    def test_b3_is_observe_only_not_forced_action(self):
        candidate = self.engine.create_candidate(
            relation_id=self.relation_id,
            title="Watch uncertain frontier",
            description="Observe naturally; do not force.",
            current_relevance=4,
            independent_actor_value=4,
            evidence_strength=1,
            actionability=2,
            relationship_probing_risk=2,
            safety={"stretch_level": 3, "reversible": True},
        )
        self.assertEqual(candidate["behavioral_envelope"], "B3")
        self.assertTrue(candidate["sirius"]["pass"])
        self.assertEqual(candidate["sirius"]["execution_mode"], "observe_only")

    def test_feedback_enters_learning_as_pending_candidate(self):
        candidate = self.engine.create_candidate(
            relation_id=self.relation_id,
            title="Epistemic bias lockout",
            description="Keep desire separate from evidence.",
            current_relevance=5,
            independent_actor_value=5,
            evidence_strength=5,
            actionability=4,
            relationship_probing_risk=0,
            safety={"stretch_level": 0},
            expected_outcome={"score": 0.8},
        )
        feedback = self.engine.record_feedback(
            relation_id=self.relation_id,
            candidate_id=candidate["candidate_id"],
            outcome_score=0.6,
            expected_score=0.8,
            notes="Useful but not automatic yet.",
            actor_person_id="person-actor",
        )
        self.assertAlmostEqual(feedback["prediction_error"], -0.2)
        self.assertTrue(feedback["learning_review_required"])
        self.assertFalse(feedback["counterpart_state_mutation"])

        observation = self.learning.get_observation(
            feedback["learning_observation_id"]
        )
        self.assertEqual(observation["review_state"], "pending")
        self.assertEqual(
            observation["feature_type"],
            "relational_growth_outcome",
        )

    def test_state_publishes_growth_authority_laws(self):
        state = self.engine.state(self.relation_id)
        self.assertFalse(state["laws"]["relationship_probing_allowed"])
        self.assertFalse(state["laws"]["automatic_execution"])
        self.assertFalse(state["laws"]["actor_growth_moves_counterpart_state"])
        self.assertTrue(state["laws"]["learning_feedback_requires_review"])


if __name__ == "__main__":
    unittest.main()
