"""Manual dependency review only; fixed source files and synthetic text."""
import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
from scripts import pr51_dependency_review as review


class DependencyReviewTests(unittest.TestCase):
    def test_actual_hash_locked_source_still_holds_provenance(self):
        result=review.dependency_review()
        self.assertEqual(result["status"],"held")
        self.assertEqual([(r["lane"],r["reason"]) for r in result["lanes"]],
                         [("connector","artifact_identity_and_provenance_unverified"),("ingest","artifact_identity_and_provenance_unverified")])
        self.assertTrue(all(r["source_review_pin_matched"] for r in result["lanes"]))
        self.assertEqual([r["declarations"]["exact_with_declared_hash"] for r in result["lanes"]],[3,2])
        self.assertTrue(all(r["declarations"]["version_ranges"]==0 and r["declarations"]["exact_without_artifact_hash"]==0 for r in result["lanes"]))
        self.assertFalse(result["candidate_artifact_verified"])
        self.assertFalse(result["owner_approved_dependency_identity"])
        self.assertFalse(result["activation_authorized"])

    def test_changed_bytes_do_not_inherit_old_review(self):
        original=review._read_source
        with patch.object(review,"_read_source",side_effect=lambda lane: b"synthetic-marker" if lane=="connector" else original(lane)):
            result=review.dependency_review()
        self.assertEqual(result["lanes"][0]["reason"],"source_review_pin_mismatch")
        self.assertIsNone(result["lanes"][0]["declarations"])
        self.assertNotIn("synthetic-marker",json.dumps(result))
        self.assertTrue(result["lanes"][1]["source_review_pin_matched"])

    def test_missing_source_does_not_hide_other_lane(self):
        original=review._read_source
        def read(lane):
            if lane=="ingest":
                raise OSError("private-synthetic-marker")
            return original(lane)
        with patch.object(review,"_read_source",side_effect=read):
            result=review.dependency_review()
        self.assertEqual(result["lanes"][1]["reason"],"source_unavailable")
        self.assertNotIn("private-synthetic-marker",json.dumps(result))
        self.assertTrue(result["lanes"][0]["source_review_pin_matched"])

    def test_narrow_parser_categorizes_only_declared_pins(self):
        value=b"one>=4,<5\ntwo==1.2\nthree==4.5.1 --hash=sha256:"+b"a"*64+b"\n"
        self.assertEqual(review._declarations(value),
            {"version_ranges":1,"exact_without_artifact_hash":1,"exact_with_declared_hash":1})

    def test_unsupported_duplicate_and_oversize_declarations_hold(self):
        for raw in (b"",b"--index-url synthetic-marker",b"a==1\nA==2",b"a==1; arbitrary marker",
                    b"a==1 --hash=sha256:short",b"x"*20000):
            with self.subTest(length=len(raw)):
                self.assertIsNone(review._declarations(raw))

    def test_command_is_held_and_accepts_no_external_path(self):
        out=io.StringIO()
        with redirect_stdout(out):
            code=review.main([])
        self.assertEqual(code,2)
        self.assertEqual(json.loads(out.getvalue())["status"],"held")
        with patch.object(review,"dependency_review") as run, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                review.main(["--path","synthetic"])
            run.assert_not_called()
