import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_suppression_regulation_distinction import (
    ERROR,
    SCHEMA,
    SuppressionRegulationDistinctionEngine,
)


class SuppressionRegulationDistinctionEngineTests(unittest.TestCase):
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
        self.engine = SuppressionRegulationDistinctionEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def signal(
        *,
        signal_id="signal-1",
        kind="SELF_REPORT",
        forced=False,
        feelings=True,
        regulated=True,
        affect="grief/longing/intensity still present",
        control="not forcing feelings toward zero",
        behavior="stable, functional, autonomy-respecting behavior",
        source_ref="C09:regulation-distinction",
        source_tier="tier1",
        source_horizon="2026-09-15T19:59:00-05:00",
        observed_at="2026-09-15T19:30:00-05:00",
        historical=False,
        contradictory=False,
        summary="Feelings remained present while Thor did not force contact or convergence.",
    ):
        return {
            "signal_id": signal_id,
            "signal_kind": kind,
            "forced_near_zero": forced,
            "feelings_present": feelings,
            "regulated_behavior_observed": regulated,
            "affect_description": affect,
            "control_description": control,
            "behavior_description": behavior,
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
        horizon="2026-09-15T19:59:00-05:00",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            state_horizon=horizon,
            signals=[self.signal()] if signals is None else signals,
        )

    def test_explicit_regulation_pattern_is_supported(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "REGULATION_PATTERN_SUPPORTED",
        )
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["regulation_signal_count"], 1)
        self.assertTrue(result["verification"]["ok"])

    def test_forcing_feelings_near_zero_is_possible_over_suppression(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    forced=True,
                    feelings=False,
                    regulated=None,
                    affect="feelings pushed near zero",
                    control="actively forcing feelings toward zero",
                    behavior=None,
                    summary="Thor reported forcing feelings near zero.",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "POSSIBLE_OVER_SUPPRESSION",
        )
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["suppression_signal_count"], 1)
        self.assertNotEqual(
            result["result_state"],
            "REGULATION_PATTERN_SUPPORTED",
        )

    def test_behavior_signal_is_supported(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    kind="BEHAVIOR",
                    source_ref="C09:behavior-regulation-pattern",
                )
            ]
        )
        self.assertEqual(result["signals"][0]["signal_kind"], "BEHAVIOR")
        self.assertEqual(
            result["result_state"],
            "REGULATION_PATTERN_SUPPORTED",
        )

    def test_low_affect_alone_does_not_prove_regulation(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    forced=None,
                    feelings=None,
                    regulated=None,
                    affect="low affect",
                    control=None,
                    behavior=None,
                    summary="Low affect reported without control mechanism evidence.",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNRESOLVED_SUPPRESSION_REGULATION_DISTINCTION",
        )
        self.assertFalse(
            result["metadata"]["low_affect_alone_proves_regulation"]
        )

    def test_low_affect_alone_does_not_prove_suppression(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    forced=None,
                    feelings=None,
                    regulated=None,
                    affect="low affect",
                    control=None,
                    behavior=None,
                )
            ]
        )
        self.assertEqual(result["suppression_signal_count"], 0)
        self.assertFalse(
            result["metadata"]["low_affect_alone_proves_suppression"]
        )

    def test_stable_day_alone_does_not_prove_regulation(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    forced=None,
                    feelings=None,
                    regulated=None,
                    affect=None,
                    control=None,
                    behavior="stable autonomous daily life active",
                    source_ref="Sept15 EOD:thor_growth_state",
                    summary="Stable day state without suppression mechanism evidence.",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNRESOLVED_SUPPRESSION_REGULATION_DISTINCTION",
        )
        self.assertFalse(
            result["metadata"]["stable_day_alone_proves_regulation"]
        )

    def test_regulation_requires_explicit_no_forced_near_zero_control(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    forced=None,
                    feelings=True,
                    regulated=True,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNRESOLVED_SUPPRESSION_REGULATION_DISTINCTION",
        )

    def test_regulation_requires_feelings_present(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    forced=False,
                    feelings=None,
                    regulated=True,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNRESOLVED_SUPPRESSION_REGULATION_DISTINCTION",
        )

    def test_regulation_requires_regulated_behavior(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    forced=False,
                    feelings=True,
                    regulated=None,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNRESOLVED_SUPPRESSION_REGULATION_DISTINCTION",
        )

    def test_mixed_live_suppression_and_regulation_is_preserved(self):
        result = self.evaluate(
            signals=[
                self.signal(signal_id="regulation"),
                self.signal(
                    signal_id="suppression",
                    forced=True,
                    feelings=False,
                    regulated=None,
                    control="forced near-zero affect",
                    source_ref="C09:mixed-suppression",
                ),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "MIXED_SUPPRESSION_AND_REGULATION_EVIDENCE",
        )
        self.assertEqual(
            result["status"],
            "CONTRADICTION_PRESERVED",
        )
        self.assertTrue(result["result"]["explicit_live_conflict"])

    def test_explicit_contradiction_flag_is_preserved(self):
        result = self.evaluate(
            signals=[self.signal(contradictory=True)]
        )
        self.assertEqual(
            result["result_state"],
            "MIXED_SUPPRESSION_AND_REGULATION_EVIDENCE",
        )
        self.assertEqual(result["contradictory_signal_count"], 1)

    def test_historical_only_state_does_not_become_live(self):
        result = self.evaluate(
            signals=[self.signal(historical=True)]
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_SUPPRESSION_REGULATION_RECEIPT_ONLY",
        )
        self.assertEqual(result["status"], "HISTORICAL_ONLY")
        self.assertEqual(result["live_signal_count"], 0)
        self.assertEqual(result["historical_signal_count"], 1)

    def test_historical_suppression_does_not_override_live_regulation(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    signal_id="historical-suppression",
                    forced=True,
                    feelings=False,
                    regulated=None,
                    historical=True,
                    source_ref="C09:historical-suppression",
                ),
                self.signal(signal_id="live-regulation"),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "REGULATION_PATTERN_SUPPORTED",
        )
        self.assertFalse(result["result"]["explicit_live_conflict"])

    def test_empty_signal_set_is_explicit_no_data(self):
        result = self.evaluate(signals=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_SUPPRESSION_REGULATION_DATA",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_unresolved_signal_is_counted(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    forced=None,
                    feelings=None,
                    regulated=None,
                )
            ]
        )
        self.assertEqual(result["unresolved_signal_count"], 1)

    def test_affect_description_is_preserved_verbatim(self):
        value = "low affect with emotional ambiguity"
        result = self.evaluate(
            signals=[self.signal(affect=value)]
        )
        self.assertEqual(
            result["signals"][0]["affect_description"],
            value,
        )
        self.assertEqual(
            result["result"]["affect_descriptions"][0]["value"],
            value,
        )

    def test_control_description_is_preserved_verbatim(self):
        value = "actively forcing feelings toward zero"
        result = self.evaluate(
            signals=[
                self.signal(
                    forced=True,
                    feelings=False,
                    regulated=None,
                    control=value,
                )
            ]
        )
        self.assertEqual(
            result["signals"][0]["control_description"],
            value,
        )
        self.assertEqual(
            result["result"]["control_descriptions"][0]["value"],
            value,
        )

    def test_behavior_description_is_preserved_verbatim(self):
        value = "stable and autonomy-respecting despite emotional load"
        result = self.evaluate(
            signals=[self.signal(behavior=value)]
        )
        self.assertEqual(
            result["signals"][0]["behavior_description"],
            value,
        )
        self.assertEqual(
            result["result"]["behavior_descriptions"][0]["value"],
            value,
        )

    def test_source_summary_and_tier_are_preserved(self):
        result = self.evaluate(
            signals=[self.signal(source_tier="tier2")]
        )
        self.assertIn(
            "Feelings remained present",
            result["signals"][0]["source_quote_or_summary"],
        )
        self.assertEqual(
            result["signals"][0]["source_tier"],
            "tier2",
        )

    def test_no_numeric_suppression_score_is_invented(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["numeric_suppression_score_invented"]
        )
        self.assertNotIn("suppression_score", result["result"])

    def test_no_numeric_regulation_score_is_invented(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["numeric_regulation_score_invented"]
        )
        self.assertNotIn("regulation_score", result["result"])

    def test_forced_near_zero_rule_is_frozen_in_metadata(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(
            metadata["forcing_feelings_near_zero_is_success"]
        )
        self.assertEqual(
            metadata["forced_near_zero_classification"],
            "POSSIBLE_OVER_SUPPRESSION",
        )

    def test_thor_classification_does_not_infer_ellie_state(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["thor_state_equals_ellie_state"]
        )
        self.assertFalse(result["result"]["ellie_state_inferred"])
        self.assertFalse(result["ellie_state_mutated"])

    def test_classification_does_not_move_relationship_wall(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"][
                "classification_implies_relationship_movement"
            ]
        )
        self.assertFalse(
            result["result"]["relationship_wall_motion_performed"]
        )
        self.assertFalse(result["relationship_wall_mutated"])

    def test_classification_does_not_imply_counterpart_desire(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "classification_implies_counterpart_desire"
            ]
        )

    def test_classification_does_not_imply_selection_enactment_or_consent(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["classification_implies_selection"])
        self.assertFalse(metadata["classification_implies_enactment"])
        self.assertFalse(metadata["classification_implies_consent"])

    def test_classification_does_not_redefine_gates_or_consent(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["gate_motion_performed"])
        self.assertFalse(result["result"]["consent_change_performed"])
        self.assertFalse(result["gates_mutated"])
        self.assertFalse(result["consent_mutated"])

    def test_classification_does_not_mutate_calibration(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["calibration_change_performed"])
        self.assertFalse(result["calibration_mutated"])

    def test_recovery_state_is_not_adjudicated_here(self):
        self.assertFalse(
            self.evaluate()["result"]["recovery_state_adjudicated"]
        )

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_163_activation_alarm_implemented_here",
            "cap_164_regulation_state_implemented_here",
            "cap_166_recovery_state_implemented_here",
            "cap_167_ordinary_life_functioning_implemented_here",
            "cap_168_growth_skill_model_implemented_here",
        ):
            self.assertFalse(metadata[key])

    def test_invalid_signal_kind_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "signal_kind"):
            self.evaluate(
                signals=[self.signal(kind="INFERENCE")]
            )

    def test_invalid_source_tier_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "source_tier"):
            self.evaluate(
                signals=[self.signal(source_tier="tier9")]
            )

    def test_forced_near_zero_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["forced_near_zero"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_feelings_present_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["feelings_present"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_regulated_behavior_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["regulated_behavior_observed"] = "yes"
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
        second = self.signal(forced=True, feelings=False, regulated=None)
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
                    behavior="regulated behavior under a different episode",
                    source_ref="C09:changed-distinction-source",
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
            horizon="2026-09-16T08:00:00-05:00"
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
                UPDATE thor_suppression_regulation_evaluations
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
                FROM thor_suppression_regulation_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["signals"][0]["control_description"] = "tampered"
            con.execute(
                """
                UPDATE thor_suppression_regulation_evaluations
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
                FROM thor_suppression_regulation_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            result = json.loads(row["result_json"])
            result["signal_classes"][0]["classification"] = "TAMPERED"
            con.execute(
                """
                UPDATE thor_suppression_regulation_evaluations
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
                state_horizon="2026-09-15",
                signals=[self.signal()],
            )

    def test_required_evaluation_identity_fails_closed(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                state_horizon="2026-09-15",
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
        self.assertEqual(
            result["metadata"]["authority"],
            "THOR_SIDE_ONLY",
        )
        self.assertEqual(
            result["metadata"]["owner"],
            "Thor Engine/Regulation Model",
        )
        contract = result["source_manifest"]["source_contract"]
        self.assertTrue(
            contract["forcing_feelings_near_zero_is_overcorrection"]
        )
        self.assertTrue(
            contract["forced_near_zero_is_not_regulation_success"]
        )
        self.assertTrue(contract["low_affect_alone_is_not_classifying"])
        self.assertTrue(contract["thor_state_is_not_ellie_state"])


if __name__ == "__main__":
    unittest.main()
