"""CAP-241 cross-owner plan and isolated mock-dispatch acceptance tests."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.system.msc_cross_regression_runner import (
    SCHEMA, SCOPE_TO_OWNER, MAX_SUITE_COUNT, MAX_TOTAL_SECONDS,
    preview_cross_regression, execute_cross_regression,
)
from services.system.msc_focused_regression_runner import (
    STAGING_MARKER, STAGING_MARKER_CONTENT,
)
from services.system.msc_regression_fixture_registry import FIXTURE_DEFINITIONS


class CrossRegressionRunnerTests(unittest.TestCase):
    def req(self, **kw):
        data = {"subsystem": "INGEST",
                "fault_kind": "PARSER_CONTRACT_MISMATCH",
                "reproduction": "REPRODUCED"}
        data.update(kw)
        return data

    def stage(self, temp, *, changed=None):
        path = Path(temp) / "stage"
        path.mkdir()
        (path / STAGING_MARKER).write_text(STAGING_MARKER_CONTENT)
        root = Path(__file__).resolve().parents[1]
        for _, owner, relative, _ in FIXTURE_DEFINITIONS:
            target = path / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((root / relative).read_bytes())
        if changed:
            (path / next(x[2] for x in FIXTURE_DEFINITIONS if x[1] == changed)).write_text("drifted")
        return path

    def receipt(self, subsystem, *, success=True, started=True, count=3):
        return {
            "status": "LOCAL_SUITE_PASSED" if success else "LOCAL_SUITE_FAILED",
            "runner_state": "COMPLETED",
            "test_process_started": started,
            "exit_code": 0 if success else 1,
            "reported_test_count": count,
            "output_sha256": "a" * 64,
            "local_suite_passed": success,
        }

    def test_schema_and_capability(self):
        r = preview_cross_regression(self.req())
        self.assertEqual(r["schema"], SCHEMA)
        self.assertEqual(r["source_capability"], "CAP-241")
        self.assertEqual(r["audit_unit"], "LT-AUDIT-MIG-241")

    def test_all_local_scope_families_mapped(self):
        self.assertEqual(SCOPE_TO_OWNER["EVIDENCE_PROVENANCE"], "PROVENANCE")
        self.assertEqual(SCOPE_TO_OWNER["PERSISTENCE"], "RUNTIME")

    def test_ingest_plan_has_three_owner_suites(self):
        r = preview_cross_regression(self.req())
        self.assertEqual(r["mapped_owners"], ["INGEST", "PROVENANCE", "LEARNING"])
        self.assertEqual(r["suite_count"], 3)
        self.assertEqual(r["status"], "OPERATOR_EXECUTION_REQUIRED")

    def test_mapping_is_not_semantic_equivalence(self):
        r = preview_cross_regression(self.req())
        self.assertFalse(r["cross_scope_semantic_parity_verified"])
        self.assertFalse(r["cross_regression_accepted"])
        self.assertFalse(r["source_project_parity_verified"])

    def test_persistence_scope_deduplicates_runtime(self):
        r = preview_cross_regression(self.req(subsystem="RUNTIME"))
        self.assertEqual(r["mapped_owners"], ["RUNTIME", "RELATIONAL"])
        self.assertEqual(r["suite_count"], 2)

    def test_identity_scope_is_bounded(self):
        r = preview_cross_regression(self.req(subsystem="IDENTITY"))
        self.assertEqual(r["mapped_owners"], ["IDENTITY", "PROVENANCE"])
        self.assertLessEqual(r["suite_count"], MAX_SUITE_COUNT)

    def test_unknown_owner_manual_triage(self):
        r = preview_cross_regression(self.req(subsystem="UNKNOWN"))
        self.assertEqual(r["status"], "MANUAL_TRIAGE_REQUIRED")
        self.assertEqual(r["suite_count"], 0)

    def test_unknown_fault_manual_triage(self):
        r = preview_cross_regression(self.req(fault_kind="PRIVATE_DATA"))
        self.assertEqual(r["status"], "MANUAL_TRIAGE_REQUIRED")
        self.assertFalse(r["cross_regression_accepted"])

    def test_preview_does_not_execute(self):
        with patch("services.system.msc_cross_regression_runner.execute_focused_regression") as run:
            r = preview_cross_regression(self.req())
            self.assertFalse(r["all_local_suites_passed"])
            self.assertEqual(r["run_results"], [])
            run.assert_not_called()

    def test_no_tests_are_started_without_stage(self):
        with patch("services.system.msc_cross_regression_runner.execute_focused_regression") as run:
            r = execute_cross_regression(
                self.req(), workspace_root=None, operator_acknowledged=True)
            self.assertEqual(r["status"], "STAGING_WORKSPACE_REQUIRED")
            run.assert_not_called()

    def test_no_tests_without_operator_acknowledgement(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression") as run:
                r = execute_cross_regression(self.req(), workspace_root=stage)
                self.assertEqual(r["status"], "OPERATOR_ACKNOWLEDGEMENT_REQUIRED")
                run.assert_not_called()

    def test_source_integrity_fault_has_safety_gate(self):
        r = preview_cross_regression(
            self.req(fault_kind="SOURCE_INTEGRITY_MISMATCH"))
        self.assertEqual(r["status"], "SAFETY_ACKNOWLEDGEMENT_REQUIRED")

    def test_safety_ack_required_before_any_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression") as run:
                r = execute_cross_regression(
                    self.req(fault_kind="CONSENT_GATE_VIOLATION"),
                    workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(r["status"], "SAFETY_ACKNOWLEDGEMENT_REQUIRED")
                run.assert_not_called()

    def test_declared_reproduction_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression") as run:
                r = execute_cross_regression(
                    self.req(reproduction="UNCONFIRMED"),
                    workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(r["status"], "REPRODUCTION_CLAIM_REQUIRED")
                run.assert_not_called()

    def test_all_pin_preflight_before_first_suite(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp, changed="LEARNING")
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression") as run:
                r = execute_cross_regression(
                    self.req(), workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(r["status"], "FIXTURE_PIN_BLOCKED")
                run.assert_not_called()

    def test_missing_neighbor_fixture_blocks_everything(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            (stage / next(x[2] for x in FIXTURE_DEFINITIONS if x[1] == "PROVENANCE")).unlink()
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression") as run:
                r = execute_cross_regression(
                    self.req(), workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(r["status"], "FIXTURE_PIN_BLOCKED")
                run.assert_not_called()

    def test_later_suite_symlink_blocks_before_first_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            target = next(x[2] for x in FIXTURE_DEFINITIONS if x[1] == "LEARNING")
            file = stage / target
            file.unlink()
            try:
                file.symlink_to(Path(__file__).resolve().parents[1] / target)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable on this host")
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression") as run:
                result = execute_cross_regression(
                    self.req(), workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(result["status"], "FIXTURE_PATH_BLOCKED")
                run.assert_not_called()

    def test_execute_all_three_serial_suites(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            def fake(request, **kwargs):
                return self.receipt(request["subsystem"])
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression",
                       side_effect=fake) as run:
                r = execute_cross_regression(
                    self.req(), workspace_root=stage, operator_acknowledged=True)
                self.assertEqual([c.args[0]["subsystem"] for c in run.call_args_list],
                                 ["INGEST", "PROVENANCE", "LEARNING"])
                self.assertEqual(r["status"], "ALL_LOCAL_SUITES_PASSED_UNVERIFIED")
                self.assertEqual(r["completed_suite_count"], 3)
                self.assertEqual(r["executed_suite_count"], 3)
                self.assertEqual(r["reported_test_count"], 9)
                self.assertTrue(r["all_local_suites_passed"])

    def test_any_failure_stops_remaining_suites(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            def fake(request, **kwargs):
                return self.receipt(
                    request["subsystem"],
                    success=request["subsystem"] == "INGEST",
                )
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression",
                       side_effect=fake) as run:
                r = execute_cross_regression(
                    self.req(), workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(run.call_count, 2)
                self.assertEqual(r["status"], "CROSS_LOCAL_FAILURE_STOPPED")
                self.assertFalse(r["all_local_suites_passed"])
                self.assertEqual(r["completed_suite_count"], 2)

    def test_failing_first_suite_stops_immediately(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression",
                       return_value=self.receipt("INGEST", success=False)) as run:
                r = execute_cross_regression(
                    self.req(), workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(run.call_count, 1)
                self.assertFalse(r["all_local_suites_passed"])

    def test_local_pass_not_cross_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression",
                       return_value=self.receipt("IGNORED")):
                r = execute_cross_regression(
                    self.req(), workspace_root=stage, operator_acknowledged=True)
                self.assertTrue(r["all_local_suites_passed"])
                self.assertFalse(r["cross_regression_accepted"])
                self.assertFalse(r["side_effect_absence_verified"])
                self.assertFalse(r["owner_approval_verified"])
                self.assertFalse(r["migration_freeze_cleared"])

    def test_invalid_timeout_types_fail_closed(self):
        for value in (True, 0, 4, 181, 1.2):
            with self.subTest(value=value), self.assertRaises(ValueError):
                execute_cross_regression(self.req(), workspace_root=None,
                                         timeout_per_suite=value)

    def test_invalid_total_budget_fails_closed(self):
        for value in (True, 0, 4, 541, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                execute_cross_regression(self.req(), workspace_root=None,
                                         total_timeout_seconds=value)

    def test_nonboolean_gate_rejected(self):
        with self.assertRaises(ValueError):
            execute_cross_regression(self.req(), workspace_root=None,
                                     operator_acknowledged="YES")
        with self.assertRaises(ValueError):
            execute_cross_regression(self.req(), workspace_root=None,
                                     safety_acknowledged="NO")

    def test_time_budget_prevents_any_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            with patch("services.system.msc_cross_regression_runner.time.monotonic",
                       side_effect=[0.0, 100.0]):
                with patch("services.system.msc_cross_regression_runner.execute_focused_regression") as run:
                    r = execute_cross_regression(
                        self.req(), workspace_root=stage,
                        operator_acknowledged=True, total_timeout_seconds=5)
                    self.assertEqual(r["status"], "TOTAL_TIMEOUT")
                    run.assert_not_called()

    def test_results_do_not_include_private_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = self.stage(tmp)
            with patch("services.system.msc_cross_regression_runner.execute_focused_regression",
                       return_value=self.receipt("IGNORED")):
                r = execute_cross_regression(
                    self.req(), workspace_root=stage, operator_acknowledged=True)
                self.assertNotIn("stderr", str(r))
                self.assertNotIn("stdout", str(r))
                self.assertTrue(all(len(x["output_sha256"]) == 64 for x in r["run_results"]))

    def test_one_suite_only_is_not_cross_regression(self):
        with patch("services.system.msc_cross_regression_runner.OWNER_ROUTES",
                   {"INGEST": ("one", "folder", ("INGEST",))}):
            with patch("services.system.msc_cross_regression_runner.route_local_fault",
                       return_value={
                           "manual_triage_required": False, "subsystem": "INGEST",
                           "fault_kind": "PARSER_CONTRACT_MISMATCH",
                           "status": "ROUTED_PENDING_FIXTURE",
                           "cross_regression_scope": ["INGEST"],
                           "safety_review_required": False,
                           "reproduction_claim": "REPRODUCED",
                       }):
                r = preview_cross_regression(self.req())
                self.assertEqual(r["status"], "SCOPE_MAPPING_REVIEW_REQUIRED")

    def test_unmapped_scope_blocks_entire_plan(self):
        with patch("services.system.msc_cross_regression_runner.route_local_fault",
                   return_value={
                       "manual_triage_required": False, "subsystem": "INGEST",
                       "fault_kind": "PARSER_CONTRACT_MISMATCH",
                       "status": "ROUTED_PENDING_FIXTURE",
                       "cross_regression_scope": ["INGEST", "FUTURE_UNKNOWN_SCOPE"],
                       "safety_review_required": False,
                       "reproduction_claim": "REPRODUCED",
                   }):
            r = preview_cross_regression(self.req())
            self.assertEqual(r["unresolved_logical_scopes"], ["FUTURE_UNKNOWN_SCOPE"])
            self.assertEqual(r["status"], "SCOPE_MAPPING_REVIEW_REQUIRED")

    def test_api_preview_only_no_execution_route(self):
        text = Path("server_runtime.py").read_text()
        self.assertIn('if parsed.path == "/api/repair/cross-regression/preview":', text)
        self.assertNotIn('if route == "/api/repair/cross-regression/run":', text)
        self.assertIn("preview_cross_regression(", text)

    def test_no_actions_or_shell_authorized(self):
        r = preview_cross_regression(self.req())
        self.assertFalse(r["github_actions_started"])
        self.assertFalse(r["authority"]["uses_github_actions"])
        self.assertFalse(r["authority"]["runs_shell"])
        self.assertTrue(r["authority"]["cli_only"])

    def test_no_true_source_parity_claims(self):
        r = preview_cross_regression(self.req())
        self.assertFalse(r["source_project_parity_verified"])
        self.assertTrue(all(not s["source_equivalence_verified"] for s in r["suites"]))

    def test_invalid_request_fails_at_fault_router(self):
        with self.assertRaises(ValueError):
            preview_cross_regression({"subsystem": "INGEST"})

    def test_every_supported_owner_has_more_than_one_suite(self):
        for owner in ("INGEST", "RELATIONAL", "IDENTITY", "LEARNING",
                      "PROVENANCE", "RUNTIME", "MIGRATION", "CONNECTOR"):
            with self.subTest(owner=owner):
                r = preview_cross_regression(self.req(subsystem=owner))
                self.assertGreaterEqual(r["suite_count"], 2)
                self.assertLessEqual(r["suite_count"], MAX_SUITE_COUNT)


if __name__ == "__main__":
    unittest.main()
