import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)
from services.relational.msc_thor_recovery_state import (
    ERROR,
    SCHEMA,
    ThorRecoveryStateEngine,
)


class ThorRecoveryStateEngineTests(unittest.TestCase):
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
        self.engine = ThorRecoveryStateEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def signal(
        *,
        signal_id="signal-1",
        kind="SELF_REPORT",
        recovery=True,
        antecedent=True,
        latency="short / largely self-contained",
        emotional_load=True,
        load_description="grief/longing/intensity still present",
        stable=True,
        autonomy=True,
        forced_contact=False,
        recovery_description=(
            "remained stable, functional, autonomy-respecting, "
            "and did not force contact or convergence"
        ),
        source_ref="C09:sept12-regulation-test",
        source_tier="tier1",
        source_horizon="2026-09-12T21:35:00-05:00",
        observed_at="2026-09-12T20:15:00-05:00",
        historical=False,
        contradictory=False,
        summary="Thor recovered after a low-to-moderate activation episode.",
    ):
        return {
            "signal_id": signal_id,
            "signal_kind": kind,
            "recovery_observed": recovery,
            "antecedent_activation_or_stressor": antecedent,
            "recovery_latency": latency,
            "emotional_load_present": emotional_load,
            "emotional_load_description": load_description,
            "stable_functioning": stable,
            "autonomy_respecting": autonomy,
            "forced_contact_or_convergence": forced_contact,
            "recovery_description": recovery_description,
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

    def test_explicit_recovery_after_activation_is_observed(self):
        result = self.evaluate()
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["result_state"], "THOR_RECOVERY_OBSERVED")
        self.assertEqual(result["status"], "OBSERVED")
        self.assertEqual(result["recovery_observed_signal_count"], 1)
        self.assertTrue(result["verification"]["ok"])

    def test_behavior_signal_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(kind="BEHAVIOR")]
        )
        self.assertEqual(result["signals"][0]["signal_kind"], "BEHAVIOR")
        self.assertEqual(result["result_state"], "THOR_RECOVERY_OBSERVED")

    def test_episode_signal_is_supported(self):
        result = self.evaluate(
            signals=[self.signal(kind="EPISODE")]
        )
        self.assertEqual(result["signals"][0]["signal_kind"], "EPISODE")
        self.assertEqual(result["result_state"], "THOR_RECOVERY_OBSERVED")

    def test_source_pattern_can_support_recovery_without_explicit_flag(self):
        result = self.evaluate(
            signals=[self.signal(recovery=None)]
        )
        self.assertEqual(result["result_state"], "THOR_RECOVERY_OBSERVED")
        self.assertEqual(
            result["result"]["signal_classes"][0]["classification"],
            "RECOVERY_OBSERVED",
        )

    def test_baseline_calm_without_antecedent_is_not_recovery(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    recovery=True,
                    antecedent=False,
                    latency=None,
                    summary="Stable baseline without preceding activation.",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_RECOVERY_STATE",
        )
        self.assertTrue(
            result["metadata"][
                "recovery_requires_antecedent_activation_or_stressor"
            ]
        )
        self.assertFalse(result["metadata"]["baseline_calm_is_recovery"])

    def test_unknown_antecedent_keeps_recovery_unresolved(self):
        result = self.evaluate(
            signals=[self.signal(recovery=True, antecedent=None)]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_RECOVERY_STATE",
        )

    def test_explicit_not_recovered_after_stressor_is_observed(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    recovery=False,
                    stable=False,
                    autonomy=None,
                    forced_contact=None,
                    summary="Recovery was explicitly not yet observed.",
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "THOR_RECOVERY_EXPLICITLY_NOT_OBSERVED",
        )
        self.assertEqual(
            result["recovery_not_observed_signal_count"],
            1,
        )

    def test_unknown_recovery_is_not_coerced_to_not_recovered(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    recovery=None,
                    emotional_load=None,
                    stable=None,
                    autonomy=None,
                    forced_contact=None,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_RECOVERY_STATE",
        )
        self.assertEqual(result["status"], "UNKNOWN_PARTIAL_DATA")
        self.assertEqual(result["unknown_signal_count"], 1)

    def test_empty_signal_set_is_explicit_no_data(self):
        result = self.evaluate(signals=[])
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_THOR_RECOVERY_DATA",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")

    def test_historical_only_recovery_does_not_become_live(self):
        result = self.evaluate(
            signals=[self.signal(historical=True)]
        )
        self.assertEqual(
            result["result_state"],
            "HISTORICAL_THOR_RECOVERY_RECEIPT_ONLY",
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
            "CONTRADICTORY_THOR_RECOVERY_STATE",
        )
        self.assertEqual(
            result["status"],
            "CONTRADICTION_PRESERVED",
        )

    def test_conflicting_live_recovered_and_not_recovered_is_preserved(self):
        result = self.evaluate(
            signals=[
                self.signal(signal_id="recovered"),
                self.signal(
                    signal_id="not-recovered",
                    recovery=False,
                    stable=False,
                    autonomy=None,
                    forced_contact=None,
                    source_ref="C09:conflicting-recovery",
                ),
            ]
        )
        self.assertEqual(
            result["result_state"],
            "CONTRADICTORY_THOR_RECOVERY_STATE",
        )
        self.assertTrue(result["result"]["explicit_live_conflict"])

    def test_historical_not_recovered_does_not_override_live_recovery(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    signal_id="historical-not-recovered",
                    recovery=False,
                    historical=True,
                    stable=False,
                    autonomy=None,
                    forced_contact=None,
                    source_ref="C09:historical-not-recovered",
                ),
                self.signal(signal_id="live-recovered"),
            ]
        )
        self.assertEqual(result["result_state"], "THOR_RECOVERY_OBSERVED")
        self.assertFalse(result["result"]["explicit_live_conflict"])

    def test_qualitative_recovery_latency_is_preserved_verbatim(self):
        value = "short / largely self-contained"
        result = self.evaluate(
            signals=[self.signal(latency=value)]
        )
        self.assertEqual(
            result["signals"][0]["recovery_latency"],
            value,
        )
        self.assertEqual(
            result["result"]["recovery_latencies"][0]["value"],
            value,
        )

    def test_no_numeric_recovery_latency_is_invented(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["numeric_recovery_latency_invented"]
        )
        self.assertNotIn("recovery_latency_seconds", result["result"])

    def test_no_numeric_recovery_threshold_is_invented(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["numeric_recovery_threshold_invented"]
        )
        self.assertNotIn("recovery_score", result["result"])

    def test_emotional_load_can_remain_present_during_recovery(self):
        result = self.evaluate()
        self.assertEqual(result["result_state"], "THOR_RECOVERY_OBSERVED")
        self.assertTrue(
            result["metadata"][
                "emotional_load_can_remain_present_during_recovery"
            ]
        )
        self.assertTrue(result["signals"][0]["emotional_load_present"])

    def test_emotional_load_description_is_preserved(self):
        value = "grief/longing/intensity remained present"
        result = self.evaluate(
            signals=[self.signal(load_description=value)]
        )
        self.assertEqual(
            result["result"]["emotional_load_descriptions"][0]["value"],
            value,
        )

    def test_recovery_description_is_preserved(self):
        value = "stable and autonomy-respecting without forcing convergence"
        result = self.evaluate(
            signals=[self.signal(recovery_description=value)]
        )
        self.assertEqual(
            result["result"]["recovery_descriptions"][0]["value"],
            value,
        )

    def test_source_summary_and_tier_are_preserved(self):
        result = self.evaluate(
            signals=[self.signal(source_tier="tier2")]
        )
        self.assertIn(
            "recovered after",
            result["signals"][0]["source_quote_or_summary"],
        )
        self.assertEqual(result["signals"][0]["source_tier"], "tier2")

    def test_behavior_pattern_requires_emotional_load_present(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    recovery=None,
                    emotional_load=None,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_RECOVERY_STATE",
        )

    def test_behavior_pattern_requires_stable_functioning(self):
        result = self.evaluate(
            signals=[self.signal(recovery=None, stable=None)]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_RECOVERY_STATE",
        )

    def test_behavior_pattern_requires_autonomy_respecting(self):
        result = self.evaluate(
            signals=[self.signal(recovery=None, autonomy=None)]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_RECOVERY_STATE",
        )

    def test_behavior_pattern_requires_no_forced_contact(self):
        result = self.evaluate(
            signals=[self.signal(recovery=None, forced_contact=None)]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_RECOVERY_STATE",
        )

    def test_forced_contact_breaks_derived_recovery_pattern(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    recovery=None,
                    forced_contact=True,
                )
            ]
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_THOR_RECOVERY_STATE",
        )

    def test_explicit_recovery_can_preserve_source_specific_pattern(self):
        result = self.evaluate(
            signals=[
                self.signal(
                    recovery=True,
                    emotional_load=None,
                    stable=None,
                    autonomy=None,
                    forced_contact=None,
                    summary="Source explicitly labels short recovery.",
                )
            ]
        )
        self.assertEqual(result["result_state"], "THOR_RECOVERY_OBSERVED")

    def test_recovery_does_not_infer_ellie_state(self):
        result = self.evaluate()
        self.assertFalse(result["metadata"]["thor_state_equals_ellie_state"])
        self.assertFalse(result["result"]["ellie_state_inferred"])
        self.assertFalse(result["ellie_state_mutated"])

    def test_recovery_does_not_move_relationship_wall(self):
        result = self.evaluate()
        self.assertFalse(
            result["metadata"]["recovery_implies_relationship_movement"]
        )
        self.assertFalse(
            result["result"]["relationship_wall_motion_performed"]
        )
        self.assertFalse(result["relationship_wall_mutated"])

    def test_recovery_does_not_imply_counterpart_desire(self):
        self.assertFalse(
            self.evaluate()["metadata"][
                "recovery_implies_counterpart_desire"
            ]
        )

    def test_recovery_does_not_imply_selection_enactment_or_consent(self):
        metadata = self.evaluate()["metadata"]
        self.assertFalse(metadata["recovery_implies_selection"])
        self.assertFalse(metadata["recovery_implies_enactment"])
        self.assertFalse(metadata["recovery_implies_consent"])

    def test_recovery_does_not_redefine_gates_or_consent(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["gate_motion_performed"])
        self.assertFalse(result["result"]["consent_change_performed"])
        self.assertFalse(result["gates_mutated"])
        self.assertFalse(result["consent_mutated"])

    def test_recovery_does_not_mutate_calibration(self):
        result = self.evaluate()
        self.assertFalse(result["result"]["calibration_change_performed"])
        self.assertFalse(result["calibration_mutated"])

    def test_ordinary_life_state_is_not_adjudicated_here(self):
        self.assertFalse(
            self.evaluate()["result"]["ordinary_life_state_adjudicated"]
        )

    def test_skill_state_is_not_adjudicated_here(self):
        self.assertFalse(
            self.evaluate()["result"]["skill_state_adjudicated"]
        )

    def test_adjacent_capabilities_remain_separate(self):
        metadata = self.evaluate()["metadata"]
        for key in (
            "cap_163_activation_alarm_implemented_here",
            "cap_164_regulation_state_implemented_here",
            "cap_165_suppression_regulation_implemented_here",
            "cap_167_ordinary_life_functioning_implemented_here",
            "cap_168_growth_skill_model_implemented_here",
            "cap_169_skill_automaticity_implemented_here",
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

    def test_recovery_observed_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["recovery_observed"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_antecedent_must_be_boolean_or_null(self):
        bad = self.signal()
        bad["antecedent_activation_or_stressor"] = "yes"
        with self.assertRaisesRegex(ValueError, "boolean or null"):
            self.evaluate(signals=[bad])

    def test_component_flags_must_be_boolean_or_null(self):
        for key in (
            "emotional_load_present",
            "stable_functioning",
            "autonomy_respecting",
            "forced_contact_or_convergence",
        ):
            bad = self.signal()
            bad[key] = "yes"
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
        second = self.signal(recovery=False, stable=False)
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
                    latency="longer but still self-contained",
                    source_ref="C09:changed-recovery-source",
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
                UPDATE thor_recovery_evaluations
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
                FROM thor_recovery_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            manifest = json.loads(row["source_manifest_json"])
            manifest["signals"][0]["recovery_latency"] = "tampered"
            con.execute(
                """
                UPDATE thor_recovery_evaluations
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
                FROM thor_recovery_evaluations
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            ).fetchone()
            result = json.loads(row["result_json"])
            result["signal_classes"][0]["classification"] = "TAMPERED"
            con.execute(
                """
                UPDATE thor_recovery_evaluations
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
        self.assertEqual(result["metadata"]["authority"], "THOR_SIDE_ONLY")
        self.assertEqual(
            result["metadata"]["owner"],
            "Thor Engine/Recovery Model",
        )
        contract = result["source_manifest"]["source_contract"]
        self.assertTrue(contract["recovery_is_post_activation_or_stressor"])
        self.assertTrue(contract["baseline_calm_is_not_automatic_recovery"])
        self.assertTrue(contract["emotional_load_can_remain_present"])
        self.assertTrue(contract["thor_state_is_not_ellie_state"])
        self.assertTrue(contract["recovery_cannot_move_ellie_wall"])


if __name__ == "__main__":
    unittest.main()
