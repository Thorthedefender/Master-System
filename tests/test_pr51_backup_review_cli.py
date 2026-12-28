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

    def test_sqlite_integrity_and_schema_in_one_review(self):
        pin=self.prepare()
        before=self.db.read_bytes()
        code,result=self.verify(pin,"--sqlite-integrity","--migration-target",PROXY)
        self.assertEqual(code,0)
        self.assertEqual(result["sqlite_integrity"]["status"],"passed")
        self.assertEqual(result["sqlite_integrity"]["stores"],[
            {"store":"master_db","status":"passed","integrity_check":"ok","foreign_key_check":"ok"}])
        self.assertFalse(result["sqlite_integrity"]["writes_authorized"])
        self.assertEqual(result["migration_preflight"]["status"],"inventory_reviewed")
        self.assertEqual(self.db.read_bytes(),before)

    def test_sqlite_foreign_key_violation_holds_review(self):
        with closing(sqlite3.connect(self.db)) as con,con:
            con.execute("CREATE TABLE fixture_parent(id INTEGER PRIMARY KEY)")
            con.execute("CREATE TABLE fixture_child(parent_id INTEGER REFERENCES fixture_parent(id))")
            con.execute("INSERT INTO fixture_child VALUES(7)")
        self.make_archive()
        pin=self.prepare()
        code,result=self.verify(pin,"--sqlite-integrity","--migration-target",BASE)
        self.assertEqual(code,2)
        self.assertTrue(result["bytes_verified"])
        self.assertEqual(result["reason"],"sqlite_integrity_held")
        self.assertNotIn("migration_preflight",result)
        self.assertEqual(result["sqlite_integrity"]["stores"][0]["foreign_key_check"],"violation")
        self.assertNotIn("fixture_child",json.dumps(result))

    def test_invalid_database_bytes_hold_even_with_matching_manifest(self):
        self.db.write_bytes(b"not a database")
        self.make_archive()
        pin=self.prepare()
        code,result=self.verify(pin,"--sqlite-integrity")
        self.assertEqual(code,2)
        self.assertTrue(result["bytes_verified"])
        self.assertEqual(result["sqlite_integrity"]["stores"][0]["reason"],"invalid_sqlite_header")

    def test_structurally_damaged_copy_holds_review(self):
        data=self.db.read_bytes()
        self.db.write_bytes(data[:4096])
        self.make_archive()
        pin=self.prepare()
        code,result=self.verify(pin,"--sqlite-integrity")
        self.assertEqual(code,2)
        self.assertTrue(result["bytes_verified"])
        self.assertEqual(result["sqlite_integrity"]["stores"][0]["status"],"held")
        self.assertNotEqual(result["sqlite_integrity"]["stores"][0]["integrity_check"],"ok")

    def test_sqlite_check_covers_every_declared_store(self):
        extras=[("msc/master/"+name,self.db.read_bytes()) for name in STORES["server_integrated"]]
        extras[-1]=(extras[-1][0],b"bad secondary copy")
        self.make_archive(extras)
        code,raw=self.invoke("prepare", profile="server_integrated")
        self.assertEqual(code,0)
        self.manifest.write_bytes(raw)
        code,receipt=self.invoke("verify","--manifest",str(self.manifest),
            "--manifest-sha256",sha(raw),"--sqlite-integrity",profile="server_integrated")
        self.assertEqual(code,2)
        result=json.loads(receipt)["sqlite_integrity"]
        self.assertEqual(len(result["stores"]),6)
        self.assertEqual(sum(row["status"]=="passed" for row in result["stores"]),5)
        self.assertEqual(result["stores"][-1]["status"],"held")

    def test_prepare_cannot_claim_sqlite_review(self):
        code,raw=self.invoke("prepare","--sqlite-integrity")
        self.assertEqual(code,2)
        self.assertFalse(json.loads(raw)["bytes_verified"])

    def test_sqlite_budget_exhaustion_cannot_pass(self):
        from unittest.mock import patch
        pin=self.prepare()
        with patch("services.backups.msc_backup_review_cli.SQLITE_PROGRESS_BUDGET",0):
            code,result=self.verify(pin,"--sqlite-integrity")
        self.assertEqual(code,2)
        self.assertEqual(result["sqlite_integrity"]["stores"][0]["reason"],
                         "sqlite_review_budget_exceeded")

    def test_rehearsal_requires_full_integrity(self):
        pin=self.prepare()
        code,result=self.verify(pin,"--rehearse-copy")
        self.assertEqual(code,2)
        self.assertEqual(result["reason"],"copy_rehearsal_requires_sqlite_integrity")
        self.assertNotIn("isolated_copy_rehearsal",result)

    def test_rehearsal_restores_exact_isolated_memory_copy(self):
        pin=self.prepare()
        before=self.db.read_bytes()
        code,result=self.verify(pin,"--sqlite-integrity","--rehearse-copy")
        self.assertEqual(code,0)
        drill=result["isolated_copy_rehearsal"]
        self.assertEqual(drill["status"],"passed")
        self.assertEqual(drill["destination"],"isolated_memory_only")
        self.assertFalse(drill["persistent_restore_performed"])
        self.assertFalse(drill["promotion_supported"])
        self.assertTrue(drill["stores"][0]["data_and_schema_pages_match"])
        self.assertTrue(drill["stores"][0]["exact_copy"] or drill["stores"][0]["schema_cookie_only_difference"])
        self.assertEqual(drill["stores"][0]["target_integrity"]["foreign_key_check"],"ok")
        self.assertEqual(self.db.read_bytes(),before)

    def test_rehearsal_denies_corrupt_copy_before_target(self):
        self.db.write_bytes(b"not a database")
        self.make_archive()
        pin=self.prepare()
        code,result=self.verify(pin,"--sqlite-integrity","--rehearse-copy")
        self.assertEqual(code,2)
        self.assertEqual(result["reason"],"sqlite_integrity_held")
        self.assertNotIn("isolated_copy_rehearsal",result)

    def test_rehearsal_all_declared_integrated_profile_stores(self):
        self.make_archive([("msc/master/"+name,self.db.read_bytes()) for name in STORES["server_integrated"]])
        code,raw=self.invoke("prepare",profile="server_integrated")
        self.assertEqual(code,0)
        self.manifest.write_bytes(raw)
        code,receipt=self.invoke("verify","--manifest",str(self.manifest),
            "--manifest-sha256",sha(raw),"--sqlite-integrity","--rehearse-copy",profile="server_integrated")
        self.assertEqual(code,0)
        copies=json.loads(receipt)["isolated_copy_rehearsal"]["stores"]
        self.assertEqual(len(copies),6)
        self.assertTrue(all(row["status"]=="passed" and row["data_and_schema_pages_match"] for row in copies))

    def test_copy_parity_never_excuses_non_cookie_difference(self):
        from services.backups.msc_backup_review_cli import _copy_parity
        source=self.db.read_bytes()
        cookie=bytearray(source)
        cookie[43]^=1
        self.assertEqual(_copy_parity(source,bytes(cookie)),(False,True))
        cookie[100]^=1
        self.assertEqual(_copy_parity(source,bytes(cookie)),(False,False))
        self.assertEqual(_copy_parity(source,source),(True,False))
        self.assertEqual(_copy_parity(source,source[:-1]),(False,False))

    def test_prepare_cannot_rehearse_copy(self):
        code,raw=self.invoke("prepare","--rehearse-copy")
        self.assertEqual(code,2)
        self.assertNotIn("isolated_copy_rehearsal",json.loads(raw))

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

    def test_restore_preview_is_nonselecting_and_bound_to_pins(self):
        from unittest.mock import patch
        pin=self.prepare()
        before={p.name:p.read_bytes() for p in self.root.iterdir()}
        with patch("services.backups.msc_backup_review_cli._rehearse_sqlite_copies") as copies:
            code,result=self.verify(pin,"--preview-restore")
            copies.assert_not_called()
        self.assertEqual(code,0)
        preview=result["restore_preview"]
        self.assertEqual(preview["status"],"verified_nonselecting_preview")
        self.assertEqual(preview["destination"],"isolated_memory_only")
        self.assertEqual(preview["archive_sha256"],self.archive_pin)
        self.assertEqual(preview["reviewed_manifest_sha256"],pin)
        self.assertEqual(preview["store_count"],1)
        self.assertEqual(preview["source_bytes"],len(self.db.read_bytes()))
        self.assertFalse(preview["persistent_destination_supported"])
        self.assertFalse(preview["copy_performed"])
        self.assertFalse(preview["restore_authorized"])
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.root.iterdir()})

    def test_restore_preview_requires_integrity_even_without_explicit_flag(self):
        self.db.write_bytes(b"not a database")
        self.make_archive()
        pin=self.prepare()
        code,result=self.verify(pin,"--preview-restore")
        self.assertEqual(code,2)
        self.assertEqual(result["reason"],"sqlite_integrity_held")
        self.assertNotIn("restore_preview",result)

    def test_restore_preview_denies_bad_pin_before_archive_read(self):
        from unittest.mock import patch
        self.prepare()
        with patch("services.backups.msc_backup_review_cli._review_archive") as archive:
            code,result=self.verify("0"*64,"--preview-restore")
            archive.assert_not_called()
        self.assertEqual(code,2)
        self.assertNotIn("restore_preview",result)

    def test_restore_preview_cannot_combine_with_copy_or_migration(self):
        from unittest.mock import patch
        pin=self.prepare()
        for flags in (("--rehearse-copy","--sqlite-integrity"),("--migration-target",BASE)):
            with self.subTest(flags=flags), patch("services.backups.msc_backup_review_cli._bounded_file") as read:
                code,result=self.verify(pin,"--preview-restore",*flags)
                read.assert_not_called()
                self.assertEqual(code,2)
                self.assertEqual(result["reason"],"restore_preview_must_be_nonselecting")

    def test_restore_preview_does_not_accept_active_or_persistent_target(self):
        from unittest.mock import patch
        from contextlib import redirect_stderr
        pin=self.prepare()
        before=self.db.read_bytes()
        with patch("services.backups.msc_backup_review_cli._bounded_file") as read,redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as held:
                self.verify(pin,"--preview-restore","--target",str(self.db))
            self.assertEqual(held.exception.code,2)
            read.assert_not_called()
        self.assertEqual(self.db.read_bytes(),before)

    def test_prepare_cannot_claim_restore_preview(self):
        code,raw=self.invoke("prepare","--preview-restore")
        self.assertEqual(code,2)
        result=json.loads(raw)
        self.assertNotIn("restore_preview",result)
        self.assertFalse(result["bytes_verified"])


if __name__ == "__main__":
    unittest.main()
