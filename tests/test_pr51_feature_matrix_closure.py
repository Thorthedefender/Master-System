"""PR37-025: synthetic declaration checks and static native wiring only."""
import ast
from pathlib import Path
import unittest

from services.system.msc_master_feature_matrix import Feature, FeatureMatrix, MATRIX
from services.system.msc_master_config import ConfigError, parse_master_config

ROOT = Path(__file__).resolve().parents[1]


class FeatureMatrixClosureTests(unittest.TestCase):
    def test_invalid_declarations_reject_duplicates_unknowns_and_contradictions(self):
        cases = (
            ((Feature("a"), Feature("a")), "duplicate"),
            ((Feature("a", ("missing",)),), "reference"),
            ((Feature("a", excludes=("missing",)),), "reference"),
            ((Feature("a", excludes=("a",)),), "reference"),
            ((Feature("a", ("b",), ("b",)), Feature("b")), "contradictory"),
            ((Feature("a", ("a",)),), "circular"),
            ((Feature("a", ("b",)), Feature("b", ("c",)), Feature("c", ("a",))), "circular"),
        )
        for features, reason in cases:
            with self.subTest(features=features):
                with self.assertRaisesRegex(ValueError, reason):
                    FeatureMatrix(features)

    def test_unknown_enabled_feature_rejected_and_declaration_map_immutable(self):
        with self.assertRaisesRegex(ValueError, "unknown_feature"):
            MATRIX.conflicts({"not_declared"})
        with self.assertRaises(TypeError):
            MATRIX.graph["not_declared"] = Feature("not_declared")

    def test_generic_missing_and_mutually_exclusive_requirements(self):
        matrix = FeatureMatrix((Feature("a", ("b",), ("c",)), Feature("b"), Feature("c")))
        self.assertEqual(matrix.conflicts({"a", "c"}), [
            {"feature": "a", "missing": ["b"], "conflicts": ["c"]}])
        self.assertEqual(matrix.conflicts({"a", "b"}), [])

    def test_invalid_prerequisite_propagates_only_in_diagnostic_report(self):
        matrix = FeatureMatrix((Feature("outer", ("inner",)), Feature("inner", ("base",)), Feature("base")))
        report = matrix.report({"outer", "inner"}, {"local_mutation_boot_gate_open": True}, {})
        rows = {r["feature"]: r for r in report["features"]}
        self.assertEqual(rows["inner"]["readiness"], "incompatible")
        self.assertEqual(rows["outer"]["readiness"], "incompatible")
        self.assertEqual(rows["base"]["readiness"], "disabled")
        self.assertFalse(report["grants_authority"])

    def test_healthy_fixture_cannot_certify_permission_or_host_acceptance(self):
        matrix = FeatureMatrix((Feature("a", peers=("fixture",)),))
        for boot, peer, expected in (
            (False, None, "local_boot_unverified"),
            (True, None, "dependency_unverified"),
            (True, {"id":"fixture", "kind":"placeholder", "reachability":"reachable","health":"healthy"}, "dependency_unverified"),
            (True, {"id":"fixture", "kind":"native_service","reachability":"reachable","health":"unknown"}, "dependency_unverified"),
            (True, {"id":"fixture", "kind":"native_service","reachability":"reachable","health":"healthy"}, "declared_dependencies_observed"),
        ):
            report = matrix.report({"a"}, {"local_mutation_boot_gate_open":boot},
                                   {"components":[peer] if peer else []})
            self.assertEqual(report["features"][0]["readiness"], expected)
            self.assertFalse(report["features"][0]["permission_verified"])
            self.assertFalse(report["host_acceptance_verified"])
            self.assertFalse(report["complete_project_matrix"])
            self.assertFalse(report["grants_authority"])

    def test_unsafe_flag_combinations_denied_by_existing_parser(self):
        for flags in (
            {"MSC_REMOTE_PUBLIC":"true","MSC_REMOTE_ACCESS_MODE":"disabled"},
            {"MSC_REMOTE_PUBLIC":"true","MSC_REMOTE_ACCESS_MODE":"tailscale"},
            {"MSC_REMOTE_PUBLIC":"true"},
            {"MSC_REQUIRE_PERSON_AUTH":"true"},
            {"MSC_REQUIRE_CONNECTOR_ADMIN_ROLE":"true"},
        ):
            with self.subTest(flags=flags), self.assertRaises(ConfigError):
                parse_master_config("server_runtime", ROOT, flags)

    def test_native_parser_and_get_diagnostic_wiring_as_source_only(self):
        source = ast.parse((ROOT / "services/system/msc_master_config.py").read_text())
        self.assertTrue(any(isinstance(n, ast.Call) and ast.unparse(n.func) == "MATRIX.conflicts"
                            for n in ast.walk(source)))
        base = ast.parse((ROOT / "server.py").read_text())
        route = next(n for n in ast.walk(base) if isinstance(n, ast.If) and ast.unparse(n.test) == "u.path == FEATURE_PATH")
        self.assertTrue(any(isinstance(n, ast.Call) and ast.unparse(n.func) == "MATRIX.report"
                            for n in ast.walk(route)))
        for name in ("server_integrated.py", "server_attention_integrated.py", "server_runtime.py"):
            tree = ast.parse((ROOT / name).read_text())
            self.assertTrue(any(isinstance(n, ast.Return) and n.value is not None
                                and ast.unparse(n.value) == "super().do_GET()"
                                for n in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main()
