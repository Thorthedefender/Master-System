import tempfile
import unittest
from pathlib import Path

from services.relational.msc_context_manual_engine import (
    AUTHORITY_LAW,
    ERROR,
    SCHEMA,
    ContextManualEngine,
)
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class ContextManualEngineTests(unittest.TestCase):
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
        self.engine = ContextManualEngine(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def prior(
        self,
        suffix: str,
        *,
        context_key: str = "learning_thor.manual.communication_context",
    ):
        return self.store.add_context(
            relation_id=self.relation_id,
            context_key=context_key,
            value={
                "reported_pattern": "prefers direct low-pressure communication",
                "manual_prior_only": True,
                "current_hidden_state_fact": False,
                "suffix": suffix,
            },
            source_tier="tier2",
            confidence=1.0,
            source_kind="learning_thor_manual",
            source_ref="manual:" + suffix,
            status="active",
        )

    def test_missing_prior_is_explicit_unknown_without_hidden_state_inference(self):
        before = self.store.state(self.relation_id)
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            context_key="learning_thor.manual.unknown",
        )
        after = self.store.state(self.relation_id)

        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["result_state"], "UNKNOWN_NO_VALIDATED_PRIOR")
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual(result["prior_count"], 0)
        self.assertEqual(result["context_ids"], [])
        self.assertTrue(result["verification"]["ok"])
        self.assertEqual(result["metadata"]["authority_laws"], [AUTHORITY_LAW])
        self.assertTrue(result["metadata"]["prior_remains_context"])
        self.assertFalse(
            result["metadata"]["prior_is_current_hidden_state_fact"]
        )
        self.assertEqual(before["formal_states"], after["formal_states"])
        self.assertEqual(before["process_states"], after["process_states"])
        self.assertEqual(before["active_gates"], after["active_gates"])

    def test_validated_prior_stays_context_and_freezes_provenance(self):
        prior = self.prior("one")
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            context_key=prior["context_key"],
        )

        self.assertEqual(result["result_state"], "VALIDATED_PRIOR_CONTEXT")
        self.assertEqual(result["status"], "VALIDATED")
        self.assertEqual(result["prior_count"], 1)
        self.assertEqual(result["context_ids"], [prior["context_id"]])
        frozen = result["prior_manifest"][0]
        self.assertEqual(frozen["context_id"], prior["context_id"])
        self.assertEqual(frozen["source_tier"], "tier2")
        self.assertEqual(frozen["source_ref"], "manual:one")
        self.assertEqual(
            frozen["value"]["reported_pattern"],
            "prefers direct low-pressure communication",
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_source_evidence"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_relationship_state"]
        )
        self.assertFalse(result["metadata"]["evaluation_mutates_wall_state"])
        self.assertFalse(result["metadata"]["evaluation_mutates_gate_state"])
        self.assertFalse(result["metadata"]["evaluation_mutates_consent"])
        self.assertFalse(
            result["metadata"]["evaluation_mutates_formal_selection"]
        )
        self.assertFalse(
            result["metadata"]["evaluation_mutates_current_hidden_state"]
        )

    def test_explicit_context_selection_must_match_active_relation_and_key(self):
        selected = self.prior("selected")
        other = self.prior(
            "other-key",
            context_key="learning_thor.manual.other",
        )
        result = self.engine.evaluate(
            relation_id=self.relation_id,
            context_key=selected["context_key"],
            context_ids=[selected["context_id"]],
        )
        self.assertEqual(result["context_ids"], [selected["context_id"]])

        with self.assertRaisesRegex(
            ValueError,
            "missing, inactive, or belongs to another relation/context key",
        ):
            self.engine.evaluate(
                relation_id=self.relation_id,
                context_key=selected["context_key"],
                context_ids=[other["context_id"]],
            )
        with self.assertRaisesRegex(
            ValueError,
            "explicit context_ids selection cannot be empty",
        ):
            self.engine.evaluate(
                relation_id=self.relation_id,
                context_key=selected["context_key"],
                context_ids=[],
            )

    def test_equivalent_evaluation_deduplicates_after_verification(self):
        prior = self.prior("dedupe")
        kwargs = {
            "relation_id": self.relation_id,
            "context_key": prior["context_key"],
            "context_ids": [prior["context_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        second = self.engine.evaluate(**kwargs)

        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertTrue(second["verification"]["ok"])

    def test_tamper_is_detected_and_blocks_deduplicated_readback(self):
        prior = self.prior("tamper")
        kwargs = {
            "relation_id": self.relation_id,
            "context_key": prior["context_key"],
            "context_ids": [prior["context_id"]],
        }
        first = self.engine.evaluate(**kwargs)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE context_manual_prior_evaluations
                SET prior_count=9
                WHERE evaluation_id=?
                """,
                (first["evaluation_id"],),
            )
        verification = self.engine.verify_evaluation(first["evaluation_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("prior_count_mismatch", verification["errors"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )
        with self.assertRaisesRegex(
            RuntimeError,
            "existing evaluation readback verification failed",
        ):
            self.engine.evaluate(**kwargs)

    def test_later_prior_creates_new_receipt_without_invalidating_history(self):
        first_prior = self.prior("history-1")
        first = self.engine.evaluate(
            relation_id=self.relation_id,
            context_key=first_prior["context_key"],
        )
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])

        second_prior = self.prior("history-2")
        second = self.engine.evaluate(
            relation_id=self.relation_id,
            context_key=first_prior["context_key"],
        )
        self.assertNotEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["prior_count"], 1)
        self.assertEqual(second["prior_count"], 2)
        self.assertEqual(
            second["context_ids"],
            [first_prior["context_id"], second_prior["context_id"]],
        )
        self.assertTrue(self.engine.verify_evaluation(first["evaluation_id"])["ok"])
        self.assertTrue(self.engine.verify_evaluation(second["evaluation_id"])["ok"])

    def test_native_error_identity_is_stable(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.engine.evaluate(
                relation_id="",
                context_key="missing",
            )


if __name__ == "__main__":
    unittest.main()
