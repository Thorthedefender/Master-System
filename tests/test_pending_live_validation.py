"""CAP-242 durable pending validation state: local tmpdb only; no GH Actions."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.system.msc_pending_live_validation import (
    SCHEMA, KINDS, STATES, PendingLiveValidationStore,
)


class PendingLiveValidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "live-pending.sqlite3"
        self.store = PendingLiveValidationStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def request(self, **kw):
        d = {"subsystem": "INGEST", "fault_kind": "PARSER_CONTRACT_MISMATCH",
             "reproduction": "REPRODUCED"}
        d.update(kw)
        return d

    def register(self, **kw):
        return self.store.register_pending(self.request(**kw),
                                           operator_acknowledged=True)

    def test_schema_and_initial_empty_state(self):
        r = self.store.state()
        self.assertEqual(r["schema"], SCHEMA)
        self.assertEqual(r["source_capability"], "CAP-242")
        self.assertEqual(r["record_count"], 0)
        self.assertFalse(r["live_validation_verified"])

    def test_registration_requires_explicit_local_ack(self):
        with self.assertRaises(PermissionError):
            self.store.register_pending(self.request())
        self.assertEqual(self.store.state()["record_count"], 0)

    def test_nonboolean_operator_ack_is_rejected(self):
        for v in ("yes", 1, None):
            with self.subTest(v=v), self.assertRaises(PermissionError):
                self.store.register_pending(self.request(), operator_acknowledged=v)

    def test_new_case_is_pending_never_pass(self):
        c = self.register()
        self.assertEqual(c["status"], "PENDING_LIVE")
        self.assertEqual(c["observation_count"], 0)
        self.assertFalse(c["live_validation_verified"])
        self.assertFalse(c["fault_closed"])

    def test_route_owner_from_cap238(self):
        c = self.register(subsystem="RELATIONAL")
        self.assertEqual(c["local_owner"], "MSC Relational")
        self.assertEqual(c["subsystem"], "RELATIONAL")

    def test_unknown_subsystem_does_not_register(self):
        with self.assertRaises(ValueError):
            self.register(subsystem="PRIVATE")
        self.assertEqual(self.store.state()["total_record_count"], 0)

    def test_malformed_extra_payload_not_saved(self):
        with self.assertRaises(ValueError):
            self.store.register_pending(
                {**self.request(), "stack_trace": "SECRET"},
                operator_acknowledged=True)

    def test_case_id_is_generated_and_bounded(self):
        c = self.register()
        self.assertRegex(c["case_id"], "^plv-[0-9a-f]{32}$")
        with self.assertRaises(ValueError):
            self.store.get("plv-' OR 1=1--")

    def test_reopen_preserves_pending_state(self):
        c = self.register()
        reopened = PendingLiveValidationStore(self.path)
        self.assertEqual(reopened.get(c["case_id"]), c)

    def test_registration_writes_append_only_first_event(self):
        c = self.register()
        h = self.store.history(c["case_id"])
        self.assertEqual(len(h), 1)
        self.assertEqual(h[0]["event_kind"], "REGISTERED_PENDING")
        self.assertEqual(h[0]["sequence_number"], 1)

    def test_observation_requires_operator_ack(self):
        c = self.register()
        with self.assertRaises(PermissionError):
            self.store.record_observation(c["case_id"], "SIGNAL_REPORTED")
        self.assertEqual(self.store.get(c["case_id"])["observation_count"], 0)

    def test_reported_live_signal_is_unverified(self):
        c = self.register()
        c = self.store.record_observation(
            c["case_id"], "SIGNAL_REPORTED", operator_acknowledged=True)
        self.assertEqual(c["status"], "OBSERVATION_RECORDED_UNVERIFIED")
        self.assertFalse(c["live_validation_verified"])
        self.assertFalse(c["owner_approval_verified"])

    def test_no_signal_does_not_imply_pass_or_failure(self):
        c = self.register()
        c = self.store.record_observation(
            c["case_id"], "NO_SIGNAL_REPORTED", operator_acknowledged=True)
        self.assertEqual(c["status"], "PENDING_LIVE")
        self.assertFalse(c["fault_closed"])

    def test_unavailable_source_retains_pending(self):
        c = self.register()
        c = self.store.record_observation(
            c["case_id"], "SOURCE_UNAVAILABLE", operator_acknowledged=True)
        self.assertEqual(c["status"], "PENDING_LIVE")

    def test_conflicting_report_stays_unverified(self):
        c = self.register()
        c = self.store.record_observation(
            c["case_id"], "CONFLICTING_REPORT", operator_acknowledged=True)
        self.assertEqual(c["status"], "OBSERVATION_RECORDED_UNVERIFIED")
        self.assertFalse(c["cross_regression_accepted"])

    def test_only_allowlisted_categories_accepted(self):
        c = self.register()
        for v in ("PASS", "FIXED", "", 123, None, "APPROVED"):
            with self.subTest(v=v), self.assertRaises(ValueError):
                self.store.record_observation(
                    c["case_id"], v, operator_acknowledged=True)

    def test_multiple_observations_append_dont_overwrite(self):
        c = self.register()
        for x in ("SOURCE_UNAVAILABLE", "SIGNAL_REPORTED", "NO_SIGNAL_REPORTED"):
            self.store.record_observation(
                c["case_id"], x, operator_acknowledged=True)
        h = self.store.history(c["case_id"])
        self.assertEqual([x["sequence_number"] for x in h], [4, 3, 2, 1])
        self.assertEqual(self.store.get(c["case_id"])["observation_count"], 3)

    def test_defer_is_not_validation_acceptance(self):
        c = self.register()
        c = self.store.defer_pending(
            c["case_id"], "OWNER_HOLD", operator_acknowledged=True)
        self.assertEqual(c["status"], "DEFERRED_PENDING_LIVE")
        self.assertFalse(c["live_validation_verified"])
        self.assertFalse(c["migration_freeze_cleared"])

    def test_defer_requires_operator(self):
        c = self.register()
        with self.assertRaises(PermissionError):
            self.store.defer_pending(c["case_id"], "OWNER_HOLD")

    def test_defer_reason_strict(self):
        c = self.register()
        for reason in ("PASSED", "COMPLETE", "", None, 123):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                self.store.defer_pending(
                    c["case_id"], reason, operator_acknowledged=True)

    def test_defer_and_observe_have_unique_sequence_numbers(self):
        c = self.register()
        self.store.defer_pending(c["case_id"], "SOURCE_GAP",
                                 operator_acknowledged=True)
        self.store.record_observation(c["case_id"], "SIGNAL_REPORTED",
                                      operator_acknowledged=True)
        h = self.store.history(c["case_id"])
        self.assertEqual([e["sequence_number"] for e in h], [3, 2, 1])

    def test_unknown_case_cannot_observe(self):
        with self.assertRaises(KeyError):
            self.store.record_observation("plv-" + "a" * 32, "SIGNAL_REPORTED",
                                          operator_acknowledged=True)

    def test_unknown_case_cannot_defer(self):
        with self.assertRaises(KeyError):
            self.store.defer_pending("plv-" + "a" * 32, "OWNER_HOLD",
                                     operator_acknowledged=True)

    def test_live_state_reopens_after_observation(self):
        c = self.register()
        self.store.record_observation(
            c["case_id"], "SIGNAL_REPORTED", operator_acknowledged=True)
        reopened = PendingLiveValidationStore(self.path)
        self.assertEqual(reopened.get(c["case_id"])["observation_count"], 1)

    def test_empty_or_invalid_limit_fails_closed(self):
        for value in (0, -1, 201, True, "10"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.store.state(limit=value)

    def test_state_is_bounded(self):
        for i in range(4):
            self.register()
        s = self.store.state(limit=2)
        self.assertEqual(s["total_record_count"], 4)
        self.assertEqual(s["record_count"], 2)

    def test_history_is_bounded(self):
        c = self.register()
        for i in range(3):
            self.store.record_observation(
                c["case_id"], "SOURCE_UNAVAILABLE", operator_acknowledged=True)
        self.assertEqual(len(self.store.history(c["case_id"], limit=2)), 2)

    def test_no_private_source_or_user_input_echoed(self):
        c = self.register()
        self.assertNotIn("raw_text", str(self.store.state()))
        self.assertNotIn("SECRET_PASSWORD", str(c))
        self.assertNotIn("stack_trace", str(c))

    def test_audit_rows_do_not_contain_claimed_pass(self):
        c = self.register()
        self.store.record_observation(
            c["case_id"], "SIGNAL_REPORTED", operator_acknowledged=True)
        with sqlite3.connect(self.path) as db:
            events = db.execute(
                "SELECT event_kind,category FROM pending_live_validation_events",
            ).fetchall()
        self.assertNotIn("PASS", str(events))
        self.assertFalse(self.store.state()["live_validation_verified"])

    def test_no_test_runner_or_github_actions_available(self):
        import inspect
        import services.system.msc_pending_live_validation as mod
        src = inspect.getsource(mod)
        self.assertNotIn("subprocess.run(", src)
        self.assertNotIn("execute_cross_regression(", src)
        self.assertNotIn("execute_focused_regression(", src)

    def test_http_api_is_read_only(self):
        root = Path(__file__).resolve().parents[1]
        text = (root / "server_runtime.py").read_text()
        self.assertIn('if parsed.path == "/api/repair/pending-live-validations":', text)
        self.assertNotIn('if route == "/api/repair/pending-live-validations":', text)
        self.assertIn("PENDING_LIVE_VALIDATIONS.state(", text)


if __name__ == "__main__":
    unittest.main()
