import io
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestResumeTests(unittest.TestCase):
    def test_interrupted_processing_job_resumes_verified_artifacts(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-resume-") as td:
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
            })
            script = textwrap.dedent(
                r'''
                import io
                import pathlib
                import uuid
                import zipfile
                import msc_ingest_node as n

                drop = pathlib.Path(n.DROP_DIR)
                source = drop / "large-export.zip"
                with zipfile.ZipFile(source, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr("notes/one.txt", "first artifact")
                    zf.writestr("notes/two.txt", "second artifact")

                source_sha = n.sha256_file(source)
                job_id = "ing_interrupted_test"
                job_root = n.STAGE_DIR / job_id
                job_root.mkdir(parents=True)
                n.STORE.create_job(
                    job_id=job_id,
                    source_name=source.name,
                    source_path=str(source),
                    source_sha256=source_sha,
                    size_bytes=source.stat().st_size,
                    source_project=None,
                )

                work = job_root / ".work" / "notes" / "one.txt"
                digest, size, sample = n._stream_to_work(io.BytesIO(b"first artifact"), work)
                first = n._record_staged_artifact(
                    job_id=job_id,
                    job_root=job_root,
                    relative_path="notes/one.txt",
                    work_path=work,
                    sha256=digest,
                    size_bytes=size,
                    sample_text=sample,
                    manifest=None,
                    metadata={"container": "zip", "simulated_interruption": True},
                )
                first_path = pathlib.Path(first["staged_path"])
                assert first_path.is_file()

                # Simulate a process/container interruption: job remains PROCESSING.
                result = n.process_source(source)
                assert result["deduplicated"] is False, result
                job = result["job"]
                assert job["id"] == job_id, job
                assert job["status"] == "STAGED", job
                assert len(job["artifacts"]) == 2, job
                assert len([a for a in job["artifacts"] if a["relative_path"] == "notes/one.txt"]) == 1
                assert len([a for a in job["artifacts"] if a["relative_path"] == "notes/two.txt"]) == 1

                events = n.STORE.list_events(job_id=job_id, limit=100)
                kinds = [event["event_type"] for event in events]
                assert "JOB_RETRY_STARTED" in kinds, kinds
                assert "ARTIFACT_RESUME_VERIFIED" in kinds, kinds

                again = n.process_source(source)
                assert again["deduplicated"] is True, again
                print("MSC_INGEST_RESUME_PASS")
                '''
            )
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_INGEST_RESUME_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
