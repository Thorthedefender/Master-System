"""CAP-358: non-personal task execution declarations are not reliability scores."""
import unittest
from services.relational.msc_engineering_test_contracts import describe_task_execution_gap


class TaskExecutionGapTests(unittest.TestCase):
    def test_declared_gap(self):
        r = describe_task_execution_gap(plan_declared=True, completion_declared=False,
            matching_task_scope_declared=True)
        self.assertEqual(r["execution_status"], "DECLARED_EXECUTION_GAP")

    def test_declared_completion(self):
        r = describe_task_execution_gap(plan_declared=True, completion_declared=True,
            matching_task_scope_declared=True)
        self.assertEqual(r["execution_status"], "DECLARED_PLAN_AND_COMPLETION")
        self.assertIs(r["completion_verified"], False)

    def test_no_plan(self):
        r = describe_task_execution_gap(plan_declared=False, completion_declared=True,
            matching_task_scope_declared=True)
        self.assertEqual(r["execution_status"], "NO_PLAN_DECLARED_NO_COMPARISON")

    def test_scope_and_missing(self):
        self.assertEqual(describe_task_execution_gap(matching_task_scope_declared=False)
            ["execution_status"], "INCOMPARABLE_TASK_SCOPE")
        self.assertEqual(describe_task_execution_gap(plan_declared=True, completion_declared=False)
            ["execution_status"], "UNKNOWN_NO_DATA")

    def test_invalid(self):
        for v in (1, [], "true"):
            with self.assertRaises(ValueError):
                describe_task_execution_gap(completion_declared=v)

    def test_no_score_or_authority(self):
        for p in (None, True, False):
            for c in (None, True, False):
                for s in (None, True, False):
                    r = describe_task_execution_gap(plan_declared=p, completion_declared=c,
                        matching_task_scope_declared=s)
                    self.assertIsNone(r["reliability_score"])
                    for key in ("completion_verified", "relational_modifier_computed",
                                "personal_state_inferred", "consent_inferred", "permission_granted",
                                "independent_verification", "source_evidence", "state_mutation"):
                        self.assertIs(r[key], False)
