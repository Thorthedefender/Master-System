"""Only supplied disposable metadata; no records selected or stores opened."""
import copy
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from services.storage.msc_retention_preview import preview, digest, main, MAX_INPUT, MAX_ROWS

def fixture():
    policy = {"scope_sha256": "a"*64, "review_epoch": 1000, "minimum_age_seconds": 100}
    row = {"scope_sha256": "a"*64, "record_sha256": "b"*64,
           "provenance_sha256": "c"*64, "retired_epoch": 900, "hold_state": "clear"}
    return pin({"policy": policy, "records": [row]})

def pin(request):
    request.update(expected_policy_sha256=digest(request["policy"]),
                   expected_records_sha256=digest(request["records"]))
    return request

class RetentionPreviewTests(unittest.TestCase):
    def assert_nonselecting(self, report):
        self.assertIsNone(report["selection"])
        for key in ("owner_policy_verified", "source_provenance_verified",
                    "hold_clearance_verified", "deletion_authorized", "archival_authorized", "writes_performed"):
            self.assertFalse(report[key])

    def test_exact_boundary_held_and_recent_metadata_counts(self):
        r = fixture()
        row = r["records"][0]
        r["records"] += [dict(row, record_sha256="d"*64, hold_state="held", retired_epoch=0),
                         dict(row, record_sha256="e"*64, retired_epoch=901)]
        pin(r)
        original = copy.deepcopy(r)
        report = preview(r)
        self.assertEqual(report["status"], "review_only")
        self.assertEqual(report["metadata_counts"], {"reviewed":3, "declared_held":1, "too_recent":1, "declared_rule_match":1})
        self.assertEqual(r, original)
        self.assert_nonselecting(report)
        self.assertNotIn("b"*64, json.dumps(report))

    def test_unknown_hold_blocks_entire_inventory(self):
        r = fixture()
        r["records"].append(dict(r["records"][0], record_sha256="d"*64, hold_state="unknown"))
        report = preview(pin(r))
        self.assertEqual(report["reason"], "unknown_hold")
        self.assertIsNone(report["metadata_counts"])
        self.assert_nonselecting(report)

    def test_missing_provenance_and_bad_metadata_held(self):
        for k,v in (("provenance_sha256",None),("hold_state",None),("retired_epoch",True),
                    ("retired_epoch",1001),("payload","private marker")):
            with self.subTest(k=k,v=v):
                r=fixture()
                r["records"][0][k]=v
                report=preview(pin(r))
                self.assertEqual(report["reason"], "invalid_record_metadata")
                self.assertNotIn("private marker", json.dumps(report))
                self.assert_nonselecting(report)
        r=fixture()
        del r["records"][0]["provenance_sha256"]
        self.assertEqual(preview(pin(r))["reason"],"invalid_record_metadata")

    def test_scope_duplicate_and_inventory_limit(self):
        r=fixture()
        r["records"][0]["scope_sha256"]="f"*64
        self.assertEqual(preview(pin(r))["reason"], "scope_mismatch")
        r=fixture()
        r["records"]*=2
        self.assertEqual(preview(pin(r))["reason"], "duplicate_record")
        r=fixture()
        r["records"]*=MAX_ROWS+1
        self.assertEqual(preview(pin(r))["reason"],"invalid_record_inventory")

    def test_changed_policy_or_inventory_holds(self):
        for field in ("policy","records"):
            r=fixture()
            if field=="policy":
                r[field]["minimum_age_seconds"]=101
            else:
                r[field][0]["hold_state"]="held"
            report=preview(r)
            self.assertEqual(report["reason"], "review_pin_mismatch")
            self.assertIsNone(report["metadata_counts"])
            self.assert_nonselecting(report)
        for age in (0,True,1001):
            r=fixture()
            r["policy"]["minimum_age_seconds"]=age
            self.assertEqual(preview(pin(r))["reason"],"invalid_policy_metadata")

    def test_manual_input_entrypoint_bounded_duplicate_and_invalid_json(self):
        for data,code in ((json.dumps(fixture()).encode(),0),
                          (b'{"policy":{},"policy":{}}',2),(b"x"*(MAX_INPUT+1),2),(b"[[",2)):
            out=io.StringIO()
            with patch("sys.stdin",io.TextIOWrapper(io.BytesIO(data))),redirect_stdout(out):
                self.assertEqual(main(),code)
            self.assert_nonselecting(json.loads(out.getvalue()))
