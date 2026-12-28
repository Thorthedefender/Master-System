"""PR37-257: strict size metadata for the existing read-only verifier."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_integrity import inspect_source, SourceIntegrityError

class SourceIntegrityMetadataTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="msc-integrity-fixture-")
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.path=self.root/"fixture.bin"
        self.raw=b"synthetic data"
        self.path.write_bytes(self.raw)
        self.digest=hashlib.sha256(self.raw).hexdigest()

    def test_invalid_declared_sizes_held_before_file_lookup(self):
        for size in (True, float(len(self.raw)), str(len(self.raw)), -1):
            with self.subTest(size=size), patch("msc_ingest_integrity.Path") as path:
                with self.assertRaisesRegex(SourceIntegrityError,"invalid_expected_size"):
                    inspect_source(self.path,self.digest,expected_size=size)
                path.assert_not_called()

    def test_invalid_capture_limits_held_before_file_lookup(self):
        for limit in (True, 1.5, "20", -1, float("nan")):
            with self.subTest(limit=limit), patch("msc_ingest_integrity.Path") as path:
                with self.assertRaisesRegex(SourceIntegrityError,"invalid_capture_limit"):
                    inspect_source(self.path,self.digest,capture_limit=limit)
                path.assert_not_called()

    def test_exact_nonnegative_integer_bound_and_zero_byte_source(self):
        receipt,data=inspect_source(self.path,self.digest,expected_size=len(self.raw),
                                    root=self.root,capture_limit=len(self.raw))
        self.assertEqual(receipt["size_bytes"],len(self.raw))
        self.assertEqual(data,self.raw)
        self.assertEqual(inspect_source(self.path,self.digest,expected_size=len(self.raw))[1],None)
        with self.assertRaisesRegex(SourceIntegrityError,"inline_size_limit"):
            inspect_source(self.path,self.digest,capture_limit=0)
        self.path.write_bytes(b"")
        receipt,data=inspect_source(self.path,hashlib.sha256(b"").hexdigest(),expected_size=0,capture_limit=0)
        self.assertEqual(receipt["size_bytes"],0)
        self.assertEqual(data,b"")

    def test_incorrect_valid_integer_size_is_not_coerced(self):
        with self.assertRaisesRegex(SourceIntegrityError,"source_size_mismatch"):
            inspect_source(self.path,self.digest,expected_size=len(self.raw)+1)
        self.assertEqual(self.path.read_bytes(),self.raw)
