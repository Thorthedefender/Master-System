import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_thor_growth_processing_loop import (
    ERROR,
    PROCESS_STAGES,
    SCHEMA,
    ThorGrowthProcessingLoopEngine,
)


class ThorGrowthProcessingLoopEngineTests(unittest.TestCase):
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
        self.engine = ThorGrowthProcessingLoopEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def stressor(
        *,
        stressor_id="stressor-1",
        summary="Unexpected project error created a local stressor.",
        source_ref="Growth_Repair_Conversation_Supplement_2026-09-27",
        source_tier="tier1",
        source_horizon="2026-09-27T10:00:00-05:00",
        observed_at="2026-09-27T09:00:00-05:00",
        historical=False,
        contradictory=False,
    ):
        return {
            "source_available": True,
            "stressor_id": stressor_id,
            "summary": summary,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    @staticmethod
    def record(
        stage,
        *,
        record_id=None,
        output_summary=None,
        source_ref="fixture:growth-process",
        source_tier="tier1",
        source_horizon="2026-09-27T10:00:00-05:00",
        observed_at="2026-09-27T09:15:00-05:00",
        historical=False,
        contradictory=False,
    ):
        normalized_id = record_id or stage.lower() + "-1"
        return {
            "record_id": normalized_id,
            "stage": stage,
            "output_summary": (
                output_summary
                or "Source-backed output for " + stage
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    def complete_records(self):
        return [
            self.record(
                stage,
                record_id=f"stage-{index}",
                observed_at=(
                    "2026-09-27T09:"
                    + f"{10 + index:02d}"
                    + ":00-05:00"
                ),
            )
            for index, stage in enumerate(PROCESS_STAGES)
        ]

    def evaluate(
        self,
        *,
        stressor=None,
        stage_records=None,
        process_id="growth-loop-general",
        process_name="General Thor growth processing loop",
        horizon="2026-09-27T10:00:00-05:00",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            process_id=process_id,
            process_name=process_name,
            state_horizon=horizon,
            stressor=self.stressor() if stressor is None else stressor,
            stage_records=[] if stage_records is None else stage_records,
        )

    def test_process_order_is_exact_and_frozen(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(
            item["result"]["process_order"],
            [
                "DETECT_ORIENT",
                "INVESTIGATE_UNDERSTAND",
                "MODEL_CLASSIFY",
                "ADAPT_CHOOSE_ACT",
                "INTEGRATE",
                "REGULATE_REFACTOR",
            ],
        )
        self.assertEqual(
            item["metadata"]["process_order"],
            PROCESS_STAGES,
        )

    def test_missing_stressor_is_explicit_unknown_no_data(self):
        item = self.evaluate(
            stressor={"source_available": False},
        )
        self.assertEqual(
            item["result_state"],
            "UNKNOWN_NO_GROWTH_PROCESS_STRESSOR",
        )
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(
            item["next_required_stage"],
            "DETECT_ORIENT",
        )

    def test_live_stressor_without_stages_is_partial(self):
        item = self.evaluate()
        self.assertEqual(
            item["result_state"],
            "THOR_GROWTH_PROCESS_LOOP_IN_PROGRESS",
        )
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(item["observed_stage_count"], 0)
        self.assertEqual(item["missing_stage_count"], 6)
        self.assertEqual(
            item["next_required_stage"],
            "DETECT_ORIENT",
        )

    def test_detect_stage_advances_next_required_stage(self):
        item = self.evaluate(
            stage_records=[
                self.record("DETECT_ORIENT")
            ]
        )
        self.assertEqual(item["observed_stage_count"], 1)
        self.assertEqual(
            item["next_required_stage"],
            "INVESTIGATE_UNDERSTAND",
        )

    def test_full_loop_is_complete(self):
        item = self.evaluate(
            stage_records=self.complete_records()
        )
        self.assertEqual(
            item["result_state"],
            "THOR_GROWTH_PROCESS_LOOP_COMPLETE",
        )
        self.assertEqual(item["status"], "COMPLETE")
        self.assertEqual(item["observed_stage_count"], 6)
        self.assertEqual(item["missing_stage_count"], 0)
        self.assertIsNone(item["next_required_stage"])

    def test_missing_middle_stage_is_not_fabricated(self):
        records = self.complete_records()
        records = [
            item
            for item in records
            if item["stage"] != "MODEL_CLASSIFY"
        ]
        item = self.evaluate(stage_records=records)
        self.assertEqual(item["status"], "PARTIAL")
        self.assertEqual(
            item["next_required_stage"],
            "MODEL_CLASSIFY",
        )
        model_stage = [
            stage
            for stage in item["result"]["stage_outputs"]
            if stage["stage"] == "MODEL_CLASSIFY"
        ][0]
        self.assertEqual(
            model_stage["stage_state"],
            "MISSING",
        )
        self.assertIsNone(model_stage["source_record"])
        self.assertFalse(
            item["result"]["missing_stage_output_fabricated"]
        )

    def test_later_stage_with_gap_preserves_out_of_order_fact(self):
        item = self.evaluate(
            stage_records=[
                self.record("DETECT_ORIENT"),
                self.record(
                    "MODEL_CLASSIFY",
                    record_id="model-1",
                ),
            ]
        )
        self.assertEqual(item["status"], "PARTIAL")
        self.assertTrue(
            item["result"]["out_of_order_observation"]
        )
        self.assertEqual(
            item["next_required_stage"],
            "INVESTIGATE_UNDERSTAND",
        )
        self.assertFalse(
            item["result"]["stage_order_rewritten"]
        )

    def test_output_stage_order_is_canonical_even_if_input_is_not(self):
        item = self.evaluate(
            stage_records=[
                self.record(
                    "MODEL_CLASSIFY",
                    record_id="model",
                    observed_at="2026-09-27T09:20:00-05:00",
                ),
                self.record(
                    "DETECT_ORIENT",
                    record_id="detect",
                    observed_at="2026-09-27T09:10:00-05:00",
                ),
            ]
        )
        self.assertEqual(
            [
                stage["stage"]
                for stage in item["result"]["stage_outputs"]
            ],
            PROCESS_STAGES,
        )

    def test_later_stage_record_supersedes_earlier_same_stage(self):
        item = self.evaluate(
            stage_records=[
                self.record(
                    "DETECT_ORIENT",
                    record_id="earlier",
                    output_summary="Initial orientation",
                    observed_at="2026-09-27T09:05:00-05:00",
                ),
                self.record(
                    "DETECT_ORIENT",
                    record_id="later",
                    output_summary="Updated source-backed orientation",
                    observed_at="2026-09-27T09:25:00-05:00",
                ),
            ]
        )
        stage = item["result"]["stage_outputs"][0]
        self.assertEqual(
            stage["source_record"]["record_id"],
            "later",
        )
        self.assertEqual(
            stage["source_record"]["output_summary"],
            "Updated source-backed orientation",
        )

    def test_same_horizon_conflicting_stage_outputs_preserve_contradiction(self):
        item = self.evaluate(
            stage_records=[
                self.record(
                    "DETECT_ORIENT",
                    record_id="one",
                    output_summary="Interpretation A",
                ),
                self.record(
                    "DETECT_ORIENT",
                    record_id="two",
                    output_summary="Interpretation B",
                ),
            ]
        )
        self.assertEqual(
            item["result_state"],
            "CONTRADICTORY_GROWTH_PROCESS_SOURCE",
        )
        self.assertEqual(
            item["status"],
            "CONTRADICTION_PRESERVED",
        )
        self.assertEqual(
            item["result"]["same_horizon_conflict_stages"],
            ["DETECT_ORIENT"],
        )

    def test_explicit_stage_contradiction_is_preserved(self):
        item = self.evaluate(
            stage_records=[
                self.record(
                    "DETECT_ORIENT",
                    contradictory=True,
                )
            ]
        )
        self.assertEqual(
            item["status"],
            "CONTRADICTION_PRESERVED",
        )
        self.assertEqual(
            item["result"][
                "explicit_contradictory_stage_record_ids"
            ],
            ["detect_orient-1"],
        )

    def test_explicit_stressor_contradiction_is_preserved(self):
        item = self.evaluate(
            stressor=self.stressor(contradictory=True),
        )
        self.assertEqual(
            item["status"],
            "CONTRADICTION_PRESERVED",
        )

    def test_historical_stressor_does_not_self_promote_live(self):
        item = self.evaluate(
            stressor=self.stressor(historical=True),
            stage_records=self.complete_records(),
        )
        self.assertEqual(
            item["result_state"],
            "HISTORICAL_GROWTH_PROCESS_RECEIPT_ONLY",
        )
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertIsNone(item["next_required_stage"])

    def test_historical_stage_record_does_not_complete_live_stage(self):
        item = self.evaluate(
            stage_records=[
                self.record(
                    "DETECT_ORIENT",
                    historical=True,
                )
            ]
        )
        self.assertEqual(item["observed_stage_count"], 0)
        self.assertEqual(
            item["next_required_stage"],
            "DETECT_ORIENT",
        )
        self.assertEqual(
            item["historical_stage_record_count"],
            1,
        )

    def test_historical_stage_record_is_preserved_in_manifest(self):
        record = self.record(
            "DETECT_ORIENT",
            historical=True,
        )
        item = self.evaluate(stage_records=[record])
        self.assertEqual(item["stage_records"], [record])
        self.assertEqual(
            item["source_manifest"]["stage_records"],
            [record],
        )

    def test_adapt_choose_act_does_not_execute_behavior(self):
        item = self.evaluate(
            stage_records=[
                self.record("ADAPT_CHOOSE_ACT")
            ]
        )
        self.assertFalse(
            item["result"]["adapt_choose_act_executes_behavior"]
        )
        self.assertFalse(item["automatic_behavior_executed"])
        self.assertFalse(
            item["result"]["automatic_behavior_executed"]
        )

    def test_process_output_is_not_counterpart_evidence(self):
        item = self.evaluate(
            stage_records=self.complete_records()
        )
        self.assertFalse(
            item["result"]["process_output_is_counterpart_evidence"]
        )
        self.assertFalse(
            item["result"]["counterpart_state_inferred"]
        )
        self.assertFalse(item["counterpart_state_mutated"])

    def test_process_does_not_move_relationship_state_or_wall(self):
        item = self.evaluate(
            stage_records=self.complete_records()
        )
        self.assertFalse(item["relationship_state_mutated"])
        self.assertFalse(item["relationship_wall_mutated"])
        self.assertFalse(
            item["result"]["relationship_state_mutated"]
        )
        self.assertFalse(
            item["result"]["relationship_wall_mutated"]
        )

    def test_selection_enactment_are_not_inferred(self):
        item = self.evaluate(
            stage_records=self.complete_records()
        )
        self.assertFalse(
            item["result"]["selection_or_enactment_inferred"]
        )

    def test_consent_gates_calibration_and_evidence_are_untouched(self):
        item = self.evaluate(
            stage_records=self.complete_records()
        )
        self.assertFalse(item["consent_mutated"])
        self.assertFalse(item["independent_gates_mutated"])
        self.assertFalse(item["calibration_mutated"])
        self.assertFalse(item["raw_evidence_mutated"])

    def test_source_provenance_and_tier_are_preserved(self):
        record = self.record(
            "DETECT_ORIENT",
            source_ref="fixture:literal-source",
            source_tier="tier2",
        )
        item = self.evaluate(stage_records=[record])
        persisted = item["stage_records"][0]
        self.assertEqual(
            persisted["source_ref"],
            "fixture:literal-source",
        )
        self.assertEqual(persisted["source_tier"], "tier2")

    def test_equivalent_request_deduplicates(self):
        records = [self.record("DETECT_ORIENT")]
        first = self.evaluate(stage_records=records)
        second = self.evaluate(stage_records=records)
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )

    def test_changed_stage_output_creates_new_receipt(self):
        first = self.evaluate(
            stage_records=[
                self.record(
                    "DETECT_ORIENT",
                    output_summary="First orientation",
                )
            ]
        )
        second = self.evaluate(
            stage_records=[
                self.record(
                    "DETECT_ORIENT",
                    output_summary="Changed orientation",
                )
            ]
        )
        self.assertNotEqual(
            first["evaluation_id"],
            second["evaluation_id"],
        )

    def test_latest_and_list_filter_by_process_id(self):
        first = self.evaluate()
        second = self.evaluate(
            process_id="specific-loop",
            process_name="Specific growth loop",
            stage_records=[
                self.record(
                    "DETECT_ORIENT",
                    record_id="specific-detect",
                )
            ],
        )
        latest = self.engine.latest_evaluation(
            self.relation_id,
            process_id="specific-loop",
        )
        self.assertEqual(
            latest["evaluation_id"],
            second["evaluation_id"],
        )
        items = self.engine.list_evaluations(
            self.relation_id,
            process_id="growth-loop-general",
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(
            items[0]["evaluation_id"],
            first["evaluation_id"],
        )

    def test_duplicate_equal_record_id_collapses(self):
        record = self.record("DETECT_ORIENT")
        item = self.evaluate(
            stage_records=[record, dict(record)]
        )
        self.assertEqual(
            item["live_stage_record_count"],
            1,
        )

    def test_conflicting_duplicate_record_id_is_rejected(self):
        one = self.record("DETECT_ORIENT")
        two = dict(one)
        two["output_summary"] = "Changed output"
        with self.assertRaisesRegex(
            ValueError,
            "conflicting duplicate record_id",
        ):
            self.evaluate(stage_records=[one, two])

    def test_invalid_stage_is_rejected(self):
        record = self.record("DETECT_ORIENT")
        record["stage"] = "SKIP_TO_OUTCOME"
        with self.assertRaisesRegex(ValueError, "stage"):
            self.evaluate(stage_records=[record])

    def test_invalid_stage_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                stage_records=[
                    self.record(
                        "DETECT_ORIENT",
                        source_tier="tier9",
                    )
                ]
            )

    def test_invalid_stressor_source_tier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                stressor=self.stressor(
                    source_tier="tier9",
                )
            )

    def test_available_stressor_requires_identity_and_provenance(self):
        stressor = self.stressor()
        stressor["summary"] = ""
        with self.assertRaisesRegex(ValueError, "required"):
            self.evaluate(stressor=stressor)

    def test_process_identity_is_required(self):
        with self.assertRaisesRegex(ValueError, "required"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                process_id="",
                process_name="General loop",
                state_horizon="2026-09-27T10:00:00-05:00",
                stressor=self.stressor(),
                stage_records=[],
            )

    def test_readback_verification_detects_tamper(self):
        item = self.evaluate(
            stage_records=[
                self.record("DETECT_ORIENT")
            ]
        )
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE thor_growth_process_evaluations
                SET observed_stage_count=99
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            item["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn(
            "observed_stage_count_mismatch",
            verification["errors"],
        )

    def test_scope_separation_metadata_is_explicit(self):
        item = self.evaluate()
        metadata = item["metadata"]
        self.assertFalse(
            metadata["cap_164_regulation_state_recomputed_here"]
        )
        self.assertFalse(
            metadata["cap_168_skill_state_recomputed_here"]
        )
        self.assertFalse(
            metadata["cap_170_candidate_generation_recomputed_here"]
        )
        self.assertFalse(
            metadata["cap_187_do_not_chase_recomputed_here"]
        )
        self.assertFalse(
            metadata["cap_251_readiness_recomputed_here"]
        )
        self.assertFalse(
            metadata["automatic_feature_registry_entry_required"]
        )


if __name__ == "__main__":
    unittest.main()
