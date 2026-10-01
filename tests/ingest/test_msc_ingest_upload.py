import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_upload import (  # noqa: E402
    UploadError,
    UploadStorageInsufficient,
    UploadTooLarge,
    cleanup_stale_folder_batches,
    finalize_folder_batch,
    receive_upload,
    start_folder_batch,
)


class _Store:
    def __init__(self):
        self.events = []

    def event(self, **kwargs):
        self.events.append(kwargs)


class _Runtime:
    MAX_FILE_BYTES = 1024 * 1024

    def __init__(self, root: Path):
        self.DATA_DIR = root
        self.STORE = _Store()
        self.seen = []

    def process_source(
        self,
        path: Path,
        *,
        assume_settled=False,
        relative_path=None,
        source_project=None,
    ):
        self.seen.append(
            (path.name, path.read_bytes(), assume_settled, relative_path)
        )
        return {
            "deduplicated": False,
            "job": {"id": "ing_upload_test", "source_name": path.name},
        }


class IngestUploadTests(unittest.TestCase):
    def test_upload_uses_ingest_pipeline_and_removes_temporary_bytes(self):
        with tempfile.TemporaryDirectory(prefix="msc-upload-") as td:
            runtime = _Runtime(Path(td))
            body = b'{"growth": true}'
            result = receive_upload(
                runtime,
                io.BytesIO(body),
                content_length=len(body),
                filename="../person__alice__growth.json",
            )

            self.assertTrue(result["ok"])
            self.assertEqual(result["filename"], "person__alice__growth.json")
            self.assertFalse(result["authoritative_write_performed"])
            self.assertEqual(
                runtime.seen,
                [("person__alice__growth.json", body, True, "person__alice__growth.json")],
            )
            self.assertEqual(runtime.STORE.events[0]["event_type"], "UPLOAD_RECEIVED")
            incoming = Path(td) / "incoming"
            self.assertTrue(incoming.is_dir())
            self.assertEqual(list(incoming.iterdir()), [])

    def test_upload_limit_fails_before_writing(self):
        with tempfile.TemporaryDirectory(prefix="msc-upload-") as td:
            runtime = _Runtime(Path(td))
            with patch.dict(os.environ, {"MSC_INGEST_MAX_UPLOAD_BYTES": "4"}):
                with self.assertRaises(UploadTooLarge):
                    receive_upload(
                        runtime,
                        io.BytesIO(b"12345"),
                        content_length=5,
                        filename="export.zip",
                    )
            self.assertEqual(runtime.seen, [])

    def test_folder_upload_preserves_safe_relative_path(self):
        with tempfile.TemporaryDirectory(prefix="msc-upload-") as td:
            runtime = _Runtime(Path(td))
            body = b"photo"
            result = receive_upload(
                runtime,
                io.BytesIO(body),
                content_length=len(body),
                filename="17354.jpg",
                relative_path="people/alice/photos/17354.jpg",
            )
            self.assertEqual(result["relative_path"], "people/alice/photos/17354.jpg")
            self.assertEqual(
                runtime.seen,
                [("17354.jpg", body, True, "people/alice/photos/17354.jpg")],
            )

    def test_unsafe_folder_relative_path_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="msc-upload-") as td:
            runtime = _Runtime(Path(td))
            with self.assertRaises(UploadError):
                receive_upload(
                    runtime,
                    io.BytesIO(b"x"),
                    content_length=1,
                    filename="x.jpg",
                    relative_path="../../people/alice/x.jpg",
                )

    def test_folder_finalize_checks_storage_before_archive_assembly(self):
        with tempfile.TemporaryDirectory(prefix="msc-upload-") as td:
            runtime = _Runtime(Path(td))
            batch = start_folder_batch(
                runtime,
                root_name="large-folder",
                expected_files=1,
                expected_bytes=5,
            )
            received = receive_upload(
                runtime,
                io.BytesIO(b"12345"),
                content_length=5,
                filename="data.bin",
                relative_path="large-folder/data.bin",
                batch_id=batch["batch_id"],
            )
            self.assertTrue(received["received"])

            usage = __import__("collections").namedtuple(
                "usage", "total used free"
            )(10_000_000, 9_999_999, 1)
            with patch(
                "msc_ingest_upload.shutil.disk_usage",
                return_value=usage,
            ):
                with self.assertRaises(UploadStorageInsufficient):
                    finalize_folder_batch(runtime, batch["batch_id"])

            self.assertEqual(runtime.seen, [])
            batch_root = (
                Path(td)
                / "incoming-folder-batches"
                / batch["batch_id"]
            )
            self.assertTrue(batch_root.is_dir())
            metadata = __import__("json").loads(
                (batch_root / "batch.json").read_text(encoding="utf-8")
            )
            self.assertEqual(metadata["state"], "RECEIVING")
            self.assertFalse(
                any(path.suffix == ".zip" for path in batch_root.iterdir())
            )

    def test_stale_folder_batches_are_bounded_without_touching_unrelated_dirs(self):
        with tempfile.TemporaryDirectory(prefix="msc-upload-") as td:
            runtime = _Runtime(Path(td))
            batch = start_folder_batch(
                runtime,
                root_name="Learning Thor",
                expected_files=2,
                expected_bytes=10,
            )
            batch_root = (
                Path(td)
                / "incoming-folder-batches"
                / batch["batch_id"]
            )
            self.assertTrue(batch_root.is_dir())

            unrelated = Path(td) / "incoming-folder-batches" / "do-not-delete"
            unrelated.mkdir()
            meta = __import__("json").loads(
                (batch_root / "batch.json").read_text(encoding="utf-8")
            )
            last_activity = float(meta["updated_at_epoch"])
            result = cleanup_stale_folder_batches(
                runtime,
                now_epoch=last_activity + 3601,
                ttl_seconds=3600,
            )
            self.assertEqual(result["removed"], [batch["batch_id"]])
            self.assertFalse(batch_root.exists())
            self.assertTrue(unrelated.is_dir())

    def test_empty_or_incomplete_upload_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="msc-upload-") as td:
            runtime = _Runtime(Path(td))
            with self.assertRaises(UploadError):
                receive_upload(runtime, io.BytesIO(b""), content_length=0, filename="x.json")
            with self.assertRaises(UploadError):
                receive_upload(runtime, io.BytesIO(b"12"), content_length=5, filename="x.json")
            self.assertEqual(runtime.seen, [])


if __name__ == "__main__":
    unittest.main()
