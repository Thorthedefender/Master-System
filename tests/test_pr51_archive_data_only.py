"""PR37-432: selected archive members are reviewed as data, never executed."""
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


class ArchiveDataOnlyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        with closing(sqlite3.connect(":memory:")) as c,c:
            c.execute("CREATE TABLE fixture(value TEXT)")
            c.execute("INSERT INTO fixture VALUES('data')")
            self.data=c.serialize()
        self.archive=self.root/"fixture.tar.gz"
        self.manifest=self.root/"manifest.json"

    def create(self, selected_type=tarfile.REGTYPE):
        with tarfile.open(self.archive,"w:gz") as bundle:
            member=tarfile.TarInfo("fixture/master/master.db")
            member.type=selected_type
            member.size=len(self.data)
            bundle.addfile(member,io.BytesIO(self.data))
            unselected=tarfile.TarInfo("fixture/other/inert-review-note.sh")
            data=b"inert synthetic instructions; data only"
            unselected.size=len(data)
            unselected.mode=0o755
            bundle.addfile(unselected,io.BytesIO(data))
            link=tarfile.TarInfo("fixture/other/ignored-link")
            link.type=tarfile.SYMTYPE
            link.linkname="not-opened-by-review"
            bundle.addfile(link)
            directory=tarfile.TarInfo("fixture/other/folder")
            directory.type=tarfile.DIRTYPE
            bundle.addfile(directory)
        self.pin=hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def run_cli(self, operation, *extra):
        out=io.StringIO()
        code=cli.main([operation,"--archive",str(self.archive),"--archive-sha256",self.pin,
                      "--root","fixture","--profile","server",*extra],stdout=out)
        return code,out.getvalue()

    def test_actual_archive_review_opens_only_selected_regular_member(self):
        self.create()
        original=tarfile.TarFile.extractfile
        opened=[]
        def record(bundle,member):
            opened.append(member.name)
            return original(bundle,member)
        with patch.object(tarfile.TarFile,"extractfile",record), \
             patch.object(tarfile.TarFile,"extract",side_effect=AssertionError("not permitted")), \
             patch.object(tarfile.TarFile,"extractall",side_effect=AssertionError("not permitted")):
            code,manifest=self.run_cli("prepare")
            self.assertEqual(code,0)
            self.manifest.write_text(manifest)
            code,raw=self.run_cli("verify","--manifest",str(self.manifest),
                "--manifest-sha256",hashlib.sha256(manifest.encode()).hexdigest(),"--sqlite-integrity")
        self.assertEqual(code,0)
        report=json.loads(raw)
        self.assertTrue(report["bytes_verified"])
        self.assertEqual(opened,["fixture/master/master.db"]*2)
        self.assertEqual(report["archive_content_policy"]["selected_regular_store_count"],1)
        self.assertEqual(report["archive_content_policy"]["ignored_unselected_members"],3)
        self.assertEqual(report["archive_content_policy"]["ignored_unselected_nonregular_members"],2)
        self.assertFalse(report["archive_content_policy"]["archive_files_extracted_to_disk"])
        self.assertFalse(report["archive_content_execution_supported"])
        self.assertNotIn("inert synthetic instructions",raw)
        self.assertEqual(set(p.name for p in self.root.iterdir()),{"fixture.tar.gz","manifest.json"})
        self.assertEqual(hashlib.sha256(self.archive.read_bytes()).hexdigest(),self.pin)

    def test_selected_nonordinary_member_held_before_content_open(self):
        self.create(tarfile.CONTTYPE)
        with patch.object(tarfile.TarFile,"extractfile") as content:
            code,raw=self.run_cli("prepare")
        content.assert_not_called()
        self.assertEqual(code,2)
        self.assertEqual(json.loads(raw)["reason"],"invalid_store_member")

    def test_imported_database_policy_readback_and_data_only(self):
        with closing(sqlite3.connect(":memory:")) as c:
            cli._read_only_imported_snapshot(c,self.data)
            self.assertEqual(c.execute("PRAGMA trusted_schema").fetchone(),(0,))
            self.assertEqual(c.execute("PRAGMA query_only").fetchone(),(1,))
            self.assertEqual(c.execute("SELECT value FROM fixture").fetchone(),("data",))
            with self.assertRaises(sqlite3.OperationalError):
                c.execute("UPDATE fixture SET value='changed'")
            self.assertEqual(c.execute("SELECT value FROM fixture").fetchone(),("data",))

    def test_missing_imported_policy_holds_integrity_review(self):
        with patch.object(cli,"_read_only_imported_snapshot",side_effect=cli.ReviewError("policy held")):
            report=cli._review_sqlite_integrity({"fixture":self.data},("fixture",))
        self.assertEqual(report["status"],"held")
        self.assertEqual(report["stores"][0]["integrity_check"],"not_checked")
        self.assertFalse(report["writes_authorized"])

    def test_policy_readback_failure_not_claimed_verified(self):
        class InertConnection:
            def deserialize(self,data): pass
            def execute(self,query):
                return self
            def fetchone(self): return (1,)
        with self.assertRaises(cli.ReviewError):
            cli._read_only_imported_snapshot(InertConnection(),self.data)
