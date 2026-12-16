"""CAP-320: diagnostic stage matches cannot supply probability authority."""
import unittest

from services.ingest.msc_source_tier import (
    STAGE_MATCH_PROBABILITY_ERROR, require_no_stage_match_probability,
)
from services.relational.msc_relational_prediction_register import RelationalPredictionRegister
from services.migrations.msc_learning_thor_prediction import (
    CANDIDATE_SCHEMA, materialize_learning_thor_predictions,
)


class StageMatchProbabilityTests(unittest.TestCase):
    def test_labels(self):
        for label in ("stage-pattern match percentage", "stage_match_as_reunion_probability"):
            with self.assertRaisesRegex(ValueError, STAGE_MATCH_PROBABILITY_ERROR):
                require_no_stage_match_probability(label)

    def test_nested_basis(self):
        with self.assertRaisesRegex(ValueError, STAGE_MATCH_PROBABILITY_ERROR):
            require_no_stage_match_probability(provenance={
                "metadata": {"confidence_basis": "behavioral_signature_match"},
            })

    def test_diagnostic_and_cycles(self):
        row = {"stage_pattern_match": 75, "classification": "diagnostic"}
        row["metadata"] = row
        require_no_stage_match_probability("calibrated_forecast", provenance=row)

    def test_native_register_before_store(self):
        engine = object.__new__(RelationalPredictionRegister)
        with self.assertRaisesRegex(ValueError, STAGE_MATCH_PROBABILITY_ERROR):
            engine.register(relation_id="synthetic", code="synthetic", title="synthetic",
                prediction_text="synthetic", evidence_cutoff="2026-01-01",
                hit_conditions=["hit"], miss_conditions=["miss"],
                source_ref="stage_pattern_match", confidence=0.75)

    def test_candidate_preflight_before_binding(self):
        candidate = {"status": "approved", "payload": {"schema": CANDIDATE_SCHEMA,
            "prediction_register": {"status": "candidate_ready", "naturalistic_only": True,
                "predictions": [{"code": "ordinary"}, {"probability_basis": "stage_match_percent"}]}}}
        with self.assertRaisesRegex(ValueError, STAGE_MATCH_PROBABILITY_ERROR):
            materialize_learning_thor_predictions(candidate, migration_store=None,
                prediction_register=None, actor="synthetic")

    def test_unrelated_forecast(self):
        require_no_stage_match_probability(provenance={"confidence_basis": "independent_calibration"})


if __name__ == "__main__":
    unittest.main()
