import io
import unittest
from email.message import Message
from unittest.mock import patch
from services.system.msc_master_lab_request import request_http
from test_pr37_master_lab_request import fixture,encode,HEADER,ENV

class LabPreviewFramingTests(unittest.TestCase):
    def handler(self):
        class Handler:
            def __init__(self):
                raw=encode(fixture());self.rfile=io.BytesIO(raw)
                self.headers=Message()
                self.headers["Authorization"]=HEADER
                self.headers["Content-Type"]="application/json"
                self.headers["Content-Length"]=str(len(raw))
            def json(self,status,payload):return status,payload
        return Handler()
    def test_ambiguous_representation_rejected_before_body(self):
        with patch.dict("os.environ",ENV,clear=True):
            for key,value in (("Content-Type","application/json"),("Content-Encoding","identity")):
                with self.subTest(header=key):
                    h=self.handler();h.headers[key]=value
                    status,_=request_http(h,"")
                    self.assertEqual(status,400)
                    self.assertEqual(h.rfile.tell(),0)
    def test_normal_preview_still_nonexecuting(self):
        with patch.dict("os.environ",ENV,clear=True):
            status,result=request_http(self.handler(),"")
        self.assertEqual(status,200)
        for key in ("dispatch_performed","runtime_available","persisted","grants_authority"):
            self.assertFalse(result[key])
