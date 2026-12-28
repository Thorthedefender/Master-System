import tempfile
import unittest
from pathlib import Path

from services.relational.msc_autonomy_preference_prior import (
    AUTHORITY_LAW,
    CONTEXT_KEY_PREFIX,
    ERROR,
    SCHEMA,
    AutonomyPreferencePriorEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class AutonomyPreferencePriorEngineTests(unittest.TestCase):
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
        self.engine = AutonomyPreferencePriorEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def preference(
        self,
        suffix: str,
        *,
        preference_key: str = "support_mode",
        preference_value="prefers autonomy-supportive options over directives",
        validated: bool = True,
    ):
        return self.store.add_context(
            relation_id=self.relation_id,
            context_key=CONTEXT_KEY_PREFIX + preference_key,
            value={
                "validated_preference": validated,
                "preference_key": preference_key,
                "preference_value": preference_value,
                "validation_basis": "owner-reviewed preference history",
                "current_hidden_state_fact": False,
                "current_choice": False,
                "current_instruction": False,
                "suffix": suffix,
            },
            source_tier="tier2",
            confidence=1.0,
            source_kind="learning_thor_validated_preference",
            source_ref="preference-history:" + suffix,
            status="active",
        )

    def test_missing_validated_preference_is_unknown_and_read_only(self):
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            preference_key="support_mode",
        )
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_VALIDATED_PREFERENCE",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(result["history_count"], 0)
        self.assertEqual(result["preference_prior"], [])
        self.assertEqual(result["metadata"]["authority_laws"], [AUTHORITY_LAW])
        self.assertFalse(
            result["metadata"]["raw_message_preference_inference_allowed"]
        )
        self.assertFalse(result["metadata"]["preference_prior_is_current_choice"])
        self.assertFalse(
            result["metadata"]["preference_prior_is_current_instruction"]
        )
        self.assertFalse(result["metadata"]["preference_prior_is_consent"])
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_validated_preference_yields_contextual_prior_and_frozen_source(self):
        prior = self.preference("one")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            preference_key="support_mode",
        )

        self.assertEqual(
            result["result_state"],
            "VALIDATED_AUTONOMY_PREFERENCE_PRIOR",
        )
        self.assertEqual(result["status"], "VALIDATED")
        self.assertEqual(result["history_count"], 1)
        self.assertEqual(result["context_ids"], [prior["context_id"]])
        self.assertEqual(
            result["preference_prior"][0]["preference_value"],
            "prefers autonomy-supportive options over directives",
        )
        frozen = result["preference_history_manifest"][0]
        self.assertEqual(frozen["source_tier"], "tier2")
        self.assertEqual(frozen["source_ref"], "preference-history:one")
        self.assertTrue(frozen["value"]["validated_preference"])
        self.assertFalse(
            result["metadata"]["preference_prior_can_override_boundary_or_consent"]
        )
        self.assertFalse(
            result["metadata"][
                "preference_prior_can_override_explicit_current_instruction"
            ]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_relationship_state"]
        )
        self.assertFalse(result["metadata"]["evaluation_mutates_gate_state"])
        self.assertFalse(result["metadata"]["evaluation_mutates_consent"])
        self.assertFalse(
            result["metadata"]["evaluation_mutates_communication_style"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_ordinary_life_pattern"]
        )
        self.assertTrue(result["verification"]["ok"])

    def test_unvalidated_preference_is_ignored_and_cannot_be_selected(self):
        raw = self.preference("raw", validated=False)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            preference_key="support_mode",
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_VALIDATED_PREFERENCE",
        )
        self.assertEqual(result["history_count"], 0)

        with self.assertRaisesRegex(ValueError, "unvalidated"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                preference_key="support_mode",
                context_ids=[raw["context_id"]],
            )

    def test_explicit_selection_cannot_cross_preference_key(self):
        support = self.preference("support")
        pacing = self.preference(
            "pacing",
            preference_key="advice_pacing",
            preference_value="prefers time to decide without repeated prompting",
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            preference_key="support_mode",
            context_ids=[support["context_id"]],
        )
        self.assertEqual(result["context_ids"], [support["context_id"]])

        with self.assertRaisesRegex(
            ValueError,
            "another relation/preference key",
        ):
            self.engine.evaluate(
                relation_id=self.relation_id,
                preference_key="support_mode",
                context_ids=[pacing["context_id"]],
            )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        prior = self.preference("dedupe")
        kwargs = {
            "relation_id": self.relation_id,
            "preference_key": "support_mode",
            "context_ids": [prior["context_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        second = self.engine.evaluate(**kwargs)

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        prior = self.preference("tamper")
        kwargs = {
            "relation_id": self.relation_id,
            "preference_key": "support_mode",
            "context_ids": [prior["context_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE autonomy_preference_prior_evaluations
                SET history_count=9
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("history_count_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_validated_preference_creates_new_receipt_and_preserves_old(self):
        first_prior = self.preference("history-1")
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            preference_key="support_mode",
        )
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

        second_prior = self.preference(
            "history-2",
            preference_value="prefers choices with room to opt out",
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            preference_key="support_mode",
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["history_count"], 1)
        self.assertEqual(second["history_count"], 2)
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
                preference_key="",
            )


if __name__ == "__main__":
    unittest.main()
