import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class MassIngestStressTests(unittest.TestCase):
    def test_large_archive_preflight_storage_fail_closed_and_dedupe(self):
        with tempfile.TemporaryDirectory(prefix="msc-mass-ingest-") as td:
            root = Path(td)
            drop = root / "drop"
            data = root / "data"
            drop.mkdir()
            data.mkdir()

            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(drop),
                "MSC_INGEST_DATA_DIR": str(data),
                "MSC_INGEST_SETTLE_SECONDS": "0",
                "MSC_INGEST_MAX_ARCHIVE_MEMBERS": "2500",
                "MSC_INGEST_MAX_UNPACKED_BYTES": str(64 * 1024 * 1024),
                "MSC_INGEST_MAX_FILE_BYTES": str(4 * 1024 * 1024),
                "MSC_INGEST_PREFLIGHT_STORAGE_MARGIN": "1.10",
            })

            script = textwrap.dedent(
                r'''
                import collections
                import pathlib
                import zipfile
                import msc_ingest_node as n

                drop = pathlib.Path(n.DROP_DIR)
                source = drop / "learning-thor-mass.zip"

                # Enough members to exercise large-export inventory logic without
                # making CI carry a genuinely huge artifact.
                with zipfile.ZipFile(source, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    for i in range(1200):
                        zf.writestr(
                            f"learning/chunk-{i:04d}.txt",
                            ("knowledge-line-" + str(i) + "\n") * 4,
                        )

                before_jobs = n.STORE.queue_counts().get("jobs_total", 0)
                report = n.preflight_source(source)
                assert report["accepted"] is True, report
                assert report["archive"]["file_member_count"] == 1200, report
                assert report["side_effects"]["database_written"] is False, report
                assert n.STORE.queue_counts().get("jobs_total", 0) == before_jobs

                # Simulate nearly-full ingest storage. Preflight must fail closed
                # before hashing, extraction, staging, or DB writes.
                real_disk_usage = n.shutil.disk_usage
                DU = collections.namedtuple("usage", "total used free")
                n.shutil.disk_usage = lambda _path: DU(10_000_000, 9_999_999, 1)
                try:
                    low = n.preflight_source(source)
                finally:
                    n.shutil.disk_usage = real_disk_usage
                assert low["accepted"] is False, low
                assert any("insufficient free space" in x for x in low["blockers"]), low
                assert low["side_effects"]["staging_written"] is False, low
                assert low["side_effects"]["database_written"] is False, low
                assert n.STORE.queue_counts().get("jobs_total", 0) == before_jobs

                result = n.process_source(source)
                assert result["deduplicated"] is False, result
                job = result["job"]
                assert job["status"] == "STAGED", job
                assert len(job["artifacts"]) == 1200, len(job["artifacts"])
                assert job["summary"]["artifact_count"] == 1200, job["summary"]
                assert job["summary"]["authoritative_write_performed"] is False

                # Re-scanning the same immutable source must not duplicate 1200 rows.
                again = n.process_source(source)
                assert again["deduplicated"] is True, again
                same = n.STORE.get_job(job["id"])
                assert len(same["artifacts"]) == 1200, len(same["artifacts"])

                # A separate archive over the configured member ceiling is rejected
                # during preflight with zero job creation.
                too_many = drop / "too-many-members.zip"
                with zipfile.ZipFile(too_many, "w", compression=zipfile.ZIP_STORED) as zf:
                    for i in range(2501):
                        zf.writestr(f"tiny/{i:04d}.txt", b"x")
                count_before_limit_test = n.STORE.queue_counts().get("jobs_total", 0)
                limited = n.preflight_source(too_many)
                assert limited["accepted"] is False, limited
                assert any("member count" in x for x in limited["blockers"]), limited
                assert n.STORE.queue_counts().get("jobs_total", 0) == count_before_limit_test

                print("MSC_MASS_INGEST_STRESS_PASS")
                '''
            )

            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=90,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_MASS_INGEST_STRESS_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
