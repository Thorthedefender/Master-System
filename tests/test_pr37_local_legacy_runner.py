import unittest
from pathlib import Path
from ops.maintenance.msc_legacy_upgrade_local import check

ROOT=Path(__file__).resolve().parents[1]


class LocalLegacyRunnerTests(unittest.TestCase):
    def test_wrong_revision_denied_without_any_boot(self):
        for candidate in ("x"*40,"0"*40,"bad"):
            result=check(ROOT,ROOT,candidate)
            self.assertFalse(result["local_direct_process_gate_passed"])
            self.assertEqual(result["failed_stage"],"checkout_validation")
            self.assertEqual(result["phases"],[])
            self.assertFalse(result["actions_triggered"])
            self.assertFalse(result["deployment_authorized"])

    def test_missing_checkout_denied(self):
        result=check(ROOT/"not-a-source-checkout",ROOT,"0"*40)
        self.assertFalse(result["local_direct_process_gate_passed"])
        self.assertEqual(result["phases"],[])
