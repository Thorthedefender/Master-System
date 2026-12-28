import tempfile
import unittest
from pathlib import Path

from services.relational.msc_ordinary_life_pattern_prior import (
    AUTHORITY_LAW,
    CONTEXT_KEY_PREFIX,
    ERROR,
    MIN_LONGITUDINAL_ANCHORS,
    SCHEMA,
    OrdinaryLifePatternPriorEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class OrdinaryLifePatternPriorEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = RelationalCalibrationStore(
            Path(self.temp.name) / "relational.sqlite3"
        )
        self.relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = self.relation["relation_id"]
        self.engine = OrdinaryLifePatternPriorEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def routine(
        self,
        suffix: str,
        *,
        pattern_key: str = "workday_pacing",
        pattern_value="ordinary workday pacing includes long response gaps",
        anchors: int = 1,
        validated: bool = True,
    ):
        return self.store.add_context(
            relation_id=self.relation_id,
            context_key=CONTEXT_KEY_PREFIX + pattern_key,
            value={
                "validated_longitudinal_routine": validated,
                "pattern_key": pattern_key,
                "pattern_value": pattern_value,
                "longitudinal_anchor_count": anchors,
                "validation_basis": "owner-reviewed repeated C01/C04 routine",
                "current_hidden_state_fact": False,
                "current_activity": False,
                "current_availability": False,
                "suffix": suffix,
            },
            source_tier="tier2",
            confidence=1.0,
            source_kind="learning_thor_validated_longitudinal_routine",
            source_ref="routine-history:" + suffix,
            status="active",
        )

    def test_missing_history_is_unknown_and_read_only(self):
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            pattern_key="workday_pacing",
        )
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_LONGITUDINAL_ROUTINE_HISTORY",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(result["history_count"], 0)
        self.assertEqual(result["longitudinal_anchor_count"], 0)
        self.assertEqual(result["pattern_prior"], [])
        self.assertEqual(result["metadata"]["authority_laws"], [AUTHORITY_LAW])
        self.assertFalse(
            result["metadata"]["single_recent_event_can_define_pattern"]
        )
        self.assertFalse(result["metadata"]["pattern_prior_is_current_activity"])
        self.assertFalse(
            result["metadata"]["pattern_prior_is_current_availability"]
        )
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_single_anchor_stays_unknown_insufficient_history(self):
        self.routine("one-anchor", anchors=1)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            pattern_key="workday_pacing",
        )

        self.assertEqual(
            result["result_state"],
            "UNKNOWN_INSUFFICIENT_LONGITUDINAL_ROUTINE_HISTORY",
        )
        self.assertEqual(result["status"], "UNKNOWN_INSUFFICIENT_HISTORY")
        self.assertEqual(result["history_count"], 1)
        self.assertEqual(result["longitudinal_anchor_count"], 1)
        self.assertEqual(
            result["metadata"]["minimum_longitudinal_anchors"],
            MIN_LONGITUDINAL_ANCHORS,
        )

    def test_validated_longitudinal_pattern_freezes_context_without_current_state(self):
        prior = self.routine("aggregate", anchors=2)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            pattern_key="workday_pacing",
        )

        self.assertEqual(
            result["result_state"],
            "VALIDATED_ORDINARY_LIFE_PATTERN_PRIOR",
        )
        self.assertEqual(result["status"], "VALIDATED")
        self.assertEqual(result["history_count"], 1)
        self.assertEqual(result["longitudinal_anchor_count"], 2)
        self.assertEqual(result["context_ids"], [prior["context_id"]])
        self.assertEqual(
            result["pattern_prior"][0]["pattern_value"],
            "ordinary workday pacing includes long response gaps",
        )
        frozen = result["routine_history_manifest"][0]
        self.assertEqual(frozen["source_tier"], "tier2")
        self.assertEqual(frozen["source_ref"], "routine-history:aggregate")
        self.assertTrue(frozen["value"]["validated_longitudinal_routine"])
        self.assertFalse(
            result["metadata"]["pattern_prior_is_current_hidden_state_fact"]
        )
        self.assertFalse(result["metadata"]["pattern_prior_is_current_intent"])
        self.assertFalse(result["metadata"]["pattern_prior_is_consent"])
        self.assertFalse(
            result["metadata"]["evaluation_mutates_relationship_state"]
        )
        self.assertFalse(result["metadata"]["evaluation_mutates_gate_state"])
        self.assertFalse(result["metadata"]["evaluation_mutates_consent"])
        self.assertFalse(
            result["metadata"]["evaluation_mutates_communication_style"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_autonomy_preference"]
        )
        self.assertTrue(result["verification"]["ok"])

    def test_multiple_one_anchor_records_can_form_repeated_history(self):
        first = self.routine("history-1", anchors=1)
        second = self.routine("history-2", anchors=1)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            pattern_key="workday_pacing",
        )

        self.assertEqual(
            result["result_state"],
            "VALIDATED_ORDINARY_LIFE_PATTERN_PRIOR",
        )
        self.assertEqual(result["longitudinal_anchor_count"], 2)
        self.assertEqual(result["history_count"], 2)
        self.assertEqual(
            result["context_ids"],
            [first["context_id"], second["context_id"]],
        )

    def test_unvalidated_routine_is_ignored_and_cannot_be_selected(self):
        raw = self.routine("raw", anchors=5, validated=False)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            pattern_key="workday_pacing",
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_LONGITUDINAL_ROUTINE_HISTORY",
        )

        with self.assertRaisesRegex(ValueError, "unvalidated"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                pattern_key="workday_pacing",
                context_ids=[raw["context_id"]],
            )

    def test_explicit_selection_cannot_cross_pattern_key(self):
        work = self.routine("work", anchors=2)
        sleep = self.routine(
            "sleep",
            pattern_key="sleep_rhythm",
            pattern_value="ordinary sleep rhythm shifts response availability",
            anchors=2,
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            pattern_key="workday_pacing",
            context_ids=[work["context_id"]],
        )
        self.assertEqual(result["context_ids"], [work["context_id"]])

        with self.assertRaisesRegex(ValueError, "another relation/pattern key"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                pattern_key="workday_pacing",
                context_ids=[sleep["context_id"]],
            )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        prior = self.routine("dedupe", anchors=2)
        kwargs = {
            "relation_id": self.relation_id,
            "pattern_key": "workday_pacing",
            "context_ids": [prior["context_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        second = self.engine.evaluate(**kwargs)

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        prior = self.routine("tamper", anchors=2)
        kwargs = {
            "relation_id": self.relation_id,
            "pattern_key": "workday_pacing",
            "context_ids": [prior["context_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE ordinary_life_pattern_prior_evaluations
                SET longitudinal_anchor_count=9
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "longitudinal_anchor_count_mismatch",
            verification["errors"],
        )
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_routine_history_creates_new_receipt_and_preserves_old(self):
        first_prior = self.routine("history-a", anchors=2)
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            pattern_key="workday_pacing",
        )
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

        second_prior = self.routine(
            "history-b",
            anchors=1,
            pattern_value="routine also includes independent evening activity",
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            pattern_key="workday_pacing",
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["longitudinal_anchor_count"], 2)
        self.assertEqual(second["longitudinal_anchor_count"], 3)
        self.assertEqual(
            second["context_ids"],
            [first_prior["context_id"], second_prior["context_id"]],
        )
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )
        self.assertTrue(
            self.engine.verify_evaluation(second["evaluation_id"])["ok"]
        )

    def test_native_error_identity_is_stable(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id=self.relation_id,
                pattern_key="",
            )


if __name__ == "__main__":
    unittest.main()
