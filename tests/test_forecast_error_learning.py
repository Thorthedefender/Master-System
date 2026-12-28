import tempfile
import unittest
from pathlib import Path

from services.learning.msc_learning_store import LearningFabricStore
from services.relational.msc_forecast_error_learning import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    ForecastErrorLearningEngine,
)
from services.relational.msc_forecast_outcome_scoring import (
    ForecastOutcomeScoringEngine,
)
from services.relational.msc_prediction_register import PredictionRegisterEngine
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class ForecastErrorLearningEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = RelationalCalibrationStore(
            root / "relational.sqlite3"
        )
        self.learning_store = LearningFabricStore(
            root / "learning.sqlite3"
        )
        relation = self.store.create_relation(
            person_a_id="person-thor",
            person_b_id="person-els",
            label="Learning Thor",
        )
        self.relation_id = relation["relation_id"]
        self.predictions = PredictionRegisterEngine(self.store)
        self.scoring = ForecastOutcomeScoringEngine(self.store)
        self.engine = ForecastErrorLearningEngine(
            self.store,
            learning_store=self.learning_store,
        )
        self.prediction = self.predictions.register(
            relation_id=self.relation_id,
            code="P1",
            title="Naturalistic branch test",
            prediction_text="A naturalistic re-initiation may occur.",
            evidence_cutoff="2026-09-17T08:00:00-05:00",
            hit_conditions=["Naturalistic re-initiation is observed."],
            miss_conditions=["Window closes without re-initiation."],
            basis_event_ids=[],
            observation_window="2026-09-17 through 2026-09-24",
            confidence=None,
            naturalistic_only=True,
            model_epoch="learning-thor-migration",
            source_ref="C11",
            actor="owner-admin",
        )
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="chat_message",
            source_ref="C11/outcome",
            source_revision_id="rev-1",
            evidence_unit_id="outcome-1",
            event_time="2026-09-18T09:00:00-05:00",
            available_to_engine_at="2026-09-18T09:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Naturalistic outcome observed.",
            metadata={},
        )
        self.score = self.scoring.score(
            prediction_entry_id=self.prediction["entry_id"],
            evidence_event_ids=[event["event_id"]],
            resolution_class="MISS",
            outcome_summary="The preregistered claim missed.",
            hit_criteria={"naturalistic_reinitiation": False},
            miss_criteria={"window_closed_without_event": True},
            error_score=0.8,
            notes="Representative C11 score.",
            actor="owner-admin",
        )

    def tearDown(self):
        self.temp.cleanup()

    def learn(self, **overrides):
        values = {
            "score_id": self.score["score_id"],
            "actor_person_id": "person-thor",
            "note": "Learn from the forecast error after review.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.learn(**values)

    def _new_score(
        self,
        *,
        resolution_class="HIT",
        error_score=0.1,
        suffix="two",
    ):
        event = self.store.record_event(
            relation_id=self.relation_id,
            source_kind="chat_message",
            source_ref=f"C11/outcome-{suffix}",
            source_revision_id=f"rev-{suffix}",
            evidence_unit_id=f"outcome-{suffix}",
            event_time="2026-09-19T09:00:00-05:00",
            available_to_engine_at="2026-09-19T09:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Later naturalistic outcome.",
            metadata={},
        )
        return self.scoring.score(
            prediction_entry_id=self.prediction["entry_id"],
            evidence_event_ids=[event["event_id"]],
            resolution_class=resolution_class,
            outcome_summary="Later scored outcome.",
            hit_criteria={},
            miss_criteria={},
            error_score=error_score,
            notes="Second CAP-192 score.",
            actor="owner-admin",
        )

    def test_valid_error_creates_owner_review_learning_candidate(self):
        item = self.learn()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["learning_status"], "PENDING_OWNER_REVIEW")
        self.assertTrue(item["owner_review_required"])
        self.assertTrue(item["learning_candidate_created"])
        self.assertIsNotNone(item["learning_observation_id"])
        self.assertTrue(item["verification"]["ok"])

    def test_source_capability_metadata_is_cap_193(self):
        metadata = self.learn()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-193")
        self.assertEqual(metadata["audit_unit"], "LT-AUDIT-MIG-193")
        self.assertEqual(
            metadata["input_contract"],
            "VERIFIED_CAP192_FORECAST_ERROR",
        )

    def test_scored_error_is_preserved_exactly(self):
        item = self.learn()
        self.assertEqual(item["error_score"], 0.8)
        self.assertEqual(
            item["learning_manifest"]["score"]["error_score"],
            0.8,
        )
        self.assertEqual(item["resolution_class"], "MISS")
        self.assertEqual(
            item["learning_manifest"]["score"]["resolution_class"],
            "MISS",
        )

    def test_cap192_frozen_context_is_preserved(self):
        item = self.learn()
        score = item["learning_manifest"]["score"]
        self.assertEqual(score["score_id"], self.score["score_id"])
        self.assertEqual(
            score["prediction_entry_id"],
            self.prediction["entry_id"],
        )
        prediction = score["source_manifest"]["prediction"]
        self.assertEqual(
            prediction["claim"],
            "A naturalistic re-initiation may occur.",
        )

    def test_output_is_model_derived_not_source_evidence(self):
        item = self.learn()
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertFalse(
            item["authority"]["learning_output_is_source_evidence"]
        )

    def test_learning_does_not_mutate_relational_authorities(self):
        authority = self.learn()["authority"]
        self.assertFalse(authority["learning_output_moves_formal_state"])
        self.assertFalse(authority["learning_output_mutates_source_state"])
        self.assertFalse(authority["learning_output_mutates_live_state"])
        self.assertFalse(
            authority["learning_output_mutates_counterpart_state"]
        )
        self.assertFalse(
            authority["learning_output_mutates_relationship_state"]
        )
        self.assertFalse(
            authority["learning_output_mutates_relationship_wall"]
        )
        self.assertFalse(authority["learning_output_mutates_gates"])
        self.assertFalse(authority["learning_output_mutates_consent"])
        self.assertFalse(authority["learning_output_mutates_calibration"])
        self.assertFalse(authority["learning_output_updates_model_weights"])
        self.assertFalse(authority["learning_output_executes_behavior"])

    def test_no_training_candidate_is_created_automatically(self):
        item = self.learn()
        self.assertFalse(item["training_candidate_created"])
        with self.learning_store.connect() as con:
            count = con.execute(
                "SELECT COUNT(*) AS n FROM training_candidates"
            ).fetchone()["n"]
        self.assertEqual(count, 0)

    def test_learning_observation_stays_pending_owner_review(self):
        item = self.learn()
        with self.learning_store.connect() as con:
            row = con.execute(
                """
                SELECT review_state,feature_type,confidence
                FROM observations WHERE observation_id=?
                """,
                (item["learning_observation_id"],),
            ).fetchone()
        self.assertEqual(row["review_state"], "pending")
        self.assertEqual(
            row["feature_type"],
            "forecast_prediction_error",
        )
        self.assertEqual(row["confidence"], 1.0)

    def test_learning_source_is_derived_feedback_not_source_evidence(self):
        item = self.learn()
        with self.learning_store.connect() as con:
            row = con.execute(
                """
                SELECT source_kind,modality,metadata_json
                FROM sources WHERE source_id=?
                """,
                (item["learning_source_id"],),
            ).fetchone()
        self.assertEqual(row["source_kind"], "forecast_error_learning")
        self.assertEqual(row["modality"], "forecast_error")
        metadata = __import__("json").loads(row["metadata_json"])
        self.assertTrue(metadata["model_derived_feedback"])
        self.assertFalse(metadata["source_evidence"])
        self.assertTrue(metadata["owner_review_required"])
        self.assertFalse(metadata["automatic_training"])

    def test_cap191_and_cap192_receipts_remain_unchanged(self):
        prediction_before = self.predictions.latest_entry(
            self.relation_id,
            code="P1",
        )
        score_before = self.scoring.verify_score(self.score["score_id"])
        self.learn()
        prediction_after = self.predictions.latest_entry(
            self.relation_id,
            code="P1",
        )
        score_after = self.scoring.verify_score(self.score["score_id"])
        self.assertEqual(
            prediction_before["entry_fingerprint"],
            prediction_after["entry_fingerprint"],
        )
        self.assertEqual(score_before, score_after)

    def test_equivalent_learning_request_deduplicates(self):
        first = self.learn()
        second = self.learn()
        self.assertEqual(first["learning_id"], second["learning_id"])
        self.assertTrue(second["deduplicated"])

    def test_same_score_changed_note_is_rejected_as_frozen_receipt(self):
        self.learn(note="first note")
        with self.assertRaisesRegex(ValueError, "different frozen"):
            self.learn(note="changed note")

    def test_missing_error_score_defers_without_learning_candidate(self):
        score = self._new_score(
            resolution_class="MISS",
            error_score=None,
            suffix="no-error",
        )
        item = self.learn(
            score_id=score["score_id"],
            note="No numeric error supplied.",
        )
        self.assertEqual(
            item["learning_status"],
            "DEFERRED_NO_ERROR_SCORE",
        )
        self.assertIsNone(item["learning_observation_id"])
        self.assertFalse(item["owner_review_required"])
        self.assertFalse(item["learning_candidate_created"])
        self.assertIsNone(item["error_score"])

    def test_unresolved_score_defers_even_with_numeric_error(self):
        score = self._new_score(
            resolution_class="UNRESOLVED",
            error_score=0.4,
            suffix="unresolved",
        )
        item = self.learn(score_id=score["score_id"])
        self.assertEqual(
            item["learning_status"],
            "DEFERRED_UNRESOLVED",
        )
        self.assertIsNone(item["learning_observation_id"])
        self.assertFalse(item["learning_candidate_created"])

    def test_partial_score_can_create_review_candidate(self):
        score = self._new_score(
            resolution_class="PARTIAL",
            error_score=0.3,
            suffix="partial",
        )
        item = self.learn(score_id=score["score_id"])
        self.assertEqual(item["learning_status"], "PENDING_OWNER_REVIEW")
        self.assertTrue(item["learning_candidate_created"])

    def test_hit_score_can_create_review_candidate(self):
        score = self._new_score(
            resolution_class="HIT",
            error_score=0.1,
            suffix="hit",
        )
        item = self.learn(score_id=score["score_id"])
        self.assertEqual(item["learning_status"], "PENDING_OWNER_REVIEW")
        self.assertTrue(item["learning_candidate_created"])

    def test_score_id_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.learn(score_id="")

    def test_unknown_score_is_rejected(self):
        with self.assertRaises(KeyError):
            self.learn(score_id="missing-score")

    def test_score_tamper_blocks_learning(self):
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_outcome_scores
                SET outcome_summary='tampered'
                WHERE score_id=?
                """,
                (self.score["score_id"],),
            )
        with self.assertRaisesRegex(RuntimeError, "readback verification"):
            self.learn()

    def test_latest_and_list_filter_by_score(self):
        first = self.learn()
        second_score = self._new_score(suffix="filter")
        self.learn(score_id=second_score["score_id"])
        latest = self.engine.latest_learning(
            self.relation_id,
            score_id=self.score["score_id"],
        )
        items = self.engine.list_learning(
            self.relation_id,
            score_id=self.score["score_id"],
        )
        self.assertEqual(latest["learning_id"], first["learning_id"])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["score_id"], self.score["score_id"])

    def test_readback_verification_detects_error_tamper(self):
        item = self.learn()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_error_learning_receipts
                SET error_score=0.2
                WHERE learning_id=?
                """,
                (item["learning_id"],),
            )
        verification = self.engine.verify_learning(item["learning_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("error_score_mismatch", verification["errors"])

    def test_readback_verification_detects_status_tamper(self):
        item = self.learn()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_error_learning_receipts
                SET learning_status='tampered'
                WHERE learning_id=?
                """,
                (item["learning_id"],),
            )
        verification = self.engine.verify_learning(item["learning_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("learning_status_mismatch", verification["errors"])

    def test_readback_verification_detects_manifest_hash_tamper(self):
        item = self.learn()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_error_learning_receipts
                SET learning_manifest_sha256='tampered'
                WHERE learning_id=?
                """,
                (item["learning_id"],),
            )
        verification = self.engine.verify_learning(item["learning_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "learning_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_automatic_model_update_tamper_is_detected(self):
        item = self.learn()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_error_learning_receipts
                SET automatic_model_update=1
                WHERE learning_id=?
                """,
                (item["learning_id"],),
            )
        verification = self.engine.verify_learning(item["learning_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "automatic_model_update_forbidden",
            verification["errors"],
        )

    def test_later_capabilities_remain_separate(self):
        metadata = self.learn()["metadata"]
        self.assertFalse(
            metadata["cap_194_type_separation_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_195_simulation_firewall_implemented_here"]
        )

    def test_no_automatic_feature_registry_entry_is_required(self):
        self.assertFalse(
            self.learn()["metadata"][
                "automatic_feature_registry_entry_required"
            ]
        )


if __name__ == "__main__":
    unittest.main()
