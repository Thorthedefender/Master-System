"""GAP-010 synthetic source inspections; no historical source execution."""
import hashlib
import unittest

from services.migrations.msc_compiled_thor_source_inspection import (
    CAPTURE_SCHEMA, MAX_SOURCE_BYTES, SOURCE_FILENAME, inspect_compiled_thor_source,
)


def capture(payload=b"def run():\n    return 1\n", **kw):
    return dict(schema=CAPTURE_SCHEMA, project_id="project", source_ref="owner-local-copy",
                version_ref=None, filename=SOURCE_FILENAME, raw_bytes=payload,
                expected_sha256=None) | kw


def inspect(payload=b"def run():\n    return 1\n", **kw):
    return inspect_compiled_thor_source(capture=capture(payload, **kw))


class CompiledThorSourceInspectionTests(unittest.TestCase):
    def test_missing_source(self):
        r = inspect_compiled_thor_source()
        self.assertEqual(r["gap_status"], "OPEN_COMPILED_SOURCE_RECOVERY_LIMITATION")
        self.assertEqual(r["inspection_status"], "UNKNOWN_SOURCE_BYTES_NOT_SUPPLIED")
        self.assertIsNone(r["capture"])
        self.assertIsNone(r["static_structure"])

    def test_hash_exact_bytes_and_inventory(self):
        payload = b"import os\r\ndef run():\r\n    return 1\r\n"
        r = inspect(payload)
        self.assertEqual(r["capture"]["supplied_source_sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual(r["capture"]["supplied_source_byte_length"], len(payload))
        self.assertEqual(r["inspection_status"], "STATIC_STRUCTURE_INSPECTED")
        self.assertEqual(r["static_structure"]["top_level_symbols"][0]["name"], "run")
        self.assertEqual(r["static_structure"]["import_references"][0]["module"], "os")

    def test_matching_digest_is_not_authenticity(self):
        payload = b"pass\n"
        r = inspect(payload, expected_sha256=hashlib.sha256(payload).hexdigest())
        self.assertTrue(r["capture"]["digest_claim_matches"])
        for key in ("source_authenticity_verified", "original_byte_identity_verified",
                    "code_level_parity_verified", "orchestration_parity_verified",
                    "security_review_completed", "native_ingest_performed"):
            self.assertFalse(r[key])

    def test_digest_conflict_prevents_inspection(self):
        r = inspect(expected_sha256="a"*64)
        self.assertEqual(r["inspection_status"], "SUPPLIED_DIGEST_CONFLICT")
        self.assertFalse(r["capture"]["digest_claim_matches"])
        self.assertIsNone(r["static_structure"])

    def test_declared_python_encoding(self):
        r = inspect(b"# coding: latin-1\n# caf\xe9\npass\n")
        self.assertEqual(r["inspection_status"], "STATIC_STRUCTURE_INSPECTED")
        self.assertIsNotNone(r["capture"]["detected_python_encoding"])

    def test_invalid_encoding(self):
        r = inspect(b"# coding: not-a-real-codec\npass\n")
        self.assertEqual(r["inspection_status"], "SOURCE_ENCODING_REJECTED")
        self.assertIsNone(r["static_structure"])

    def test_syntax_error_no_structure(self):
        r = inspect(b"def broken(:\n")
        self.assertEqual(r["inspection_status"], "STATIC_SYNTAX_INSPECTION_FAILED")
        self.assertIsNone(r["static_structure"])

    def test_empty_capture_not_inspected(self):
        r = inspect(b"")
        self.assertEqual(r["inspection_status"], "EMPTY_SOURCE_CAPTURE")
        self.assertEqual(r["capture"]["supplied_source_byte_length"], 0)

    def test_never_executes_or_imports_source(self):
        payload = b"import nonexistent_module_gap010\nraise RuntimeError('not executed')\n"
        r = inspect(payload)
        self.assertEqual(r["inspection_status"], "STATIC_STRUCTURE_INSPECTED")
        self.assertFalse(r["source_executed"])
        self.assertFalse(r["source_imported"])

    def test_relative_imports_async_and_classes(self):
        r = inspect(b"from .helper import f\nclass C:\n    pass\nasync def run():\n    f()\n")
        s = r["static_structure"]
        self.assertEqual(s["import_references"][0]["module"], ".helper")
        self.assertEqual(s["class_definition_count"], 1)
        self.assertEqual(s["function_definition_count"], 1)
        self.assertEqual(s["call_expression_count"], 1)

    def test_no_raw_content_or_string_literals_in_result(self):
        r = inspect(b"secret = 'private-test-literal'\n")
        self.assertNotIn("raw_bytes", r["capture"])
        self.assertNotIn("private-test-literal", str(r))

    def test_malformed_capture_rejected(self):
        for item in (capture(filename="other.py"), capture(expected_sha256="bad"),
                     capture(project_id=""), capture(extra="not allowed"),
                     capture(payload="text"), capture(version_ref=3)):
            with self.subTest(item=item), self.assertRaises(ValueError):
                inspect_compiled_thor_source(capture=item)

    def test_size_bound(self):
        with self.assertRaises(ValueError):
            inspect(b"x" * (MAX_SOURCE_BYTES + 1))
