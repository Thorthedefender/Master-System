import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"
sys.path.insert(0, str(INGEST_DIR))

from msc_ingest_upload import (  # noqa: E402
    UploadError,
    UploadTooLarge,
    begin_folder_upload,
    finalize_folder_upload,
    receive_folder_file,
    receive_upload,
)


class _Store:
    def __init__(self):
        self.events = []

    def event(self, **kwargs):
        self.events.append(kwargs)


class _Runtime:
    MAX_FILE_BYTES = 1024 * 1024
    MAX_ARCHIVE_MEMBERS = 100
    MAX_UNPACKED_BYTES = 16 * 1024 * 1024

    def __init__(self, root: Path):
        self.DATA_DIR = root
        self.STORE = _Store()
        self.seen = []

    def process_source(self, path: Path):
        self.seen.append((path.name, path.read_bytes()))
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
            self.assertEqual(runtime.seen, [("person__alice__growth.json", body)])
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

    def test_folder_upload_preserves_paths_and_becomes_one_deterministic_source(self):
        with tempfile.TemporaryDirectory(prefix="msc-folder-upload-") as td:
            runtime = _Runtime(Path(td))
            session = begin_folder_upload(runtime, name="photos", expected_files=2)
            folder_id = session["folder_id"]

            first = b"first-image"
            second = b"second-image"
            receive_folder_file(
                runtime,
                io.BytesIO(first),
                content_length=len(first),
                folder_id=folder_id,
                relative_path="photos/day1/a.jpg",
            )
            receive_folder_file(
                runtime,
                io.BytesIO(second),
                content_length=len(second),
                folder_id=folder_id,
                relative_path="photos/day2/b.jpg",
            )
            result = finalize_folder_upload(runtime, folder_id=folder_id)

            self.assertTrue(result["ok"])
            self.assertEqual(result["file_count"], 2)
            self.assertEqual(len(runtime.seen), 1)
            source_name, archive_bytes = runtime.seen[0]
            self.assertEqual(source_name, "photos.zip")
            with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
                self.assertEqual(archive.namelist(), ["photos/day1/a.jpg", "photos/day2/b.jpg"])
                self.assertEqual(archive.read("photos/day1/a.jpg"), first)
                self.assertEqual(archive.read("photos/day2/b.jpg"), second)
            self.assertEqual(runtime.STORE.events[-1]["event_type"], "FOLDER_UPLOAD_RECEIVED")

    def test_folder_archive_bytes_are_deterministic_and_unsafe_paths_fail_closed(self):
        archive_bytes = []
        for _ in range(2):
            with tempfile.TemporaryDirectory(prefix="msc-folder-deterministic-") as td:
                runtime = _Runtime(Path(td))
                folder_id = begin_folder_upload(runtime, name="same-folder", expected_files=2)["folder_id"]
                for rel, body in (("same-folder/b.txt", b"B"), ("same-folder/a.txt", b"A")):
                    receive_folder_file(
                        runtime,
                        io.BytesIO(body),
                        content_length=len(body),
                        folder_id=folder_id,
                        relative_path=rel,
                    )
                finalize_folder_upload(runtime, folder_id=folder_id)
                archive_bytes.append(runtime.seen[0][1])
        self.assertEqual(archive_bytes[0], archive_bytes[1])

        with tempfile.TemporaryDirectory(prefix="msc-folder-unsafe-") as td:
            runtime = _Runtime(Path(td))
            folder_id = begin_folder_upload(runtime, name="unsafe", expected_files=1)["folder_id"]
            with self.assertRaises(UploadError):
                receive_folder_file(
                    runtime,
                    io.BytesIO(b"x"),
                    content_length=1,
                    folder_id=folder_id,
                    relative_path="../escape.txt",
                )
            with self.assertRaises(UploadError):
                receive_folder_file(
                    runtime,
                    io.BytesIO(b"x"),
                    content_length=1,
                    folder_id=folder_id,
                    relative_path="/absolute.txt",
                )

    def test_folder_upload_preserves_zero_byte_placeholder_files(self):
        with tempfile.TemporaryDirectory(prefix="msc-folder-empty-file-") as td:
            runtime = _Runtime(Path(td))
            folder_id = begin_folder_upload(runtime, name="project", expected_files=1)["folder_id"]
            result = receive_folder_file(
                runtime,
                io.BytesIO(b""),
                content_length=0,
                folder_id=folder_id,
                relative_path="project/.keep",
            )
            self.assertEqual(result["size_bytes"], 0)
            finalize_folder_upload(runtime, folder_id=folder_id)
            with zipfile.ZipFile(io.BytesIO(runtime.seen[0][1]), "r") as archive:
                self.assertEqual(archive.namelist(), ["project/.keep"])
                self.assertEqual(archive.read("project/.keep"), b"")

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
