import tempfile
import unittest
from pathlib import Path

from services.relational.msc_forecast_outcome_scoring import (
    ERROR,
    OUTPUT_SOURCE_TIER,
    SCHEMA,
    ForecastOutcomeScoringEngine,
)
from services.relational.msc_prediction_register import PredictionRegisterEngine
from services.relational.msc_relational_calibration_store import (
    RelationalCalibrationStore,
)


class ForecastOutcomeScoringEngineTests(unittest.TestCase):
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
        self.predictions = PredictionRegisterEngine(self.store)
        self.engine = ForecastOutcomeScoringEngine(self.store)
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
        self.event = self._event()

    def tearDown(self):
        self.temp.cleanup()

    def _event(self, **overrides):
        values = {
            "relation_id": self.relation_id,
            "source_kind": "chat_message",
            "source_ref": "C11/outcome",
            "source_revision_id": "rev-1",
            "evidence_unit_id": "outcome-1",
            "event_time": "2026-09-18T09:00:00-05:00",
            "available_to_engine_at": "2026-09-18T09:01:00-05:00",
            "source_tier": "tier1",
            "modality": "text",
            "summary": "Naturalistic re-initiation observed.",
            "metadata": {},
        }
        values.update(overrides)
        return self.store.record_event(**values)

    def score(self, **overrides):
        values = {
            "prediction_entry_id": self.prediction["entry_id"],
            "evidence_event_ids": [self.event["event_id"]],
            "resolution_class": "HIT",
            "outcome_summary": "The preregistered hit condition occurred.",
            "hit_criteria": {"naturalistic_reinitiation": True},
            "miss_criteria": {"window_closed_without_event": False},
            "error_score": 0.0,
            "notes": "Representative C11 parity fixture.",
            "actor": "owner-admin",
        }
        values.update(overrides)
        return self.engine.score(**values)

    def test_valid_outcome_score_is_persisted(self):
        item = self.score()
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["resolution_class"], "HIT")
        self.assertTrue(item["outcome_scored"])
        self.assertEqual(item["output_source_tier"], OUTPUT_SOURCE_TIER)
        self.assertTrue(item["verification"]["ok"])

    def test_source_capability_metadata_is_cap_192(self):
        metadata = self.score()["metadata"]
        self.assertEqual(metadata["source_capability"], "CAP-192")
        self.assertEqual(metadata["audit_unit"], "LT-AUDIT-MIG-192")
        self.assertEqual(
            metadata["input_contract"],
            "FROZEN_CLAIM_PLUS_NATURALISTIC_OUTCOME",
        )

    def test_frozen_prediction_snapshot_is_preserved(self):
        item = self.score()
        prediction = item["source_manifest"]["prediction"]
        self.assertEqual(prediction["entry_id"], self.prediction["entry_id"])
        self.assertEqual(prediction["code"], "P1")
        self.assertEqual(
            prediction["claim"],
            "A naturalistic re-initiation may occur.",
        )
        self.assertEqual(
            prediction["evidence_cutoff"],
            "2026-09-17T08:00:00-05:00",
        )

    def test_prediction_definition_is_not_mutated(self):
        before = self.predictions.latest_entry(self.relation_id, code="P1")
        self.score()
        after = self.predictions.latest_entry(self.relation_id, code="P1")
        self.assertEqual(before["entry_fingerprint"], after["entry_fingerprint"])
        self.assertEqual(before["source_manifest"], after["source_manifest"])
        self.assertEqual(after["state"], "OPEN")
        self.assertEqual(after["resolution_class"], "UNSCORED")

    def test_score_output_is_not_source_evidence_or_authority(self):
        authority = self.score()["authority"]
        self.assertFalse(authority["scoring_output_is_source_evidence"])
        self.assertFalse(authority["scoring_output_moves_formal_state"])
        self.assertFalse(authority["scoring_output_mutates_source_state"])
        self.assertFalse(authority["scoring_output_mutates_live_state"])
        self.assertFalse(
            authority["scoring_output_mutates_counterpart_state"]
        )
        self.assertFalse(
            authority["scoring_output_mutates_relationship_state"]
        )
        self.assertFalse(
            authority["scoring_output_mutates_relationship_wall"]
        )
        self.assertFalse(authority["scoring_output_mutates_gates"])
        self.assertFalse(authority["scoring_output_mutates_consent"])
        self.assertFalse(authority["scoring_output_mutates_calibration"])
        self.assertFalse(authority["scoring_output_executes_behavior"])

    def test_manufactured_prediction_test_behavior_is_rejected(self):
        manufactured = self._event(
            source_ref="C11/manufactured",
            source_revision_id="rev-manufactured",
            evidence_unit_id="outcome-manufactured",
            metadata={"manufactured_for_prediction_test": True},
        )
        with self.assertRaisesRegex(ValueError, "manufactured behavior"):
            self.score(evidence_event_ids=[manufactured["event_id"]])

    def test_unknown_evidence_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.score(evidence_event_ids=["missing-event"])

    def test_outcome_evidence_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.score(evidence_event_ids=[])

    def test_non_runtime_evidence_is_rejected(self):
        event = self._event(
            source_ref="C11/non-runtime",
            source_revision_id="rev-non-runtime",
            evidence_unit_id="outcome-non-runtime",
            runtime_eligible=False,
        )
        with self.assertRaisesRegex(ValueError, "non-runtime evidence"):
            self.score(evidence_event_ids=[event["event_id"]])

    def test_tier3_model_output_cannot_score_naturalistic_outcome(self):
        event = self._event(
            source_ref="C11/tier3",
            source_revision_id="rev-tier3",
            evidence_unit_id="outcome-tier3",
            source_tier="tier3",
        )
        with self.assertRaisesRegex(ValueError, "Tier-3 evidence"):
            self.score(evidence_event_ids=[event["event_id"]])

    def test_pre_cutoff_evidence_cannot_be_reused_as_outcome(self):
        event = self._event(
            source_ref="C11/pre-cutoff",
            source_revision_id="rev-pre-cutoff",
            evidence_unit_id="outcome-pre-cutoff",
            event_time="2026-09-17T07:00:00-05:00",
            available_to_engine_at="2026-09-17T07:01:00-05:00",
        )
        with self.assertRaisesRegex(ValueError, "after the frozen"):
            self.score(evidence_event_ids=[event["event_id"]])

    def test_other_relation_evidence_is_rejected(self):
        other = self.store.create_relation(
            person_a_id="person-a",
            person_b_id="person-b",
            label="Other",
        )
        event = self.store.record_event(
            relation_id=other["relation_id"],
            source_kind="chat_message",
            source_ref="other",
            source_revision_id="rev-1",
            evidence_unit_id="other-outcome",
            event_time="2026-09-18T09:00:00-05:00",
            available_to_engine_at="2026-09-18T09:01:00-05:00",
            source_tier="tier1",
            modality="text",
            summary="Other relation event.",
        )
        with self.assertRaisesRegex(ValueError, ERROR):
            self.score(evidence_event_ids=[event["event_id"]])

    def test_resolution_classes_are_explicit(self):
        for resolution in ("UNRESOLVED", "PARTIAL", "HIT", "MISS"):
            event = self._event(
                source_ref=f"C11/{resolution}",
                source_revision_id=f"rev-{resolution}",
                evidence_unit_id=f"outcome-{resolution}",
            )
            item = self.score(
                evidence_event_ids=[event["event_id"]],
                resolution_class=resolution,
                outcome_summary=f"{resolution} outcome.",
                error_score=None,
            )
            self.assertEqual(item["resolution_class"], resolution)

    def test_invalid_resolution_class_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.score(resolution_class="maybe")

    def test_outcome_summary_is_required(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.score(outcome_summary="")

    def test_error_score_is_optional_and_not_invented(self):
        item = self.score(error_score=None)
        self.assertIsNone(item["error_score"])
        self.assertIsNone(
            item["source_manifest"]["outcome"]["error_score"]
        )
        self.assertFalse(
            item["metadata"]["numeric_error_score_invented_when_absent"]
        )

    def test_explicit_error_score_is_preserved(self):
        item = self.score(error_score=0.25)
        self.assertEqual(item["error_score"], 0.25)

    def test_invalid_error_score_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.score(error_score=1.1)

    def test_boolean_error_score_is_rejected(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.score(error_score=True)

    def test_criteria_must_be_objects(self):
        with self.assertRaisesRegex(ValueError, ERROR):
            self.score(hit_criteria=["not-an-object"])

    def test_equivalent_score_deduplicates(self):
        first = self.score()
        second = self.score()
        self.assertEqual(first["score_id"], second["score_id"])
        self.assertTrue(second["deduplicated"])

    def test_new_outcome_receipt_is_append_only(self):
        first = self.score(resolution_class="PARTIAL", error_score=None)
        second_event = self._event(
            source_ref="C11/outcome-final",
            source_revision_id="rev-final",
            evidence_unit_id="outcome-final",
            event_time="2026-09-19T09:00:00-05:00",
            available_to_engine_at="2026-09-19T09:01:00-05:00",
        )
        second = self.score(
            evidence_event_ids=[second_event["event_id"]],
            resolution_class="HIT",
            outcome_summary="Final naturalistic outcome.",
            error_score=0.0,
        )
        self.assertNotEqual(first["score_id"], second["score_id"])
        items = self.engine.list_scores(
            self.relation_id,
            prediction_entry_id=self.prediction["entry_id"],
        )
        self.assertEqual(len(items), 2)

    def test_latest_score_filters_by_prediction(self):
        self.score()
        latest = self.engine.latest_score(
            self.relation_id,
            prediction_entry_id=self.prediction["entry_id"],
        )
        self.assertEqual(
            latest["prediction_entry_id"],
            self.prediction["entry_id"],
        )

    def test_prediction_tamper_blocks_scoring(self):
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE prediction_register_entries
                SET claim_text='tampered'
                WHERE entry_id=?
                """,
                (self.prediction["entry_id"],),
            )
        with self.assertRaisesRegex(RuntimeError, "readback verification"):
            self.score()

    def test_score_readback_verification_detects_summary_tamper(self):
        item = self.score()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_outcome_scores
                SET outcome_summary='tampered'
                WHERE score_id=?
                """,
                (item["score_id"],),
            )
        verification = self.engine.verify_score(item["score_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("outcome_summary_mismatch", verification["errors"])

    def test_score_readback_verification_detects_error_score_tamper(self):
        item = self.score(error_score=0.25)
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_outcome_scores
                SET error_score=0.75
                WHERE score_id=?
                """,
                (item["score_id"],),
            )
        verification = self.engine.verify_score(item["score_id"])
        self.assertFalse(verification["ok"])
        self.assertIn("error_score_mismatch", verification["errors"])

    def test_score_readback_verification_detects_manifest_tamper(self):
        item = self.score()
        with self.store.connect() as con:
            con.execute(
                """
                UPDATE forecast_outcome_scores
                SET source_manifest_sha256='tampered'
                WHERE score_id=?
                """,
                (item["score_id"],),
            )
        verification = self.engine.verify_score(item["score_id"])
        self.assertFalse(verification["ok"])
        self.assertIn(
            "source_manifest_sha256_mismatch",
            verification["errors"],
        )

    def test_later_capabilities_remain_separate(self):
        metadata = self.score()["metadata"]
        self.assertFalse(
            metadata["cap_193_forecast_error_learning_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_194_type_separation_implemented_here"]
        )
        self.assertFalse(
            metadata["cap_195_simulation_firewall_implemented_here"]
        )

    def test_no_automatic_feature_registry_entry_is_required(self):
        self.assertFalse(
            self.score()["metadata"][
                "automatic_feature_registry_entry_required"
            ]
        )


if __name__ == "__main__":
    unittest.main()
