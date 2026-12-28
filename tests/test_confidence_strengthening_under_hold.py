import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_confidence_strengthening_under_hold import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    ConfidenceStrengtheningUnderHoldEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class ConfidenceStrengtheningUnderHoldEngineTests(unittest.TestCase):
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
        self.engine = ConfidenceStrengtheningUnderHoldEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def state(
        *,
        hold_state="HOLD",
        center=None,
        confidence_state="ESTABLISHED",
        source_tier="tier1",
        runtime_eligible=True,
        source_ref="live-wall:2026-09-18:12:47",
    ):
        if center is None:
            center = [52, 20, 17, 11, 3]
        return {
            "hold_state": hold_state,
            "center": center,
            "confidence_state": confidence_state,
            "source_ref": source_ref,
            "source_horizon": "2026-09-18T12:47:00-05:00",
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    @staticmethod
    def episode(
        *,
        episode_id="ep-1",
        independence_key=None,
        episode_day="2026-09-18",
        direction="SAME_DIRECTION",
        effect="SMALL",
        source_native_effect=None,
        dimensions=None,
        center_held=True,
        boundary=False,
        source_tier="tier1",
        runtime_eligible=True,
        source_ref=None,
        observed_at="2026-09-18T12:46:00-05:00",
    ):
        return {
            "episode_id": episode_id,
            "independence_key": independence_key or episode_id,
            "episode_day": episode_day,
            "observed_at": observed_at,
            "direction": direction,
            "confidence_effect": effect,
            "source_native_effect": source_native_effect,
            "dimensions": (
                ["Availability", "Openness"]
                if dimensions is None
                else dimensions
            ),
            "center_held": center_held,
            "boundary_or_correction_present": boundary,
            "source_ref": source_ref or f"source:{episode_id}",
            "source_horizon": observed_at,
            "source_tier": source_tier,
            "runtime_eligible": runtime_eligible,
        }

    def evaluate(self, *, state=None, episodes=None, lane_key="R"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            lane_key=lane_key,
            current_state=self.state() if state is None else state,
            episode_history=(
                [self.episode()] if episodes is None else episodes
            ),
        )

    def test_same_direction_hold_strengthens_confidence(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "CONFIDENCE_STRENGTHENING_SUPPORTED_UNDER_HOLD",
        )
        self.assertEqual(result["status"], "STRENGTHENING_SUPPORTED")
        self.assertTrue(result["result"]["confidence_strengthening_supported"])
        self.assertEqual(result["latest_explicit_effect"], "SMALL")
        self.assertTrue(result["verification"]["ok"])

    def test_center_and_floor_remain_unchanged(self):
        result = self.evaluate()
        self.assertEqual(result["result"]["center_delta_applied"], 0)
        self.assertEqual(result["result"]["floor_delta_applied"], 0)
        self.assertFalse(result["center_mutated"])
        self.assertFalse(result["floor_mutated"])

    def test_tiny_effect_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(effect="TINY")]
        )
        self.assertEqual(result["latest_explicit_effect"], "TINY")

    def test_small_to_moderate_effect_is_preserved(self):
        result = self.evaluate(
            episodes=[self.episode(effect="SMALL_TO_MODERATE")]
        )
        self.assertEqual(
            result["latest_explicit_effect"],
            "SMALL_TO_MODERATE",
        )

    def test_source_native_other_requires_and_preserves_native_label(self):
        result = self.evaluate(
            episodes=[
                self.episode(
                    effect="SOURCE_NATIVE_OTHER",
                    source_native_effect="UP SMALL-TO-MODERATE",
                )
            ]
        )
        episode = result["episode_history"][0]
        self.assertEqual(
            episode["source_native_effect"],
            "UP SMALL-TO-MODERATE",
        )
        self.assertEqual(
            result["latest_explicit_effect"],
            "SOURCE_NATIVE_OTHER",
        )

    def test_no_explicit_delta_keeps_hold_without_strengthening_claim(self):
        result = self.evaluate(
            episodes=[self.episode(effect="NONE")]
        )
        self.assertEqual(
            result["result_state"],
            "SAME_DIRECTION_HOLD_WITHOUT_EXPLICIT_CONFIDENCE_DELTA",
        )
        self.assertFalse(result["result"]["confidence_strengthening_supported"])

    def test_opposing_evidence_does_not_strengthen(self):
        result = self.evaluate(
            episodes=[self.episode(direction="OPPOSING")]
        )
        self.assertEqual(
            result["result_state"],
            "NO_ELIGIBLE_SAME_DIRECTION_HOLD_EVIDENCE",
        )
        self.assertFalse(result["result"]["confidence_strengthening_supported"])

    def test_mixed_evidence_does_not_strengthen(self):
        result = self.evaluate(
            episodes=[self.episode(direction="MIXED")]
        )
        self.assertEqual(
            result["result_state"],
            "NO_ELIGIBLE_SAME_DIRECTION_HOLD_EVIDENCE",
        )

    def test_boundary_or_correction_episode_is_excluded(self):
        result = self.evaluate(
            episodes=[self.episode(boundary=True)]
        )
        self.assertEqual(
            result["result_state"],
            "NO_ELIGIBLE_SAME_DIRECTION_HOLD_EVIDENCE",
        )
        self.assertFalse(
            result["metadata"][
                "boundary_or_correction_episode_strengthens_confidence"
            ]
        )

    def test_nonheld_episode_is_excluded(self):
        result = self.evaluate(
            episodes=[self.episode(center_held=False)]
        )
        self.assertEqual(
            result["result_state"],
            "NO_ELIGIBLE_SAME_DIRECTION_HOLD_EVIDENCE",
        )

    def test_current_state_not_held_is_not_applicable(self):
        result = self.evaluate(
            state=self.state(hold_state="NOT_HELD")
        )
        self.assertEqual(
            result["result_state"],
            "NOT_APPLICABLE_CENTER_NOT_HELD",
        )
        self.assertEqual(result["status"], "NOT_APPLICABLE")

    def test_unknown_current_hold_state_is_explicit_unknown(self):
        result = self.evaluate(
            state=self.state(hold_state="UNKNOWN")
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_CURRENT_HOLD_STATE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_empty_episode_history_is_explicit_unknown(self):
        result = self.evaluate(episodes=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_EPISODE_HISTORY",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_historical_current_state_is_receipt_only(self):
        result = self.evaluate(
            state=self.state(runtime_eligible=False)
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_CONFIDENCE_RECEIPT_ONLY",
        )
        self.assertFalse(result["result"]["confidence_strengthening_supported"])

    def test_historical_episode_does_not_strengthen_live_confidence(self):
        result = self.evaluate(
            episodes=[self.episode(runtime_eligible=False)]
        )
        self.assertEqual(
            result["result_state"],
            "NO_ELIGIBLE_SAME_DIRECTION_HOLD_EVIDENCE",
        )
        self.assertFalse(
            result["metadata"]["historical_episode_self_promotes_live"]
        )

    def test_multiple_independent_same_direction_episodes_are_counted(self):
        result = self.evaluate(
            episodes=[
                self.episode(episode_id="ep-1", effect="TINY"),
                self.episode(
                    episode_id="ep-2",
                    effect="SMALL",
                    observed_at="2026-09-18T13:30:00-05:00",
                ),
            ]
        )
        self.assertEqual(result["eligible_episode_count"], 2)
        self.assertEqual(result["latest_explicit_effect"], "SMALL")

    def test_cross_day_recurrence_is_reported_without_formula(self):
        result = self.evaluate(
            episodes=[
                self.episode(
                    episode_id="ep-1",
                    episode_day="2026-09-18",
                    observed_at="2026-09-18T12:46:00-05:00",
                ),
                self.episode(
                    episode_id="ep-2",
                    episode_day="2026-09-19",
                    observed_at="2026-09-19T10:37:00-05:00",
                    effect="TINY_TO_SMALL",
                ),
            ]
        )
        self.assertEqual(result["unique_day_count"], 2)
        self.assertTrue(result["result"]["cross_day_recurrence"])
        self.assertFalse(
            result["metadata"]["episode_count_to_confidence_formula_invented"]
        )

    def test_duplicate_episode_deduplicates_when_identical(self):
        ep = self.episode()
        result = self.evaluate(episodes=[ep, dict(ep)])
        self.assertEqual(len(result["episode_history"]), 1)
        self.assertEqual(result["eligible_episode_count"], 1)

    def test_conflicting_duplicate_episode_rejects(self):
        first = self.episode()
        second = dict(first)
        second["confidence_effect"] = "TINY"
        with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
            self.evaluate(episodes=[first, second])

    def test_independence_key_cannot_be_stacked(self):
        with self.assertRaisesRegex(ValueError, "independence_key"):
            self.evaluate(
                episodes=[
                    self.episode(
                        episode_id="ep-1",
                        independence_key="same",
                    ),
                    self.episode(
                        episode_id="ep-2",
                        independence_key="same",
                    ),
                ]
            )

    def test_direction_conflict_is_preserved_not_collapsed(self):
        result = self.evaluate(
            episodes=[
                self.episode(episode_id="positive"),
                self.episode(
                    episode_id="counter",
                    direction="OPPOSING",
                    effect="NONE",
                ),
            ]
        )
        self.assertTrue(result["direction_conflict_present"])
        self.assertTrue(result["result"]["confidence_strengthening_supported"])
        self.assertFalse(result["metadata"]["direction_conflict_collapsed"])

    def test_dimensions_are_explicit_not_inferred(self):
        result = self.evaluate(
            episodes=[
                self.episode(
                    dimensions=["Availability", "Openness", "Willingness"]
                )
            ]
        )
        self.assertEqual(
            result["result"]["targeted_dimensions"],
            ["Availability", "Openness", "Willingness"],
        )
        self.assertNotIn("Selection", result["result"]["targeted_dimensions"])

    def test_visual_comfort_does_not_imply_willingness_or_consent(self):
        result = self.evaluate(
            lane_key="S",
            episodes=[
                self.episode(
                    effect="TINY_TO_SMALL",
                    dimensions=["Traffic", "Availability", "Openness"],
                )
            ],
        )
        self.assertFalse(
            result["metadata"]["visual_comfort_implies_sexual_willingness"]
        )
        self.assertFalse(result["metadata"]["confidence_implies_consent"])
        self.assertEqual(result["result"]["consent_delta_applied"], 0)

    def test_confidence_does_not_imply_selection_or_enactment(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["confidence_implies_selection"])
        self.assertFalse(result["metadata"]["confidence_implies_enactment"])
        self.assertEqual(result["result"]["selection_delta_applied"], 0)
        self.assertEqual(result["result"]["enactment_delta_applied"], 0)

    def test_source_tiers_are_preserved_and_output_is_tier3(self):
        result = self.evaluate(
            state=self.state(source_tier="tier2"),
            episodes=[self.episode(source_tier="tier1")],
        )
        self.assertEqual(result["current_state"]["source_tier"], "tier2")
        self.assertEqual(result["episode_history"][0]["source_tier"], "tier1")
        self.assertEqual(result["metadata"]["output_source_tier"], "tier3")
        self.assertFalse(
            result["metadata"]["derived_output_can_upgrade_source_tier"]
        )

    def test_bad_state_fails_closed(self):
        bad = self.state()
        bad["hold_state"] = "MAYBE"
        with self.assertRaisesRegex(ValueError, "hold_state"):
            self.evaluate(state=bad)
        bad = self.state()
        bad["source_tier"] = "tier9"
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(state=bad)
        bad = self.state()
        bad["runtime_eligible"] = "yes"
        with self.assertRaisesRegex(ValueError, "must be boolean"):
            self.evaluate(state=bad)

    def test_bad_episode_fails_closed(self):
        bad = self.episode()
        bad["episode_day"] = "not-a-date"
        with self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
            self.evaluate(episodes=[bad])
        bad = self.episode()
        bad["direction"] = "UP"
        with self.assertRaisesRegex(ValueError, "direction"):
            self.evaluate(episodes=[bad])
        bad = self.episode()
        bad["confidence_effect"] = "HUGE"
        with self.assertRaisesRegex(ValueError, "confidence_effect"):
            self.evaluate(episodes=[bad])

    def test_source_native_other_requires_label(self):
        with self.assertRaisesRegex(ValueError, "source_native_effect"):
            self.evaluate(
                episodes=[
                    self.episode(
                        effect="SOURCE_NATIVE_OTHER",
                        source_native_effect="",
                    )
                ]
            )

    def test_no_authoritative_mutation_occurs(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "evaluation_mutates_source_evidence",
            "evaluation_mutates_wall_state",
            "evaluation_mutates_center",
            "evaluation_mutates_floor",
            "evaluation_mutates_selection",
            "evaluation_mutates_enactment",
            "evaluation_mutates_consent",
            "evaluation_mutates_calibration_overlay",
            "evaluation_promotes_calibration_profile",
        ):
            self.assertFalse(metadata[key])

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_138_center_hold_implemented_here",
            "cap_196_residual_tracking_implemented_here",
            "cap_197_candidate_staging_implemented_here",
            "cap_198_replay_validation_implemented_here",
            "cap_199_promotion_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])

    def test_changed_episode_or_state_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            episodes=[self.episode(effect="TINY")]
        )
        third = self.evaluate(
            state=self.state(
                confidence_state="STRONGER",
                source_ref="live-wall:changed",
            ),
            episodes=[self.episode(effect="TINY")],
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertNotEqual(second["evaluation_id"], third["evaluation_id"])
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

    def test_tamper_detection_blocks_deduped_readback(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE confidence_strengthening_hold_evaluations
                SET result_state='TAMPERED'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("result_state_mismatch", verification["errors"])
        with self.assertRaisesRegex(RuntimeError, "readback verification failed"):
            self.evaluate()

    def test_manifest_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT source_manifest_json
                FROM confidence_strengthening_hold_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["episode_history"][0]["confidence_effect"] = "MODERATE"
            con.execute(
                """
                UPDATE confidence_strengthening_hold_evaluations
                SET source_manifest_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(manifest), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("episode_history_mismatch", verification["errors"])
        self.assertIn("source_manifest_sha256_mismatch", verification["errors"])

    def test_list_filter_and_required_identity_validation(self):
        r_item = self.evaluate(lane_key="R")
        self.evaluate(
            lane_key="S",
            episodes=[
                self.episode(
                    episode_id="s-ep",
                    dimensions=["Traffic", "Availability", "Openness"],
                )
            ],
        )
        items = self.engine.list_evaluations(self.relation_id, lane_key="R")
        self.assertEqual(
            [x["evaluation_id"] for x in items],
            [r_item["evaluation_id"]],
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                lane_key="R",
                current_state=self.state(),
                episode_history=[self.episode()],
            )

    def test_authority_partition_is_explicit(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(metadata["primary_authority_law"], PRIMARY_AUTHORITY_LAW)
        self.assertEqual(metadata["authority_laws"], list(AUTHORITY_LAWS))
        self.assertEqual(metadata["owner"], "Calibration/Confidence Model")


if __name__ == "__main__":
    unittest.main()
