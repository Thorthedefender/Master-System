import unittest
from pathlib import Path
from services.system.msc_master_feature_matrix import Feature, FeatureMatrix, MATRIX, enabled_features
from services.system.msc_master_config import parse_master_config, ConfigError


class FeatureMatrixTests(unittest.TestCase):
    def test_invalid_graph_and_mutually_exclusive_features(self):
        with self.assertRaisesRegex(ValueError, "circular"):
            FeatureMatrix((Feature("a", ("b",)), Feature("b", ("a",))))
        self.assertTrue(MATRIX.conflicts({"direct_remote","overlay_remote"}))

    def test_public_remote_requires_connector_and_both_guards(self):
        for mode in ("disabled","tailscale","direct-https"):
            with self.assertRaises(ConfigError):
                parse_master_config("server_runtime",Path("."),{
                    "MSC_REMOTE_PUBLIC":"true","MSC_REMOTE_ACCESS_MODE":mode})
        config = parse_master_config("server_runtime",Path("."),{
            "MSC_REMOTE_PUBLIC":"true","MSC_REMOTE_ACCESS_MODE":"direct-https",
            "MSC_CONNECTOR_INTERNAL_URL":"http://fixture:8443",
            "MSC_CONNECTOR_INTERNAL_TOKEN":"fixture",
            "MSC_REQUIRE_PERSON_AUTH":"true","MSC_REQUIRE_CONNECTOR_ADMIN_ROLE":"true"})
        report = MATRIX.report(enabled_features(config.values),
                               {"local_mutation_boot_gate_open":True},{"components":[]})
        public = next(r for r in report["features"] if r["feature"]=="public_remote")
        self.assertEqual(public["readiness"],"dependency_unverified")
        self.assertFalse(report["grants_authority"])
        self.assertFalse(public["permission_verified"])
