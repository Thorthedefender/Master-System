"""PR37-385 exact independently reviewed archive evidence and held copy path."""
from contextlib import closing
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from services.backups import msc_backup_review_cli as cli


def sha(value):
    return hashlib.sha256(value).hexdigest()


class BackupVerifiedReceiptTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.archive=self.root/"fixture.tar.gz"
        self.manifest=self.root/"review.json"
        with closing(sqlite3.connect(":memory:")) as c,c:
            c.execute("CREATE TABLE fixture(value TEXT)")
            c.execute("INSERT INTO fixture VALUES('synthetic fixture')")
            self.data=c.serialize()
        self.make_archive(self.data)

    def make_archive(self,data):
        with tarfile.open(self.archive,"w:gz") as bundle:
            if data is not None:
                member=tarfile.TarInfo("fixture/master/master.db")
                member.size=len(data)
                bundle.addfile(member,io.BytesIO(data))
            else:
                member=tarfile.TarInfo("fixture/other/inert.txt")
                member.size=1
                bundle.addfile(member,io.BytesIO(b"x"))
        self.archive_pin=sha(self.archive.read_bytes())

    def invoke(self,mode,*options,archive_pin=None):
        args=[mode,"--archive",str(self.archive),"--archive-sha256",archive_pin or self.archive_pin,
              "--root","fixture","--profile","server",*options]
        out=io.StringIO()
        code=cli.main(args,stdout=out)
        return code,out.getvalue().encode()

    def prepare(self):
        code,raw=self.invoke("prepare")
        self.assertEqual(code,0)
        self.manifest.write_bytes(raw)
        return sha(raw)

    def verify(self,pin,*options,archive_pin=None):
        code,raw=self.invoke("verify","--manifest",str(self.manifest),"--manifest-sha256",pin,
                             *options,archive_pin=archive_pin)
        return code,json.loads(raw)

    def test_success_binds_exact_independent_pins_and_complete_store_inventory(self):
        reviewed=self.prepare()
        code,report=self.verify(reviewed,"--sqlite-integrity")
        self.assertEqual(code,0)
        evidence=report["verified_byte_evidence"]
        manifest=json.loads(self.manifest.read_bytes())
        self.assertEqual(evidence["archive_sha256"],self.archive_pin)
        self.assertEqual(evidence["reviewed_manifest_sha256"],reviewed)
        self.assertEqual(evidence["store_manifest_sha256"],sha(cli._canonical(manifest["store_bytes"])))
        self.assertEqual(evidence["checked_store_count"],1)
        self.assertFalse(evidence["authenticity_verified"])
        self.assertFalse(evidence["restore_authorized"])
        self.assertEqual(report["sqlite_integrity"]["status"],"passed")

    def test_changed_archive_bytes_held_before_memory_copy(self):
        pin=self.prepare()
        original=self.archive_pin
        self.make_archive(self.data[:-1]+bytes([self.data[-1]^1]))
        changed=self.archive.read_bytes()
        with patch.object(cli,"_rehearse_sqlite_copies") as copy:
            code,result=self.verify(pin,"--sqlite-integrity","--rehearse-copy",archive_pin=original)
        copy.assert_not_called()
        self.assertEqual(code,2)
        self.assertIsNone(result["verified_byte_evidence"])
        self.assertFalse(result["restore_authorized"])
        self.assertEqual(self.archive.read_bytes(),changed)

    def test_exact_new_archive_pin_cannot_use_previous_review(self):
        pin=self.prepare()
        self.make_archive(self.data+b"changed")
        with patch.object(cli,"_rehearse_sqlite_copies") as copy:
            code,result=self.verify(pin,"--sqlite-integrity","--rehearse-copy")
        copy.assert_not_called()
        self.assertEqual(code,2)
        self.assertIsNone(result["verified_byte_evidence"])

    def test_missing_required_store_cannot_produce_verification_receipt(self):
        self.make_archive(None)
        code,raw=self.invoke("prepare")
        self.assertEqual(code,2)
        result=json.loads(raw)
        self.assertEqual(result["reason"],"required_master_store_missing")
        self.assertIsNone(result["verified_byte_evidence"])
        self.assertFalse(result["bytes_verified"])

    def test_failed_integrity_distinguished_from_verified_archive_bytes(self):
        self.make_archive(b"not a sqlite snapshot")
        pin=self.prepare()
        with patch.object(cli,"_rehearse_sqlite_copies") as copy:
            code,result=self.verify(pin,"--sqlite-integrity","--rehearse-copy")
        copy.assert_not_called()
        self.assertEqual(code,2)
        self.assertTrue(result["bytes_verified"])
        self.assertEqual(result["verified_byte_evidence"]["archive_sha256"],self.archive_pin)
        self.assertEqual(result["sqlite_integrity"]["status"],"held")
        self.assertFalse(result["restore_authorized"])
