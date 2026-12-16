import os
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
INGEST_DIR = REPO_ROOT / "services" / "ingest"


class IngestReanalysisApiTests(unittest.TestCase):
    def test_staged_reanalysis_updates_analysis_and_rejects_sha_drift(self):
        with tempfile.TemporaryDirectory(prefix="msc-reanalyze-api-") as td:
            root = Path(td)
            (root / "drop").mkdir()
            (root / "data").mkdir()
            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(root / "drop"),
                "MSC_INGEST_DATA_DIR": str(root / "data"),
                "MSC_INGEST_SETTLE_SECONDS": "0",
                "MSC_INGEST_SCAN_SECONDS": "999",
            })
            script = textwrap.dedent(r"""
                import json
                import threading
                import urllib.error
                import urllib.request
                from pathlib import Path

                import msc_ingest_node as runtime
                import msc_ingest_api as api

                source = runtime.DROP_DIR / "Learning Notes.md"
                source.write_text(
                    "# Learning notes\n"
                    "BehavioralSelection differs from FormalSelection.\n"
                    "password: should-not-survive\n",
                    encoding="utf-8",
                )
                result = runtime.process_source(source, assume_settled=True)
                job = runtime.STORE.get_job(
                    result["job"]["id"],
                    include_artifacts=True,
                )
                artifact = job["artifacts"][0]
                metadata = dict(artifact.get("metadata") or {})
                metadata["content_analysis"] = {
                    "schema": "MSC-INGEST-CONTENT-ANALYSIS-1.0",
                    "status": "profiled",
                    "parser": "text-profile",
                    "review_candidate_text_extracted": False,
                }
                runtime.STORE.replace_artifact_metadata(
                    artifact["id"],
                    metadata,
                    note="simulate pre-upgrade analysis metadata",
                )

                server = runtime.ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                base = f"http://127.0.0.1:{server.server_address[1]}"

                def request(method, path, payload=None):
                    data = None if payload is None else json.dumps(payload).encode()
                    req = urllib.request.Request(
                        base + path,
                        data=data,
                        headers={"Content-Type":"application/json"} if data is not None else {},
                        method=method,
                    )
                    try:
                        with urllib.request.urlopen(req, timeout=3) as response:
                            return response.status, json.load(response)
                    except urllib.error.HTTPError as exc:
                        return exc.code, json.loads(exc.read().decode() or "{}")

                try:
                    status, batch = request(
                        "POST",
                        "/api/ingest/reanalyze",
                        {"job_id": job["id"], "limit": 100},
                    )
                    assert status == 200, (status, batch)
                    assert batch["updated_count"] == 1, batch
                    assert batch["errors"] == [], batch
                    assert batch["updated"][0]["review_candidate_text_extracted"] is True, batch

                    updated = runtime.STORE.get_job(
                        job["id"],
                        include_artifacts=True,
                    )["artifacts"][0]
                    analysis = updated["metadata"]["content_analysis"]
                    candidate = analysis["document_candidate"]
                    assert "BehavioralSelection differs from FormalSelection." in candidate["text"], candidate
                    assert "should-not-survive" not in candidate["text"], candidate
                    assert candidate["secret_like_lines_redacted"] == 1, candidate

                    staged = Path(updated["staged_path"])
                    staged.write_text("changed after ingest", encoding="utf-8")
                    status, rejected = request(
                        "POST",
                        f"/api/ingest/artifacts/{updated['id']}/reanalyze",
                        {},
                    )
                    assert status == 409, (status, rejected)
                    assert rejected["error"] == "artifact_reanalysis_rejected", rejected
                    assert rejected["detail"] in {"source_size_mismatch", "source_checksum_mismatch"}, rejected
                    print("MSC_REANALYSIS_API_PASS")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            """)
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_REANALYSIS_API_PASS", result.stdout)


    def test_recycle_api_runs_real_pass_then_stops_on_unchanged_delta(self):
        with tempfile.TemporaryDirectory(prefix="msc-recycle-api-") as td:
            root = Path(td)
            (root / "drop").mkdir()
            (root / "data").mkdir()
            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(root / "drop"),
                "MSC_INGEST_DATA_DIR": str(root / "data"),
                "MSC_INGEST_SETTLE_SECONDS": "0",
                "MSC_INGEST_SCAN_SECONDS": "999",
            })
            script = textwrap.dedent(r"""
                import json
                import threading
                import urllib.error
                import urllib.request

                import msc_ingest_node as runtime
                import msc_ingest_api as api

                source = runtime.DROP_DIR / "knowledge-note.md"
                source.write_text(
                    "# Knowledge note\n"
                    "A deterministic fact used to exercise recycle.\n",
                    encoding="utf-8",
                )
                result = runtime.process_source(source, assume_settled=True)
                job = runtime.STORE.get_job(
                    result["job"]["id"],
                    include_artifacts=True,
                )
                artifact = job["artifacts"][0]
                # Explicit owner approval is required before a recycle can reopen work.
                if artifact["disposition"] in {"REVIEW_REQUIRED", "QUARANTINE"}:
                    api.REVIEW.decide(artifact["id"], action="APPROVE", route="knowledge/fixture", actor="fixture-owner")
                runtime.STORE.transition_artifact_workflow(
                    artifact["id"],
                    stage="verified",
                    work_state="completed",
                )

                server = runtime.ThreadingHTTPServer(
                    ("127.0.0.1", 0),
                    api.Handler,
                )
                thread = threading.Thread(
                    target=server.serve_forever,
                    daemon=True,
                )
                thread.start()
                base = f"http://127.0.0.1:{server.server_address[1]}"

                def request(method, path, payload=None):
                    data = (
                        None
                        if payload is None
                        else json.dumps(payload).encode()
                    )
                    req = urllib.request.Request(
                        base + path,
                        data=data,
                        headers={
                            "Content-Type": "application/json"
                        } if data is not None else {},
                        method=method,
                    )
                    try:
                        with urllib.request.urlopen(
                            req, timeout=3
                        ) as response:
                            return response.status, json.load(response)
                    except urllib.error.HTTPError as exc:
                        return (
                            exc.code,
                            json.loads(exc.read().decode() or "{}"),
                        )

                try:
                    status, first = request(
                        "POST",
                        f"/api/ingest/artifacts/{artifact['id']}/recycle",
                        {"reason": "exercise bounded recycle"},
                    )
                    assert status == 200, (status, first)
                    assert first["workflow"]["recycle_count"] == 1, first
                    assert first["workflow"]["pass_no"] == 2, first
                    assert first["reanalyzed"] is True, first

                    status, verified = request(
                        "POST",
                        f"/api/ingest/artifacts/{artifact['id']}/workflow",
                        {
                            "stage": "verified",
                            "work_state": "completed",
                            "reason": "test native verification",
                        },
                    )
                    assert status == 200, (status, verified)

                    status, second = request(
                        "POST",
                        f"/api/ingest/artifacts/{artifact['id']}/recycle",
                        {"reason": "unchanged repeat"},
                    )
                    assert status == 200, (status, second)
                    assert second["reanalyzed"] is False, second
                    assert (
                        second["workflow"]["recycle_started"] is False
                    ), second
                    assert (
                        second["workflow"]["recycle_reason"]
                        == "no_new_delta"
                    ), second
                    assert second["workflow"]["recycle_count"] == 1, second
                    print("MSC_RECYCLE_API_PASS")
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)
            """)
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
                result.stdout + result.stderr,
            )
            self.assertIn("MSC_RECYCLE_API_PASS", result.stdout)

    def test_recycle_publishes_projection_only_after_final_recycle_state(self):
        with tempfile.TemporaryDirectory(prefix="msc-recycle-order-") as td:
            root = Path(td)
            (root / "drop").mkdir()
            (root / "data").mkdir()
            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(root / "drop"),
                "MSC_INGEST_DATA_DIR": str(root / "data"),
                "MSC_INGEST_STAGE_DIR": str(root / "data" / "staged"),
                "MSC_INGEST_SOURCE_ARCHIVE_DIR": str(root / "data" / "source-archive"),
            })
            script = textwrap.dedent("""
                from pathlib import Path
                import msc_ingest_api as api

                runtime = api.runtime
                runtime.DROP_DIR.mkdir(parents=True, exist_ok=True)
                runtime.STAGE_DIR.mkdir(parents=True, exist_ok=True)
                runtime.SOURCE_ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

                source = runtime.DROP_DIR / "recycle-order.md"
                source.write_text("# Recycle order\\nStable content.\\n", encoding="utf-8")
                result = runtime.process_source(source, assume_settled=True)
                job = runtime.STORE.get_job(result["job"]["id"], include_artifacts=True)
                artifact = job["artifacts"][0]
                # Explicit owner approval is required before a recycle can reopen work.
                if artifact["disposition"] in {"REVIEW_REQUIRED", "QUARANTINE"}:
                    api.REVIEW.decide(artifact["id"], action="APPROVE", route="knowledge/fixture", actor="fixture-owner")
                runtime.STORE.transition_artifact_workflow(
                    artifact["id"],
                    stage="verified",
                    work_state="completed",
                )

                original_queue = runtime.STORE.queue_projection_job
                observed = {}

                def immediate_master(job_id, **kwargs):
                    observed["before_queue"] = runtime.STORE.workflow_for_artifact(
                        artifact["id"]
                    )["stage"]
                    queued = original_queue(job_id, **kwargs)
                    runtime.STORE.transition_artifact_workflow(
                        artifact["id"],
                        stage="verified",
                        work_state="completed",
                    )
                    return queued

                runtime.STORE.queue_projection_job = immediate_master
                try:
                    recycled = api._recycle_artifact(
                        artifact["id"],
                        reason="exercise projection ordering",
                    )
                finally:
                    runtime.STORE.queue_projection_job = original_queue

                final = runtime.STORE.workflow_for_artifact(artifact["id"])
                assert observed["before_queue"] == "recycle_pending", observed
                assert recycled["reanalyzed"] is True, recycled
                assert final["work_state"] == "completed", final
                assert final["stage"] == "verified", final
                print("MSC_RECYCLE_ORDER_PASS")
            """)
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_RECYCLE_ORDER_PASS", result.stdout)

    def test_unbounded_batch_reanalysis_pages_past_500_jobs(self):
        with tempfile.TemporaryDirectory(prefix="msc-reanalyze-pages-") as td:
            root = Path(td)
            (root / "drop").mkdir()
            (root / "data").mkdir()
            env = os.environ.copy()
            env.update({
                "PYTHONPATH": str(INGEST_DIR),
                "MSC_INGEST_DROP_DIR": str(root / "drop"),
                "MSC_INGEST_DATA_DIR": str(root / "data"),
                "MSC_INGEST_SETTLE_SECONDS": "0",
                "MSC_INGEST_SCAN_SECONDS": "999",
            })
            script = textwrap.dedent(r"""
                import msc_ingest_api as api

                class FakeStore:
                    def list_jobs(self, *args, **kwargs):
                        raise AssertionError("capped list_jobs must not be used")

                    def job_inventory(self, *, limit, offset):
                        assert limit == 500
                        total = 601
                        end = min(total, offset + limit)
                        jobs = [{"id": f"job-{i}"} for i in range(offset, end)]
                        return {
                            "total": total,
                            "offset": offset,
                            "limit": limit,
                            "jobs": jobs,
                            "next_offset": end if end < total else None,
                            "complete": end >= total,
                        }

                    def get_job(self, job_id, *, include_artifacts):
                        assert include_artifacts is True
                        suffix = job_id.split("-", 1)[1]
                        return {
                            "id": job_id,
                            "artifacts": [{
                                "id": f"artifact-{suffix}",
                                "job_id": job_id,
                                "relative_path": f"{suffix}.json",
                                "status": "STAGED",
                            }],
                        }

                api.runtime.STORE = FakeStore()

                def fake_reanalyze(artifact_id):
                    suffix = artifact_id.split("-", 1)[1]
                    return {
                        "id": artifact_id,
                        "job_id": f"job-{suffix}",
                        "relative_path": f"{suffix}.json",
                        "metadata": {
                            "content_analysis": {
                                "status": "parsed",
                                "review_candidate_text_extracted": False,
                            }
                        },
                    }

                api._reanalyze_artifact = fake_reanalyze
                result = api._reanalyze_batch(limit=0)
                assert result["ok"] is True, result
                assert result["unbounded"] is True, result
                assert result["inventory_complete"] is True, result
                assert result["jobs_scanned"] == 601, result
                assert result["attempted"] == 601, result
                assert result["updated_count"] == 601, result
                print("MSC_REANALYSIS_PAGING_PASS")
            """)
            result = subprocess.run(
                [sys.executable, "-c", script],
                cwd=str(INGEST_DIR),
                env=env,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("MSC_REANALYSIS_PAGING_PASS", result.stdout)


if __name__ == "__main__":
    unittest.main()
