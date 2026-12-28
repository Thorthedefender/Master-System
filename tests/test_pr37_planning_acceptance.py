import unittest
from services.fabric.msc_planning_acceptance import run,fixture,authorize,CASES
from services.fabric.msc_plan_revision import verify_cycle_plan_revision
from services.fabric.msc_decision_outcomes import verify_cycle_outcome

class PlanningAcceptanceTests(unittest.TestCase):
    def test_isolated_native_policy_and_sqlite_lifecycle_matrix(self):
        r=run()
        self.assertEqual([x["case"] for x in r["cases"]],list(CASES))
        self.assertTrue(r["local_synthetic_gate_passed"],r)
        self.assertFalse(r["actual_external_execution_verified"])
        self.assertFalse(r["live_runtime_acceptance_granted"])
        self.assertFalse(r["deployment_authorized"])
    def test_matrix_requires_revocation_and_database_integrity(self):
        self.assertIn('revoked_grant_denial',CASES)
        self.assertIn('database_integrity',CASES)
        self.assertEqual(len(CASES),len(set(CASES)))
    def test_fixture_uses_real_revision_and_review_grant(self):
        c=fixture("test")
        revision=verify_cycle_plan_revision(c)
        review,*_=authorize(c)
        self.assertEqual(review["revision_sha256"],revision["revision_sha256"])
        self.assertFalse(review["execution_approval"])
        self.assertFalse(verify_cycle_outcome(c)["success_verified"])

    def test_matrix_includes_new_native_and_rollback_cases(self):
        for name in ("native_world_target_snapshot","withdrawal_timeline_fence","feedback_quarantine_inventory","atomic_pause_write_failure","native_rejection_publication_fence","native_correction_chain_and_transitive_invalidation"):
            self.assertIn(name,CASES)
        self.assertEqual(len(CASES),20)
        self.assertIn("transitive_cancellation_restart",CASES)
        self.assertIn("atomic_finalizer_failure",CASES)
