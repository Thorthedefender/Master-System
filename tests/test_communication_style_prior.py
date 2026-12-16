import tempfile
import unittest
from pathlib import Path

from services.relational.msc_communication_style_prior import (
    AUTHORITY_LAW,
    CONTEXT_KEY_PREFIX,
    ERROR,
    SCHEMA,
    CommunicationStylePriorEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class CommunicationStylePriorEngineTests(unittest.TestCase):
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
        self.engine = CommunicationStylePriorEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def history(
        self,
        suffix: str,
        *,
        style_key: str = "directness",
        style_value="prefers direct low-pressure communication",
        validated: bool = True,
    ):
        return self.store.add_context(
            relation_id=self.relation_id,
            context_key=CONTEXT_KEY_PREFIX + style_key,
            value={
                "validated_style_history": validated,
                "style_key": style_key,
                "style_value": style_value,
                "validation_basis": "owner-reviewed longitudinal history",
                "current_hidden_state_fact": False,
                "suffix": suffix,
            },
            source_tier="tier2",
            confidence=1.0,
            source_kind="learning_thor_validated_style_history",
            source_ref="style-history:" + suffix,
            status="active",
        )

    def test_missing_validated_history_is_explicit_unknown_and_read_only(self):
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            style_key="directness",
        )
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_VALIDATED_STYLE_HISTORY",
        )
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(result["history_count"], 0)
        self.assertEqual(result["style_prior"], [])
        self.assertEqual(result["metadata"]["authority_laws"], [AUTHORITY_LAW])
        self.assertFalse(result["metadata"]["raw_message_style_inference_allowed"])
        self.assertFalse(
            result["metadata"]["style_prior_is_current_hidden_state_fact"]
        )
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_validated_style_history_yields_contextual_prior_and_frozen_source(self):
        prior = self.history("one")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            style_key="directness",
        )

        self.assertEqual(
            result["result_state"],
            "VALIDATED_COMMUNICATION_STYLE_PRIOR",
        )
        self.assertEqual(result["status"], "VALIDATED")
        self.assertEqual(result["history_count"], 1)
        self.assertEqual(result["context_ids"], [prior["context_id"]])
        self.assertEqual(
            result["style_prior"][0]["style_value"],
            "prefers direct low-pressure communication",
        )
        frozen = result["style_history_manifest"][0]
        self.assertEqual(frozen["source_tier"], "tier2")
        self.assertEqual(frozen["source_ref"], "style-history:one")
        self.assertTrue(frozen["value"]["validated_style_history"])
        self.assertFalse(
            result["metadata"]["evaluation_mutates_relationship_state"]
        )
        self.assertFalse(result["metadata"]["evaluation_mutates_gate_state"])
        self.assertFalse(result["metadata"]["evaluation_mutates_consent"])
        self.assertFalse(
            result["metadata"]["evaluation_mutates_autonomy_preference"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_ordinary_life_pattern"]
        )
        self.assertTrue(result["verification"]["ok"])

    def test_unvalidated_history_is_ignored_and_cannot_be_explicitly_selected(self):
        raw = self.history("raw", validated=False)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            style_key="directness",
        )
        self.assertEqual(
            result["result_state"],
            "UNKNOWN_NO_VALIDATED_STYLE_HISTORY",
        )
        self.assertEqual(result["history_count"], 0)

        with self.assertRaisesRegex(ValueError, "unvalidated"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                style_key="directness",
                context_ids=[raw["context_id"]],
            )

    def test_explicit_selection_cannot_cross_style_key(self):
        direct = self.history("direct", style_key="directness")
        pacing = self.history(
            "pacing",
            style_key="pacing",
            style_value="allows conversational pauses",
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            style_key="directness",
            context_ids=[direct["context_id"]],
        )
        self.assertEqual(result["context_ids"], [direct["context_id"]])

        with self.assertRaisesRegex(ValueError, "another relation/style key"):
            self.engine.evaluate(
                relation_id=self.relation_id,
                style_key="directness",
                context_ids=[pacing["context_id"]],
            )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        prior = self.history("dedupe")
        kwargs = {
            "relation_id": self.relation_id,
            "style_key": "directness",
            "context_ids": [prior["context_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        second = self.engine.evaluate(**kwargs)

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        prior = self.history("tamper")
        kwargs = {
            "relation_id": self.relation_id,
            "style_key": "directness",
            "context_ids": [prior["context_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE communication_style_prior_evaluations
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

    def test_later_validated_history_creates_new_receipt_and_preserves_old_one(self):
        first_prior = self.history("history-1")
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            style_key="directness",
        )
        self.assertTrue(
            self.engine.verify_evaluation(first["evaluation_id"])["ok"]
        )

        second_prior = self.history(
            "history-2",
            style_value="prefers directness with lower-pressure pacing",
        )
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            style_key="directness",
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
                style_key="",
            )


if __name__ == "__main__":
    unittest.main()
