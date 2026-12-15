"""CAP-322: preserve explicit nonactive hypothesis status at migration preflight."""
import copy
import unittest

from services.migrations.msc_learning_thor_prediction import (
    CANDIDATE_SCHEMA, HYPOTHESIS_LIFECYCLE_ERROR,
    require_active_hypothesis_candidate, materialize_learning_thor_predictions,
)


class HypothesisLifecycleTests(unittest.TestCase):
    def test_retired_and_rescoped_labels(self):
        for value in ("RETIRED", "RESCOPED", "RETIRED / RESCOPED", "SUPERSEDED", "WITHDRAWN"):
            with self.assertRaisesRegex(ValueError, HYPOTHESIS_LIFECYCLE_ERROR):
                require_active_hypothesis_candidate({"state_label": value})

    def test_explicit_flag(self):
        for key in ("retired", "rescoped", "superseded"):
            with self.assertRaisesRegex(ValueError, HYPOTHESIS_LIFECYCLE_ERROR):
                require_active_hypothesis_candidate({key: True})

    def test_generic_open_and_missing(self):
        for row in ({"status": "OPEN"}, {"code": "generic"}, {"status": "candidate_ready"}):
            require_active_hypothesis_candidate(row)

    def test_no_source_rewrite(self):
        row = {"status": "retired", "code": "old", "superseded_by": "new"}
        before = copy.deepcopy(row)
        with self.assertRaisesRegex(ValueError, HYPOTHESIS_LIFECYCLE_ERROR):
            require_active_hypothesis_candidate(row)
        self.assertEqual(row, before)

    def test_entire_batch_rejected_before_binding(self):
        candidate = {"status": "approved", "payload": {"schema": CANDIDATE_SCHEMA,
            "prediction_register": {"status": "candidate_ready", "naturalistic_only": True,
                "predictions": [{"code": "new"}, {"code": "old", "status": "retired / rescoped"}]}}}
        with self.assertRaisesRegex(ValueError, HYPOTHESIS_LIFECYCLE_ERROR):
            materialize_learning_thor_predictions(candidate, migration_store=None,
                prediction_register=None, actor="synthetic")


if __name__ == "__main__":
    unittest.main()
