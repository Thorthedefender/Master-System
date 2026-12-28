"""CAP-003 EOD command adapter: mock only, no native close run."""
import unittest
from datetime import datetime, timezone
from pathlib import Path
from services.system.msc_eod_close_alias import (
    SCHEMA, EODCloseNeedsContext, execute_eod_close_alias,
)

NOW = datetime(2026, 10, 19, 1, tzinfo=timezone.utc)
DATE = "2026-10-18"


class NativeRuntime:
    def __init__(self, ok=True):
        self.ok = ok
    def verify_consistency(self, relation_id, *, run_id):
        return {"ok": self.ok}


class EODStub:
    def __init__(self, *, runtime_ok=True, status="PASS"):
        self.runtime = NativeRuntime(runtime_ok)
        self.status = status
        self.calls = []
    def _runtime_head(self, relation_id):
        return (
            {"latest_run_id": "run-1", "latest_writeback_receipt_id": "write-1"},
            {"run_id": "run-1", "local_date": DATE, "status": "PASS",
             "boot_receipt_id": "boot-1", "writeback_receipt_id": "write-1"},
        )
    def close_day(self, **kwargs):
        self.calls.append(kwargs)
        return {
            "relation_id": kwargs["relation_id"],
            "close_date": kwargs["close_date"],
            "status": self.status, "runtime_run_id": "run-1",
            "close_id": "close-1", "eod_record_id": "eod-1",
            "final_close_receipt": "eod-receipt-1",
            "formal_eod_freeze_verification": {"ok": True},
            "next_day_boot_checkpoint_verification": {"ok": True},
            "writeback_verification": {"ok": True},
            "cross_day_branch_persistence": {"verified": True},
            "next_day_boot_checkpoint": {"status": "READY"},
            "deduplicated": False,
        }


def staged():
    return {
        "snapshot_id": "snapshot-1",
        "source_horizon": "2026-10-18T18:30:00-05:00",
        "summary": "Reviewed formal close.",
        "weekly_goal_state": {"status": "ACTIVE"},
        "feature_outputs": {"feature-fixture": {"status": "UNKNOWN"}},
        "dc_obs10": {"status": "UNKNOWN"},
        "live_calibration_overlay": {"status": "UNKNOWN"},
        "floor_ratchet_decisions": [],
        "frontier_updates": [],
        "calibration_candidates": [],
        "unresolved_items": [],
        "open_cross_day_branches": [],
        "expected_runtime_run_id": "run-1",
        "expected_writeback_receipt_id": "write-1",
    }


class EODCloseAliasTests(unittest.TestCase):
    def call(self, eod=None, **kwargs):
        args = dict(
            command="close the day", relation_id="relation-1",
            staged_close=staged(), eod=eod or EODStub(),
            confirm_close=True, confirm_formal_freeze=True,
            actor="operator-test", now=NOW,
        )
        args.update(kwargs)
        return execute_eod_close_alias(**args)

    def test_exact_alias_delegates_to_existing_coordinator(self):
        eod = EODStub()
        result = self.call(eod)
        self.assertTrue(result["ok"])
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["close_date"], DATE)
        self.assertTrue(result["formal_freeze_verified"])
        self.assertTrue(result["next_day_checkpoint_verified"])
        self.assertFalse(result["owner_acceptance_verified"])
        self.assertFalse(result["source_project_semantic_parity_verified"])
        self.assertEqual(len(eod.calls), 1)
        self.assertEqual(eod.calls[0]["actor"], "operator-test")
        self.assertEqual(eod.calls[0]["snapshot_id"], "snapshot-1")
        self.assertNotIn("expected_runtime_run_id", eod.calls[0])

    def test_supported_explicit_closing_phrases(self):
        for phrase in ("eod", "EOD!", "eod close", "formal eod close",
                       "end of day close", "bedtime close", "close day"):
            with self.subTest(phrase=phrase):
                self.assertTrue(self.call(command=phrase)["ok"])

    def test_bedtime_greetings_do_not_close(self):
        eod = EODStub()
        for phrase in ("bedtime", "good night", "night", "done for today"):
            with self.subTest(phrase=phrase), self.assertRaises(EODCloseNeedsContext):
                self.call(eod, command=phrase)
        self.assertEqual(eod.calls, [])

    def test_unrelated_commands_do_not_close(self):
        eod = EODStub()
        for phrase in ("morning", "Run Growth Engine V2.", "Run Naughty Test",
                       "eod then reset", "", None, 5, "x" * 129):
            with self.subTest(phrase=phrase), self.assertRaises(ValueError):
                self.call(eod, command=phrase)
        self.assertEqual(eod.calls, [])

    def test_two_explicit_confirmations_must_be_boolean_true(self):
        eod = EODStub()
        for key in ("confirm_close", "confirm_formal_freeze"):
            for invalid in (False, 1, "true", None):
                with self.subTest(key=key, invalid=invalid), self.assertRaises(PermissionError):
                    self.call(eod, **{key: invalid})
        self.assertEqual(eod.calls, [])

    def test_without_staged_payload_no_mutation(self):
        eod = EODStub()
        with self.assertRaises(EODCloseNeedsContext):
            self.call(eod, staged_close=None)
        self.assertEqual(eod.calls, [])

    def test_missing_extra_and_empty_staged_fields_are_rejected(self):
        eod = EODStub()
        for variant in ("missing", "extra", "features", "lists", "summary"):
            data = staged()
            if variant == "missing": data.pop("snapshot_id")
            if variant == "extra": data["close_date"] = DATE
            if variant == "features": data["feature_outputs"] = {}
            if variant == "lists": data["unresolved_items"] = None
            if variant == "summary": data["summary"] = ""
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                self.call(eod, staged_close=data)
        self.assertEqual(eod.calls, [])

    def test_stale_future_and_naive_source_horizons_rejected(self):
        eod = EODStub()
        for horizon in ("2026-10-17T23:59:00-05:00",
                        "2026-10-19T01:01:00Z", "2026-10-18T18:30:00",
                        "garbage"):
            data = staged()
            data["source_horizon"] = horizon
            with self.subTest(horizon=horizon), self.assertRaises(ValueError):
                self.call(eod, staged_close=data)
        self.assertEqual(eod.calls, [])

    def test_stale_runtime_or_receipt_pin_blocks_mutation(self):
        eod = EODStub()
        for field in ("expected_runtime_run_id", "expected_writeback_receipt_id"):
            data = staged()
            data[field] = "mismatch"
            with self.subTest(field=field), self.assertRaises(EODCloseNeedsContext):
                self.call(eod, staged_close=data)
        self.assertEqual(eod.calls, [])

    def test_native_consistency_must_pass(self):
        eod = EODStub(runtime_ok=False)
        with self.assertRaises(EODCloseNeedsContext):
            self.call(eod)
        self.assertEqual(eod.calls, [])

    def test_native_freeze_error_does_not_become_pass(self):
        class Reject(EODStub):
            def close_day(self, **kwargs):
                raise RuntimeError("immutable formal freeze")
        with self.assertRaisesRegex(RuntimeError, "immutable formal freeze"):
            self.call(Reject())

    def test_native_failed_status_remains_unverified(self):
        result = self.call(EODStub(status="FAIL"))
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "NATIVE_CLOSE_UNVERIFIED")

    def test_invalid_relation_and_clock_rejected(self):
        eod = EODStub()
        for relation in ("", " relation", "relation x", None, 4):
            with self.subTest(relation=relation), self.assertRaises(ValueError):
                self.call(eod, relation_id=relation)
        with self.assertRaises(ValueError):
            self.call(eod, now=datetime(2026, 10, 18))
        self.assertEqual(eod.calls, [])

    def test_http_route_uses_existing_owner_gate(self):
        source = Path("server_runtime.py").read_text(encoding="utf-8")
        start = source.index("    def _relational_post(")
        end = source.index("    def ", start + 8)
        body = source[start:end]
        self.assertIn("if not self._relational_mutation_allowed():", body)
        self.assertIn('if route == "/api/relational/eod/alias/execute":', body)
        self.assertIn("execute_eod_close_alias(", body)
        self.assertIn("except EODCloseNeedsContext:", body)


if __name__ == "__main__":
    unittest.main()
