"""CAP-005 mocked boundaries; never performs native Monte Carlo."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.system.msc_contextual_simulator_rerun import (
    COMMAND, ContextualRerunBindings, execute_contextual_rerun,
)


class DB:
    def __init__(self, filename):
        self.filename = filename

    def connect(self):
        return sqlite3.connect(self.filename)


class Million:
    def __init__(self):
        self.prior = dict(relation_id="rel", receipt_id="m1", cap201_run_id="mc1",
                          simulation_count=1000000, production_mode=True, test_mode=False)
        self.valid = True
        self.latest_calls = 0

    def latest_receipt(self, relation_id):
        self.latest_calls += 1
        return self.prior

    def list_receipts(self, relation_id, limit=500):
        return [self.prior] if self.prior is not None else []

    def verify_receipt(self, receipt_id):
        return {"ok": self.valid}


class Zero:
    def __init__(self):
        self.prior = dict(relation_id="rel", receipt_id="z1", cap201_run_id="mc1",
                          zero_mutation_verified=True,
                          zero_mutation_status="VERIFIED_ZERO_MUTATION")
        self.valid = True

    def latest_receipt(self, relation_id, cap201_run_id=None):
        return self.prior

    def list_receipts(self, relation_id, cap201_run_id=None, limit=500):
        return [self.prior] if self.prior is not None else []

    def verify_receipt(self, receipt_id):
        return {"ok": self.valid}


class RerunTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.pins = ContextualRerunBindings(DB(str(Path(temp.name) / "test.sqlite")))
        self.million, self.zero = Million(), Zero()
        patcher = patch("services.system.msc_contextual_simulator_rerun.execute_naughty_test_command",
                        return_value={"ok": True, "status": "NATIVE_SIMULATION_VERIFIED"})
        self.command = patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, **overrides):
        kwargs = dict(command=COMMAND, relation_id="rel", request_id="abc",
                      confirmed=True, binding_store=self.pins,
                      dependency_resolver=object(), million_runner=self.million,
                      zero_mutation_engine=self.zero)
        kwargs.update(overrides)
        return execute_contextual_rerun(**kwargs)

    def test_verified_prior_runs_with_fresh_current_command(self):
        result = self.call()
        self.assertTrue(result["ok"])
        self.assertEqual(result["source_capability"], "CAP-005")
        self.assertEqual(result["previous_million_run_receipt_id"], "m1")
        self.assertEqual(result["rerun_mode"], "CUMULATIVE_CURRENT_CANONICAL")
        self.assertFalse(result["output_is_evidence"])
        params = self.command.call_args.kwargs
        self.assertEqual(params["command"], "Run Naughty Test")
        self.assertEqual(params["request_id"], "cap005-abc")
        self.assertNotIn("seed", params)
        self.assertNotIn("profile_id", params)

    def test_missing_prior_context_does_not_run(self):
        self.million.prior = None
        self.assertEqual(self.call()["status"], "CONTEXT_REQUIRED")
        self.command.assert_not_called()

    def test_missing_zero_proof_does_not_run(self):
        self.zero.prior = None
        self.assertEqual(self.call()["status"], "CONTEXT_UNVERIFIED")
        self.command.assert_not_called()

    def test_failed_prior_verifications_block(self):
        self.million.valid = False
        self.assertEqual(self.call()["status"], "CONTEXT_UNVERIFIED")
        self.command.assert_not_called()

    def test_incorrect_zero_proof_blocks(self):
        self.zero.prior["cap201_run_id"] = "other"
        self.assertEqual(self.call()["status"], "CONTEXT_UNVERIFIED")

    def test_cross_relation_context_blocks(self):
        self.million.prior["relation_id"] = "other"
        self.assertEqual(self.call()["status"], "CONTEXT_UNVERIFIED")

    def test_test_mode_and_wrong_draw_count_block(self):
        self.million.prior["simulation_count"] = 100
        self.assertEqual(self.call()["status"], "CONTEXT_UNVERIFIED")
        self.million.prior["simulation_count"] = 1000000
        self.million.prior["test_mode"] = True
        self.assertEqual(self.call()["status"], "CONTEXT_UNVERIFIED")

    def test_retry_cannot_rebind_different_source(self):
        self.call()
        self.million.prior = {**self.million.prior, "receipt_id": "new"}
        self.assertEqual(self.call()["status"], "CONTEXT_UNVERIFIED")
        self.assertEqual(self.pins.get("rel", "abc")["source_receipt_id"], "m1")
        self.assertEqual(self.million.latest_calls, 1)
        self.command.assert_called_once()

    def test_invalid_command_and_confirmation_refused(self):
        with self.assertRaises(ValueError):
            self.call(command="Run Naughty Test")
        for ack in (False, 1, "true", None):
            with self.assertRaises(PermissionError):
                self.call(confirmed=ack)
        self.command.assert_not_called()

    def test_invalid_scope_refused(self):
        for name in ("relation_id", "request_id"):
            for value in ("", "has space", "x" * 121, None):
                with self.assertRaises(ValueError):
                    self.call(**{name: value})
        self.command.assert_not_called()

    def test_native_block_stays_block(self):
        self.command.return_value = {"ok": False, "status": "BLOCKED_DEPENDENCIES",
                                     "simulation_started": False}
        self.assertEqual(self.call()["status"], "BLOCKED_DEPENDENCIES")

    def test_http_guard_and_exact_fields(self):
        body = Path("server_runtime.py").read_text(encoding="utf-8")
        start = body.index("    def _relational_post(")
        end = body.index("    def ", start + 8)
        section = body[start:end]
        self.assertIn("if not self._relational_mutation_allowed():", section)
        self.assertIn('if route == "/api/relational/simulator/naughty-test/rerun":', section)
        self.assertIn('{"command", "relation_id", "request_id", "confirm_execute"}', section)


if __name__ == "__main__":
    unittest.main()
