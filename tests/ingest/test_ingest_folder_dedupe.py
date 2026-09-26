import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class FolderUploadDedupeTests(unittest.TestCase):
    def test_identical_bytes_at_distinct_folder_paths_are_both_staged(self):
        with tempfile.TemporaryDirectory(prefix="msc-folder-dedupe-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            incoming = root / "incoming"
            drop.mkdir()
            data.mkdir()
            incoming.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PYTHONPATH": str(INGEST_DIR),
                    "MSC_INGEST_DROP_DIR": str(drop),
                    "MSC_INGEST_DATA_DIR": str(data),
                    "MSC_INGEST_SETTLE_SECONDS": "3",
                    "MSC_INGEST_SCAN_SECONDS": "999",
                }
            )

            script = textwrap.dedent(
                r"""
                import pathlib
                import msc_ingest_node as n

                root = pathlib.Path(n.DATA_DIR).parent / "incoming"
                one = root / "avatar-a.jpg"
                two = root / "avatar-b.jpg"
                payload = b"same-photo-bytes"
                one.write_bytes(payload)
                two.write_bytes(payload)

                first = n.process_source(
                    one,
                    assume_settled=True,
                    relative_path="people/alice/avatar.jpg",
                )
                assert first["deduplicated"] is False, first

                second = n.process_source(
                    two,
                    assume_settled=True,
                    relative_path="people/bob/avatar.jpg",
                )
                assert second["deduplicated"] is False, second

                job = n.STORE.get_job(first["job"]["id"])
                assert len(job["artifacts"]) == 2, job["artifacts"]
                paths = {a["relative_path"] for a in job["artifacts"]}
                assert paths == {
                    "people/alice/avatar.jpg",
                    "people/bob/avatar.jpg",
                }, paths

                third = n.process_source(
                    two,
                    assume_settled=True,
                    relative_path="people/bob/avatar.jpg",
                )
                assert third["deduplicated"] is True, third
                job2 = n.STORE.get_job(first["job"]["id"])
                assert len(job2["artifacts"]) == 2, job2["artifacts"]
                print("MSC_FOLDER_DEDUPE_PASS")
                """
            )

            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertIn("MSC_FOLDER_DEDUPE_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
