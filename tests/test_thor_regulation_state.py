import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_thor_regulation_state import (
    ERROR,
    SCHEMA,
    ThorRegulationStateEngine,
)


class ThorRegulationStateEngineTests(unittest.TestCase):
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
        self.engine = ThorRegulationStateEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def signal(
        *,
        signal_id="signal-1",
        kind="SELF_REPORT",
        observed=True,
        strategy="feel the emotion without forcing contact or convergence",
        behavior="remained stable, functional, and autonomy-respecting",
        load="grief/longing/intensity still present",
        source_ref="C09:regulation-state",
        source_tier="tier1",
        source_horizon="2026-09-12T21:35:00-05:00",
        observed_at="2026-09-12T20:00:00-05:00",
        historical=False,
        contradictory=False,
        summary="Thor reported emotion remained present while behavior stayed regulated.",
    ):
        return {
            "signal_id": signal_id,
            "signal_kind": kind,
            "regulation_observed": observed,
            "regulation_strategy": strategy,
            "regulated_behavior": behavior,
            "emotional_load": load,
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
        horizon="2026-09-12T21:35:00-05:00",
    ):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            state_horizon=horizon,
            signals=[self.signal()] if signals is None else signals,
        )

    def test_live_self_report_regulation_is_observed(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "THOR_REGULATION_OBSERVED",
        )
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["live_signal_count"], 1)
        self.assertTrue(result["verification"]["ok"])

    def test_behavior_signal_is_supported(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    kind="BEHAVIOR",
                    source_ref="C09:behavior-observation",
                    summary="Observed Thor behavior remained autonomy-respecting.",
                )
            ]
        )
        self.assertEqual(result["signals"][0]["signal_kind"], "BEHAVIOR")
        self.assertEqual(result["status"], "OBSERVED")

    def test_explicit_not_observed_is_distinct_from_unknown(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    observed=False,
                    strategy=None,
                    behavior=None,
                    summary="Source explicitly reports regulation was not observed.",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "THOR_REGULATION_EXPLICITLY_NOT_OBSERVED",
        )
        self.assertEqual(
            result["regulation_not_observed_signal_count"],
            1,
        )

    def test_unknown_regulation_is_not_coerced_to_not_observed(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    observed=None,
                    strategy=None,
                    behavior=None,
                    summary="Source does not resolve Thor regulation state.",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_REGULATION_STATE",
        )
        self.assertEqual(result["status"], "UNKNOWN_PARTIAL_DATA")
        self.assertEqual(result["unknown_signal_count"], 1)

    def test_empty_signal_set_is_explicit_no_data(self):
        result = self.evaluate(signals=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_THOR_REGULATION_DATA",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertFalse(
            result["metadata"]["missing_source_becomes_not_regulated"]
        )

    def test_historical_only_state_does_not_become_live(self):
        result = self.evaluate(
            signals=[self.signal(historical=True)]
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_THOR_REGULATION_RECEIPT_ONLY",
        )
        self.assertEqual(result["status"], "HISTORICAL_ONLY")
        self.assertEqual(result["historical_signal_count"], 1)
        self.assertEqual(result["live_signal_count"], 0)

    def test_explicit_live_contradiction_is_preserved(self):
        result = self.evaluate(
            signals=[self.signal(contradictory=True)]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_THOR_REGULATION_STATE",
        )
        self.assertEqual(
            result["status"],
            "CONTRADICTION_PRESERVED",
        )
        self.assertEqual(result["contradictory_signal_count"], 1)

    def test_conflicting_live_observed_and_not_observed_is_preserved(self):
        result = self.evaluate(
            signals=[
                self.signal(signal_id="observed"),
                self.signal(
                    signal_id="not-observed",
                    observed=False,
                    strategy=None,
                    behavior=None,
                    source_ref="C09:conflicting-regulation-report",
                ),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_THOR_REGULATION_STATE",
        )
        self.assertTrue(result["result"]["explicit_live_conflict"])

    def test_historical_conflict_does_not_force_live_conflict(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    signal_id="historical-not-observed",
                    observed=False,
                    historical=True,
                    strategy=None,
                    behavior=None,
                ),
                self.signal(signal_id="live-observed"),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "THOR_REGULATION_OBSERVED",
        )
        self.assertFalse(result["result"]["explicit_live_conflict"])

    def test_regulation_strategy_is_preserved_verbatim(self):
        value = "feel grief/longing while not forcing contact"
        result = self.evaluate(
            signals=[self.signal(strategy=value)]
        )
        self.assertEqual(
            result["signals"][0]["regulation_strategy"],
            value,
        )
        self.assertEqual(
            result["result"]["regulation_strategies"][0]["value"],
            value,
        )

    def test_regulated_behavior_is_preserved_verbatim(self):
        value = "stable, functional, autonomy-respecting behavior"
        result = self.evaluate(
            signals=[self.signal(behavior=value)]
        )
        self.assertEqual(
            result["signals"][0]["regulated_behavior"],
            value,
        )
        self.assertEqual(
            result["result"]["regulated_behaviors"][0]["value"],
            value,
        )

    def test_emotional_load_is_preserved_and_not_treated_as_failure(self):
        value = "grief/longing/intensity still present"
        result = self.evaluate(
            signals=[self.signal(load=value)]
        )
        self.assertEqual(
            result["signals"][0]["emotional_load"],
            value,
        )
        self.assertEqual(
            result["result"]["emotional_loads"][0]["value"],
            value,
        )
        self.assertEqual(
            result["result_state"],
            "THOR_REGULATION_OBSERVED",
        )

    def test_source_summary_and_tier_are_preserved(self):
        result = self.evaluate(
            signals=[self.signal(source_tier="tier2")]
        )
        self.assertIn(
            "emotion remained present",
            result["signals"][0]["source_quote_or_summary"],
        )
        self.assertEqual(
            result["signals"][0]["source_tier"],
            "tier2",
        )

    def test_no_numeric_regulation_score_is_invented(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["numeric_regulation_score_invented"]
        )
        self.assertNotIn("regulation_score", result["result"])

    def test_low_affect_is_not_automatically_classified_as_regulation(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    observed=None,
                    load="low affect",
                    strategy=None,
                    behavior=None,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_REGULATION_STATE",
        )
        self.assertFalse(
            result["metadata"]["low_affect_auto_classified_as_regulation"]
        )

    def test_suppression_vs_regulation_is_not_adjudicated_here(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["suppression_vs_regulation_adjudicated"]
        )
        self.assertFalse(
            result["result"]["suppression_vs_regulation_adjudicated"]
        )

    def test_recovery_state_is_not_adjudicated_here(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["recovery_state_adjudicated"])
        self.assertFalse(result["result"]["recovery_state_adjudicated"])

    def test_thor_regulation_does_not_infer_ellie_state(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["thor_state_equals_ellie_state"]
        )
        self.assertFalse(result["result"]["ellie_state_inferred"])
        self.assertFalse(result["ellie_state_mutated"])

    def test_thor_regulation_does_not_move_relationship_wall(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["regulation_implies_relationship_movement"]
        )
        self.assertFalse(
            result["result"]["relationship_wall_motion_performed"]
        )
        self.assertFalse(result["relationship_wall_mutated"])

    def test_regulation_does_not_imply_selection_enactment_or_consent(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["regulation_implies_selection"])
        self.assertFalse(metadata["regulation_implies_enactment"])
        self.assertFalse(metadata["regulation_implies_consent"])

    def test_regulation_does_not_redefine_gates_or_consent(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["gate_motion_performed"])
        self.assertFalse(result["result"]["consent_change_performed"])
        self.assertFalse(result["gates_mutated"])
        self.assertFalse(result["consent_mutated"])

    def test_regulation_evaluation_does_not_mutate_calibration(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["calibration_change_performed"])
        self.assertFalse(result["calibration_mutated"])

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_163_activation_alarm_implemented_here",
            "cap_165_suppression_vs_regulation_implemented_here",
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

    def test_regulation_observed_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["regulation_observed"] = "yes"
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
        second = self.signal(observed=False, strategy=None, behavior=None)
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
                    strategy="localize the alarm and continue ordinary life",
                    source_ref="C09:changed-regulation-source",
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

    def test_row_tamper_is_detected_and_blocks_dedupe(self):
        first = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE thor_regulation_evaluations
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
                FROM thor_regulation_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["signals"][0]["regulated_behavior"] = "tampered"
            con.execute(
                """
                UPDATE thor_regulation_evaluations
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
                state_horizon="2026-09-12",
                signals=[self.signal()],
            )

    def test_required_evaluation_identity_fails_closed(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                state_horizon="2026-09-12",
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
        self.assertTrue(contract["low_affect_is_not_automatic_regulation"])
        self.assertTrue(
            contract["suppression_distinction_belongs_to_cap_165"]
        )
        self.assertTrue(contract["thor_state_is_not_ellie_state"])
        self.assertTrue(
            contract["thor_regulation_cannot_move_ellie_wall"]
        )


if __name__ == "__main__":
    unittest.main()
