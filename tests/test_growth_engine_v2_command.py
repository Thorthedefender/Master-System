"""Isolated CAP-001 dispatcher tests; mock the native runtime, no real run."""
import unittest
from datetime import datetime, timezone
from pathlib import Path
from services.system.msc_growth_engine_v2_command import (
    COMMAND, MODE, SCHEMA, execute_growth_engine_v2_command,
)


class NativeStub:
    def __init__(self, *, ok=True, status="PASS", verified=True, receipts=True):
        self.calls = []
        self.ok, self.status, self.verified, self.receipts = ok, status, verified, receipts

    def cold_start(self, relation_id, *, local_date, mode, metadata):
        self.calls.append((relation_id, local_date, mode, metadata))
        return {
            "ok": self.ok,
            "run": {
                "run_id": "rel-run-fixture", "relation_id": relation_id,
                "local_date": local_date, "status": self.status,
                "boot_receipt_id": "boot-1" if self.receipts else None,
                "writeback_receipt_id": "writeback-1" if self.receipts else None,
            },
            "verification": {"ok": self.verified},
        }


class GrowthEngineV2CommandTests(unittest.TestCase):
    def dispatch(self, native=None, **overrides):
        args = {
            "command": COMMAND, "relation_id": "rel-fixture",
            "runtime": native or NativeStub(), "operator_acknowledged": True,
            "now": datetime(2026, 10, 19, 1, 30, tzinfo=timezone.utc),
        }
        args.update(overrides)
        return execute_growth_engine_v2_command(**args)

    def test_native_dispatch_is_real_and_chicago_date_is_authoritative(self):
        native = NativeStub()
        value = self.dispatch(native)
        self.assertEqual(value["schema"], SCHEMA)
        self.assertTrue(value["ok"])
        self.assertEqual(value["status"], "PASS")
        self.assertEqual(value["local_date"], "2026-10-18")
        self.assertEqual(value["run_id"], "rel-run-fixture")
        self.assertEqual(native.calls[0][:3], ("rel-fixture", "2026-10-18", MODE))
        self.assertEqual(native.calls[0][3]["command"], COMMAND)
        self.assertFalse(value["owner_acceptance_verified"])
        self.assertFalse(value["source_project_semantic_parity_verified"])

    def test_unacknowledged_command_never_executes(self):
        native = NativeStub()
        for ack in (False, None, 1, "true"):
            with self.subTest(ack=ack), self.assertRaises(PermissionError):
                self.dispatch(native, operator_acknowledged=ack)
        self.assertEqual(native.calls, [])

    def test_only_exact_command_and_not_future_aliases(self):
        native = NativeStub()
        for phrase in ("Morning start", "EOD close", "Run Naughty Test",
                       "Run Growth Engine V2", "run growth engine v2.", "", None, 3):
            with self.subTest(phrase=phrase), self.assertRaises(ValueError):
                self.dispatch(native, command=phrase)
        self.assertEqual(native.calls, [])

    def test_relation_binding_is_explicit_and_bounded(self):
        native = NativeStub()
        for ident in ("", " rel-fixture", "rel fixture", "x" * 129, None, 4):
            with self.subTest(ident=ident), self.assertRaises(ValueError):
                self.dispatch(native, relation_id=ident)
        self.assertEqual(native.calls, [])

    def test_naive_clock_fails_before_invocation(self):
        native = NativeStub()
        with self.assertRaises(ValueError):
            self.dispatch(native, now=datetime(2026, 10, 18))
        self.assertEqual(native.calls, [])

    def test_native_failure_or_missing_receipt_cannot_certify_pass(self):
        for cfg in ({"ok": False}, {"status": "FAIL"},
                    {"verified": False}, {"receipts": False}):
            with self.subTest(cfg=cfg):
                result = self.dispatch(NativeStub(**cfg))
                self.assertFalse(result["ok"])
                self.assertEqual(result["status"], "NATIVE_RESULT_UNVERIFIED")

    def test_bad_native_receipt_fails_closed(self):
        class Bad:
            def cold_start(self, *args, **kwargs):
                return {"ok": True}
        with self.assertRaises(RuntimeError):
            self.dispatch(Bad())

    def test_boot_gate_error_is_not_silenced(self):
        class Block:
            def cold_start(self, *args, **kwargs):
                raise RuntimeError("boot gate failed")
        with self.assertRaisesRegex(RuntimeError, "boot gate failed"):
            self.dispatch(Block())

    def test_http_path_is_inside_relational_mutation_gate(self):
        text = Path("server_runtime.py").read_text(encoding="utf-8")
        start = text.index("    def _relational_post(")
        end = text.index("    def ", start + 8)
        part = text[start:end]
        self.assertIn("if not self._relational_mutation_allowed():", part)
        self.assertIn('if route == "/api/relational/runtime/growth-engine-v2/execute":', part)
        self.assertIn('set(body) != {"command", "relation_id", "confirm_execute"}', part)
        self.assertIn("execute_growth_engine_v2_command(", part)


if __name__ == "__main__":
    unittest.main()
