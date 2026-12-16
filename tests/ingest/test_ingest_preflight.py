import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestPreflightTests(unittest.TestCase):
    def test_preflight_is_non_destructive_and_blocks_unsafe_mass_ingest(self):
        with tempfile.TemporaryDirectory(prefix="msc-preflight-") as td:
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
                    "MSC_INGEST_MAX_FILE_BYTES": "128",
                    "MSC_INGEST_MAX_ARCHIVE_MEMBERS": "5",
                    "MSC_INGEST_MAX_UNPACKED_BYTES": "200",
                    "MSC_INGEST_PREFLIGHT_STORAGE_MARGIN": "1.0",
                }
            )

            script = textwrap.dedent(
                r'''
                import json
                import pathlib
                import stat
                import time
                import zipfile
                import msc_ingest_node as n

                drop = pathlib.Path(n.DROP_DIR)
                data = pathlib.Path(n.DATA_DIR)

                assert n.AUTO_SCAN is False
                assert n.ingest_limits()["max_archive_members"] == 5

                regular = drop / "person__alice__notes.txt"
                regular.write_text("hello world", encoding="utf-8")
                before_queue = n.STORE.queue_counts()
                pre = n.preflight_drop()
                after_queue = n.STORE.queue_counts()

                assert before_queue == after_queue
                assert pre["ok"] is True
                assert pre["accepted"] is True
                assert pre["summary"]["sources"] == 1
                item = pre["sources"][0]
                assert item["accepted"] is True
                assert item["source"]["container"] == "single-file"
                assert item["side_effects"]["source_hashed"] is False
                assert item["side_effects"]["staging_written"] is False
                assert item["side_effects"]["database_written"] is False
                assert item["modality_counts"]["text"] == 1
                assert not list(n.STAGE_DIR.glob("ing_*"))

                # Oversize regular files fail in preflight before a job or staging tree exists.
                regular.unlink()
                huge = drop / "huge.bin"
                huge.write_bytes(b"x" * 129)
                blocked = n.preflight_drop()["sources"][0]
                assert blocked["accepted"] is False
                assert any("direct-file limit" in x for x in blocked["blockers"])
                before = n.STORE.queue_counts()
                try:
                    n.process_source(huge)
                    raise AssertionError("oversize source unexpectedly processed")
                except ValueError as exc:
                    assert "preflight blocked" in str(exc)
                assert n.STORE.queue_counts() == before
                assert not list(n.STAGE_DIR.glob("ing_*"))

                huge.unlink()

                # Safe ZIP reports central-directory shape without extracting.
                safe_zip = drop / "safe.zip"
                with zipfile.ZipFile(safe_zip, "w") as zf:
                    zf.writestr("_msc_ingest.json", json.dumps({
                        "schema": "MSC-INGEST-MANIFEST-1.0",
                        "source_project": "Massive-Ingest-Test",
                    }))
                    zf.writestr("people/alice/note.txt", "a" * 20)
                    zf.writestr("people/alice/photo.jpg", b"b" * 20)
                safe = n.preflight_drop("safe.zip")["sources"][0]
                assert safe["accepted"] is True
                assert safe["archive"]["member_count"] == 3
                assert safe["archive"]["total_unpacked_bytes"] > 0
                assert safe["manifest"]["present"] is True
                assert safe["manifest"]["parseable"] is True
                assert safe["modality_counts"]["text"] == 1
                assert safe["modality_counts"]["image"] == 1
                assert safe["side_effects"]["archive_extracted"] is False
                assert not (drop / "people").exists()

                # Path traversal is reported as a blocker without extraction.
                safe_zip.unlink()
                bad_path = drop / "bad-path.zip"
                with zipfile.ZipFile(bad_path, "w") as zf:
                    zf.writestr("../escape.txt", "nope")
                unsafe = n.preflight_drop("bad-path.zip")["sources"][0]
                assert unsafe["accepted"] is False
                assert unsafe["archive"]["unsafe_path_members"] == 1
                assert not (drop.parent / "escape.txt").exists()

                # Too many members is blocked before process_source creates a job.
                bad_path.unlink()
                many = drop / "many.zip"
                with zipfile.ZipFile(many, "w") as zf:
                    for idx in range(6):
                        zf.writestr(f"item-{idx}.txt", "x")
                too_many = n.preflight_drop("many.zip")["sources"][0]
                assert too_many["accepted"] is False
                assert any("member count" in x for x in too_many["blockers"])

                # Large total expansion is independently blocked.
                many.unlink()
                expanded = drop / "expanded.zip"
                with zipfile.ZipFile(expanded, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    zf.writestr("one.txt", "x" * 120)
                    zf.writestr("two.txt", "y" * 120)
                too_big = n.preflight_drop("expanded.zip")["sources"][0]
                assert too_big["accepted"] is False
                assert any("unpacked size" in x for x in too_big["blockers"])
                assert too_big["archive"]["compression_ratio"] is not None

                # ZIP symlinks now block the complete archive before any extraction.
                expanded.unlink()
                symlink_zip = drop / "symlink.zip"
                info = zipfile.ZipInfo("linked.txt")
                info.create_system = 3
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                with zipfile.ZipFile(symlink_zip, "w") as zf:
                    zf.writestr(info, "target.txt")
                    zf.writestr("real.txt", "safe")
                symlink = n.preflight_drop("symlink.zip")["sources"][0]
                assert symlink["archive"]["symlink_members"] == 1
                assert any("symlink" in x for x in symlink["blockers"])
                assert symlink["accepted"] is False
                try:
                    n.process_source(symlink_zip)
                    raise AssertionError("symlink archive unexpectedly processed")
                except ValueError as exc:
                    assert "preflight blocked" in str(exc)
                assert n.STORE.queue_counts()["jobs_total"] == 0
                assert not list(n.STAGE_DIR.glob("ing_*"))

                # A source-targeted async scan returns immediately and completes in
                # the ingest worker without requiring a long-lived HTTP request.
                symlink_zip.unlink()
                async_source = drop / "async.txt"
                async_source.write_text("owner triggered", encoding="utf-8")
                other_source = drop / "other.txt"
                other_source.write_text("must remain unscanned", encoding="utf-8")
                task = n.start_scan_task("async.txt")
                assert task["status"] in {"queued", "running"}
                for _ in range(200):
                    current = n.get_scan_task(task["task_id"])
                    if current["status"] not in {"queued", "running"}:
                        break
                    time.sleep(0.01)
                else:
                    raise AssertionError("async scan did not finish")
                assert current["status"] == "completed", current
                assert len(current["result"]["processed"]) == 1, current
                assert current["result"]["processed"][0]["source"] == "async.txt"
                assert n.STORE.queue_counts()["jobs_total"] == 1
                assert other_source.exists()
                assert not any(
                    job.get("source_name") == "other.txt"
                    for job in n.STORE.list_jobs(limit=20)
                )

                # Malformed sidecar must fail before any new job or source movement.
                bad = drop / "person__alice__growth.txt"
                original = b"growth fixture remains intact"
                bad.write_bytes(original)
                sidecar = bad.with_name(bad.name + ".ingest.json")
                sidecar.write_text(json.dumps({
                    "schema": "MSC-INGEST-MANIFEST-1.0",
                    "defaults": {"require_review": "false"},
                }), encoding="utf-8")
                before = n.STORE.queue_counts()
                pre = n.preflight_source(bad, assume_settled=True)
                assert not pre["accepted"], pre
                assert pre["manifest"]["error"] == {
                    "field": "defaults.require_review", "code": "expected_boolean"
                }, pre
                try:
                    n.process_source(bad, assume_settled=True)
                    raise AssertionError("invalid manifest unexpectedly processed")
                except ValueError as exc:
                    assert "defaults.require_review" in str(exc)
                assert bad.read_bytes() == original
                assert n.STORE.queue_counts() == before

                # Corrected sidecar: artifact-level false cannot cancel default true.
                sidecar.write_text(json.dumps({
                    "schema": "MSC-INGEST-MANIFEST-1.0",
                    "defaults": {"require_review": True},
                    "artifacts": [{"path": bad.name, "require_review": False}],
                }), encoding="utf-8")
                result = n.process_source(bad, assume_settled=True)
                artifact = result["job"]["artifacts"][0]
                assert artifact["status"] == "STAGED", artifact
                assert artifact["disposition"] == "REVIEW_REQUIRED", artifact
                assert "manifest requested review" in artifact["reason"], artifact
                assert pathlib.Path(artifact["staged_path"]).read_bytes() == original

                print("MSC_INGEST_PREFLIGHT_PASS")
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
            self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
            self.assertIn("MSC_INGEST_PREFLIGHT_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
