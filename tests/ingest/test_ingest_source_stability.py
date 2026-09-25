import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestSourceStabilityTests(unittest.TestCase):
    def test_source_mutation_during_hashing_fails_before_job_creation(self):
        with tempfile.TemporaryDirectory(prefix="msc-ingest-stability-") as td:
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
                import pathlib
                import msc_ingest_node as n

                source = pathlib.Path(n.DROP_DIR) / "still-copying.txt"
                source.write_bytes(b"a" * 1024)

                real_sha = n.sha256_file
                mutated = {"done": False}
                def unstable_sha(path):
                    digest = real_sha(path)
                    if path == source and not mutated["done"]:
                        mutated["done"] = True
                        with source.open("ab") as handle:
                            handle.write(b"changed-after-hash")
                    return digest

                n.sha256_file = unstable_sha
                before = n.STORE.queue_counts().get("jobs_total", 0)
                try:
                    n.process_source(source)
                except ValueError as exc:
                    assert "source changed during source hashing" in str(exc), str(exc)
                else:
                    raise AssertionError("mutating source unexpectedly processed")
                finally:
                    n.sha256_file = real_sha

                after = n.STORE.queue_counts().get("jobs_total", 0)
                assert before == after, (before, after)
                assert not list(n.STAGE_DIR.glob("ing_*"))
                print("MSC_INGEST_SOURCE_STABILITY_PASS")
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
            self.assertIn("MSC_INGEST_SOURCE_STABILITY_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
