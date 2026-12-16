import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_skill_automaticity_progression import (
    ERROR,
    SCHEMA,
    SKILL_STATE_ORDER,
    SkillAutomaticityProgressionEngine,
)


class SkillAutomaticityProgressionEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = relation["relation_id"]
        self.engine = SkillAutomaticityProgressionEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def episode(
        *,
        episode_id="episode-1",
        kind="BEHAVIOR_EPISODE",
        context_id="context-a",
        attempt=True,
        behavior=True,
        success=True,
        repeated=True,
        transfer=False,
        spontaneous=False,
        support_source="SELF_GENERATED",
        engine_exposure="UNKNOWN",
        behavior_description=(
            "Thor contained a local negative signal without global collapse."
        ),
        source_ref="C09:automaticity-episode",
        source_tier="tier1",
        source_horizon="2026-09-12T21:35:00-05:00",
        observed_at="2026-09-12T20:15:00-05:00",
        historical=False,
        contradictory=False,
        summary="Repeated successful behavior observed in skill practice.",
    ):
        return {
            "episode_id": episode_id,
            "signal_kind": kind,
            "context_id": context_id,
            "attempt_observed": attempt,
            "behavior_observed": behavior,
            "successful_behavior": success,
            "repeated_success_observed": repeated,
            "cross_context_transfer_observed": transfer,
            "spontaneous_execution_observed": spontaneous,
            "support_source": support_source,
            "engine_exposure": engine_exposure,
            "behavior_description": behavior_description,
            "source_quote_or_summary": summary,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    def evaluate(
        self,
        *,
        prior="LEARNING",
        episodes=None,
        skill_id="correct-attribution",
        skill_name="Correct attribution",
        horizon="2026-09-12T21:35:00-05:00",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            skill_id=skill_id,
            skill_name=skill_name,
            prior_skill_state=prior,
            state_horizon=horizon,
            episodes=[self.episode()] if episodes is None else episodes,
        )

    def test_schema_and_owner_are_explicit(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["owner"],
            "Growth Learning/Skill Learning",
        )

    def test_skill_state_order_is_frozen(self):
        result = self.evaluate()
        self.assertEqual(result["result"]["skill_state_order"], SKILL_STATE_ORDER)
        self.assertEqual(result["metadata"]["skill_state_order"], SKILL_STATE_ORDER)

    def test_unknown_promotes_to_learning_on_attempt_and_behavior(self):
        result = self.evaluate(
            prior="UNKNOWN",
            episodes=[
                self.episode(
                    repeated=False,
                    success=None,
                )
            ],
        )
        self.assertEqual(result["result_state"], "SKILL_STAGE_PROMOTED")
        self.assertEqual(result["prior_skill_state"], "UNKNOWN")
        self.assertEqual(result["resulting_skill_state"], "LEARNING")
        self.assertTrue(result["promotion_applied"])
        self.assertEqual(
            result["result"]["promotion_reason"],
            "ATTEMPT_AND_BEHAVIOR_OBSERVED",
        )

    def test_unknown_holds_without_attempt_and_behavior(self):
        result = self.evaluate(
            prior="UNKNOWN",
            episodes=[
                self.episode(
                    attempt=None,
                    behavior=True,
                    repeated=False,
                )
            ],
        )
        self.assertEqual(result["result_state"], "SKILL_STAGE_HELD")
        self.assertEqual(result["resulting_skill_state"], "UNKNOWN")
        self.assertFalse(result["promotion_applied"])

    def test_unknown_with_all_later_stage_evidence_advances_only_one_stage(self):
        result = self.evaluate(
            prior="UNKNOWN",
            episodes=[
                self.episode(
                    repeated=True,
                    transfer=True,
                    spontaneous=True,
                )
            ],
        )
        self.assertEqual(result["resulting_skill_state"], "LEARNING")
        self.assertEqual(result["result"]["maximum_stage_advance"], 1)

    def test_learning_promotes_to_operational_on_repeated_success(self):
        result = self.evaluate(prior="LEARNING")
        self.assertEqual(result["result_state"], "SKILL_STAGE_PROMOTED")
        self.assertEqual(result["resulting_skill_state"], "OPERATIONAL")
        self.assertEqual(
            result["result"]["promotion_reason"],
            "REPEATED_SUCCESS_OBSERVED",
        )

    def test_learning_holds_on_single_success_without_repeated_classification(self):
        result = self.evaluate(
            prior="LEARNING",
            episodes=[self.episode(repeated=False)],
        )
        self.assertEqual(result["result_state"], "SKILL_STAGE_HELD")
        self.assertEqual(result["resulting_skill_state"], "LEARNING")

    def test_learning_holds_when_repeated_success_is_unknown(self):
        result = self.evaluate(
            prior="LEARNING",
            episodes=[self.episode(repeated=None)],
        )
        self.assertEqual(result["resulting_skill_state"], "LEARNING")

    def test_repeated_success_does_not_require_numeric_count(self):
        result = self.evaluate(prior="LEARNING")
        self.assertTrue(
            result["metadata"]["repeated_success_must_be_source_classified"]
        )
        self.assertFalse(
            result["metadata"]["numeric_repetition_threshold_invented"]
        )

    def test_operational_promotes_to_generalized_on_repeated_cross_context(self):
        result = self.evaluate(
            prior="OPERATIONAL",
            episodes=[
                self.episode(
                    transfer=True,
                    context_id="context-b",
                )
            ],
        )
        self.assertEqual(result["result_state"], "SKILL_STAGE_PROMOTED")
        self.assertEqual(result["resulting_skill_state"], "GENERALIZED")
        self.assertEqual(
            result["result"]["promotion_reason"],
            "REPEATED_SUCCESS_AND_CROSS_CONTEXT_TRANSFER",
        )

    def test_operational_holds_without_repeated_success(self):
        result = self.evaluate(
            prior="OPERATIONAL",
            episodes=[
                self.episode(
                    repeated=False,
                    transfer=True,
                )
            ],
        )
        self.assertEqual(result["resulting_skill_state"], "OPERATIONAL")

    def test_operational_holds_without_cross_context_transfer(self):
        result = self.evaluate(
            prior="OPERATIONAL",
            episodes=[self.episode(transfer=False)],
        )
        self.assertEqual(result["resulting_skill_state"], "OPERATIONAL")

    def test_generalized_promotes_to_automatic_on_full_source_evidence(self):
        result = self.evaluate(
            prior="GENERALIZED",
            episodes=[
                self.episode(
                    transfer=True,
                    spontaneous=True,
                    support_source="SELF_GENERATED",
                )
            ],
        )
        self.assertEqual(result["result_state"], "SKILL_STAGE_PROMOTED")
        self.assertEqual(result["resulting_skill_state"], "AUTOMATIC")
        self.assertEqual(
            result["result"]["promotion_reason"],
            "REPEATED_SUCCESS_CROSS_CONTEXT_AND_SPONTANEOUS",
        )

    def test_generalized_holds_without_spontaneous_execution(self):
        result = self.evaluate(
            prior="GENERALIZED",
            episodes=[
                self.episode(
                    transfer=True,
                    spontaneous=False,
                )
            ],
        )
        self.assertEqual(result["resulting_skill_state"], "GENERALIZED")

    def test_generalized_holds_without_cross_context_transfer(self):
        result = self.evaluate(
            prior="GENERALIZED",
            episodes=[
                self.episode(
                    transfer=False,
                    spontaneous=True,
                )
            ],
        )
        self.assertEqual(result["resulting_skill_state"], "GENERALIZED")

    def test_generalized_holds_without_repeated_success(self):
        result = self.evaluate(
            prior="GENERALIZED",
            episodes=[
                self.episode(
                    repeated=False,
                    transfer=True,
                    spontaneous=True,
                )
            ],
        )
        self.assertEqual(result["resulting_skill_state"], "GENERALIZED")

    def test_automatic_state_holds_without_further_promotion(self):
        result = self.evaluate(
            prior="AUTOMATIC",
            episodes=[
                self.episode(
                    transfer=True,
                    spontaneous=True,
                )
            ],
        )
        self.assertEqual(result["result_state"], "SKILL_ALREADY_AUTOMATIC")
        self.assertEqual(result["resulting_skill_state"], "AUTOMATIC")
        self.assertFalse(result["promotion_applied"])

    def test_no_episode_data_is_explicit_unknown_no_data(self):
        result = self.evaluate(prior="LEARNING", episodes=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_AUTOMATICITY_DATA",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(result["promotion_applied"])

    def test_historical_only_evidence_cannot_promote_live_state(self):
        result = self.evaluate(
            prior="LEARNING",
            episodes=[self.episode(historical=True)],
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_AUTOMATICITY_RECEIPT_ONLY",
        )
        self.assertEqual(result["resulting_skill_state"], "LEARNING")
        self.assertFalse(result["promotion_applied"])

    def test_historical_repeated_success_does_not_combine_with_live_single_success(self):
        result = self.evaluate(
            prior="LEARNING",
            episodes=[
                self.episode(
                    episode_id="historical",
                    historical=True,
                    repeated=True,
                    observed_at="2026-09-11T20:00:00-05:00",
                ),
                self.episode(
                    episode_id="live",
                    repeated=False,
                    source_ref="C09:live-single-success",
                ),
            ],
        )
        self.assertEqual(result["resulting_skill_state"], "LEARNING")

    def test_explicit_contradiction_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(contradictory=True)],
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_AUTOMATICITY_EVIDENCE",
        )
        self.assertEqual(
            result["status"],
            "CONTRADICTION_PRESERVED",
        )
        self.assertFalse(result["promotion_applied"])

    def test_engine_assisted_spontaneous_claim_is_preserved_as_conflict(self):
        result = self.evaluate(
            prior="GENERALIZED",
            episodes=[
                self.episode(
                    transfer=True,
                    spontaneous=True,
                    support_source="GROWTH_ENGINE",
                    engine_exposure="BEHAVIORALLY_LINKED",
                )
            ],
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_AUTOMATICITY_EVIDENCE",
        )
        self.assertEqual(
            result["result"]["observer_effect_conflict_episode_ids"],
            ["episode-1"],
        )
        self.assertFalse(result["promotion_applied"])

    def test_observer_effect_conflict_counts_as_contradiction(self):
        result = self.evaluate(
            prior="GENERALIZED",
            episodes=[
                self.episode(
                    transfer=True,
                    spontaneous=True,
                    support_source="GROWTH_ENGINE",
                    engine_exposure="BEHAVIORALLY_LINKED",
                )
            ],
        )
        self.assertEqual(result["contradictory_episode_count"], 1)

    def test_same_episode_explicit_and_observer_conflict_counts_once(self):
        result = self.evaluate(
            prior="GENERALIZED",
            episodes=[
                self.episode(
                    transfer=True,
                    spontaneous=True,
                    support_source="GROWTH_ENGINE",
                    contradictory=True,
                )
            ],
        )
        self.assertEqual(result["contradictory_episode_count"], 1)

    def test_engine_assisted_success_can_support_nonautomatic_progress(self):
        result = self.evaluate(
            prior="LEARNING",
            episodes=[
                self.episode(
                    support_source="GROWTH_ENGINE",
                    engine_exposure="BEHAVIORALLY_LINKED",
                )
            ],
        )
        self.assertEqual(result["resulting_skill_state"], "OPERATIONAL")
        self.assertTrue(
            result["result"]["progression_evidence"][
                "engine_assisted_success_observed"
            ]
        )

    def test_engine_assisted_success_alone_does_not_prove_automaticity(self):
        result = self.evaluate(
            prior="GENERALIZED",
            episodes=[
                self.episode(
                    transfer=True,
                    spontaneous=False,
                    support_source="GROWTH_ENGINE",
                )
            ],
        )
        self.assertEqual(result["resulting_skill_state"], "GENERALIZED")
        self.assertFalse(
            result["metadata"][
                "engine_assisted_success_alone_proves_automaticity"
            ]
        )

    def test_displayed_engine_output_does_not_equal_internalized(self):
        result = self.evaluate(
            episodes=[
                self.episode(
                    engine_exposure="DISPLAYED",
                    repeated=False,
                )
            ],
        )
        self.assertFalse(result["metadata"]["displayed_equals_read"])
        self.assertFalse(result["metadata"]["displayed_equals_internalized"])

    def test_generated_engine_exposure_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(engine_exposure="GENERATED")]
        )
        self.assertEqual(result["episodes"][0]["engine_exposure"], "GENERATED")

    def test_acknowledged_engine_exposure_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(engine_exposure="ACKNOWLEDGED")]
        )
        self.assertEqual(
            result["episodes"][0]["engine_exposure"],
            "ACKNOWLEDGED",
        )

    def test_behaviorally_linked_engine_exposure_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(engine_exposure="BEHAVIORALLY_LINKED")]
        )
        self.assertEqual(
            result["episodes"][0]["engine_exposure"],
            "BEHAVIORALLY_LINKED",
        )

    def test_unknown_engine_exposure_is_preserved(self):
        result = self.evaluate()
        self.assertEqual(result["episodes"][0]["engine_exposure"], "UNKNOWN")

    def test_self_generated_support_is_preserved(self):
        result = self.evaluate()
        self.assertEqual(
            result["episodes"][0]["support_source"],
            "SELF_GENERATED",
        )

    def test_friend_support_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(support_source="FRIEND")]
        )
        self.assertEqual(result["episodes"][0]["support_source"], "FRIEND")

    def test_ellie_support_is_preserved_without_ellie_state_inference(self):
        result = self.evaluate(
            episodes=[self.episode(support_source="ELLIE")]
        )
        self.assertEqual(result["episodes"][0]["support_source"], "ELLIE")
        self.assertFalse(result["result"]["ellie_state_inferred"])

    def test_multiple_support_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(support_source="MULTIPLE")]
        )
        self.assertEqual(result["episodes"][0]["support_source"], "MULTIPLE")

    def test_other_external_support_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(support_source="OTHER_EXTERNAL")]
        )
        self.assertEqual(
            result["episodes"][0]["support_source"],
            "OTHER_EXTERNAL",
        )

    def test_none_support_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(support_source="NONE")]
        )
        self.assertEqual(result["episodes"][0]["support_source"], "NONE")

    def test_behavior_episode_kind_is_supported(self):
        result = self.evaluate()
        self.assertEqual(result["episodes"][0]["signal_kind"], "BEHAVIOR_EPISODE")

    def test_skill_observation_kind_is_supported(self):
        result = self.evaluate(
            episodes=[self.episode(kind="SKILL_OBSERVATION")]
        )
        self.assertEqual(
            result["episodes"][0]["signal_kind"],
            "SKILL_OBSERVATION",
        )

    def test_learning_review_kind_is_supported(self):
        result = self.evaluate(
            episodes=[self.episode(kind="LEARNING_REVIEW")]
        )
        self.assertEqual(
            result["episodes"][0]["signal_kind"],
            "LEARNING_REVIEW",
        )

    def test_context_id_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(context_id="work-stressor")]
        )
        self.assertEqual(result["episodes"][0]["context_id"], "work-stressor")

    def test_behavior_description_is_preserved_verbatim(self):
        value = "Skill executed successfully in a second real-world context."
        result = self.evaluate(
            episodes=[self.episode(behavior_description=value)]
        )
        self.assertEqual(
            result["episodes"][0]["behavior_description"],
            value,
        )

    def test_source_summary_and_tier_are_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(source_tier="tier2")]
        )
        self.assertIn(
            "Repeated successful behavior",
            result["episodes"][0]["source_quote_or_summary"],
        )
        self.assertEqual(result["episodes"][0]["source_tier"], "tier2")

    def test_progression_evidence_is_persisted(self):
        result = self.evaluate(
            prior="GENERALIZED",
            episodes=[
                self.episode(
                    transfer=True,
                    spontaneous=True,
                )
            ],
        )
        evidence = result["result"]["progression_evidence"]
        self.assertTrue(evidence["attempt_behavior_observed"])
        self.assertTrue(evidence["repeated_success_observed"])
        self.assertTrue(evidence["cross_context_transfer_observed"])
        self.assertTrue(evidence["spontaneous_execution_observed"])

    def test_unresolved_episode_is_counted(self):
        result = self.evaluate(
            episodes=[
                self.episode(
                    attempt=None,
                    behavior=None,
                    success=None,
                    repeated=None,
                    transfer=None,
                    spontaneous=None,
                )
            ],
        )
        self.assertEqual(result["unresolved_episode_count"], 1)

    def test_historical_episode_count_is_persisted(self):
        result = self.evaluate(
            episodes=[
                self.episode(
                    episode_id="historical",
                    historical=True,
                ),
                self.episode(
                    episode_id="live",
                    source_ref="C09:live",
                ),
            ],
        )
        self.assertEqual(result["historical_episode_count"], 1)
        self.assertEqual(result["live_episode_count"], 1)

    def test_progression_does_not_mutate_cap_168_receipt(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["evaluation_mutates_cap_168_receipt"]
        )
        self.assertFalse(result["result"]["cap_168_receipt_mutated"])
        self.assertFalse(result["cap_168_receipt_mutated"])

    def test_progression_does_not_infer_ellie_state(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["thor_state_equals_ellie_state"])
        self.assertFalse(result["result"]["ellie_state_inferred"])
        self.assertFalse(result["ellie_state_mutated"])

    def test_progression_does_not_move_relationship_wall(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["progression_implies_relationship_movement"]
        )
        self.assertFalse(
            result["result"]["relationship_wall_motion_performed"]
        )
        self.assertFalse(result["relationship_wall_mutated"])

    def test_progression_does_not_imply_counterpart_desire(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "progression_implies_counterpart_desire"
            ]
        )

    def test_progression_does_not_imply_selection_enactment_or_consent(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["progression_implies_selection"])
        self.assertFalse(metadata["progression_implies_enactment"])
        self.assertFalse(metadata["progression_implies_consent"])

    def test_progression_does_not_redefine_gates_or_consent(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["gate_motion_performed"])
        self.assertFalse(result["result"]["consent_change_performed"])
        self.assertFalse(result["gates_mutated"])
        self.assertFalse(result["consent_mutated"])

    def test_progression_does_not_mutate_calibration(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["calibration_change_performed"])
        self.assertFalse(result["calibration_mutated"])

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["cap_168_growth_skill_state_implemented_here"])
        self.assertFalse(
            metadata["cap_170_growth_candidate_generation_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_171_candidate_competition_implemented_here"]
        )

    def test_invalid_prior_skill_state_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "prior_skill_state"):
            self.evaluate(prior="MASTERED")

    def test_invalid_signal_kind_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "signal_kind"):
            self.evaluate(
                episodes=[self.episode(kind="INFERENCE")]
            )

    def test_invalid_support_source_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "support_source"):
            self.evaluate(
                episodes=[self.episode(support_source="ORACLE")]
            )

    def test_invalid_engine_exposure_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "engine_exposure"):
            self.evaluate(
                episodes=[self.episode(engine_exposure="INTERNALIZED")]
            )

    def test_invalid_source_tier_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                episodes=[self.episode(source_tier="tier9")]
            )

    def test_attempt_observed_must_be_boolean_or_null(self):
        bad = self.episode()
        bad["attempt_observed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(episodes=[bad])

    def test_behavior_observed_must_be_boolean_or_null(self):
        bad = self.episode()
        bad["behavior_observed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(episodes=[bad])

    def test_successful_behavior_must_be_boolean_or_null(self):
        bad = self.episode()
        bad["successful_behavior"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(episodes=[bad])

    def test_repeated_success_must_be_boolean_or_null(self):
        bad = self.episode()
        bad["repeated_success_observed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(episodes=[bad])

    def test_cross_context_transfer_must_be_boolean_or_null(self):
        bad = self.episode()
        bad["cross_context_transfer_observed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(episodes=[bad])

    def test_spontaneous_execution_must_be_boolean_or_null(self):
        bad = self.episode()
        bad["spontaneous_execution_observed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(episodes=[bad])

    def test_historical_flag_must_be_boolean(self):
        bad = self.episode()
        bad["historical"] = "yes"
        with self.assertRaisesRegex(ValueError, "historical must be boolean"):
            self.evaluate(episodes=[bad])

    def test_contradictory_flag_must_be_boolean(self):
        bad = self.episode()
        bad["contradictory"] = "yes"
        with self.assertRaisesRegex(ValueError, "contradictory must be boolean"):
            self.evaluate(episodes=[bad])

    def test_required_episode_context_and_provenance_fail_closed(self):
        bad = self.episode()
        bad["context_id"] = ""
        with self.assertRaisesRegex(ValueError, "context/provenance"):
            self.evaluate(episodes=[bad])
        bad = self.episode()
        bad["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, "context/provenance"):
            self.evaluate(episodes=[bad])

    def test_conflicting_duplicate_episode_id_fails_closed(self):
        first = self.episode()
        second = self.episode(transfer=True)
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            self.evaluate(episodes=[first, second])

    def test_equivalent_duplicate_episode_deduplicates_within_receipt(self):
        episode = self.episode()
        result = self.evaluate(episodes=[episode, dict(episode)])
        self.assertEqual(len(result["episodes"]), 1)
        self.assertEqual(result["live_episode_count"], 1)

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_episode_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            episodes=[
                self.episode(
                    transfer=True,
                    source_ref="C09:changed-automaticity",
                )
            ]
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_prior_state_creates_new_receipt(self):
        first = self.evaluate(prior="LEARNING")
        second = self.evaluate(prior="OPERATIONAL")
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_horizon_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(horizon="2026-09-13T08:00:00-05:00")
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_skill_identity_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            skill_id="branch-containment",
            skill_name="Branch containment",
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_identical_evidence_in_different_relation_does_not_collide(self):
        first = self.evaluate()
        relation = self.store.create_relation(
            person_a_id="person-thor-2",
            person_b_id="person-els-2",
            label="Second relation",
        )
        second = self.engine.evaluate(
            relation_id=relation["relation_id"],
            skill_id="correct-attribution",
            skill_name="Correct attribution",
            prior_skill_state="LEARNING",
            state_horizon="2026-09-12T21:35:00-05:00",
            episodes=[self.episode()],
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(
            first["evaluation_fingerprint"],
            second["evaluation_fingerprint"],
        )

    def test_row_tamper_is_detected_and_blocks_dedupe(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE skill_automaticity_evaluations
                SET resulting_skill_state='AUTOMATIC'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "resulting_skill_state_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.evaluate()

    def test_manifest_episode_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM skill_automaticity_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["episodes"][0]["repeated_success_observed"] = False
            con.execute(
                """
                UPDATE skill_automaticity_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("episodes_payload_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_manifest_relation_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM skill_automaticity_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["relation_id"] = "tampered-relation"
            con.execute(
                """
                UPDATE skill_automaticity_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("relation_id_mismatch", verification["errors"])

    def test_result_progression_evidence_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT result_json
                FROM skill_automaticity_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            result = json.loads(row["result_json"])
            result["progression_evidence"]["repeated_success_observed"] = False
            con.execute(
                """
                UPDATE skill_automaticity_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(result), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "progression_evidence_mismatch",
            verification["errors"],
        )

    def test_list_returns_persisted_receipt(self):
        item = self.evaluate()
        items = self.engine.list_evaluations(self.relation_id)
        self.assertIn(
            item["evaluation_id"],
            [value["evaluation_id"] for value in items],
        )

    def test_list_can_filter_by_skill_id(self):
        first = self.evaluate()
        self.evaluate(
            skill_id="branch-containment",
            skill_name="Branch containment",
        )
        items = self.engine.list_evaluations(
            self.relation_id,
            skill_id="correct-attribution",
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["evaluation_id"], first["evaluation_id"])

    def test_relation_must_exist(self):
        with self.assertRaises(KeyError):
            self.engine.evaluate(
                relation_id="missing-relation",
                skill_id="skill",
                skill_name="Skill",
                prior_skill_state="LEARNING",
                state_horizon="2026-09-12",
                episodes=[self.episode()],
            )

    def test_required_evaluation_identity_fails_closed(self):
        base = {
            "relation_id": self.relation_id,
            "skill_id": "skill",
            "skill_name": "Skill",
            "prior_skill_state": "LEARNING",
            "state_horizon": "2026-09-12",
            "episodes": [self.episode()],
        }
        for key in (
            "relation_id",
            "skill_id",
            "skill_name",
            "prior_skill_state",
            "state_horizon",
        ):
            payload = dict(base)
            payload[key] = ""
            with self.assertRaisesRegex(ValueError, ERROR):
                self.engine.evaluate(**payload)

    def test_authority_and_source_contract_are_explicit(self):
        result = self.evaluate()
        self.assertEqual(result["metadata"]["authority"], "THOR_SIDE_ONLY")
        self.assertEqual(
            result["metadata"]["owner"],
            "Growth Learning/Skill Learning",
        )
        contract = result["source_manifest"]["source_contract"]
        self.assertEqual(contract["skill_state_order"], SKILL_STATE_ORDER)
        self.assertEqual(
            contract["progression_loop"],
            "attempt -> behavior observation -> cross-context transfer -> stage promotion",
        )
        self.assertEqual(
            contract["maximum_stage_advance_per_evaluation"],
            1,
        )
        self.assertFalse(contract["numeric_repetition_threshold_required"])
        self.assertTrue(
            contract[
                "engine_assistance_does_not_prove_spontaneous_automation"
            ]
        )
        self.assertTrue(contract["thor_state_is_not_ellie_state"])


if __name__ == "__main__":
    unittest.main()
