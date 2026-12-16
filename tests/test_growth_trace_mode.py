"""CAP-296 synthetic troubleshooting checks."""
import unittest
from unittest.mock import Mock

from services.relational.msc_growth_trace_mode import ERROR, project_trace_mode, STEPS
from services.relational.msc_relational_growth import RelationalGrowthEngine


class GrowthTraceModeTests(unittest.TestCase):
    def test_not_requested(self):
        self.assertEqual(project_trace_mode(requested=False)["steps"], [])
        with self.assertRaisesRegex(ValueError, ERROR):
            project_trace_mode(requested=False, steps=[{"step": "trace", "status": "complete"}])

    def test_missing_steps_remain_unknown(self):
        result = project_trace_mode(requested=True)
        self.assertEqual(result["status"], "UNKNOWN_NO_DATA")
        self.assertEqual([r["step"] for r in result["steps"]], list(STEPS))
        self.assertTrue(all(r["status"] == "unknown" for r in result["steps"]))

    def test_declared_progress_only(self):
        result = project_trace_mode(requested=True, steps=[{"step": "trace", "status": "complete"}])
        rows = {r["step"]: r["status"] for r in result["steps"]}
        self.assertEqual(rows["trace"], "complete")
        self.assertEqual(rows["instrument"], "unknown")
        self.assertEqual(rows["repair"], "unknown")
        self.assertFalse(result["completion_independently_verified"])

    def test_conflicting_statuses_preserved(self):
        result = project_trace_mode(requested=True, steps=[
            {"step": "trace", "status": "complete"},
            {"step": "trace", "status": "blocked"},
            {"step": "trace", "status": "blocked"},
        ])
        row = next(r for r in result["steps"] if r["step"] == "trace")
        self.assertEqual(row["status"], "conflicting")
        self.assertEqual(row["declared_statuses"], ["blocked", "complete"])

    def test_invalid_fields_and_limits(self):
        for steps in ([{"step": "trace", "status": "complete", "person": "fixture"}],
                      [{"step": "other", "status": "complete"}],
                      [{"step": "trace", "status": []}],
                      [{"step": "trace", "status": "complete"}] * 65):
            with self.assertRaisesRegex(ValueError, ERROR):
                project_trace_mode(requested=True, steps=steps)

    def test_native_entry_no_store_access_or_authority(self):
        engine = object.__new__(RelationalGrowthEngine)
        engine.store = Mock()
        result = engine.trace_mode(requested=True)
        self.assertFalse(result["persisted"])
        self.assertFalse(result["evidence_authority"])
        self.assertFalse(result["relationship_state_authority"])
        self.assertEqual(engine.store.mock_calls, [])


if __name__ == "__main__":
    unittest.main()
