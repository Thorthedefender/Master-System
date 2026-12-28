import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class SourceIdentityTests(unittest.TestCase):
    def test_content_identity_is_path_independent_but_occurrence_is_not(self):
        with tempfile.TemporaryDirectory(prefix="msc-source-identity-") as td:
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
                import msc_ingest_node as n

                source = pathlib.Path(n.DROP_DIR) / "identity.txt"
                payload = b"same exact source bytes\n"
                source.write_bytes(payload)

                first = n.process_source(
                    source,
                    assume_settled=True,
                    relative_path="Learning Thor/source-a.txt",
                    source_project="Learning Thor",
                )
                assert first["deduplicated"] is False, first
                job = first["job"]
                a = next(
                    item for item in job["artifacts"]
                    if item["relative_path"] == "Learning Thor/source-a.txt"
                )
                identity_a = a["metadata"]["source_identity"]
                expected = hashlib.sha256(payload).hexdigest()

                assert identity_a["schema"] == "MSC-SOURCE-IDENTITY-1.0"
                assert identity_a["identity_authority"] == "evidence_engine"
                assert identity_a["hash_algorithm"] == "sha256"
                assert identity_a["content_sha256"] == expected
                assert identity_a["content_identity"] == "sha256:" + expected
                assert identity_a["content_identity_path_independent"] is True
                assert identity_a["size_bytes"] == len(payload)
                assert identity_a["logical_path"] == "Learning Thor/source-a.txt"
                assert identity_a["container_sha256"] == job["source_sha256"]
                assert identity_a["container_identity"] == (
                    "sha256:" + job["source_sha256"]
                )
                assert identity_a["occurrence_identity"].startswith(
                    "source-occurrence:sha256:"
                )
                assert identity_a["duplicate_credit_decided"] is True
                assert identity_a["evidence_anchor_id"]
                assert identity_a["credit_status"] == "canonical_anchor"
                assert identity_a["derived_engines_may_rewrite"] is False

                # Same exact bytes under another logical path share content
                # identity but remain a distinct occurrence. Transaction 15
                # does not decide duplicate/evidence credit.
                second = n.process_source(
                    source,
                    assume_settled=True,
                    relative_path="Learning Thor/source-b.txt",
                    source_project="Learning Thor",
                )
                assert second["deduplicated"] is False, second
                b = next(
                    item for item in second["job"]["artifacts"]
                    if item["relative_path"] == "Learning Thor/source-b.txt"
                )
                identity_b = b["metadata"]["source_identity"]

                assert identity_b["content_identity"] == identity_a["content_identity"]
                assert identity_b["content_sha256"] == identity_a["content_sha256"]
                assert identity_b["container_identity"] == identity_a["container_identity"]
                assert identity_b["occurrence_identity"] != identity_a["occurrence_identity"]
                assert identity_b["occurrence_sha256"] != identity_a["occurrence_sha256"]
                assert identity_b["logical_path"] != identity_a["logical_path"]
                assert identity_b["duplicate_credit_decided"] is True
                assert (
                    identity_b["credit_status"]
                    == "zero_incremental_duplicate"
                )

                # Exact revisit is a no-op and identity remains stable.
                revisit = n.process_source(
                    source,
                    assume_settled=True,
                    relative_path="Learning Thor/source-b.txt",
                    source_project="Learning Thor",
                )
                assert revisit["deduplicated"] is True, revisit
                b_again = next(
                    item for item in revisit["job"]["artifacts"]
                    if item["relative_path"] == "Learning Thor/source-b.txt"
                )
                assert (
                    b_again["metadata"]["source_identity"]["occurrence_identity"]
                    == identity_b["occurrence_identity"]
                )

                # Trusted manifest identity records the manifest-declared hash
                # only after the ingest hash contract has been satisfied.
                descriptor = n._source_identity_descriptor(
                    job_id=job["id"],
                    relative_path="Learning Thor/source-a.txt",
                    sha256=expected,
                    size_bytes=len(payload),
                    hints={
                        "trusted_package_manifest": True,
                        "expected_sha256": expected,
                    },
                )
                assert descriptor["trusted_manifest"] is True
                assert descriptor["manifest_declared_sha256"] == expected
                assert descriptor["manifest_hash_verified"] is True

                print("MSC_SOURCE_IDENTITY_PASS")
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
            self.assertIn("MSC_SOURCE_IDENTITY_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
