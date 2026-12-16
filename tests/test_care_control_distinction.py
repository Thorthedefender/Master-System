import json
import tempfile
import unittest
from pathlib import Path

from services.relational.msc_care_control_distinction import (
    CareControlDistinctionEngine,
    SCHEMA,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class CareControlDistinctionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-counterpart",
            label="Learning Thor",
        )
        self.relation_id = relation["relation_id"]
        self.engine = CareControlDistinctionEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def signal(
        *,
        signal_id="signal-1",
        kind="BEHAVIOR",
        care=True,
        over=False,
        impulse=False,
        controlling_behavior=False,
        autonomy=True,
        historical=False,
        contradictory=False,
        source_ref="conversation:C09:care-control",
        source_tier="tier1",
        source_horizon="2026-09-18T19:00:00-05:00",
        observed_at="2026-09-18T18:30:00-05:00",
        care_description="Provided support without taking over.",
        impulse_description="No control impulse reported.",
        behavior_description="Respected the friend's agency.",
        summary="Care episode remained supportive and autonomy-respecting.",
    ):
        return {
            "signal_id": signal_id,
            "signal_kind": kind,
            "care_or_support_observed": care,
            "over_responsibility_observed": over,
            "control_impulse_present": impulse,
            "controlling_behavior_observed": controlling_behavior,
            "autonomy_respected": autonomy,
            "care_description": care_description,
            "impulse_description": impulse_description,
            "behavior_description": behavior_description,
            "source_quote_or_summary": summary,
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
            "historical": historical,
            "contradictory": contradictory,
        }

    def evaluate(self, signals=None, horizon="2026-09-18T19:00:00-05:00"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            state_horizon=horizon,
            signals=[self.signal()] if signals is None else signals,
            actor="owner-admin",
        )

    def test_care_with_autonomy_is_distinct_from_control(self):
        item = self.evaluate()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["result_state"], "CARE_SUPPORT_WITH_AUTONOMY")
        self.assertEqual(item["status"], "CARE_OBSERVED")
        self.assertEqual(
            item["result"]["signal_classes"][0]["classification"],
            "CARE_SUPPORT_WITH_AUTONOMY",
        )
        self.assertEqual(item["care_signal_count"], 1)
        self.assertEqual(item["controlling_behavior_signal_count"], 0)

    def test_over_responsibility_is_not_care_success(self):
        item = self.evaluate(
            [self.signal(care=False, over=True, autonomy=False)]
        )
        self.assertEqual(
            item["result_state"],
            "OVER_RESPONSIBILITY_OR_CONTROL_OBSERVED",
        )
        self.assertEqual(item["status"], "CONTROL_RISK_OBSERVED")
        self.assertEqual(item["over_responsibility_signal_count"], 1)

    def test_controlling_behavior_is_observed_separately(self):
        item = self.evaluate(
            [
                self.signal(
                    care=False,
                    controlling_behavior=True,
                    impulse=True,
                    autonomy=False,
                )
            ]
        )
        self.assertEqual(
            item["result"]["signal_classes"][0]["classification"],
            "CONTROLLING_BEHAVIOR_OBSERVED",
        )
        self.assertEqual(item["controlling_behavior_signal_count"], 1)

    def test_control_impulse_not_enacted_can_be_regulated(self):
        item = self.evaluate(
            [
                self.signal(
                    care=False,
                    over=False,
                    impulse=True,
                    controlling_behavior=False,
                    autonomy=True,
                )
            ]
        )
        self.assertEqual(
            item["result_state"],
            "CONTROL_IMPULSE_REGULATED_NOT_ENACTED",
        )
        self.assertEqual(item["status"], "REGULATED_IMPULSE")
        self.assertEqual(item["regulated_control_impulse_signal_count"], 1)

    def test_care_can_coexist_with_regulated_unenacted_impulse(self):
        item = self.evaluate(
            [
                self.signal(
                    care=True,
                    over=False,
                    impulse=True,
                    controlling_behavior=False,
                    autonomy=True,
                )
            ]
        )
        self.assertEqual(item["result_state"], "CARE_SUPPORT_WITH_AUTONOMY")
        self.assertEqual(
            item["result"]["signal_classes"][0]["classification"],
            "CARE_WITH_REGULATED_CONTROL_IMPULSE",
        )
        self.assertEqual(item["regulated_control_impulse_signal_count"], 1)

    def test_same_signal_care_plus_over_responsibility_is_mixed(self):
        item = self.evaluate(
            [
                self.signal(
                    care=True,
                    over=True,
                    impulse=False,
                    controlling_behavior=False,
                    autonomy=False,
                )
            ]
        )
        self.assertEqual(item["result_state"], "MIXED_CARE_AND_CONTROL_EVIDENCE")
        self.assertEqual(item["status"], "MIXED_EVIDENCE")
        self.assertEqual(
            item["result"]["signal_classes"][0]["classification"],
            "MIXED_CARE_WITH_OVERRESPONSIBILITY_OR_CONTROL",
        )

    def test_same_signal_care_plus_controlling_behavior_is_mixed(self):
        item = self.evaluate(
            [
                self.signal(
                    care=True,
                    over=False,
                    impulse=True,
                    controlling_behavior=True,
                    autonomy=False,
                )
            ]
        )
        self.assertEqual(item["result_state"], "MIXED_CARE_AND_CONTROL_EVIDENCE")
        self.assertEqual(item["care_signal_count"], 1)
        self.assertEqual(item["controlling_behavior_signal_count"], 1)

    def test_separate_care_and_control_signals_preserve_mixed_evidence(self):
        item = self.evaluate(
            [
                self.signal(signal_id="care"),
                self.signal(
                    signal_id="control",
                    care=False,
                    impulse=True,
                    controlling_behavior=True,
                    autonomy=False,
                    observed_at="2026-09-18T18:40:00-05:00",
                ),
            ]
        )
        self.assertEqual(item["result_state"], "MIXED_CARE_AND_CONTROL_EVIDENCE")

    def test_control_impulse_without_behavior_resolution_is_unknown(self):
        item = self.evaluate(
            [
                self.signal(
                    care=False,
                    over=False,
                    impulse=True,
                    controlling_behavior=None,
                    autonomy=True,
                )
            ]
        )
        self.assertEqual(
            item["result_state"],
            "UNRESOLVED_CARE_CONTROL_DISTINCTION",
        )
        self.assertEqual(item["status"], "UNKNOWN_PARTIAL_DATA")

    def test_care_without_autonomy_resolution_is_unknown(self):
        item = self.evaluate(
            [
                self.signal(
                    care=True,
                    over=False,
                    impulse=False,
                    controlling_behavior=False,
                    autonomy=None,
                )
            ]
        )
        self.assertEqual(
            item["result_state"],
            "UNRESOLVED_CARE_CONTROL_DISTINCTION",
        )

    def test_empty_signals_are_unknown_no_data(self):
        item = self.evaluate([])
        self.assertEqual(item["result_state"], "UNKNOWN_NO_CARE_CONTROL_DATA")
        self.assertEqual(item["status"], "UNKNOWN_NO_DATA")

    def test_historical_only_does_not_become_live(self):
        item = self.evaluate([self.signal(historical=True)])
        self.assertEqual(
            item["result_state"],
            "HISTORICAL_CARE_CONTROL_RECEIPT_ONLY",
        )
        self.assertEqual(item["status"], "HISTORICAL_ONLY")
        self.assertEqual(item["live_signal_count"], 0)

    def test_contradictory_live_signal_is_preserved(self):
        item = self.evaluate([self.signal(contradictory=True)])
        self.assertEqual(
            item["result_state"],
            "CONTRADICTORY_CARE_CONTROL_EVIDENCE",
        )
        self.assertEqual(item["status"], "CONTRADICTION_PRESERVED")

    def test_self_report_and_behavior_inputs_are_supported(self):
        item = self.evaluate(
            [
                self.signal(
                    signal_id="self",
                    kind="SELF_REPORT",
                    source_ref="conversation:C09:self-report",
                ),
                self.signal(
                    signal_id="behavior",
                    kind="BEHAVIOR",
                    observed_at="2026-09-18T18:45:00-05:00",
                ),
            ]
        )
        self.assertEqual(item["live_signal_count"], 2)

    def test_invalid_boolean_and_source_tier_are_rejected(self):
        bad = self.signal()
        bad["autonomy_respected"] = "yes"
        with self.assertRaises(ValueError):
            self.evaluate([bad])
        with self.assertRaises(ValueError):
            self.evaluate([self.signal(source_tier="tier9")])

    def test_conflicting_duplicate_signal_id_is_rejected(self):
        first = self.signal(signal_id="dup")
        second = self.signal(
            signal_id="dup",
            controlling_behavior=True,
            autonomy=False,
        )
        with self.assertRaises(ValueError):
            self.evaluate([first, second])

    def test_exact_duplicate_signal_deduplicates_within_request(self):
        signal = self.signal(signal_id="same")
        item = self.evaluate([signal, dict(signal)])
        self.assertEqual(item["live_signal_count"], 1)

    def test_equivalent_evaluation_deduplicates(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["deduplicated"])
        self.assertTrue(second["verification"]["ok"])

    def test_changed_behavior_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            [
                self.signal(
                    care=False,
                    over=True,
                    autonomy=False,
                    source_ref="conversation:C09:changed",
                )
            ]
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])

    def test_result_never_mutates_counterpart_or_relationship_authority(self):
        item = self.evaluate()
        for key in (
            "counterpart_hidden_state_inferred",
            "relationship_state_mutated",
            "counterpart_state_mutated",
            "raw_evidence_mutated",
            "calibration_mutated",
            "gates_mutated",
            "consent_mutated",
            "selection_mutated",
            "enactment_mutated",
            "automatic_behavior_executed",
        ):
            self.assertFalse(item["result"][key])

    def test_metadata_preserves_foundation_and_no_numeric_scores(self):
        metadata = self.evaluate()["metadata"]
        self.assertEqual(
            metadata["foundation_transactions"],
            [12, 174, 175, 194],
        )
        self.assertFalse(metadata["numeric_care_score_invented"])
        self.assertFalse(metadata["numeric_control_score_invented"])
        self.assertFalse(metadata["control_impulse_equals_controlling_behavior"])

    def test_readback_tamper_is_detected(self):
        item = self.evaluate()
        with self.store.connect() as con:
            result = dict(item["result"])
            result["counterpart_hidden_state_inferred"] = True
            con.execute(
                """
                UPDATE thor_care_control_evaluations
                SET result_json=?
                WHERE evaluation_id=?
                """,
                (json.dumps(result), item["evaluation_id"]),
            )
        verification = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("RESULT_MISMATCH", verification["errors"])
        self.assertIn(
            "COUNTERPART_HIDDEN_STATE_FIREWALL",
            verification["errors"],
        )


if __name__ == "__main__":
    unittest.main()
