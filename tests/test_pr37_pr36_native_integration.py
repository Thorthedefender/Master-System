import io
import json
import tempfile
import unittest
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from services.identity import msc_identity_enrollment_api as adapter
from services.system.msc_master_pr36_integration import integration_report


class IntegrationMapTests(unittest.TestCase):
    def test_native_source_anchors_distinct_from_execution(self):
        root=Path(__file__).resolve().parents[1]
        report=integration_report(root,"server_runtime")
        self.assertEqual(report["source_gaps"],0)
        self.assertEqual(len(report["items"]),5)
        self.assertTrue(report["native_get_source_anchor"])
        self.assertFalse(report["automatic_coordinator_worker_verified"])
        self.assertTrue(all(r["wired_profile"] and not r["live_invocation_verified"] for r in report["items"]))
        self.assertFalse(any(r["wired_profile"] for r in integration_report(root,"server")["items"]))

    def test_missing_source_never_claims_native_wiring(self):
        with tempfile.TemporaryDirectory() as tmp:
            report=integration_report(tmp,"server_runtime")
            self.assertEqual(report["source_gaps"],5)
            self.assertFalse(any(r["wired_profile"] for r in report["items"]))

    def handler(self):
        class Handler:
            def json(self,status,payload):
                return status,payload
        h=Handler()
        raw=json.dumps({"project":"fixture","manifest":{}}).encode()
        h.rfile=io.BytesIO(raw)
        h.headers=Message()
        h.headers["Authorization"]="Bearer "+"x"*40
        h.headers["Content-Type"]="application/json"
        h.headers["Content-Length"]=str(len(raw))
        return h

    def test_real_adapter_routes_to_coordinator_after_scope(self):
        h=self.handler()
        store=object()
        scope=object()
        with patch.object(adapter.technical_runs,"authorize",return_value=scope) as auth,patch.object(adapter.technical_runs,"plan",return_value={"preview":True}) as op:
            status,result=adapter.post(h,store,adapter.PREFIX+"runs/plan")
            self.assertEqual(status,200)
            auth.assert_called_once_with(h.headers["Authorization"],"fixture")
            op.assert_called_once_with(store,scope,{"manifest":{}},h.headers["Authorization"])

    def test_duplicate_auth_and_framing_held_before_read(self):
        for key in ("Authorization","Content-Length","Content-Type","Transfer-Encoding"):
            h=self.handler()
            h.headers[key]="chunked" if key=="Transfer-Encoding" else h.headers[key]
            with patch.object(adapter.technical_runs,"plan") as op:
                status,_=adapter.post(h,object(),adapter.PREFIX+"runs/plan")
                self.assertIn(status,(400,403))
                self.assertEqual(h.rfile.tell(),0)
                op.assert_not_called()

    def test_native_scope_denial_no_operation(self):
        h=self.handler()
        with patch.object(adapter.technical_runs,"authorize",side_effect=PermissionError),patch.object(adapter.technical_runs,"plan") as op:
            self.assertEqual(adapter.post(h,object(),adapter.PREFIX+"runs/plan")[0],403)
            op.assert_not_called()
