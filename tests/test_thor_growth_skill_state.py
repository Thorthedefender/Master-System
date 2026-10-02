import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_thor_growth_skill_state import (
    ERROR,
    SCHEMA,
    SKILL_STATE_ORDER,
    ThorGrowthSkillStateEngine,
)


class ThorGrowthSkillStateEngineTests(unittest.TestCase):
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
        self.engine = ThorGrowthSkillStateEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def signal(
        *,
        signal_id="signal-1",
        kind="BEHAVIOR_EPISODE",
        state="LEARNING",
        attempted=True,
        behavior_observed=True,
        successful=True,
        transfer=False,
        support_source="SELF_GENERATED",
        context_label="local negative signal stayed local",
        behavior_description=(
            "Thor identified the correct router and contained the update "
            "without whole-system collapse."
        ),
        source_ref="RC7/C09:skill-episode",
        source_tier="tier1",
        source_horizon="2026-09-12T21:35:00-05:00",
        observed_at="2026-09-12T20:15:00-05:00",
        historical=False,
        contradictory=False,
        summary="Correct-attribution skill observed in a behavior episode.",
    ):
        return {
            "signal_id": signal_id,
            "signal_kind": kind,
            "skill_state": state,
            "attempted": attempted,
            "behavior_observed": behavior_observed,
            "successful_behavior": successful,
            "cross_context_transfer_observed": transfer,
            "support_source": support_source,
            "context_label": context_label,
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
        signals=None,
        skill_id="correct-attribution",
        skill_name="Correct attribution",
        horizon="2026-09-12T21:35:00-05:00",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            skill_id=skill_id,
            skill_name=skill_name,
            state_horizon=horizon,
            signals=[self.signal()] if signals is None else signals,
        )

    def test_learning_state_is_observed(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "THOR_GROWTH_SKILL_STATE_OBSERVED",
        )
        self.assertEqual(result["current_skill_state"], "LEARNING")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertTrue(result["verification"]["ok"])

    def test_skill_state_order_is_frozen(self):
        result = self.evaluate()
        self.assertEqual(
            result["result"]["skill_state_order"],
            [
                "UNKNOWN",
                "LEARNING",
                "OPERATIONAL",
                "GENERALIZED",
                "AUTOMATIC",
            ],
        )
        self.assertEqual(result["metadata"]["skill_state_order"], SKILL_STATE_ORDER)

    def test_explicit_unknown_state_is_preserved(self):
        result = self.evaluate(
            signals=[self.signal(state="UNKNOWN")]
        )
        self.assertEqual(
            result["result_state"],
            "THOR_GROWTH_SKILL_STATE_OBSERVED",
        )
        self.assertEqual(result["current_skill_state"], "UNKNOWN")

    def test_operational_state_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(state="OPERATIONAL")]
        )
        self.assertEqual(result["current_skill_state"], "OPERATIONAL")

    def test_generalized_state_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(state="GENERALIZED")]
        )
        self.assertEqual(result["current_skill_state"], "GENERALIZED")

    def test_automatic_state_is_supported_when_explicit_source_says_so(self):
        result = self.evaluate(
            signals=[self.signal(state="AUTOMATIC")]
        )
        self.assertEqual(result["current_skill_state"], "AUTOMATIC")
        self.assertFalse(result["result"]["stage_promotion_performed"])

    def test_behavior_episode_input_is_supported(self):
        result = self.evaluate()
        self.assertEqual(
            result["signals"][0]["signal_kind"],
            "BEHAVIOR_EPISODE",
        )

    def test_self_report_input_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(kind="SELF_REPORT")]
        )
        self.assertEqual(result["signals"][0]["signal_kind"], "SELF_REPORT")

    def test_skill_observation_input_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(kind="SKILL_OBSERVATION")]
        )
        self.assertEqual(
            result["signals"][0]["signal_kind"],
            "SKILL_OBSERVATION",
        )

    def test_latest_time_ordered_state_wins_without_contradiction(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    signal_id="earlier",
                    state="LEARNING",
                    observed_at="2026-09-12T19:00:00-05:00",
                ),
                self.signal(
                    signal_id="later",
                    state="OPERATIONAL",
                    observed_at="2026-09-12T20:00:00-05:00",
                    source_ref="C09:later-skill-state",
                ),
            ]
        )
        self.assertEqual(result["current_skill_state"], "OPERATIONAL")
        self.assertFalse(result["result"]["same_horizon_conflict"])
        self.assertEqual(
            result["result_state"],
            "THOR_GROWTH_SKILL_STATE_OBSERVED",
        )

    def test_reverse_time_state_change_is_preserved_as_source_history(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    signal_id="earlier",
                    state="GENERALIZED",
                    observed_at="2026-09-12T19:00:00-05:00",
                ),
                self.signal(
                    signal_id="later",
                    state="LEARNING",
                    observed_at="2026-09-12T20:00:00-05:00",
                    source_ref="C09:later-regression-observation",
                ),
            ]
        )
        self.assertEqual(result["current_skill_state"], "LEARNING")
        self.assertFalse(result["result"]["same_horizon_conflict"])

    def test_same_horizon_conflicting_states_are_preserved(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    signal_id="state-a",
                    state="LEARNING",
                    observed_at="2026-09-12T20:00:00-05:00",
                ),
                self.signal(
                    signal_id="state-b",
                    state="OPERATIONAL",
                    observed_at="2026-09-12T20:00:00-05:00",
                    source_ref="C09:conflicting-skill-state",
                ),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_GROWTH_SKILL_STATE",
        )
        self.assertEqual(
            result["status"],
            "CONTRADICTION_PRESERVED",
        )
        self.assertEqual(result["current_skill_state"], "UNKNOWN")
        self.assertTrue(result["result"]["same_horizon_conflict"])

    def test_same_horizon_matching_states_are_not_conflict(self):
        result = self.evaluate(
            signals=[
                self.signal(signal_id="state-a", state="OPERATIONAL"),
                self.signal(
                    signal_id="state-b",
                    state="OPERATIONAL",
                    source_ref="C09:matching-skill-state",
                ),
            ]
        )
        self.assertEqual(result["current_skill_state"], "OPERATIONAL")
        self.assertFalse(result["result"]["same_horizon_conflict"])

    def test_explicit_contradiction_flag_is_preserved(self):
        result = self.evaluate(
            signals=[self.signal(contradictory=True)]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_GROWTH_SKILL_STATE",
        )
        self.assertEqual(result["contradictory_signal_count"], 1)

    def test_no_data_is_explicit_unknown(self):
        result = self.evaluate(signals=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_GROWTH_SKILL_DATA",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(result["current_skill_state"], "UNKNOWN")

    def test_successful_episode_without_explicit_state_does_not_promote(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    state=None,
                    attempted=True,
                    behavior_observed=True,
                    successful=True,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_GROWTH_SKILL_STATE",
        )
        self.assertEqual(result["current_skill_state"], "UNKNOWN")
        self.assertEqual(result["unresolved_signal_count"], 1)
        self.assertFalse(result["result"]["stage_promotion_performed"])

    def test_repeated_success_without_explicit_state_does_not_promote(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    signal_id="success-1",
                    state=None,
                    successful=True,
                    observed_at="2026-09-12T19:00:00-05:00",
                ),
                self.signal(
                    signal_id="success-2",
                    state=None,
                    successful=True,
                    observed_at="2026-09-12T20:00:00-05:00",
                    source_ref="C09:success-two",
                ),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_GROWTH_SKILL_STATE",
        )
        self.assertTrue(
            result["metadata"]["repeated_success_auto_promotes"] is False
        )

    def test_cross_context_transfer_does_not_promote_here(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    state=None,
                    transfer=True,
                    successful=True,
                    context_label="new context",
                )
            ]
        )
        self.assertEqual(result["current_skill_state"], "UNKNOWN")
        self.assertFalse(
            result["metadata"]["cross_context_transfer_auto_promotes"]
        )
        self.assertFalse(
            result["result"]["automaticity_progression_adjudicated"]
        )

    def test_growth_engine_support_does_not_prove_automaticity(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    state=None,
                    support_source="GROWTH_ENGINE",
                    successful=True,
                )
            ]
        )
        self.assertEqual(result["current_skill_state"], "UNKNOWN")
        self.assertFalse(
            result["metadata"]["engine_assistance_auto_proves_automaticity"]
        )

    def test_self_generated_support_is_preserved(self):
        result = self.evaluate()
        self.assertEqual(
            result["signals"][0]["support_source"],
            "SELF_GENERATED",
        )

    def test_growth_engine_support_is_preserved(self):
        result = self.evaluate(
            signals=[self.signal(support_source="GROWTH_ENGINE")]
        )
        self.assertEqual(
            result["signals"][0]["support_source"],
            "GROWTH_ENGINE",
        )

    def test_friend_support_is_preserved(self):
        result = self.evaluate(
            signals=[self.signal(support_source="FRIEND")]
        )
        self.assertEqual(result["signals"][0]["support_source"], "FRIEND")

    def test_ellie_support_is_preserved_without_counterpart_inference(self):
        result = self.evaluate(
            signals=[self.signal(support_source="ELLIE")]
        )
        self.assertEqual(result["signals"][0]["support_source"], "ELLIE")
        self.assertFalse(result["result"]["ellie_state_inferred"])

    def test_multiple_support_is_preserved(self):
        result = self.evaluate(
            signals=[self.signal(support_source="MULTIPLE")]
        )
        self.assertEqual(result["signals"][0]["support_source"], "MULTIPLE")

    def test_unknown_support_is_preserved(self):
        result = self.evaluate(
            signals=[self.signal(support_source="UNKNOWN")]
        )
        self.assertEqual(result["signals"][0]["support_source"], "UNKNOWN")

    def test_behavior_description_is_preserved_verbatim(self):
        value = "Local negative data stayed local without global collapse."
        result = self.evaluate(
            signals=[self.signal(behavior_description=value)]
        )
        self.assertEqual(
            result["result"]["behavior_episodes"][0][
                "behavior_description"
            ],
            value,
        )

    def test_context_label_is_preserved_verbatim(self):
        value = "boundary-as-local-route constraint"
        result = self.evaluate(
            signals=[self.signal(context_label=value)]
        )
        self.assertEqual(
            result["result"]["behavior_episodes"][0]["context_label"],
            value,
        )

    def test_source_summary_and_tier_are_preserved(self):
        result = self.evaluate(
            signals=[self.signal(source_tier="tier2")]
        )
        self.assertIn(
            "Correct-attribution skill",
            result["signals"][0]["source_quote_or_summary"],
        )
        self.assertEqual(result["signals"][0]["source_tier"], "tier2")

    def test_historical_only_skill_state_does_not_become_live(self):
        result = self.evaluate(
            signals=[self.signal(historical=True, state="GENERALIZED")]
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_GROWTH_SKILL_RECEIPT_ONLY",
        )
        self.assertEqual(result["status"], "HISTORICAL_ONLY")
        self.assertEqual(result["current_skill_state"], "UNKNOWN")
        self.assertEqual(
            result["result"]["latest_historical_states"],
            ["GENERALIZED"],
        )

    def test_historical_automatic_does_not_override_live_learning(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    signal_id="historical-auto",
                    state="AUTOMATIC",
                    historical=True,
                    observed_at="2026-09-10T20:00:00-05:00",
                ),
                self.signal(
                    signal_id="live-learning",
                    state="LEARNING",
                    source_ref="C09:live-learning",
                    observed_at="2026-09-12T20:00:00-05:00",
                ),
            ]
        )
        self.assertEqual(result["current_skill_state"], "LEARNING")

    def test_unresolved_episode_does_not_override_latest_explicit_state(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    signal_id="explicit",
                    state="OPERATIONAL",
                    observed_at="2026-09-12T19:00:00-05:00",
                ),
                self.signal(
                    signal_id="unresolved",
                    state=None,
                    source_ref="C09:unresolved-later-episode",
                    observed_at="2026-09-12T20:00:00-05:00",
                ),
            ]
        )
        self.assertEqual(result["current_skill_state"], "OPERATIONAL")
        self.assertEqual(result["unresolved_signal_count"], 1)

    def test_no_numeric_skill_score_is_invented(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["numeric_skill_score_invented"]
        )
        self.assertNotIn("skill_score", result["result"])

    def test_displayed_does_not_equal_internalized_contract(self):
        self.assertFalse(
            self.evaluate()["metadata"]["displayed_equals_internalized"]
        )

    def test_historical_vulnerability_does_not_auto_become_active(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "historical_vulnerability_auto_becomes_active"
            ]
        )

    def test_stage_promotion_is_explicitly_owned_by_cap_169(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["state_promotion_owned_here"])
        self.assertIn(
            "CAP-169",
            result["metadata"]["stage_promotion_owner"],
        )
        self.assertTrue(
            result["source_manifest"]["source_contract"][
                "cap_169_owns_stage_promotion"
            ]
        )

    def test_thor_skill_state_does_not_infer_ellie_state(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["thor_state_equals_ellie_state"])
        self.assertFalse(result["result"]["ellie_state_inferred"])
        self.assertFalse(result["ellie_state_mutated"])

    def test_skill_state_does_not_move_relationship_wall(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["skill_state_implies_relationship_movement"]
        )
        self.assertFalse(
            result["result"]["relationship_wall_motion_performed"]
        )
        self.assertFalse(result["relationship_wall_mutated"])

    def test_skill_state_does_not_imply_counterpart_desire(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "skill_state_implies_counterpart_desire"
            ]
        )

    def test_skill_state_does_not_imply_selection_enactment_or_consent(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["skill_state_implies_selection"])
        self.assertFalse(metadata["skill_state_implies_enactment"])
        self.assertFalse(metadata["skill_state_implies_consent"])

    def test_skill_state_does_not_redefine_gates_or_consent(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["gate_motion_performed"])
        self.assertFalse(result["result"]["consent_change_performed"])
        self.assertFalse(result["gates_mutated"])
        self.assertFalse(result["consent_mutated"])

    def test_skill_state_does_not_mutate_calibration(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["calibration_change_performed"])
        self.assertFalse(result["calibration_mutated"])

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_163_activation_alarm_implemented_here",
            "cap_164_regulation_state_implemented_here",
            "cap_165_suppression_regulation_implemented_here",
            "cap_166_recovery_state_implemented_here",
            "cap_167_ordinary_life_functioning_implemented_here",
            "cap_169_skill_automaticity_implemented_here",
            "cap_170_growth_candidate_generation_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_invalid_signal_kind_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "signal_kind"):
            self.evaluate(
                signals=[self.signal(kind="INFERENCE")]
            )

    def test_invalid_skill_state_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "skill_state"):
            self.evaluate(
                signals=[self.signal(state="MASTERED")]
            )

    def test_invalid_support_source_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "support_source"):
            self.evaluate(
                signals=[self.signal(support_source="ORACLE")]
            )

    def test_invalid_source_tier_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                signals=[self.signal(source_tier="tier9")]
            )

    def test_attempted_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["attempted"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_behavior_observed_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["behavior_observed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_successful_behavior_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["successful_behavior"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_cross_context_transfer_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["cross_context_transfer_observed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_historical_flag_must_be_boolean(self):
        bad = self.signal()
        bad["historical"] = "yes"
        with self.assertRaisesRegex(ValueError, "historical must be boolean"):
            self.evaluate(signals=[bad])

    def test_contradictory_flag_must_be_boolean(self):
        bad = self.signal()
        bad["contradictory"] = "yes"
        with self.assertRaisesRegex(ValueError, "contradictory must be boolean"):
            self.evaluate(signals=[bad])

    def test_required_signal_provenance_fails_closed(self):
        bad = self.signal()
        bad["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.evaluate(signals=[bad])

    def test_conflicting_duplicate_signal_id_fails_closed(self):
        first = self.signal()
        second = self.signal(state="OPERATIONAL")
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            self.evaluate(signals=[first, second])

    def test_equivalent_duplicate_signal_deduplicates_within_receipt(self):
        signal = self.signal()
        result = self.evaluate(signals=[signal, dict(signal)])
        self.assertEqual(len(result["signals"]), 1)
        self.assertEqual(result["live_signal_count"], 1)

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_signal_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            signals=[
                self.signal(
                    state="OPERATIONAL",
                    source_ref="C09:changed-skill-source",
                )
            ]
        )
        self.assertNotEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

    def test_changed_horizon_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            horizon="2026-09-13T08:00:00-05:00"
        )
        self.assertNotEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )

    def test_changed_skill_id_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            skill_id="branch-containment",
            skill_name="Branch containment",
        )
        self.assertNotEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )

    def test_changed_skill_name_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            skill_name="Correct attribution skill",
        )
        self.assertNotEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )

    def test_row_tamper_is_detected_and_blocks_dedupe(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE thor_growth_skill_evaluations
                SET current_skill_state='AUTOMATIC'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "current_skill_state_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "readback verification failed",
        ):
            self.evaluate()

    def test_manifest_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM thor_growth_skill_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["signals"][0]["skill_state"] = "AUTOMATIC"
            con.execute(
                """
                UPDATE thor_growth_skill_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("signals_payload_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_skill_identity_manifest_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM thor_growth_skill_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["skill_id"] = "tampered-skill"
            con.execute(
                """
                UPDATE thor_growth_skill_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("skill_id_mismatch", verification["errors"])

    def test_latest_state_payload_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT result_json
                FROM thor_growth_skill_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            result = json.loads(row["result_json"])
            result["latest_live_states"] = ["AUTOMATIC"]
            con.execute(
                """
                UPDATE thor_growth_skill_evaluations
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
            "latest_live_states_mismatch",
            verification["errors"],
        )

    def test_identical_skill_evidence_in_different_relation_does_not_collide(self):
        first = self.evaluate()
        second_relation = self.store.create_relation(
            person_a_id="person-thor-2",
            person_b_id="person-els-2",
            label="Second relation",
        )
        second = self.engine.evaluate(
            relation_id=second_relation["relation_id"],
            skill_id="correct-attribution",
            skill_name="Correct attribution",
            state_horizon="2026-09-12T21:35:00-05:00",
            signals=[self.signal()],
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(
            first["evaluation_fingerprint"],
            second["evaluation_fingerprint"],
        )

    def test_relation_identity_manifest_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM thor_growth_skill_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["relation_id"] = "tampered-relation"
            con.execute(
                """
                UPDATE thor_growth_skill_evaluations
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
                state_horizon="2026-09-12",
                signals=[self.signal()],
            )

    def test_required_evaluation_identity_fails_closed(self):
        base = {
            "relation_id": self.relation_id,
            "skill_id": "skill",
            "skill_name": "Skill",
            "state_horizon": "2026-09-12",
            "signals": [self.signal()],
        }
        for key in (
            "relation_id",
            "skill_id",
            "skill_name",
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
            "Thor Engine/Skill Model",
        )
        contract = result["source_manifest"]["source_contract"]
        self.assertEqual(contract["skill_state_order"], SKILL_STATE_ORDER)
        self.assertTrue(
            contract["repeated_success_does_not_auto_promote"]
        )
        self.assertTrue(
            contract["cross_context_transfer_does_not_auto_promote"]
        )
        self.assertTrue(contract["cap_169_owns_stage_promotion"])
        self.assertTrue(
            contract["engine_assistance_is_not_spontaneous_automaticity"]
        )
        self.assertTrue(contract["thor_state_is_not_ellie_state"])


if __name__ == "__main__":
    unittest.main()
