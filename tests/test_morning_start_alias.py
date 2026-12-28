"""CAP-002 morning alias boundary: mocked native engine, no live operation."""
import unittest
from datetime import datetime, timezone
from pathlib import Path

from services.system.msc_growth_engine_native_run import (
    CANONICAL_COMMAND, EXPLICIT_MODE, MORNING_MODE,
)
from services.system.msc_morning_start_alias import (
    SCHEMA, MorningStartNeedsContext, execute_morning_start_alias,
)
from services.system.msc_growth_engine_v2_command import execute_growth_engine_v2_command


class NativeStub:
    def __init__(self, *, status="PASS", ok=True, verified=True, receipts=True):
        self.calls = []
        self.status, self.ok, self.verified, self.receipts = status, ok, verified, receipts

    def cold_start(self, relation_id, *, local_date, mode, metadata):
        self.calls.append((relation_id, local_date, mode, metadata))
        return {
            "ok": self.ok,
            "run": {
                "run_id": "rel-run-test", "relation_id": relation_id,
                "local_date": local_date, "status": self.status,
                "boot_receipt_id": "boot-test" if self.receipts else None,
                "writeback_receipt_id": "writeback-test" if self.receipts else None,
            },
            "verification": {"ok": self.verified},
        }


class MorningStartAliasTests(unittest.TestCase):
    def execute(self, native=None, **overrides):
        args = {
            "command": "Good morning start the daily growth engine",
            "relation_id": "rel-test",
            "runtime": native or NativeStub(),
            "operator_acknowledged": True,
            "now": datetime(2026, 10, 19, 1, 30, tzinfo=timezone.utc),
        }
        args.update(overrides)
        return execute_morning_start_alias(**args)

    def test_primary_full_run_alias_dispatches_native_boot_and_writeback(self):
        native = NativeStub()
        item = self.execute(native)
        self.assertTrue(item["ok"])
        self.assertEqual(item["schema"], SCHEMA)
        self.assertEqual(item["local_date"], "2026-10-18")
        self.assertEqual(item["canonical_command"], CANONICAL_COMMAND)
        self.assertEqual(native.calls[0][:3], ("rel-test", "2026-10-18", MORNING_MODE))
        metadata = native.calls[0][3]
        self.assertEqual(metadata["source_capability"], "CAP-002")
        self.assertEqual(metadata["audit_unit"], "LT-AUDIT-MIG-002")
        self.assertEqual(metadata["invocation_phrase"], "good morning start the daily growth engine")
        self.assertEqual(metadata["command"], CANONICAL_COMMAND)
        self.assertTrue(metadata["operator_acknowledged"])
        self.assertFalse(item["owner_acceptance_verified"])
        self.assertFalse(item["source_project_semantic_parity_verified"])

    def test_full_run_aliases_only_with_explicit_ack(self):
        for phrase in ("start daily engine", "start daily growth engine",
                       "start the daily growth engine",
                       "Good morning, start the daily growth engine",
                       "Good morning! Start the daily growth engine."):
            with self.subTest(phrase=phrase):
                native = NativeStub()
                result = self.execute(native, command=phrase)
                self.assertEqual(result["status"], "PASS")
                self.assertEqual(len(native.calls), 1)

    def test_normalizes_case_and_whitespace_not_meaning(self):
        native = NativeStub()
        item = self.execute(native, command="  START   DAILY  ENGINE!  ")
        self.assertEqual(item["command"], "start daily engine")
        self.assertTrue(item["ok"])

    def test_ambiguous_morning_and_day_window_never_run(self):
        native = NativeStub()
        for phrase in ("morning", "good morning", "start the day",
                       "  GOOD MORNING! "):
            with self.subTest(phrase=phrase), self.assertRaises(MorningStartNeedsContext):
                self.execute(native, command=phrase)
        self.assertEqual(native.calls, [])

    def test_eod_naughty_and_open_ended_text_never_run(self):
        native = NativeStub()
        for phrase in ("EOD", "close the day", "Run Naughty Test",
                       "Start daily engine and reset the system", "start the day now",
                       "good morning how are you", None, 5, "x" * 161):
            with self.subTest(phrase=phrase), self.assertRaises(ValueError):
                self.execute(native, command=phrase)
        self.assertEqual(native.calls, [])

    def test_confirmation_is_exact_boolean(self):
        native = NativeStub()
        for ack in (False, None, 1, "yes"):
            with self.subTest(ack=ack), self.assertRaises(PermissionError):
                self.execute(native, operator_acknowledged=ack)
        self.assertEqual(native.calls, [])

    def test_relation_scope_and_aware_clock_guard(self):
        native = NativeStub()
        for value in (None, "", " rel-test", "rel test", "x" * 129):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.execute(native, relation_id=value)
        with self.assertRaises(ValueError):
            self.execute(native, now=datetime(2026, 10, 18))
        self.assertEqual(native.calls, [])

    def test_native_failure_never_reports_success(self):
        for flags in ({"status": "FAIL"}, {"ok": False},
                      {"verified": False}, {"receipts": False}):
            with self.subTest(flags=flags):
                item = self.execute(NativeStub(**flags))
                self.assertFalse(item["ok"])
                self.assertEqual(item["status"], "NATIVE_RESULT_UNVERIFIED")

    def test_bad_receipt_or_boot_failure_propagates(self):
        class Bad:
            def cold_start(self, *args, **kwargs):
                return {"ok": True}
        with self.assertRaises(RuntimeError):
            self.execute(Bad())

        class BootBlocked:
            def cold_start(self, *args, **kwargs):
                raise RuntimeError("boot gate blocked")
        with self.assertRaisesRegex(RuntimeError, "boot gate blocked"):
            self.execute(BootBlocked())

    def test_cap001_exact_command_stays_exact_with_own_mode(self):
        native = NativeStub()
        result = execute_growth_engine_v2_command(
            command=CANONICAL_COMMAND, relation_id="rel-test",
            runtime=native, operator_acknowledged=True,
            now=datetime(2026, 10, 19, 1, 30, tzinfo=timezone.utc),
        )
        self.assertEqual(result["source_capability"], "CAP-001")
        self.assertEqual(result["command"], CANONICAL_COMMAND)
        self.assertEqual(native.calls[0][2], EXPLICIT_MODE)
        with self.assertRaises(ValueError):
            execute_growth_engine_v2_command(
                command="good morning", relation_id="rel-test",
                runtime=native, operator_acknowledged=True,
            )
        self.assertEqual(len(native.calls), 1)

    def test_http_route_stays_under_relational_role_guard(self):
        source = Path("server_runtime.py").read_text(encoding="utf-8")
        start = source.index("    def _relational_post(")
        end = source.index("    def ", start + 8)
        text = source[start:end]
        self.assertIn("if not self._relational_mutation_allowed():", text)
        self.assertIn('if route == "/api/relational/runtime/morning-start/execute":', text)
        self.assertIn('set(body) != {"command", "relation_id", "confirm_execute"}', text)
        self.assertIn("except MorningStartNeedsContext:", text)


if __name__ == "__main__":
    unittest.main()
