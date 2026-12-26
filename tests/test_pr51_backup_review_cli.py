"""Manual command entrypoint integration, using only disposable archive/DB files."""
from contextlib import closing
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tarfile
import tempfile
import unittest

from services.backups.msc_backup_review_cli import main
from services.system.msc_master_startup_migrations import BASE, PROXY, _CATALOG
from services.system.msc_master_ownership import ENTRYPOINTS, STORES


def sha(data):
    return hashlib.sha256(data).hexdigest()


class BackupReviewCLITests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / "fixture.db"
        with closing(sqlite3.connect(self.db)) as con, con:
            for ddl in _CATALOG[BASE].statements:
                con.execute(ddl)
            con.execute("INSERT INTO notes(id,title) VALUES('fixture','private-synthetic-text')")
        self.archive = self.root / "backup.tar.gz"
        self.manifest = self.root / "manifest.json"
        self.make_archive()

    def make_archive(self, extras=(), include_master=True):
        with tarfile.open(self.archive, "w:gz") as bundle:
            entries = [("msc/master/master.db", self.db.read_bytes())] if include_master else []
            for name, data in [*entries, ("msc/other/fixture.txt", b"not master data"), *extras]:
                info = tarfile.TarInfo(name)
                if data is None:
                    info.type = tarfile.SYMTYPE
                    info.linkname = "not-read"
                    bundle.addfile(info)
                else:
                    info.size = len(data)
                    bundle.addfile(info, io.BytesIO(data))
        self.archive_pin = sha(self.archive.read_bytes())

    def invoke(self, op, *extra, archive_pin=None, profile="server"):
        before = self.archive.read_bytes()
        out = io.StringIO()
        args = [op,"--archive",str(self.archive),"--archive-sha256",archive_pin or self.archive_pin,
                "--root","msc","--profile",profile,*extra]
        code=main(args, stdout=out)
        self.assertEqual(self.archive.read_bytes(),before)
        self.assertNotIn("private-synthetic-text",out.getvalue())
        self.assertNotIn(str(self.root),out.getvalue())
        return code,out.getvalue().encode()

    def prepare(self):
        code,raw=self.invoke("prepare")
        self.assertEqual(code,0)
        self.manifest.write_bytes(raw)
        return sha(raw)

    def verify(self, pin, *args):
        code,raw=self.invoke("verify","--manifest",str(self.manifest),"--manifest-sha256",pin,*args)
        result=json.loads(raw)
        self.assertFalse(result["restore_authorized"])
        self.assertFalse(result["restore_performed"])
        self.assertFalse(result["live_host_verified"])
        return code,result

    def test_complete_manual_archive_to_schema_review(self):
        pin=self.prepare()
        code,result=self.verify(pin,"--migration-target",PROXY)
        self.assertEqual(code,0)
        self.assertTrue(result["bytes_verified"])
        self.assertEqual(result["checked_store_count"],1)
        preview=result["migration_preflight"]
        self.assertEqual(preview["ordered_migrations"],[BASE,"master.proxy-revision.v1",PROXY])
        self.assertEqual(preview["status"],"inventory_reviewed")
        self.assertEqual(next(row for row in preview["tables"] if row["table"]=="notes")["row_count"],1)
        self.assertFalse(preview["migration_performed"])
        self.assertEqual(self.manifest.read_bytes(),self.invoke("prepare")[1])

    def test_wrong_archive_pin_held(self):
        code,raw=self.invoke("prepare",archive_pin="0"*64)
        self.assertEqual(code,2)
        self.assertEqual(json.loads(raw)["reason"],"archive_pin_mismatch")

    def test_wrong_manifest_pin_and_tampered_manifest_held(self):
        pin=self.prepare()
        self.assertEqual(self.verify("0"*64)[0],2)
        self.manifest.write_bytes(self.manifest.read_bytes()+b" ")
        self.assertEqual(self.verify(pin)[0],2)
        self.assertEqual(self.verify(sha(self.manifest.read_bytes()))[0],2)

    def test_missing_required_store_and_unexpected_store_held(self):
        self.make_archive(include_master=False)
        code,raw=self.invoke("prepare")
        self.assertEqual((code,json.loads(raw)["reason"]),(2,"required_master_store_missing"))
        self.make_archive([("msc/master/extra.db",b"other")])
        code,raw=self.invoke("prepare")
        self.assertEqual((code,json.loads(raw)["reason"]),(2,"unexpected_master_store"))

    def test_duplicate_link_and_sidecar_held(self):
        for extras,include,reason in (
            ([("msc/master/master.db",b"second")],True,"duplicate_archive_member"),
            ([("msc/master/master.db",None)],False,"invalid_store_member"),
            ([("msc/master/master.db-wal",b"uncommitted")],True,"unresolved_sqlite_sidecar"),
        ):
            with self.subTest(reason=reason):
                self.make_archive(extras,include)
                code,raw=self.invoke("prepare")
                self.assertEqual((code,json.loads(raw)["reason"]),(2,reason))

    def test_legacy_schema_mismatch_holds_independently_verified_bytes(self):
        with closing(sqlite3.connect(self.db)) as con,con:
            con.execute("ALTER TABLE notes DROP COLUMN body")
        self.make_archive()
        pin=self.prepare()
        code,result=self.verify(pin,"--migration-target",BASE)
        self.assertEqual(code,2)
        self.assertTrue(result["bytes_verified"])
        self.assertEqual(result["reason"],"historical_schema_review_held")
        self.assertEqual(result["migration_preflight"]["status"],"held")

    def test_no_profile_expansion_by_assumption(self):
        code,raw=self.invoke("prepare",profile="server_integrated")
        self.assertEqual((code,json.loads(raw)["reason"]),(2,"required_master_store_missing"))

    def test_all_exact_declared_profile_inventories(self):
        extras=[]
        for profile in ENTRYPOINTS:
            extras.extend(("msc/master/"+name,b"synthetic-store") for name in STORES[profile] if name!="master.db")
            with self.subTest(profile=profile):
                self.make_archive(extras)
                code,raw=self.invoke("prepare",profile=profile)
                self.assertEqual(code,0)
                self.manifest.write_bytes(raw)
                code,receipt=self.invoke("verify","--manifest",str(self.manifest),
                    "--manifest-sha256",sha(raw),profile=profile)
                self.assertEqual(code,0)
                self.assertEqual(json.loads(receipt)["checked_store_count"],len(extras)+1)

    def test_rebuilt_archive_cannot_use_earlier_review(self):
        pin=self.prepare()
        self.make_archive([("msc/other/changed.txt",b"changed nonmaster data")])
        self.assertEqual(self.verify(pin)[0],2)

    def test_invalid_gzip_and_missing_independent_pin(self):
        self.archive.write_bytes(b"not a gzip file")
        self.archive_pin=sha(self.archive.read_bytes())
        code,raw=self.invoke("prepare")
        self.assertEqual((code,json.loads(raw)["reason"]),(2,"archive_or_review_input_unavailable"))
        code,raw=self.invoke("verify")
        self.assertEqual((code,json.loads(raw)["reason"]),(2,"independent_manifest_pin_required"))

    def test_selected_archive_member_alias_held(self):
        self.make_archive([("msc/master/../master/master.db",b"alias")])
        code,raw=self.invoke("prepare")
        self.assertEqual((code,json.loads(raw)["reason"]),(2,"ambiguous_archive_member"))


if __name__ == "__main__":
    unittest.main()
