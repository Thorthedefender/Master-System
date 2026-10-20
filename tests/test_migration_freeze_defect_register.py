"""CAP-243 migration-freeze blocker ledger: isolated database tests."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.system.msc_migration_freeze_defect_register import (
    SCHEMA, MigrationFreezeDefectRegister,
)
from services.system.msc_pending_live_validation import PendingLiveValidationStore


class MigrationFreezeDefectRegisterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.path = root / "freeze.sqlite3"
        self.store = MigrationFreezeDefectRegister(self.path)
        self.pending = PendingLiveValidationStore(root / "pending.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def request(self, **kw):
        value = {"subsystem":"INGEST",
                 "fault_kind":"PARSER_CONTRACT_MISMATCH",
                 "reproduction":"REPRODUCED"}
        value.update(kw)
        return value

    def add(self, **kw):
        return self.store.register(self.request(**kw),operator_acknowledged=True)

    def test_initial_empty_is_not_release_approval(self):
        state=self.store.state()
        self.assertEqual(state["schema"],SCHEMA)
        self.assertEqual(state["source_capability"],"CAP-243")
        self.assertEqual(state["status"],"NO_RECORDED_BLOCKERS_UNVERIFIED")
        self.assertFalse(state["release_authorized"])

    def test_register_requires_operator_acknowledgement(self):
        with self.assertRaises(PermissionError):
            self.store.register(self.request())
        self.assertEqual(self.store.state()["total_record_count"],0)

    def test_nonboolean_ack_rejected(self):
        for ack in (1,"YES",None):
            with self.subTest(ack=ack),self.assertRaises(PermissionError):
                self.store.register(self.request(),operator_acknowledged=ack)

    def test_register_blocker_keeps_freeze_hold(self):
        d=self.add()
        self.assertEqual(d["status"],"BLOCKING_PENDING_OWNER_REVIEW")
        self.assertTrue(d["blocks_migration_acceptance_recommendation"])
        self.assertFalse(d["native_migration_freeze_enforced"])
        self.assertFalse(d["release_authorized"])

    def test_opaque_identifier(self):
        d=self.add()
        self.assertRegex(d["defect_id"],r"^mfd-[0-9a-f]{32}$")

    def test_one_local_owner_from_router(self):
        d=self.add(subsystem="RELATIONAL")
        self.assertEqual(d["local_owner"],"MSC Relational")

    def test_unknown_subsystem_rejected(self):
        with self.assertRaises(ValueError):
            self.add(subsystem="NOT_A_FABRIC")
        self.assertEqual(self.store.state()["total_record_count"],0)

    def test_unknown_fault_rejected(self):
        with self.assertRaises(ValueError):
            self.add(fault_kind="MAGIC_FIX")
        self.assertEqual(self.store.state()["total_record_count"],0)

    def test_extra_payload_rejected_without_persistence(self):
        with self.assertRaises(ValueError):
            self.store.register(
                {**self.request(),"private_source":"SECRET"},
                operator_acknowledged=True)
        self.assertEqual(self.store.state()["total_record_count"],0)

    def test_blocker_review_severity_allowed(self):
        d=self.store.register(self.request(),severity="REVIEW_REQUIRED",
                              operator_acknowledged=True)
        self.assertEqual(d["severity"],"REVIEW_REQUIRED")
        self.assertFalse(d["migration_freeze_cleared"])

    def test_safety_fault_must_be_blocker(self):
        with self.assertRaises(ValueError):
            self.store.register(
                self.request(fault_kind="CONSENT_GATE_VIOLATION"),
                severity="REVIEW_REQUIRED",operator_acknowledged=True)

    def test_critical_safety_defect_remains_blocked(self):
        d=self.store.register(
            self.request(fault_kind="SOURCE_INTEGRITY_MISMATCH"),
            severity="CRITICAL",operator_acknowledged=True)
        self.assertEqual(d["severity"],"CRITICAL")
        self.assertFalse(d["defect_closed"])

    def test_fake_pass_severity_rejected(self):
        with self.assertRaises(ValueError):
            self.store.register(self.request(),severity="PASSED",
                                operator_acknowledged=True)

    def test_first_event_is_append_only_registration(self):
        d=self.add()
        h=self.store.history(d["defect_id"])
        self.assertEqual(len(h),1)
        self.assertEqual(h[0]["ordinal"],1)
        self.assertEqual(h[0]["event_kind"],"REGISTERED_BLOCKER")

    def test_review_requires_operator_ack(self):
        d=self.add()
        with self.assertRaises(PermissionError):
            self.store.record_review(d["defect_id"],"INVESTIGATION_STARTED")
        self.assertEqual(self.store.get(d["defect_id"])["review_count"],0)

    def test_investigation_still_blocked(self):
        d=self.add()
        result=self.store.record_review(
            d["defect_id"],"INVESTIGATION_STARTED",operator_acknowledged=True)
        self.assertEqual(result["status"],"BLOCKING_UNDER_INVESTIGATION")
        self.assertFalse(result["defect_closed"])

    def test_reported_fix_does_not_clear(self):
        d=self.add()
        result=self.store.record_review(
            d["defect_id"],"FIX_REPORTED_UNVERIFIED",
            operator_acknowledged=True)
        self.assertFalse(result["release_authorized"])
        self.assertFalse(result["focused_regression_verified"])

    def test_reported_focused_result_does_not_verify(self):
        d=self.add()
        result=self.store.record_review(
            d["defect_id"],"FOCUSED_REGRESSION_REPORTED_UNVERIFIED",
            operator_acknowledged=True)
        self.assertFalse(result["focused_regression_verified"])

    def test_reported_cross_result_does_not_verify(self):
        d=self.add()
        result=self.store.record_review(
            d["defect_id"],"CROSS_REGRESSION_REPORTED_UNVERIFIED",
            operator_acknowledged=True)
        self.assertFalse(result["cross_regression_verified"])

    def test_live_report_still_blocks_freeze(self):
        d=self.add()
        result=self.store.record_review(
            d["defect_id"],"PENDING_LIVE_VALIDATION_REPORTED",
            operator_acknowledged=True)
        self.assertEqual(result["status"],"BLOCKING_PENDING_LIVE_VALIDATION")
        self.assertFalse(result["live_validation_verified"])

    def test_report_source_gap_still_blocks(self):
        d=self.add()
        result=self.store.record_review(
            d["defect_id"],"SOURCE_GAP_REPORTED",operator_acknowledged=True)
        self.assertEqual(result["status"],"BLOCKING_PENDING_OWNER_REVIEW")

    def test_owner_hold_still_blocks(self):
        d=self.add()
        result=self.store.record_review(
            d["defect_id"],"OWNER_HOLD_REPORTED",operator_acknowledged=True)
        self.assertTrue(result["blocks_migration_acceptance_recommendation"])

    def test_claimed_pass_category_disallowed(self):
        d=self.add()
        for category in ("PASS","FIXED","CLOSED","FREEZE_CLEARED",None,123):
            with self.subTest(category=category),self.assertRaises(ValueError):
                self.store.record_review(
                    d["defect_id"],category,operator_acknowledged=True)
        self.assertEqual(self.store.get(d["defect_id"])["review_count"],0)

    def test_review_log_ordinal_monotonic(self):
        d=self.add()
        for kind in ("INVESTIGATION_STARTED","OWNER_HOLD_REPORTED",
                     "CROSS_REGRESSION_REPORTED_UNVERIFIED"):
            self.store.record_review(d["defect_id"],kind,
                                     operator_acknowledged=True)
        log=self.store.history(d["defect_id"])
        self.assertEqual([row["ordinal"] for row in log],[4,3,2,1])
        self.assertEqual(self.store.get(d["defect_id"])["review_count"],3)

    def test_state_durable_after_reopen(self):
        d=self.add()
        reopened=MigrationFreezeDefectRegister(self.path)
        self.assertEqual(reopened.get(d["defect_id"]),d)

    def test_history_durable_after_reopen(self):
        d=self.add()
        self.store.record_review(
            d["defect_id"],"OWNER_HOLD_REPORTED",operator_acknowledged=True)
        reopened=MigrationFreezeDefectRegister(self.path)
        self.assertEqual(len(reopened.history(d["defect_id"])),2)

    def test_case_link_requires_valid_pending_id(self):
        d=self.add()
        with self.assertRaises(ValueError):
            self.store.link_pending_case(
                d["defect_id"],"../../secrets",self.pending,
                operator_acknowledged=True)

    def test_case_link_requires_native_record(self):
        d=self.add()
        with self.assertRaises(KeyError):
            self.store.link_pending_case(
                d["defect_id"],"plv-"+"a"*32,self.pending,
                operator_acknowledged=True)

    def test_case_link_requires_same_subsystem(self):
        d=self.add()
        case=self.pending.register_pending(
            self.request(subsystem="RELATIONAL"),operator_acknowledged=True)
        with self.assertRaises(ValueError):
            self.store.link_pending_case(
                d["defect_id"],case["case_id"],self.pending,
                operator_acknowledged=True)

    def test_case_link_requires_same_fault(self):
        d=self.add()
        case=self.pending.register_pending(
            self.request(fault_kind="RUNTIME_EXCEPTION"),
            operator_acknowledged=True)
        with self.assertRaises(ValueError):
            self.store.link_pending_case(
                d["defect_id"],case["case_id"],self.pending,
                operator_acknowledged=True)

    def test_case_link_refuses_untrusted_store(self):
        d=self.add()
        with self.assertRaises(ValueError):
            self.store.link_pending_case(
                d["defect_id"],"plv-"+"a"*32,object(),
                operator_acknowledged=True)

    def test_case_link_requires_ack(self):
        d=self.add()
        case=self.pending.register_pending(self.request(),
                                           operator_acknowledged=True)
        with self.assertRaises(PermissionError):
            self.store.link_pending_case(d["defect_id"],case["case_id"],self.pending)

    def test_valid_case_link_still_requires_live_verification(self):
        d=self.add()
        case=self.pending.register_pending(self.request(),
                                           operator_acknowledged=True)
        result=self.store.link_pending_case(
            d["defect_id"],case["case_id"],self.pending,
            operator_acknowledged=True)
        self.assertEqual(result["pending_case_id"],case["case_id"])
        self.assertEqual(result["status"],"BLOCKING_PENDING_LIVE_VALIDATION")
        self.assertFalse(result["live_validation_verified"])
        self.assertFalse(result["release_authorized"])

    def test_case_link_cannot_be_overwritten(self):
        d=self.add()
        case=self.pending.register_pending(self.request(),
                                           operator_acknowledged=True)
        self.store.link_pending_case(d["defect_id"],case["case_id"],self.pending,
                                     operator_acknowledged=True)
        with self.assertRaises(ValueError):
            self.store.link_pending_case(
                d["defect_id"],case["case_id"],self.pending,
                operator_acknowledged=True)

    def test_case_link_adds_append_only_event(self):
        d=self.add()
        case=self.pending.register_pending(self.request(),
                                           operator_acknowledged=True)
        self.store.link_pending_case(d["defect_id"],case["case_id"],self.pending,
                                     operator_acknowledged=True)
        log=self.store.history(d["defect_id"])
        self.assertEqual([r["ordinal"] for r in log],[2,1])
        self.assertEqual(log[0]["event_kind"],"PENDING_CASE_LINKED_UNVERIFIED")

    def test_register_multiple_defects_counts_all_blockers(self):
        self.add()
        self.add(subsystem="IDENTITY")
        result=self.store.state()
        self.assertEqual(result["active_recorded_blocker_count"],2)
        self.assertFalse(result["all_defects_closed"])

    def test_bound_list_does_not_underreport_total(self):
        for _ in range(3):
            self.add()
        r=self.store.state(limit=1)
        self.assertEqual(r["record_count"],1)
        self.assertEqual(r["total_record_count"],3)
        self.assertEqual(r["active_recorded_blocker_count"],3)

    def test_invalid_list_limit_rejected(self):
        for value in (True,0,201,"20",-1):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.store.state(limit=value)

    def test_invalid_history_limit_rejected(self):
        d=self.add()
        for value in (True,0,201,"2"):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.store.history(d["defect_id"],limit=value)

    def test_invalid_defect_id_does_not_query_arbitrary_sql(self):
        for value in ("mfd-' OR 1=1--","",123):
            with self.subTest(value=value),self.assertRaises(ValueError):
                self.store.get(value)

    def test_nonexistent_defect_review_fails_closed(self):
        with self.assertRaises(KeyError):
            self.store.record_review(
                "mfd-"+"a"*32,"INVESTIGATION_STARTED",
                operator_acknowledged=True)

    def test_all_release_obligations_unknown(self):
        r=self.store.state()
        self.assertEqual(r["release_obligation_count"],6)
        self.assertTrue(all(x["status"]=="UNKNOWN" and
                            x["verified"] is False for x in r["release_obligations"]))

    def test_only_enum_values_persisted_no_secret_text(self):
        d=self.add()
        self.store.record_review(
            d["defect_id"],"FIX_REPORTED_UNVERIFIED",
            operator_acknowledged=True)
        with sqlite3.connect(self.path) as con:
            rows=con.execute(
                "SELECT event_kind,category FROM migration_freeze_defect_events"
            ).fetchall()
        self.assertNotIn("PRIVATE_SECRET",str(rows))
        self.assertNotIn("raw_source",str(self.store.state()))

    def test_no_native_freeze_mutation_or_github_actions(self):
        import inspect
        import services.system.msc_migration_freeze_defect_register as m
        src=inspect.getsource(m)
        self.assertNotIn("subprocess.run(",src)
        self.assertNotIn("execute_focused_regression(",src)
        self.assertNotIn("execute_cross_regression(",src)
        self.assertFalse(self.store.state()["github_actions_started"])

    def test_read_only_owner_role_policy_http(self):
        text=(Path(__file__).resolve().parents[1]/"server_runtime.py").read_text()
        self.assertIn('if parsed.path == "/api/repair/migration-freeze-defects":',text)
        self.assertIn("MIGRATION_FREEZE_DEFECTS.state(",text)
        self.assertNotIn('if route == "/api/repair/migration-freeze-defects":',text)
        self.assertIn("if not self._connector_admin_allowed():",text)


if __name__ == "__main__":
    unittest.main()
