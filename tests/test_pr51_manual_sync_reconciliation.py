import copy
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from services.sync.msc_sync_reconciliation import preview,main,MAX_INPUT,MAX_REVISION

def fixture():
    base={"scope_sha256":"a"*64,"record_sha256":"b"*64,"revision":5,"content_sha256":"c"*64}
    side=dict(base,parent_revision=5,parent_content_sha256="c"*64)
    return {"baseline":base,"local":dict(side),"incoming":dict(side),
            "expected_scope_sha256":"a"*64,"expected_record_sha256":"b"*64}

class ManualReconciliationTests(unittest.TestCase):
    def assert_nonselecting(self,r):
        self.assertIsNone(r["selected_side"])
        self.assertFalse(r["writes_performed"])
        self.assertFalse(r["resolution_authorized"])
        self.assertFalse(r["source_provenance_verified"])

    def test_equal_metadata_no_selection(self):
        request=fixture()
        r=preview(request)
        self.assertEqual(r["status"],"unchanged_metadata")
        self.assert_nonselecting(r)

    def test_two_distinct_descendants_preserved_as_conflict(self):
        request=fixture()
        request["local"].update(revision=6,content_sha256="d"*64)
        request["incoming"].update(revision=6,content_sha256="e"*64)
        original=copy.deepcopy(request)
        r=preview(request)
        self.assertEqual(r["status"],"conflict_held")
        self.assertEqual(r["alternatives"]["local"]["content_sha256"],"d"*64)
        self.assertEqual(r["alternatives"]["incoming"]["content_sha256"],"e"*64)
        self.assertEqual(request,original)
        self.assert_nonselecting(r)

    def test_one_sided_change_requires_review_not_newest_wins(self):
        for side in ("incoming","local"):
            request=fixture()
            request[side].update(revision=6,content_sha256="d"*64)
            r=preview(request)
            self.assertEqual(r["reason"],"one_side_descendant")
            self.assert_nonselecting(r)

    def test_equal_descendants_still_require_review(self):
        request=fixture()
        for side in ("incoming","local"):
            request[side].update(revision=6,content_sha256="d"*64)
        r=preview(request)
        self.assertEqual(r["reason"],"matching_descendant_metadata")
        self.assert_nonselecting(r)

    def test_conflicting_scope_or_record_not_disclosed(self):
        for key in ("scope_sha256","record_sha256"):
            request=fixture()
            request["incoming"][key]="f"*64
            r=preview(request)
            self.assertEqual(r["reason"],"scope_or_record_mismatch")
            self.assertNotIn("f"*64,json.dumps(r))
            self.assertNotIn("alternatives",r)

    def test_same_revision_different_content_held(self):
        request=fixture()
        request["incoming"]["content_sha256"]="d"*64
        r=preview(request)
        self.assertEqual(r["reason"],"same_revision_content_conflict")
        self.assertEqual(r["status"],"conflict_held")
        self.assertEqual(r["alternatives"]["incoming"]["content_sha256"],"d"*64)
        self.assert_nonselecting(r)

    def test_stale_or_nonadjacent_and_wrong_parent_held(self):
        for rev in (4,7,MAX_REVISION):
            request=fixture()
            request["local"]["revision"]=rev
            self.assertEqual(preview(request)["reason"],"nonadjacent_or_stale_revision")
        request=fixture()
        request["incoming"].update(revision=6,parent_content_sha256="d"*64)
        self.assertEqual(preview(request)["reason"],"common_baseline_not_confirmed")

    def test_invalid_values_and_payload_fields_rejected(self):
        for field,value in (("revision",True),("revision",-1),("revision",MAX_REVISION+1),
                            ("content_sha256","unreviewed-content"),("body","raw-marker")):
            request=fixture()
            request["local"][field]=value
            r=preview(request)
            self.assertEqual(r["reason"],"invalid_revision_metadata")
            self.assertNotIn("raw-marker",json.dumps(r))
            self.assertNotIn("unreviewed-content",json.dumps(r))

    def test_manual_entrypoint_and_bounded_invalid_json(self):
        request=fixture()
        for raw,code in ((json.dumps(request).encode(),0),
                         (b'{"baseline":{},"baseline":{}}',2),
                         (b"x"*(MAX_INPUT+1),2),
                         (b"[[",2)):
            out=io.StringIO()
            with patch("sys.stdin",io.TextIOWrapper(io.BytesIO(raw))),redirect_stdout(out):
                self.assertEqual(main(),code)
            self.assert_nonselecting(json.loads(out.getvalue()))

    def test_wrong_parent_never_emits_alternatives_even_when_other_side_conflicts(self):
        request=fixture()
        request["local"]["content_sha256"]="d"*64
        request["incoming"]["parent_revision"]=4
        r=preview(request)
        self.assertEqual(r["reason"],"common_baseline_not_confirmed")
        self.assertNotIn("alternatives",r)
