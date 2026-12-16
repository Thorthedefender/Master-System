import tempfile
import unittest
from pathlib import Path

from services.relational.msc_high_state_settlement_policy import (
    AUTHORITY_LAWS,
    ERROR,
    PRIMARY_AUTHORITY_LAW,
    SCHEMA,
    HighStateSettlementPolicyEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class HighStateSettlementPolicyEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(Path(self.temp.name) / "relational.sqlite3")
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = self.relation["relation_id"]
        self.engine = HighStateSettlementPolicyEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def wall(value="YES", *, direction="Aff:positive", source_ref="fixture:wall"):
        return {
            "wall_key": "Aff",
            "direction_key": direction,
            "high_state": value,
            "center_value": 8.4,
            "state_label": "HIGH / SATURATED",
            "source_ref": source_ref,
            "source_tier": "tier1",
            "source_identity": "master-wall:2026-09-23",
            "observed_at": "2026-09-23T18:00:00-05:00",
            "metadata": {"fixture": "high-state"},
        }

    @staticmethod
    def recurrence(
        established="YES",
        *,
        ordinary="YES",
        direction="Aff:positive",
        count=3,
        source_ref="fixture:recurrence",
    ):
        return {
            "recurrence_key": "aff-ordinary-recurrence",
            "direction_key": direction,
            "recurrence_established": established,
            "ordinary_evidence": ordinary,
            "independent_episode_count": count,
            "source_ref": source_ref,
            "source_tier": "tier1",
            "source_identity": "recurrence:2026-09-23",
            "observed_at": "2026-09-23T18:05:00-05:00",
            "metadata": {"same_direction": True},
        }

    def evaluate(self, wall=None, recurrence=None, *, horizon="current"):
        return self.engine.evaluate(
            relation_id=self.relation_id,
            horizon_kind=horizon,
            high_state_wall=wall or self.wall(),
            recurrence_state=recurrence or self.recurrence(),
        )

    def test_high_state_same_direction_ordinary_recurrence_reinforces(self):
        before = self.store.state(self.relation_id)
        result = self.evaluate()
        after = self.store.state(self.relation_id)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "HIGH_STATE_SETTLEMENT_CONFIDENCE_REINFORCEMENT",
        )
        self.assertTrue(result["settlement_reinforcement_eligible"])
        self.assertTrue(result["confidence_reinforcement_eligible"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])
        self.assertTrue(result["verification"]["ok"])

    def test_not_high_state_does_not_apply_policy(self):
        result = self.evaluate(wall=self.wall("NO"))
        self.assertEqual(result["result_state"], "NOT_HIGH_STATE_POLICY_APPLICABLE")
        self.assertFalse(result["settlement_reinforcement_eligible"])
        self.assertFalse(result["confidence_reinforcement_eligible"])

    def test_high_state_without_recurrence_does_not_reinforce(self):
        result = self.evaluate(recurrence=self.recurrence("NO"))
        self.assertEqual(result["result_state"], "HIGH_STATE_NO_RECURRENCE_REINFORCEMENT")
        self.assertFalse(result["settlement_reinforcement_eligible"])

    def test_nonordinary_evidence_requires_separate_adjudication(self):
        result = self.evaluate(recurrence=self.recurrence("YES", ordinary="NO"))
        self.assertEqual(
            result["result_state"],
            "HIGH_STATE_NON_ORDINARY_EVIDENCE_REQUIRES_SEPARATE_ADJUDICATION",
        )
        self.assertFalse(result["confidence_reinforcement_eligible"])

    def test_direction_mismatch_does_not_reinforce(self):
        result = self.evaluate(
            recurrence=self.recurrence(direction="Aff:opposing")
        )
        self.assertEqual(
            result["result_state"],
            "HIGH_STATE_DIRECTION_MISMATCH_NO_REINFORCEMENT",
        )

    def test_explicit_boolean_forms_normalize(self):
        result = self.evaluate(
            wall=self.wall("SATURATED"),
            recurrence=self.recurrence("ESTABLISHED", ordinary=True),
        )
        self.assertTrue(result["high_state_wall"]["normalized_high_state"])
        self.assertTrue(
            result["recurrence_state"]["normalized_recurrence_established"]
        )
        self.assertTrue(result["recurrence_state"]["normalized_ordinary_evidence"])

    def test_source_native_values_are_preserved(self):
        result = self.evaluate(
            wall=self.wall("HIGH"),
            recurrence=self.recurrence(1, ordinary="TRUE"),
        )
        self.assertEqual(result["high_state_wall"]["high_state"], "HIGH")
        self.assertEqual(result["recurrence_state"]["recurrence_established"], 1)
        self.assertEqual(result["recurrence_state"]["ordinary_evidence"], "TRUE")

    def test_missing_wall_provenance_rejects(self):
        wall = self.wall()
        wall["source_ref"] = ""
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(wall=wall)

    def test_missing_recurrence_provenance_rejects(self):
        recurrence = self.recurrence()
        recurrence["source_identity"] = ""
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(recurrence=recurrence)

    def test_invalid_boolean_state_rejects(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(wall=self.wall("MAYBE"))

    def test_invalid_episode_count_rejects(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.evaluate(recurrence=self.recurrence(count=-1))

    def test_equivalent_request_deduplicates_after_verification(self):
        first = self.evaluate()
        second = self.evaluate()
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])

    def test_changed_source_creates_new_receipt(self):
        first = self.evaluate()
        second = self.evaluate(
            recurrence=self.recurrence(source_ref="fixture:recurrence:v2")
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])
        self.assertTrue(self.engine.verify_evaluation(second["evaluation_id"])["ok"])

    def test_current_and_historical_horizons_remain_separate(self):
        current = self.evaluate(horizon="current")
        historical = self.evaluate(horizon="historical")
        self.assertNotEqual(current["evaluation_id"], historical["evaluation_id"])
        self.assertEqual(current["horizon_kind"], "current")
        self.assertEqual(historical["horizon_kind"], "historical")

    def test_tamper_detection_blocks_verified_dedupe(self):
        item = self.evaluate()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE high_state_settlement_evaluations
                SET result_state='TAMPERED'
                WHERE evaluation_id=?
                """,
                (item["evaluation_id"],),
            )
        check = self.engine.verify_evaluation(item["evaluation_id"])
        self.assertFalse(check["ok"])
        self.assertIn("result_state_mismatch", check["errors"])
        with self.assertRaisesRegex(RuntimeError, ERROR):
            self.evaluate()

    def test_policy_does_not_apply_center_or_numeric_deltas(self):
        result = self.evaluate()
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["center_movement_required_by_policy"])
        self.assertFalse(projection["center_hold_adjudicated_here"])
        self.assertFalse(projection["numeric_settlement_delta_applied"])
        self.assertFalse(projection["numeric_confidence_delta_applied"])

    def test_policy_does_not_promote_floor_selection_enactment_or_consent(self):
        result = self.evaluate()
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["floor_promotion_applied"])
        self.assertFalse(projection["behavioral_selection_promoted"])
        self.assertFalse(projection["formal_selection_promoted"])
        self.assertFalse(projection["enactment_promoted"])
        self.assertFalse(projection["gate_or_consent_reopened"])

    def test_policy_does_not_promote_escalation_or_mutate_calibration(self):
        result = self.evaluate()
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["local_or_global_escalation_promoted"])
        self.assertFalse(projection["calibration_mutated"])
        self.assertFalse(result["calibration_mutated"])

    def test_episode_count_is_not_a_recurrence_formula(self):
        result = self.evaluate(recurrence=self.recurrence(count=999))
        projection = result["source_manifest"]["projection"]
        self.assertFalse(projection["episode_count_to_recurrence_formula_applied"])

    def test_authority_and_future_scope_contract(self):
        result = self.evaluate()
        metadata = result["metadata"]
        self.assertEqual(PRIMARY_AUTHORITY_LAW, "AUTH-023")
        self.assertIn("AUTH-035", AUTHORITY_LAWS)
        self.assertIn("AUTH-040", AUTHORITY_LAWS)
        self.assertFalse(metadata["transaction_167_center_hold_implemented_here"])
        self.assertFalse(
            metadata["transaction_168_confidence_strengthening_implemented_here"]
        )

    def test_relation_and_horizon_are_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                horizon_kind="current",
                high_state_wall=self.wall(),
                recurrence_state=self.recurrence(),
            )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id=self.relation_id,
                horizon_kind="future",
                high_state_wall=self.wall(),
                recurrence_state=self.recurrence(),
            )


if __name__ == "__main__":
    unittest.main()
