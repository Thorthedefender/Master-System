"""CAP-321: exclude declared private hypothesis-register v2 forecast authority."""
import unittest
from services.ingest.msc_source_tier import (
    PERSONAL_HYPOTHESIS_REGISTER_V2_ERROR, require_no_personal_hypothesis_register_v2,
)
from services.relational.msc_relational_prediction_register import RelationalPredictionRegister
from services.migrations.msc_learning_thor_prediction import (
    CANDIDATE_SCHEMA, materialize_learning_thor_predictions,
)

SOURCE = "Learning_Thor_Hypothesis_Register_2026-09-29_v2.md"


class PersonalHypothesisRegisterV2Tests(unittest.TestCase):
    def test_exact_source_and_path(self):
        for label in (SOURCE, "Predictions/" + SOURCE, "Predictions/" + SOURCE + "#section",
                      "personal_hypothesis_register_v2"):
            with self.assertRaisesRegex(ValueError, PERSONAL_HYPOTHESIS_REGISTER_V2_ERROR):
                require_no_personal_hypothesis_register_v2(label)

    def test_nested_provenance(self):
        with self.assertRaisesRegex(ValueError, PERSONAL_HYPOTHESIS_REGISTER_V2_ERROR):
            require_no_personal_hypothesis_register_v2(provenance={"metadata": {"source_path": SOURCE}})

    def test_native_register_before_store(self):
        engine = object.__new__(RelationalPredictionRegister)
        with self.assertRaisesRegex(ValueError, PERSONAL_HYPOTHESIS_REGISTER_V2_ERROR):
            engine.register(relation_id="synthetic", code="synthetic", title="synthetic",
                prediction_text="synthetic", evidence_cutoff="2026-01-01",
                hit_conditions=["hit"], miss_conditions=["miss"], source_ref=SOURCE)

    def candidate(self):
        return {"status": "approved", "payload": {"schema": CANDIDATE_SCHEMA,
            "prediction_register": {"status": "candidate_ready", "naturalistic_only": True,
                "predictions": [{"code": "synthetic"}]}}}

    def test_candidate_source_before_binding(self):
        candidate = self.candidate()
        candidate["relative_path"] = "Predictions/" + SOURCE
        with self.assertRaisesRegex(ValueError, PERSONAL_HYPOTHESIS_REGISTER_V2_ERROR):
            materialize_learning_thor_predictions(candidate, migration_store=None,
                prediction_register=None, actor="synthetic")

    def test_mixed_entries_preflight_before_binding(self):
        candidate = self.candidate()
        candidate["payload"]["prediction_register"]["predictions"].append({"source_ref": SOURCE})
        with self.assertRaisesRegex(ValueError, PERSONAL_HYPOTHESIS_REGISTER_V2_ERROR):
            materialize_learning_thor_predictions(candidate, migration_store=None,
                prediction_register=None, actor="synthetic")

    def test_generic_register_and_cycles(self):
        row = {"relative_path": "Predictions/generic_hypothesis_register_v2.md"}
        row["metadata"] = row
        require_no_personal_hypothesis_register_v2("generic_hypothesis_register_v2", provenance=row)


if __name__ == "__main__":
    unittest.main()
