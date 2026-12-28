"""Review an existing redacted fixture envelope without returning its rows."""
import hashlib
import io
import json
from contextlib import redirect_stdout, redirect_stderr
import unittest
from unittest.mock import Mock

import test_pr51_state_export_closure as fixture
from services.system import msc_master_state_export as export


class ExportPreviewTests(unittest.TestCase):
    setUp = fixture.StateExportClosureTests.setUp
    envelope = fixture.StateExportClosureTests.envelope

    def review(self, envelope):
        m = envelope["manifest"]
        return {"scope":m["scope"], "lane":m["lane"], "fields":m["fields"][:],
                "limit":m["limit"], "offset":m["offset"],
                "destination":"local_review_only",
                "export_sha256":hashlib.sha256(export.serialize_export(envelope)).hexdigest()}

    def preview(self, envelope, review):
        return export.preview_existing_export(export.serialize_export(envelope), review)

    def test_native_envelope_exact_review_is_metadata_only(self):
        before = self.path.read_bytes()
        envelope = self.envelope()
        result = self.preview(envelope,self.review(envelope))
        self.assertEqual(result["status"],"reviewed_match")
        self.assertEqual(result["count"],1)
        self.assertEqual(result["fields"],["severity","status"])
        self.assertNotIn("items",result)
        self.assertFalse(result["grant_verified"])
        self.assertFalse(result["delivery_authorized"])
        self.assertFalse(result["delivery_performed"])
        self.assertFalse(result["authenticity_verified"])
        self.assertNotIn(fixture.MARKER,str(result))
        self.assertNotIn(fixture.TOKEN,str(result))
        self.assertEqual(self.path.read_bytes(),before)

    def test_changed_fields_destination_scope_page_hold(self):
        envelope = self.envelope()
        for key,value in (("fields",["status","severity"]),("destination","other"),
                          ("scope","other"),("lane","tasks"),("limit",1),("offset",1)):
            review = self.review(envelope)
            review[key]=value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,"^export_review_mismatch$"):
                self.preview(envelope,review)

    def test_rehashed_changed_content_does_not_inherit_review(self):
        envelope = self.envelope()
        review = self.review(envelope)
        envelope["items"][0]["status"]="closed"
        data=fixture.rehash(envelope)
        with self.assertRaisesRegex(ValueError,"^export_review_mismatch$"):
            export.preview_existing_export(data,review)

    def test_review_cannot_carry_authority_or_arbitrary_metadata(self):
        envelope = self.envelope()
        for key,value in (("grant_verified",True),("grant_digest","0"*64),
                          ("message",fixture.MARKER)):
            review=self.review(envelope)
            review[key]=value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,"^export_review_mismatch$"):
                self.preview(envelope,review)

    def invoke(self, data, argv=()):
        out,err=io.StringIO(),io.StringIO()
        with redirect_stdout(out),redirect_stderr(err):
            result=export.preview_main(list(argv), stream=io.BytesIO(data))
        return result,out.getvalue(),err.getvalue()

    def test_manual_stdin_command_exact_match_and_invalid_input(self):
        e=self.envelope()
        request={"envelope":e,"review":self.review(e)}
        code,out,err=self.invoke(json.dumps(request).encode())
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out)["status"],"reviewed_match")
        self.assertEqual(err,"")
        for raw in (b'{"review":{},"review":{}}',b"["+b"["*5000,b"x"*(export.MAX_BYTES+4097),
                    json.dumps({"envelope":e,"review":{"marker":fixture.MARKER}}).encode()):
            code,out,err=self.invoke(raw)
            self.assertEqual(code,2)
            self.assertEqual(json.loads(out),{"status":"held","reason":"invalid_export_review"})
            self.assertNotIn(fixture.MARKER,out+err)

    def test_manual_argument_denial_no_input_read(self):
        # Invalid argument must not be echoed; parser exits before reading.
        stream=Mock()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as exit:
                export.preview_main([fixture.MARKER], stream=stream)
        self.assertEqual(exit.exception.code,2)
        self.assertNotIn(fixture.MARKER,err.getvalue())
        stream.read.assert_not_called()
