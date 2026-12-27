"""PR37-430 defensive bounded backup review admission, disposable fixtures."""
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

from services.backups import msc_backup_manifest_review as review
from services.backups import msc_backup_review_cli as cli


def sha(data):
    return hashlib.sha256(data).hexdigest()


class BackupInputBudgetTests(unittest.TestCase):
    def direct(self, raw, **kwargs):
        return review.review_backup_bytes(raw, expected_manifest_sha256=sha(raw),
                    required_stores=("fixture",), stores={"fixture":b"data"}, **kwargs)

    def test_deep_or_wide_input_never_reaches_json_decoder(self):
        deep = b'{"schema":{"nested":{"more":{"leaf":0}}},"stores":{}}'
        wide = json.dumps({f"field_{i}": 0 for i in range(review.MAX_MANIFEST_FIELDS+1)}).encode()
        array = b'{"schema":"fixture","stores":[]}'
        for raw in (deep, wide, array):
            with self.subTest(size=len(raw)), patch.object(review.json, "loads") as loads:
                result=self.direct(raw)
                loads.assert_not_called()
                self.assertEqual(result["reason"],"manifest_structure_budget_exceeded")
                self.assertFalse(result["bytes_verified"])

    def test_oversized_input_held_before_hash_or_decode(self):
        raw=b" "*(review.MAX_MANIFEST_BYTES+1)
        with patch.object(review, "_digest") as digest, patch.object(review.json,"loads") as loads:
            result=self.direct(raw)
            digest.assert_not_called()
            loads.assert_not_called()
        self.assertEqual(result["reason"],"invalid_manifest_input")

    def test_delimiters_within_quoted_strings_not_counted(self):
        raw=json.dumps({"field":'text with "quotes", \\ slash, { } : [ ]'}).encode()
        self.assertTrue(review.manifest_structure_within_budget(raw,depth_limit=1,field_limit=1))
        self.assertFalse(review.manifest_structure_within_budget(b'{"a":"unfinished',depth_limit=1,field_limit=1))

    def test_maximum_declared_inventory_still_verifies(self):
        stores={f"fixture_{i}":b"data" for i in range(review.MAX_STORES)}
        raw=cli._canonical({"schema":review.SCHEMA,"stores":{
            k:{"sha256":sha(v),"byte_length":len(v)} for k,v in stores.items()}})
        result=review.review_backup_bytes(raw,expected_manifest_sha256=sha(raw),
            required_stores=tuple(stores),stores=stores)
        self.assertTrue(result["bytes_verified"])
        self.assertEqual(result["checked_store_count"],review.MAX_STORES)

    def test_actual_cli_invalid_independent_manifest_holds_before_archive_read(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            db=root/"fixture.db"
            with closing(sqlite3.connect(db)) as conn,conn:
                conn.execute("CREATE TABLE fixture(value INTEGER)")
            archive=root/"fixture.tar.gz"
            with tarfile.open(archive,"w:gz") as bundle:
                raw=db.read_bytes()
                info=tarfile.TarInfo("fixture/master/master.db")
                info.size=len(raw)
                bundle.addfile(info,io.BytesIO(raw))
            archive_pin=sha(archive.read_bytes())
            args=["--archive",str(archive),"--archive-sha256",archive_pin,"--root","fixture","--profile","server"]
            out=io.StringIO()
            self.assertEqual(cli.main(["prepare",*args],stdout=out),0)
            valid=out.getvalue().encode()
            value=json.loads(valid)
            value["store_bytes"]["stores"]["master_db"]["byte_length"]=cli.MAX_TOTAL_BYTES+1
            invalid=[(b'{"nested":{"nested":{"nested":{"nested":{"leaf":0}}}}}',None),
                     (valid,"0"*64),(cli._canonical(value)+b"\n",None)]
            manifest=root/"review.json"
            for raw,pin in invalid:
                manifest.write_bytes(raw)
                with patch.object(cli,"_bounded_file",wraps=cli._bounded_file) as bounded, \
                     patch.object(cli,"_review_archive") as review_archive:
                    receipt=io.StringIO()
                    code=cli.main(["verify",*args,"--manifest",str(manifest),
                                  "--manifest-sha256",pin or sha(raw)],stdout=receipt)
                    self.assertEqual(code,2)
                    self.assertEqual(json.loads(receipt.getvalue())["reason"],"manifest_or_inventory_mismatch")
                    self.assertEqual([call.args[0] for call in bounded.call_args_list],[str(manifest)])
                    review_archive.assert_not_called()
                    self.assertEqual(manifest.read_bytes(),raw)
                    self.assertEqual(sha(archive.read_bytes()),archive_pin)
            manifest.write_bytes(valid)
            out=io.StringIO()
            self.assertEqual(cli.main(["verify",*args,"--manifest",str(manifest),
                "--manifest-sha256",sha(valid)],stdout=out),0)
            self.assertTrue(json.loads(out.getvalue())["bytes_verified"])
