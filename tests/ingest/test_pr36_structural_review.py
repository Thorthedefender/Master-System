import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.ingest.msc_ingest_structural_safety import decode_text, csv_structure, binary_metadata
from services.ingest.msc_ingest_content_analysis import analyze_content
from services.ingest.msc_ingest_classifier import classify_artifact, apply_analysis_guard
from services.ingest.msc_ingest_duplicate_review import duplicate_review_context


class StructuralReviewTests(unittest.TestCase):
    def test_unicode_and_invalid_text(self):
        for raw in (b"hello", "hello".encode("utf-16"), "hello".encode("utf-32"),
                    "hello".encode("utf-8-sig")):
            text, receipt = decode_text(raw)
            self.assertEqual(text, "hello")
            self.assertTrue(receipt["structured_parse_allowed"])
        text, receipt = decode_text(b"hello\xe2\x82", complete=False)
        self.assertEqual(text, "hello")
        self.assertTrue(receipt["structured_parse_allowed"])
        for raw in (b"\xffinvalid", b"abc\x00"):
            text, receipt = decode_text(raw)
            self.assertIsNone(text)
            self.assertFalse(receipt["structured_parse_allowed"])
            self.assertTrue(receipt["recoverable"])

    def test_csv_structure_and_json_integration(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sample.csv"
            path.write_text('name,value\n"fixture, name",123\n', encoding="utf-8")
            result = analyze_content(path, relative_path=path.name, media_type="text/csv")
            self.assertEqual(result["status"], "parsed")
            self.assertEqual(result["structure"]["rows"], 2)
            self.assertEqual(result["person_candidates"], [])
            self.assertNotIn("fixture, name", json.dumps(result))
            path = Path(td) / "sample.json"
            path.write_bytes('{"count": 3}'.encode("utf-16"))
            result = analyze_content(path, relative_path=path.name, media_type="application/json")
            self.assertEqual(result["status"], "parsed")
            self.assertEqual(result["person_candidates"], [])
            path.write_bytes(b'{"count": "\xff"}')
            result = analyze_content(path, relative_path=path.name, media_type="application/json")
            self.assertEqual(result["status"], "decode_failed")
            self.assertFalse(result["text_decoding"]["structured_parse_allowed"])
        self.assertEqual(csv_structure("a,b\nc\n")["ragged_rows"], 1)
        self.assertTrue(csv_structure("a\n" * 10001)["truncated"])

    def test_parse_failures_never_auto_stage(self):
        c = classify_artifact("people/fixture/growth.json")
        self.assertEqual(c.disposition, "AUTO_STAGE")
        for status in ("decode_failed", "parse_failed_profiled", "analysis_failed"):
            result = apply_analysis_guard(c, {"status": status})
            self.assertEqual(result.disposition, "REVIEW_REQUIRED")
            self.assertEqual(result.receipt()["reason_code"], "content_analysis_failed")
        protected = classify_artifact("calibration.json")
        self.assertEqual(apply_analysis_guard(protected, {"status": "decode_failed"}), protected)

    def test_binary_metadata_is_bounded(self):
        receipt = binary_metadata("private/name.PNG", "IMAGE/PNG", 42,
            {"condition": "signature_consistent", "signature_family": "png"}, "image")
        self.assertEqual(receipt["extension"], ".png")
        self.assertEqual(receipt["size_bytes"], 42)
        self.assertFalse(receipt["identity_or_location_inferred"])
        self.assertNotIn("private", json.dumps(receipt))
        self.assertIsNone(binary_metadata("a.txt", "text/plain", 1, {}, "text"))

    def test_neutral_is_review_only(self):
        result = classify_artifact("generic.txt", hints={"domain": "archive"})
        self.assertEqual(result.proposed_route, "review/neutral")
        self.assertEqual(result.routing_status, "neutral_unassigned")
        self.assertEqual(result.disposition, "REVIEW_REQUIRED")
        self.assertIsNone(result.person_ref)
        protected = classify_artifact("calibration.json", hints={"domain": "archive"})
        self.assertNotEqual(protected.proposed_route, "review/neutral")
        self.assertEqual(protected.disposition, "REVIEW_REQUIRED")
        self.assertEqual(classify_artifact("opaque.bin").disposition, "QUARANTINE")

    def test_duplicate_context_keeps_individual_occurrences(self):
        with sqlite3.connect(":memory:") as conn:
            conn.executescript("""
                CREATE TABLE artifacts(id,job_id,sha256,size_bytes,media_type,artifact_type,reason,
                    metadata_json,status,disposition,proposed_route,domain,person_ref);
                CREATE TABLE artifact_people(artifact_id);
                CREATE TABLE artifact_decisions(artifact_id);
            """)
            metadata = json.dumps({"route_trace": {"routing_status": "neutral_unassigned",
                                                   "observed_domain_codes": [],
                                                   "format_condition": "not_verified"},
                                   "content_analysis": {"status": "profiled"}})
            for ident, job in (("a", "j"), ("b", "j"), ("c", "other")):
                conn.execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ident, job, "a"*64, 5, "text/plain", "unknown_artifact", "same", metadata,
                     "STAGED", "REVIEW_REQUIRED", "review/neutral", "archive", None))
            result = duplicate_review_context(conn, "a")
            self.assertEqual(result["member_artifact_ids"], ["a", "b"])
            self.assertEqual(result, duplicate_review_context(conn, "b"))
            self.assertTrue(result["individual_decisions_required"])
            self.assertIsNone(duplicate_review_context(conn, "c"))
            conn.execute("INSERT INTO artifact_decisions VALUES('b')")
            self.assertIsNone(duplicate_review_context(conn, "a"))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0], 3)


if __name__ == "__main__":
    unittest.main()
