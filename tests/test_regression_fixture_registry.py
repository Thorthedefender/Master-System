"""CAP-239 fixture registry contract and immutable-pin tests (no runners)."""
import hashlib
import tempfile
import unittest
from pathlib import Path

from services.system.msc_local_fault_router import OWNER_ROUTES
from services.system.msc_regression_fixture_registry import (
    SCHEMA, FIXTURE_DEFINITIONS, MAX_FILE_BYTES,
    build_fixture_registry, preview_fixture_for_fault,
)


class RegressionFixtureRegistryTests(unittest.TestCase):
    def req(self, **kw):
        d = {"subsystem": "INGEST", "fault_kind": "PARSER_CONTRACT_MISMATCH",
             "reproduction": "REPRODUCED"}
        d.update(kw)
        return d

    def test_identity_and_count(self):
        r = build_fixture_registry()
        self.assertEqual(r["schema"], SCHEMA)
        self.assertEqual(r["source_capability"], "CAP-239")
        self.assertEqual(r["audit_unit"], "LT-AUDIT-MIG-239")
        self.assertEqual(r["fixture_count"], 8)

    def test_one_fixture_per_known_owner(self):
        r = build_fixture_registry()
        self.assertEqual(set(e["subsystem"] for e in r["fixtures"]),
                         set(OWNER_ROUTES))
        self.assertEqual(len(set(e["fixture_id"] for e in r["fixtures"])), 8)

    def test_trusted_paths_are_under_tests_only(self):
        for fixture_id, owner, path, sha in FIXTURE_DEFINITIONS:
            with self.subTest(fixture_id=fixture_id):
                self.assertTrue(path.startswith("tests/"))
                self.assertTrue(path.endswith(".py"))
                self.assertNotIn("..", Path(path).parts)
                self.assertEqual(len(sha), 40)
                self.assertTrue(all(c in "0123456789abcdef" for c in sha))

    def test_all_eight_definitions_match_current_repo_tree(self):
        r = build_fixture_registry()
        self.assertEqual(r["pin_match_count"], 8)
        self.assertEqual(r["pin_exception_count"], 0)
        self.assertTrue(all(e["fixture_file_pin_matched"] for e in r["fixtures"]))

    def test_subsystem_filter_is_exact(self):
        r = build_fixture_registry(subsystem="INGEST")
        self.assertEqual(r["fixture_count"], 1)
        self.assertEqual(r["fixtures"][0]["subsystem"], "INGEST")
        self.assertEqual(r["scope"], "INGEST")

    def test_subsystem_case_and_space_normalization(self):
        r = build_fixture_registry(subsystem=" ingest ")
        self.assertEqual(r["fixtures"][0]["fixture_family"], "INGEST")

    def test_unknown_subsystem_fail_closed(self):
        with self.assertRaises(ValueError):
            build_fixture_registry(subsystem="ALL_PRIVATE_DATA")

    def test_nonstring_scope_rejected(self):
        for value in (None, 42, ["INGEST"], {}):
            if value is None:
                continue
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_fixture_registry(subsystem=value)

    def test_owner_names_match_router(self):
        for fixture in build_fixture_registry()["fixtures"]:
            self.assertEqual(fixture["local_owner"],
                             OWNER_ROUTES[fixture["subsystem"]][0])

    def test_scopes_are_router_defined(self):
        for fixture in build_fixture_registry()["fixtures"]:
            self.assertEqual(
                fixture["planned_cross_regression_scope"],
                list(OWNER_ROUTES[fixture["subsystem"]][2]))

    def test_registered_catalog_is_not_execution(self):
        r = build_fixture_registry()
        self.assertFalse(r["tests_executed"])
        self.assertFalse(r["github_actions_started"])
        self.assertFalse(r["mutation_performed"])
        self.assertFalse(r["fixture_definitions_present_is_regression_pass"])

    def test_pin_match_does_not_prove_source_project_parity(self):
        r = build_fixture_registry()
        self.assertFalse(r["file_pin_is_source_project_parity"])
        self.assertFalse(r["private_c03_fixture_parity_verified"])
        self.assertTrue(all(not f["source_project_fixture_equivalence_verified"]
                            for f in r["fixtures"]))

    def test_owner_gate_and_runner_boundaries(self):
        r = build_fixture_registry()
        self.assertTrue(r["owner_approval_required"])
        self.assertEqual(r["runner_capabilities_pending"], ["CAP-240", "CAP-241"])
        self.assertTrue(all(not f["owner_approved_for_execution"]
                            for f in r["fixtures"]))

    def test_no_results_claimed(self):
        for entry in build_fixture_registry()["fixtures"]:
            self.assertFalse(entry["fixture_execution_performed"])
            self.assertFalse(entry["focused_regression_passed"])
            self.assertFalse(entry["cross_regression_passed"])
            self.assertFalse(entry["live_validation_passed"])

    def test_missing_root_reports_missing_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = build_fixture_registry(repository_root=tmp)
            self.assertEqual(r["pin_match_count"], 0)
            self.assertTrue(all(x["definition_state"] == "FILE_MISSING"
                                for x in r["fixtures"]))

    def test_changed_file_is_detected_without_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / FIXTURE_DEFINITIONS[0][2]
            path.parent.mkdir(parents=True)
            path.write_text("def test_not_same(): pass\n")
            r = build_fixture_registry(subsystem="INGEST", repository_root=tmp)
            self.assertEqual(r["fixtures"][0]["definition_state"], "PIN_MISMATCH")
            self.assertFalse(r["fixtures"][0]["fixture_file_pin_matched"])

    def test_git_blob_fingerprint_formula(self):
        root = Path(__file__).resolve().parents[1]
        _, _, path, sha = FIXTURE_DEFINITIONS[0]
        contents = (root / path).read_bytes()
        actual = hashlib.sha1(
            b"blob " + str(len(contents)).encode("ascii") + b"\\0" + contents
        ).hexdigest()
        self.assertEqual(actual, sha)

    def test_oversize_file_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / FIXTURE_DEFINITIONS[0][2]
            path.parent.mkdir(parents=True)
            path.write_bytes(b"x" * (MAX_FILE_BYTES + 1))
            r = build_fixture_registry(subsystem="INGEST", repository_root=tmp)
            self.assertEqual(r["fixtures"][0]["definition_state"], "FILE_TOO_LARGE")

    def test_preview_routed_fault_has_matching_fixture(self):
        r = preview_fixture_for_fault(self.req())
        self.assertEqual(r["fixture"]["subsystem"], "INGEST")
        self.assertEqual(r["route_status"], "ROUTED_PENDING_FIXTURE")
        self.assertFalse(r["test_executed"])

    def test_preview_safety_fault_owner_review(self):
        r = preview_fixture_for_fault(
            self.req(fault_kind="SOURCE_INTEGRITY_MISMATCH"))
        self.assertEqual(r["status"], "OWNER_SAFETY_REVIEW_REQUIRED")
        self.assertTrue(r["owner_approval_required"])

    def test_preview_unknown_routes_to_manual_triage(self):
        r = preview_fixture_for_fault(self.req(subsystem="UNKNOWN"))
        self.assertEqual(r["status"], "MANUAL_TRIAGE_REQUIRED")
        self.assertIsNone(r["fixture"])

    def test_preview_bad_input_is_rejected(self):
        with self.assertRaises(ValueError):
            preview_fixture_for_fault({"subsystem": "INGEST"})

    def test_preview_pin_drift_blocks_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = preview_fixture_for_fault(self.req(), repository_root=tmp)
            self.assertEqual(r["status"], "PIN_REVIEW_REQUIRED")
            self.assertFalse(r["test_executed"])

    def test_catalog_returns_no_source_contents(self):
        r = build_fixture_registry()
        self.assertNotIn("import unittest", str(r))
        self.assertNotIn("PRIVATE_FIXTURE_PAYLOAD", str(r))
        self.assertFalse(r["authority"]["imports_or_executes_tests"])
        self.assertFalse(r["authority"]["runs_shell_or_github_actions"])

    def test_runtime_route_is_get_only(self):
        server = Path("server_runtime.py").read_text()
        self.assertIn('if parsed.path == "/api/repair/fixture-registry":', server)
        self.assertIn("build_fixture_registry(", server)
        self.assertIn("preview_fixture_for_fault(", server)
        self.assertIn("invalid_regression_fixture_query", server)
        self.assertNotIn('if route == "/api/repair/fixture-registry":', server)


if __name__ == "__main__":
    unittest.main()
