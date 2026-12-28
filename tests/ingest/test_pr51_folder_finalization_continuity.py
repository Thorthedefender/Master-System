"""PR37-259: disposable file fixtures only, no actual ingest runtime."""
import hashlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "ingest"))
from msc_ingest_upload import (
    UploadError, finalize_folder_batch, receive_resumable_chunk,
    receive_upload, start_folder_batch,
)

def sha(data):
    return hashlib.sha256(data).hexdigest()

class SimulatedInterruption(BaseException):
    pass

class FixtureStore:
    def __init__(self, root):
        self.root = root
        self.fail_event = False
        self.events = []

    def get_job(self, job_id):
        path = self.root / "accepted-job.json"
        if not path.is_file():
            return None
        job = json.loads(path.read_text())
        return job if job["id"] == job_id else None

    def event(self, **kwargs):
        if self.fail_event:
            raise RuntimeError("fixture event failure after acceptance")
        self.events.append(kwargs)

class FixtureRuntime:
    MAX_FILE_BYTES = 1024 * 1024

    def __init__(self, root):
        self.DATA_DIR = root
        self.STORE = FixtureStore(root)
        self.calls = 0
        self.interrupt = False

    def process_source(self, path, **kwargs):
        self.calls += 1
        # Fixture only: retain an independent local copy and receipt. This is
        # deliberately not the native ingest service or its acceptance proof.
        raw = path.read_bytes()
        (self.DATA_DIR / "accepted-fixture.zip").write_bytes(raw)
        job = {"id": "fixture-job", "archive_sha256": sha(raw)}
        (self.DATA_DIR / "accepted-job.json").write_text(json.dumps(job))
        if self.interrupt:
            raise SimulatedInterruption()
        return {"job": job, "deduplicated": False}

class FolderFinalizationContinuityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="msc-folder-fixture-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.runtime = FixtureRuntime(self.root)
        self.body = b"synthetic fixture content"
        batch = start_folder_batch(self.runtime,root_name="fixture",expected_files=1,expected_bytes=len(self.body))
        self.batch = batch["batch_id"]
        self.batch_root = self.root / "incoming-folder-batches" / self.batch
        self.meta = self.batch_root / "batch.json"
        self.source = self.batch_root / "files" / "fixture.txt"

    def upload(self):
        receive_upload(self.runtime,io.BytesIO(self.body),content_length=len(self.body),filename="fixture.txt",
                       relative_path="fixture.txt",batch_id=self.batch)

    def assert_held_after_reopen(self,state):
        metadata = self.meta.read_bytes()
        self.assertEqual(json.loads(metadata)["state"],state)
        source = self.source.read_bytes()
        archive = self.batch_root / "fixture.folder.zip"
        archive_bytes = archive.read_bytes()
        reopened = FixtureRuntime(self.root)
        with self.assertRaises(UploadError):
            finalize_folder_batch(reopened,self.batch)
        self.assertEqual(reopened.calls,0)
        self.assertEqual(self.meta.read_bytes(),metadata)
        self.assertEqual(self.source.read_bytes(),source)
        self.assertEqual(archive.read_bytes(),archive_bytes)
        self.assertEqual((self.root / "accepted-fixture.zip").read_bytes(),archive_bytes)

    def test_event_failure_after_fixture_acceptance_holds_replay_and_preserves_bytes(self):
        self.upload()
        self.runtime.STORE.fail_event = True
        with self.assertRaises(RuntimeError):
            finalize_folder_batch(self.runtime,self.batch)
        self.assertEqual(self.runtime.calls,1)
        self.assert_held_after_reopen("FAILED_FINALIZE")

    def test_interruption_after_fixture_acceptance_holds_replay_and_preserves_bytes(self):
        self.upload()
        self.runtime.interrupt = True
        with self.assertRaises(SimulatedInterruption):
            finalize_folder_batch(self.runtime,self.batch)
        self.assertEqual(self.runtime.calls,1)
        self.assert_held_after_reopen("FINALIZING")

    def test_completed_receipt_reopens_without_reassembling_or_reprocessing(self):
        self.upload()
        first = finalize_folder_batch(self.runtime,self.batch)
        self.assertEqual(self.runtime.calls,1)
        meta = self.meta.read_bytes()
        accepted = (self.root / "accepted-fixture.zip").read_bytes()
        self.assertEqual(first["job"]["archive_sha256"],sha(accepted))
        reopened = FixtureRuntime(self.root)
        with patch("msc_ingest_upload._deterministic_folder_archive",side_effect=AssertionError("unexpected reassembly")):
            second = finalize_folder_batch(reopened,self.batch)
        self.assertTrue(second["deduplicated"])
        self.assertEqual(second["job"],first["job"])
        self.assertEqual(reopened.calls,0)
        self.assertEqual(self.meta.read_bytes(),meta)
        self.assertEqual((self.root / "accepted-fixture.zip").read_bytes(),accepted)

    def test_chunk_prefix_reopens_and_completes_exact_source_before_fixture_finalize(self):
        split = len(self.body)//2
        def chunk(runtime,offset,data,prefix):
            return receive_resumable_chunk(runtime,io.BytesIO(data),batch_id=self.batch,relative_path="fixture.txt",
                offset=offset,total_bytes=len(self.body),content_length=len(data),expected_sha256=sha(self.body),
                prefix_sha256=sha(prefix),chunk_sha256=sha(data))
        first = chunk(self.runtime,0,self.body[:split],b"")
        self.assertEqual(first["offset"],split)
        self.assertFalse(first["complete"])
        reopened = FixtureRuntime(self.root)
        second = chunk(reopened,split,self.body[split:],self.body[:split])
        self.assertTrue(second["complete"])
        self.assertEqual(self.source.read_bytes(),self.body)
        result = finalize_folder_batch(reopened,self.batch)
        self.assertTrue(result["ok"])
        self.assertEqual(reopened.calls,1)

    def test_unknown_batch_state_is_held_before_archive_or_fixture_acceptance(self):
        self.upload()
        meta = json.loads(self.meta.read_bytes())
        meta["state"] = "UNKNOWN_FIXTURE_STATE"
        self.meta.write_text(json.dumps(meta))
        before = self.meta.read_bytes()
        with patch("msc_ingest_upload._deterministic_folder_archive",side_effect=AssertionError("unexpected reassembly")):
            with self.assertRaises(UploadError):
                finalize_folder_batch(self.runtime,self.batch)
        self.assertEqual(self.runtime.calls,0)
        self.assertEqual(self.meta.read_bytes(),before)
        self.assertEqual(self.source.read_bytes(),self.body)
        self.assertFalse((self.root / "accepted-fixture.zip").exists())
