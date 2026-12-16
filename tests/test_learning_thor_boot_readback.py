import sqlite3
import unittest

from services.migrations.msc_learning_thor_boot_readback import verify_migration_bootstrap


class StubController:
    def __init__(self):
        self.state = {"ok": True, "run": {
            "run_id": "run", "relation_id": "relation", "status": "PASS",
            "mode": "learning_thor_migration_bootstrap",
            "metadata": {"migration_plan_id": "plan"},
            "boot_receipt_id": "boot", "writeback_receipt_id": "write",
        }, "receipts": [
            {"receipt_id": "boot", "receipt_kind": "BOOT", "run_id": "run", "relation_id": "relation", "status": "PASS"},
            {"receipt_id": "write", "receipt_kind": "WRITEBACK", "run_id": "run", "relation_id": "relation", "status": "PASS"},
        ]}
        self.audit = {"ok": True, "errors": [], "run_id": "run", "relation_id": "relation",
            "checks": {"boot_receipt_match": True, "boot_receipt_readback_verified": True,
                "writeback_receipt_match": True, "health_no_verified_pending_contradiction": True,
                "persistence_readback_status": "PASS", "health_reconciliation_status": "PASS",
                "receipt_coherence_status": "PASS", "dashboard_section_count": 28,
                "expected_dashboard_section_count": 28, "feature_count": 10,
                "expected_feature_count": 10}}
        self.calls = 0

    def run_state(self, run_id):
        return self.state

    def verify_consistency(self, relation_id, *, run_id):
        self.calls += 1
        return self.audit


class BootReadbackTests(unittest.TestCase):
    def setUp(self):
        self.controller = StubController()

    def verify(self):
        return verify_migration_bootstrap(self.controller, plan_id="plan",
                                         relation_id="relation", run_id="run")

    def test_valid_readback_not_source_acceptance(self):
        result = self.verify()
        self.assertTrue(result["ok"])
        self.assertFalse(result["native_acceptance_certified"])

    def test_cross_plan_blocked_before_consistency(self):
        self.controller.state["run"]["metadata"]["migration_plan_id"] = "other"
        self.assertEqual(self.verify()["issues"], ["runtime_binding_mismatch"])
        self.assertEqual(self.controller.calls, 0)

    def test_status_label_not_enough(self):
        self.controller.state["receipts"] = []
        self.assertFalse(self.verify()["ok"])

    def test_failed_or_superseded_native_readback(self):
        self.controller.audit["ok"] = False
        self.assertEqual(self.verify()["issues"], ["native_consistency_not_verified"])

    def test_all_dashboard_and_feature_contracts(self):
        self.controller.audit["checks"]["dashboard_section_count"] = 27
        self.controller.audit["checks"]["feature_count"] = 9
        result = self.verify()
        self.assertIn("dashboard_contract_incomplete", result["issues"])
        self.assertIn("feature_contract_incomplete", result["issues"])

    def test_health_and_writeback_require_positive_verification(self):
        self.controller.audit["checks"]["health_reconciliation_status"] = "UNKNOWN"
        self.controller.audit["checks"]["writeback_receipt_match"] = False
        self.assertFalse(self.verify()["ok"])

    def test_unavailable_native_runtime(self):
        def missing(*args, **kwargs):
            raise KeyError("run")
        self.controller.run_state = missing
        self.assertEqual(self.verify()["issues"], ["native_readback_unavailable"])

    def test_sqlite_error_is_unverified(self):
        def locked(*args, **kwargs):
            raise sqlite3.OperationalError("database is locked")
        self.controller.verify_consistency = locked
        self.assertEqual(self.verify()["issues"], ["native_readback_unavailable"])

    def test_nonpass_receipt_cannot_satisfy_bootstrap(self):
        self.controller.state["receipts"][1]["status"] = "PENDING_COHERENCE"
        self.assertEqual(self.verify()["issues"], ["missing_or_mismatched_writeback_receipt"])
        self.assertEqual(self.controller.calls, 0)


if __name__ == "__main__":
    unittest.main()
