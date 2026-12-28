"""CAP-240 runner policy fixtures: all subprocess calls are mocked."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.system.msc_focused_regression_runner import (
    SCHEMA, DEFAULT_TIMEOUT_SECONDS, MAX_TIMEOUT_SECONDS,
    STAGING_MARKER, STAGING_MARKER_CONTENT,
    preview_focused_regression, execute_focused_regression, _valid_stage,
)
from services.system.msc_regression_fixture_registry import FIXTURE_DEFINITIONS


class FocusedRegressionRunnerTests(unittest.TestCase):
    def request(self, **kw):
        data = {"subsystem": "INGEST", "fault_kind": "PARSER_CONTRACT_MISMATCH",
                "reproduction": "REPRODUCED"}
        data.update(kw)
        return data

    def stage(self, temp):
        stage = Path(temp) / "stage"
        stage.mkdir()
        (stage / STAGING_MARKER).write_text(STAGING_MARKER_CONTENT)
        path = Path(FIXTURE_DEFINITIONS[0][2])
        file = stage / path
        file.parent.mkdir(parents=True)
        file.write_bytes((Path(__file__).resolve().parents[1] / path).read_bytes())
        return stage

    def fake(self, *, code=0, output=b"Ran 2 tests in 0.01s\n\nOK\n"):
        return subprocess.CompletedProcess([], code, b"", output)

    def test_schema_capability(self):
        self.assertEqual(preview_focused_regression(self.request())["schema"], SCHEMA)
        self.assertEqual(preview_focused_regression(self.request())["source_capability"],
                         "CAP-240")

    def test_preview_never_runs(self):
        with patch("services.system.msc_focused_regression_runner.subprocess.run") as run:
            r = preview_focused_regression(self.request())
            self.assertEqual(r["status"], "OPERATOR_EXECUTION_REQUIRED")
            self.assertFalse(r["test_process_started"])
            run.assert_not_called()

    def test_preview_uses_single_registry_pin(self):
        r = preview_focused_regression(self.request())
        self.assertEqual(r["fixture_id"], "MSC-FIX-INGEST-001")
        self.assertEqual(r["scope"], "ONE_LOCAL_PINNED_FIXTURE")

    def test_unknown_subsystem_is_manual(self):
        r = preview_focused_regression(self.request(subsystem="UNKNOWN"))
        self.assertEqual(r["status"], "MANUAL_TRIAGE_REQUIRED")
        self.assertIsNone(r["fixture_id"])

    def test_unreproduced_request_is_blocked(self):
        r = preview_focused_regression(self.request(reproduction="UNCONFIRMED"))
        self.assertEqual(r["status"], "REPRODUCTION_CLAIM_REQUIRED")

    def test_safety_request_requires_acknowledgement(self):
        r = preview_focused_regression(self.request(fault_kind="CONSENT_GATE_VIOLATION"))
        self.assertEqual(r["status"], "SAFETY_ACKNOWLEDGEMENT_REQUIRED")

    def test_missing_workspace_is_not_runnable(self):
        with patch("services.system.msc_focused_regression_runner.subprocess.run") as run:
            r = execute_focused_regression(self.request(), workspace_root=None,
                                           operator_acknowledged=True)
            self.assertEqual(r["status"], "STAGING_WORKSPACE_REQUIRED")
            run.assert_not_called()

    def test_relative_workspace_rejected(self):
        self.assertIsNone(_valid_stage("relative"))

    def test_live_checkout_rejected(self):
        self.assertIsNone(_valid_stage(Path(__file__).resolve().parents[1]))

    def test_root_ancestor_rejected(self):
        self.assertIsNone(_valid_stage("/"))

    def test_marker_required(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertIsNone(_valid_stage(temp))

    def test_wrong_marker_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / STAGING_MARKER).write_text("NOT_THE_MARKER")
            self.assertIsNone(_valid_stage(temp))

    def test_operator_flag_required(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run") as run:
                r = execute_focused_regression(self.request(), workspace_root=stage)
                self.assertEqual(r["status"], "OPERATOR_ACKNOWLEDGEMENT_REQUIRED")
                run.assert_not_called()

    def test_claim_required_for_run(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            r = execute_focused_regression(
                self.request(reproduction="NOT_REPRODUCED"),
                workspace_root=stage, operator_acknowledged=True)
            self.assertEqual(r["status"], "REPRODUCTION_CLAIM_REQUIRED")

    def test_safety_flag_required_for_run(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run") as run:
                r = execute_focused_regression(
                    self.request(fault_kind="CROSS_SCOPE_EXPOSURE"),
                    workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(r["status"], "SAFETY_ACKNOWLEDGEMENT_REQUIRED")
                run.assert_not_called()

    def test_changed_fixture_pin_blocks_process(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            (stage / FIXTURE_DEFINITIONS[0][2]).write_text("changed")
            with patch("services.system.msc_focused_regression_runner.subprocess.run") as run:
                r = execute_focused_regression(
                    self.request(), workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(r["status"], "FIXTURE_PIN_BLOCKED")
                run.assert_not_called()

    def test_bad_fault_cannot_launch(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run") as run:
                r = execute_focused_regression(
                    self.request(fault_kind="ARBITRARY"),
                    workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(r["status"], "MANUAL_TRIAGE_REQUIRED")
                run.assert_not_called()

    def test_exact_test_selector_and_no_shell(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run",
                       return_value=self.fake()) as run:
                r = execute_focused_regression(
                    self.request(), workspace_root=stage, operator_acknowledged=True)
                self.assertTrue(r["local_suite_passed"])
                self.assertEqual(r["reported_test_count"], 2)
                args = run.call_args.args[0]
                self.assertEqual(args[1:4], ["-m", "unittest", "discover"])
                self.assertEqual(args[-2:], ["-p", "test_ingest_workflow_lifecycle.py"])
                self.assertFalse(run.call_args.kwargs["shell"])
                self.assertEqual(run.call_args.kwargs["cwd"], str(stage))

    def test_inherited_secrets_not_passed_to_process(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run",
                       return_value=self.fake()) as run:
                execute_focused_regression(
                    self.request(), workspace_root=stage, operator_acknowledged=True)
                env = run.call_args.kwargs["env"]
                self.assertNotIn("GITHUB_TOKEN", env)
                self.assertNotIn("PYTHONPATH", env)
                self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")

    def test_nonzero_exit_is_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run",
                       return_value=self.fake(code=1)):
                r = execute_focused_regression(
                    self.request(), workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(r["status"], "LOCAL_SUITE_FAILED")
                self.assertFalse(r["local_suite_passed"])

    def test_zero_tests_is_not_pass(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run",
                       return_value=self.fake(output=b"Ran 0 tests in 0.0s\nOK\n")):
                r = execute_focused_regression(
                    self.request(), workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(r["status"], "LOCAL_ZERO_TESTS")
                self.assertFalse(r["local_suite_passed"])

    def test_unstructured_exit_zero_not_pass(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run",
                       return_value=self.fake(output=b"OK\n")):
                r = execute_focused_regression(
                    self.request(), workspace_root=stage, operator_acknowledged=True)
                self.assertFalse(r["local_suite_passed"])

    def test_timeout_not_pass(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run",
                       side_effect=subprocess.TimeoutExpired("python", 5)):
                r = execute_focused_regression(
                    self.request(), workspace_root=stage, operator_acknowledged=True,
                    timeout_seconds=5)
                self.assertEqual(r["status"], "LOCAL_TIMEOUT")

    def test_spawn_error_redacted(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run",
                       side_effect=OSError("PRIVATE_PROCESS_ERROR")):
                r = execute_focused_regression(
                    self.request(), workspace_root=stage, operator_acknowledged=True)
                self.assertEqual(r["status"], "LOCAL_SPAWN_ERROR")
                self.assertNotIn("PRIVATE_PROCESS_ERROR", str(r))

    def test_invalid_timeout_types_rejected(self):
        with self.assertRaises(ValueError):
            execute_focused_regression(self.request(), workspace_root=None,
                                       timeout_seconds=True)
        with self.assertRaises(ValueError):
            execute_focused_regression(self.request(), workspace_root=None,
                                       timeout_seconds=MAX_TIMEOUT_SECONDS+1)

    def test_nonboolean_acknowledgement_rejected(self):
        with self.assertRaises(ValueError):
            execute_focused_regression(self.request(), workspace_root=None,
                                       operator_acknowledged="YES")

    def test_private_output_not_exposed(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run",
                       return_value=subprocess.CompletedProcess(
                           [], 1, b"SECRET_RAW_OUTPUT", b"Ran 1 test in 0.1s\nFAIL")):
                r = execute_focused_regression(
                    self.request(), workspace_root=stage, operator_acknowledged=True)
                self.assertNotIn("SECRET_RAW_OUTPUT", str(r))
                self.assertEqual(len(r["output_sha256"]), 64)

    def test_local_pass_never_validates_source_parity_or_cross_run(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = self.stage(temp)
            with patch("services.system.msc_focused_regression_runner.subprocess.run",
                       return_value=self.fake()):
                r = execute_focused_regression(
                    self.request(), workspace_root=stage, operator_acknowledged=True)
                self.assertFalse(r["source_project_parity_verified"])
                self.assertFalse(r["owner_approval_verified"])
                self.assertFalse(r["cross_regression_executed"])
                self.assertFalse(r["migration_freeze_cleared"])

    def test_server_has_only_preview_no_run_endpoint(self):
        runtime = Path("server_runtime.py").read_text()
        self.assertIn('if parsed.path == "/api/repair/focused-regression/preview":',
                      runtime)
        self.assertNotIn('if route == "/api/repair/focused-regression/run":',
                         runtime)

    def test_default_timeout_bounded(self):
        self.assertGreaterEqual(DEFAULT_TIMEOUT_SECONDS, 5)
        self.assertLessEqual(DEFAULT_TIMEOUT_SECONDS, MAX_TIMEOUT_SECONDS)


if __name__ == "__main__":
    unittest.main()
