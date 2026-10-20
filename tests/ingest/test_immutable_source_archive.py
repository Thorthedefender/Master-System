import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class ImmutableSourceArchiveTests(unittest.TestCase):
    def test_artifact_bytes_are_write_once_and_separate_from_staging(self):
        with tempfile.TemporaryDirectory(prefix="msc-source-archive-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()

            env = os.environ.copy()
            env.update(
                {
                    "PYTHONPATH": str(INGEST_DIR),
                    "MSC_INGEST_DROP_DIR": str(drop),
                    "MSC_INGEST_DATA_DIR": str(data),
                    "MSC_INGEST_AUTO_SCAN": "false",
                    "MSC_INGEST_SETTLE_SECONDS": "0",
                }
            )

            script = textwrap.dedent(
                r"""
                import hashlib
                import pathlib
                import stat
                import msc_ingest_node as n

                source = pathlib.Path(n.DROP_DIR) / "source.txt"
                original = b"Learning Thor immutable source bytes\n"
                source.write_bytes(original)

                first = n.process_source(
                    source,
                    assume_settled=True,
                    relative_path=(
                        "Learning Thor/Source Screenshots/source.txt"
                    ),
                    source_project="Learning Thor",
                )
                assert first["deduplicated"] is False, first
                job = first["job"]
                artifact = next(
                    item for item in job["artifacts"]
                    if item["relative_path"].endswith(
                        "Source Screenshots/source.txt"
                    )
                )
                archive = artifact["metadata"]["raw_source_archive"]
                archive_path = pathlib.Path(archive["archive_path"])
                staged_path = pathlib.Path(artifact["staged_path"])

                expected_hash = hashlib.sha256(original).hexdigest()
                assert archive["schema"] == (
                    "MSC-IMMUTABLE-SOURCE-ARCHIVE-1.0"
                )
                assert archive["sha256"] == expected_hash
                assert archive["size_bytes"] == len(original)
                assert archive["relative_path"] == artifact["relative_path"]
                assert archive["immutable"] is True
                assert archive["write_once"] is True
                assert archive["content_addressed"] is True
                assert archive["derived_engines_may_rewrite"] is False
                assert archive_path.is_file()
                assert archive_path.read_bytes() == original
                assert str(archive_path).startswith(str(n.SOURCE_ARCHIVE_DIR))
                assert not str(archive_path).startswith(str(n.STAGE_DIR))

                mode = stat.S_IMODE(archive_path.stat().st_mode)
                assert mode & (
                    stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH
                ) == 0, oct(mode)

                # Staging is a mutable processing surface. Changing it must not
                # alter the archived source-of-truth bytes.
                staged_path.write_bytes(b"mutated staging bytes")
                assert archive_path.read_bytes() == original
                assert hashlib.sha256(
                    archive_path.read_bytes()
                ).hexdigest() == expected_hash

                # The same exact bytes at a different logical path remain a
                # distinct artifact but reuse the same content-addressed,
                # write-once source object rather than overwriting it.
                second = n.process_source(
                    source,
                    assume_settled=True,
                    relative_path="Learning Thor/copy-of-source.txt",
                    source_project="Learning Thor",
                )
                assert second["deduplicated"] is False, second
                refreshed = second["job"]
                copy_artifact = next(
                    item for item in refreshed["artifacts"]
                    if item["relative_path"] == (
                        "Learning Thor/copy-of-source.txt"
                    )
                )
                copy_archive = copy_artifact["metadata"][
                    "raw_source_archive"
                ]
                assert copy_archive["archive_path"] == str(archive_path)
                assert copy_archive["sha256"] == expected_hash
                assert copy_archive["relative_path"] == (
                    "Learning Thor/copy-of-source.txt"
                )
                assert archive_path.read_bytes() == original

                # The top-level original ingest source remains independently
                # preserved too; member/source-store archival does not replace
                # the transaction-08 container archive.
                top_archive = pathlib.Path(
                    refreshed["summary"]["source_archive"]
                )
                assert top_archive.is_file()
                assert top_archive.read_bytes() == original

                print("MSC_IMMUTABLE_SOURCE_ARCHIVE_PASS")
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
            self.assertEqual(
                result.returncode,
                0,
                msg=result.stdout + result.stderr,
            )
            self.assertIn(
                "MSC_IMMUTABLE_SOURCE_ARCHIVE_PASS",
                result.stdout,
            )


if __name__ == "__main__":
    unittest.main()
