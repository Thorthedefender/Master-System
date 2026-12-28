import io
import unittest
from email.message import Message
from unittest.mock import patch
from services.system.msc_master_lab_result import result_http
from test_pr37_master_lab_result import fixture,wire,HEADER,ENV

class LabResultFramingTests(unittest.TestCase):
    def handler(self):
        class Handler:
            def __init__(self):
                raw=wire(fixture());self.rfile=io.BytesIO(raw)
                self.headers=Message()
                self.headers["Authorization"]=HEADER
                self.headers["Content-Type"]="application/json"
                self.headers["Content-Length"]=str(len(raw))
            def json(self,status,payload):return status,payload
        return Handler()
    def test_ambiguous_result_representation_held_before_body(self):
        with patch.dict("os.environ",ENV,clear=True):
            for key,value in (("Content-Type","application/json"),("Content-Encoding","identity")):
                with self.subTest(header=key):
                    h=self.handler();h.headers[key]=value
                    status,_=result_http(h,"")
                    self.assertEqual(status,400)
                    self.assertEqual(h.rfile.tell(),0)
    def test_valid_integrity_claim_remains_non_authorizing(self):
        with patch.dict("os.environ",ENV,clear=True):
            status,result=result_http(self.handler(),"")
        self.assertEqual(status,200)
        self.assertTrue(result["integrity_matches"])
        for key in ("producer_authenticated","dispatch_receipt_verified","execution_verified",
                    "approved","promotion_allowed","code_applied","configuration_changed","persisted","grants_authority"):
            self.assertFalse(result[key])
