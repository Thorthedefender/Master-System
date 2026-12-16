"""GAP-006 indexed artifact and raw-byte reconciliation fixtures."""
import hashlib
import unittest
from services.migrations.msc_indexed_artifact_byte_reconciliation import (
    CAPTURE_SCHEMA, MAX_CAPTURE_BYTES, reconcile_indexed_artifact,
)


def capture(role, **kw):
    return dict(schema=CAPTURE_SCHEMA, role=role, project_id="project",
                source_namespace="source-index", logical_source_id="artifact",
                version_ref="v1", source_ref="owner-local-capture") | kw


def indexed(**kw):
    return capture("INDEXED_TEXT", text="hello", text_scope="FULL_TEXT_CLAIM") | kw


def raw(**kw):
    return capture("RAW_ARTIFACT", raw_bytes=b"hello", format_claim="PLAIN_TEXT",
                   encoding_claim="utf-8") | kw


def compare(i=None, r=None):
    return reconcile_indexed_artifact(indexed_capture=i, raw_capture=r)


class IndexedArtifactTests(unittest.TestCase):
    def test_no_captures(self):
        result = compare()
        self.assertEqual(result["gap_status"], "OPEN_INDEXED_ARTIFACT_BYTE_LIMITATION")
        self.assertEqual(result["comparison_status"], "UNKNOWN_MISSING_COMPARABLE_CAPTURE")
        self.assertFalse(result["supplied_raw_bytes_hashed"])

    def test_index_only(self):
        result = compare(indexed())
        self.assertEqual(result["comparison_status"], "UNKNOWN_MISSING_COMPARABLE_CAPTURE")
        self.assertIsNone(result["raw_capture"])
        self.assertEqual(result["indexed_capture"]["supplied_indexed_utf8_byte_length"], 5)

    def test_raw_only_hashes_supplied_bytes(self):
        result = compare(r=raw(raw_bytes=b"\x00\xff", format_claim="OTHER_OR_UNKNOWN",
                               encoding_claim=None))
        self.assertEqual(result["raw_capture"]["supplied_raw_sha256"],
                         hashlib.sha256(b"\x00\xff").hexdigest())
        self.assertEqual(result["raw_capture"]["supplied_raw_byte_length"], 2)
        self.assertTrue(result["supplied_raw_bytes_hashed"])
        self.assertEqual(result["comparison_status"], "UNKNOWN_MISSING_COMPARABLE_CAPTURE")

    def test_match_not_archival_parity(self):
        result = compare(indexed(), raw())
        self.assertEqual(result["comparison_status"], "SUPPLIED_FULL_TEXT_CLAIMS_MATCH")
        for key in ("source_identity_verified", "source_version_verified",
                    "source_authenticity_verified", "original_byte_identity_verified",
                    "original_metadata_verified", "original_encoding_verified",
                    "indexed_text_completeness_verified", "byte_archival_parity_verified",
                    "native_ingest_performed"):
            self.assertFalse(result[key])
        self.assertNotIn("text", result["indexed_capture"])
        self.assertNotIn("raw_bytes", result["raw_capture"])

    def test_encoding_distinguishes_raw_and_decoded_hash(self):
        payload = "hello".encode("utf-16-le")
        result = compare(indexed(), raw(raw_bytes=payload, encoding_claim="utf-16-le"))
        self.assertEqual(result["comparison_status"], "SUPPLIED_FULL_TEXT_CLAIMS_MATCH")
        self.assertNotEqual(result["raw_capture"]["supplied_raw_sha256"],
                            result["decoded_text_utf8_sha256"])
        self.assertEqual(result["decoded_text_utf8_sha256"],
                         result["indexed_capture"]["supplied_indexed_utf8_sha256"])

    def test_no_newline_or_unicode_normalization(self):
        for a, b in (("a\nb", b"a\r\nb"), ("é", "e\u0301".encode("utf-8"))):
            self.assertEqual(compare(indexed(text=a), raw(raw_bytes=b))["comparison_status"],
                             "SUPPLIED_FULL_TEXT_CLAIMS_DIFFER")

    def test_excerpt_found_not_full_match(self):
        result = compare(indexed(text="ell", text_scope="EXCERPT"), raw())
        self.assertEqual(result["comparison_status"], "EXCERPT_FOUND_IN_DECODED_TEXT")
        self.assertFalse(result["indexed_text_completeness_verified"])

    def test_excerpt_not_found(self):
        self.assertEqual(compare(indexed(text="missing", text_scope="EXCERPT"), raw())["comparison_status"],
                         "EXCERPT_NOT_FOUND_IN_DECODED_TEXT")

    def test_unknown_version(self):
        self.assertEqual(compare(indexed(version_ref=None), raw())["comparison_status"],
                         "UNKNOWN_SOURCE_VERSION")

    def test_different_version(self):
        self.assertEqual(compare(indexed(), raw(version_ref="v2"))["comparison_status"],
                         "SOURCE_VERSION_CLAIMS_DIFFER")

    def test_cross_source_rejected(self):
        for key in ("project_id", "source_namespace", "logical_source_id"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare(indexed(), raw(**{key: "other"}))

    def test_unsupported_format(self):
        self.assertEqual(compare(indexed(), raw(format_claim="OTHER_OR_UNKNOWN",
                                                encoding_claim=None))["comparison_status"],
                         "UNSUPPORTED_OR_UNKNOWN_FORMAT")

    def test_unknown_encoding(self):
        self.assertEqual(compare(indexed(), raw(encoding_claim=None))["comparison_status"],
                         "UNKNOWN_TEXT_ENCODING")

    def test_strict_decode_failure(self):
        result = compare(indexed(), raw(raw_bytes=b"\xff"))
        self.assertEqual(result["comparison_status"], "STRICT_TEXT_DECODING_FAILED")
        self.assertIsNone(result["decoded_text_utf8_sha256"])
        self.assertTrue(result["supplied_raw_bytes_hashed"])

    def test_empty_full_text_valid_but_empty_excerpt_invalid(self):
        self.assertEqual(compare(indexed(text=""), raw(raw_bytes=b""))["comparison_status"],
                         "SUPPLIED_FULL_TEXT_CLAIMS_MATCH")
        with self.assertRaises(ValueError):
            compare(indexed(text="", text_scope="EXCERPT"), raw())

    def test_malformed_captures_rejected(self):
        for i in (indexed(text=2), indexed(text_scope="UNKNOWN"),
                  indexed(text="\ud800"), indexed(extra="not allowed")):
            with self.assertRaises(ValueError):
                compare(i, raw())
        for r in (raw(raw_bytes="hello"), raw(encoding_claim="guess"),
                  raw(format_claim="OTHER_OR_UNKNOWN"), raw(role="INDEXED_TEXT")):
            with self.assertRaises(ValueError):
                compare(indexed(), r)

    def test_size_bound(self):
        with self.assertRaises(ValueError):
            compare(r=raw(raw_bytes=b"x" * (MAX_CAPTURE_BYTES + 1)))
        with self.assertRaises(ValueError):
            compare(indexed(text="é" * (MAX_CAPTURE_BYTES // 2 + 1)))
