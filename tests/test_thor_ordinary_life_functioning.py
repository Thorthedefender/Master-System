import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_thor_ordinary_life_functioning import (
    ERROR,
    SCHEMA,
    ThorOrdinaryLifeFunctioningEngine,
)


class ThorOrdinaryLifeFunctioningEngineTests(unittest.TestCase):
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
        self.engine = ThorOrdinaryLifeFunctioningEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def signal(
        *,
        signal_id="signal-1",
        kind="DAILY_REPORT",
        domain="HOME",
        functioning=None,
        completed=False,
        progress=True,
        uncertainty=True,
        emotional_load=True,
        activity="Laundry washed and clothing sorting/storage substantially completed.",
        functioning_description=(
            "Ordinary-life functioning and persistence preserved despite "
            "emotional background load."
        ),
        source_ref="C01/C09:sept26-growth-checkpoint",
        source_tier="tier1",
        source_horizon="2026-09-26T22:26:00-05:00",
        observed_at="2026-09-26T22:20:00-05:00",
        historical=False,
        contradictory=False,
        summary="Folding remained unfinished, but home-task progress was substantial.",
    ):
        return {
            "signal_id": signal_id,
            "signal_kind": kind,
            "domain": domain,
            "functioning_observed": functioning,
            "task_completed": completed,
            "task_progress_observed": progress,
            "relational_uncertainty_present": uncertainty,
            "emotional_background_load_present": emotional_load,
            "activity_description": activity,
            "functioning_description": functioning_description,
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
        horizon="2026-09-26T22:26:00-05:00",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            state_horizon=horizon,
            signals=[self.signal()] if signals is None else signals,
        )

    def test_progress_under_uncertainty_supports_functioning(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "THOR_ORDINARY_LIFE_FUNCTIONING_OBSERVED",
        )
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["functioning_observed_signal_count"], 1)
        self.assertTrue(result["verification"]["ok"])

    def test_completed_work_task_under_uncertainty_supports_functioning(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    domain="WORK",
                    completed=True,
                    progress=False,
                    activity="Completed work shift and handled scheduled duties.",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "THOR_ORDINARY_LIFE_FUNCTIONING_OBSERVED",
        )
        self.assertIn(
            "signal-1",
            result["result"]["uncertainty_independent_functioning_signals"],
        )

    def test_explicit_functioning_observed_is_supported(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    functioning=True,
                    completed=False,
                    progress=False,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "THOR_ORDINARY_LIFE_FUNCTIONING_OBSERVED",
        )

    def test_explicit_impairment_is_supported(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    functioning=False,
                    completed=False,
                    progress=False,
                    functioning_description=(
                        "Source explicitly reports ordinary-life impairment."
                    ),
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "THOR_ORDINARY_LIFE_IMPAIRMENT_OBSERVED",
        )
        self.assertEqual(result["impairment_observed_signal_count"], 1)

    def test_unfinished_task_alone_is_not_impairment(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    functioning=None,
                    completed=False,
                    progress=False,
                    activity="Folding remained unfinished.",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_ORDINARY_LIFE_FUNCTIONING",
        )
        self.assertFalse(
            result["metadata"]["unfinished_task_alone_is_impairment"]
        )

    def test_relational_uncertainty_does_not_block_functioning_credit(self):
        result = self.evaluate(
            signals=[self.signal(uncertainty=True)]
        )
        self.assertEqual(
            result["result_state"],
            "THOR_ORDINARY_LIFE_FUNCTIONING_OBSERVED",
        )
        self.assertFalse(
            result["metadata"][
                "relational_uncertainty_blocks_functioning_credit"
            ]
        )

    def test_emotional_load_does_not_block_functioning_credit(self):
        result = self.evaluate(
            signals=[self.signal(emotional_load=True)]
        )
        self.assertEqual(
            result["result_state"],
            "THOR_ORDINARY_LIFE_FUNCTIONING_OBSERVED",
        )
        self.assertIn(
            "signal-1",
            result["result"][
                "emotional_load_independent_functioning_signals"
            ],
        )

    def test_counterpart_response_is_not_required(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"][
                "counterpart_response_required_for_functioning_credit"
            ]
        )

    def test_ordinary_life_evidence_does_not_inflate_romance(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["ordinary_life_evidence_inflates_romance"]
        )

    def test_self_report_signal_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(kind="SELF_REPORT")]
        )
        self.assertEqual(
            result["signals"][0]["signal_kind"],
            "SELF_REPORT",
        )

    def test_behavior_signal_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(kind="BEHAVIOR")]
        )
        self.assertEqual(
            result["signals"][0]["signal_kind"],
            "BEHAVIOR",
        )

    def test_daily_report_signal_is_supported(self):
        result = self.evaluate()
        self.assertEqual(
            result["signals"][0]["signal_kind"],
            "DAILY_REPORT",
        )

    def test_work_domain_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(domain="WORK")]
        )
        self.assertEqual(result["signals"][0]["domain"], "WORK")

    def test_home_domain_is_supported(self):
        result = self.evaluate()
        self.assertEqual(result["signals"][0]["domain"], "HOME")

    def test_parenting_domain_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(domain="PARENTING")]
        )
        self.assertEqual(result["signals"][0]["domain"], "PARENTING")

    def test_money_domain_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(domain="MONEY")]
        )
        self.assertEqual(result["signals"][0]["domain"], "MONEY")

    def test_health_domain_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(domain="HEALTH")]
        )
        self.assertEqual(result["signals"][0]["domain"], "HEALTH")

    def test_family_domain_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(domain="FAMILY")]
        )
        self.assertEqual(result["signals"][0]["domain"], "FAMILY")

    def test_schedule_domain_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(domain="SCHEDULE")]
        )
        self.assertEqual(result["signals"][0]["domain"], "SCHEDULE")

    def test_other_ordinary_life_domain_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(domain="OTHER_ORDINARY_LIFE")]
        )
        self.assertEqual(
            result["signals"][0]["domain"],
            "OTHER_ORDINARY_LIFE",
        )

    def test_empty_signal_set_is_explicit_no_data(self):
        result = self.evaluate(signals=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_THOR_ORDINARY_LIFE_DATA",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_unresolved_signal_is_counted(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    functioning=None,
                    completed=False,
                    progress=False,
                )
            ]
        )
        self.assertEqual(result["unknown_signal_count"], 1)

    def test_historical_only_evidence_does_not_become_live(self):
        result = self.evaluate(
            signals=[self.signal(historical=True)]
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_THOR_ORDINARY_LIFE_RECEIPT_ONLY",
        )
        self.assertEqual(result["status"], "HISTORICAL_ONLY")
        self.assertEqual(result["historical_signal_count"], 1)
        self.assertEqual(result["live_signal_count"], 0)

    def test_explicit_contradiction_is_preserved(self):
        result = self.evaluate(
            signals=[self.signal(contradictory=True)]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_THOR_ORDINARY_LIFE_FUNCTIONING",
        )
        self.assertEqual(
            result["status"],
            "CONTRADICTION_PRESERVED",
        )

    def test_conflicting_live_functioning_and_impairment_is_preserved(self):
        result = self.evaluate(
            signals=[
                self.signal(signal_id="functioning"),
                self.signal(
                    signal_id="impairment",
                    functioning=False,
                    completed=False,
                    progress=False,
                    source_ref="C01/C09:impairment",
                ),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_THOR_ORDINARY_LIFE_FUNCTIONING",
        )
        self.assertTrue(result["result"]["explicit_live_conflict"])

    def test_historical_impairment_does_not_override_live_functioning(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    signal_id="historical-impairment",
                    functioning=False,
                    completed=False,
                    progress=False,
                    historical=True,
                    source_ref="C01/C09:historical-impairment",
                ),
                self.signal(signal_id="live-functioning"),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "THOR_ORDINARY_LIFE_FUNCTIONING_OBSERVED",
        )
        self.assertFalse(result["result"]["explicit_live_conflict"])

    def test_activity_description_is_preserved_verbatim(self):
        value = "Worked shift, washed laundry, and organized clothing storage."
        result = self.evaluate(
            signals=[self.signal(activity=value)]
        )
        self.assertEqual(
            result["signals"][0]["activity_description"],
            value,
        )
        self.assertEqual(
            result["result"]["domain_activity"][0][
                "activity_description"
            ],
            value,
        )

    def test_functioning_description_is_preserved_verbatim(self):
        value = "Functioning persisted despite relational uncertainty."
        result = self.evaluate(
            signals=[self.signal(functioning_description=value)]
        )
        self.assertEqual(
            result["result"]["functioning_descriptions"][0]["value"],
            value,
        )

    def test_source_summary_and_tier_are_preserved(self):
        result = self.evaluate(
            signals=[self.signal(source_tier="tier2")]
        )
        self.assertIn(
            "Folding remained unfinished",
            result["signals"][0]["source_quote_or_summary"],
        )
        self.assertEqual(result["signals"][0]["source_tier"], "tier2")

    def test_no_numeric_functioning_score_is_invented(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["numeric_functioning_score_invented"]
        )
        self.assertNotIn("functioning_score", result["result"])

    def test_task_completion_can_support_functioning(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    completed=True,
                    progress=False,
                    functioning=None,
                )
            ]
        )
        self.assertEqual(
            result["result"]["signal_classes"][0]["classification"],
            "FUNCTIONING_OBSERVED",
        )

    def test_task_progress_can_support_functioning(self):
        result = self.evaluate()
        self.assertEqual(
            result["result"]["signal_classes"][0]["classification"],
            "FUNCTIONING_OBSERVED",
        )

    def test_explicit_impairment_overrides_progress_fields_on_same_signal(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    functioning=False,
                    completed=True,
                    progress=True,
                )
            ]
        )
        self.assertEqual(
            result["result"]["signal_classes"][0]["classification"],
            "FUNCTIONING_IMPAIRMENT_OBSERVED",
        )

    def test_explicit_functioning_overrides_unfinished_task_on_same_signal(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    functioning=True,
                    completed=False,
                    progress=False,
                )
            ]
        )
        self.assertEqual(
            result["result"]["signal_classes"][0]["classification"],
            "FUNCTIONING_OBSERVED",
        )

    def test_functioning_does_not_infer_ellie_state(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["thor_state_equals_ellie_state"])
        self.assertFalse(result["result"]["ellie_state_inferred"])
        self.assertFalse(result["ellie_state_mutated"])

    def test_functioning_does_not_move_relationship_wall(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"][
                "functioning_implies_relationship_movement"
            ]
        )
        self.assertFalse(
            result["result"]["relationship_wall_motion_performed"]
        )
        self.assertFalse(result["relationship_wall_mutated"])

    def test_functioning_does_not_imply_counterpart_desire(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "functioning_implies_counterpart_desire"
            ]
        )

    def test_functioning_does_not_imply_selection_enactment_or_consent(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["functioning_implies_selection"])
        self.assertFalse(metadata["functioning_implies_enactment"])
        self.assertFalse(metadata["functioning_implies_consent"])

    def test_functioning_does_not_redefine_gates_or_consent(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["gate_motion_performed"])
        self.assertFalse(result["result"]["consent_change_performed"])
        self.assertFalse(result["gates_mutated"])
        self.assertFalse(result["consent_mutated"])

    def test_functioning_does_not_mutate_calibration(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["calibration_change_performed"])
        self.assertFalse(result["calibration_mutated"])

    def test_recovery_state_is_not_adjudicated_here(self):
        self.assertFalse(
            self.evaluate()["result"]["recovery_state_adjudicated"]
        )

    def test_growth_skill_state_is_not_adjudicated_here(self):
        self.assertFalse(
            self.evaluate()["result"]["growth_skill_state_adjudicated"]
        )

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_163_activation_alarm_implemented_here",
            "cap_164_regulation_state_implemented_here",
            "cap_165_suppression_regulation_implemented_here",
            "cap_166_recovery_state_implemented_here",
            "cap_168_growth_skill_model_implemented_here",
            "cap_169_skill_automaticity_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_invalid_signal_kind_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "signal_kind"):
            self.evaluate(
                signals=[self.signal(kind="INFERENCE")]
            )

    def test_invalid_domain_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "domain"):
            self.evaluate(
                signals=[self.signal(domain="ROMANCE")]
            )

    def test_invalid_source_tier_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                signals=[self.signal(source_tier="tier9")]
            )

    def test_functioning_observed_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["functioning_observed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_task_completed_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["task_completed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_task_progress_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["task_progress_observed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_uncertainty_flag_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["relational_uncertainty_present"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_emotional_load_flag_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["emotional_background_load_present"] = "yes"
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
        second = self.signal(functioning=False, progress=False)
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
                    activity="Completed a different ordinary-life task.",
                    source_ref="C01/C09:changed-function-source",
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
            horizon="2026-09-27T08:24:00-05:00"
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
                UPDATE thor_ordinary_life_evaluations
                SET result_state='TAMPERED'
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("result_state_mismatch", verification["errors"])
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
                FROM thor_ordinary_life_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["signals"][0]["activity_description"] = "tampered"
            con.execute(
                """
                UPDATE thor_ordinary_life_evaluations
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

    def test_signal_class_tamper_is_detected(self):
        first = self.evaluate()
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT result_json
                FROM thor_ordinary_life_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            result = json.loads(row["result_json"])
            result["signal_classes"][0]["classification"] = "TAMPERED"
            con.execute(
                """
                UPDATE thor_ordinary_life_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(result), first["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(
            first["evaluation_id"]
        )
        self.assertFalse(verification["ok"])
        self.assertIn("signal_classes_mismatch", verification["errors"])

    def test_list_returns_persisted_receipt(self):
        item = self.evaluate()
        items = self.engine.list_evaluations(self.relation_id)
        self.assertIn(
            item["evaluation_id"],
            [value["evaluation_id"] for value in items],
        )

    def test_relation_must_exist(self):
        with self.assertRaises(KeyError):
            self.engine.evaluate(
                relation_id="missing-relation",
                state_horizon="2026-09-26",
                signals=[self.signal()],
            )

    def test_required_evaluation_identity_fails_closed(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                state_horizon="2026-09-26",
                signals=[self.signal()],
            )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id=self.relation_id,
                state_horizon="",
                signals=[self.signal()],
            )

    def test_authority_and_source_contract_are_explicit(self):
        result = self.evaluate()
        self.assertEqual(result["metadata"]["authority"], "THOR_SIDE_ONLY")
        self.assertEqual(
            result["metadata"]["owner"],
            "Thor Engine/Function Model",
        )
        contract = result["source_manifest"]["source_contract"]
        self.assertTrue(contract["functioning_can_improve_under_uncertainty"])
        self.assertTrue(contract["functioning_can_persist_under_emotional_load"])
        self.assertTrue(contract["counterpart_response_not_required"])
        self.assertTrue(contract["ordinary_life_does_not_inflate_romance"])
        self.assertTrue(contract["thor_state_is_not_ellie_state"])


if __name__ == "__main__":
    unittest.main()
