"""CAP-012 repair-case capture; no tests, GitHub Actions or patches executed."""
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.system.msc_repair_command import (
    SCHEMA,execute_repair_command,
)


class Store:
    def __init__(self,path): self.path=path
    def connect(self):
        c=sqlite3.connect(self.path)
        c.row_factory=sqlite3.Row
        return c
    def get_relation(self,r):
        if r!="r1":raise KeyError(r)
        return {"relation_id":r}


FOCUSED={"source_capability":"CAP-240","subsystem":"RUNTIME",
         "status":"OPERATOR_EXECUTION_REQUIRED","fixture_id":"f1",
         "fixture_pin_state":"PIN_MATCH","test_process_started":False,
         "local_suite_passed":False}
CROSS={"source_capability":"CAP-241","subsystem":"RUNTIME",
       "status":"OPERATOR_EXECUTION_REQUIRED","logical_scopes":["RUNTIME"],
       "unresolved_logical_scopes":[],"suite_count":2,
       "executed_suite_count":0,"cross_regression_accepted":False}


class RepairCommandTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.store=Store(str(Path(t.name)/"repair.sqlite"))
        f=patch("services.system.msc_repair_command.preview_focused_regression",
                return_value=FOCUSED)
        c=patch("services.system.msc_repair_command.preview_cross_regression",
                return_value=CROSS)
        self.focus=f.start()
        self.cross=c.start()
        self.addCleanup(f.stop)
        self.addCleanup(c.stop)

    def call(self,**values):
        args=dict(command="repair",relation_id="r1",request_id="req1",
                  subsystem="RUNTIME",fault_kind="RUNTIME_EXCEPTION",
                  reproduction="REPRODUCED",
                  defect_description="traceback preserved only in repair store",
                  source_ref="native-log-123",confirm_log=True,store=self.store)
        args.update(values)
        return execute_repair_command(**args)

    def test_safe_case_created(self):
        r=self.call()
        self.assertEqual(r["schema"],SCHEMA)
        self.assertEqual(r["status"],"PENDING_OWNER_REPAIR_TRIAGE")
        self.assertEqual(r["source_capability"],"CAP-012")
        self.assertFalse(r["fault_repaired"])
        self.assertFalse(r["tests_executed"])
        self.assertFalse(r["github_actions_started"])

    def test_report_only_redacts_original_source(self):
        r=self.call(defect_description="sensitive fault words",source_ref="private-path")
        self.assertNotIn("sensitive fault words",str(r))
        self.assertNotIn("private-path",str(r))
        self.assertEqual(r["source_ref_sha256"],
                         hashlib.sha256(b"private-path").hexdigest())

    def test_same_request_is_idempotent(self):
        a=self.call()
        b=self.call()
        self.assertEqual(a["case_id"],b["case_id"])
        self.assertEqual(a["case_sha256"],b["case_sha256"])
        self.assertTrue(b["deduplicated"])
        self.focus.assert_called_once()
        self.cross.assert_called_once()

    def test_request_collision_rejected(self):
        self.call()
        with self.assertRaises(ValueError):
            self.call(defect_description="another defect")

    def test_claim_change_rejected(self):
        self.call()
        with self.assertRaises(ValueError):
            self.call(reproduction="UNCONFIRMED")

    def test_case_contains_exact_proposal_not_report(self):
        self.call(defect_description="  exact \n report  ")
        with self.store.connect() as con:
            r=con.execute("SELECT defect_description FROM cap012_repair_cases").fetchone()
        self.assertEqual(r[0],"  exact \n report  ")

    def test_case_hash_readback_tamper_detected(self):
        self.call()
        with self.store.connect() as con:
            con.execute("UPDATE cap012_repair_cases SET defect_description='tamper'")
        with self.assertRaises(RuntimeError):
            self.call()

    def test_metadata_tamper_detected(self):
        self.call()
        with self.store.connect() as con:
            con.execute("UPDATE cap012_repair_cases SET tests_executed=1")
        with self.assertRaises(RuntimeError):
            self.call()

    def test_no_confirmation_means_no_case(self):
        for v in (False,None,1,"yes"):
            with self.subTest(v=v),self.assertRaises(PermissionError):
                self.call(confirm_log=v)
        self.focus.assert_not_called()

    def test_unknown_command_rejected(self):
        for v in ("recalibrate","close the day",None,""):
            with self.subTest(v=v),self.assertRaises(ValueError):
                self.call(command=v)
        self.focus.assert_not_called()

    def test_invalid_identifier_rejected(self):
        for f in ("relation_id","request_id"):
            for value in (None,"","a b"," r1 ","x"*129):
                with self.subTest(f=f,value=value),self.assertRaises(ValueError):
                    self.call(**{f:value})
        self.focus.assert_not_called()

    def test_missing_relation_fails_closed(self):
        with self.assertRaises(KeyError):
            self.call(relation_id="other")
        self.focus.assert_not_called()

    def test_bounded_private_description(self):
        for value in (""," ",None,"x"*8193):
            with self.subTest(value=value is None),self.assertRaises(ValueError):
                self.call(defect_description=value)
        self.focus.assert_not_called()

    def test_bounded_source_ref(self):
        for value in (""," ",None,"x"*1025):
            with self.subTest(value=value is None),self.assertRaises(ValueError):
                self.call(source_ref=value)
        self.focus.assert_not_called()

    def test_unknown_fault_routes_manual_review_without_fix(self):
        self.focus.return_value={**FOCUSED,"status":"MANUAL_TRIAGE_REQUIRED",
                                 "subsystem":"UNCLASSIFIED"}
        self.cross.return_value={**CROSS,"status":"MANUAL_TRIAGE_REQUIRED",
                                 "subsystem":"UNCLASSIFIED"}
        result=self.call(subsystem="UNSUPPORTED",fault_kind="UNKNOWN",
                         reproduction="UNCONFIRMED")
        self.assertTrue(result["manual_triage_required"])
        self.assertFalse(result["fault_repaired"])

    def test_unsafe_preview_fails_before_case_write(self):
        self.focus.return_value={**FOCUSED,"test_process_started":True}
        with self.assertRaises(RuntimeError):
            self.call()
        with self.store.connect() as con:
            n=con.execute("SELECT COUNT(*) FROM cap012_repair_cases").fetchone()[0]
        self.assertEqual(n,0)

    def test_separate_request_creates_new_case(self):
        a=self.call()
        b=self.call(request_id="req2")
        self.assertNotEqual(a["case_id"],b["case_id"])

    def test_no_calibration_freeze_or_state_promotion(self):
        result=self.call()
        authority=result["authority"]
        self.assertFalse(authority["runs_tests_or_actions"])
        self.assertFalse(authority["runs_shell_or_edits_repository"])
        self.assertFalse(authority["performs_automatic_calibration"])
        self.assertFalse(authority["approves_fix_or_clears_migration_freeze"])

    def test_route_uses_existing_role_and_exact_fields(self):
        s=Path("server_runtime.py").read_text(encoding="utf-8")
        i=s.index("    def _relational_post(")
        j=s.index("    def ",i+8)
        body=s[i:j]
        self.assertIn("if not self._relational_mutation_allowed():",body)
        self.assertIn('if route == "/api/relational/runtime/repair-command":',body)
        self.assertIn("execute_repair_command(",body)
        self.assertIn('{"command","relation_id","request_id","subsystem","fault_kind",',body)


if __name__=="__main__":
    unittest.main()
