import sys
import tempfile
import unittest
import hashlib
from pathlib import Path
from unittest.mock import patch
from collections import namedtuple

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_integrity import inspect_source, storage_preflight, SourceIntegrityError


class SourceIntegrityTests(unittest.TestCase):
    def test_capacity_combines_targets_and_permissions(self):
        usage=namedtuple("Usage","total used free")(1000,900,100)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with patch("msc_ingest_integrity.shutil.disk_usage",return_value=usage):
                result=storage_preflight([("stage",root,50),("archive",root,50)],margin=1.1)
                self.assertFalse(result["sufficient"])
                self.assertEqual(result["filesystems"][0]["required_bytes"],100)
                with patch("msc_ingest_integrity.os.access",return_value=False):
                    result=storage_preflight([("stage",root,1)])
                    self.assertEqual(result["blockers"][0]["code"],"target_not_writable")

    def test_missing_changed_and_bounded_delivery(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            path=root/"fixture.bin"
            raw=b"fixture"
            digest=hashlib.sha256(raw).hexdigest()
            with self.assertRaisesRegex(SourceIntegrityError,"staged_file_missing"):
                inspect_source(path,digest)
            self.assertFalse(path.exists())
            path.write_bytes(raw)
            receipt,captured=inspect_source(path,digest,expected_size=len(raw),root=root,capture_limit=20)
            self.assertEqual(captured,raw)
            self.assertEqual(receipt["status"],"verified")
            with self.assertRaisesRegex(SourceIntegrityError,"inline_size_limit"):
                inspect_source(path,digest,capture_limit=2)
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(SourceIntegrityError,"source_checksum_mismatch"):
                inspect_source(path,digest,expected_size=len(raw),root=root)
            alias=root/"alias"
            alias.symlink_to(path)
            with self.assertRaisesRegex(SourceIntegrityError,"unsafe_staged_path"):
                inspect_source(alias,digest)


if __name__=="__main__":
    unittest.main()
