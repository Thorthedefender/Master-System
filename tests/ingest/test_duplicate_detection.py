import hashlib
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class DuplicateDetectionTests(unittest.TestCase):
    def test_one_anchor_many_occurrences_zero_incremental_credit(self):
        with tempfile.TemporaryDirectory(prefix="msc-duplicate-governor-") as td:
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
                import tempfile

                import msc_ingest_node as n
                from msc_ingest_store import IngestStore

                source = pathlib.Path(n.DROP_DIR) / "same.jpg"
                payload = b"same-underlying-screenshot-bytes"
                source.write_bytes(payload)

                first = n.process_source(
                    source,
                    assume_settled=True,
                    relative_path="Learning Thor/screens/a.jpg",
                    source_project="Learning Thor",
                )
                a = next(
                    item for item in first["job"]["artifacts"]
                    if item["relative_path"] == "Learning Thor/screens/a.jpg"
                )
                gov_a = a["metadata"]["evidence_governor"]
                ident_a = a["metadata"]["source_identity"]

                assert gov_a["schema"] == (
                    "MSC-EVIDENCE-GOVERNOR-DUPLICATE-1.0"
                )
                assert gov_a["credit_status"] == "canonical_anchor"
                assert gov_a["incremental_evidence_credit"] == 1.0
                assert gov_a["is_canonical_anchor"] is True
                assert gov_a["duplicate_of_artifact_id"] is None
                assert gov_a["derived_engines_may_override"] is False
                assert ident_a["duplicate_credit_decided"] is True
                assert ident_a["evidence_anchor_id"] == (
                    gov_a["evidence_anchor_id"]
                )

                second = n.process_source(
                    source,
                    assume_settled=True,
                    relative_path="Learning Thor/screens/copy.jpg",
                    source_project="Learning Thor",
                )
                b = next(
                    item for item in second["job"]["artifacts"]
                    if item["relative_path"]
                    == "Learning Thor/screens/copy.jpg"
                )
                gov_b = b["metadata"]["evidence_governor"]
                ident_b = b["metadata"]["source_identity"]

                assert gov_b["evidence_anchor_id"] == gov_a["evidence_anchor_id"]
                assert gov_b["canonical_artifact_id"] == a["id"]
                assert gov_b["credit_status"] == (
                    "zero_incremental_duplicate"
                )
                assert gov_b["incremental_evidence_credit"] == 0.0
                assert gov_b["is_canonical_anchor"] is False
                assert gov_b["duplicate_of_artifact_id"] == a["id"]
                assert ident_b["duplicate_credit_decided"] is True
                assert ident_b["credit_status"] == (
                    "zero_incremental_duplicate"
                )
                assert ident_b["incremental_evidence_credit"] == 0.0

                with n.STORE.connect() as c:
                    anchors = c.execute(
                        "SELECT COUNT(*) FROM evidence_anchors"
                    ).fetchone()[0]
                    occurrences = c.execute(
                        "SELECT COUNT(*) FROM evidence_occurrences"
                    ).fetchone()[0]
                assert anchors == 1, anchors
                assert occurrences == 2, occurrences

                # Exact revisit must not manufacture a third occurrence or
                # reset zero-credit duplicate semantics.
                revisit = n.process_source(
                    source,
                    assume_settled=True,
                    relative_path="Learning Thor/screens/copy.jpg",
                    source_project="Learning Thor",
                )
                assert revisit["deduplicated"] is True
                with n.STORE.connect() as c:
                    assert c.execute(
                        "SELECT COUNT(*) FROM evidence_occurrences"
                    ).fetchone()[0] == 2

                # A trusted package can declare byte-different representations
                # (for example crop/re-encode variants) as the same underlying
                # source group. That grouping, not perceptual guesswork, is
                # enough for the governor to give only one anchor credit.
                isolated_root = pathlib.Path(tempfile.mkdtemp())
                store = IngestStore(isolated_root / "ingest.sqlite3")
                store.create_job(
                    job_id="job-manifest-group",
                    source_name="package.zip",
                    source_path="/tmp/package.zip",
                    source_sha256="a" * 64,
                    size_bytes=100,
                    source_project="Learning Thor",
                )

                def add_artifact(artifact_id, path, digest):
                    store.add_artifact(
                        {
                            "id": artifact_id,
                            "job_id": "job-manifest-group",
                            "relative_path": path,
                            "sha256": digest,
                            "size_bytes": 10,
                            "media_type": "image/jpeg",
                            "artifact_type": "image",
                            "domain": "knowledge",
                            "person_ref": None,
                            "confidence": 1.0,
                            "proposed_route": "knowledge/raw",
                            "disposition": "AUTO_STAGE",
                            "status": "STAGED",
                            "staged_path": None,
                            "reason": "fixture",
                            "metadata": {},
                        }
                    )

                sha_crop_a = hashlib.sha256(b"crop-a").hexdigest()
                sha_crop_b = hashlib.sha256(b"crop-b").hexdigest()
                add_artifact("crop-a", "shots/a.jpg", sha_crop_a)
                add_artifact("crop-b", "shots/b.jpg", sha_crop_b)

                group_paths = ["shots/a.jpg", "shots/b.jpg"]
                crop_a = store.assign_evidence_anchor(
                    "crop-a",
                    content_sha256=sha_crop_a,
                    occurrence_identity="occurrence-crop-a",
                    trusted_manifest=True,
                    project_relative_path="shots/a.jpg",
                    duplicate_group_size=2,
                    duplicate_paths=group_paths,
                    manifest_declared_credit="zero_additional_credit",
                )
                crop_b = store.assign_evidence_anchor(
                    "crop-b",
                    content_sha256=sha_crop_b,
                    occurrence_identity="occurrence-crop-b",
                    trusted_manifest=True,
                    project_relative_path="shots/b.jpg",
                    duplicate_group_size=2,
                    duplicate_paths=group_paths,
                    manifest_declared_credit="zero_additional_credit",
                )
                assert crop_a["anchor_basis"] == (
                    "trusted_manifest_duplicate_group"
                )
                assert crop_b["anchor_id"] == crop_a["anchor_id"]
                assert crop_a["incremental_evidence_credit"] == 1.0
                assert crop_b["incremental_evidence_credit"] == 0.0
                assert crop_b["duplicate_of_artifact_id"] == "crop-a"

                # Without an exact hash match or an explicit trusted duplicate
                # declaration, byte-different inputs must remain separate. The
                # Evidence Governor does not invent perceptual duplicate claims.
                add_artifact(
                    "independent-a",
                    "independent/a.jpg",
                    hashlib.sha256(b"independent-a").hexdigest(),
                )
                add_artifact(
                    "independent-b",
                    "independent/b.jpg",
                    hashlib.sha256(b"independent-b").hexdigest(),
                )
                independent_a = store.assign_evidence_anchor(
                    "independent-a",
                    content_sha256=hashlib.sha256(
                        b"independent-a"
                    ).hexdigest(),
                    occurrence_identity="occurrence-independent-a",
                )
                independent_b = store.assign_evidence_anchor(
                    "independent-b",
                    content_sha256=hashlib.sha256(
                        b"independent-b"
                    ).hexdigest(),
                    occurrence_identity="occurrence-independent-b",
                )
                assert independent_a["anchor_id"] != independent_b["anchor_id"]
                assert independent_a["incremental_evidence_credit"] == 1.0
                assert independent_b["incremental_evidence_credit"] == 1.0

                print("MSC_DUPLICATE_GOVERNOR_PASS")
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
            self.assertIn("MSC_DUPLICATE_GOVERNOR_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
