import hashlib
import io
import sqlite3
import tempfile
import unittest
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"services"/"ingest"))
from msc_ingest_upload import start_folder_batch,receive_resumable_chunk,cleanup_stale_folder_batches,UploadError
from msc_ingest_secrets import IngestSecretVault
from msc_ingest_source_safety import inspect_zip_members
from msc_ingest_integrity import inspect_source
from msc_ingest_staging import install_staging_journal,new_work,mark_work_verified,publish_work,cleanup_owned_work
from msc_ingest_content_analysis import analyze_content


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class UploadStagingRecoveryTests(unittest.TestCase):
    def test_chunk_resume_and_conflict(self):
        with tempfile.TemporaryDirectory() as td:
            runtime=SimpleNamespace(DATA_DIR=Path(td),MAX_FILE_BYTES=100)
            batch=start_folder_batch(runtime,root_name="fixture",expected_files=1,expected_bytes=6)
            ident=batch["batch_id"]
            def send(offset,prefix,raw,declared=None):
                return receive_resumable_chunk(runtime,io.BytesIO(raw),batch_id=ident,relative_path="file.txt",
                    offset=offset,total_bytes=6,content_length=declared if declared is not None else len(raw),
                    expected_sha256=sha(b"abcdef"),prefix_sha256=sha(prefix),chunk_sha256=sha(raw))
            self.assertEqual(send(0,b"",b"abc")["offset"],3)
            self.assertFalse(send(0,b"",b"abc")["received"])
            with self.assertRaises(UploadError):
                send(3,b"abc",b"d",declared=3)
            self.assertTrue(send(3,b"abc",b"def")["complete"])
            self.assertTrue(send(3,b"abc",b"def")["replayed"])
            path=Path(td)/"incoming-folder-batches"/ident/"files"/"file.txt"
            self.assertEqual(path.read_bytes(),b"abcdef")

    def test_expiry_and_ambiguous_finalizing_preserved(self):
        import json
        with tempfile.TemporaryDirectory() as td:
            runtime=SimpleNamespace(DATA_DIR=Path(td),MAX_FILE_BYTES=100)
            batch=start_folder_batch(runtime,root_name="fixture",expected_files=1,expected_bytes=1)
            root=Path(td)/"incoming-folder-batches"/batch["batch_id"]
            meta=root/"batch.json"
            data=json.loads(meta.read_text())
            data.update(state="FINALIZING",updated_at_epoch=1)
            meta.write_text(json.dumps(data))
            result=cleanup_stale_folder_batches(runtime,now_epoch=100000,ttl_seconds=3600)
            self.assertEqual(result["removed_count"],0)
            data["state"]="RECEIVING"
            meta.write_text(json.dumps(data))
            self.assertEqual(cleanup_stale_folder_batches(runtime,now_epoch=100000,ttl_seconds=3600)["removed_count"],1)

    def test_secret_expiry_and_source_binding(self):
        with patch("msc_ingest_secrets.time.time",return_value=1000):
            vault=IngestSecretVault(default_ttl=30)
            state=vault.put("fixture.zip","test-only",source_signature=(1,2,3))
            self.assertTrue(vault.valid("fixture.zip",state["secret_id"],source_signature=(1,2,3)))
            self.assertIsNone(vault.peek("fixture.zip",source_signature=(1,2,4)))
            vault.put("fixture.zip","test-only",source_signature=(1,2,3))
        with patch("msc_ingest_secrets.time.time",return_value=1031):
            self.assertEqual(vault.expire(),1)
            self.assertIsNone(vault.peek("fixture.zip",source_signature=(1,2,3)))

    def test_archive_limit_early(self):
        result=inspect_zip_members([None,None],max_members=1,max_file_bytes=100,max_unpacked_bytes=100)
        self.assertFalse(result["inspection_complete"])
        self.assertEqual(result["block_code"],"archive_member_limit")

    def test_owner_encoding_preserves_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"fixture.txt"
            raw=b"caf\xe9"
            path.write_bytes(raw)
            first=analyze_content(path,relative_path="fixture.txt",media_type="text/plain")
            self.assertEqual(first["status"],"decode_failed")
            second=analyze_content(path,relative_path="fixture.txt",media_type="text/plain",owner_encoding="cp1252")
            self.assertTrue(second["text_decoding"]["owner_selected"])
            self.assertEqual(path.read_bytes(),raw)

    def test_staging_journal_fault_and_cleanup(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            db=root/"fixture.sqlite3"
            store=SimpleNamespace(connect=lambda:sqlite3.connect(db))
            with store.connect() as c:
                c.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY)")
                c.execute("INSERT INTO jobs VALUES('j')")
                install_staging_journal(c)
            work=new_work(store,"j",root)
            work.write_bytes(b"data")
            mark_work_verified(store,work,sha(b"data"),4)
            target=root/"published.txt"
            with patch("msc_ingest_staging.os.replace",side_effect=OSError("fault")):
                with self.assertRaises(OSError):
                    publish_work(store,work,target,digest=sha(b"data"),size=4,root=root,verify=inspect_source)
            self.assertFalse(target.exists())
            self.assertEqual(cleanup_owned_work(store,"j",root)["removed"],1)
            work=new_work(store,"j",root)
            work.write_bytes(b"data")
            mark_work_verified(store,work,sha(b"data"),4)
            publish_work(store,work,target,digest=sha(b"data"),size=4,root=root,verify=inspect_source)
            self.assertEqual(cleanup_owned_work(store,"j",root)["published_preserved"],1)
            self.assertEqual(target.read_bytes(),b"data")


if __name__=="__main__":
    unittest.main()
